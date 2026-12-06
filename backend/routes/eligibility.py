"""Signed-in user eligibility check (age is derived from date_of_birth; send date_of_birth, not age) for one scheme (deterministic engine, active approved rules only)."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from clerk_auth import require_user
from routes.deps import get_db
from services.eligibility import service as elig
from services.eligibility.attributes import BENEFICIARY_TYPES, AttributeError_, registry_payload, validate_attributes

router = APIRouter(prefix="/api/eligibility", tags=["eligibility"])


class CheckIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scheme_id: str = Field(..., min_length=1, max_length=100)
    beneficiary_type: Literal[tuple(BENEFICIARY_TYPES)]
    attributes: dict[str, Any] = Field(default_factory=dict)


@router.get("/attributes")
async def attributes(_: dict = Depends(require_user)):
    return registry_payload()


@router.post("/check")
async def check(body: CheckIn, request: Request, user: dict = Depends(require_user)):
    db = get_db(request)
    since = (datetime.now(ZoneInfo("UTC")) - timedelta(minutes=1)).isoformat()
    if await db.eligibility_evaluations.count_documents({"created_by": user["user_id"], "created_at": {"$gte": since}}) >= 20:
        raise HTTPException(status_code=429, detail="Too many checks in a minute. Please wait a moment and try again.")
    if not await db.scholarships.find_one({"id": body.scheme_id}, {"_id": 1}):
        raise HTTPException(status_code=404, detail="Scheme not found")
    try:
        attrs = validate_attributes(body.attributes)
    except AttributeError_ as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    as_of = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    results = await elig.evaluate(db, attrs, as_of, None, [body.scheme_id])
    profile = {"beneficiary_type": body.beneficiary_type, "data_provenance": "user_check"}
    doc = await elig.store_evaluation(db, user, profile, attrs, as_of, {"scheme_ids": [body.scheme_id]}, results)
    return {"id": doc["id"], "as_of": doc["as_of"], "result": results[0] if results else None}
