"""Admin-only monitoring of discovery and Details extraction."""
import asyncio
from typing import Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from db_schema import SCHEME_STATUSES
from routes.deps import get_db, require_role
from routes.schemes import scheme_filter
from services.mahadbt.discovery import DiscoveryBusy, DiscoveryService
from utils.common import audit, now_iso

router = APIRouter(prefix="/api/admin", tags=["admin"])
admin_only = require_role("admin")
_tasks: set = set()


def _service(request: Request) -> DiscoveryService:
    factory = getattr(request.app.state, "discovery_factory", None)
    if factory:
        return factory(get_db(request))
    return DiscoveryService(get_db(request), request.app.state.settings,
                            llm_service=getattr(request.app.state, "llm", None), auto_extract=True)


def _spawn(coro):
    task = asyncio.create_task(coro)
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


class ReviewIn(BaseModel):
    note: str = Field(..., min_length=1, max_length=1000)


class DiscoveryRunIn(BaseModel):
    max_pages: Optional[int] = Field(None, ge=1, le=500)
    seed_urls: Optional[list[str]] = Field(None, max_length=50)


@router.get("/stats")
async def admin_stats(request: Request, _: dict = Depends(admin_only)):
    db = get_db(request)
    schemes_discovered = await db.scholarships.count_documents({})
    documents_total = await db.documents.count_documents({})
    documents_fetched = await db.documents.count_documents({"retrieval_status": {"$in": ["fetched", "success", "downloaded"]}})
    documents_flagged = await db.documents.count_documents({
        "$or": [
            {"processing_status": {"$in": ["requires_manual_review", "empty_content", "failed"]}},
            {"text_quality": {"$in": ["scanned", "garbled", "scanned_or_garbled", "poor"]}},
        ]
    })
    raw_rules = {}
    async for row in db.eligibility_rules.aggregate([{"$group": {"_id": "$status", "n": {"$sum": 1}}}]):
        raw_rules[row["_id"]] = row["n"]
    quarantined = raw_rules.get("QUARANTINED", 0) + raw_rules.get("CONFLICT_DETECTED", 0) + raw_rules.get("VERIFICATION_FAILED", 0)
    pending_review = (
        raw_rules.get("AI_DRAFT", 0)
        + raw_rules.get("VERIFICATION_PENDING", 0)
        + raw_rules.get("NEEDS_MANUAL_REVIEW", 0)
        + raw_rules.get("VERIFIED", 0)
    )
    active = raw_rules.get("ACTIVE", 0) + raw_rules.get("ADMIN_APPROVED", 0)
    last_run = await db.discovery_logs.find_one({}, {"_id": 0, "events": 0}, sort=[("started_at", -1)])
    return {
        "schemes_discovered": schemes_discovered,
        "documents_total": documents_total,
        "documents_fetched": documents_fetched,
        "documents_flagged": documents_flagged,
        "rules_by_status": {
            "quarantined": quarantined,
            "pending_review": pending_review,
            "active": active,
        },
        "raw_rules_by_status": raw_rules,
        "last_discovery_run": last_run,
    }


@router.get("/schemes")
async def admin_schemes(request: Request, _: dict = Depends(admin_only), q: Optional[str] = Query(None, max_length=100),
                        status: Optional[str] = Query(None, pattern="^(" + "|".join(SCHEME_STATUSES) + ")$"),
                        review_status: Optional[str] = Query(None, pattern="^(none|pending_review|reviewed)$"),
                        category: Optional[str] = Query(None, max_length=200),
                        page: int = Query(1, ge=1, le=1000), page_size: int = Query(50, ge=1, le=200)):
    db = get_db(request)
    query = scheme_filter(status, None, q)
    if review_status:
        query["review_status"] = review_status
    if category:
        query["category"] = category
    total = await db.scholarships.count_documents(query)
    items = await db.scholarships.find(query, {"_id": 0}).sort([("last_successful_extraction_at", -1), ("updated_at", -1)]).skip((page - 1) * page_size).limit(page_size).to_list(page_size)
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/discovery-logs")
async def discovery_logs(request: Request, _: dict = Depends(admin_only), limit: int = Query(20, ge=1, le=100)):
    logs = await get_db(request).discovery_logs.find({}, {"_id": 0}).sort("started_at", -1).limit(limit).to_list(limit)
    return {"items": logs}


@router.get("/extraction-status")
async def extraction_status(request: Request, _: dict = Depends(admin_only)):
    db = get_db(request)
    counts = {s: 0 for s in SCHEME_STATUSES}
    async for row in db.scholarships.aggregate([{"$group": {"_id": "$extraction_status", "n": {"$sum": 1}}}]):
        counts[row["_id"]] = row["n"]
    latest = await db.discovery_logs.find_one({}, {"_id": 0, "events": 0}, sort=[("started_at", -1)])
    return {"total_schemes": sum(counts.values()), "by_status": counts,
            "pending_review": await db.scholarships.count_documents({"review_status": "pending_review"}),
            "documents_registered": await db.documents.count_documents({}),
            "latest_run": latest, "portal": request.app.state.settings.mahadbt_base_url}


@router.get("/extraction-dashboard")
async def extraction_dashboard(request: Request, _: dict = Depends(admin_only)):
    """Progress per discovered category and overall."""
    db = get_db(request)
    is_ = lambda cond: {"$sum": {"$cond": [cond, 1, 0]}}  # noqa: E731
    rows = {r["_id"]: r async for r in db.scholarships.aggregate([{"$group": {
        "_id": "$category", "total": {"$sum": 1},
        "extracted": is_({"$eq": ["$extraction_status", "extracted"]}),
        "partially_extracted": is_({"$eq": ["$extraction_status", "partially_extracted"]}),
        "failed": is_({"$in": ["$extraction_status", ["failed", "inaccessible"]]}),
        "awaiting_retry": is_({"$and": [{"$in": ["$extraction_status", ["failed", "inaccessible"]]}, {"$eq": ["$retryable", True]}]}),
        "awaiting_review": is_({"$eq": ["$review_status", "pending_review"]}),
        "no_linked_documents": is_({"$eq": ["$document_status", "no_linked_documents"]}),
        "not_yet_extracted": is_({"$in": ["$extraction_status", ["discovered", "details_accessed"]]}),
    }}])}
    keys = ["total", "extracted", "partially_extracted", "failed", "awaiting_retry", "awaiting_review", "no_linked_documents", "not_yet_extracted"]
    categories = await db.scheme_categories.find({}, {"_id": 0}).sort("name", 1).to_list(500)
    items = [{**c, "counts": {k: rows.get(c["name"], {}).get(k, 0) for k in keys}} for c in categories]
    for name in set(rows) - {c["name"] for c in categories}:
        items.append({"id": None, "name": name or "Uncategorised", "url": None, "source": None, "counts": {k: rows[name].get(k, 0) for k in keys}})
    totals = {k: sum(r.get(k, 0) for r in rows.values()) for k in keys}
    latest = await db.discovery_logs.find_one({}, {"_id": 0, "events": 0}, sort=[("started_at", -1)])
    return {"totals": {"categories": len(categories), **totals}, "categories": items, "latest_run": latest,
            "portal": request.app.state.settings.mahadbt_base_url}


@router.post("/discovery/retry-failed", status_code=202)
async def retry_failed(request: Request, admin: dict = Depends(admin_only)):
    svc = _service(request)
    try:
        run_id = await svc.start_run("retry_failed", admin["user_id"])
    except DiscoveryBusy as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    await audit(get_db(request), admin["user_id"], "discovery.retry_failed_started", "discovery_run", run_id)
    _spawn(svc.retry_failed(run_id))
    return {"run_id": run_id, "status": "running"}


@router.post("/discovery/run", status_code=202)
async def run_discovery(request: Request, body: Optional[DiscoveryRunIn] = Body(default=None), admin: dict = Depends(admin_only)):
    svc = _service(request)
    try:
        run_id = await svc.start_run("manual", admin["user_id"])
    except DiscoveryBusy as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    meta = {}
    if body and body.max_pages is not None:
        meta["max_pages"] = body.max_pages
    if body and body.seed_urls:
        meta["seed_urls"] = [u.strip() for u in body.seed_urls if u.strip()]
    if meta:
        await get_db(request).discovery_logs.update_one({"id": run_id}, {"$set": {"operator_params": meta}})
    await audit(get_db(request), admin["user_id"], "discovery.run_started", "discovery_run", run_id, meta or None)
    _spawn(svc.run_discovery(run_id))
    return {"run_id": run_id, "status": "running", **meta}


@router.post("/schemes/{scheme_id}/retry", status_code=202)
async def retry_scheme(scheme_id: str, request: Request, admin: dict = Depends(admin_only)):
    db = get_db(request)
    if not await db.scholarships.count_documents({"id": scheme_id}, limit=1):
        raise HTTPException(status_code=404, detail="Scheme not found")
    svc = _service(request)
    try:
        run_id = await svc.start_run("retry", admin["user_id"], scheme_id)
    except DiscoveryBusy as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    await audit(db, admin["user_id"], "scheme.retry_requested", "scholarship", scheme_id, {"run_id": run_id})
    _spawn(svc.retry_scheme(run_id, scheme_id))
    return {"run_id": run_id, "status": "running"}


@router.post("/schemes/{scheme_id}/review")
async def review_scheme(scheme_id: str, body: ReviewIn, request: Request, admin: dict = Depends(admin_only)):
    db = get_db(request)
    result = await db.scholarships.update_one({"id": scheme_id}, {"$set": {"review_status": "reviewed", "updated_at": now_iso()}})
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Scheme not found")
    await audit(db, admin["user_id"], "scheme.failure_reviewed", "scholarship", scheme_id, {"note": body.note})
    return {"id": scheme_id, "review_status": "reviewed"}


@router.get("/audit-logs")
async def audit_logs(request: Request, _: dict = Depends(admin_only), limit: int = Query(50, ge=1, le=200)):
    return {"items": await get_db(request).audit_logs.find({}, {"_id": 0}).sort("created_at", -1).limit(limit).to_list(limit)}
