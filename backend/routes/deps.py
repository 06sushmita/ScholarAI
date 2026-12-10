"""Auth + role dependencies (Emergent-managed Clerk identity; roles live in our users collection)."""
import os

import requests
from fastapi import Depends, HTTPException, Request
from pymongo import ReturnDocument
from starlette.concurrency import run_in_threadpool

from clerk_auth import require_user
from db_schema import ROLES
from utils.common import now_iso

DEFAULT_ROLE = "student"
RETIRED_ROLES = {"member": "student"}
RANK = {r: len(ROLES) - i for i, r in enumerate(ROLES)}
ENV = "live" if os.environ.get("CLERK_PUBLISHABLE_KEY", "").startswith("pk_live_") else "preview"
IN_ENV = {"env": {"$in": [ENV, None]}}


def get_db(request: Request):
    return request.app.state.db.db


def effective_role(role) -> str:
    role = RETIRED_ROLES.get(role, role)
    return role if role in ROLES else DEFAULT_ROLE


def _clerk_identity(user_id: str, admin_emails: frozenset) -> tuple:
    """One Clerk lookup on first sign-in: (primary email, is_admin with verified email)."""
    r = requests.get(f"https://api.clerk.com/v1/users/{user_id}", timeout=10,
                     headers={"Authorization": f"Bearer {os.environ['CLERK_SECRET_KEY']}", "User-Agent": "emergent-app"})
    r.raise_for_status()
    emails = r.json().get("email_addresses", [])
    verified = [e["email_address"].lower() for e in emails if (e.get("verification") or {}).get("status") == "verified"]
    primary = verified[0] if verified else (emails[0]["email_address"].lower() if emails else None)
    return primary, any(e in admin_emails for e in verified)


async def current_member(request: Request, user: dict = Depends(require_user)) -> dict:
    db = get_db(request)
    uid = user["user_id"]
    member = await db.users.find_one({"user_id": uid}, {"_id": 0})
    if member is None or not member.get("role"):
        if not os.environ.get("CLERK_SECRET_KEY"):
            raise HTTPException(status_code=401, detail="Session expired. Please sign in again.")
        email, is_admin = await run_in_threadpool(_clerk_identity, uid, request.app.state.settings.admin_emails)
        role = "admin" if is_admin else DEFAULT_ROLE
        now = now_iso()
        await db.users.update_one({"user_id": uid, "role": {"$in": [None, ""]}}, {"$set": {"role": role, "updated_at": now}})
        member = await db.users.find_one_and_update(
            {"user_id": uid}, {"$setOnInsert": {"user_id": uid, "role": role, "email": email, "created_at": now, "updated_at": now}},
            upsert=True, projection={"_id": 0}, return_document=ReturnDocument.AFTER)
    if member.get("env") != ENV:
        await db.users.update_one({"user_id": uid}, {"$set": {"env": ENV}})
    return {**member, "env": ENV, "role": effective_role(member["role"])}


def require_role(*roles: str):
    async def check(member: dict = Depends(current_member)) -> dict:
        if member["role"] not in roles:
            raise HTTPException(status_code=403, detail="Not allowed")
        return member
    return check
