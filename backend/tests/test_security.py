import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from main import create_app

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def client(real_settings):
    with TestClient(create_app(real_settings)) as c:
        yield c


@pytest.mark.parametrize("path", ["/api/health", "/api/health/database", "/api/health/llm"])
def test_health_never_returns_secrets(client, real_settings, path):
    text = client.get(path).text
    for secret in [real_settings.emergent_llm_key, real_settings.mongo_url, "mongodb://", "sk-emergent", "EMERGENT_LLM_KEY"]:
        assert secret not in text


def test_db_error_does_not_leak_connection_string(make_settings):
    url = "mongodb://admin:SuperSecret@127.0.0.1:1/x"
    with TestClient(create_app(make_settings(MONGO_URL=url, DB_TIMEOUT_MS="300"))) as c:
        text = c.get("/api/health/database").text
    assert "SuperSecret" not in text and "admin:" not in text


def test_cors_rejects_unknown_origin(client):
    r = client.options("/api/health", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"})
    assert r.headers.get("access-control-allow-origin") != "https://evil.example"


def test_cors_allows_configured_origin(client, real_settings):
    origin = real_settings.cors_origins[0]
    r = client.get("/api/health", headers={"Origin": origin})
    assert r.headers.get("access-control-allow-origin") == origin


@pytest.mark.parametrize("path", ["backend/.env", "frontend/.env"])
def test_env_files_ignored_by_git(path):
    result = subprocess.run(["git", "check-ignore", "-q", path], cwd=ROOT)
    assert result.returncode == 0, f"{path} is not git-ignored"


def test_env_example_not_ignored():
    assert subprocess.run(["git", "check-ignore", "-q", ".env.example"], cwd=ROOT).returncode == 1


def test_frontend_source_has_no_secrets():
    for f in (ROOT / "frontend" / "src").rglob("*.js*"):
        text = f.read_text(errors="ignore")
        assert "sk-emergent" not in text and "EMERGENT_LLM_KEY" not in text and "MONGO_URL" not in text, f


def test_llm_calls_only_in_llm_module():
    offenders = [p for p in (ROOT / "backend").rglob("*.py")
                 if "emergentintegrations" in p.read_text(errors="ignore") and p.name != "llm.py" and "tests" not in p.parts]
    assert offenders == []
