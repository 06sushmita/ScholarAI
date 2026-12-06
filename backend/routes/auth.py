import hashlib
import hmac
import re
import secrets
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator

from clerk_auth import create_local_token
from routes.deps import DEFAULT_ROLE, ENV, current_member, get_db
from utils.common import new_id, now_iso

router = APIRouter(prefix="/api/auth", tags=["auth"])
LANGUAGES = ("en", "mr", "hi")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_REQUIRED_COMPLETE = ("annual_family_income", "category", "education_level", "domicile_maharashtra")


def _hash_password(password: str, salt: Optional[str] = None) -> str:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000).hex()
    return f"{salt}${digest}"


def _verify_password(password: str, stored: str) -> bool:
    if "$" not in stored:
        return False
    salt, digest = stored.split("$", 1)
    candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000).hex()
    return hmac.compare_digest(candidate, digest)


def _is_profile_complete(profile: Optional[dict]) -> bool:
    if not profile:
        return False
    return all(profile.get(k) is not None for k in _REQUIRED_COMPLETE)


async def _me_payload(db, member: dict) -> dict:
    profile = await db.student_profiles.find_one({"user_id": member["user_id"]}, {"_id": 0})
    return {
        "user_id": member["user_id"],
        "email": member.get("email"),
        "role": member["role"],
        "preferred_language": member.get("preferred_language") or "en",
        "has_profile": profile is not None,
        "profile_complete": _is_profile_complete(profile),
    }


class RegisterIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    email: str = Field(..., min_length=3, max_length=200)
    password: str = Field(..., min_length=8, max_length=128)
    preferred_language: Literal[LANGUAGES] = "en"

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        v = v.lower()
        if not _EMAIL_RE.match(v):
            raise ValueError("Enter a valid email address")
        return v


class LoginIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    email: str = Field(..., min_length=3, max_length=200)
    password: str = Field(..., min_length=1, max_length=128)
    preferred_language: Optional[Literal[LANGUAGES]] = None

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        return v.lower()


class MeUpdateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    preferred_language: Literal[LANGUAGES]


@router.post("/register", status_code=201)
async def register(body: RegisterIn, request: Request):
    db = get_db(request)
    existing = await db.users.find_one({"email": body.email}, {"_id": 1})
    if existing:
        raise HTTPException(status_code=409, detail="An account with this email already exists")
    admin_emails = request.app.state.settings.admin_emails
    role = "admin" if body.email in admin_emails else DEFAULT_ROLE
    now = now_iso()
    user_doc = {
        "user_id": f"local_{new_id()}",
        "email": body.email,
        "password_hash": _hash_password(body.password),
        "role": role,
        "preferred_language": body.preferred_language,
        "env": ENV,
        "created_at": now,
        "updated_at": now,
    }
    await db.users.insert_one(dict(user_doc))
    token = create_local_token(user_doc["user_id"], user_doc["email"], role)
    return {"token": token, "user": await _me_payload(db, user_doc)}


@router.post("/login")
async def login(body: LoginIn, request: Request):
    db = get_db(request)
    user = await db.users.find_one({"email": body.email}, {"_id": 0})
    if not user or not user.get("password_hash") or not _verify_password(body.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    if body.preferred_language and body.preferred_language != user.get("preferred_language"):
        await db.users.update_one(
            {"user_id": user["user_id"]},
            {"$set": {"preferred_language": body.preferred_language, "updated_at": now_iso()}},
        )
        user["preferred_language"] = body.preferred_language
    token = create_local_token(user["user_id"], user["email"], user["role"])
    return {"token": token, "user": await _me_payload(db, user)}


@router.get("/me")
async def me(request: Request, member: dict = Depends(current_member)):
    return await _me_payload(get_db(request), member)


@router.patch("/me")
async def update_me(body: MeUpdateIn, request: Request, member: dict = Depends(current_member)):
    db = get_db(request)
    await db.users.update_one(
        {"user_id": member["user_id"]},
        {"$set": {"preferred_language": body.preferred_language, "updated_at": now_iso()}},
    )
    updated = {**member, "preferred_language": body.preferred_language}
    return await _me_payload(db, updated)
