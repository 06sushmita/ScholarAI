from datetime import datetime
from typing import Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from pymongo.errors import DuplicateKeyError

from routes.deps import get_db, require_role
from schemas.profile import ProfileCreate, ProfileUpdate, to_storage
from services.eligibility import service as elig
from services.eligibility.attributes import ATTRIBUTES
from services.eligibility.engine import ELIGIBLE, NEEDS_INFO, NOT_ELIGIBLE
from utils.common import audit, new_id, now_iso

router = APIRouter(prefix="/api/student", tags=["student"])
student_only = require_role("student")


async def _get(db, user_id):
    return await db.student_profiles.find_one({"user_id": user_id}, {"_id": 0})


def _profile_to_attrs(profile: Optional[dict]) -> dict:
    if not profile:
        return {}
    return {k: v for k, v in profile.items() if k in ATTRIBUTES and v is not None}


async def _compute_suggestions(db, profile: Optional[dict], lang: str = "en") -> dict:
    as_of = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    attrs = _profile_to_attrs(profile)
    results = await elig.evaluate(db, attrs, as_of, lang=lang)
    verified_results = [r for r in results if r["status"] in (ELIGIBLE, NEEDS_INFO, NOT_ELIGIBLE)]
    if not verified_results:
        return {
            "eligible": [],
            "need_more_info": [],
            "not_eligible": [],
            "reason": "no_verified_schemes",
            "as_of": as_of.isoformat(),
            "language": lang,
        }
    eligible = sorted([r for r in verified_results if r["status"] == ELIGIBLE], key=lambda r: (r["scheme_name"] or "").lower())
    need_more_info = sorted(
        [r for r in verified_results if r["status"] == NEEDS_INFO],
        key=lambda r: (len(r.get("missing_fields") or []), (r["scheme_name"] or "").lower()),
    )
    not_eligible = sorted([r for r in verified_results if r["status"] == NOT_ELIGIBLE], key=lambda r: (r["scheme_name"] or "").lower())
    return {
        "eligible": eligible,
        "need_more_info": need_more_info,
        "not_eligible": not_eligible,
        "reason": None,
        "as_of": as_of.isoformat(),
        "language": lang,
    }


@router.get("/profile")
async def get_profile(request: Request, member: dict = Depends(student_only)):
    profile = await _get(get_db(request), member["user_id"])
    if profile is None:
        raise HTTPException(status_code=404, detail="Profile not created yet")
    return profile


@router.post("/profile", status_code=201)
async def create_profile(body: ProfileCreate, request: Request, member: dict = Depends(student_only)):
    db = get_db(request)
    now = now_iso()
    doc = {**to_storage(body), "id": new_id(), "user_id": member["user_id"], "created_at": now, "updated_at": now}
    try:
        await db.student_profiles.insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(status_code=409, detail="Profile already exists; use PUT to update")
    await audit(db, member["user_id"], "profile.created", "student_profile", doc["id"])
    return await _get(db, member["user_id"])


@router.put("/profile")
async def update_profile(body: ProfileUpdate, request: Request, member: dict = Depends(student_only)):
    db = get_db(request)
    changes = to_storage(body, only_set=True)
    if not changes:
        raise HTTPException(status_code=422, detail="No fields to update")
    existing = await _get(db, member["user_id"])
    now = now_iso()
    if existing is None:
        doc = {
            "full_name": changes.get("full_name") or member.get("email") or "Student",
            **changes,
            "id": new_id(),
            "user_id": member["user_id"],
            "created_at": now,
            "updated_at": now,
        }
        await db.student_profiles.insert_one(doc)
        profile = await _get(db, member["user_id"])
        await audit(db, member["user_id"], "profile.created", "student_profile", profile["id"])
    else:
        await db.student_profiles.update_one({"user_id": member["user_id"]}, {"$set": {**changes, "updated_at": now}})
        profile = await _get(db, member["user_id"])
        await audit(db, member["user_id"], "profile.updated", "student_profile", profile["id"], {"fields": sorted(changes)})
    lang = member.get("preferred_language") or "en"
    eligibility = await _compute_suggestions(db, profile, lang=lang)
    return {**profile, "eligibility": eligibility}


@router.get("/suggestions")
async def get_suggestions(request: Request, lang: Optional[str] = Query(None, pattern="^(en|mr|hi)$"), member: dict = Depends(student_only)):
    db = get_db(request)
    profile = await _get(db, member["user_id"])
    use_lang = lang or member.get("preferred_language") or "en"
    return await _compute_suggestions(db, profile, lang=use_lang)


@router.get("/schemes/{scheme_id}")
async def get_student_scheme_detail(
    scheme_id: str,
    request: Request,
    lang: Optional[str] = Query(None, pattern="^(en|mr|hi)$"),
    member: dict = Depends(student_only),
):
    db = get_db(request)
    scheme = await db.scholarships.find_one({"id": scheme_id}, {"_id": 0, "dedupe_key": 0})
    if scheme is None:
        raise HTTPException(status_code=404, detail="Scheme not found")
    profile = await _get(db, member["user_id"])
    use_lang = lang or member.get("preferred_language") or "en"
    as_of = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    rules, paused = await elig.usable_rules(db, scheme)
    evaluation = elig.evaluate_scheme(scheme, rules, _profile_to_attrs(profile), as_of, paused=paused, lang=use_lang)
    doc_rules = await db.eligibility_rules.find(
        {"scheme_id": scheme_id, "status": "ACTIVE", "condition.attribute": "required_document"},
        {"_id": 0},
    ).to_list(200)
    required_documents = []
    for dr in doc_rules:
        val = (dr.get("condition") or {}).get("value")
        name = str(val) if val is not None else (dr.get("rule_name") or "Required document")
        required_documents.append({
            "id": dr["id"],
            "name": name,
            "mandatory": bool((dr.get("condition") or {}).get("mandatory", True)),
            "evidence": dr.get("evidence"),
        })
    documents = await db.documents.find({"scheme_id": scheme_id}, {"_id": 0}).sort("discovered_at", 1).to_list(200)
    return {
        "scheme": scheme,
        "evaluation": evaluation,
        "required_documents": required_documents,
        "documents": documents,
        "language": use_lang,
    }


class ChecklistIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    checked: list[str] = Field(default_factory=list, max_length=500)


@router.get("/checklist")
async def get_checklist(request: Request, lang: Optional[str] = Query(None, pattern="^(en|mr|hi)$"), member: dict = Depends(student_only)):
    db = get_db(request)
    profile = await _get(db, member["user_id"])
    use_lang = lang or member.get("preferred_language") or "en"
    suggestions = await _compute_suggestions(db, profile, lang=use_lang)
    eligible_ids = [s["scheme_id"] for s in suggestions["eligible"]]
    doc_map: dict[str, dict] = {}
    if eligible_ids:
        doc_rules = await db.eligibility_rules.find(
            {"scheme_id": {"$in": eligible_ids}, "status": "ACTIVE", "condition.attribute": "required_document"},
            {"_id": 0},
        ).to_list(1000)
        scheme_names = {s["scheme_id"]: s["scheme_name"] for s in suggestions["eligible"]}
        for dr in doc_rules:
            val = (dr.get("condition") or {}).get("value")
            label = str(val).strip() if val is not None else (dr.get("rule_name") or "Required document").strip()
            key = label.lower()
            entry = doc_map.setdefault(key, {"key": key, "name": label, "schemes": []})
            sid = dr["scheme_id"]
            if not any(s["scheme_id"] == sid for s in entry["schemes"]):
                entry["schemes"].append({"scheme_id": sid, "scheme_name": scheme_names.get(sid, sid)})
    user = await db.users.find_one({"user_id": member["user_id"]}, {"_id": 0, "checked_documents": 1})
    return {
        "items": sorted(doc_map.values(), key=lambda x: x["name"].lower()),
        "checked": (user or {}).get("checked_documents") or [],
    }


@router.put("/checklist")
async def update_checklist(body: ChecklistIn, request: Request, member: dict = Depends(student_only)):
    db = get_db(request)
    await db.users.update_one(
        {"user_id": member["user_id"]},
        {"$set": {"checked_documents": body.checked, "updated_at": now_iso()}},
    )
    return {"checked": body.checked}
