"""Phase 2 tests. All PDFs/text are SYNTHETIC test data generated here, not real scheme information."""
import asyncio
import json
import time
from unittest.mock import AsyncMock, patch

import httpx
import pymupdf
import pytest

import llm as llm_module
from llm import LLMService
from services.processing.content import extract_pdf, process_details
from services.processing.pipeline import ProcessingService, operator_issues, threshold_issues
from tests.phase1_helpers import BASE, FakePortal, auth, no_sleep, portal_factory

ADMIN, STUDENT = "user_admin_test", "user_student_a"
INCOME_Q = "annual family income of the applicant must be below Rs. 2,00,000"
DOMICILE_Q = "must be domiciled in Maharashtra"


def make_pdf(pages, image_only=False) -> bytes:
    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page()
        if image_only:
            pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 50, 50), 0)
            pix.clear_with(128)
            page.insert_image(pymupdf.Rect(50, 50, 300, 300), pixmap=pix)
        elif text:
            page.insert_text((72, 72), text, fontsize=10)
    return doc.tobytes()


VALID_PDF = make_pdf([f"Synthetic test guideline. The {INCOME_Q}.", f"The applicant {DOMICILE_Q} for this synthetic test."])


class TestPdfExtraction:
    def test_multipage_with_page_numbers(self):
        r = extract_pdf(VALID_PDF)
        assert r["status"] == "processed" and r["page_count"] == 2
        assert [p["page_number"] for p in r["pages"]] == [1, 2] and INCOME_Q in r["pages"][0]["text"]

    def test_blank_page_kept_and_partial(self):
        r = extract_pdf(make_pdf(["Synthetic page with enough text to count as content.", None]))
        assert r["status"] == "partially_processed" and len(r["pages"]) == 2 and r["pages"][1]["has_text"] is False

    def test_scanned_requires_manual_review(self):
        r = extract_pdf(make_pdf([None, None], image_only=True))
        assert r["status"] == "requires_manual_review" and "OCR is not used" in r["error"] and len(r["pages"]) == 2

    @pytest.mark.parametrize("data,err", [(b"", "not_a_pdf"), (b"<html>no</html>", "not_a_pdf"), (b"%PDF-1.4\n garbage \x00\x01", "corrupted_pdf")])
    def test_invalid(self, data, err):
        r = extract_pdf(data)
        assert r["status"] == "failed" and r["error"].startswith(err)


class TestDetailsProcessing:
    CONTENT = {"source_url": f"{BASE}/x", "sections": [
        {"heading": "Eligibility Criteria", "text": "Synthetic   condition\n one."},
        {"heading": "Benefits", "text": "Synthetic benefit."}, {"heading": "Documents Required", "text": "Synthetic doc."},
        {"heading": None, "text": "Other synthetic text."}]}

    def test_groups_and_original_preserved(self):
        r = process_details(self.CONTENT)
        assert r["status"] == "processed"
        assert r["sections"][0]["original_text"] == "Synthetic   condition\n one." and r["sections"][0]["normalized_text"] == "Synthetic condition one."
        assert r["groups"]["eligibility"] == [0] and r["groups"]["benefits"] == [1] and r["groups"]["required_documents"] == [2] and r["groups"]["other"] == [3]

    def test_missing_eligibility_is_partial_not_negative(self):
        r = process_details({"source_url": "u", "sections": [{"heading": "Benefits", "text": "Synthetic."}]})
        assert r["status"] == "partially_processed" and "eligibility_section_not_identified" in r["quality"]["issues"]

    def test_empty_and_missing_url(self):
        assert process_details({"source_url": "u", "sections": []})["status"] == "empty_content"
        assert process_details({"sections": [{"heading": "x", "text": "y"}]})["status"] == "failed"


class TestOperatorWording:
    @pytest.mark.parametrize("quote,op,issue", [("income below Rs. 2 lakh", "lte", "inclusive_operator_not_supported_by_wording"),
                                                ("income up to Rs. 2 lakh", "lt", "strict_operator_not_supported_by_wording"),
                                                ("whatever", "unclear", "operator_unclear")])
    def test_flags(self, quote, op, issue):
        assert issue in operator_issues(quote, op)

    @pytest.mark.parametrize("quote,op", [("income below Rs. 2 lakh", "lt"), ("income up to Rs. 2.5 lakh", "lte"), ("at least 50% marks", "gte")])
    def test_ok(self, quote, op):
        assert operator_issues(quote, op) == []

    @pytest.mark.parametrize("quote,op,issue", [("income not exceeding Rs. 2 lakh", "lt", "strict_operator_not_supported_by_wording"),
                                                ("income below Rs. 2 lakh", "gt", "operator_direction_not_supported_by_wording"),
                                                ("not less than 60% marks", "lte", "operator_direction_not_supported_by_wording")])
    def test_review_findings(self, quote, op, issue):
        assert issue in operator_issues(quote, op)

    def test_not_exceeding_inclusive_ok(self):
        assert operator_issues("income not exceeding Rs. 2,50,000", "lte") == []

    @pytest.mark.parametrize("quote,value,ok", [("below Rs. 2,00,000", 200000, True), ("below Rs. 2.5 lakh", 250000, True),
                                                ("below Rs. 2,00,000", 250000, False), ("at least 60% marks", 60, True)])
    def test_threshold_matches_quote(self, quote, value, ok):
        assert (threshold_issues(quote, "lt", value) == []) is ok


PASS1 = {"conditions": [
    {"condition_name": "Income limit", "category": "income", "original_wording": INCOME_Q, "normalized_interpretation": "annual income < 200000 INR",
     "student_attribute": "annual_family_income", "operator": "lt", "value": 200000, "unit": "INR", "value_basis": "annual",
     "original_amount": "Rs. 2,00,000", "mandatory": "mandatory", "source_ref": "P0.1", "section_heading": None, "quotation": INCOME_Q, "confidence": "high"},
    {"condition_name": "Domicile", "category": "domicile", "student_attribute": "domicile_maharashtra", "operator": "is_true", "value": True,
     "value_basis": "not_applicable", "mandatory": "mandatory", "source_ref": "P0.2", "quotation": DOMICILE_Q, "confidence": "high"},
    {"condition_name": "Attendance", "student_attribute": "attendance_percentage", "operator": "gte", "value": 75, "mandatory": "mandatory",
     "source_ref": "D1", "quotation": "Applicant must have 75% attendance", "confidence": "low"},
    {"condition_name": "Vague condition", "student_attribute": "other", "operator": "unclear", "mandatory": "unclear",
     "source_ref": "D1", "quotation": "Synthetic condition two.", "confidence": "low"}]}
PASS2 = {"rules": [
    {"candidate_index": 0, "rule_name": "Income limit", "description": "d", "student_attribute": "annual_family_income", "operator": "lte",
     "expected_value": 200000, "data_type": "number", "mandatory": "mandatory", "source_ref": "P0.1", "quotation": INCOME_Q, "verification_status": "verified", "issues": []},
    {"candidate_index": 1, "rule_name": "Domicile", "description": "d", "student_attribute": "domicile_maharashtra", "operator": "is_true",
     "expected_value": True, "data_type": "boolean", "mandatory": "mandatory", "source_ref": "P0.2", "quotation": DOMICILE_Q, "verification_status": "verified", "issues": []},
    {"candidate_index": 2, "rule_name": "Attendance", "description": "d", "student_attribute": "attendance_percentage", "operator": "gte",
     "expected_value": 75, "data_type": "number", "mandatory": "mandatory", "source_ref": "D1", "quotation": "Applicant must have 75% attendance", "verification_status": "verified"}],
    "unmapped": [{"candidate_index": 3, "description": "Vague", "quotation": "Synthetic condition two.", "source_ref": "D1", "reason": "vague_wording"}]}


def _portal_with_pdfs(portal, pdf_bytes):
    def handler(request):
        if request.url.path == "/docs/alpha-guidelines.pdf":
            portal.requested.append(str(request.url))
            return httpx.Response(200, headers={"content-type": "application/pdf"}, content=pdf_bytes)
        return portal.handler(request)
    return httpx.MockTransport(handler)


def _wait(client, h, scheme_id, kind, timeout=30):
    end = time.time() + timeout
    while time.time() < end:
        items = client.get("/api/admin/content-processing/status", headers=h).json()["items"]
        runs = next(i for i in items if i["id"] == scheme_id)["recent_runs"]
        run = next((r for r in runs if r["kind"] == kind), None)
        if run and run["status"] != "running":
            return run
        time.sleep(0.2)
    raise AssertionError("run did not finish")


@pytest.fixture
def seeded(app_client):
    portal = FakePortal()
    settings = app_client.app.state.settings
    app_client.app.state.discovery_factory = portal_factory(portal, settings)
    h = auth(ADMIN)
    run_id = app_client.post("/api/admin/discovery/run", headers=h).json()["run_id"]
    end = time.time() + 20
    while time.time() < end and next(l for l in app_client.get("/api/admin/discovery-logs", headers=h).json()["items"] if l["id"] == run_id)["status"] == "running":
        time.sleep(0.2)
    alpha = next(s for s in app_client.get("/api/schemes").json()["items"] if s["name"] == "Test Scheme Alpha")
    return app_client, h, alpha["id"], portal, settings


def _use_pdf(client, portal, settings, pdf):
    transport = _portal_with_pdfs(portal, pdf)
    client.app.state.processing_factory = lambda db: ProcessingService(db, settings, client.app.state.llm, transport=transport, sleep=no_sleep)


class TestPhase2Api:
    def test_admin_only(self, app_client):
        h = auth(STUDENT)
        for m, p in [("get", "/api/admin/content-processing/status"), ("post", "/api/admin/schemes/x/process-content"),
                     ("get", "/api/admin/schemes/x/documents"), ("get", "/api/admin/schemes/x/extracted-content"),
                     ("post", "/api/admin/schemes/x/extract-rules"), ("get", "/api/admin/schemes/x/rule-drafts"),
                     ("get", "/api/admin/schemes/x/unmapped-conditions"), ("post", "/api/admin/schemes/x/retry-processing")]:
            assert getattr(app_client, m)(p, headers=h).status_code == 403, p
            assert getattr(app_client, m)(p).status_code == 401, p
        assert app_client.post("/api/admin/schemes/missing/process-content", headers=auth(ADMIN)).status_code == 404
        assert app_client.get("/api/admin/schemes/missing/unmapped-conditions?status=bad", headers=auth(ADMIN)).status_code == 422

    def test_full_pipeline(self, seeded):
        client, h, sid, portal, settings = seeded
        _use_pdf(client, portal, settings, VALID_PDF)
        assert client.post(f"/api/admin/schemes/{sid}/process-content", headers=h).status_code == 202
        run = _wait(client, h, sid, "content_processing")
        assert run["status"] == "completed_with_issues" or run["status"] == "completed"
        content = client.get(f"/api/admin/schemes/{sid}/extracted-content", headers=h).json()
        assert content["original"]["sections"] and content["processed"]["source_content_version"] == content["original"]["version"]
        assert content["processed"]["groups"]["eligibility"]
        docs = client.get(f"/api/admin/schemes/{sid}/documents?include_pages=true", headers=h).json()["items"]
        assert len(docs) == 1 and docs[0]["processing_status"] == "processed" and docs[0]["retrieval_status"] == "downloaded"
        assert [p["page_number"] for p in docs[0]["pages"]] == [1, 2] and docs[0]["scheme_id"] == sid
        assert not any("gr" in u.split("/")[-1].lower() for u in portal.requested if u.endswith(".pdf") and "guidelines" not in u)

        mock = AsyncMock(side_effect=["this is not json", json.dumps(PASS1), json.dumps(PASS2)])
        with patch("llm.LlmChat.send_message", new=mock), patch("llm.asyncio.sleep", new=no_sleep):
            assert client.post(f"/api/admin/schemes/{sid}/extract-rules", headers=h).status_code == 202
            run = _wait(client, h, sid, "rule_extraction")
        assert run["status"] == "completed_with_issues"
        drafts = client.get(f"/api/admin/schemes/{sid}/rule-drafts", headers=h).json()
        latest = drafts["latest"]
        assert latest["status"] == "draft" and latest["version"] == 1 and len(latest["conditions"]) == 2
        income = next(r for r in latest["conditions"] if r["student_attribute"] == "annual_family_income")
        assert income["verification_status"] == "needs_manual_verification" and "inclusive_operator_not_supported_by_wording" in income["issues"]
        assert income["source_type"] == "pdf" and income["page_number"] == 1 and income["source_url"] == f"{BASE}/docs/alpha-guidelines.pdf"
        assert income["quotation"] == INCOME_Q and income["original_amount"] == "Rs. 2,00,000"
        dom = next(r for r in latest["conditions"] if r["student_attribute"] == "domicile_maharashtra")
        assert dom["verification_status"] == "verified" and dom["page_number"] == 2
        cands = drafts["candidates"]
        assert len(cands) == 4 and [c["quotation_verified"] for c in cands] == [True, True, False, True]
        assert drafts["extraction_run"]["llm_calls"][0]["attempts"] == 2 and "llm_invalid_response" in drafts["extraction_run"]["llm_calls"][0]["errors"]
        un = client.get(f"/api/admin/schemes/{sid}/unmapped-conditions", headers=h).json()["items"]
        reasons = sorted(u["reason"] for u in un)
        assert reasons == ["unsupported_by_source", "vague_wording"]
        assert "sk-emergent" not in json.dumps(drafts) and "EMERGENT_LLM_KEY" not in json.dumps(drafts)

        with patch("llm.LlmChat.send_message", new=AsyncMock(side_effect=[json.dumps(PASS1), json.dumps(PASS2)])):
            client.post(f"/api/admin/schemes/{sid}/extract-rules", headers=h)
            _wait(client, h, sid, "rule_extraction")
        versions = client.get(f"/api/admin/schemes/{sid}/rule-drafts", headers=h).json()["versions"]
        assert [v["version"] for v in versions] == [2, 1]  # history preserved

    def test_llm_invalid_json_fails_run(self, seeded):
        client, h, sid, portal, settings = seeded
        _use_pdf(client, portal, settings, VALID_PDF)
        client.post(f"/api/admin/schemes/{sid}/process-content", headers=h)
        _wait(client, h, sid, "content_processing")
        with patch("llm.LlmChat.send_message", new=AsyncMock(return_value="nope")), patch("llm.asyncio.sleep", new=no_sleep):
            client.post(f"/api/admin/schemes/{sid}/extract-rules", headers=h)
            run = _wait(client, h, sid, "rule_extraction")
        assert run["status"] == "failed" and "llm_invalid_response" in run["error"]
        assert client.get(f"/api/admin/schemes/{sid}/rule-drafts", headers=h).json()["latest"] is None

    @pytest.mark.parametrize("pdf,status", [(make_pdf([None], image_only=True), "requires_manual_review"), (b"%PDF-1.4 broken", "failed")], ids=["scanned", "corrupted"])
    def test_bad_pdfs_recorded_and_retry(self, seeded, pdf, status):
        client, h, sid, portal, settings = seeded
        _use_pdf(client, portal, settings, pdf)
        client.post(f"/api/admin/schemes/{sid}/process-content", headers=h)
        assert _wait(client, h, sid, "content_processing")["status"] == "completed_with_issues"
        doc = client.get(f"/api/admin/schemes/{sid}/documents", headers=h).json()["items"][0]
        assert doc["processing_status"] == status and doc["processing_error"]
        _use_pdf(client, portal, settings, VALID_PDF)
        client.post(f"/api/admin/schemes/{sid}/retry-processing", headers=h)
        _wait(client, h, sid, "content_processing")
        doc = client.get(f"/api/admin/schemes/{sid}/documents", headers=h).json()["items"][0]
        assert doc["processing_status"] == ("processed" if status == "failed" else status)

    def test_download_failure(self, seeded):
        client, h, sid, portal, settings = seeded
        client.app.state.processing_factory = lambda db: ProcessingService(db, settings, client.app.state.llm,
                                                                           transport=httpx.MockTransport(portal.handler), sleep=no_sleep)
        client.post(f"/api/admin/schemes/{sid}/process-content", headers=h)
        _wait(client, h, sid, "content_processing")
        doc = client.get(f"/api/admin/schemes/{sid}/documents", headers=h).json()["items"][0]
        assert doc["processing_status"] == "failed" and doc["retrieval_status"] == "inaccessible" and doc["processing_error"] == "http_404"


@pytest.mark.live
def test_live_two_pass_on_synthetic_text(real_settings):
    segs = [{"ref": "P0.1", "source_type": "pdf", "page_number": 1, "heading": "Synthetic guideline",
             "text": f"SYNTHETIC TEST DOCUMENT. The {INCOME_Q}. The applicant {DOMICILE_Q}. Students should have good conduct."}]

    async def go():
        svc = LLMService(real_settings)
        cands, m1 = await llm_module.extract_candidate_conditions(svc, "Synthetic Test Scheme", segs, ["annual_family_income", "domicile_maharashtra", "other"])
        drafted, m2 = await llm_module.verify_and_draft_rules(svc, "Synthetic Test Scheme", segs, cands, ["annual_family_income", "domicile_maharashtra", "other"])
        return cands, drafted, m1, m2
    loop = asyncio.new_event_loop()
    cands, drafted, m1, m2 = loop.run_until_complete(asyncio.wait_for(go(), 240))
    income = [c for c in cands if c.get("student_attribute") == "annual_family_income"]
    assert income and income[0]["operator"] == "lt" and income[0]["source_ref"] == "P0.1"
    assert all(c["quotation"].lower() in segs[0]["text"].lower() for c in cands if c.get("quotation"))
    assert isinstance(drafted["rules"], list) and m1["attempts"] >= 1 and m2["response_chars"] > 0
