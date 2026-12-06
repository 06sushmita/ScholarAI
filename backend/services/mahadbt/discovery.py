"""Discovery + Details-only extraction workflow for MahaDBT 2.0.

Listing page -> each scheme's "Details" control -> Details page -> versioned content + document metadata.
GR links are never followed; failures are recorded, never filled in.
"""
import asyncio
import logging
from typing import Optional

from pymongo import ReturnDocument

from config import Settings
from services.mahadbt.http_client import FetchResult, PoliteFetcher, RobotsUnavailable
from services.mahadbt.parser import parse_details, parse_listing
from utils.common import audit, new_id, now_iso, scheme_dedupe_key, sha256

logger = logging.getLogger("app.discovery")
MAX_EVENTS = 500
MAX_RAW_HTML = 2_000_000
_run_lock = asyncio.Lock()


class DiscoveryBusy(Exception):
    pass


class DiscoveryService:
    def __init__(self, db, settings: Settings, transport=None, sleep=asyncio.sleep):
        self.db, self.s, self._transport, self._sleep = db, settings, transport, sleep

    def _fetcher(self) -> PoliteFetcher:
        return PoliteFetcher(self.s, transport=self._transport, sleep=self._sleep)

    async def _event(self, run_id: str, level: str, event: str, **data):
        entry = {"at": now_iso(), "level": level, "event": event, **data}
        await self.db.discovery_logs.update_one({"id": run_id}, {"$push": {"events": {"$each": [entry], "$slice": -MAX_EVENTS}}})

    async def _source_record(self, run_id, scheme_id, source_type, res: FetchResult) -> dict:
        status = "success" if res.ok else "login_required" if res.login_required else "blocked_by_policy" if res.blocked_by_policy else "failed"
        doc = {
            "id": new_id(), "scheme_id": scheme_id, "run_id": run_id, "source_type": source_type, "url": res.url,
            "final_url": res.final_url, "http_status": res.status_code, "content_type": res.content_type,
            "status": status, "error": res.error, "attempts": res.attempts,
            "content_hash": sha256(res.text) if res.ok else None,
            "raw_html": res.text[:MAX_RAW_HTML] if res.ok else None, "retrieved_at": now_iso(),
        }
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

    async def run_discovery(self, run_id: str) -> dict:
        summary = {"listing_pages": 0, "schemes_found": 0, "new_schemes": 0, "extracted": 0, "partially_extracted": 0,
                   "failed": 0, "inaccessible": 0, "documents_registered": 0, "gr_links_ignored": 0}
        async with _run_lock:
            try:
                async with self._fetcher() as fetcher:
                    try:
                        robots = await fetcher.load_robots()
                        await self._event(run_id, "info", "robots_checked", result=robots)
                    except RobotsUnavailable as exc:
                        await self._event(run_id, "error", "robots_unavailable", error=str(exc))
                        await self._finish(run_id, "failed", summary, f"robots.txt could not be retrieved ({exc}); crawl stopped")
                        return summary
                    for path in self.s.mahadbt_listing_paths:
                        await self._process_listing(fetcher, run_id, f"{self.s.mahadbt_base_url}{path}", summary)
                        if fetcher.rate_limited:
                            await self._event(run_id, "warning", "rate_limited_stop")
                            break
            except Exception as exc:
                logger.exception("Discovery run crashed", extra={"run_id": run_id})
                await self._finish(run_id, "failed", summary, f"internal_error ({type(exc).__name__})")
                return summary
        errors = summary["failed"] + summary["inaccessible"]
        if summary["listing_pages"] == 0:
            await self._finish(run_id, "failed", summary, "No listing page could be retrieved")
        else:
            await self._finish(run_id, "completed_with_errors" if errors else "completed", summary)
        return summary

    async def _process_listing(self, fetcher, run_id, url, summary):
        res = await fetcher.fetch(url)
        await self._source_record(run_id, None, "listing_page", res)
        if not res.ok:
            await self._event(run_id, "error", "listing_unavailable", url=url, error=res.error, http_status=res.status_code,
                              final_url=res.final_url, redirects=res.redirects)
            return
        summary["listing_pages"] += 1
        entries = parse_listing(res.text, res.final_url or url)
        await self._event(run_id, "info", "listing_parsed", url=url, entries=len(entries))
        if not entries:
            await self._event(run_id, "warning", "no_details_entries_found", url=url,
                              note="No scheme entries with a Details control were found (layout may be script-rendered)")
        for entry in entries:
            summary["schemes_found"] += 1
            summary["gr_links_ignored"] += entry.gr_links_ignored
            scheme, created = await self._upsert_scheme(entry, url)
            summary["new_schemes"] += int(created)
            outcome = await self._process_details(fetcher, run_id, scheme)
            summary[outcome["status"] if outcome["status"] in summary else "failed"] += 1
            summary["documents_registered"] += outcome.get("documents", 0)
            if fetcher.rate_limited:
                return

    async def _upsert_scheme(self, entry, listing_url):
        now = now_iso()
        key = scheme_dedupe_key(entry.name, entry.department)
        before = await self.db.scholarships.find_one_and_update(
            {"dedupe_key": key},
            {"$setOnInsert": {"id": new_id(), "dedupe_key": key, "created_at": now, "source_portal": "mahadbt2",
                              "data_provenance": "live", "extraction_status": "discovered", "attempt_count": 0,
                              "latest_content_version": None, "last_successful_extraction_at": None,
                              "review_status": "none", "failure_reason": None, "retryable": None},
             "$set": {"name": entry.name, "department": entry.department, "category": entry.category,
                      "details_url": entry.details_url, "listing_url": listing_url, "updated_at": now}},
            upsert=True, return_document=ReturnDocument.BEFORE, projection={"_id": 0, "id": 1})
        scheme = await self.db.scholarships.find_one({"dedupe_key": key}, {"_id": 0})
        return scheme, before is None

    async def _set_status(self, scheme_id, status, reason=None, retryable=None, extra=None):
        now = now_iso()
        update = {"extraction_status": status, "failure_reason": reason, "retryable": retryable, "last_attempt_at": now,
                  "updated_at": now, "review_status": "pending_review" if status in ("failed", "inaccessible") else "none", **(extra or {})}
        await self.db.scholarships.update_one({"id": scheme_id}, {"$set": update, "$inc": {"attempt_count": 1}})

    async def _process_details(self, fetcher, run_id, scheme) -> dict:
        sid = scheme["id"]
        if not scheme.get("details_url"):
            await self._set_status(sid, "inaccessible", "details_link_not_resolvable", False)
            await self._event(run_id, "warning", "details_link_missing", scheme_id=sid, scheme=scheme["name"])
            return {"status": "inaccessible"}
        res = await fetcher.fetch(scheme["details_url"], label="Details")
        record = await self._source_record(run_id, sid, "details_page", res)
        if not res.ok:
            permanent = res.login_required or res.blocked_by_policy or res.status_code in (401, 403, 404, 410)
            status = "inaccessible" if permanent else "failed"
            await self._set_status(sid, status, res.error, not permanent)
            await self._event(run_id, "error", "details_unavailable", scheme_id=sid, scheme=scheme["name"],
                              error=res.error, http_status=res.status_code, final_url=res.final_url)
            return {"status": status}
        await self._set_status(sid, "details_accessed")
        parsed = parse_details(res.text, res.final_url or scheme["details_url"])
        if parsed.status == "failed":
            await self._set_status(sid, "failed", ";".join(parsed.notes), False)
            await self._event(run_id, "error", "details_extraction_failed", scheme_id=sid, notes=parsed.notes)
            return {"status": "failed"}
        version = await self._store_content(sid, record, parsed)
        docs = await self._register_documents(sid, record["id"], parsed.documents)
        await self._set_status(sid, parsed.status, None, None, {"latest_content_version": version,
                                                                "last_successful_extraction_at": now_iso()})
        await self._event(run_id, "info", "details_extracted", scheme_id=sid, status=parsed.status, version=version,
                          sections=len(parsed.sections), documents=docs, gr_links_excluded=parsed.gr_links_excluded)
        return {"status": parsed.status, "documents": docs}

    async def _store_content(self, scheme_id, record, parsed) -> int:
        content_hash = sha256(parsed.full_text)
        same = await self.db.scheme_extracted_content.find_one({"scheme_id": scheme_id, "content_hash": content_hash}, {"_id": 0, "version": 1})
        if same:
            return same["version"]  # caller marks this (possibly older) version as the current one
        latest = await self.db.scheme_extracted_content.find_one({"scheme_id": scheme_id}, {"_id": 0, "version": 1}, sort=[("version", -1)])
        version = (latest["version"] if latest else 0) + 1
        await self.db.scheme_extracted_content.insert_one({
            "id": new_id(), "scheme_id": scheme_id, "source_record_id": record["id"], "version": version,
            "content_hash": content_hash, "source_url": record["final_url"] or record["url"], "title": parsed.title,
            "sections": parsed.sections, "fields": parsed.fields, "full_text": parsed.full_text,
            "status": parsed.status, "extracted_at": now_iso()})
        return version

    async def _register_documents(self, scheme_id, record_id, documents) -> int:
        now = now_iso()
        for d in documents:
            await self.db.documents.update_one(
                {"scheme_id": scheme_id, "url": d["url"]},
                {"$setOnInsert": {"id": new_id(), "discovered_at": now, "retrieval_status": "registered", "downloaded_at": None},
                 "$set": {"title": d["title"], "document_type": d["document_type"], "source_record_id": record_id, "last_seen_at": now}},
                upsert=True)
        return len(documents)

    async def retry_scheme(self, run_id: str, scheme_id: str) -> dict:
        async with _run_lock:
            scheme = await self.db.scholarships.find_one({"id": scheme_id}, {"_id": 0})
            try:
                async with self._fetcher() as fetcher:
                    try:
                        await fetcher.load_robots()
                    except RobotsUnavailable as exc:
                        await self._set_status(scheme_id, scheme["extraction_status"] if scheme["extraction_status"] in ("failed", "inaccessible") else "failed",
                                               f"robots_unavailable ({exc})", True)
                        await self._finish(run_id, "failed", {}, f"robots.txt could not be retrieved ({exc})")
                        return {"status": "failed"}
                    outcome = await self._process_details(fetcher, run_id, scheme)
            except Exception as exc:
                logger.exception("Retry crashed", extra={"scheme_id": scheme_id})
                await self._finish(run_id, "failed", {}, f"internal_error ({type(exc).__name__})")
                return {"status": "failed"}
        ok = outcome["status"] in ("extracted", "partially_extracted")
        await self._finish(run_id, "completed" if ok else "completed_with_errors", outcome)
        return outcome


async def log_admin_action(db, actor, action, target_type, target_id, details=None):
    await audit(db, actor, action, target_type, target_id, details)
