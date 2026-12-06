"""Phase 3 rule verification workflow: AI drafts -> 7 gates -> admin approval -> ACTIVE, with full version history.

Every transition is atomic on the expected current status and written to rule_audit (+ the global audit_logs).
"""
import asyncio
import logging
from typing import Optional

from pymongo import ReturnDocument

from services.verification.gates import compare_rules, norm, run_gates, source_text, status_from_gates
from utils.common import audit, new_id, now_iso

logger = logging.getLogger("app.verification")

RULE_STATUSES = ["AI_DRAFT", "VERIFICATION_PENDING", "VERIFIED", "REJECTED", "NEEDS_MANUAL_REVIEW", "CONFLICT_DETECTED",
                 "ADMIN_APPROVED", "ACTIVE", "INACTIVE", "SUPERSEDED"]
VERIFIABLE = ["AI_DRAFT", "VERIFICATION_PENDING", "VERIFIED", "NEEDS_MANUAL_REVIEW", "CONFLICT_DETECTED"]
REVIEWABLE = ["AI_DRAFT", "VERIFICATION_PENDING", "VERIFIED", "NEEDS_MANUAL_REVIEW", "CONFLICT_DETECTED", "ADMIN_APPROVED"]
LIVE_PEERS = ["VERIFIED", "NEEDS_MANUAL_REVIEW", "CONFLICT_DETECTED", "ADMIN_APPROVED", "ACTIVE"]
EDITABLE_FIELDS = ("rule_name", "description", "attribute", "operator", "value", "unit", "value_basis", "mandatory", "applicability",
                   "quotation", "section_heading", "page_number")
MANDATORY_MAP = {"mandatory": True, "optional": False}
MAX_PEER_SCHEMES, MAX_PEER_PAGES = 2000, 20000
_activation_locks: dict = {}  # per-scheme; the backend runs a single worker process


class RuleError(Exception):
    def __init__(self, message: str, status_code: int = 409):
        super().__init__(message)
        self.status_code = status_code


class RuleService:
    def __init__(self, db):
        self.db = db

    # ---------- audit ----------
    async def _audit(self, rule, action, actor, from_status=None, to_status=None, note=None, details=None):
        now = now_iso()
        await self.db.rule_audit.insert_one({
            "id": new_id(), "rule_id": rule["id"], "rule_key": rule["rule_key"], "scheme_id": rule["scheme_id"], "version": rule["version"],
            "action": action, "from_status": from_status, "to_status": to_status, "actor": (actor or {}).get("user_id") or "system",
            "actor_email": (actor or {}).get("email"), "note": note, "details": details, "at": now})
        await audit(self.db, (actor or {}).get("user_id"), f"rule.{action}", "eligibility_rule", rule["id"],
                    {"scheme_id": rule["scheme_id"], "rule_key": rule["rule_key"], "version": rule["version"], "from": from_status, "to": to_status})

    async def get(self, rule_id) -> dict:
        rule = await self.db.eligibility_rules.find_one({"id": rule_id}, {"_id": 0})
        if rule is None:
            raise RuleError("Rule not found", 404)
        return rule

    async def _transition(self, rule_id, allowed, update, actor, action, note=None, details=None, extra_filter=None):
        before = await self.get(rule_id)
        flt = {"id": rule_id, "status": {"$in": allowed}, **(extra_filter or {})}
        update.setdefault("$set", {})["updated_at"] = now_iso()
        after = await self.db.eligibility_rules.find_one_and_update(flt, update, projection={"_id": 0}, return_document=ReturnDocument.AFTER)
        if after is None:
            raise RuleError(f"Not allowed while the rule is {before['status']}")
        await self._audit(after, action, actor, before["status"], after["status"], note, details)
        return after

    # ---------- import AI drafts ----------
    async def import_drafts(self, scheme_id: str, actor, draft_version: Optional[int] = None) -> dict:
        scheme = await self.db.scholarships.find_one({"id": scheme_id}, {"_id": 0})
        if scheme is None:
            raise RuleError("Scheme not found", 404)
        q = {"scheme_id": scheme_id} | ({"version": draft_version} if draft_version else {})
        draft = await self.db.scholarship_rules.find_one(q, {"_id": 0}, sort=[("version", -1)])
        if draft is None:
            raise RuleError("No AI rule drafts exist for this scheme; run rule extraction first", 404)
        versions = draft.get("source_content_versions") or []
        content_version = max(versions) if versions else scheme.get("latest_content_version")
        content = await self.db.scheme_extracted_content.find_one({"scheme_id": scheme_id, "version": content_version}, {"_id": 0}) if content_version else None
        imported, skipped = [], 0
        for r in draft.get("conditions") or []:
            if await self.db.eligibility_rules.count_documents({"origin.draft_rule_id": r.get("id"), "origin.draft_set_id": draft["id"]}, limit=1):
                skipped += 1
                continue
            cand = await self.db.candidate_conditions.find_one({"id": r.get("candidate_id")}, {"_id": 0}) if r.get("candidate_id") else None
            ev = {"source_type": r.get("source_type"), "source_url": r.get("source_url"), "quotation": r.get("quotation"),
                  "section_heading": r.get("section_heading"), "page_number": r.get("page_number"), "source_ref": r.get("source_ref")}
            if r.get("source_type") == "pdf":
                doc = await self.db.documents.find_one({"scheme_id": scheme_id, "url": r.get("source_url")}, {"_id": 0})
                ev |= {"document_id": doc["id"] if doc else None, "document_extraction_version": (doc or {}).get("latest_extraction_version"),
                       "document_content_hash": (doc or {}).get("content_hash"), "source_record_id": (doc or {}).get("source_record_id"),
                       "source_content_version": None, "source_content_id": None}
            else:
                ev |= {"source_content_version": content_version, "source_content_id": (content or {}).get("id"),
                       "source_record_id": (content or {}).get("source_record_id"), "document_id": None}
            rule = self._new_rule(scheme, {
                "rule_name": r.get("rule_name"), "description": r.get("description"),
                "condition": {"attribute": r.get("student_attribute"), "operator": r.get("operator"), "value": r.get("expected_value"),
                              "data_type": r.get("data_type"), "unit": r.get("unit"), "value_basis": r.get("value_basis"),
                              "mandatory": MANDATORY_MAP.get(r.get("mandatory")), "applicability": r.get("applicability"),
                              "original_wording": (cand or {}).get("original_wording"), "original_amount": r.get("original_amount")},
                "evidence": ev,
                "origin": {"created_from": "ai_draft", "draft_set_id": draft["id"], "draft_set_version": draft["version"],
                           "draft_rule_id": r.get("id"), "candidate_id": r.get("candidate_id"), "extraction_run_id": draft.get("extraction_run_id"),
                           "ai_issues": r.get("issues") or [], "ai_verification_status": r.get("verification_status"), "previous_rule_id": None},
            }, actor)
            await self.db.eligibility_rules.insert_one(dict(rule))
            await self._audit(rule, "imported_from_ai_draft", actor, None, "AI_DRAFT", details={"draft_set_version": draft["version"]})
            imported.append(rule["id"])
        for rid in imported:
            await self.verify(rid, actor)
        return {"draft_set_id": draft["id"], "draft_set_version": draft["version"], "imported": len(imported), "skipped_existing": skipped,
                "rule_ids": imported}

    async def import_all_drafts(self, actor) -> dict:
        """Import unimported latest AI rule drafts across all schemes into eligibility_rules and run verification gates."""
        scheme_ids = await self.db.scholarship_rules.distinct("scheme_id")
        total_imported, total_skipped, schemes_processed = 0, 0, 0
        for sid in scheme_ids:
            if not sid or not await self.db.scholarships.count_documents({"id": sid}, limit=1):
                continue
            res = await self.import_drafts(sid, actor)
            total_imported += res["imported"]
            total_skipped += res["skipped_existing"]
            if res["imported"] > 0:
                schemes_processed += 1
        return {"imported": total_imported, "skipped_existing": total_skipped, "schemes_processed": schemes_processed}

    async def count_unimported_draft_schemes(self) -> int:
        """Count schemes whose latest AI rule draft has conditions not yet imported into eligibility_rules."""
        scheme_ids = await self.db.scholarship_rules.distinct("scheme_id")
        count = 0
        for sid in scheme_ids:
            if not sid:
                continue
            draft = await self.db.scholarship_rules.find_one({"scheme_id": sid}, {"_id": 0, "id": 1, "conditions": 1}, sort=[("version", -1)])
            conds = (draft or {}).get("conditions") or []
            if not conds:
                continue
            for r in conds:
                if not await self.db.eligibility_rules.count_documents({"origin.draft_rule_id": r.get("id"), "origin.draft_set_id": draft["id"]}, limit=1):
                    count += 1
                    break
        return count

    def _new_rule(self, scheme, fields, actor, rule_key=None, version=1) -> dict:
        now = now_iso()
        return {"id": new_id(), "rule_key": rule_key or new_id(), "version": version, "is_head": True, "scheme_id": scheme["id"],
                "scheme_snapshot": {k: scheme.get(k) for k in ("name", "category", "department")},
                "data_provenance": scheme.get("data_provenance"), "status": "AI_DRAFT", "verification_status": "not_run", "gates": [],
                "approval": None, "reverification_required": False, "paused_reason": None, "correction_request": None,
                "superseded_by": None, "conflict_ids": [], "created_by": (actor or {}).get("user_id") or "system", "created_at": now,
                "updated_at": now, **fields}

    # ---------- gates ----------
    async def load_context(self, rule) -> dict:
        ev, db = rule["evidence"], self.db
        ctx = {"scheme": await db.scholarships.find_one({"id": rule["scheme_id"]}, {"_id": 0, "dedupe_key": 0})}
        if ev.get("source_type") == "details_page":
            if ev.get("source_content_id"):
                ctx["content"] = await db.scheme_extracted_content.find_one({"id": ev["source_content_id"]}, {"_id": 0})
            elif ev.get("source_content_version"):
                ctx["content"] = await db.scheme_extracted_content.find_one({"scheme_id": rule["scheme_id"], "version": ev["source_content_version"]}, {"_id": 0})
            if ctx.get("content") and ctx["content"].get("version") != ev.get("source_content_version"):
                ctx["content"] = None
            if ev.get("source_record_id"):
                ctx["source_record"] = await db.scheme_source_records.find_one({"id": ev["source_record_id"]}, {"_id": 0, "raw_html": 0})
        elif ev.get("source_type") == "pdf" and ev.get("document_id"):
            doc = await db.documents.find_one({"id": ev["document_id"]}, {"_id": 0})
            ctx["document"] = doc
            if doc:
                pages = await db.document_pages.find({"document_id": doc["id"], "extraction_version": ev.get("document_extraction_version")},
                                                     {"_id": 0, "page_number": 1, "text": 1}).to_list(2000)
                ctx["pages"] = {p["page_number"]: p.get("text") or "" for p in pages}
                if doc.get("source_record_id"):
                    ctx["document_source_record"] = await db.scheme_source_records.find_one({"id": doc["source_record_id"]}, {"_id": 0, "raw_html": 0})
        if (rule.get("origin") or {}).get("draft_set_id"):
            ctx["draft_set"] = await db.scholarship_rules.find_one({"id": rule["origin"]["draft_set_id"]}, {"_id": 0, "id": 1, "scheme_id": 1})
        q = norm(ev.get("quotation"))
        own = norm(source_text(rule, ctx)) + " " + norm("\n".join((ctx.get("pages") or {}).values()))
        if q and len(q) >= 12 and q not in own:
            ctx["quote_in_other_scheme"] = await self._quote_elsewhere(rule["scheme_id"], q)
        ctx["peer_rules"] = await db.eligibility_rules.find({"scheme_id": rule["scheme_id"], "is_head": True, "status": {"$in": LIVE_PEERS},
                                                             "id": {"$ne": rule["id"]}}, {"_id": 0, "gates": 0}).to_list(1000)
        ctx["peer_rules"] += await db.eligibility_rules.find({"scheme_id": rule["scheme_id"], "is_head": False, "status": "ACTIVE",
                                                              "rule_key": {"$ne": rule["rule_key"]}}, {"_id": 0, "gates": 0}).to_list(1000)
        ctx["dismissed_pairs"] = {frozenset(c["rule_keys"]) async for c in db.rule_conflicts.find({"scheme_id": rule["scheme_id"], "status": "dismissed"}, {"_id": 0, "rule_keys": 1})}
        return ctx

    async def _quote_elsewhere(self, scheme_id, q) -> Optional[str]:
        """Only runs when the quote is NOT in the rule's own source. Checks the current Details version of other schemes in the
        same category (where similar schemes live) plus their linked PDF pages; bounded for portal-scale data."""
        scheme = await self.db.scholarships.find_one({"id": scheme_id}, {"_id": 0, "category": 1})
        peers = await self.db.scholarships.find({"id": {"$ne": scheme_id}, "category": (scheme or {}).get("category")},
                                                {"_id": 0, "id": 1, "latest_content_version": 1}).to_list(MAX_PEER_SCHEMES)
        keys = [{"scheme_id": p["id"], "version": p["latest_content_version"]} for p in peers if p.get("latest_content_version")]
        if not keys:
            return None
        async for c in self.db.scheme_extracted_content.find({"$or": keys}, {"_id": 0, "scheme_id": 1, "full_text": 1, "sections": 1}):
            if q in norm(c.get("full_text") or " ".join(s.get("text") or "" for s in c.get("sections") or [])):
                return c["scheme_id"]
        async for p in self.db.document_pages.find({"scheme_id": {"$in": [k["scheme_id"] for k in keys]}, "has_text": True},
                                                   {"_id": 0, "scheme_id": 1, "text": 1}).limit(MAX_PEER_PAGES):
            if q in norm(p.get("text")):
                return p["scheme_id"]
        return None

    async def verify(self, rule_id: str, actor, allow=None) -> dict:
        rule = await self._transition(rule_id, allow or VERIFIABLE, {"$set": {"status": "VERIFICATION_PENDING"}}, actor, "verification_started")
        try:
            ctx = await self.load_context(rule)
            gates = run_gates(rule, ctx)
        except Exception as exc:
            logger.exception("Gate run crashed", extra={"rule_id": rule_id})
            return await self._transition(rule_id, ["VERIFICATION_PENDING"], {"$set": {"status": "NEEDS_MANUAL_REVIEW", "verification_status": "error"}},
                                          actor, "verification_error", details={"error": type(exc).__name__})
        status = status_from_gates(gates)
        admin_flag = (rule.get("correction_request") or {}).get("open") or rule.get("admin_review_flag")
        if status == "VERIFIED" and admin_flag:  # an administrator's review request is never cleared by automatic checks
            status = "NEEDS_MANUAL_REVIEW"
        vstatus = {"VERIFIED": "passed", "REJECTED": "failed", "CONFLICT_DETECTED": "conflict", "NEEDS_MANUAL_REVIEW": "needs_review"}[status]
        if admin_flag and status == "NEEDS_MANUAL_REVIEW" and not any(g["result"] == "review" for g in gates):
            vstatus = "needs_review"
        upd = {"status": status, "verification_status": vstatus, "gates": gates, "gates_run_at": now_iso(),
               "gate_summary": {r: sum(g["result"] == r for g in gates) for r in ("pass", "fail", "review", "conflict", "pending")},
               "rejected_by": "verification_gates" if status == "REJECTED" else None}
        after = await self._transition(rule_id, ["VERIFICATION_PENDING"], {"$set": upd}, actor, "verification_completed",
                                       details={"issues": {str(g["gate"]): g["issues"] for g in gates if g["issues"]}})
        await self._sync_conflicts(after, gates[5], actor)
        return after

    async def _sync_conflicts(self, rule, gate6, actor):
        if rule["status"] == "REJECTED":  # a rule that failed other gates never flags its peers
            return
        for rel in gate6["details"].get("related_rules") or []:
            if rel["level"] != "conflict":
                continue
            keys = sorted([rule["rule_key"], rel["rule_key"]])
            existing = await self.db.rule_conflicts.find_one({"scheme_id": rule["scheme_id"], "rule_keys": keys, "status": "open"}, {"_id": 0})
            now = now_iso()
            if existing:
                await self.db.rule_conflicts.update_one({"id": existing["id"]}, {"$set": {"rule_ids": sorted({rule["id"], rel["rule_id"]}), "kind": rel["kind"], "updated_at": now}})
                cid = existing["id"]
            else:
                cid = new_id()
                await self.db.rule_conflicts.insert_one({"id": cid, "scheme_id": rule["scheme_id"], "rule_keys": keys,
                                                         "rule_ids": sorted({rule["id"], rel["rule_id"]}), "attribute": rule["condition"].get("attribute"),
                                                         "kind": rel["kind"], "source_types": sorted({rule["evidence"].get("source_type") or "", rel.get("other_source_type") or ""}),
                                                         "status": "open", "resolution": None, "created_at": now, "updated_at": now})
            for rid in (rule["id"], rel["rule_id"]):
                await self.db.eligibility_rules.update_one({"id": rid}, {"$addToSet": {"conflict_ids": cid}})
            peer = await self.db.eligibility_rules.find_one({"id": rel["rule_id"]}, {"_id": 0})
            if peer and peer["status"] in ("VERIFIED", "NEEDS_MANUAL_REVIEW", "ADMIN_APPROVED"):
                await self._transition(peer["id"], [peer["status"]], {"$set": {"status": "CONFLICT_DETECTED", "verification_status": "conflict"}},
                                       actor, "conflict_detected", details={"conflict_id": cid, "with_rule_id": rule["id"]})

    async def verify_scheme(self, scheme_id, actor) -> dict:
        ids = [r["id"] async for r in self.db.eligibility_rules.find({"scheme_id": scheme_id, "is_head": True, "status": {"$in": VERIFIABLE}}, {"_id": 0, "id": 1})]
        out = {}
        for rid in ids:
            out[rid] = (await self.verify(rid, actor))["status"]
        return {"verified": len(ids), "statuses": out}

    # ---------- admin actions ----------
    async def approve(self, rule_id, actor, note=None, manual_verification=False) -> dict:
        rule = await self.get(rule_id)
        if not rule.get("is_head"):
            raise RuleError("Only the latest version of a rule can be approved")
        if rule["status"] == "VERIFIED":
            pass
        elif rule["status"] == "NEEDS_MANUAL_REVIEW":
            if not manual_verification or not note or len(note.strip()) < 10:
                raise RuleError("This rule needs manual review: confirm manual verification and add a note (10+ characters)", 422)
            g = {x["gate"]: x for x in rule.get("gates") or []}
            if not g or any(g[n]["result"] != "pass" for n in (1, 2, 3)):
                raise RuleError("Manual approval is only possible when source, quotation and scheme checks (gates 1-3) pass")
            if any(i in ("attribute_not_deterministically_evaluable", "operator_unclear") for i in g[5]["issues"]) or g[5]["result"] == "fail":
                raise RuleError("This condition cannot be evaluated deterministically; edit it into a structured condition first")
            if "source_version_outdated" in g[1]["issues"] or rule.get("reverification_required"):
                raise RuleError("The rule refers to an older Details version; re-verify against the latest version first")
            if rule["condition"].get("mandatory") is None:
                raise RuleError("Set whether the condition is mandatory or optional before approving", 422)
        else:
            raise RuleError(f"Only VERIFIED rules (or NEEDS_MANUAL_REVIEW with manual verification) can be approved; this rule is {rule['status']}")
        if (rule.get("correction_request") or {}).get("open"):
            raise RuleError("A correction was requested for this rule; use 'Correct rule' to create a corrected version, or reject it")
        if await self.db.rule_conflicts.count_documents({"rule_keys": rule["rule_key"], "status": "open"}, limit=1):
            raise RuleError("Resolve the open conflict for this rule first")
        approval = {"approved_by": actor["user_id"], "approved_by_email": actor.get("email"), "approved_at": now_iso(),
                    "approved_version": rule["version"], "manual_verification": bool(manual_verification and rule["status"] == "NEEDS_MANUAL_REVIEW"),
                    "note": note}
        gates = [g if g["gate"] != 7 else {**g, "result": "pass", "details": {"approved_by": actor["user_id"], "approved_at": approval["approved_at"]}}
                 for g in rule["gates"]]
        return await self._transition(rule_id, [rule["status"]], {"$set": {"status": "ADMIN_APPROVED", "approval": approval, "gates": gates}},
                                      actor, "approved", note, {"manual_verification": approval["manual_verification"]},
                                      extra_filter={"version": rule["version"]})

    async def reject(self, rule_id, actor, note, release=True) -> dict:
        after = await self._transition(rule_id, REVIEWABLE, {"$set": {"status": "REJECTED", "rejected_by": actor["user_id"], "approval": None}},
                                       actor, "rejected", note)
        if release:
            await self._release_conflicts(after, actor, "rule_rejected")
        return after

    async def _release_conflicts(self, rule, actor, reason):
        """Open conflicts involving a rejected/replaced rule become stale; peers left without conflicts are re-verified."""
        peers = set()
        async for c in self.db.rule_conflicts.find({"rule_keys": rule["rule_key"], "status": "open"}, {"_id": 0}):
            await self.db.rule_conflicts.update_one({"id": c["id"]}, {"$set": {"status": "stale", "updated_at": now_iso(),
                                                                               "resolution": {"reason": reason, "rule_id": rule["id"]}}})
            peers |= set(c["rule_ids"]) - {rule["id"]}
        for rid in peers:
            r = await self.db.eligibility_rules.find_one({"id": rid}, {"_id": 0})
            if r and r["status"] == "CONFLICT_DETECTED" and r.get("is_head") and not await self.db.rule_conflicts.count_documents(
                    {"rule_keys": r["rule_key"], "status": "open"}, limit=1):
                await self.verify(rid, actor)

    async def request_correction(self, rule_id, actor, note) -> dict:
        req = {"note": note, "requested_by": actor["user_id"], "requested_at": now_iso(), "open": True}
        return await self._transition(rule_id, REVIEWABLE + ["REJECTED"], {"$set": {"status": "NEEDS_MANUAL_REVIEW", "correction_request": req, "approval": None}},
                                      actor, "correction_requested", note, extra_filter={"is_head": True})

    async def mark_manual_review(self, rule_id, actor, note) -> dict:
        flag = {"note": note, "by": actor["user_id"], "at": now_iso()}
        return await self._transition(rule_id, REVIEWABLE, {"$set": {"status": "NEEDS_MANUAL_REVIEW", "approval": None, "admin_review_flag": flag}}, actor, "marked_manual_review", note,
                                      extra_filter={"is_head": True})

    async def reverify(self, rule_id, actor) -> dict:
        rule = await self.get(rule_id)
        if not rule.get("is_head"):
            raise RuleError("Only the latest version of a rule can be re-verified")
        if rule["status"] == "REJECTED" and rule.get("rejected_by") != "verification_gates":
            raise RuleError("An administrator rejected this rule; edit it to create a new version instead")
        return await self.verify(rule_id, actor, allow=VERIFIABLE + ["REJECTED"])

    async def _source_current(self, rule) -> Optional[str]:
        ev = rule["evidence"]
        scheme = await self.db.scholarships.find_one({"id": rule["scheme_id"]}, {"_id": 0, "latest_content_version": 1})
        if scheme is None:
            return "scheme_missing"
        if ev.get("source_type") == "details_page" and ev.get("source_content_version") != scheme.get("latest_content_version"):
            return "source_version_changed"
        if ev.get("source_type") == "pdf":
            doc = await self.db.documents.find_one({"id": ev.get("document_id")}, {"_id": 0, "linked": 1, "content_hash": 1})
            if doc is None or doc.get("linked") is False:
                return "document_no_longer_linked"
            if ev.get("document_content_hash") and doc.get("content_hash") != ev["document_content_hash"]:
                return "document_content_changed"
        return None

    async def activate(self, rule_id, actor, note=None) -> dict:
        rule = await self.get(rule_id)
        lock = _activation_locks.setdefault(rule["scheme_id"], asyncio.Lock())
        async with lock:  # the contradiction check and the status change must not interleave
            return await self._activate(rule_id, actor, note)

    async def close_correction(self, rule_id, actor, note) -> dict:
        """The admin decided no change is needed: close the request (kept in history); the rule stays in manual review."""
        rule = await self.get(rule_id)
        if not (rule.get("correction_request") or {}).get("open"):
            raise RuleError("This rule has no open correction request")
        req = {**rule["correction_request"], "open": False, "closed_by": actor["user_id"], "closed_at": now_iso(), "close_note": note}
        return await self._transition(rule_id, [rule["status"]], {"$set": {"correction_request": req}}, actor, "correction_closed", note)

    async def _activate(self, rule_id, actor, note=None) -> dict:
        rule = await self.get(rule_id)
        if rule["status"] not in ("ADMIN_APPROVED", "INACTIVE") or not (rule.get("approval") or {}).get("approved_by"):
            raise RuleError(f"Only administrator-approved rules can be activated; this rule is {rule['status']}")
        if rule.get("paused_reason"):
            raise RuleError("This rule was paused because its source changed; activate its re-verified version instead")
        if (rule["approval"].get("approved_version") or rule["version"]) != rule["version"]:
            raise RuleError("Approval does not match this rule version")
        stale = await self._source_current(rule)
        if stale:
            raise RuleError(f"Cannot activate: {stale.replace('_', ' ')}; re-verify against the current source")
        if await self.db.rule_conflicts.count_documents({"rule_keys": rule["rule_key"], "status": "open"}, limit=1):
            raise RuleError("Resolve the open conflict for this rule first")
        if rule["condition"].get("mandatory"):
            async for other in self.db.eligibility_rules.find({"scheme_id": rule["scheme_id"], "status": "ACTIVE", "rule_key": {"$ne": rule["rule_key"]},
                                                               "condition.attribute": rule["condition"].get("attribute"), "condition.mandatory": True}, {"_id": 0}):
                a, b = norm(rule["condition"].get("applicability")), norm(other["condition"].get("applicability"))
                if a and b and a != b:
                    continue  # alternative components never apply together
                same = {**other, "condition": {**other["condition"], "applicability": rule["condition"].get("applicability")}}
                hit = compare_rules(rule, same)  # base rules (no component) apply to every component
                if hit and hit[0] == "contradictory_conditions":
                    raise RuleError(f"Cannot activate: it contradicts active mandatory rule '{other.get('rule_name')}', so nobody could qualify. "
                                    "Set a different applicability (scheme component) or mark one of them optional first")
        fresh = run_gates(rule, await self.load_context(rule))  # evidence must still hold at activation time
        fs = status_from_gates(fresh)
        if fs in ("REJECTED", "CONFLICT_DETECTED") or (fs == "NEEDS_MANUAL_REVIEW" and not rule["approval"].get("manual_verification")):
            raise RuleError(f"Re-check before activation failed ({fs}); re-verify the rule")
        after = await self._transition(rule_id, ["ADMIN_APPROVED", "INACTIVE"], {"$set": {"status": "ACTIVE", "activated_by": actor["user_id"],
                                                                                          "activated_at": now_iso(), "deactivated_reason": None}},
                                       actor, "activated", note, extra_filter={"approval.approved_by": {"$ne": None}})
        async for old in self.db.eligibility_rules.find({"rule_key": rule["rule_key"], "id": {"$ne": rule_id},
                                                         "status": {"$in": ["ACTIVE", "INACTIVE", "ADMIN_APPROVED"]}}, {"_id": 0}):
            await self._transition(old["id"], [old["status"]], {"$set": {"status": "SUPERSEDED", "superseded_by": rule_id, "is_head": False}},
                                   actor, "superseded", details={"by_rule_id": rule_id, "by_version": rule["version"]})
        return after

    async def deactivate(self, rule_id, actor, note) -> dict:
        return await self._transition(rule_id, ["ACTIVE"], {"$set": {"status": "INACTIVE", "deactivated_by": actor["user_id"],
                                                                     "deactivated_at": now_iso(), "deactivated_reason": "admin"}},
                                      actor, "deactivated", note)

    async def edit(self, rule_id, actor, changes: dict, note: str) -> dict:
        """Creates a new version (never edits in place) and runs all gates on it."""
        rule = await self.get(rule_id)
        if not rule.get("is_head") or rule["status"] == "SUPERSEDED":
            raise RuleError("Only the latest version of a rule can be corrected")
        scheme = await self.db.scholarships.find_one({"id": rule["scheme_id"]}, {"_id": 0})
        cond, ev = dict(rule["condition"]), dict(rule["evidence"])
        for k, v in changes.items():
            if k in ("quotation", "section_heading", "page_number"):
                ev[k] = v
            elif k in ("rule_name", "description"):
                continue
            else:
                cond[k] = v
        fields = {"rule_name": changes.get("rule_name", rule.get("rule_name")), "description": changes.get("description", rule.get("description")),
                  "condition": cond, "evidence": ev,
                  "origin": {**(rule.get("origin") or {}), "created_from": "admin_edit", "previous_rule_id": rule_id, "ai_issues": [],
                             "edit_note": note, "changed_fields": sorted(changes)}}
        new = self._new_rule(scheme, fields, actor, rule_key=rule["rule_key"], version=await self._next_version(rule["rule_key"]))
        new["scheme_snapshot"] = rule["scheme_snapshot"]  # association stays with the original scheme; Gate 3 re-checks it
        await self._retire_for_new_version(rule, new, actor)
        await self._audit(new, "created_by_admin_edit", actor, None, "AI_DRAFT", note, {"previous_rule_id": rule_id, "changed_fields": sorted(changes)})
        return await self.verify(new["id"], actor)

    async def _retire_for_new_version(self, old, new, actor):
        await self.db.eligibility_rules.update_one({"id": old["id"]}, {"$set": {"is_head": False}})
        await self.db.eligibility_rules.insert_one(dict(new))
        if old["status"] not in ("ACTIVE", "INACTIVE"):  # an active rule stays in force until its replacement is activated
            await self._transition(old["id"], [old["status"]], {"$set": {"status": "SUPERSEDED", "superseded_by": new["id"]}},
                                   actor, "superseded", details={"by_rule_id": new["id"], "by_version": new["version"]})
        await self._release_conflicts(old, actor, "rule_replaced_by_new_version")

    # ---------- conflicts ----------
    async def resolve_conflict(self, conflict_id, actor, action, note, keep_rule_id=None) -> dict:
        c = await self.db.rule_conflicts.find_one({"id": conflict_id}, {"_id": 0})
        if c is None:
            raise RuleError("Conflict not found", 404)
        if c["status"] != "open":
            raise RuleError("Conflict is not open")
        res = {"action": action, "note": note, "by": actor["user_id"], "at": now_iso(), "keep_rule_id": keep_rule_id}
        if action == "keep_one":
            if keep_rule_id not in c["rule_ids"]:
                raise RuleError("keep_rule_id must be one of the conflicting rules", 422)
            for rid in c["rule_ids"]:
                r = await self.get(rid)
                if rid != keep_rule_id and r["status"] in REVIEWABLE:
                    await self.reject(rid, actor, f"Conflict {conflict_id} resolved in favour of {keep_rule_id}: {note}", release=False)
            await self.db.rule_conflicts.update_one({"id": conflict_id}, {"$set": {"status": "resolved", "resolution": res, "updated_at": now_iso()}})
        else:
            await self.db.rule_conflicts.update_one({"id": conflict_id}, {"$set": {"status": "dismissed", "resolution": res, "updated_at": now_iso()}})
        await audit(self.db, actor["user_id"], f"rule_conflict.{action}", "rule_conflict", conflict_id, {"note": note, "keep_rule_id": keep_rule_id})
        for rid in c["rule_ids"]:
            r = await self.get(rid)
            if r["status"] == "CONFLICT_DETECTED" and r.get("is_head") and not await self.db.rule_conflicts.count_documents(
                    {"rule_keys": r["rule_key"], "status": "open"}, limit=1):
                await self.verify(rid, actor)
        return await self.db.rule_conflicts.find_one({"id": conflict_id}, {"_id": 0})

    # ---------- source version changes ----------
    async def reconcile_versions(self, scheme_id, actor=None) -> dict:
        """Pause rules tied to an outdated source version and create re-verification versions bound to the new source."""
        scheme = await self.db.scholarships.find_one({"id": scheme_id}, {"_id": 0})
        if scheme is None:
            raise RuleError("Scheme not found", 404)
        latest = scheme.get("latest_content_version")
        content = await self.db.scheme_extracted_content.find_one({"scheme_id": scheme_id, "version": latest}, {"_id": 0}) if latest else None
        paused, rebased = [], []
        rules = await self.db.eligibility_rules.find({"scheme_id": scheme_id, "status": {"$nin": ["SUPERSEDED", "REJECTED"]}}, {"_id": 0}).to_list(2000)
        for r in rules:
            reason = await self._source_current(r)
            if not reason:
                continue
            if r["status"] == "ACTIVE" or (r["status"] == "INACTIVE" and not r.get("paused_reason")):
                r = await self._transition(r["id"], [r["status"]], {"$set": {"status": "INACTIVE", "paused_reason": reason, "reverification_required": True,
                                                                              "deactivated_at": now_iso(), "deactivated_reason": reason}},
                                           actor, "paused_source_changed", details={"reason": reason, "latest_content_version": latest})
                paused.append(r["id"])
            elif not r.get("reverification_required"):
                await self.db.eligibility_rules.update_one({"id": r["id"]}, {"$set": {"reverification_required": True}})
            head = r.get("is_head") or not await self.db.eligibility_rules.count_documents({"rule_key": r["rule_key"], "is_head": True}, limit=1)
            if not head:
                continue
            ev = dict(r["evidence"])
            if ev.get("source_type") == "details_page":
                if not content:
                    continue
                ev |= {"source_content_version": latest, "source_content_id": content["id"], "source_record_id": content["source_record_id"],
                       "source_url": content["source_url"]}
            else:
                doc = await self.db.documents.find_one({"id": ev.get("document_id")}, {"_id": 0})
                if not doc or doc.get("linked") is False:
                    continue
                ev |= {"document_extraction_version": doc.get("latest_extraction_version"), "document_content_hash": doc.get("content_hash"),
                       "source_record_id": doc.get("source_record_id")}
            new = self._new_rule(scheme, {"rule_name": r.get("rule_name"), "description": r.get("description"), "condition": dict(r["condition"]),
                                          "evidence": ev, "origin": {**(r.get("origin") or {}), "created_from": "source_rebase",
                                                                     "previous_rule_id": r["id"], "ai_issues": []}},
                                 actor, rule_key=r["rule_key"], version=await self._next_version(r["rule_key"]))
            new["scheme_snapshot"] = r["scheme_snapshot"]
            await self._retire_for_new_version(r, new, actor)
            await self._audit(new, "created_for_source_change", actor, None, "AI_DRAFT", details={"previous_rule_id": r["id"], "reason": reason})
            rebased.append((await self.verify(new["id"], actor))["id"])
        return {"scheme_id": scheme_id, "latest_content_version": latest, "paused": paused, "reverification_versions": rebased}

    async def _next_version(self, rule_key) -> int:
        last = await self.db.eligibility_rules.find_one({"rule_key": rule_key}, {"_id": 0, "version": 1}, sort=[("version", -1)])
        return (last["version"] if last else 0) + 1
