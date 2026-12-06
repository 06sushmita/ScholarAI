import asyncio

import httpx
import pytest

from services.mahadbt.discovery import DiscoveryService
from services.mahadbt.parser import parse_details, parse_listing
from tests.phase1_helpers import ALPHA_DETAILS, BASE, LISTING_HTML, FakePortal, no_sleep


def _run(coro):
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


class TestListingParser:
    def setup_method(self):
        self.entries = {e.name: e for e in parse_listing(LISTING_HTML, f"{BASE}/college-student")}

    def test_all_entries_found(self):
        assert set(self.entries) == {f"Test Scheme {n}" for n in ["Alpha", "Gamma", "Epsilon", "Beta", "Delta", "Zeta"]}

    def test_details_urls_resolved(self):
        assert self.entries["Test Scheme Alpha"].details_url == f"{BASE}/scheme/alpha/details"
        assert self.entries["Test Scheme Beta"].details_url == f"{BASE}/scheme/beta/details"
        assert self.entries["Test Scheme Delta"].details_url == f"{BASE}/scheme/delta/details"
        assert self.entries["Test Scheme Zeta"].details_url is None

    def test_department_and_category(self):
        assert self.entries["Test Scheme Alpha"].department == "Test Department One"
        assert self.entries["Test Scheme Beta"].department == "Test Department Two"
        assert self.entries["Test Scheme Beta"].category == "Test Category"

    def test_gr_links_counted_never_used(self):
        assert self.entries["Test Scheme Alpha"].gr_links_ignored == 1
        assert self.entries["Test Scheme Gamma"].gr_links_ignored == 1
        assert all("gr.maharashtra" not in (e.details_url or "") for e in self.entries.values())

    def test_details_entry_whose_link_is_gr_is_rejected(self):
        html = '<div class="card"><h4>Test Scheme X</h4><a href="https://gr.maharashtra.gov.in/a.pdf">Details</a></div>'
        assert parse_listing(html, BASE)[0].details_url is None


class TestDetailsParser:
    def setup_method(self):
        self.p = parse_details(ALPHA_DETAILS.replace("{V}", "1"), f"{BASE}/scheme/alpha/details")

    def test_status_and_title(self):
        assert self.p.status == "extracted" and self.p.title == "Test Scheme Alpha"

    def test_sections_preserve_headings_and_text(self):
        headings = [s["heading"] for s in self.p.sections]
        assert "Eligibility Criteria" in headings and "Documents Required" in headings
        elig = next(s for s in self.p.sections if s["heading"] == "Eligibility Criteria")
        assert "Synthetic condition one" in elig["text"]

    def test_field_mapping(self):
        assert {"description", "eligibility_criteria", "income_limits", "required_documents"} <= set(self.p.fields)

    def test_documents_registered_and_gr_excluded(self):
        assert [d["url"] for d in self.p.documents] == [f"{BASE}/docs/alpha-guidelines.pdf"]
        assert self.p.gr_links_excluded == 2
        assert "resolution" not in self.p.full_text.lower()

    def test_header_footer_removed(self):
        assert "Portal header" not in self.p.full_text and "footer" not in self.p.full_text

    def test_empty_script_page_fails(self):
        p = parse_details("<html><body><div id='app'></div><script>load()</script></body></html>", BASE)
        assert p.status == "failed" and p.requires_javascript

    def test_unlabelled_text_is_partial(self):
        p = parse_details("<html><body><main><p>" + "Synthetic paragraph without headings. " * 5 + "</p></main></body></html>", BASE)
        assert p.status == "partially_extracted"


@pytest.fixture
def svc_env(phase1_settings):
    from motor.motor_asyncio import AsyncIOMotorClient
    portal = FakePortal()

    async def make():
        client = AsyncIOMotorClient(phase1_settings.mongo_url)
        db = client[phase1_settings.db_name]
        return client, db
    yield phase1_settings, portal, make


async def _discover(settings, portal, db):
    svc = DiscoveryService(db, settings, transport=httpx.MockTransport(portal.handler), sleep=no_sleep)
    run_id = await svc.start_run("test", "tester")
    summary = await svc.run_discovery(run_id)
    return svc, run_id, summary


class TestDiscoveryWorkflow:
    def test_full_run(self, svc_env):
        settings, portal, make = svc_env

        async def go():
            client, db = await make()
            try:
                from database import Database
                d = Database(settings)
                await d.connect()
                _, run_id, summary = await _discover(settings, portal, db)
                first_requests = list(portal.requested)
                schemes = {s["name"]: s for s in await db.scholarships.find({}, {"_id": 0}).to_list(100)}
                log = await db.discovery_logs.find_one({"id": run_id}, {"_id": 0})
                alpha = schemes["Test Scheme Alpha"]
                content = await db.scheme_extracted_content.find_one({"scheme_id": alpha["id"]}, {"_id": 0})
                docs = await db.documents.find({"scheme_id": alpha["id"]}, {"_id": 0}).to_list(10)
                records = await db.scheme_source_records.find({"scheme_id": alpha["id"]}, {"_id": 0}).to_list(10)
                # rerun -> no duplicates, same content version
                _, _, summary2 = await _discover(settings, portal, db)
                count2 = await db.scholarships.count_documents({})
                versions2 = await db.scheme_extracted_content.count_documents({"scheme_id": alpha["id"]})
                portal.alpha_variant = 2
                await _discover(settings, portal, db)
                versions3 = await db.scheme_extracted_content.count_documents({"scheme_id": alpha["id"]})
                alpha3 = await db.scholarships.find_one({"id": alpha["id"]}, {"_id": 0})
                d.close()
                return schemes, log, summary, content, docs, records, summary2, count2, versions2, versions3, alpha3, first_requests
            finally:
                await client.drop_database(settings.db_name)
                client.close()

        schemes, log, summary, content, docs, records, summary2, count2, versions2, versions3, alpha3, first = _run(go())
        st = {n: s["extraction_status"] for n, s in schemes.items()}
        assert st == {"Test Scheme Alpha": "extracted", "Test Scheme Beta": "extracted", "Test Scheme Delta": "extracted",
                      "Test Scheme Gamma": "inaccessible", "Test Scheme Epsilon": "inaccessible", "Test Scheme Zeta": "inaccessible"}
        assert schemes["Test Scheme Gamma"]["failure_reason"] == "disallowed_by_robots"
        assert schemes["Test Scheme Epsilon"]["failure_reason"] == "login_required"
        assert schemes["Test Scheme Zeta"]["failure_reason"] == "details_link_not_resolvable"
        assert schemes["Test Scheme Gamma"]["review_status"] == "pending_review"
        assert all(s["data_provenance"] == "live" and s["source_portal"] == "mahadbt2" for s in schemes.values())
        assert log["status"] == "completed_with_errors" and summary["schemes_found"] == 6 and summary["new_schemes"] == 6
        assert content["source_url"] == f"{BASE}/scheme/alpha/details" and content["version"] == 1
        assert content["scheme_id"] == schemes["Test Scheme Alpha"]["id"]
        assert [d["url"] for d in docs] == [f"{BASE}/docs/alpha-guidelines.pdf"] and docs[0]["retrieval_status"] == "registered"
        assert records[0]["url"] == f"{BASE}/scheme/alpha/details" and records[0]["source_type"] == "details_page"
        assert summary2["new_schemes"] == 0 and count2 == 6 and versions2 == 1
        assert versions3 == 2 and alpha3["latest_content_version"] == 2
        # Delta succeeded only after 503 retries
        assert first.count(f"{BASE}/scheme/delta/details") == 3
        # GR / robots-disallowed URLs never requested
        assert not any("gr.maharashtra.gov.in" in u or "/gr/" in u or "-gr.pdf" in u or "/private/" in u for u in portal.requested)
        assert not any(u.endswith(".pdf") for u in portal.requested)

    def test_robots_unavailable_stops_crawl(self, svc_env):
        settings, portal, make = svc_env
        portal.robots_status = "timeout"

        async def go():
            client, db = await make()
            try:
                _, run_id, _ = await _discover(settings, portal, db)
                return await db.discovery_logs.find_one({"id": run_id}, {"_id": 0}), await db.scholarships.count_documents({})
            finally:
                await client.drop_database(settings.db_name)
                client.close()
        log, n = _run(go())
        assert log["status"] == "failed" and "robots" in log["error"] and n == 0
        assert all(u.endswith("/robots.txt") for u in portal.requested)

    def test_robots_server_error_stops_crawl(self, svc_env):
        settings, portal, make = svc_env
        portal.robots_status = 500

        async def go():
            client, db = await make()
            try:
                _, run_id, _ = await _discover(settings, portal, db)
                return await db.discovery_logs.find_one({"id": run_id}, {"_id": 0})
            finally:
                await client.drop_database(settings.db_name)
                client.close()
        assert _run(go())["status"] == "failed"
        assert all(u.endswith("/robots.txt") for u in portal.requested)

    def test_rate_limit_stops(self, svc_env):
        settings, portal, make = svc_env
        orig = portal.handler

        def limited(request):
            if request.url.path == "/college-student":
                portal.requested.append(str(request.url))
                return httpx.Response(429, headers={"retry-after": "3600"})
            return orig(request)

        async def go():
            client, db = await make()
            try:
                svc = DiscoveryService(db, settings, transport=httpx.MockTransport(limited), sleep=no_sleep)
                run_id = await svc.start_run("test", None)
                await svc.run_discovery(run_id)
                return await db.discovery_logs.find_one({"id": run_id}, {"_id": 0})
            finally:
                await client.drop_database(settings.db_name)
                client.close()
        log = _run(go())
        assert log["status"] == "failed" and any(e["event"] == "rate_limited_stop" for e in log["events"])
        assert portal.requested.count(f"{BASE}/college-student") == 1

    def test_listing_login_redirect_recorded(self, svc_env):
        settings, portal, make = svc_env
        orig = portal.handler

        def redirect(request):
            if request.url.path == "/college-student":
                return httpx.Response(302, headers={"location": f"{BASE}/login"})
            return orig(request)

        async def go():
            client, db = await make()
            try:
                svc = DiscoveryService(db, settings, transport=httpx.MockTransport(redirect), sleep=no_sleep)
                run_id = await svc.start_run("test", None)
                await svc.run_discovery(run_id)
                log = await db.discovery_logs.find_one({"id": run_id}, {"_id": 0})
                rec = await db.scheme_source_records.find_one({"run_id": run_id, "source_type": "listing_page"}, {"_id": 0})
                return log, rec
            finally:
                await client.drop_database(settings.db_name)
                client.close()
        log, rec = _run(go())
        ev = next(e for e in log["events"] if e["event"] == "listing_unavailable")
        assert ev["error"] == "login_required" and ev["final_url"] == f"{BASE}/login" and ev["redirects"]
        assert rec["status"] == "login_required" and rec["raw_html"] is None

    def test_concurrent_run_rejected(self, svc_env):
        settings, portal, make = svc_env
        from services.mahadbt.discovery import DiscoveryBusy

        async def go():
            client, db = await make()
            try:
                svc = DiscoveryService(db, settings, transport=httpx.MockTransport(portal.handler), sleep=no_sleep)
                await svc.start_run("test", None)
                with pytest.raises(DiscoveryBusy):
                    await svc.start_run("test", None)
            finally:
                await client.drop_database(settings.db_name)
                client.close()
        _run(go())


class TestSourceCompliance:
    def test_no_gr_fallback_in_code(self):
        from pathlib import Path
        src = "\n".join(p.read_text() for p in Path(__file__).resolve().parents[1].joinpath("services", "mahadbt").glob("*.py"))
        assert "gr.maharashtra.gov.in" not in src
        assert "fallback" not in src.lower()

    def test_fetcher_blocks_gr(self, phase1_settings):
        from services.mahadbt.http_client import PoliteFetcher

        async def go():
            async with PoliteFetcher(phase1_settings, transport=httpx.MockTransport(lambda r: httpx.Response(200)), sleep=no_sleep) as f:
                return await f.fetch("https://gr.maharashtra.gov.in/a.pdf"), await f.fetch(f"{BASE}/doc.pdf", label="GR"), await f.fetch("https://example.com/x")
        a, b, c = _run(go())
        assert a.error == b.error == "gr_link_blocked" and c.error == "outside_allowed_host"

    @pytest.mark.parametrize("url,label", [(f"{BASE}/documents/GR/2019.pdf", "Download"), (f"{BASE}/d.pdf", "Download GR dated 01/01/2019"),
                                           (f"{BASE}/x/scheme_GR.pdf", ""), (f"{BASE}/file?type=gr&id=1", ""),
                                           (f"{BASE}/a", "View Government Resolution"), (f"{BASE}/a", "शासन निर्णय पहा")])
    def test_descriptive_gr_links_detected(self, url, label):
        from utils.source_policy import is_gr_link
        assert is_gr_link(url, label)

    @pytest.mark.parametrize("url,label", [(f"{BASE}/scheme/graduate/details", "Details"), (f"{BASE}/docs/guidelines.pdf", "Scheme guidelines"),
                                           (f"{BASE}/SchemeData?str=E9DDFA", "Agriculture Grant details")])
    def test_non_gr_links_allowed(self, url, label):
        from utils.source_policy import is_gr_link
        assert not is_gr_link(url, label)

    @pytest.mark.parametrize("location,error", [("https://gr.maharashtra.gov.in/a.pdf", "redirect_to_gr_blocked"),
                                                (f"{BASE}/docs/GR/a.pdf", "redirect_to_gr_blocked"),
                                                ("https://other.example/x", "redirect_outside_allowed_host"),
                                                (f"{BASE}/private/x", "redirect_disallowed_by_robots")])
    def test_redirect_destination_checked_before_request(self, phase1_settings, location, error):
        from services.mahadbt.http_client import PoliteFetcher
        seen = []

        def handler(request):
            seen.append(str(request.url))
            if request.url.path == "/robots.txt":
                return httpx.Response(200, text="User-agent: *\nDisallow: /private\n")
            if request.url.path == "/scheme/a/details":
                return httpx.Response(302, headers={"location": location})
            return httpx.Response(200, text="should never be fetched")

        async def go():
            async with PoliteFetcher(phase1_settings, transport=httpx.MockTransport(handler), sleep=no_sleep) as f:
                await f.load_robots()
                return await f.fetch(f"{BASE}/scheme/a/details", label="Details")
        res = _run(go())
        assert res.error == error and res.blocked_by_policy and location not in seen

    def test_robots_redirect_to_login_stops(self, phase1_settings):
        from services.mahadbt.http_client import PoliteFetcher, RobotsUnavailable

        def handler(request):
            if request.url.path == "/robots.txt":
                return httpx.Response(302, headers={"location": f"{BASE}/login"})
            return httpx.Response(200, headers={"content-type": "text/html"}, text='<input type="password">')

        async def go():
            async with PoliteFetcher(phase1_settings, transport=httpx.MockTransport(handler), sleep=no_sleep) as f:
                await f.load_robots()
        with pytest.raises(RobotsUnavailable):
            _run(go())

    def test_reverted_content_becomes_current(self, svc_env):
        settings, portal, make = svc_env

        async def go():
            client, db = await make()
            try:
                for variant in (1, 2, 1):
                    portal.alpha_variant = variant
                    await _discover(settings, portal, db)
                alpha = await db.scholarships.find_one({"name": "Test Scheme Alpha"}, {"_id": 0})
                return alpha, await db.scheme_extracted_content.count_documents({"scheme_id": alpha["id"]})
            finally:
                await client.drop_database(settings.db_name)
                client.close()
        alpha, versions = _run(go())
        assert versions == 2 and alpha["latest_content_version"] == 1
