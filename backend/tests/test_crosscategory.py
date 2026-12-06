"""Cross-category discovery tests against the SIMULATED portal in sim_portal.py (not real MahaDBT data)."""
import os
import time
import uuid

import httpx
import pytest
from pymongo import MongoClient

from config import load_settings
from services.mahadbt.discovery import DiscoveryService
from services.mahadbt.parser import find_next_page, parse_categories, parse_listing, title_conflict
from services.processing.pipeline import ProcessingService
from tests.phase1_helpers import auth, no_sleep
from tests.sim_portal import BASE, COLLEGE_1, COLLEGE_2, FARMER, HOME, WOMEN, SimPortal

ADMIN = "user_admin_test"
HAS_BROWSER = bool(load_settings(dict(os.environ, DB_NAME="x")).mahadbt_browser_path)
needs_browser = pytest.mark.skipif(not HAS_BROWSER, reason="no headless browser installed on this machine")


@pytest.fixture
def phase1_settings():
    env = dict(os.environ, DB_NAME=f"msea_test_{uuid.uuid4().hex[:8]}", MAHADBT_REQUEST_INTERVAL_SECONDS="0.001",
               MAHADBT_RENDER_TIMEOUT_SECONDS="4")
    return load_settings(env)


def _factory(portal, settings, browser=True):
    transport = httpx.MockTransport(portal.handler)
    route = portal.browser_route if browser else None
    return lambda db: DiscoveryService(db, settings, transport=transport, sleep=no_sleep, browser_route=route)


def _run(client, path="/api/admin/discovery/run", timeout=120):
    h = auth(ADMIN)
    r = client.post(path, headers=h)
    assert r.status_code == 202, r.text
    run_id, end = r.json()["run_id"], time.time() + timeout
    while time.time() < end:
        log = next(lg for lg in client.get("/api/admin/discovery-logs", headers=h).json()["items"] if lg["id"] == run_id)
        if log["status"] != "running":
            return log
        time.sleep(0.3)
    raise AssertionError("discovery did not finish")


def _sdb(client):
    s = client.app.state.settings
    return MongoClient(s.mongo_url)[s.db_name]


def _schemes(db):
    return list(db.scholarships.find({}, {"_id": 0}))


def _content(db, sid):
    return db.scheme_extracted_content.find_one({"scheme_id": sid}, {"_id": 0}, sort=[("version", -1)])


class TestParsers:
    def test_categories_discovered_dynamically(self):
        cats = parse_categories(HOME, BASE + "/")
        names = [c["name"] for c in cats]
        assert names == ["School Student", "College Student", "Farmer", "Pensioner / Special Assistance Schemes", "Divyang",
                         "Test Future Category", "Women Empowerment, Labour and Other Welfare Schemes"]
        assert not any("gr." in c["url"] or c["url"].endswith(("/login", "/register", "/")) for c in cats)

    def test_pagination_links(self):
        assert find_next_page(COLLEGE_1, BASE + "/college-student") == (BASE + "/college-student?page=2", False)
        assert find_next_page(COLLEGE_2, BASE + "/college-student?page=2") == (None, False)

    def test_script_listing_has_no_static_entries(self):
        assert parse_listing(FARMER, BASE + "/farmer") == []

    def test_identifiers_keep_same_named_schemes_apart(self):
        entries = parse_listing(WOMEN, BASE + "/women-labour-welfare")
        assert [e.scheme_identifier for e in entries] == ["W-101", "W-102"] and {e.name for e in entries} == {"Test Welfare Grant"}

    @pytest.mark.parametrize("title,name,others,conflict", [
        ("Test Divyang Aid", "Test Divyang Support", {"test divyang aid"}, True),
        ("Test Divyang Aid II", "Test Divyang Aid II", {"test divyang aid"}, False),
        ("Scheme Details", "Anything", set(), False),
        ("Completely Different Programme", "Test Divyang Support", set(), True),
        ("Eligibility Criteria", "Test Divyang Support", set(), False)])
    def test_title_conflict(self, title, name, others, conflict):
        assert title_conflict(title, name, others) is conflict

    def test_same_identifier_in_two_categories_stays_separate(self):
        from utils.common import scheme_dedupe_key
        assert scheme_dedupe_key("A", None, "Farmer", "X-1") != scheme_dedupe_key("A", None, "Divyang", "X-1")
        assert scheme_dedupe_key("A", None, "Farmer", None, "https://u") != scheme_dedupe_key("A", None, "Divyang", None, "https://u")


@needs_browser
class TestCrossCategoryDiscovery:
    def test_full_run(self, app_client):
        portal = SimPortal()
        settings = app_client.app.state.settings
        app_client.app.state.discovery_factory = _factory(portal, settings)
        log = _run(app_client)
        s, db = log["summary"], _sdb(app_client)
        assert s["categories_discovered"] == 7 and s["categories_processed"] == 7, s
        schemes = {(x["category"], x["name"], x.get("scheme_identifier")): x for x in _schemes(db)}
        by = lambda cat, name, ident=None: schemes[(cat, name, ident)]  # noqa: E731
        assert len(schemes) == 17
        # every category represented, each scheme tied to its own category and listing
        assert {k[0] for k in schemes} == {c["name"] for c in db.scheme_categories.find()}
        # same name in two categories -> two records with their own Details content
        sm, cm = by("School Student", "Test Merit Scholarship"), by("College Student", "Test Merit Scholarship")
        assert sm["id"] != cm["id"] and "MARKER-SCHOOL-MERIT" in _content(db, sm["id"])["full_text"]
        assert "MARKER-COLLEGE-MERIT" in _content(db, cm["id"])["full_text"] and "MARKER-SCHOOL" not in _content(db, cm["id"])["full_text"]
        # pagination (link)
        c3 = by("College Student", "Test College Scheme Three")
        assert c3["listing_page"] == 2 and "MARKER-C3" in _content(db, c3["id"])["full_text"]
        c4 = by("College Student", "Test College Scheme Four")  # script-only button on a link-paginated page 2
        assert c4["details_access"]["page_no"] == 1 and c4["details_access"]["listing_url"].endswith("page=2")
        assert c4["extraction_status"] == "extracted" and "MARKER-C4" in _content(db, c4["id"])["full_text"]
        # script-rendered listing + script-only Details buttons (navigation and modal) + script pagination
        for name, marker, page in [("Test Farmer Scheme One", "MARKER-F1", 1), ("Test Farmer Scheme Two", "MARKER-F2", 1),
                                   ("Test Farmer Scheme Three", "MARKER-F3", 2)]:
            f = by("Farmer", name)
            assert f["details_access"]["method"] == "browser_click" and f["listing_page"] == page
            assert f["extraction_status"] == "extracted" and f["extraction_method"] == "browser", f
            text = _content(db, f["id"])["full_text"]
            assert marker in text and sum(m in text for m in ("MARKER-F1", "MARKER-F2", "MARKER-F3")) == 1
        # script-rendered Details page reached by a normal link
        fu = by("Test Future Category", "Test Future Scheme")
        assert fu["extraction_method"] == "browser" and "MARKER-FUTURE" in _content(db, fu["id"])["full_text"]
        # similar names stay separate; documents
        da, da2 = by("Divyang", "Test Divyang Aid"), by("Divyang", "Test Divyang Aid II")
        assert "MARKER-DA2" in _content(db, da2["id"])["full_text"] and "MARKER-DA1" not in _content(db, da2["id"])["full_text"]
        assert da["document_status"] == "documents_linked" and da["linked_document_count"] == 2
        assert da2["document_status"] == "no_linked_documents" and da2["extraction_status"] == "extracted"
        assert db.documents.count_documents({"scheme_id": da["id"]}) == 2 and db.documents.count_documents({"url": {"$regex": "/gr/"}}) == 0
        # a Details page that shows another scheme's content is rejected, never stored
        sup = by("Divyang", "Test Divyang Support")
        assert sup["extraction_status"] == "failed" and sup["failure_reason"] == "details_title_mismatch" and _content(db, sup["id"]) is None
        # identical names under one department kept apart by their identifiers
        assert "MARKER-W-101" in _content(db, by("Women Empowerment, Labour and Other Welfare Schemes", "Test Welfare Grant", "W-101")["id"])["full_text"]
        assert "MARKER-W-102" in _content(db, by("Women Empowerment, Labour and Other Welfare Schemes", "Test Welfare Grant", "W-102")["id"])["full_text"]
        # inaccessible / failing Details pages
        miss, busy = by("Pensioner / Special Assistance Schemes", "Test Pension Scheme Missing"), by("Pensioner / Special Assistance Schemes", "Test Pension Scheme Busy")
        assert miss["extraction_status"] == "inaccessible" and miss["retryable"] is False
        assert busy["extraction_status"] == "failed" and busy["retryable"] is True
        # never GR, never PDFs during discovery
        assert not any("gr.maharashtra" in u or "/gr/" in u or u.endswith(".pdf") for u in portal.requested)
        # dashboard
        dash = app_client.get("/api/admin/extraction-dashboard", headers=auth(ADMIN)).json()
        t = dash["totals"]
        assert t["categories"] == 7 and t["total"] == 17 and t["failed"] == 3 and t["awaiting_retry"] == 2 and t["awaiting_review"] == 3
        assert t["extracted"] + t["partially_extracted"] == 14 and t["no_linked_documents"] == 13
        farmer = next(c for c in dash["categories"] if c["name"] == "Farmer")
        assert farmer["counts"]["total"] == 3 and farmer["extraction_method"] == "browser" and farmer["page_count"] == 2

        # re-run: no duplicates, unchanged content keeps its version
        versions = {x["id"]: x["latest_content_version"] for x in _schemes(db)}
        _run(app_client)
        assert len(_schemes(db)) == 17 and db.scheme_categories.count_documents({}) == 7
        assert {x["id"]: x["latest_content_version"] for x in _schemes(db)} == versions

        # retry failed: busy page recovers, record reused, history kept
        portal.busy_ok = True
        log = _run(app_client, "/api/admin/discovery/retry-failed")
        assert log["summary"]["retried"] == 2 and log["summary"]["extracted"] == 1
        busy2 = db.scholarships.find_one({"id": busy["id"]})
        assert busy2["extraction_status"] == "extracted" and len(_schemes(db)) == 17

        # supplementary documents are optional; an inaccessible one is recorded, the scheme stays extracted
        transport = httpx.MockTransport(portal.handler)
        app_client.app.state.processing_factory = lambda mdb: ProcessingService(mdb, settings, app_client.app.state.llm, transport=transport, sleep=no_sleep)
        assert app_client.post(f"/api/admin/schemes/{da['id']}/process-content", headers=auth(ADMIN)).status_code == 202
        end = time.time() + 30
        while time.time() < end and db.extraction_runs.find_one({"scheme_id": da["id"], "status": "running"}):
            time.sleep(0.2)
        docs = {d["url"].rsplit("/", 1)[-1]: d for d in db.documents.find({"scheme_id": da["id"]})}
        assert docs["divyang-aid-guide.pdf"]["processing_status"] == "processed"
        assert docs["divyang-aid-annex.pdf"]["processing_status"] == "failed"
        assert db.scholarships.find_one({"id": da["id"]})["extraction_status"] == "extracted"


class TestWithoutBrowser:
    def test_script_pages_flagged_not_guessed(self, app_client):
        portal = SimPortal()
        app_client.app.state.discovery_factory = _factory(portal, app_client.app.state.settings, browser=False)
        log = _run(app_client)
        db = _sdb(app_client)
        assert log["summary"]["categories_discovered"] == 7 and log["summary"]["listing_errors"] == 1
        assert log["status"] == "completed_with_errors"
        assert any(e["event"] == "listing_requires_browser_rendering" and e["category"] == "Farmer" for e in log["events"])
        assert db.scholarships.count_documents({"category": "Farmer"}) == 0
        fu = db.scholarships.find_one({"name": "Test Future Scheme"})
        assert fu["extraction_status"] == "failed" and fu["failure_reason"] == "details_requires_browser_rendering" and fu["retryable"] is True
        assert db.scheme_extracted_content.count_documents({"scheme_id": fu["id"]}) == 0
        assert db.scheme_categories.find_one({"name": "Farmer"})["status"] == "unavailable"

    def test_homepage_unavailable_falls_back_to_configured(self, app_client):
        portal = SimPortal()
        portal.pages.pop("/")
        app_client.app.state.discovery_factory = _factory(portal, app_client.app.state.settings, browser=False)
        log = _run(app_client)
        assert any(e["event"] == "homepage_unavailable" for e in log["events"])
        cats = list(_sdb(app_client).scheme_categories.find({}, {"_id": 0}))
        assert [c["source"] for c in cats] == ["configured"] and log["summary"]["schemes_found"] == 4

    def test_dashboard_admin_only(self, app_client):
        assert app_client.get("/api/admin/extraction-dashboard", headers=auth("user_student_a")).status_code == 403
        assert app_client.get("/api/admin/extraction-dashboard").status_code == 401
        assert app_client.post("/api/admin/discovery/retry-failed", headers=auth("user_student_a")).status_code == 403
