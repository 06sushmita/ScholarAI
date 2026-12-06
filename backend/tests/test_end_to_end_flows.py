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


def _sign_in(client, db, email, role, lang="en"):
    """Stand-in for a verified Clerk session: the bearer value is the user id."""
    from fastapi import HTTPException, Request
    from clerk_auth import require_user

    def fake_user(request: Request):
        auth = request.headers.get("authorization", "")
        if not auth.lower().startswith("bearer "):
            raise HTTPException(status_code=401, detail="Not signed in")
        return {"user_id": auth[7:], "session_id": None, "claims": {}}

    client.app.dependency_overrides[require_user] = fake_user
    user_id = f"user_{email}"
    db.users.docs.append({"user_id": user_id, "email": email, "role": role, "preferred_language": lang,
                          "env": "test", "created_at": "2026-01-01T00:00:00+00:00", "updated_at": "2026-01-01T00:00:00+00:00"})
    return {"Authorization": f"Bearer {user_id}"}


def test_student_suggestions_and_missing_income():
    client, db = _make_client()

    # Register student
    headers = _sign_in(client, db, "student@test.in", "student")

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

    stu_h = _sign_in(client, db, "s2@test.in", "student", "mr")
    adm_h = _sign_in(client, db, "admin@mahadbt.test", "admin")
    assert client.post("/api/auth/register", json={"email": "x@test.in", "password": "password123"}).status_code in (404, 405)
    assert client.post("/api/auth/login", json={"email": "x@test.in", "password": "password123"}).status_code in (404, 405)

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
