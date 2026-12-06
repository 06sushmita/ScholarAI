import asyncio
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from database import Database
from llm import LLMNotConfiguredError, LLMService, LLMTimeoutError
from main import create_app


class TestDatabaseIntegration:
    def test_real_mongo_ping(self, real_settings):
        async def run():
            db = Database(real_settings)
            ok = await db.connect()
            ping = await db.ping()
            db.close()
            return ok, ping
        ok, ping = asyncio.run(run())
        assert ok and ping["ok"] and ping["latency_ms"] is not None

    def test_unreachable_mongo_graceful(self, make_settings):
        async def run():
            db = Database(make_settings(MONGO_URL="mongodb://127.0.0.1:1", DB_TIMEOUT_MS="300"))
            ok = await db.connect()
            ping = await db.ping()
            db.close()
            return ok, ping
        ok, ping = asyncio.run(run())
        assert ok is False and ping["ok"] is False and "127.0.0.1" not in ping["error"]

    def test_ping_before_connect(self, make_settings):
        assert asyncio.run(Database(make_settings()).ping())["error"] == "NotConnected"


class TestLlmServiceConfig:
    def test_status_from_real_env(self, real_settings):
        status = LLMService(real_settings).config_status()
        assert status["configured"] is True and set(status) == {"configured", "provider", "model"}

    def test_not_configured_raises(self, make_settings):
        svc = LLMService(make_settings(EMERGENT_LLM_KEY=""))
        with pytest.raises(LLMNotConfiguredError):
            asyncio.run(svc.complete("s", "p"))

    def test_timeout_handled(self, make_settings):
        svc = LLMService(make_settings(LLM_TIMEOUT_SECONDS="0.05"))

        async def slow(*_):
            await asyncio.sleep(1)
        with patch("llm.LlmChat.send_message", new=slow):
            with pytest.raises(LLMTimeoutError):
                asyncio.run(svc.complete("s", "p"))

    def test_live_check_cached(self, make_settings):
        svc = LLMService(make_settings())
        mock = AsyncMock(return_value='{"status": "ok"}')
        with patch("llm.LlmChat.send_message", new=mock):
            first = asyncio.run(svc.live_check())
            second = asyncio.run(svc.live_check())
        assert first["ok"] and not first["cached"] and second["cached"] and mock.await_count == 1

    def test_live_check_single_flight(self, make_settings):
        svc = LLMService(make_settings())

        async def slow(*_):
            await asyncio.sleep(0.1)
            return '{"status": "ok"}'
        mock = AsyncMock(side_effect=slow)

        async def run():
            return await asyncio.gather(*[svc.live_check() for _ in range(5)])
        with patch("llm.LlmChat.send_message", new=mock):
            results = asyncio.run(run())
        assert mock.await_count == 1 and sum(not r["cached"] for r in results) == 1

    def test_live_check_invalid_reply(self, make_settings):
        svc = LLMService(make_settings())
        with patch("llm.LlmChat.send_message", new=AsyncMock(return_value="hello")):
            res = asyncio.run(svc.live_check(force=True))
        assert res["ok"] is False and res["error"] == "llm_invalid_response"


@pytest.mark.live
def test_live_llm_call(real_settings):
    # The LLM library leaves a background worker task that never cancels, so avoid asyncio.run teardown.
    loop = asyncio.new_event_loop()
    res = loop.run_until_complete(asyncio.wait_for(LLMService(real_settings).live_check(force=True), 90))
    assert res["ok"], res


def test_app_starts_with_real_config(real_settings):
    with TestClient(create_app(real_settings)) as c:
        assert c.get("/api/health").status_code == 200
