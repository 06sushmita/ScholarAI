import hashlib
import hmac
import re
import secrets
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator

from routes.deps import current_member, get_db
from utils.common import now_iso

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
