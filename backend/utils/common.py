"""Small shared helpers: ids, timestamps, hashing, audit logging."""
import hashlib
import re
import unicodedata
import uuid
from datetime import datetime, timezone
from typing import Optional


def new_id() -> str:
    return str(uuid.uuid4())


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def normalize_text(value: Optional[str]) -> str:
    text = unicodedata.normalize("NFKC", value or "")
    return re.sub(r"\s+", " ", text).strip()


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def scheme_dedupe_key(name: str, department: Optional[str]) -> str:
    return sha256(f"{normalize_text(name).casefold()}|{normalize_text(department).casefold()}")


async def audit(db, actor_user_id: Optional[str], action: str, target_type: Optional[str] = None,
                target_id: Optional[str] = None, details: Optional[dict] = None) -> None:
    await db.audit_logs.insert_one({
        "id": new_id(), "actor_user_id": actor_user_id, "action": action, "target_type": target_type,
        "target_id": target_id, "details": details, "created_at": now_iso(),
    })
