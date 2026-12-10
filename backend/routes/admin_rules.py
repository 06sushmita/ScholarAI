"""Phase 3 admin APIs: rule verification dashboard, 7-gate workflow, approval/activation, conflicts and versions."""
import re
from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator

from routes.admin import admin_only
from routes.deps import get_db
from services.eligibility.attributes import ALL_ATTRIBUTE_NAMES
from services.verification.gates import GATE_NAMES, VALID_OPERATORS
from services.verification.service import RULE_STATUSES, RuleError, RuleService

router = APIRouter(prefix="/api/admin", tags=["admin-rules"])
VSTATUSES = ["not_run", "passed", "failed", "needs_review", "conflict", "error"]


def _svc(request: Request) -> RuleService:
    return RuleService(get_db(request))


async def _call(coro):
    try:
        return await coro
    except RuleError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc))


class NoteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    note: str = Field(..., min_length=3, max_length=2000)


class OptionalNoteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    note: Optional[str] = Field(None, max_length=2000)


class ApproveIn(OptionalNoteIn):
    manual_verification: bool = False


class ImportIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    draft_version: Optional[int] = Field(None, ge=1)


class EditIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    note: str = Field(..., min_length=3, max_length=2000)
    rule_name: Optional[str] = Field(None, max_length=300)
    description: Optional[str] = Field(None, max_length=2000)
    attribute: Optional[str] = None
    operator: Optional[str] = None
    value: Optional[Any] = None
    unit: Optional[str] = Field(None, max_length=60)
    value_basis: Optional[Literal["annual", "monthly", "not_applicable", "unknown"]] = None
    mandatory: Optional[bool] = None
    applicability: Optional[str] = Field(None, max_length=500)
    quotation: Optional[str] = Field(None, max_length=5000)
    section_heading: Optional[str] = Field(None, max_length=300)
    page_number: Optional[int] = Field(None, ge=1, le=5000)

    @field_validator("attribute")
    @classmethod
    def _attr(cls, v):
        if v is not None and v not in ALL_ATTRIBUTE_NAMES:
            raise ValueError("unknown attribute")
        return v

    @field_validator("operator")
    @classmethod
    def _op(cls, v):
        if v is not None and v not in VALID_OPERATORS:
            raise ValueError("unknown operator")
        return v

    @field_validator("value")
    @classmethod
    def _value(cls, v):
        ok = lambda x: x is None or isinstance(x, (bool, int, float)) or (isinstance(x, str) and len(x) <= 200)  # noqa: E731
        if isinstance(v, list):
            if len(v) > 50 or not all(ok(x) and x is not None for x in v):
                raise ValueError("list values must be up to 50 numbers/texts")
        elif not ok(v):
            raise ValueError("value must be a number, text, true/false or a list")
        return v


class ResolveIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["dismiss", "keep_one"]
    note: str = Field(..., min_length=10, max_length=2000)
    keep_rule_id: Optional[str] = None


def _rule_query(category, department, scheme_id, status, verification_status, source_type, content_version, q, heads_only):
    query = {}
    if heads_only:
        query["$or"] = [{"is_head": True}, {"status": "ACTIVE"}]
    for k, v in (("scheme_snapshot.category", category), ("scheme_snapshot.department", department), ("scheme_id", scheme_id),
                 ("status", status), ("verification_status", verification_status), ("evidence.source_type", source_type)):
        if v:
            query[k] = v
    if content_version is not None:
        query["evidence.source_content_version"] = content_version
    if q:
        query["$and"] = [{"$or": [{"rule_name": {"$regex": re.escape(q), "$options": "i"}},
                                  {"scheme_snapshot.name": {"$regex": re.escape(q), "$options": "i"}}]}]
    return query


@router.get("/rules")
async def list_rules(request: Request, _: dict = Depends(admin_only),
                     category: Optional[str] = Query(None, max_length=200), department: Optional[str] = Query(None, max_length=300),
                     scheme_id: Optional[str] = Query(None, max_length=64),
                     status: Optional[str] = Query(None, pattern="^(" + "|".join(RULE_STATUSES) + ")$"),
                     verification_status: Optional[str] = Query(None, pattern="^(" + "|".join(VSTATUSES) + ")$"),
                     source_type: Optional[str] = Query(None, pattern="^(details_page|pdf)$"),
                     content_version: Optional[int] = Query(None, ge=1), q: Optional[str] = Query(None, max_length=100),
                     heads_only: bool = Query(True), page: int = Query(1, ge=1, le=1000), page_size: int = Query(50, ge=1, le=200)):
    db = get_db(request)
    query = _rule_query(category, department, scheme_id, status, verification_status, source_type, content_version, q, heads_only)
    total = await db.eligibility_rules.count_documents(query)
    items = await db.eligibility_rules.find(query, {"_id": 0}).sort([("scheme_snapshot.category", 1), ("scheme_snapshot.name", 1), ("rule_key", 1), ("version", -1)]) \
        .skip((page - 1) * page_size).limit(page_size).to_list(page_size)
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/rules/facets")
async def rule_facets(request: Request, _: dict = Depends(admin_only)):
    db = get_db(request)
    by_status = {s: 0 for s in RULE_STATUSES}
    async for row in db.eligibility_rules.aggregate([{"$group": {"_id": "$status", "n": {"$sum": 1}}}]):
        by_status[row["_id"]] = row["n"]
    matrix = {}
    async for row in db.eligibility_rules.aggregate([{"$match": {"$or": [{"is_head": True}, {"status": "ACTIVE"}]}},
                                                    {"$group": {"_id": {"c": "$scheme_snapshot.category", "s": "$status"}, "n": {"$sum": 1}}}]):
        matrix.setdefault(row["_id"]["c"] or "Uncategorised", {})[row["_id"]["s"]] = row["n"]
    human_approved_by_category = {}
    async for row in db.eligibility_rules.aggregate([
        {"$match": {"status": {"$in": ["ADMIN_APPROVED", "ACTIVE"]},
                    "approval.approved_by": {"$nin": [None, "auto_verified", "system"]}}},
        {"$group": {"_id": "$scheme_snapshot.category", "n": {"$sum": 1}}},
    ]):
        human_approved_by_category[row["_id"] or "Uncategorised"] = row["n"]
    human_approved = sum(human_approved_by_category.values())
    schemes = await db.scholarships.find({}, {"_id": 0, "id": 1, "name": 1, "category": 1, "department": 1, "data_provenance": 1}).sort("name", 1).to_list(5000)
    versions = sorted(v for v in await db.eligibility_rules.distinct("evidence.source_content_version") if v is not None)
    return {"statuses": RULE_STATUSES, "verification_statuses": VSTATUSES, "by_status": by_status, "by_category": matrix,
            "human_approved": human_approved, "human_approved_by_category": human_approved_by_category,
            "categories": sorted({s["category"] for s in schemes if s.get("category")}),
            "departments": sorted({s["department"] for s in schemes if s.get("department")}), "schemes": schemes,
            "source_types": ["details_page", "pdf"], "content_versions": versions, "gates": GATE_NAMES,
            "open_conflicts": await db.rule_conflicts.count_documents({"status": "open"}),
            "unimported_draft_schemes": await _svc(request).count_unimported_draft_schemes()}


@router.post("/rules/import-all-drafts")
async def import_all_drafts(request: Request, admin: dict = Depends(admin_only)):
    return await _call(_svc(request).import_all_drafts(admin))


@router.get("/rules/{rule_id}")
async def rule_detail(rule_id: str, request: Request, _: dict = Depends(admin_only)):
    db, svc = get_db(request), _svc(request)
    rule = await _call(svc.get(rule_id))
    ctx = await svc.load_context(rule)
    for g in rule.get("gates") or []:  # older gate results stored no rule names
        for rel in (g.get("details") or {}).get("related_rules") or []:
            if not rel.get("rule_name"):
                other = await db.eligibility_rules.find_one({"id": rel["rule_id"]}, {"_id": 0, "rule_name": 1})
                rel["rule_name"] = (other or {}).get("rule_name")
    content = ctx.get("content")
    latest = None
    scheme = ctx.get("scheme") or {}
    if scheme.get("latest_content_version") and scheme["latest_content_version"] != (content or {}).get("version"):
        latest = await db.scheme_extracted_content.find_one({"scheme_id": rule["scheme_id"], "version": scheme["latest_content_version"]},
                                                           {"_id": 0, "version": 1, "sections": 1, "source_url": 1, "extracted_at": 1})
    doc = ctx.get("document")
    evidence = {
        "details_content": {k: content.get(k) for k in ("id", "version", "title", "source_url", "sections", "extracted_at", "source_record_id")} if content else None,
        "latest_details_content": latest,
        "source_record": ctx.get("source_record") or ctx.get("document_source_record"),
        "document": {k: doc.get(k) for k in ("id", "title", "url", "page_count", "latest_extraction_version", "linked", "processing_status", "content_hash")} if doc else None,
        "document_pages": [{"page_number": p, "text": t} for p, t in sorted((ctx.get("pages") or {}).items())],
        "supplementary_documents": await db.documents.find({"scheme_id": rule["scheme_id"]}, {"_id": 0, "id": 1, "title": 1, "url": 1, "linked": 1,
                                                                                            "processing_status": 1, "page_count": 1}).to_list(100),
    }
    versions = await db.eligibility_rules.find({"rule_key": rule["rule_key"]}, {"_id": 0, "id": 1, "version": 1, "status": 1, "is_head": 1, "created_at": 1,
                                                                           "condition": 1, "evidence.quotation": 1, "evidence.source_content_version": 1,
                                                                           "origin.created_from": 1, "approval": 1}).sort("version", -1).to_list(200)
    history = await db.rule_audit.find({"rule_key": rule["rule_key"]}, {"_id": 0}).sort("at", -1).to_list(500)
    conflicts = await db.rule_conflicts.find({"rule_keys": rule["rule_key"]}, {"_id": 0}).sort("created_at", -1).to_list(100)
    return {"rule": rule, "scheme": scheme, "evidence": evidence, "versions": versions, "history": history, "conflicts": conflicts}


@router.post("/schemes/{scheme_id}/rules/import-drafts")
async def import_drafts(scheme_id: str, request: Request, body: ImportIn = ImportIn(), admin: dict = Depends(admin_only)):
    return await _call(_svc(request).import_drafts(scheme_id, admin, body.draft_version))


@router.post("/schemes/{scheme_id}/rules/verify")
async def verify_scheme(scheme_id: str, request: Request, admin: dict = Depends(admin_only)):
    if not await get_db(request).scholarships.count_documents({"id": scheme_id}, limit=1):
        raise HTTPException(status_code=404, detail="Scheme not found")
    return await _call(_svc(request).verify_scheme(scheme_id, admin))


@router.post("/schemes/{scheme_id}/rules/reconcile-versions")
async def reconcile(scheme_id: str, request: Request, admin: dict = Depends(admin_only)):
    return await _call(_svc(request).reconcile_versions(scheme_id, admin))


@router.post("/rules/{rule_id}/verify")
async def verify_rule(rule_id: str, request: Request, admin: dict = Depends(admin_only)):
    return await _call(_svc(request).reverify(rule_id, admin))


@router.post("/rules/{rule_id}/approve")
async def approve(rule_id: str, body: ApproveIn, request: Request, admin: dict = Depends(admin_only)):
    return await _call(_svc(request).approve(rule_id, admin, body.note, body.manual_verification))


@router.post("/rules/{rule_id}/reject")
async def reject(rule_id: str, body: NoteIn, request: Request, admin: dict = Depends(admin_only)):
    return await _call(_svc(request).reject(rule_id, admin, body.note))


@router.post("/rules/{rule_id}/request-correction")
async def request_correction(rule_id: str, body: NoteIn, request: Request, admin: dict = Depends(admin_only)):
    return await _call(_svc(request).request_correction(rule_id, admin, body.note))


@router.post("/rules/{rule_id}/close-correction")
async def close_correction(rule_id: str, body: NoteIn, request: Request, admin: dict = Depends(admin_only)):
    return await _call(_svc(request).close_correction(rule_id, admin, body.note))


@router.post("/rules/{rule_id}/manual-review")
async def manual_review(rule_id: str, body: NoteIn, request: Request, admin: dict = Depends(admin_only)):
    return await _call(_svc(request).mark_manual_review(rule_id, admin, body.note))


@router.post("/rules/{rule_id}/edit")
async def edit(rule_id: str, body: EditIn, request: Request, admin: dict = Depends(admin_only)):
    changes = body.model_dump(exclude_unset=True)
    note = changes.pop("note")
    if not changes:
        raise HTTPException(status_code=422, detail="No changes given")
    return await _call(_svc(request).edit(rule_id, admin, changes, note))


@router.post("/rules/{rule_id}/activate")
async def activate(rule_id: str, request: Request, body: OptionalNoteIn = OptionalNoteIn(), admin: dict = Depends(admin_only)):
    return await _call(_svc(request).activate(rule_id, admin, body.note))


@router.post("/rules/{rule_id}/deactivate")
async def deactivate(rule_id: str, body: NoteIn, request: Request, admin: dict = Depends(admin_only)):
    return await _call(_svc(request).deactivate(rule_id, admin, body.note))


@router.get("/rule-conflicts")
async def conflicts(request: Request, _: dict = Depends(admin_only), status: str = Query("open", pattern="^(open|resolved|dismissed|stale|all)$"),
                    scheme_id: Optional[str] = Query(None, max_length=64)):
    db = get_db(request)
    query = ({} if status == "all" else {"status": status}) | ({"scheme_id": scheme_id} if scheme_id else {})
    items = await db.rule_conflicts.find(query, {"_id": 0}).sort("created_at", -1).to_list(500)
    for c in items:
        c["rules"] = await db.eligibility_rules.find({"id": {"$in": c["rule_ids"]}}, {"_id": 0, "id": 1, "rule_name": 1, "status": 1, "version": 1,
                                                                                 "condition": 1, "evidence": 1, "scheme_snapshot": 1}).to_list(10)
    return {"items": items}


@router.post("/rule-conflicts/{conflict_id}/resolve")
async def resolve(conflict_id: str, body: ResolveIn, request: Request, admin: dict = Depends(admin_only)):
    return await _call(_svc(request).resolve_conflict(conflict_id, admin, body.action, body.note, body.keep_rule_id))


@router.get("/schemes/{scheme_id}/rule-versions")
async def scheme_rule_versions(scheme_id: str, request: Request, _: dict = Depends(admin_only)):
    db = get_db(request)
    scheme = await db.scholarships.find_one({"id": scheme_id}, {"_id": 0, "id": 1, "name": 1, "department": 1, "category": 1})
    if not scheme:
        raise HTTPException(status_code=404, detail="Scheme not found")
    rules = await db.eligibility_rules.find(
        {"scheme_id": scheme_id},
        {"_id": 0, "id": 1, "rule_key": 1, "rule_name": 1, "version": 1, "status": 1, "is_head": 1, "condition": 1, "evidence": 1, "created_at": 1},
    ).sort([("version", 1), ("rule_key", 1)]).to_list(1000)
    versions = sorted({r["version"] for r in rules if r.get("version") is not None})
    return {"scheme": scheme, "versions": versions, "rules": rules}
