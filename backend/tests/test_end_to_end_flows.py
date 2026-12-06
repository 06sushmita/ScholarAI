"""End-to-end API tests for auth, student suggestions, role guards, and quarantined rule approval."""
import copy
import sys
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from config import load_settings  # noqa: E402
from main import create_app  # noqa: E402


class _Result:
    def __init__(self, matched=0):
        self.matched_count = matched


class _Cursor:
    def __init__(self, docs):
        self._docs = list(docs)

    def sort(self, key_or_list, direction=1):
        if isinstance(key_or_list, str):
            self._docs.sort(key=lambda d: str(d.get(key_or_list) or ""), reverse=(direction == -1))
        return self

    def skip(self, n):
        self._docs = self._docs[n:]
        return self

    def limit(self, n):
        self._docs = self._docs[:n]
        return self

    async def to_list(self, n):
        return [copy.deepcopy(d) for d in self._docs[:n]]

    def __aiter__(self):
        self._iter = iter([copy.deepcopy(d) for d in self._docs])
        return self

    async def __anext__(self):
        try:
            return next(self._iter)
        except StopIteration:
            raise StopAsyncIteration


def _matches(doc, query):
    if not query:
        return True
    for k, v in query.items():
        if k == "$or":
            if not any(_matches(doc, sub) for sub in v):
                return False
            continue
        cur = doc
        for part in k.split("."):
            cur = cur.get(part) if isinstance(cur, dict) else None
        if isinstance(v, dict):
            if "$in" in v and cur not in v["$in"]:
                return False
            if "$nin" in v and cur in v["$nin"]:
                return False
            if "$ne" in v and cur == v["$ne"]:
                return False
        else:
            if cur != v:
                return False
    return True


def _apply_proj(doc, proj):
    if not proj:
        return copy.deepcopy(doc)
    d = copy.deepcopy(doc)
    if proj.get("_id") == 0:
        d.pop("_id", None)
    return d


class _MemCollection:
    def __init__(self):
        self.docs = []

    async def find_one(self, query=None, proj=None, sort=None):
        items = [d for d in self.docs if _matches(d, query or {})]
        if sort:
            key, direction = sort[0]
            items.sort(key=lambda d: str(d.get(key) or ""), reverse=(direction == -1))
        return _apply_proj(items[0], proj) if items else None

    def find(self, query=None, proj=None):
        items = [_apply_proj(d, proj) for d in self.docs if _matches(d, query or {})]
        return _Cursor(items)

    async def count_documents(self, query=None, limit=None):
        n = sum(1 for d in self.docs if _matches(d, query or {}))
        return min(n, limit) if limit is not None else n

    async def insert_one(self, doc):
        self.docs.append(copy.deepcopy(doc))

    async def update_one(self, query, update, upsert=False):
        for d in self.docs:
            if _matches(d, query):
                if "$set" in update:
                    d.update(copy.deepcopy(update["$set"]))
                return _Result(1)
        if upsert:
            new_doc = copy.deepcopy(query)
            if "$set" in update:
                new_doc.update(copy.deepcopy(update["$set"]))
            self.docs.append(new_doc)
            return _Result(1)
        return _Result(0)

    async def update_many(self, query, update):
        n = 0
        for d in self.docs:
            if _matches(d, query):
                if "$set" in update:
                    d.update(copy.deepcopy(update["$set"]))
                n += 1
        return _Result(n)

    async def distinct(self, key, query=None):
        seen, out = set(), []
        for d in self.docs:
            if _matches(d, query or {}):
                val = d.get(key)
                if val is not None and val not in seen:
                    seen.add(val)
                    out.append(val)
        return out

    async def find_one_and_update(self, query, update, projection=None, return_document=None):
        for d in self.docs:
            if _matches(d, query):
                if "$set" in update:
                    d.update(copy.deepcopy(update["$set"]))
                return _apply_proj(d, projection)
        return None

    def aggregate(self, pipeline):
        return _Cursor([])


class _MemDB:
    def __init__(self):
        self._cols = {}

    def __getattr__(self, name):
        return self._cols.setdefault(name, _MemCollection())

    def __getitem__(self, name):
        return self._cols.setdefault(name, _MemCollection())


def _make_client():
    settings = load_settings({
        "MONGO_URL": "mongodb://localhost:27017",
        "DB_NAME": "msea_unit_test",
        "CORS_ORIGINS": "http://localhost:3000",
        "ADMIN_EMAIL": "admin@mahadbt.test",
    })
    app = create_app(settings)
    mem_db = _MemDB()
    client = TestClient(app)
    app.state.db = type("FakeDBWrap", (), {"db": mem_db, "ping": lambda self: {"ok": True}})()
    return client, mem_db


def test_student_suggestions_and_missing_income():
    client, db = _make_client()

    # Register student
    reg = client.post("/api/auth/register", json={"email": "student@test.in", "password": "password123", "preferred_language": "en"})
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['token']}"}

    # 1. With no active rule sets -> no_verified_schemes
    empty = client.get("/api/student/suggestions", headers=headers)
    assert empty.status_code == 200
    assert empty.json()["reason"] == "no_verified_schemes"
    assert empty.json()["eligible"] == []

    # Seed one scheme and one active approved rule on annual_family_income <= 250000
    db.scholarships.docs.append({
        "id": "sch-1", "name": "Post Matric Scholarship", "department": "Social Justice",
        "category": "SC", "details_url": "https://mahadbt2.maharashtra.gov.in/sch-1",
        "latest_content_version": 1, "data_provenance": "live",
    })
    db.eligibility_rules.docs.append({
        "id": "rule-1", "scheme_id": "sch-1", "rule_key": "income_cap", "version": 1,
        "rule_name": "Income limit", "status": "ACTIVE", "is_head": True,
        "condition": {"attribute": "annual_family_income", "operator": "lte", "value": 250000, "unit": "INR", "mandatory": True},
        "evidence": {"source_type": "details_page", "source_content_version": 1, "quotation": "Income <= 2.5L", "source_url": "https://mahadbt2.maharashtra.gov.in/sch-1"},
        "approval": {"approved_by": "admin-1", "approved_at": "2026-01-01T00:00:00Z"},
    })

    # 2. Profile missing income -> appears under need_more_info
    res_missing = client.put("/api/student/profile", headers=headers, json={"full_name": "Asha Patil", "category": "SC"})
    assert res_missing.status_code == 200
    elig = res_missing.json()["eligibility"]
    assert len(elig["need_more_info"]) == 1
    assert elig["need_more_info"][0]["scheme_id"] == "sch-1"

    # 3. Adding income <= 250000 moves it to eligible
    res_ok = client.put("/api/student/profile", headers=headers, json={"annual_family_income": 180000})
    assert res_ok.status_code == 200
    assert len(res_ok.json()["eligibility"]["eligible"]) == 1
    assert res_ok.json()["eligibility"]["eligible"][0]["scheme_id"] == "sch-1"

    # 4. Updating income > 250000 moves it to not_eligible
    res_no = client.put("/api/student/profile", headers=headers, json={"annual_family_income": 500000})
    assert res_no.status_code == 200
    assert len(res_no.json()["eligibility"]["not_eligible"]) == 1


def test_role_guards_and_quarantined_rule_cannot_be_approved():
    client, db = _make_client()

    stu = client.post("/api/auth/register", json={"email": "s2@test.in", "password": "password123", "preferred_language": "mr"})
    adm = client.post("/api/auth/register", json={"email": "admin@mahadbt.test", "password": "password123", "preferred_language": "en"})
    assert stu.status_code == 201 and adm.status_code == 201

    stu_h = {"Authorization": f"Bearer {stu.json()['token']}"}
    adm_h = {"Authorization": f"Bearer {adm.json()['token']}"}

    # Student blocked from admin routes; admin blocked from student routes
    assert client.get("/api/admin/stats", headers=stu_h).status_code == 403
    assert client.get("/api/student/suggestions", headers=adm_h).status_code == 403

    # Quarantined rule cannot be approved
    db.eligibility_rules.docs.append({
        "id": "rule-q", "scheme_id": "sch-1", "rule_key": "k1", "version": 1,
        "status": "QUARANTINED", "is_head": True,
        "condition": {"attribute": "annual_family_income", "operator": "lte", "value": 250000, "mandatory": True},
        "gates": [{"gate": 2, "result": "fail", "issues": ["quote_mismatch"]}],
    })
    approve_res = client.post("/api/admin/rules/rule-q/approve", headers=adm_h, json={"note": "Try approve"})
    assert approve_res.status_code in (400, 409, 422)


def test_extracted_rules_import_verify_activate_and_student_dashboard():
    client, db = _make_client()

    stu = client.post("/api/auth/register", json={"email": "stu_flow@test.in", "password": "password123", "preferred_language": "en"})
    adm = client.post("/api/auth/register", json={"email": "admin@mahadbt.test", "password": "password123", "preferred_language": "en"})
    assert stu.status_code == 201 and adm.status_code == 201
    stu_h = {"Authorization": f"Bearer {stu.json()['token']}"}
    adm_h = {"Authorization": f"Bearer {adm.json()['token']}"}

    # Seed scheme, extracted content, and an extracted AI draft in scholarship_rules
    db.scholarships.docs.append({
        "id": "sch-flow", "name": "Rajarshi Shahu Scholarship", "department": "Higher Education",
        "category": "EBC", "details_url": "https://mahadbt2.maharashtra.gov.in/sch-flow",
        "latest_content_version": 1, "data_provenance": "live",
    })
    quote = "Annual family income should not exceed Rs. 8,00,000."
    db.scheme_extracted_content.docs.append({
        "id": "cnt-1", "scheme_id": "sch-flow", "version": 1,
        "source_url": "https://mahadbt2.maharashtra.gov.in/sch-flow",
        "source_record_id": "rec-1",
        "sections": [{"heading": "Eligibility", "text": quote}],
        "full_text": quote,
    })
    db.scheme_source_records.docs.append({
        "id": "rec-1", "scheme_id": "sch-flow", "url": "https://mahadbt2.maharashtra.gov.in/sch-flow",
        "source_type": "details_page", "status": "success", "http_status": 200,
    })
    db.scholarship_rules.docs.append({
        "id": "draft-set-1", "scheme_id": "sch-flow", "version": 1, "status": "draft",
        "source_content_versions": [1],
        "conditions": [{
            "id": "draft-rule-1", "rule_name": "Income cap 8L",
            "description": "Family income limit", "student_attribute": "annual_family_income",
            "operator": "lte", "expected_value": 800000, "data_type": "number",
            "unit": "INR", "value_basis": "annual", "mandatory": "mandatory",
            "source_type": "details_page", "source_url": "https://mahadbt2.maharashtra.gov.in/sch-flow",
            "quotation": quote, "section_heading": "Eligibility",
            "verification_status": "verified", "issues": [],
        }],
    })

    # Before import: facets shows 1 unimported draft scheme
    facets = client.get("/api/admin/rules/facets", headers=adm_h)
    assert facets.status_code == 200
    assert facets.json()["unimported_draft_schemes"] == 1

    # Import all AI drafts -> appears in /api/admin/rules and passes gates
    imp = client.post("/api/admin/rules/import-all-drafts", headers=adm_h)
    assert imp.status_code == 200
    assert imp.json()["imported"] == 1
    assert imp.json()["schemes_processed"] == 1

    rules_res = client.get("/api/admin/rules", headers=adm_h)
    assert rules_res.status_code == 200
    assert rules_res.json()["total"] == 1
    rule = rules_res.json()["items"][0]
    assert rule["status"] == "VERIFIED"

    # Admin approves and activates the rule
    app_res = client.post(f"/api/admin/rules/{rule['id']}/approve", headers=adm_h, json={"note": "Verified against source"})
    assert app_res.status_code == 200
    assert app_res.json()["status"] == "ADMIN_APPROVED"

    act_res = client.post(f"/api/admin/rules/{rule['id']}/activate", headers=adm_h, json={})
    assert act_res.status_code == 200
    assert act_res.json()["status"] == "ACTIVE"

    # Student dashboard reflects the activated rule
    prof = client.put("/api/student/profile", headers=stu_h, json={"full_name": "Rohan", "annual_family_income": 500000})
    assert prof.status_code == 200
    eligible = prof.json()["eligibility"]["eligible"]
    assert len(eligible) == 1
    assert eligible[0]["scheme_id"] == "sch-flow"


def test_deterministic_extraction_and_profile_matching():
    import asyncio
    from config import load_settings
    from llm import LLMService
    from services.processing.content import process_details
    from services.processing.pipeline import ProcessingService
    from services.verification.service import RuleService

    client, db = _make_client()
    stu_ok = client.post("/api/auth/register", json={"email": "ok@test.in", "password": "password123", "preferred_language": "en"})
    stu_bad = client.post("/api/auth/register", json={"email": "bad@test.in", "password": "password123", "preferred_language": "en"})
    ok_h = {"Authorization": f"Bearer {stu_ok.json()['token']}"}
    bad_h = {"Authorization": f"Bearer {stu_bad.json()['token']}"}

    db.scholarships.docs.append({
        "id": "sch-det", "name": "Savitribai Phule Scholarship for VJNT and SBC Girl Students",
        "department": "OBC, VJNT & SBC Welfare Department", "category": "School Student",
        "details_url": "https://mahadbt2.maharashtra.gov.in/school-student",
        "latest_content_version": 1, "data_provenance": "live",
    })
    elig_text = "The applicant must be a girl student belonging to VJNT or SBC category. Applicant must be domiciled in Maharashtra. Annual family income should not exceed Rs. 2,00,000."
    content = {
        "id": "cnt-det", "scheme_id": "sch-det", "version": 1,
        "source_url": "https://mahadbt2.maharashtra.gov.in/school-student",
        "source_record_id": "rec-det",
        "sections": [{"heading": "Eligibility", "text": elig_text}],
        "full_text": elig_text,
    }
    db.scheme_extracted_content.docs.append(content)
    db.scheme_source_records.docs.append({
        "id": "rec-det", "scheme_id": "sch-det", "url": "https://mahadbt2.maharashtra.gov.in/school-student",
        "source_type": "details_page", "status": "success", "http_status": 200,
    })

    async def run_extract_and_activate():
        settings = load_settings({"MONGO_URL": "mongodb://localhost:27017", "DB_NAME": "t", "CORS_ORIGINS": "http://localhost:3000"})
        processed = process_details(content)
        await db.processed_content.update_one(
            {"scheme_id": "sch-det", "source_content_version": 1},
            {"$set": {**processed, "source_content_id": "cnt-det", "source_url": content["source_url"], "id": "pc-1"}},
            upsert=True,
        )
        proc = ProcessingService(db, settings, LLMService(settings))
        rid = await proc.start("sch-det", "rule_extraction", "auto")
        await proc.extract_rules(rid, "sch-det")
        svc = RuleService(db)
        actor = {"user_id": "auto_verified", "email": "system@mahadbt.local"}
        for r in list(db.eligibility_rules.docs):
            if r["status"] == "VERIFIED":
                await svc.approve(r["id"], actor, "Auto-approved")
                await svc.activate(r["id"], actor, "Auto-activated")

    asyncio.run(run_extract_and_activate())

    # Matching student profile -> ELIGIBLE
    res_ok = client.put("/api/student/profile", headers=ok_h, json={
        "full_name": "Priya", "gender": "female", "category": "SBC",
        "domicile_maharashtra": True, "annual_family_income": 150000,
    })
    assert res_ok.status_code == 200
    assert [s["scheme_id"] for s in res_ok.json()["eligibility"]["eligible"]] == ["sch-det"]

    # Non-matching student profile (male, OPEN, high income) -> NOT_ELIGIBLE
    res_bad = client.put("/api/student/profile", headers=bad_h, json={
        "full_name": "Rahul", "gender": "male", "category": "OPEN",
        "domicile_maharashtra": True, "annual_family_income": 500000,
    })
    assert res_bad.status_code == 200
    assert [s["scheme_id"] for s in res_bad.json()["eligibility"]["not_eligible"]] == ["sch-det"]
