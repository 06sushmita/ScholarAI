from fastapi import APIRouter, Depends, Request

from routes.deps import current_member, get_db

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.get("/me")
async def me(request: Request, member: dict = Depends(current_member)):
    has_profile = await get_db(request).student_profiles.count_documents({"user_id": member["user_id"]}, limit=1) > 0
    return {"user_id": member["user_id"], "email": member.get("email"), "role": member["role"], "has_profile": bool(has_profile)}
