from fastapi import APIRouter, Depends, HTTPException, Request
from pymongo.errors import DuplicateKeyError

from routes.deps import get_db, require_role
from schemas.profile import ProfileCreate, ProfileUpdate, to_storage
from utils.common import audit, new_id, now_iso

router = APIRouter(prefix="/api/student", tags=["student"])
student_only = require_role("student")


async def _get(db, user_id):
    return await db.student_profiles.find_one({"user_id": user_id}, {"_id": 0})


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
    result = await db.student_profiles.update_one({"user_id": member["user_id"]}, {"$set": {**changes, "updated_at": now_iso()}})
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Profile not created yet")
    profile = await _get(db, member["user_id"])
    await audit(db, member["user_id"], "profile.updated", "student_profile", profile["id"], {"fields": sorted(changes)})
    return profile
