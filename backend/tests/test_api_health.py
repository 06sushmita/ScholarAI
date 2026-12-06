from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from main import create_app


@pytest.fixture
def client(real_settings):
    with TestClient(create_app(real_settings)) as c:
        yield c


class TestApiHealth:
    def test_ok(self, client):
        r = client.get("/api/health")
        body = r.json()
        assert r.status_code == 200 and body["status"] == "ok" and body["version"]
        assert r.headers.get("x-request-id")

    def test_request_id_echoed(self, client):
        assert client.get("/api/health", headers={"X-Request-ID": "abc-123"}).headers["x-request-id"] == "abc-123"

    def test_bad_request_id_replaced(self, client):
        assert client.get("/api/health", headers={"X-Request-ID": "<script>"}).headers["x-request-id"] != "<script>"


class TestDatabaseHealth:
    def test_connected(self, client):
        r = client.get("/api/health/database")
        assert r.status_code == 200 and r.json()["status"] == "connected" and r.json()["latency_ms"] >= 0

    def test_unavailable_returns_503(self, make_settings):
        with TestClient(create_app(make_settings(MONGO_URL="mongodb://127.0.0.1:1", DB_TIMEOUT_MS="300"))) as c:
            r = c.get("/api/health/database")
        assert r.status_code == 503 and r.json()["status"] == "unavailable" and r.json()["error"]


class TestLlmHealth:
    def test_configured(self, client):
        r = client.get("/api/health/llm")
        assert r.status_code == 200 and r.json()["status"] == "configured" and r.json()["live_check"] is None

    def test_not_configured_returns_503(self, make_settings):
        with TestClient(create_app(make_settings(EMERGENT_LLM_KEY=""))) as c:
            r = c.get("/api/health/llm")
        assert r.status_code == 503 and r.json()["status"] == "not_configured"

    def test_live_ok_mocked(self, make_settings):
        with patch("llm.LlmChat.send_message", new=AsyncMock(return_value='{"status":"ok"}')):
            with TestClient(create_app(make_settings())) as c:
                r = c.get("/api/health/llm?live=true")
        assert r.status_code == 200 and r.json()["status"] == "operational"

    def test_live_failure_returns_503(self, make_settings):
        with patch("llm.LlmChat.send_message", new=AsyncMock(side_effect=RuntimeError("boom"))):
            with TestClient(create_app(make_settings())) as c:
                r = c.get("/api/health/llm?live=true")
        assert r.status_code == 503 and r.json()["status"] == "error" and "boom" not in r.text

    def test_invalid_live_param(self, client):
        r = client.get("/api/health/llm?live=maybe")
        assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"


class TestErrors:
    def test_unknown_route_404_shape(self, client):
        r = client.get("/api/does-not-exist")
        assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"

    def test_method_not_allowed(self, client):
        assert client.post("/api/health").status_code == 405
