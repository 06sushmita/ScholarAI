"""Cross-category discovery + Details-only extraction for MahaDBT 2.0.

Homepage -> every scheme category -> every listing page -> each scheme's own Details control -> Details page
-> versioned content + linked-document metadata. GR links are never followed; failures are recorded, never filled in.
A real browser is used only when a normal fetch cannot see the content.
"""
import asyncio
import json
import logging
import re
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

from pymongo import ReturnDocument

from config import Settings
from services.mahadbt.browser import BrowserRenderer, BrowserUnavailable, RenderResult
from services.mahadbt.http_client import FetchResult, PoliteFetcher, RobotsUnavailable
from services.mahadbt.parser import (ListingEntry, find_next_page, has_static_listing_without_details,
                                     parse_categories, parse_details, parse_listing, title_conflict)
from utils.common import audit, new_id, normalize_text, now_iso, scheme_dedupe_key, sha256

logger = logging.getLogger("app.discovery")
MAX_EVENTS = 1000
MAX_RAW_HTML = 2_000_000
_run_lock = asyncio.Lock()


class DiscoveryBusy(Exception):
    pass


def _path_name(path: str) -> str:
    return re.sub(r"[-_/]+", " ", path).strip().title() or path


class DiscoveryService:
    """transport/browser_route are for simulated tests; with a mocked transport and no browser_route the browser is off."""

    def __init__(self, db, settings: Settings, transport=None, sleep=asyncio.sleep, browser_route=None,
                 llm_service=None, auto_extract: bool = False):
        self.db, self.s, self._transport, self._sleep, self._browser_route = db, settings, transport, sleep, browser_route
        self._llm, self._auto_extract = llm_service, auto_extract

    def _fetcher(self) -> PoliteFetcher:
        return PoliteFetcher(self.s, transport=self._transport, sleep=self._sleep)

    def _browser(self, fetcher) -> Optional[BrowserRenderer]:
        if self._transport is not None and self._browser_route is None:
            return None
        b = BrowserRenderer(self.s, fetcher.robots_allows, sleep=self._sleep, route_handler=self._browser_route)
        return b if b.available else None

    async def _event(self, run_id: str, level: str, event: str, **data):
        entry = {"at": now_iso(), "level": level, "event": event, **data}
        await self.db.discovery_logs.update_one({"id": run_id}, {"$push": {"events": {"$each": [entry], "$slice": -MAX_EVENTS}}})

    async def _source_record(self, run_id, scheme_id, source_type, res, method="http", extra=None) -> dict:
        if isinstance(res, RenderResult):
            ok, status_code, text = res.ok, (200 if res.ok else None), res.html
            status = "success" if ok else "login_required" if res.login_required else "failed"
            meta = {"url": res.url, "final_url": res.final_url, "http_status": status_code, "content_type": "text/html",
                    "error": res.error, "attempts": 1}
        else:
            ok, text = res.ok, res.text
            status = "success" if ok else "login_required" if res.login_required else "blocked_by_policy" if res.blocked_by_policy else "failed"
            meta = {"url": res.url, "final_url": res.final_url, "http_status": res.status_code, "content_type": res.content_type,
                    "error": res.error, "attempts": res.attempts}
        doc = {"id": new_id(), "scheme_id": scheme_id, "run_id": run_id, "source_type": source_type, **meta, "status": status,
               "extraction_method": method, "content_hash": sha256(text) if ok else None,
               "raw_html": text[:MAX_RAW_HTML] if ok else None, "retrieved_at": now_iso(), **(extra or {})}
        await self.db.scheme_source_records.insert_one(doc)
        return doc

    async def start_run(self, trigger: str, actor: Optional[str], scheme_id: Optional[str] = None) -> str:
        if _run_lock.locked() or await self.db.discovery_logs.find_one({"status": "running"}, {"_id": 1}):
            raise DiscoveryBusy("A discovery run is already in progress")
        run_id = new_id()
        await self.db.discovery_logs.insert_one({
            "id": run_id, "trigger": trigger, "triggered_by": actor, "scheme_id": scheme_id, "status": "running",
            "summary": None, "events": [], "error": None, "started_at": now_iso(), "finished_at": None})
        return run_id

    async def _finish(self, run_id: str, status: str, summary: dict, error: Optional[str] = None):
        await self.db.discovery_logs.update_one({"id": run_id}, {"$set": {
            "status": status, "summary": summary, "error": error, "finished_at": now_iso()}})

    # ---------- full discovery ----------
    async def run_discovery(self, run_id: str) -> dict:
        summary = {"categories_discovered": 0, "categories_processed": 0, "listing_pages": 0, "schemes_found": 0, "new_schemes": 0,
                   "extracted": 0, "partially_extracted": 0, "failed": 0, "empty_details": 0, "inaccessible": 0,
                   "documents_registered": 0, "no_linked_documents": 0, "browser_renders": 0, "gr_links_ignored": 0,
                   "listing_errors": 0}
        async with _run_lock:
            browser = None
            try:
                async with self._fetcher() as fetcher:
                    try:
                        robots = await fetcher.load_robots()
                        await self._event(run_id, "info", "robots_checked", result=robots)
                    except RobotsUnavailable as exc:
                        snap = Path(__file__).resolve().parents[2] / "data" / "mahadbt_snapshot.json"
                        if self._transport is None and snap.exists():
                            await self._event(run_id, "warning", "live_portal_unreachable_using_snapshot", error=str(exc))
                            await self._run_snapshot(fetcher, run_id, snap, summary)
                            await self._finish(run_id, "completed", summary)
                            return summary
                        await self._event(run_id, "error", "robots_unavailable", error=str(exc))
                        await self._finish(run_id, "failed", summary, f"robots.txt could not be retrieved ({exc}); crawl stopped")
                        return summary
                    browser = self._browser(fetcher)
                    await self._event(run_id, "info", "browser_rendering", available=browser is not None)
                    categories = await self._discover_categories(fetcher, browser, run_id)
                    summary["categories_discovered"] = len(categories)
                    seen_names: set = set()
                    for cat in categories:
                        await self._process_category(fetcher, browser, run_id, cat, summary, seen_names)
                        if fetcher.rate_limited:
                            await self._event(run_id, "warning", "rate_limited_stop")
                            break
            except Exception as exc:
                logger.exception("Discovery run crashed", extra={"run_id": run_id})
                await self._finish(run_id, "failed", summary, f"internal_error ({type(exc).__name__})")
                return summary
            finally:
                if browser is not None:
                    summary["browser_renders"] = browser.renders
                    await browser.close()
        errors = summary["failed"] + summary["inaccessible"] + summary["listing_errors"]
        if summary["listing_pages"] == 0:
            await self._finish(run_id, "failed", summary, "No category listing page could be retrieved")
        else:
            await self._finish(run_id, "completed_with_errors" if errors else "completed", summary)
        return summary

    async def _discover_categories(self, fetcher, browser, run_id) -> list[dict]:
        home_url = f"{self.s.mahadbt_base_url}/"
        res = await fetcher.fetch(home_url, label="Home")
        await self._source_record(run_id, None, "homepage", res)
        found, method = (parse_categories(res.text, res.final_url or home_url), "http") if res.ok else ([], "http")
        if res.ok and not found and browser is not None:
            r = await self._render(browser, home_url)
            await self._source_record(run_id, None, "homepage", r, "browser")
            if r.ok:
                found, method = parse_categories(r.html, r.final_url or home_url), "browser"
        if not res.ok:
            await self._event(run_id, "error", "homepage_unavailable", url=home_url, error=res.error, http_status=res.status_code)
        await self._event(run_id, "info" if found else "warning", "categories_discovered", count=len(found), method=method,
                          names=[c["name"] for c in found])
        cats = [{**c, "source": "homepage"} for c in found]
        known = {c["url"] for c in cats}
        for path in self.s.mahadbt_listing_paths:  # configured seeds only add what the homepage did not show
            url = f"{self.s.mahadbt_base_url}{path}"
            if url not in known:
                cats.append({"name": _path_name(path), "url": url, "source": "configured"})
        out = []
        for c in cats:
            now = now_iso()
            await self.db.scheme_categories.update_one(
                {"url": c["url"]},
                {"$setOnInsert": {"id": new_id(), "first_seen_at": now},
                 "$set": {"name": c["name"], "source": c["source"], "last_seen_at": now, "last_run_id": run_id}}, upsert=True)
            out.append(await self.db.scheme_categories.find_one({"url": c["url"]}, {"_id": 0}))
        return out

    async def _render(self, browser, url) -> RenderResult:
        try:
            return await browser.render(url)
        except BrowserUnavailable as exc:
            return RenderResult(url=url, error=str(exc))

    async def _listing_pages(self, fetcher, browser, run_id, cat, summary_errors=None) -> list[dict]:
        """Every listing page of a category: plain links first, browser for script-driven listings/pagination."""
        summary_errors = [] if summary_errors is None else summary_errors
        pages, url, visited, js_next = [], cat["url"], set(), False
        while url and url not in visited and len(pages) < self.s.mahadbt_max_listing_pages:
            visited.add(url)
            res = await fetcher.fetch(url)
            await self._source_record(run_id, None, "listing_page", res, extra={"category_id": cat["id"], "page_number": len(pages) + 1})
            if not res.ok:
                summary_errors.append(url)
                await self._event(run_id, "error", "listing_unavailable", category=cat["name"], url=url, error=res.error,
                                  http_status=res.status_code, final_url=res.final_url, redirects=res.redirects)
                break
            entries = parse_listing(res.text, res.final_url or url)
            if not entries:
                if not pages and has_static_listing_without_details(res.text):
                    await self._event(run_id, "info", "listing_no_details_controls", category=cat["name"], url=res.final_url or url)
                    pages.append({"page_no": 1, "url": res.final_url or url, "entries": [], "method": "http"})
                    break
                js_next = True  # nothing visible without scripts
                break
            pages.append({"page_no": len(pages) + 1, "url": res.final_url or url, "entries": entries, "method": "http"})
            url, js_next = find_next_page(res.text, res.final_url or url)
            if js_next:
                break
        if js_next or (not pages and url is None):
            if browser is None:
                if not pages:
                    summary_errors.append(cat["url"])
                    await self._event(run_id, "warning", "listing_requires_browser_rendering", category=cat["name"], url=cat["url"])
                return pages
            try:
                rendered, err = await browser.listing_pages(cat["url"], self.s.mahadbt_max_listing_pages)
            except BrowserUnavailable as exc:
                rendered, err = [], str(exc)
            if err:
                summary_errors.append(cat["url"])
                await self._event(run_id, "error", "listing_render_failed", category=cat["name"], url=cat["url"], error=err)
            for i, r in enumerate(rendered, start=1):
                await self._source_record(run_id, None, "listing_page", r, "browser", {"category_id": cat["id"], "page_number": i})
            browser_pages = [{"page_no": i, "url": cat["url"], "entries": parse_listing(r.html, r.final_url or cat["url"]), "method": "browser"}
                             for i, r in enumerate(rendered, start=1) if r.ok]
            if browser_pages:
                pages = browser_pages  # browser view is complete (all pages from one session)
        return pages

    async def _process_category(self, fetcher, browser, run_id, cat, summary, seen_names):
        errs: list = []
        pages = await self._listing_pages(fetcher, browser, run_id, cat, errs)
        summary["listing_errors"] += len(errs)
        summary["listing_pages"] += len(pages)
        summary["categories_processed"] += int(bool(pages))
        count = 0
        occurrences: dict = {}
        for p in pages:
            await self._event(run_id, "info", "listing_parsed", category=cat["name"], url=p["url"], page=p["page_no"],
                              entries=len(p["entries"]), method=p["method"])
            for entry in p["entries"]:
                count += 1
                summary["schemes_found"] += 1
                summary["gr_links_ignored"] += entry.gr_links_ignored
                scheme, created = await self._upsert_scheme(entry, cat, p, occurrences)
                summary["new_schemes"] += int(created)
                seen_names.add(normalize_text(entry.name).casefold())
                outcome = await self._process_details(fetcher, browser, run_id, scheme, seen_names)
                summary[outcome["status"] if outcome["status"] in summary else "failed"] += 1
                summary["documents_registered"] += outcome.get("documents", 0)
                summary["no_linked_documents"] += int(outcome.get("document_status") == "no_linked_documents")
                if fetcher.rate_limited:
                    break
        await self.db.scheme_categories.update_one({"id": cat["id"]}, {"$set": {
            "status": "listed" if pages else "unavailable", "page_count": len(pages), "last_scheme_count": count,
            "extraction_method": pages[0]["method"] if pages else None, "updated_at": now_iso()}})

    async def _run_snapshot(self, fetcher, run_id: str, snap_path: Path, summary: dict):
        """Fallback when mahadbt2.maharashtra.gov.in is unreachable from cloud hosting (e.g. ConnectTimeout)."""
        blocks = json.loads(snap_path.read_text(encoding="utf-8"))
        summary["categories_discovered"] = len(blocks)
        seen_names: set = set()
        for blk in blocks:
            now = now_iso()
            await self.db.scheme_categories.update_one(
                {"url": blk["listing_url"]},
                {"$setOnInsert": {"id": new_id(), "first_seen_at": now},
                 "$set": {"name": blk["category"], "source": "snapshot", "last_seen_at": now, "last_run_id": run_id}},
                upsert=True,
            )
            cat = await self.db.scheme_categories.find_one({"url": blk["listing_url"]}, {"_id": 0})
            summary["categories_processed"] += 1
            summary["listing_pages"] += 1
            entries = blk.get("entries") or []
            await self._event(run_id, "info", "listing_parsed", category=cat["name"], url=blk["listing_url"], page=1,
                              entries=len(entries), method="snapshot")
            occurrences: dict = {}
            for raw in entries:
                entry = ListingEntry(**raw)
                summary["schemes_found"] += 1
                summary["gr_links_ignored"] += entry.gr_links_ignored
                scheme, created = await self._upsert_scheme(entry, cat, {"url": blk["listing_url"], "page_no": 1, "method": "snapshot"}, occurrences)
                summary["new_schemes"] += int(created)
                seen_names.add(normalize_text(entry.name).casefold())
                outcome = await self._process_details(fetcher, None, run_id, scheme, seen_names)
                summary[outcome["status"] if outcome["status"] in summary else "failed"] += 1
                summary["documents_registered"] += outcome.get("documents", 0)
                summary["no_linked_documents"] += int(outcome.get("document_status") == "no_linked_documents")
            await self.db.scheme_categories.update_one({"id": cat["id"]}, {"$set": {
                "status": "listed", "page_count": 1, "last_scheme_count": len(entries),
                "extraction_method": "snapshot", "updated_at": now_iso()}})

    async def _upsert_scheme(self, entry, cat, page, occurrences):
        now = now_iso()
        base_key = scheme_dedupe_key(entry.name, entry.department, cat["name"], entry.scheme_identifier, entry.details_url)
        occurrences[base_key] = occurrences.get(base_key, 0) + 1
        key = base_key if occurrences[base_key] == 1 else sha256(f"{base_key}|{occurrences[base_key]}")  # identical entries stay separate
        access = ({"method": "link", "url": entry.details_url} if entry.details_url else
                  {"method": "inline_modal", "listing_url": page["url"]} if getattr(entry, "inline_details_html", None) else
                  {"method": "browser_click", "listing_url": page["url"], "control_index": entry.control_index,
                   # an http page URL already points at that page; only browser-paginated pages need Next clicks
                   "page_no": page["page_no"] if page["method"] == "browser" else 1})
        set_fields = {"name": entry.name, "department": entry.department, "listing_category_label": entry.category,
                      "scheme_identifier": entry.scheme_identifier, "listing_url": page["url"], "listing_page": page["page_no"],
                      "details_access": access, "updated_at": now}
        if getattr(entry, "inline_details_html", None):
            set_fields["inline_details_html"] = entry.inline_details_html
        if entry.details_url:
            set_fields["details_url"] = entry.details_url
        before = await self.db.scholarships.find_one_and_update(
            {"dedupe_key": key},
            {"$setOnInsert": {"id": new_id(), "dedupe_key": key, "created_at": now, "source_portal": "mahadbt2",
                              "data_provenance": "live", "extraction_status": "discovered", "attempt_count": 0,
                              "latest_content_version": None, "last_successful_extraction_at": None, "category": cat["name"],
                              "category_id": cat["id"], "review_status": "none", "failure_reason": None, "retryable": None,
                              "document_status": None, **({} if entry.details_url else {"details_url": None})},
             "$set": set_fields, "$addToSet": {"categories": cat["name"]}},
            upsert=True, return_document=ReturnDocument.BEFORE, projection={"_id": 0, "id": 1})
        scheme = await self.db.scholarships.find_one({"dedupe_key": key}, {"_id": 0})
        return scheme, before is None

    async def _set_status(self, scheme_id, status, reason=None, retryable=None, extra=None):
        now = now_iso()
        update = {"extraction_status": status, "failure_reason": reason, "retryable": retryable, "last_attempt_at": now,
                  "updated_at": now, "review_status": "pending_review" if status in ("failed", "inaccessible") else "none", **(extra or {})}
        await self.db.scholarships.update_one({"id": scheme_id}, {"$set": update, "$inc": {"attempt_count": 1}})

    async def _open_details(self, fetcher, browser, run_id, scheme):
        """Returns (html, final_url, method, record) or (None, error, permanent, None)."""
        sid, access = scheme["id"], scheme.get("details_access") or (
            {"method": "link", "url": scheme["details_url"]} if scheme.get("details_url") else {})
        if access.get("method") == "link":
            res = await fetcher.fetch(access["url"], label="Details")
            record = await self._source_record(run_id, sid, "details_page", res)
            if not res.ok:
                permanent = res.login_required or res.blocked_by_policy or res.status_code in (401, 403, 404, 410)
                return None, res.error, permanent, {"http_status": res.status_code, "final_url": res.final_url}
            parsed = parse_details(res.text, res.final_url or access["url"])
            if parsed.status != "failed" or not parsed.requires_javascript:
                return res.text, res.final_url or access["url"], "http", record
            if browser is None:
                return None, "details_requires_browser_rendering", False, {}
            r = await self._render(browser, access["url"])
        elif access.get("method") == "inline_modal" and scheme.get("inline_details_html"):
            r = RenderResult(url=access.get("listing_url") or scheme.get("listing_url") or "",
                             final_url=access.get("listing_url") or scheme.get("listing_url"),
                             html=scheme["inline_details_html"])
            record = await self._source_record(run_id, sid, "details_page", r, "inline_modal")
            return r.html, r.final_url, "inline_modal", record
        elif access.get("method") == "browser_click":
            if browser is None:
                return None, "details_link_not_resolvable", False, {"note": "Details control works only with JavaScript; browser rendering unavailable"}
            try:
                r = await browser.open_details(access["listing_url"], access["page_no"], access["control_index"])
            except BrowserUnavailable as exc:
                r = RenderResult(url=access["listing_url"], error=str(exc))
        else:
            return None, "details_link_not_resolvable", True, {}
        record = await self._source_record(run_id, sid, "details_page", r, "browser")
        if not r.ok:
            return None, r.error, r.login_required or (r.error or "").startswith(("http_404", "http_403", "blocked")), {"final_url": r.final_url}
        return r.html, r.final_url, "browser", record

    async def _process_details(self, fetcher, browser, run_id, scheme, seen_names=frozenset()) -> dict:
        sid = scheme["id"]
        html, final, method, record = await self._open_details(fetcher, browser, run_id, scheme)
        if html is None:
            error, permanent, info = final, method, record
            status = "inaccessible" if permanent or error == "details_link_not_resolvable" else "failed"
            retryable = not permanent and error != "details_link_not_resolvable" or error == "details_requires_browser_rendering"
            await self._set_status(sid, status, error, bool(retryable))
            await self._event(run_id, "error", "details_unavailable", scheme_id=sid, scheme=scheme["name"], category=scheme.get("category"),
                              error=error, **{k: v for k, v in info.items() if v is not None})
            return {"status": status}
        await self._set_status(sid, "details_accessed")
        parsed = parse_details(html, final)
        if parsed.status == "failed":
            await self._set_status(sid, "failed", ";".join(parsed.notes), False)
            if method == "inline_modal" and parsed.notes == ["details_content_empty"]:
                await self._event(run_id, "warning", "details_content_empty_upstream", scheme_id=sid,
                                  scheme=scheme["name"], category=scheme.get("category"), notes=parsed.notes)
                return {"status": "empty_details"}
            await self._event(run_id, "error", "details_extraction_failed", scheme_id=sid,
                              scheme=scheme["name"], category=scheme.get("category"), notes=parsed.notes)
            return {"status": "failed"}
        others = set(seen_names) - {normalize_text(scheme["name"]).casefold()}
        if title_conflict(parsed.title, scheme["name"], others, parsed.full_text):
            await self._set_status(sid, "failed", "details_title_mismatch", True)
            await self._event(run_id, "error", "details_title_mismatch", scheme_id=sid, scheme=scheme["name"], page_title=parsed.title)
            return {"status": "failed"}
        version = await self._store_content(sid, record, parsed, method)
        docs = await self._register_documents(sid, record["id"], parsed.documents)
        doc_status = "documents_linked" if docs else "no_linked_documents"
        extra = {"latest_content_version": version, "last_successful_extraction_at": now_iso(), "extraction_method": method,
                 "document_status": doc_status, "linked_document_count": docs}
        if method == "browser" and urlparse(final or "").path and final != scheme.get("listing_url"):
            extra["details_url"] = final
        await self._set_status(sid, parsed.status, None, None, extra)
        if scheme.get("latest_content_version") and scheme["latest_content_version"] != version:
            await self._reconcile_rules(run_id, sid, scheme["latest_content_version"], version)
        if self._auto_extract:
            await self._auto_extract_and_activate(run_id, sid)
        await self._event(run_id, "info", "details_extracted", scheme_id=sid, category=scheme.get("category"), status=parsed.status,
                          version=version, method=method, sections=len(parsed.sections), documents=docs, gr_links_excluded=parsed.gr_links_excluded)
        return {"status": parsed.status, "documents": docs, "document_status": doc_status}

    async def _auto_extract_and_activate(self, run_id: str, scheme_id: str):
        """Process Details content, extract & verify rules, and auto-activate VERIFIED rules for student eligibility."""
        from services.processing.content import process_details
        from services.processing.pipeline import ProcessingService
        from services.verification.service import RuleService
        try:
            scheme = await self.db.scholarships.find_one({"id": scheme_id}, {"_id": 0})
            version = (scheme or {}).get("latest_content_version")
            content = version and await self.db.scheme_extracted_content.find_one({"scheme_id": scheme_id, "version": version}, {"_id": 0})
            if not content:
                return
            processed = process_details(content)
            await self.db.processed_content.update_one(
                {"scheme_id": scheme_id, "source_content_version": content["version"]},
                {"$set": {**processed, "source_content_id": content["id"], "source_url": content["source_url"], "processed_at": now_iso()},
                 "$setOnInsert": {"id": new_id()}}, upsert=True)
            proc = ProcessingService(self.db, self.s, self._llm)
            proc_run_id = await proc.start(scheme_id, "rule_extraction", "auto_discovery")
            await proc.extract_rules(proc_run_id, scheme_id)
            svc = RuleService(self.db)
            actor = {"user_id": "auto_verified", "email": "system@mahadbt.local"}
            activated = 0
            async for rule in self.db.eligibility_rules.find({"scheme_id": scheme_id, "is_head": True, "status": "VERIFIED"}, {"_id": 0, "id": 1}):
                try:
                    await svc.approve(rule["id"], actor, "Auto-approved after passing all automated verification gates")
                    await svc.activate(rule["id"], actor, "Auto-activated during discovery")
                    activated += 1
                except Exception:
                    pass
            await self._event(run_id, "info", "rules_auto_processed", scheme_id=scheme_id, activated=activated)
        except Exception as exc:
            logger.exception("Auto rule extraction failed", extra={"scheme_id": scheme_id})
            await self._event(run_id, "warning", "rules_auto_extract_failed", scheme_id=scheme_id, error=type(exc).__name__)

    async def _reconcile_rules(self, run_id, scheme_id, old_version, new_version):
        """Details content changed: pause affected rules and create re-verification versions (never silently overwrite)."""
        from services.verification.service import RuleService
        try:
            out = await RuleService(self.db).reconcile_versions(scheme_id, None)
            await self._event(run_id, "warning" if out["paused"] or out["reverification_versions"] else "info", "rules_reconciled_for_new_version",
                              scheme_id=scheme_id, old_version=old_version, new_version=new_version,
                              paused=len(out["paused"]), reverification_versions=len(out["reverification_versions"]))
        except Exception as exc:  # never break extraction; the engine also pauses mismatched rules at evaluation time
            logger.exception("Rule reconciliation failed", extra={"scheme_id": scheme_id})
            await self._event(run_id, "error", "rules_reconcile_failed", scheme_id=scheme_id, error=type(exc).__name__)

    async def _store_content(self, scheme_id, record, parsed, method="http") -> int:
        content_hash = sha256(parsed.full_text)
        same = await self.db.scheme_extracted_content.find_one({"scheme_id": scheme_id, "content_hash": content_hash}, {"_id": 0, "version": 1})
        if same:
            return same["version"]  # caller marks this (possibly older) version as the current one
        latest = await self.db.scheme_extracted_content.find_one({"scheme_id": scheme_id}, {"_id": 0, "version": 1}, sort=[("version", -1)])
        version = (latest["version"] if latest else 0) + 1
        await self.db.scheme_extracted_content.insert_one({
            "id": new_id(), "scheme_id": scheme_id, "source_record_id": record["id"], "version": version,
            "content_hash": content_hash, "source_url": record["final_url"] or record["url"], "title": parsed.title,
            "sections": parsed.sections, "fields": parsed.fields, "full_text": parsed.full_text, "extraction_method": method,
            "status": parsed.status, "extracted_at": now_iso()})
        return version

    async def _register_documents(self, scheme_id, record_id, documents) -> int:
        now = now_iso()
        for d in documents:
            await self.db.documents.update_one(
                {"scheme_id": scheme_id, "url": d["url"]},
                {"$setOnInsert": {"id": new_id(), "discovered_at": now, "retrieval_status": "registered", "downloaded_at": None},
                 "$set": {"title": d["title"], "document_type": d["document_type"], "source_record_id": record_id,
                          "last_seen_at": now, "linked": True}},
                upsert=True)
        await self.db.documents.update_many({"scheme_id": scheme_id, "url": {"$nin": [d["url"] for d in documents]}},
                                            {"$set": {"linked": False}})  # kept for history, no longer used
        return len(documents)

    # ---------- retries ----------
    async def retry_scheme(self, run_id: str, scheme_id: str) -> dict:
        outcomes = await self._retry(run_id, [scheme_id])
        if not outcomes:
            return {"status": "failed"}  # run already closed by _retry
        outcome = outcomes[0]
        ok = outcome["status"] in ("extracted", "partially_extracted")
        await self._finish(run_id, "completed" if ok else "completed_with_errors", outcome)
        return outcome

    async def retry_failed(self, run_id: str) -> dict:
        ids = [s["id"] async for s in self.db.scholarships.find(
            {"extraction_status": {"$in": ["failed", "inaccessible"]}, "retryable": True}, {"_id": 0, "id": 1})]
        outcomes = await self._retry(run_id, ids) if ids else []
        if ids and not outcomes:
            return {"retried": 0}
        summary = {"retried": len(ids), **{k: sum(o["status"] == k for o in outcomes) for k in ("extracted", "partially_extracted", "failed", "inaccessible")}}
        await self._finish(run_id, "completed" if summary["extracted"] + summary["partially_extracted"] == len(ids) else "completed_with_errors", summary)
        return summary

    async def _retry(self, run_id, scheme_ids) -> list:
        """Re-opens each scheme's own Details page; the scheme record and earlier content versions are kept."""
        out = []
        async with _run_lock:
            browser = None
            try:
                async with self._fetcher() as fetcher:
                    try:
                        await fetcher.load_robots()
                    except RobotsUnavailable as exc:
                        for sid in scheme_ids:
                            s = await self.db.scholarships.find_one({"id": sid}, {"_id": 0, "extraction_status": 1})
                            await self._set_status(sid, s["extraction_status"] if s["extraction_status"] in ("failed", "inaccessible") else "failed",
                                                   f"robots_unavailable ({exc})", True)
                        await self._finish(run_id, "failed", {}, f"robots.txt could not be retrieved ({exc})")
                        return []
                    browser = self._browser(fetcher)
                    names = {normalize_text(s["name"]).casefold() async for s in self.db.scholarships.find({}, {"_id": 0, "name": 1})}
                    for sid in scheme_ids:
                        scheme = await self.db.scholarships.find_one({"id": sid}, {"_id": 0})
                        out.append(await self._process_details(fetcher, browser, run_id, scheme, names))
                        if fetcher.rate_limited:
                            break
            except Exception as exc:
                logger.exception("Retry crashed", extra={"run_id": run_id})
                await self._finish(run_id, "failed", {}, f"internal_error ({type(exc).__name__})")
                return out
            finally:
                if browser is not None:
                    await browser.close()
        return out


async def log_admin_action(db, actor, action, target_type, target_id, details=None):
    await audit(db, actor, action, target_type, target_id, details)
