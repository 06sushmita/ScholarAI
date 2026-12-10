"""Loads ACTIVE, administrator-approved rules and runs the deterministic engine; stores reproducible evaluations."""
from datetime import date
from typing import Optional

from routes.schemes import EDUCATION_SCHEME_FILTER
from services.eligibility.engine import ENGINE_VERSION, UNDER_REVIEW, evaluate_scheme, result_hash
from utils.common import new_id, now_iso

STATUS_ORDER = ["ELIGIBLE", "NEEDS_MORE_INFORMATION", "NOT_ELIGIBLE", "UNDER_REVIEW", "NO_ACTIVE_RULES"]


async def usable_rules(db, scheme: dict) -> tuple:
    """(rules, paused). Only ACTIVE + approved rules are returned. A scheme is paused when any of its rules was
    paused for a source change without an active replacement, or an active rule no longer matches the current source."""
    rules = await db.eligibility_rules.find({"scheme_id": scheme["id"], "status": "ACTIVE", "approval.approved_by": {"$ne": None}},
                                            {"_id": 0, "gates": 0}).to_list(1000)
    active_keys = {r["rule_key"] for r in rules}
    paused = bool(await db.eligibility_rules.count_documents({"scheme_id": scheme["id"], "status": "INACTIVE", "paused_reason": {"$ne": None},
                                                              "rule_key": {"$nin": list(active_keys)}}, limit=1))
    for r in rules:
        ev = r["evidence"]
        if ev.get("source_type") == "details_page" and ev.get("source_content_version") != scheme.get("latest_content_version"):
            paused = True
        elif ev.get("source_type") == "pdf":
            doc = await db.documents.find_one({"id": ev.get("document_id")}, {"_id": 0, "linked": 1, "content_hash": 1})
            if not doc or doc.get("linked") is False or (ev.get("document_content_hash") and doc.get("content_hash") != ev["document_content_hash"]):
                paused = True
    return rules, paused


async def evaluate(db, attrs: dict, as_of: date, category: Optional[str] = None, scheme_ids: Optional[list] = None, lang: str = "en") -> list:
    q = {}
    if category:
        q["category"] = category
    if scheme_ids:
        q["id"] = {"$in": scheme_ids}
    else:
        q = {"$and": [q, EDUCATION_SCHEME_FILTER]} if q else dict(EDUCATION_SCHEME_FILTER)
    schemes = await db.scholarships.find(q, {"_id": 0, "dedupe_key": 0}).sort("name", 1).to_list(5000)
    results = []
    for s in schemes:
        rules, paused = await usable_rules(db, s)
        results.append(evaluate_scheme(s, rules, attrs, as_of, paused=paused, lang=lang))
    results.sort(key=lambda r: (STATUS_ORDER.index(r["status"]), r["scheme_name"] or ""))
    return results


async def store_evaluation(db, actor, profile: Optional[dict], attrs: dict, as_of: date, scope: dict, results: list) -> dict:
    counts = {s: sum(r["status"] == s for r in results) for s in STATUS_ORDER}
    doc = {"id": new_id(), "created_by": actor["user_id"], "profile_id": (profile or {}).get("id"), "profile_label": (profile or {}).get("label"),
           "beneficiary_type": (profile or {}).get("beneficiary_type"), "data_provenance": (profile or {}).get("data_provenance", "admin_test"),
           "attributes_snapshot": attrs, "as_of": as_of.isoformat(), "scope": scope, "engine_version": ENGINE_VERSION,
           "results": results, "counts": counts, "result_hash": result_hash(attrs, as_of, results), "created_at": now_iso()}
    await db.eligibility_evaluations.insert_one(dict(doc))
    return doc


async def reproduce(db, evaluation: dict) -> dict:
    """Re-runs the engine with the stored profile snapshot, reference date and the exact stored rule versions."""
    as_of = date.fromisoformat(evaluation["as_of"])
    attrs = evaluation["attributes_snapshot"]
    rerun = []
    for r in evaluation["results"]:
        scheme = await db.scholarships.find_one({"id": r["scheme_id"]}, {"_id": 0, "dedupe_key": 0}) or {
            "id": r["scheme_id"], "name": r["scheme_name"], "category": r["category"], "department": r.get("department")}
        scheme = {**scheme, "name": r["scheme_name"], "category": r["category"], "department": r.get("department"), "data_provenance": r.get("data_provenance")}
        ids = [c["rule_id"] for c in r["conditions"]]
        rules = await db.eligibility_rules.find({"id": {"$in": ids}}, {"_id": 0, "gates": 0}).to_list(1000) if ids else []
        rerun.append(evaluate_scheme(scheme, rules, attrs, as_of, paused=r["status"] == UNDER_REVIEW))
    h = result_hash(attrs, as_of, rerun)
    return {"evaluation_id": evaluation["id"], "original_hash": evaluation["result_hash"], "reproduced_hash": h,
            "identical": h == evaluation["result_hash"], "reproduced_at": now_iso()}
