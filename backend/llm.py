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

from emergentintegrations.llm.chat import LlmChat, UserMessage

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
