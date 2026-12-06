"""Phase 3 public-URL API regression: auth guards, rule listing/filters, 409 guards, eligibility profiles & evaluation.
Needs /tmp/tokens.json from `python scripts/clerk_test_users.py --tokens | tail -1 > /tmp/tokens.json`.
Mostly read-only on seeded SAMPLE rules; creates TEST_ profiles (archived at the end)."""
import json
import os
from pathlib import Path

import pytest
import requests

BASE_URL = (os.environ.get("REACT_APP_BACKEND_URL") or [l.split("=", 1)[1] for l in Path("/app/frontend/.env").read_text().splitlines()
                                                      if l.startswith("REACT_APP_BACKEND_URL=")][0]).rstrip("/")
TOK = json.loads(Path("/tmp/tokens.json").read_text()) if Path("/tmp/tokens.json").exists() else None
pytestmark = pytest.mark.skipif(TOK is None, reason="no tokens")


def H(role="admin"):
    return {"Authorization": f"Bearer {TOK[role]['token']}"}


@pytest.fixture(scope="module")
def rules():
    r = requests.get(f"{BASE_URL}/api/admin/rules", params={"page_size": 200}, headers=H(), timeout=30)
    assert r.status_code == 200
    return r.json()["items"]


def find(rules, scheme, name):
    return next(r for r in rules if r["scheme_snapshot"]["name"] == scheme and r["rule_name"] == name)


# ---- auth guards ----
GUARDED = [("get", "/api/admin/rules"), ("get", "/api/admin/rules/facets"), ("get", "/api/admin/rule-conflicts"),
           ("get", "/api/admin/eligibility/attributes"), ("get", "/api/admin/eligibility/profiles"),
           ("post", "/api/admin/eligibility/evaluate"), ("get", "/api/admin/eligibility/evaluations"),
           ("post", "/api/admin/schemes/x/rules/import-drafts"), ("post", "/api/admin/schemes/x/rules/verify"),
           ("post", "/api/admin/schemes/x/rules/reconcile-versions"), ("post", "/api/admin/rules/x/approve"),
           ("post", "/api/admin/rule-conflicts/x/resolve")]


@pytest.mark.parametrize("method,path", GUARDED)
def test_guards(method, path):
    r = getattr(requests, method)(BASE_URL + path, json={}, timeout=30)
    assert r.status_code == 401, (path, r.status_code)
    r = getattr(requests, method)(BASE_URL + path, json={}, headers=H("student"), timeout=30)
    assert r.status_code == 403, (path, r.status_code)


# ---- listing / facets / filters ----
def test_facets_categories(rules):
    f = requests.get(f"{BASE_URL}/api/admin/rules/facets", headers=H(), timeout=30).json()
    assert len(f["by_category"]) == 6
    assert len(rules) >= 37


@pytest.mark.parametrize("params", [{"category": "Farmer"}, {"status": "VERIFIED"}, {"source_type": "pdf"}, {"verification_status": "conflict"},
                                    {"q": "Income"}, {"content_version": 1}])
def test_filters(params):
    r = requests.get(f"{BASE_URL}/api/admin/rules", params=params, headers=H(), timeout=30)
    assert r.status_code == 200
    items = r.json()["items"]
    assert items
    for i in items:
        if "category" in params:
            assert i["scheme_snapshot"]["category"] == "Farmer"
        if "status" in params:
            assert i["status"] == "VERIFIED"
        if "source_type" in params:
            assert i["evidence"]["source_type"] == "pdf"
        if "q" in params:
            assert "income" in (i["rule_name"] + i["scheme_snapshot"]["name"]).lower()


def test_bad_filter_422():
    assert requests.get(f"{BASE_URL}/api/admin/rules", params={"status": "BOGUS"}, headers=H(), timeout=30).status_code == 422


def test_rule_detail_has_7_gates(rules):
    r = requests.get(f"{BASE_URL}/api/admin/rules/{rules[0]['id']}", headers=H(), timeout=30)
    assert r.status_code == 200
    d = r.json()
    assert [g["gate"] for g in d["rule"]["gates"]] == [1, 2, 3, 4, 5, 6, 7]
    assert "versions" in d and "history" in d and "evidence" in d
    assert requests.get(f"{BASE_URL}/api/admin/rules/nope", headers=H(), timeout=30).status_code == 404


def test_import_idempotent(rules):
    sid = rules[0]["scheme_id"]
    r = requests.post(f"{BASE_URL}/api/admin/schemes/{sid}/rules/import-drafts", json={}, headers=H(), timeout=60)
    assert r.status_code == 200, r.text
    assert r.json()["imported"] == 0 and r.json()["skipped_existing"] >= 1


def test_rejected_and_conflict_cannot_be_approved_or_activated(rules):
    rej = next((r for r in rules if r["status"] == "REJECTED"), None)
    con = next((r for r in rules if r["status"] == "CONFLICT_DETECTED"), None)
    if rej is None or con is None:  # preview data changes as admins resolve items; covered deterministically in test_phase3.py
        pytest.skip("preview data currently has no REJECTED or no CONFLICT_DETECTED rule")
    for rule in (rej, con):
        assert requests.post(f"{BASE_URL}/api/admin/rules/{rule['id']}/approve", json={}, headers=H(), timeout=30).status_code == 409
        assert requests.post(f"{BASE_URL}/api/admin/rules/{rule['id']}/activate", json={}, headers=H(), timeout=30).status_code == 409


def test_manual_review_needs_checkbox_and_note(rules):
    rule = find(rules, "[SAMPLE] Assistive Devices Grant", "Income limit (period unclear)")
    if rule["status"] != "NEEDS_MANUAL_REVIEW":
        pytest.skip("already handled")
    u = f"{BASE_URL}/api/admin/rules/{rule['id']}/approve"
    assert requests.post(u, json={"note": "short"}, headers=H(), timeout=30).status_code == 422
    assert requests.post(u, json={"note": "long enough note here", "manual_verification": False}, headers=H(), timeout=30).status_code == 422


def test_non_evaluable_cannot_be_approved(rules):
    rule = find(rules, "[SAMPLE] Micro Irrigation Subsidy", "Not availed in 7 years")
    r = requests.post(f"{BASE_URL}/api/admin/rules/{rule['id']}/approve", json={"note": "manually checked this", "manual_verification": True},
                      headers=H(), timeout=30)
    assert r.status_code == 409


def test_resolve_note_min_length():
    r = requests.post(f"{BASE_URL}/api/admin/rule-conflicts/x/resolve", json={"action": "dismiss", "note": "short"}, headers=H(), timeout=30)
    assert r.status_code == 422


# ---- eligibility sandbox ----
class TestProfiles:
    ids = []

    def test_attributes_registry(self):
        r = requests.get(f"{BASE_URL}/api/admin/eligibility/attributes", headers=H(), timeout=30)
        assert r.status_code == 200 and r.json()

    def test_profile_crud_and_evaluate(self):
        body = {"label": "TEST_pensioner", "beneficiary_type": "pensioner",
                "attributes": {"date_of_birth": "1950-01-01", "receives_other_pension": False, "annual_family_income": 15000}}
        r = requests.post(f"{BASE_URL}/api/admin/eligibility/profiles", json=body, headers=H(), timeout=30)
        assert r.status_code == 201, r.text
        p = r.json()
        TestProfiles.ids.append(p["id"])
        assert p["label"] == "TEST_pensioner" and "_id" not in p
        lst = requests.get(f"{BASE_URL}/api/admin/eligibility/profiles", headers=H(), timeout=30).json()["items"]
        assert any(x["id"] == p["id"] for x in lst)
        ev = requests.post(f"{BASE_URL}/api/admin/eligibility/evaluate", json={"profile_id": p["id"], "category": "Pensioner / Special Assistance",
                                                                                 "as_of": "2026-12-01"}, headers=H(), timeout=60)
        assert ev.status_code == 200, ev.text
        e = ev.json()
        assert e["results"] and all(x["category"] == "Pensioner / Special Assistance" for x in e["results"])
        rep = requests.post(f"{BASE_URL}/api/admin/eligibility/evaluations/{e['id']}/reproduce", headers=H(), timeout=60).json()
        assert rep["identical"] is True

    def test_evaluate_validation(self):
        assert requests.post(f"{BASE_URL}/api/admin/eligibility/evaluate", json={}, headers=H(), timeout=30).status_code == 422
        assert requests.post(f"{BASE_URL}/api/admin/eligibility/evaluate", json={"attributes": {"age": "abc"}}, headers=H(), timeout=30).status_code == 422
        assert requests.post(f"{BASE_URL}/api/admin/eligibility/profiles", json={"label": "<x>", "beneficiary_type": "pensioner"},
                             headers=H(), timeout=30).status_code == 422

    def test_archive(self):
        for pid in TestProfiles.ids:
            assert requests.delete(f"{BASE_URL}/api/admin/eligibility/profiles/{pid}", headers=H(), timeout=30).status_code == 200
            lst = requests.get(f"{BASE_URL}/api/admin/eligibility/profiles", headers=H(), timeout=30).json()["items"]
            assert not any(x["id"] == pid for x in lst)
            assert requests.delete(f"{BASE_URL}/api/admin/eligibility/profiles/{pid}", headers=H(), timeout=30).status_code == 404
