"""Phase 1 test helpers: isolated test DB, locally signed RS256 tokens, synthetic MahaDBT fixtures.

All HTML here is SYNTHETIC TEST DATA ("Test Scheme ..."), never real scheme information.
"""
import os
import time
import uuid

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

import clerk_auth
import routes.deps as deps
from config import load_settings
from main import create_app
from services.mahadbt.discovery import DiscoveryService

_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
BASE = "https://mahadbt2.maharashtra.gov.in"


class _FakeJwks:
    def get_signing_key_from_jwt(self, token):
        return type("K", (), {"key": _KEY.public_key()})()


def make_token(sub: str, exp_delta: int = 600, key=None) -> str:
    now = int(time.time())
    return jwt.encode({"sub": sub, "sid": "sess_" + sub, "iat": now, "nbf": now - 1, "exp": now + exp_delta},
                      key or _KEY, algorithm="RS256")


def auth(sub, **kw):
    return {"Authorization": f"Bearer {make_token(sub, **kw)}"}


ADMIN_IDS = {"user_admin_test"}


@pytest.fixture
def phase1_settings():
    env = dict(os.environ)
    env["DB_NAME"] = f"msea_test_{uuid.uuid4().hex[:8]}"
    env["MAHADBT_REQUEST_INTERVAL_SECONDS"] = "0.001"
    return load_settings(env)


@pytest.fixture
def app_client(phase1_settings, monkeypatch):
    monkeypatch.setenv("CLERK_SECRET_KEY", os.environ.get("CLERK_SECRET_KEY") or "sk_test_dummy")
    monkeypatch.setattr(clerk_auth, "_jwks_client", lambda _sk: _FakeJwks())
    monkeypatch.setattr(deps, "_clerk_identity", lambda uid, _admins: (f"{uid}@example.com", uid in ADMIN_IDS))
    app = create_app(phase1_settings)
    with TestClient(app) as client:
        client.app_db = app.state.db.db
        yield client
        app.state.db.client.drop_database(phase1_settings.db_name)


async def no_sleep(_):
    return None


class FakePortal:
    """Synthetic MahaDBT 2.0 stand-in; records every requested URL."""

    def __init__(self):
        self.requested = []
        self.delta_failures = 2
        self.robots_status = 200
        self.alpha_variant = 1

    def handler(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        self.requested.append(url)
        path = request.url.path
        html = lambda body, status=200: httpx.Response(status, headers={"content-type": "text/html; charset=utf-8"}, text=body)
        if path == "/robots.txt":
            if self.robots_status == "timeout":
                raise httpx.ConnectTimeout("timeout")
            return httpx.Response(self.robots_status, text="User-agent: *\nDisallow: /private\n")
        if path == "/college-student":
            return html(LISTING_HTML)
        if path == "/scheme/alpha/details":
            return html(ALPHA_DETAILS.replace("{V}", str(self.alpha_variant)))
        if path == "/scheme/beta/details":
            return html(BETA_DETAILS)
        if path == "/scheme/delta/details":
            if self.delta_failures > 0:
                self.delta_failures -= 1
                return html("busy", 503)
            return html(BETA_DETAILS.replace("Test Scheme Beta", "Test Scheme Delta"))
        if path == "/scheme/epsilon/details":
            return httpx.Response(302, headers={"location": f"{BASE}/login?returnUrl=/scheme/epsilon/details"})
        if path == "/login":
            return html('<form><input name="u"><input type="password" name="p"></form>')
        return html("not found", 404)


def portal_factory(portal: FakePortal, settings):
    transport = httpx.MockTransport(portal.handler)
    return lambda db: DiscoveryService(db, settings, transport=transport, sleep=no_sleep)


LISTING_HTML = f"""
<html><body><h1>College student schemes</h1>
<h3>Test Department One</h3>
<table><tr><th>Scheme</th><th>Actions</th></tr>
<tr><td>Test Scheme Alpha</td><td><a href="/scheme/alpha/details">Details</a> <a href="https://gr.maharashtra.gov.in/alpha.pdf">GR</a> <a href="/apply/alpha">Apply</a></td></tr>
<tr><td>Test Scheme Gamma</td><td><a href="/private/gamma">Details</a> <a href="/docs/gamma-gr.pdf">G.R.</a></td></tr>
<tr><td>Test Scheme Epsilon</td><td><a href="/scheme/epsilon/details">Details</a></td></tr>
</table>
<h3>Test Department Two</h3>
<div class="card"><h4>Test Scheme Beta</h4><span class="category">Category: Test Category</span>
<button onclick="location.href='/scheme/beta/details'">तपशील</button><button onclick="location.href='{BASE}/gr/beta.pdf'">GR</button></div>
<div class="card"><h4>Test Scheme Delta</h4><a href="/scheme/delta/details">View Details</a></div>
<div class="card"><h4>Test Scheme Zeta</h4><a href="javascript:void(0)">Details</a></div>
</body></html>"""

ALPHA_DETAILS = """
<html><body><header>Portal header</header><main>
<h2>Test Scheme Alpha</h2>
<h3>Scheme Description</h3><p>Synthetic description text for testing only, version {V}.</p>
<h3>Eligibility Criteria</h3><ul><li>Synthetic condition one for automated tests.</li><li>Synthetic condition two.</li></ul>
<h3>Income Limit</h3><p>Synthetic income text used only by unit tests.</p>
<h3>Documents Required</h3><ul><li>Synthetic document A</li></ul>
<p><a href="/docs/alpha-guidelines.pdf">Scheme guidelines</a> <a href="/docs/alpha-gr.pdf">GR</a>
<a href="https://gr.maharashtra.gov.in/x.pdf">Download resolution</a></p>
</main><footer>footer</footer></body></html>"""

BETA_DETAILS = """
<html><body><div class="scheme-details"><h2>Test Scheme Beta</h2>
<table><tr><th>Benefits</th><td>Synthetic benefit text for tests only, long enough to count.</td></tr>
<tr><th>Domicile</th><td>Synthetic domicile text for tests only.</td></tr></table>
<p><strong>Renewal:</strong> Synthetic renewal text for tests.</p></div></body></html>"""
