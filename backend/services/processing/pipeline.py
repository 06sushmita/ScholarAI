"""Phase 2 orchestration: content processing, PDF processing and two-pass rule drafting.

Sources: the scheme's stored MahaDBT 2.0 Details content and PDFs linked from that Details page. Never GRs.
"""
import asyncio
import logging
import re

import llm as llm_module
from config import Settings
from services.mahadbt.http_client import PoliteFetcher, RobotsUnavailable
from services.processing.content import document_quality, extract_pdf, process_details
from utils.common import new_id, normalize_text, now_iso, sha256
from utils.source_policy import is_gr_link

logger = logging.getLogger("app.processing")
PROFILE_ATTRIBUTES = ["date_of_birth", "age", "gender", "state", "district", "taluka", "category", "subcategory", "religion",
                      "annual_family_income", "domicile_maharashtra", "education_level", "course", "institution", "university",
                      "admission_year", "academic_year", "current_year_of_study", "admission_type", "previous_exam_percentage",
                      "gap_years", "disability", "disability_percentage", "hostel_resident", "attendance_percentage",
                      "family_condition", "employment_status", "required_document", "renewal", "other"]
MAX_SOURCE_CHARS = 60_000
INCLUSIVE_WORDS = re.compile(r"\b(up ?to|not exceeding|not more than|maximum|at most|at least|minimum|not less than|or less|or more)\b", re.I)
STRICT_WORDS = re.compile(r"\b(below|less than|under|lower than|more than|above|greater than|exceeding)\b|पेक्षा\s+कमी", re.I)
UPPER_STRICT = re.compile(r"\b(below|less than|under|lower than)\b|पेक्षा\s+कमी", re.I)
UPPER_INCL = re.compile(r"\b(up ?to|not exceeding|not more than|maximum|at most|or less)\b", re.I)
LOWER_STRICT = re.compile(r"\b(more than|above|greater than|exceeding)\b", re.I)
LOWER_INCL = re.compile(r"\b(at least|minimum|not less than|or more)\b", re.I)
ANNUAL_WORDS = re.compile(r"\b(annual|annually|yearly|per annum|per year|p\.a\.)|वार्षिक", re.I)
NUMBER = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(lakhs?|lacs?|crores?|लाख)?", re.I)
_busy: set = set()


class ProcessingBusy(Exception):
    pass


def _norm(text: str) -> str:
    return normalize_text(text).casefold().replace("’", "'").replace("“", '"').replace("”", '"')


def operator_issues(quotation: str, operator: str) -> list:
    q, issues = quotation or "", []
    inclusive = bool(INCLUSIVE_WORDS.search(q))
    rest = INCLUSIVE_WORDS.sub(" ", q)  # "not exceeding" must not also count as strict "exceeding"
    strict = bool(STRICT_WORDS.search(rest))
    if operator in ("lte", "gte") and strict and not inclusive:
        issues.append("inclusive_operator_not_supported_by_wording")
    if operator in ("lt", "gt") and inclusive and not strict:
        issues.append("strict_operator_not_supported_by_wording")
    if operator in ("lt", "gt", "lte", "gte") and strict and inclusive:
        issues.append("boundary_wording_ambiguous")
    upper = bool(UPPER_STRICT.search(rest) or UPPER_INCL.search(q))
    lower = bool(LOWER_STRICT.search(rest) or LOWER_INCL.search(q))
    if (operator in ("lt", "lte") and lower and not upper) or (operator in ("gt", "gte") and upper and not lower):
        issues.append("operator_direction_not_supported_by_wording")
    if operator == "unclear":
        issues.append("operator_unclear")
    return issues


def quoted_numbers(quotation: str) -> set:
    out = set()
    for num, unit in NUMBER.findall(quotation or ""):
        try:
            n = float(num.replace(",", ""))
        except ValueError:
            continue
        u = (unit or "").lower()
        out.add(n * 10_000_000 if u.startswith("crore") else n * 100_000 if u and u[0] in "lल" else n)
    return out


def threshold_issues(quotation: str, operator: str, value) -> list:
    if operator not in ("lt", "lte", "gt", "gte") or not isinstance(value, (int, float)):
        return []
    return [] if any(abs(n - value) < 1e-6 for n in quoted_numbers(quotation)) else ["threshold_not_found_in_quotation"]


class ProcessingService:
    def __init__(self, db, settings: Settings, llm_service, transport=None, sleep=asyncio.sleep):
        self.db, self.s, self.llm, self._transport, self._sleep = db, settings, llm_service, transport, sleep

    async def start(self, scheme_id: str, kind: str, actor):
        if (scheme_id, kind) in _busy or await self.db.extraction_runs.find_one({"scheme_id": scheme_id, "kind": kind, "status": "running"}, {"_id": 1}):
            raise ProcessingBusy(f"A {kind.replace('_', ' ')} run is already in progress for this scheme")
        _busy.add((scheme_id, kind))
        run_id = new_id()
        await self.db.extraction_runs.insert_one({"id": run_id, "scheme_id": scheme_id, "kind": kind, "status": "running",
                                                  "triggered_by": actor, "llm_calls": [], "events": [], "error": None,
                                                  "started_at": now_iso(), "finished_at": None})
        return run_id

    async def _event(self, run_id, event, **data):
        await self.db.extraction_runs.update_one({"id": run_id}, {"$push": {"events": {"at": now_iso(), "event": event, **data}}})

    async def _finish(self, run_id, scheme_id, kind, status, error=None):
        _busy.discard((scheme_id, kind))
        await self.db.extraction_runs.update_one({"id": run_id}, {"$set": {"status": status, "error": error, "finished_at": now_iso()}})

    # ---------- content + PDFs ----------
    async def process_content(self, run_id: str, scheme_id: str, only_failed: bool = False):
        issues = False
        try:
            scheme = await self.db.scholarships.find_one({"id": scheme_id}, {"_id": 0})
            version = scheme.get("latest_content_version")
            content = version and await self.db.scheme_extracted_content.find_one({"scheme_id": scheme_id, "version": version}, {"_id": 0})
            if not content:
                await self._event(run_id, "details_content_missing")
                await self._finish(run_id, scheme_id, "content_processing", "failed", "No Details content has been extracted for this scheme")
                return
            processed = process_details(content)
            await self.db.processed_content.update_one(
                {"scheme_id": scheme_id, "source_content_version": content["version"]},
                {"$set": {**processed, "source_content_id": content["id"], "source_url": content["source_url"], "processed_at": now_iso()},
                 "$setOnInsert": {"id": new_id()}}, upsert=True)
            await self._event(run_id, "details_processed", status=processed["status"], issues=processed["quality"]["issues"])
            issues = processed["status"] != "processed"
            issues |= await self._process_documents(run_id, scheme, only_failed)
            await self._finish(run_id, scheme_id, "content_processing", "completed_with_issues" if issues else "completed")
        except Exception as exc:
            logger.exception("Content processing crashed", extra={"scheme_id": scheme_id})
            await self._finish(run_id, scheme_id, "content_processing", "failed", f"internal_error ({type(exc).__name__})")

    async def _process_documents(self, run_id, scheme, only_failed) -> bool:
        query = {"scheme_id": scheme["id"], "document_type": "pdf", "linked": {"$ne": False}}
        if only_failed:
            query["processing_status"] = {"$in": ["failed", None]}
        docs = await self.db.documents.find(query, {"_id": 0}).to_list(200)
        if not docs:
            return False
        issues = False
        async with PoliteFetcher(self.s, transport=self._transport, sleep=self._sleep) as fetcher:
            try:
                await fetcher.load_robots()
            except RobotsUnavailable as exc:
                for d in docs:
                    await self._set_doc(d, "failed", f"robots_unavailable ({exc})", retrieval="failed")
                await self._event(run_id, "robots_unavailable", error=str(exc))
                return True
            for d in docs:
                issues |= await self._process_document(run_id, fetcher, scheme, d)
        return issues

    async def _set_doc(self, d, status, error, retrieval=None, extra=None):
        update = {"processing_status": status, "processing_error": error, "processed_at": now_iso(), **(extra or {})}
        if retrieval:
            update["retrieval_status"] = retrieval
        await self.db.documents.update_one({"id": d["id"]}, {"$set": update})

    async def _process_document(self, run_id, fetcher, scheme, d) -> bool:
        if is_gr_link(d["url"], d.get("title") or ""):
            await self._set_doc(d, "failed", "gr_document_excluded_by_policy")
            return True
        res = await fetcher.fetch(d["url"], label=d.get("title") or "")
        if res.status_code != 200 or res.error:
            permanent = res.blocked_by_policy or res.status_code in (401, 403, 404, 410)
            await self._set_doc(d, "failed", res.error or f"http_{res.status_code}", retrieval="inaccessible" if permanent else "failed")
            await self._event(run_id, "document_download_failed", document_id=d["id"], error=res.error)
            return True
        content_hash = sha256(res.content.hex()) if res.content else None
        dupes = await self.db.documents.count_documents({"scheme_id": scheme["id"], "content_hash": content_hash, "id": {"$ne": d["id"]}}) if content_hash else 0
        result = extract_pdf(res.content)
        quality = document_quality(d, scheme, dupes)
        latest = await self.db.document_pages.find_one({"document_id": d["id"]}, {"_id": 0, "extraction_version": 1}, sort=[("extraction_version", -1)])
        version = (latest["extraction_version"] if latest else 0) + 1
        now = now_iso()
        if result["pages"]:
            await self.db.document_pages.insert_many([{"id": new_id(), "document_id": d["id"], "scheme_id": scheme["id"],
                                                       "extraction_version": version, "extracted_at": now, **p} for p in result["pages"]])
        status = "requires_manual_review" if "duplicate_document_content" in quality and result["status"] == "processed" else result["status"]
        await self._set_doc(d, status, result["error"], retrieval="downloaded", extra={
            "downloaded_at": now, "content_hash": content_hash, "page_count": result.get("page_count"),
            "pdf_title": result.get("pdf_title"), "pages_with_text": sum(p["has_text"] for p in result["pages"]),
            "latest_extraction_version": version if result["pages"] else None, "quality_issues": quality, "final_url": res.final_url})
        await self._event(run_id, "document_processed", document_id=d["id"], status=status, pages=len(result["pages"]))
        return status != "processed"

    # ---------- rule extraction ----------
    async def build_segments(self, scheme_id: str) -> list:
        segments, total = [], 0
        processed = await self.db.processed_content.find_one({"scheme_id": scheme_id}, {"_id": 0}, sort=[("source_content_version", -1)])
        if processed:
            for s in processed["sections"]:
                if s["normalized_text"]:
                    segments.append({"ref": f"D{s['index']}", "source_type": "details_page", "source_url": processed["source_url"],
                                     "heading": s["heading"], "page_number": None, "text": s["original_text"],
                                     "content_version": processed["source_content_version"]})
        docs = await self.db.documents.find({"scheme_id": scheme_id, "latest_extraction_version": {"$ne": None},
                                             "processing_status": {"$in": ["processed", "partially_processed"]}}, {"_id": 0}).to_list(100)
        for di, d in enumerate(docs):
            pages = await self.db.document_pages.find({"document_id": d["id"], "extraction_version": d["latest_extraction_version"], "has_text": True},
                                                      {"_id": 0}).sort("page_number", 1).to_list(500)
            for p in pages:
                segments.append({"ref": f"P{di}.{p['page_number']}", "source_type": "pdf", "source_url": d["url"],
                                 "heading": d.get("title"), "page_number": p["page_number"], "text": p["text"], "document_id": d["id"]})
        trimmed = []
        for s in segments:
            if total + len(s["text"]) > MAX_SOURCE_CHARS:
                break
            total += len(s["text"])
            trimmed.append(s)
        return trimmed

    async def extract_rules(self, run_id: str, scheme_id: str):
        kind = "rule_extraction"
        try:
            scheme = await self.db.scholarships.find_one({"id": scheme_id}, {"_id": 0})
            segments = await self.build_segments(scheme_id)
            if not segments:
                await self._finish(run_id, scheme_id, kind, "failed", "No processed Details content or PDF text available; run content processing first")
                return
            by_ref = {s["ref"]: s for s in segments}
            candidates, meta1 = await llm_module.extract_candidate_conditions(self.llm, scheme["name"], segments, PROFILE_ATTRIBUTES)
            await self.db.extraction_runs.update_one({"id": run_id}, {"$push": {"llm_calls": meta1}})
            latest = await self.db.scholarship_rules.find_one({"scheme_id": scheme_id}, {"_id": 0, "version": 1}, sort=[("version", -1)])
            version = (latest["version"] if latest else 0) + 1
            now = now_iso()
            cand_docs = []
            for i, c in enumerate(candidates):
                seg = by_ref.get(c.get("source_ref"))
                verified = bool(seg and c.get("quotation") and _norm(c["quotation"]) in _norm(seg["text"]))
                cand_docs.append({**{k: c.get(k) for k in ("condition_name", "category", "original_wording", "normalized_interpretation",
                                                           "student_attribute", "operator", "value", "unit", "value_basis", "original_amount",
                                                           "mandatory", "section_heading", "quotation", "confidence", "uncertainty_notes", "source_ref")},
                                  "id": new_id(), "index": i, "scheme_id": scheme_id, "extraction_run_id": run_id, "extraction_version": version,
                                  "source_type": seg["source_type"] if seg else None, "source_url": seg["source_url"] if seg else None,
                                  "page_number": seg["page_number"] if seg else None, "quotation_verified": verified, "created_at": now})
            if cand_docs:
                await self.db.candidate_conditions.insert_many([dict(c) for c in cand_docs])
            await self._event(run_id, "pass1_completed", candidates=len(cand_docs), unverified=sum(not c["quotation_verified"] for c in cand_docs))
            rules, unmapped = [], []
            if candidates:
                drafted, meta2 = await llm_module.verify_and_draft_rules(self.llm, scheme["name"], segments, candidates, PROFILE_ATTRIBUTES)
                await self.db.extraction_runs.update_one({"id": run_id}, {"$push": {"llm_calls": meta2}})
                rules, unmapped = self._post_validate(drafted, cand_docs, by_ref)
            await self._store_drafts(run_id, scheme, version, rules, unmapped, segments, now)
            await self._finish(run_id, scheme_id, kind, "completed_with_issues" if unmapped or any(r["verification_status"] != "verified" for r in rules) else "completed")
        except llm_module.LLMError as exc:
            await self._finish(run_id, scheme_id, kind, "failed", f"{exc.code}: {exc}")
        except Exception as exc:
            logger.exception("Rule extraction crashed", extra={"scheme_id": scheme_id})
            await self._finish(run_id, scheme_id, kind, "failed", f"internal_error ({type(exc).__name__})")

    def _post_validate(self, drafted, cand_docs, by_ref):
        """Deterministic checks the LLM cannot override."""
        rules, unmapped, used = [], [], set()
        for r in drafted["rules"]:
            if not isinstance(r, dict):
                continue
            idx = r.get("candidate_index")
            cand = cand_docs[idx] if isinstance(idx, int) and 0 <= idx < len(cand_docs) else None
            seg = by_ref.get(r.get("source_ref")) or (by_ref.get(cand["source_ref"]) if cand else None)
            quote = r.get("quotation") or (cand or {}).get("quotation")
            base = {"candidate_index": idx, "quotation": quote, "source_ref": r.get("source_ref"),
                    "source_type": seg["source_type"] if seg else None, "source_url": seg["source_url"] if seg else None,
                    "page_number": seg["page_number"] if seg else None, "section_heading": seg["heading"] if seg else None}
            if cand is None or seg is None or not quote or _norm(quote) not in _norm(seg["text"]):
                used.add(idx)
                unmapped.append({**base, "description": r.get("rule_name") or "Rule draft", "reason": "unsupported_by_source",
                                 "details": "Quotation not found verbatim in the cited source segment"})
                continue
            issues = list(r.get("issues") or [])
            if r.get("operator") not in llm_module.OPERATORS:
                issues.append("invalid_operator")
            if r.get("student_attribute") not in PROFILE_ATTRIBUTES:
                issues.append("unknown_student_attribute")
            issues += operator_issues(quote, r.get("operator"))
            issues += threshold_issues(quote, r.get("operator"), r.get("expected_value"))
            if not cand.get("quotation_verified"):
                issues.append("candidate_quotation_unverified")
            if r.get("operator") in ("lt", "lte", "gt", "gte") and not isinstance(r.get("expected_value"), (int, float)):
                issues.append("non_numeric_threshold")
            if r.get("student_attribute") == "annual_family_income" and not ANNUAL_WORDS.search(quote):
                issues.append("income_period_not_confirmed_annual")
            if r.get("mandatory") not in llm_module.MANDATORY or r.get("mandatory") == "unclear":
                issues.append("mandatory_status_unclear")
            used.add(idx)
            rules.append({**base, "id": new_id(), **{k: r.get(k) for k in ("rule_name", "description", "student_attribute", "operator",
                                                                          "expected_value", "data_type", "mandatory", "applicability")},
                          "candidate_id": cand["id"], "original_amount": cand.get("original_amount"), "value_basis": cand.get("value_basis"),
                          "unit": cand.get("unit"), "issues": sorted(set(issues)),
                          "verification_status": "verified" if r.get("verification_status") == "verified" and not issues else "needs_manual_verification"})
        for u in drafted["unmapped"]:
            if not isinstance(u, dict):
                continue
            seg = by_ref.get(u.get("source_ref"))
            unmapped.append({"candidate_index": u.get("candidate_index"), "description": u.get("description"), "quotation": u.get("quotation"),
                             "source_ref": u.get("source_ref"), "source_type": seg["source_type"] if seg else None,
                             "source_url": seg["source_url"] if seg else None, "page_number": seg["page_number"] if seg else None,
                             "section_heading": seg["heading"] if seg else None,
                             "reason": u.get("reason") if u.get("reason") in llm_module.UNMAPPED_REASONS else "other", "details": None})
            used.add(u.get("candidate_index"))
        for c in cand_docs:  # never silently drop a candidate
            if c["index"] not in used:
                unmapped.append({"candidate_index": c["index"], "description": c.get("condition_name"), "quotation": c.get("quotation"),
                                 "source_ref": c.get("source_ref"), "source_type": c["source_type"], "source_url": c["source_url"],
                                 "page_number": c["page_number"], "section_heading": c.get("section_heading"),
                                 "reason": "other", "details": "Candidate not addressed in verification pass"})
        return rules, unmapped

    async def _store_drafts(self, run_id, scheme, version, rules, unmapped, segments, now):
        content_versions = sorted({s["content_version"] for s in segments if s.get("content_version")})
        await self.db.scholarship_rules.insert_one({
            "id": new_id(), "scheme_id": scheme["id"], "version": version, "status": "draft", "conditions": rules,
            "extraction_run_id": run_id, "source_content_id": None, "source_content_versions": content_versions,
            "source_segments": [{k: s.get(k) for k in ("ref", "source_type", "source_url", "page_number", "heading")} for s in segments],
            "unmapped_count": len(unmapped), "approved_by": None, "approved_at": None, "created_at": now, "updated_at": now})
        if unmapped:
            await self.db.unmapped_conditions.insert_many([{**u, "id": new_id(), "scheme_id": scheme["id"], "extraction_run_id": run_id,
                                                            "extraction_version": version, "status": "open", "created_at": now} for u in unmapped])
        await self._event(run_id, "drafts_stored", version=version, rules=len(rules), unmapped=len(unmapped))
