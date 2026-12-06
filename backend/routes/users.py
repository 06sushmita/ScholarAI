from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from db_schema import ROLES
from routes.deps import IN_ENV, RANK, effective_role, get_db, require_role
from utils.common import audit, now_iso

router = APIRouter(prefix="/api/users", tags=["users"])


class RoleIn(BaseModel):
    role: str


@router.get("")
async def list_users(request: Request, admin: dict = Depends(require_role("admin"))):
    people = await get_db(request).users.find(IN_ENV, {"_id": 0}).sort("created_at", -1).to_list(1000)
    return {"roles": [r for r in ROLES if RANK[r] <= RANK[admin["role"]]],
            "users": [{**p, "role": effective_role(p.get("role"))} for p in people]}


@router.patch("/{user_id}/role")
async def set_role(user_id: str, body: RoleIn, request: Request, admin: dict = Depends(require_role("admin"))):
    db = get_db(request)
    if body.role not in ROLES or RANK[body.role] > RANK[admin["role"]]:
        raise HTTPException(status_code=403, detail="Not allowed")
    target = await db.users.find_one({"user_id": user_id, **IN_ENV}, {"_id": 0})
    if target is None:
        raise HTTPException(status_code=404, detail="Not found")
    if (effective_role(target.get("role")) == "admin" and body.role != "admin"
            and await db.users.count_documents({"role": "admin", **IN_ENV}) <= 1):
        raise HTTPException(status_code=409, detail="Keep at least one admin")
    await db.users.update_one({"user_id": user_id}, {"$set": {"role": body.role, "updated_at": now_iso()}})
    await audit(db, admin["user_id"], "user.role_changed", "user", user_id, {"from": target.get("role"), "to": body.role})
    return {"user_id": user_id, "role": body.role}
