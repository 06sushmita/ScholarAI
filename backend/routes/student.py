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


MAX_SUGGESTIONS = 7
_SCHOOL_LEVELS = {"pre_matric", "ssc"}
_POST_SCHOOL_LEVELS = {"hsc", "iti", "diploma", "undergraduate", "postgraduate", "doctorate"}
_MINORITY_RELIGIONS = {"muslim", "islam", "christian", "sikh", "buddhist", "jain", "parsi", "zoroastrian", "jew", "jewish"}
_CATEGORY_TOKENS = {
    "OPEN": ("general", "open category", "open"),
    "EWS": ("ews", "economically weaker"),
    "SC": ("scheduled caste", " sc ", "(sc)", "-sc-"),
    "ST": ("scheduled tribe", " st ", "(st)", "-st-"),
    "OBC": ("other backward", "obc"),
    "SBC": ("special backward", "sbc"),
    "SEBC": ("socially and educationally backward", "sebc"),
    "VJ_A": ("vjnt", "vimukta", "vj"),
    "NT_B": ("vjnt", "nomadic tribe", "nt"),
    "NT_C": ("vjnt", "nomadic tribe", "nt"),
    "NT_D": ("vjnt", "nomadic tribe", "nt"),
}


def _profile_relevance_score(result: dict, attrs: dict) -> int:
    """Rank schemes by how specifically they match the user's profile attributes."""
    score = len(result.get("satisfied") or []) * 10
    cat = (result.get("category") or "").lower()
    name = (result.get("scheme_name") or "").lower()
    padded_name = f" {name} "
    satisfied_attrs = {c.get("attribute") for c in (result.get("conditions") or []) if c.get("result") == "TRUE"}

    edu = attrs.get("education_level")
    if edu in _SCHOOL_LEVELS:
        if "school" in cat or "pre-matric" in name or "pre matric" in name:
            score += 30
        elif "college" in cat or "post-matric" in name or "post matric" in name or "phd" in name or "higher education" in name:
            score -= 30
    elif edu in _POST_SCHOOL_LEVELS:
        if "college" in cat or "post-matric" in name or "post matric" in name or "higher education" in name or "technical" in name:
            score += 25
        elif "school" in cat or "pre-matric" in name or "pre matric" in name:
            score -= 30
        if edu != "hsc" and "junior level" in name:
            score -= 20
        if edu == "hsc" and any(k in name for k in ("11th", "12th", "junior")):
            score += 25
        if edu == "doctorate" and any(k in name for k in ("phd", "ph.d", "fellowship", "research")):
            score += 25
        if edu in ("diploma", "iti") and any(k in name for k in ("diploma", "iti", "technical", "vocational")):
            score += 20

    user_cat = attrs.get("category")
    if user_cat:
        if user_cat != "OPEN" and "category" in satisfied_attrs:
            score += 20
        user_tokens = _CATEGORY_TOKENS.get(user_cat, ())
        matched_own_cat = any(tok in padded_name for tok in user_tokens)
        if matched_own_cat:
            score += 35
        else:
            # Penalize schemes explicitly named for a different reservation category
            for other_cat, tokens in _CATEGORY_TOKENS.items():
                if other_cat != user_cat and any(tok in padded_name for tok in tokens):
                    score -= 40
                    break

    religion = (attrs.get("religion") or "").strip().lower()
    if "minority" in name and religion:
        if religion in _MINORITY_RELIGIONS:
            score += 30
        else:
            score -= 100

    if attrs.get("disability") is True and ("disability" in satisfied_attrs or "divyang" in cat or "disability" in name):
        score += 25
    elif attrs.get("disability") is False and ("divyang" in cat or "disability" in name):
        score -= 50

    if attrs.get("is_farmer") is True and ("is_farmer" in satisfied_attrs or "farmer" in name):
        score += 15
    if attrs.get("hostel_resident") is True and ("hostel_resident" in satisfied_attrs or "hostel" in name):
        score += 15
    if attrs.get("gender") == "female" and ("gender" in satisfied_attrs or "girl" in name or "women" in name):
        score += 15
    if attrs.get("annual_family_income") is not None and "annual_family_income" in satisfied_attrs:
        score += 10
    return score


def _top_unique(items: list, limit: int, seen_names: set) -> list:
    out = []
    for r in items:
        key = (r.get("scheme_name") or "").strip().lower()
        if key in seen_names:
            continue
        seen_names.add(key)
        out.append(r)
        if len(out) >= limit:
            break
    return out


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
    seen_names = set()
    eligible_sorted = sorted(
        [r for r in verified_results if r["status"] == ELIGIBLE],
        key=lambda r: (-_profile_relevance_score(r, attrs), (r["scheme_name"] or "").lower()),
    )
    eligible = _top_unique(eligible_sorted, MAX_SUGGESTIONS, seen_names)
    remaining = max(0, MAX_SUGGESTIONS - len(eligible))
    need_sorted = sorted(
        [r for r in verified_results if r["status"] == NEEDS_INFO],
        key=lambda r: (len(r.get("missing_fields") or []), -_profile_relevance_score(r, attrs), (r["scheme_name"] or "").lower()),
    )
    need_more_info = _top_unique(need_sorted, remaining, seen_names)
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


def _clean_sections(sections: list) -> list:
    """Strip scraper-bleed trailing headings, empty wrapper sections, and duplicates."""
    if not sections:
        return []
    cleaned = []
    seen = set()
    for i, s in enumerate(sections):
        heading = (s.get("heading") or "").strip()
        text = (s.get("text") or "").strip()
        if i + 1 < len(sections):
            next_h = (sections[i + 1].get("heading") or "").strip()
            if next_h and text.lower().endswith(next_h.lower()):
                text = text[: len(text) - len(next_h)].strip()
        for suffix in (" FAQs", " FAQ"):
            if text.endswith(suffix):
                text = text[: -len(suffix)].strip()
        if not text:
            continue
        if heading.lower() == "documents required" and text.lower() in ("required documents as per gr", "as per gr"):
            continue
        key = (heading.lower(), text.lower())
        if key in seen:
            continue
        seen.add(key)
        cleaned.append({**s, "heading": heading, "text": text})
    return cleaned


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
    content = None
    if scheme.get("latest_content_version"):
        content = await db.scheme_extracted_content.find_one(
            {"scheme_id": scheme_id, "version": scheme["latest_content_version"]},
            {"_id": 0},
        )
        if content and content.get("sections"):
            content = {**content, "sections": _clean_sections(content["sections"])}
    return {
        "scheme": scheme,
        "evaluation": evaluation,
        "required_documents": required_documents,
        "documents": documents,
        "content": content,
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
