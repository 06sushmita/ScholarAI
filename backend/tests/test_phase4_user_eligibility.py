# Phase 4: public schemes category filter + signed-in user eligibility check + authz
import json
import os
import subprocess

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
PENSION = "8ff3016e-15ec-4374-a797-284995ec7da2"
NO_ACTIVE = "a7242b82-b0f7-4c69-b999-67c56c5d5c94"  # Micro Irrigation: VERIFIED rules only
EVERYTHING = "/tmp/tok.json"


@pytest.fixture(scope="module")
def tokens():
    if not os.path.exists(EVERYTHING):
        out = subprocess.run(["python", "scripts/clerk_test_users.py", "--tokens"], cwd="/app/backend",
                             capture_output=True, text=True).stdout
        open(EVERYTHING, "w").write(out)
    d = json.load(open(EVERYTHING))
    return {k: {"Authorization": f"Bearer {v['token']}"} for k, v in d.items()}


def check(h, scheme, attrs, btype="other"):
    return requests.post(f"{BASE_URL}/api/eligibility/check", headers=h,
                         json={"scheme_id": scheme, "beneficiary_type": btype, "attributes": attrs})


# Schemes category filter
def test_category_filter():
    r = requests.get(f"{BASE_URL}/api/schemes", params={"category": "Farmer"}).json()
    assert len(r["categories"]) == 6 and "Farmer" in r["categories"]
    assert r["total"] >= 1 and all(i["category"] == "Farmer" for i in r["items"])


def test_scheme_detail():
    r = requests.get(f"{BASE_URL}/api/schemes/{PENSION}")
    assert r.status_code == 200 and r.json()["scheme"]["category"] == "Pensioner / Special Assistance"


# Eligibility outcomes
def test_attributes_registry(tokens):
    r = requests.get(f"{BASE_URL}/api/eligibility/attributes", headers=tokens["student"])
    assert r.status_code == 200 and "beneficiary_types" in r.json()


def test_eligible(tokens):
    r = check(tokens["student"], PENSION, {"date_of_birth": "1950-01-01", "annual_family_income": 15000, "receives_other_pension": False})
    assert r.status_code == 200, r.text
    res = r.json()["result"]
    assert res["status"] == "ELIGIBLE"


def test_not_eligible(tokens):
    r = check(tokens["student"], PENSION, {"date_of_birth": "1976-01-01", "annual_family_income": 15000, "receives_other_pension": False})
    assert r.json()["result"]["status"] == "NOT_ELIGIBLE"


def test_needs_info(tokens):
    r = check(tokens["student"], PENSION, {})
    assert r.json()["result"]["status"] == "NEEDS_MORE_INFORMATION"


def test_no_active_rules_excludes_verified(tokens):
    r = check(tokens["student"], NO_ACTIVE, {"date_of_birth": "1996-01-01"})
    res = r.json()["result"]
    assert res["status"] in ("NO_ACTIVE_RULES", "UNDER_REVIEW")
    assert not res.get("conditions")


def test_unknown_scheme_404(tokens):
    assert check(tokens["student"], "nope", {}).status_code == 404


def test_bad_attribute_422(tokens):
    assert check(tokens["student"], PENSION, {"not_a_real_attr": 1}).status_code == 422


# Authorization
def test_check_requires_auth():
    assert check({}, PENSION, {}).status_code == 401


def test_user_forbidden_admin(tokens):
    assert requests.get(f"{BASE_URL}/api/admin/rules", headers=tokens["student"]).status_code == 403
    r = requests.post(f"{BASE_URL}/api/admin/eligibility/evaluate", headers=tokens["student"], json={})
    assert r.status_code == 403


def test_admin_still_works(tokens):
    assert requests.get(f"{BASE_URL}/api/admin/rules", headers=tokens["admin"]).status_code == 200
