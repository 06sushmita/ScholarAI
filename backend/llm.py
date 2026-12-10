"""Single entry point for every LLM call in the project.

LLMs are used only to extract/organise information, never to decide eligibility.
"""
import asyncio
import json
import logging
import re
import time
import uuid
from typing import Iterable, Optional

try:
    from emergentintegrations.llm.chat import LlmChat, UserMessage
except ImportError:
    LlmChat = None
    UserMessage = None

from config import Settings

logger = logging.getLogger("app.llm")

LIVE_CHECK_CACHE_SECONDS = 300
_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


class LLMError(Exception):
    code = "llm_error"


class LLMNotConfiguredError(LLMError):
    code = "llm_not_configured"


class LLMTimeoutError(LLMError):
    code = "llm_timeout"


class LLMResponseError(LLMError):
    code = "llm_invalid_response"


def parse_json_response(text: str, required_keys: Iterable[str] = ()) -> dict:
    """Validate that an LLM reply is a JSON object containing the required keys."""
    if not isinstance(text, str) or not text.strip():
        raise LLMResponseError("Empty LLM response")
    cleaned = _FENCE_RE.sub("", text.strip())
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise LLMResponseError("LLM response is not valid JSON") from exc
    if not isinstance(data, dict):
        raise LLMResponseError("LLM response must be a JSON object")
    missing = [k for k in required_keys if k not in data]
    if missing:
        raise LLMResponseError(f"LLM response missing keys: {', '.join(missing)}")
    return data


class LLMService:
    def __init__(self, settings: Settings):
        self._settings = settings
        self._live_cache: Optional[tuple[float, dict]] = None
        self._live_lock = asyncio.Lock()

    @property
    def configured(self) -> bool:
        return self._settings.llm_configured

    def config_status(self) -> dict:
        return {
            "configured": self.configured,
            "provider": self._settings.llm_provider,
            "model": self._settings.llm_model,
        }

    async def complete(self, system_message: str, prompt: str, timeout: Optional[float] = None) -> str:
        if not self.configured:
            raise LLMNotConfiguredError("EMERGENT_LLM_KEY is not configured")
        if LlmChat is None or UserMessage is None:
            raise LLMError("Emergent LLM integration is not installed")
        chat = LlmChat(
            api_key=self._settings.emergent_llm_key,
            session_id=f"msea-{uuid.uuid4()}",
            system_message=system_message,
        ).with_model(self._settings.llm_provider, self._settings.llm_model)
        try:
            reply = await asyncio.wait_for(
                chat.send_message(UserMessage(text=prompt)),
                timeout=timeout or self._settings.llm_timeout_seconds,
            )
        except asyncio.TimeoutError as exc:
            raise LLMTimeoutError("LLM request timed out") from exc
        except LLMError:
            raise
        except Exception as exc:
            logger.error("LLM request failed", extra={"error_type": type(exc).__name__})
            raise LLMError(f"LLM request failed ({type(exc).__name__})") from exc
        if not isinstance(reply, str) or not reply.strip():
            raise LLMResponseError("Empty LLM response")
        return reply

    async def extract_json(self, system_message: str, prompt: str, required_keys: Iterable[str] = ()) -> dict:
        return parse_json_response(await self.complete(system_message, prompt), required_keys)

    async def live_check(self, force: bool = False) -> dict:
        """Minimal real call, cached and single-flight to avoid unnecessary LLM usage."""
        async with self._live_lock:
            now = time.monotonic()
            if not force and self._live_cache and now - self._live_cache[0] < LIVE_CHECK_CACHE_SECONDS:
                return {**self._live_cache[1], "cached": True}
            return await self._run_live_check(now)

    async def _run_live_check(self, now: float) -> dict:
        start = time.perf_counter()
        try:
            data = await self.extract_json(
                "You are a health check. Reply only with JSON.",
                'Reply with exactly {"status": "ok"}',
                required_keys=("status",),
            )
            ok = data.get("status") == "ok"
            result = {"ok": ok, "error": None if ok else "unexpected_reply"}
        except LLMError as exc:
            result = {"ok": False, "error": exc.code}
        result["latency_ms"] = round((time.perf_counter() - start) * 1000, 2)
        result["checked_at"] = time.time()
        self._live_cache = (now, result)
        return {**result, "cached": False}


# ---------- Phase 2: two-pass eligibility condition extraction ----------
OPERATORS = ["eq", "neq", "in", "not_in", "lt", "lte", "gt", "gte", "between", "is_true", "is_false", "exists", "unclear"]
MANDATORY = ["mandatory", "optional", "unclear"]
UNMAPPED_REASONS = ["vague_wording", "missing_threshold", "conflicting_sources", "unclear_course", "unclear_operator",
                    "unsupported_by_source", "cannot_be_deterministic", "requires_human_interpretation", "other"]
TRANSIENT_RETRIES = 2

PASS1_SYSTEM = """You extract scholarship eligibility conditions for the Government of Maharashtra MahaDBT 2.0 portal.
Rules:
- Use ONLY the numbered source segments given. Never use outside knowledge or what is "common" for other schemes.
- Every condition must cite one segment id in source_ref and an EXACT verbatim quotation copied from that segment.
- Do not decide anyone's eligibility. Do not invent values. If a threshold, operator or unit is unclear, say so.
- Keep the original wording: "below Rs. 2 lakh" is operator "lt", not "lte". "up to"/"not exceeding" is "lte".
- Distinguish annual vs monthly income (value_basis). Amounts in INR as plain numbers (2 lakh = 200000) plus original_amount text.
Return ONLY JSON: {"conditions": [{"condition_name": str, "category": str, "original_wording": str,
"normalized_interpretation": str, "student_attribute": one of ATTRS, "operator": one of OPS, "value": any|null,
"unit": str|null, "value_basis": "annual"|"monthly"|"not_applicable"|"unknown", "original_amount": str|null,
"mandatory": "mandatory"|"optional"|"unclear", "source_ref": str, "section_heading": str|null, "quotation": str,
"confidence": "high"|"medium"|"low", "uncertainty_notes": str|null}]}
If the sources contain no eligibility conditions, return {"conditions": []}."""

PASS2_SYSTEM = """You verify candidate scholarship eligibility conditions against the SAME numbered source segments.
For each candidate decide: is it supported verbatim by its segment? contradictory with another segment? missing values?
ambiguous wording or operator? convertible into deterministic logic on ONE student attribute?
Return ONLY JSON: {"rules": [{"candidate_index": int, "rule_name": str, "description": str, "student_attribute": one of ATTRS,
"operator": one of OPS, "expected_value": any, "data_type": "number"|"string"|"boolean"|"enum"|"date"|"list",
"mandatory": "mandatory"|"optional"|"unclear", "applicability": str|null, "source_ref": str, "quotation": str,
"verification_status": "verified"|"needs_manual_verification", "issues": [str]}],
"unmapped": [{"candidate_index": int|null, "description": str, "quotation": str|null, "source_ref": str|null,
"reason": one of REASONS}]}
Put every candidate in exactly one of rules or unmapped. Never invent rules not in the candidates."""


async def _complete_with_retry(service: "LLMService", system: str, prompt: str, required_keys, label: str) -> tuple:
    meta = {"label": label, "provider": service._settings.llm_provider, "model": service._settings.llm_model,
            "prompt_chars": len(system) + len(prompt), "attempts": 0, "errors": []}
    last_exc = None
    for attempt in range(TRANSIENT_RETRIES + 1):
        meta["attempts"] = attempt + 1
        start = time.perf_counter()
        try:
            text = await service.complete(system, prompt)
            meta["response_chars"] = len(text)
            meta["latency_ms"] = round((time.perf_counter() - start) * 1000, 1)
            return parse_json_response(text, required_keys), meta
        except LLMNotConfiguredError:
            raise
        except LLMError as exc:  # timeouts, provider errors and invalid JSON are retried
            last_exc = exc
            meta["errors"].append(exc.code)
            logger.warning("LLM call failed", extra={"label": label, "attempt": attempt + 1, "error_type": exc.code})
            await asyncio.sleep(min(2 ** attempt, 8))
    raise type(last_exc)(f"{label} failed after {meta['attempts']} attempts") from last_exc


def _segments_text(segments: list) -> str:
    return "\n\n".join(f"[{s['ref']}] ({s['source_type']}{', page ' + str(s['page_number']) if s.get('page_number') else ''}"
                       f"{', section: ' + s['heading'] if s.get('heading') else ''})\n{s['text']}" for s in segments)


def _fill(template: str, attrs: list) -> str:
    return (template.replace("ATTRS", json.dumps(attrs)).replace("OPS", json.dumps(OPERATORS))
            .replace("REASONS", json.dumps(UNMAPPED_REASONS)))


async def extract_candidate_conditions(service: "LLMService", scheme_name: str, segments: list, attrs: list) -> tuple:
    prompt = f"Scheme: {scheme_name}\n\nSOURCE SEGMENTS:\n{_segments_text(segments)}"
    data, meta = await _complete_with_retry(service, _fill(PASS1_SYSTEM, attrs), prompt, ("conditions",), "pass1_candidates")
    if not isinstance(data["conditions"], list):
        raise LLMResponseError("conditions must be a list")
    return [c for c in data["conditions"] if isinstance(c, dict)], meta


async def verify_and_draft_rules(service: "LLMService", scheme_name: str, segments: list, candidates: list, attrs: list) -> tuple:
    prompt = (f"Scheme: {scheme_name}\n\nSOURCE SEGMENTS:\n{_segments_text(segments)}\n\n"
              f"CANDIDATES (index: object):\n" + "\n".join(f"{i}: {json.dumps(c, ensure_ascii=False)}" for i, c in enumerate(candidates)))
    data, meta = await _complete_with_retry(service, _fill(PASS2_SYSTEM, attrs), prompt, ("rules", "unmapped"), "pass2_verify")
    if not isinstance(data["rules"], list) or not isinstance(data["unmapped"], list):
        raise LLMResponseError("rules and unmapped must be lists")
    return data, meta
