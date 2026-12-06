import time

import pytest
from pymongo.errors import DuplicateKeyError, WriteError

from db_schema import COLLECTIONS
from tests.phase1_helpers import BASE, FakePortal, _OTHER_KEY, auth, make_token, portal_factory

STUDENT_A, STUDENT_B, ADMIN = "user_student_a", "user_student_b", "user_admin_test"
PROFILE = {"full_name": "Test Student A", "gender": "female", "category": "OBC", "annual_family_income": 250000,
           "domicile_maharashtra": True, "education_level": "undergraduate", "academic_year": "2026-27", "date_of_birth": "2005-04-01"}


class TestDatabase:
    def test_collections_registered(self):
        assert {"users", "student_profiles", "scholarships", "scholarship_rules", "scheme_source_records",
                "scheme_extracted_content", "discovery_logs", "documents", "eligibility_results", "audit_logs"} <= set(COLLECTIONS)

    def test_schema_and_unique_indexes_enforced(self, app_client):
        from pymongo import MongoClient
        settings = app_client.app.state.settings
        db = MongoClient(settings.mongo_url)[settings.db_name]
        assert set(COLLECTIONS) <= set(db.list_collection_names())
        for name, spec in COLLECTIONS.items():
            idx = db[name].index_information()
            for model in spec["indexes"]:
                assert model.document["name"] in idx, (name, model.document["name"])
        with pytest.raises(WriteError):
            db.scholarships.insert_one({"id": "x", "name": "Test"})  # missing required fields
        with pytest.raises(WriteError):
            db.scholarships.insert_one({"id": "x", "dedupe_key": "k", "name": "T", "extraction_status": "bogus",
                                        "source_portal": "mahadbt2", "created_at": "t", "updated_at": "t"})
        ok = {"id": "x1", "dedupe_key": "k1", "name": "T", "extraction_status": "discovered", "source_portal": "mahadbt2",
              "attempt_count": 0, "review_status": "none", "created_at": "t", "updated_at": "t"}
        db.scholarships.insert_one(ok)
        with pytest.raises(DuplicateKeyError):
            db.scholarships.insert_one({**ok, "id": "x2"})
        with pytest.raises(WriteError):
            db.eligibility_results.insert_one({"id": "e", "user_id": "u", "scheme_id": "s", "rule_version": 1,
                                               "result": "MAYBE", "evaluated_at": "t"})


class TestAuth:
    def test_no_token_401(self, app_client):
        assert app_client.get("/api/auth/me").status_code == 401

    def test_valid_token(self, app_client):
        r = app_client.get("/api/auth/me", headers=auth(STUDENT_A))
        assert r.status_code == 200 and r.json()["role"] == "student" and r.json()["has_profile"] is False

    def test_admin_email_gets_admin(self, app_client):
        assert app_client.get("/api/auth/me", headers=auth(ADMIN)).json()["role"] == "admin"

    def test_expired_token_401(self, app_client):
        assert app_client.get("/api/auth/me", headers=auth(STUDENT_A, exp_delta=-60)).status_code == 401

    def test_wrong_signature_401(self, app_client):
        bad = make_token(STUDENT_A, key=_OTHER_KEY)
        assert app_client.get("/api/auth/me", headers={"Authorization": f"Bearer {bad}"}).status_code == 401

    def test_garbage_token_401(self, app_client):
        assert app_client.get("/api/auth/me", headers={"Authorization": "Bearer not.a.jwt"}).status_code == 401

    def test_student_blocked_from_admin(self, app_client):
        h = auth(STUDENT_A)
        for method, path in [("get", "/api/admin/schemes"), ("get", "/api/admin/discovery-logs"), ("get", "/api/admin/extraction-status"),
                             ("post", "/api/admin/discovery/run"), ("post", "/api/admin/schemes/x/retry"), ("get", "/api/users")]:
            assert getattr(app_client, method)(path, headers=h).status_code == 403, path

    def test_admin_blocked_from_student_profile(self, app_client):
        assert app_client.get("/api/student/profile", headers=auth(ADMIN)).status_code == 403

    def test_role_demotion_takes_effect(self, app_client):
        app_client.get("/api/auth/me", headers=auth(ADMIN))
        app_client.get("/api/auth/me", headers=auth("user_admin2"))
        from pymongo import MongoClient
        s = app_client.app.state.settings
        MongoClient(s.mongo_url)[s.db_name].users.update_one({"user_id": "user_admin2"}, {"$set": {"role": "admin"}})
        assert app_client.get("/api/admin/schemes", headers=auth("user_admin2")).status_code == 200
        assert app_client.patch("/api/users/user_admin2/role", json={"role": "student"}, headers=auth(ADMIN)).status_code == 200
        assert app_client.get("/api/admin/schemes", headers=auth("user_admin2")).status_code == 403

    def test_last_admin_protected(self, app_client):
        app_client.get("/api/auth/me", headers=auth(ADMIN))
        assert app_client.patch(f"/api/users/{ADMIN}/role", json={"role": "student"}, headers=auth(ADMIN)).status_code == 409

    def test_unknown_role_rejected(self, app_client):
        app_client.get("/api/auth/me", headers=auth(STUDENT_A))
        assert app_client.patch(f"/api/users/{STUDENT_A}/role", json={"role": "superuser"}, headers=auth(ADMIN)).status_code == 403


class TestProfile:
    def test_crud(self, app_client):
        h = auth(STUDENT_A)
        assert app_client.get("/api/student/profile", headers=h).status_code == 404
        r = app_client.post("/api/student/profile", json=PROFILE, headers=h)
        assert r.status_code == 201 and r.json()["category"] == "OBC" and r.json()["user_id"] == STUDENT_A
        assert app_client.post("/api/student/profile", json=PROFILE, headers=h).status_code == 409
        r = app_client.put("/api/student/profile", json={"district": "Pune", "annual_family_income": None}, headers=h)
        assert r.status_code == 200 and r.json()["district"] == "Pune" and r.json()["annual_family_income"] is None
        assert r.json()["full_name"] == "Test Student A"
        assert app_client.get("/api/auth/me", headers=h).json()["has_profile"] is True

    def test_minimal_profile_allowed(self, app_client):
        r = app_client.post("/api/student/profile", json={"full_name": "Test Min"}, headers=auth(STUDENT_A))
        assert r.status_code == 201 and r.json()["category"] is None

    @pytest.mark.parametrize("bad", [{"full_name": ""}, {"full_name": "Test", "annual_family_income": -1},
                                     {"full_name": "Test", "category": "XYZ"}, {"full_name": "Test", "academic_year": "2026-29"},
                                     {"full_name": "Test", "date_of_birth": "2999-01-01"}, {"full_name": "<script>x</script>"},
                                     {"full_name": "Test", "user_id": "someone_else"}, {"full_name": "Test", "role": "admin"},
                                     {"full_name": "Test", "disability": False, "disability_percentage": 40}])
    def test_invalid_input(self, app_client, bad):
        r = app_client.post("/api/student/profile", json=bad, headers=auth(STUDENT_A))
        assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"

    def test_put_cannot_blank_name(self, app_client):
        h = auth(STUDENT_A)
        app_client.post("/api/student/profile", json=PROFILE, headers=h)
        assert app_client.put("/api/student/profile", json={"full_name": None}, headers=h).status_code == 422

    def test_isolation(self, app_client):
        app_client.post("/api/student/profile", json=PROFILE, headers=auth(STUDENT_A))
        r = app_client.get("/api/student/profile", headers=auth(STUDENT_B))
        assert r.status_code == 404
        app_client.post("/api/student/profile", json={"full_name": "Test Student B"}, headers=auth(STUDENT_B))
        assert app_client.get("/api/student/profile", headers=auth(STUDENT_A)).json()["full_name"] == "Test Student A"


def _wait_run(client, h, run_id, timeout=20):
    end = time.time() + timeout
    while time.time() < end:
        logs = client.get("/api/admin/discovery-logs", headers=h).json()["items"]
        run = next((l for l in logs if l["id"] == run_id), None)
        if run and run["status"] != "running":
            return run
        time.sleep(0.2)
    raise AssertionError("run did not finish")


class TestSchemeAndAdminApi:
    def test_discovery_via_api(self, app_client):
        portal = FakePortal()
        app_client.app.state.discovery_factory = portal_factory(portal, app_client.app.state.settings)
        h = auth(ADMIN)
        r = app_client.post("/api/admin/discovery/run", headers=h)
        assert r.status_code == 202
        run = _wait_run(app_client, h, r.json()["run_id"])
        assert run["status"] == "completed_with_errors" and run["summary"]["schemes_found"] == 6

        status = app_client.get("/api/admin/extraction-status", headers=h).json()
        assert status["total_schemes"] == 6 and status["by_status"]["extracted"] == 3 and status["by_status"]["inaccessible"] == 3
        assert status["pending_review"] == 3

        listing = app_client.get("/api/schemes").json()
        assert listing["total"] == 6 and "dedupe_key" not in listing["items"][0]
        assert app_client.get("/api/schemes", params={"q": "alpha"}).json()["total"] == 1
        assert app_client.get("/api/schemes", params={"status": "inaccessible"}).json()["total"] == 3
        assert app_client.get("/api/schemes", params={"status": "nope"}).status_code == 422

        alpha = next(i for i in listing["items"] if i["name"] == "Test Scheme Alpha")
        detail = app_client.get(f"/api/schemes/{alpha['id']}").json()
        assert detail["content"]["source_url"] == f"{BASE}/scheme/alpha/details" and len(detail["documents"]) == 1
        sources = app_client.get(f"/api/schemes/{alpha['id']}/sources").json()
        assert sources["source_records"] and "raw_html" not in sources["source_records"][0]
        assert app_client.get("/api/schemes/does-not-exist").status_code == 404

        gamma = next(i for i in listing["items"] if i["name"] == "Test Scheme Delta")
        r = app_client.post(f"/api/admin/schemes/{gamma['id']}/retry", headers=h)
        assert r.status_code == 202
        retry_run = _wait_run(app_client, h, r.json()["run_id"])
        assert retry_run["status"] == "completed"
        assert app_client.get("/api/schemes").json()["total"] == 6  # retry created no duplicate
        assert app_client.post("/api/admin/schemes/nope/retry", headers=h).status_code == 404

        zeta = next(i for i in listing["items"] if i["name"] == "Test Scheme Zeta")
        assert app_client.post(f"/api/admin/schemes/{zeta['id']}/review", json={"note": "Checked: Details link is script-only"}, headers=h).status_code == 200
        assert app_client.get("/api/admin/schemes", params={"review_status": "reviewed"}, headers=h).json()["total"] == 1
        actions = {a["action"] for a in app_client.get("/api/admin/audit-logs", headers=h).json()["items"]}
        assert {"discovery.run_started", "scheme.retry_requested", "scheme.failure_reviewed"} <= actions

    def test_phase0_health_still_works(self, app_client):
        assert app_client.get("/api/health").json()["status"] == "ok"
        assert app_client.get("/api/health/database").json()["status"] == "connected"
