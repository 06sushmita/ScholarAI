"""Iteration 6 live (public URL) retest of the iteration-5 review fixes. MUTATES [SAMPLE] rules (Widow, Single Women, Pre-Matric Girl).
Needs /tmp/tokens.json (`python scripts/clerk_test_users.py --tokens | tail -1 > /tmp/tokens.json`). Run serially: -n 0."""
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
import requests

BASE_URL = [l.split("=", 1)[1] for l in Path("/app/frontend/.env").read_text().splitlines() if l.startswith("REACT_APP_BACKEND_URL=")][0].rstrip("/")
TOK = json.loads(Path("/tmp/tokens.json").read_text()) if Path("/tmp/tokens.json").exists() else None
pytestmark = pytest.mark.skipif(TOK is None, reason="no tokens")
H = {"Authorization": f"Bearer {TOK['admin']['token']}"} if TOK else {}
NOTE = "TEST_ iteration 6 retest note"


def heads():
    r = requests.get(f"{BASE_URL}/api/admin/rules", params={"page_size": 200}, headers=H, timeout=30)
    assert r.status_code == 200
    return r.json()["items"]


def find(scheme_part, name):
    return next(r for r in heads() if scheme_part in r["scheme_snapshot"]["name"] and r["rule_name"] == name)


def post(path, body=None):
    return requests.post(f"{BASE_URL}/api{path}", json=body or {}, headers=H, timeout=60)


def msg(r):
    j = r.json()
    return j.get("detail") or (j.get("error") or {}).get("message") or ""


def approve_activate_ready(rule):
    """Bring a rule to ACTIVE-able state; returns rule id."""
    if rule["status"] == "VERIFIED":
        r = post(f"/admin/rules/{rule['id']}/approve", {"note": NOTE})
        assert r.status_code == 200, r.text
    return rule["id"]


# ---- Fix 1: admin review flag survives re-run checks ----
def test_fix1_manual_review_survives_reverify():
    rule = find("Widow", "Adult")
    if rule["status"] == "VERIFIED":
        r = post(f"/admin/rules/{rule['id']}/manual-review", {"note": NOTE})
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "NEEDS_MANUAL_REVIEW"
    r = post(f"/admin/rules/{rule['id']}/verify")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "NEEDS_MANUAL_REVIEW"
    assert r.json()["verification_status"] == "needs_review"


# ---- Fix 1b: correction request blocks approval until 'Correct rule' ----
def test_fix1b_correction_blocks_approve_then_edit_clears():
    cands = [r for r in heads() if r["status"] == "VERIFIED" and not (r.get("correction_request") or {}).get("open")
             and not any(k in r["scheme_snapshot"]["name"] for k in ("Single Women", "Old Age", "Pre-Matric"))]
    if not cands:
        pytest.skip("no spare VERIFIED SAMPLE rule left to mutate")
    rule = cands[0]
    r = post(f"/admin/rules/{rule['id']}/request-correction", {"note": NOTE})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "NEEDS_MANUAL_REVIEW"
    r = post(f"/admin/rules/{rule['id']}/verify")
    assert r.json()["status"] == "NEEDS_MANUAL_REVIEW"
    r = post(f"/admin/rules/{rule['id']}/approve", {"note": NOTE + " manual", "manual_verification": True})
    assert r.status_code == 409, r.text
    assert "correction" in msg(r).lower()
    r = post(f"/admin/rules/{rule['id']}/edit", {"note": NOTE, "rule_name": rule["rule_name"] + " (corrected)"})
    assert r.status_code == 200, r.text
    new = r.json()
    assert new["version"] == rule["version"] + 1
    assert not (new.get("correction_request") or {}).get("open")
    assert new["status"] == "VERIFIED", new["status"]
    r = post(f"/admin/rules/{new['id']}/approve", {"note": NOTE})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "ADMIN_APPROVED"


# ---- Fix 2: contradictory mandatory rules cannot both be ACTIVE ----
def test_fix2_contradictory_mandatory_activation_blocked():
    a, b = find("Single Women", "Age 18-45"), find("Single Women", "Age above 45")
    if (a["condition"].get("applicability") or "") != (b["condition"].get("applicability") or ""):
        pytest.skip("applicability already differs (iteration 6 set 'special component' on Age above 45 v2)")
    for x in (a, b):
        approve_activate_ready(x)
    r = post(f"/admin/rules/{a['id']}/activate", {"note": NOTE})
    assert r.status_code == 200, r.text
    try:
        r = post(f"/admin/rules/{b['id']}/activate", {"note": NOTE})
        assert r.status_code == 409, r.text
        assert "contradicts active mandatory rule" in msg(r)
    finally:
        assert post(f"/admin/rules/{a['id']}/deactivate", {"note": NOTE}).status_code == 200
    # once A is inactive, B can be activated, then A is blocked
    r = post(f"/admin/rules/{b['id']}/activate", {"note": NOTE})
    assert r.status_code == 200, r.text
    r = post(f"/admin/rules/{a['id']}/activate", {"note": NOTE})
    assert r.status_code == 409
    assert post(f"/admin/rules/{b['id']}/deactivate", {"note": NOTE}).status_code == 200


# ---- Fix 8: as_of default is India date ----
def test_fix8_as_of_india_date():
    r = post("/admin/eligibility/evaluate", {"attributes": {"date_of_birth": "1950-01-01"}})
    assert r.status_code == 200, r.text
    assert r.json()["as_of"] == datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat()


# ---- regression: approve -> activate -> deactivate ----
def test_regression_lifecycle():
    rule = find("Pre-Matric", "Girl student")
    if rule["status"] == "VERIFIED":
        r = post(f"/admin/rules/{rule['id']}/approve", {"note": NOTE})
        assert r.status_code == 200 and r.json()["status"] == "ADMIN_APPROVED"
    r = post(f"/admin/rules/{rule['id']}/activate", {"note": NOTE})
    assert r.status_code == 200 and r.json()["status"] == "ACTIVE", r.text
    r = post(f"/admin/rules/{rule['id']}/deactivate", {"note": NOTE})
    assert r.status_code == 200 and r.json()["status"] == "INACTIVE"
    d = requests.get(f"{BASE_URL}/api/admin/rules/{rule['id']}", headers=H, timeout=30).json()
    assert d["rule"]["status"] == "INACTIVE"
    assert {"approved", "activated", "deactivated"} <= {h.get("action") or h.get("event") for h in d["history"]}


@pytest.mark.parametrize("attrs,expected", [
    ({"date_of_birth": "1950-01-01", "annual_family_income": 10000, "receives_other_pension": False}, "ELIGIBLE"),
    ({"date_of_birth": "1975-01-01", "annual_family_income": 10000, "receives_other_pension": False}, "NOT_ELIGIBLE"),
    ({"date_of_birth": "1950-01-01"}, "NEEDS_MORE_INFORMATION"),
])
def test_regression_eligibility_old_age(attrs, expected):
    r = post("/admin/eligibility/evaluate", {"attributes": attrs})
    assert r.status_code == 200, r.text
    doc = r.json()
    res = next(x for x in doc["results"] if "Old Age" in x["scheme_name"])
    assert res["status"] == expected, res
    rep = post(f"/admin/eligibility/evaluations/{doc['id']}/reproduce")
    assert rep.status_code == 200 and rep.json()["identical"] is True


def test_regression_conflicts_tab():
    r = requests.get(f"{BASE_URL}/api/admin/rule-conflicts", params={"status": "all"}, headers=H, timeout=30)
    assert r.status_code == 200
    assert isinstance(r.json()["items"], list)
