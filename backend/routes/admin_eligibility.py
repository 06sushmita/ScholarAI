"""Phase 3 admin eligibility sandbox: flexible beneficiary test profiles + deterministic evaluation + reproduction."""
from datetime import date, datetime
from zoneinfo import ZoneInfo
from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from routes.admin import admin_only
from routes.deps import get_db
from services.eligibility import service as elig
from services.eligibility.attributes import BENEFICIARY_TYPES, AttributeError_, registry_payload, validate_attributes
from utils.common import audit, new_id, now_iso

router = APIRouter(prefix="/api/admin/eligibility", tags=["admin-eligibility"])
BType = Literal[tuple(BENEFICIARY_TYPES)]


class ProfileIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str = Field(..., min_length=2, max_length=120, pattern=r"^[^<>]+$")
    beneficiary_type: BType
    attributes: dict[str, Any] = Field(default_factory=dict)


class EvaluateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    profile_id: Optional[str] = None
    attributes: Optional[dict[str, Any]] = None
    as_of: Optional[date] = None
    category: Optional[str] = Field(None, max_length=200)
    scheme_ids: Optional[list[str]] = Field(None, max_length=500)


def _attrs(raw):
    try:
        return validate_attributes(raw or {})
    except AttributeError_ as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.get("/attributes")
async def attributes(_: dict = Depends(admin_only)):
    return registry_payload()


@router.get("/profiles")
async def list_profiles(request: Request, _: dict = Depends(admin_only)):
    return {"items": await get_db(request).beneficiary_profiles.find({"archived_at": None}, {"_id": 0}).sort("created_at", -1).to_list(500)}


@router.post("/profiles", status_code=201)
async def create_profile(body: ProfileIn, request: Request, admin: dict = Depends(admin_only)):
    now = now_iso()
    doc = {"id": new_id(), "label": body.label, "beneficiary_type": body.beneficiary_type, "attributes": _attrs(body.attributes),
           "data_provenance": "admin_test", "created_by": admin["user_id"], "created_at": now, "updated_at": now, "archived_at": None}
    await get_db(request).beneficiary_profiles.insert_one(dict(doc))
    await audit(get_db(request), admin["user_id"], "beneficiary_profile.created", "beneficiary_profile", doc["id"])
    return doc


@router.put("/profiles/{profile_id}")
async def update_profile(profile_id: str, body: ProfileIn, request: Request, admin: dict = Depends(admin_only)):
    db = get_db(request)
    res = await db.beneficiary_profiles.find_one_and_update(
        {"id": profile_id, "archived_at": None}, {"$set": {"label": body.label, "beneficiary_type": body.beneficiary_type, "attributes": _attrs(body.attributes),
                                      "updated_at": now_iso()}}, projection={"_id": 0}, return_document=True)
    if res is None:
        raise HTTPException(status_code=404, detail="Profile not found")
    await audit(db, admin["user_id"], "beneficiary_profile.updated", "beneficiary_profile", profile_id)
    return res


@router.delete("/profiles/{profile_id}")
async def delete_profile(profile_id: str, request: Request, admin: dict = Depends(admin_only)):
    db = get_db(request)
    res = await db.beneficiary_profiles.update_one({"id": profile_id, "archived_at": None}, {"$set": {"archived_at": now_iso(), "archived_by": admin["user_id"]}})
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Profile not found")
    await audit(db, admin["user_id"], "beneficiary_profile.archived", "beneficiary_profile", profile_id)
    return {"archived": True}


@router.post("/evaluate")
async def evaluate(body: EvaluateIn, request: Request, admin: dict = Depends(admin_only)):
    db = get_db(request)
    if bool(body.profile_id) == (body.attributes is not None):
        raise HTTPException(status_code=422, detail="Give exactly one of profile_id or attributes")
    profile = None
    if body.profile_id:
        profile = await db.beneficiary_profiles.find_one({"id": body.profile_id, "archived_at": None}, {"_id": 0})
        if profile is None:
            raise HTTPException(status_code=404, detail="Profile not found")
        attrs = profile["attributes"]
    else:
        attrs = _attrs(body.attributes)
    as_of = body.as_of or datetime.now(ZoneInfo("Asia/Kolkata")).date()  # Maharashtra local date
    results = await elig.evaluate(db, attrs, as_of, body.category, body.scheme_ids)
    doc = await elig.store_evaluation(db, admin, profile, attrs, as_of, {"category": body.category, "scheme_ids": body.scheme_ids}, results)
    await audit(db, admin["user_id"], "eligibility.evaluated", "eligibility_evaluation", doc["id"], {"schemes": len(results)})
    return doc


@router.get("/evaluations")
async def list_evaluations(request: Request, _: dict = Depends(admin_only), limit: int = Query(30, ge=1, le=200)):
    items = await get_db(request).eligibility_evaluations.find({}, {"_id": 0, "results": 0}).sort("created_at", -1).limit(limit).to_list(limit)
    return {"items": items}


@router.get("/evaluations/{evaluation_id}")
async def get_evaluation(evaluation_id: str, request: Request, _: dict = Depends(admin_only)):
    doc = await get_db(request).eligibility_evaluations.find_one({"id": evaluation_id}, {"_id": 0})
    if doc is None:
        raise HTTPException(status_code=404, detail="Evaluation not found")
    return doc


@router.post("/evaluations/{evaluation_id}/reproduce")
async def reproduce(evaluation_id: str, request: Request, _: dict = Depends(admin_only)):
    db = get_db(request)
    doc = await db.eligibility_evaluations.find_one({"id": evaluation_id}, {"_id": 0})
    if doc is None:
        raise HTTPException(status_code=404, detail="Evaluation not found")
    return await elig.reproduce(db, doc)
