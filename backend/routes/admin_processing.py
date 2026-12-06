"""Phase 2 admin APIs: content/PDF processing and two-pass rule drafting (no approval here; Phase 3)."""
from fastapi import APIRouter, Depends, HTTPException, Query, Request

from db_schema import PROCESSING_STATUSES
from routes.admin import _spawn, admin_only
from routes.deps import get_db
from services.processing.pipeline import ProcessingBusy, ProcessingService
from utils.common import audit

router = APIRouter(prefix="/api/admin", tags=["admin-processing"])


def _svc(request: Request) -> ProcessingService:
    factory = getattr(request.app.state, "processing_factory", None)
    db = get_db(request)
    return factory(db) if factory else ProcessingService(db, request.app.state.settings, request.app.state.llm)


async def _scheme(request, scheme_id):
    scheme = await get_db(request).scholarships.find_one({"id": scheme_id}, {"_id": 0, "dedupe_key": 0})
    if scheme is None:
        raise HTTPException(status_code=404, detail="Scheme not found")
    return scheme


async def _start(request, scheme_id, kind, admin, coro_factory, action):
    await _scheme(request, scheme_id)
    svc = _svc(request)
    try:
        run_id = await svc.start(scheme_id, kind, admin["user_id"])
    except ProcessingBusy as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    _spawn(coro_factory(svc, run_id))
    await audit(get_db(request), admin["user_id"], action, "scholarship", scheme_id, {"run_id": run_id})
    return {"run_id": run_id, "status": "running"}


@router.get("/content-processing/status")
async def processing_status(request: Request, _: dict = Depends(admin_only)):
    db = get_db(request)
    schemes = await db.scholarships.find({}, {"_id": 0, "id": 1, "name": 1, "extraction_status": 1, "latest_content_version": 1}).sort("name", 1).to_list(1000)
    items = []
    for s in schemes:
        pc = await db.processed_content.find_one({"scheme_id": s["id"]}, {"_id": 0, "status": 1, "processed_at": 1, "source_content_version": 1},
                                                 sort=[("source_content_version", -1)])
        docs = {st: 0 for st in PROCESSING_STATUSES + ["pending"]}
        async for d in db.documents.find({"scheme_id": s["id"]}, {"_id": 0, "processing_status": 1}):
            docs[d.get("processing_status") or "pending"] += 1
        draft = await db.scholarship_rules.find_one({"scheme_id": s["id"]}, {"_id": 0, "version": 1, "status": 1, "created_at": 1}, sort=[("version", -1)])
        runs = await db.extraction_runs.find({"scheme_id": s["id"]}, {"_id": 0, "events": 0, "llm_calls": 0}).sort("started_at", -1).limit(2).to_list(2)
        items.append({**s, "content_processing": pc, "documents": docs, "latest_rule_draft": draft,
                      "open_unmapped": await db.unmapped_conditions.count_documents({"scheme_id": s["id"], "status": "open"}),
                      "recent_runs": runs})
    return {"items": items, "llm": request.app.state.llm.config_status()}


@router.post("/schemes/{scheme_id}/process-content", status_code=202)
async def process_content(scheme_id: str, request: Request, admin: dict = Depends(admin_only)):
    return await _start(request, scheme_id, "content_processing", admin,
                        lambda svc, rid: svc.process_content(rid, scheme_id), "content.processing_started")


@router.post("/schemes/{scheme_id}/retry-processing", status_code=202)
async def retry_processing(scheme_id: str, request: Request, admin: dict = Depends(admin_only)):
    return await _start(request, scheme_id, "content_processing", admin,
                        lambda svc, rid: svc.process_content(rid, scheme_id, only_failed=True), "content.processing_retried")


@router.post("/schemes/{scheme_id}/extract-rules", status_code=202)
async def extract_rules(scheme_id: str, request: Request, admin: dict = Depends(admin_only)):
    if not request.app.state.llm.configured:
        raise HTTPException(status_code=503, detail="LLM is not configured")
    return await _start(request, scheme_id, "rule_extraction", admin,
                        lambda svc, rid: svc.extract_rules(rid, scheme_id), "rules.extraction_started")


@router.get("/schemes/{scheme_id}/documents")
async def documents(scheme_id: str, request: Request, _: dict = Depends(admin_only), include_pages: bool = Query(False)):
    await _scheme(request, scheme_id)
    db = get_db(request)
    docs = await db.documents.find({"scheme_id": scheme_id}, {"_id": 0}).sort("discovered_at", 1).to_list(200)
    if include_pages:
        for d in docs:
            v = d.get("latest_extraction_version")
            d["pages"] = await db.document_pages.find({"document_id": d["id"], "extraction_version": v}, {"_id": 0}).sort("page_number", 1).to_list(1000) if v else []
    return {"items": docs}


@router.get("/schemes/{scheme_id}/extracted-content")
async def extracted_content(scheme_id: str, request: Request, _: dict = Depends(admin_only)):
    scheme = await _scheme(request, scheme_id)
    db = get_db(request)
    original = None
    if scheme.get("latest_content_version"):
        original = await db.scheme_extracted_content.find_one({"scheme_id": scheme_id, "version": scheme["latest_content_version"]}, {"_id": 0})
    processed = await db.processed_content.find({"scheme_id": scheme_id}, {"_id": 0}).sort("source_content_version", -1).to_list(20)
    return {"scheme": scheme, "original": original, "processed": processed[0] if processed else None,
            "processed_history": [{k: p[k] for k in ("id", "source_content_version", "status", "processed_at")} for p in processed]}


@router.get("/schemes/{scheme_id}/rule-drafts")
async def rule_drafts(scheme_id: str, request: Request, _: dict = Depends(admin_only)):
    await _scheme(request, scheme_id)
    db = get_db(request)
    drafts = await db.scholarship_rules.find({"scheme_id": scheme_id}, {"_id": 0}).sort("version", -1).to_list(50)
    latest = drafts[0] if drafts else None
    candidates = await db.candidate_conditions.find({"scheme_id": scheme_id, "extraction_version": latest["version"]}, {"_id": 0}).sort("index", 1).to_list(500) if latest else []
    run = await db.extraction_runs.find_one({"id": latest["extraction_run_id"]}, {"_id": 0}) if latest and latest.get("extraction_run_id") else None
    last_run = await db.extraction_runs.find_one({"scheme_id": scheme_id, "kind": "rule_extraction"}, {"_id": 0}, sort=[("started_at", -1)])
    return {"latest": latest, "versions": [{k: d.get(k) for k in ("id", "version", "status", "created_at", "unmapped_count")} for d in drafts],
            "candidates": candidates, "extraction_run": run, "last_run": last_run}


@router.get("/schemes/{scheme_id}/unmapped-conditions")
async def unmapped(scheme_id: str, request: Request, _: dict = Depends(admin_only),
                   status: str = Query("open", pattern="^(open|resolved|all)$")):
    await _scheme(request, scheme_id)
    query = {"scheme_id": scheme_id} | ({} if status == "all" else {"status": status})
    return {"items": await get_db(request).unmapped_conditions.find(query, {"_id": 0}).sort("created_at", -1).to_list(500)}
