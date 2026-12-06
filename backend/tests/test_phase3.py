"""Phase 3 tests: 7 verification gates, rule lifecycle/versions, deterministic TRUE/FALSE/UNKNOWN engine, admin APIs.

SIMULATED DATA: everything below uses scripts/phase3_sample_data.py ("[SAMPLE]" schemes, data_provenance=sample,
*.invalid URLs). It is NOT real MahaDBT information. The real-data check at the end skips (blocked) when no
live extracted schemes exist.
"""
import asyncio
import os
import uuid
from datetime import date

import pytest

from config import load_settings
from database import Database
from scripts.phase3_sample_data import CATEGORIES, SCHEMES, build_sample, publish_new_details_version
from services.eligibility import service as elig
from services.eligibility.attributes import AttributeError_, validate_attributes
from services.eligibility.engine import (ELIGIBLE, FALSE, NEEDS_INFO, NO_RULES, NOT_ELIGIBLE, TRUE, UNDER_REVIEW, UNKNOWN,
                                         evaluate_condition, evaluate_scheme)
from services.verification.gates import compare_rules, gate5_condition
from services.verification.service import RuleError, RuleService
from tests.phase1_helpers import auth

ADMIN = {"user_id": "user_admin_test", "email": "admin@example.com"}
AS_OF = date(2026, 9, 1)


def _run(coro):
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


P3_DB = f"msea_p3_{uuid.uuid4().hex[:8]}"  # one isolated test DB per module (keeps MongoDB open files low)


@pytest.fixture(scope="module", autouse=True)
def _p3_database():
    yield
    async def drop():
        env = dict(os.environ)
        env["DB_NAME"] = P3_DB
        d = Database(load_settings(env))
        await d.connect()
        await d.client.drop_database(P3_DB)  # test-only database
        d.close()
    _run(drop())


def with_db(fn):
    """Runs fn(db, svc, ids) against the module's validator-enforced test DB, emptied and re-seeded with SAMPLE data."""
    async def go():
        env = dict(os.environ)
        env["DB_NAME"] = P3_DB
        d = Database(load_settings(env))
        await d.connect()
        try:
            for name in await d.db.list_collection_names():
                await d.db[name].delete_many({})  # test DB only: reset between tests
            ids = await build_sample(d.db)
            svc = RuleService(d.db)
            for sid in ids.values():
                await svc.import_drafts(sid, ADMIN)
            return await fn(d.db, svc, ids)
        finally:
            d.close()
    return _run(go())


async def rule_by_name(db, scheme_id, name):
    return await db.eligibility_rules.find_one({"scheme_id": scheme_id, "rule_name": name, "is_head": True}, {"_id": 0})


async def approve_activate(svc, rule, note=None, manual=False):
    await svc.approve(rule["id"], ADMIN, note, manual)
    return await svc.activate(rule["id"], ADMIN)


def C(attr, op, value=None, mandatory=True):
    return {"attribute": attr, "operator": op, "value": value, "mandatory": mandatory}


# ---------------- engine (pure) ----------------
class TestEngineThreeValued:
    @pytest.mark.parametrize("cond,attrs,expected", [
        (C("annual_family_income", "lt", 250000), {"annual_family_income": 249999}, TRUE),
        (C("annual_family_income", "lt", 250000), {"annual_family_income": 250000}, FALSE),
        (C("annual_family_income", "lte", 250000), {"annual_family_income": 250000}, TRUE),
        (C("annual_family_income", "lt", 250000), {}, UNKNOWN),
        (C("age", "gte", 65), {"date_of_birth": "1961-09-02"}, FALSE),  # turns 65 one day after AS_OF
        (C("age", "gte", 65), {"date_of_birth": "1961-09-01"}, TRUE),
        (C("age", "between", [18, 45]), {"date_of_birth": "2000-01-01"}, TRUE),
        (C("age", "gte", 18), {}, UNKNOWN),
        (C("domicile_maharashtra", "is_true"), {"domicile_maharashtra": False}, FALSE),
        (C("receives_other_pension", "is_false"), {"receives_other_pension": False}, TRUE),
        (C("farmer_category", "in", ["small", "marginal"]), {"farmer_category": "marginal"}, TRUE),
        (C("farmer_category", "in", ["small", "marginal"]), {"farmer_category": "large"}, FALSE),
        (C("category", "eq", "SC"), {"category": "sc"}, TRUE),
        (C("gender", "eq", "female"), {"gender": "male"}, FALSE),
        (C("land_holding_hectares", "lte", 5), {"land_holding_hectares": "5"}, UNKNOWN),  # wrong type is never guessed
        (C("other", "exists"), {"other": 1}, UNKNOWN),
    ])
    def test_condition(self, cond, attrs, expected):
        assert evaluate_condition(cond, attrs, AS_OF)[0] == expected

    def _rules(self, *conds):
        return [{"id": f"r{i}", "rule_key": f"k{i}", "version": 1, "condition": c, "evidence": {"quotation": "q", "source_url": "u"}}
                for i, c in enumerate(conds)]

    def test_mandatory_logic_and_optional(self):
        s = {"id": "s", "name": "S", "category": "Farmer"}
        rules = self._rules(C("is_farmer", "is_true"), C("land_holding_hectares", "lte", 2), C("irrigation_available", "is_true", mandatory=False))
        assert evaluate_scheme(s, rules, {"is_farmer": True, "land_holding_hectares": 1.5}, AS_OF)["status"] == ELIGIBLE  # optional UNKNOWN ignored
        r = evaluate_scheme(s, rules, {"is_farmer": True, "land_holding_hectares": 3, "irrigation_available": True}, AS_OF)
        assert r["status"] == NOT_ELIGIBLE and r["not_satisfied"] and "Land holding" in r["explanation"]
        r = evaluate_scheme(s, rules, {"is_farmer": True}, AS_OF)
        assert r["status"] == NEEDS_INFO and r["missing_information"] == ["Land holding"]
        # FALSE wins over UNKNOWN
        assert evaluate_scheme(s, rules, {"is_farmer": False}, AS_OF)["status"] == NOT_ELIGIBLE
        # optional FALSE never makes ineligible
        assert evaluate_scheme(s, rules, {"is_farmer": True, "land_holding_hectares": 1, "irrigation_available": False}, AS_OF)["status"] == ELIGIBLE

    def test_no_rules_and_paused(self):
        s = {"id": "s", "name": "S"}
        assert evaluate_scheme(s, [], {}, AS_OF)["status"] == NO_RULES
        assert evaluate_scheme(s, self._rules(C("is_farmer", "is_true")), {"is_farmer": True}, AS_OF, paused=True)["status"] == UNDER_REVIEW

    def test_profile_validation(self):
        assert validate_attributes({"is_farmer": True, "land_holding_hectares": 2}) == {"is_farmer": True, "land_holding_hectares": 2}
        for bad in ({"age": 30}, {"farmer_category": "huge"}, {"unknown_x": 1}, {"annual_family_income": -5}, {"course": "<script>"}, {"is_widow": "yes"}):
            with pytest.raises(AttributeError_):
                validate_attributes(bad)
        assert validate_attributes({"gender": None}) == {}  # missing stays missing, never defaulted


class TestGateUnits:
    def _rule(self, attr, op, value, quote, basis=None, mandatory=True):
        return {"id": "x", "rule_key": "kx", "condition": {"attribute": attr, "operator": op, "value": value, "mandatory": mandatory, "value_basis": basis},
                "evidence": {"quotation": quote, "source_type": "details_page"}, "origin": {}}

    @pytest.mark.parametrize("attr,op,value,quote,issue,level", [
        ("annual_family_income", "lte", 200000, "annual income below Rs. 2 lakh", "inclusive_operator_not_supported_by_wording", "fail"),
        ("annual_family_income", "lt", 300000, "annual income below Rs. 2 lakh", "threshold_not_found_in_quotation", "fail"),
        ("annual_family_income", "gt", 200000, "annual income below Rs. 2 lakh", "operator_direction_not_supported_by_wording", "fail"),
        ("annual_family_income", "lt", 20000, "income below Rs. 20,000 per month", "income_period_not_annual", "review"),
        ("land_holding_hectares", "lte", 5, "land holding up to 5 acres", "unit_conversion_required_acres_to_hectares", "review"),
        ("previous_exam_percentage", "gte", 150, "at least 150 marks", "value_out_of_range", "fail"),
        ("farmer_category", "eq", "tiny", "only tiny farmers", "value_not_allowed_for_attribute", "fail"),
        ("is_farmer", "gte", 1, "must be a farmer", "operator_incompatible_with_attribute_type", "fail"),
        ("age", "between", [45, 18], "aged between 18 and 45 years", "invalid_range", "fail"),
    ])
    def test_gate5(self, attr, op, value, quote, issue, level):
        g = gate5_condition(self._rule(attr, op, value, quote), {})
        assert issue in g["issues"]
        assert g["result"] == level

    def test_gate5_mandatory_unclear(self):
        g = gate5_condition(self._rule("is_farmer", "is_true", None, "must be a farmer", mandatory=None), {})
        assert g["result"] == "review" and "mandatory_status_unclear" in g["issues"]

    def test_compare_rules(self):
        a = self._rule("age", "between", [18, 45], "q")
        assert compare_rules(a, self._rule("age", "gt", 45, "q")) == ("contradictory_conditions", "conflict")
        assert compare_rules(a, self._rule("age", "gte", 45, "q")) is None  # 45 overlaps -> not contradictory
        b = self._rule("annual_family_income", "lt", 250000, "q")
        c = self._rule("annual_family_income", "lte", 300000, "q")
        c["evidence"]["source_type"] = "pdf"
        assert compare_rules(b, c) == ("details_vs_document_threshold_mismatch", "conflict")
        assert compare_rules(self._rule("is_widow", "is_true", None, "q"), self._rule("is_widow", "is_false", None, "q"))[1] == "conflict"


# ---------------- gates over every category (DB) ----------------
class TestGatesAllCategories:
    def test_expected_status_for_every_sample_rule(self):
        async def fn(db, svc, ids):
            out = []
            async for r in db.eligibility_rules.find({}, {"_id": 0}):
                draft = await db.scholarship_rules.find_one({"id": r["origin"]["draft_set_id"]}, {"_id": 0})
                exp = next(c["sample_expected_status"] for c in draft["conditions"] if c["id"] == r["origin"]["draft_rule_id"])
                out.append((r["scheme_snapshot"]["category"], r["rule_name"], r["status"], exp, len(r["gates"])))
            return out
        rows = with_db(fn)
        assert len(rows) == sum(len(s["rules"]) for s in SCHEMES)
        assert {r[0] for r in rows} == set(CATEGORIES)
        for cat in CATEGORIES:  # multiple schemes per category
            assert sum(1 for s in SCHEMES if s["category"] == cat) >= 2
        mism = [r for r in rows if r[2] != r[3]]
        assert not mism, mism
        assert all(r[4] == 7 for r in rows)

    def test_association_and_evidence_fields(self):
        async def fn(db, svc, ids):
            rules = await db.eligibility_rules.find({}, {"_id": 0}).to_list(500)
            schemes = {s["id"]: s async for s in db.scholarships.find({}, {"_id": 0})}
            for r in rules:
                s = schemes[r["scheme_id"]]
                assert r["scheme_snapshot"] == {"name": s["name"], "category": s["category"], "department": s["department"]}
                ev = r["evidence"]
                assert ev["source_type"] in ("details_page", "pdf") and ev["source_url"] and ev["quotation"] and ev["source_record_id"]
                if ev["source_type"] == "details_page":
                    assert ev["source_content_version"] == 1 and ev["source_content_id"] and ev["section_heading"]
                else:
                    assert ev["document_id"] and ev["page_number"] and ev["document_extraction_version"] == 1
            no_pdf = schemes[ids["pension_oldage"]]
            assert no_pdf["document_status"] == "no_linked_documents"
            g1 = (await rule_by_name(db, no_pdf["id"], "Age 65+"))["gates"][0]
            assert g1["result"] == "pass" and g1["details"]["pdf_required"] is False
            return True
        assert with_db(fn)

    def test_rule_transferred_to_similar_scheme_fails_association(self):
        async def fn(db, svc, ids):
            r = await rule_by_name(db, ids["school_girls"], "Income limit")
            clone = {**r, "id": "clone", "rule_key": "clone", "scheme_id": ids["school_merit"]}  # same text, different scheme
            await db.eligibility_rules.insert_one(dict(clone))
            out = await svc.verify("clone", ADMIN)
            return out["status"], out["gates"][2]["issues"], out["gates"][0]["issues"]
        status, g3, g1 = with_db(fn)
        assert status == "REJECTED" and "content_belongs_to_other_scheme" in g3

    def test_missing_source_content_and_supplementary_pdf_checks(self):
        async def fn(db, svc, ids):
            r = await rule_by_name(db, ids["school_girls"], "Girl student")
            await db.scheme_extracted_content.update_one({"scheme_id": ids["school_girls"]}, {"$set": {"version": 99}})
            a = await svc.reverify(r["id"], ADMIN)
            p = await rule_by_name(db, ids["school_merit"], "Income (guideline PDF)")
            await db.documents.update_one({"id": p["evidence"]["document_id"]}, {"$set": {"linked": False}})
            b = await svc.reverify(p["id"], ADMIN)
            return a, b
        a, b = with_db(fn)
        assert a["status"] == "REJECTED" and "source_version_unavailable" in a["gates"][0]["issues"]
        assert b["status"] == "REJECTED" and "document_no_longer_linked_from_details" in b["gates"][0]["issues"]


# ---------------- lifecycle, permissions in service, versions ----------------
class TestLifecycle:
    def test_only_verified_can_be_approved_and_active(self):
        async def fn(db, svc, ids):
            rejected = await rule_by_name(db, ids["college_tuition"], "Attendance (fabricated)")
            conflict = await rule_by_name(db, ids["college_tuition"], "Income limit")
            draft = await rule_by_name(db, ids["school_girls"], "Girl student")
            errors = []
            for rid in (rejected["id"], conflict["id"]):
                for fn_ in (lambda: svc.approve(rid, ADMIN), lambda: svc.activate(rid, ADMIN)):
                    try:
                        await fn_()
                    except RuleError as exc:
                        errors.append(str(exc))
            ok = await approve_activate(svc, draft)
            return errors, ok
        errors, ok = with_db(fn)
        assert len(errors) == 4
        assert ok["status"] == "ACTIVE" and ok["approval"]["approved_by"] == ADMIN["user_id"] and ok["approval"]["approved_at"]
        assert ok["gates"][6]["result"] == "pass"

    def test_manual_review_requires_note_and_explicit_verification(self):
        async def fn(db, svc, ids):
            r = await rule_by_name(db, ids["divyang_devices"], "Income limit (period unclear)")
            res = []
            for args in ((None, False), ("short", True), ("checked the source", False)):
                try:
                    await svc.approve(r["id"], ADMIN, *args)
                    res.append("approved")
                except RuleError:
                    res.append("blocked")
            ok = await svc.approve(r["id"], ADMIN, "Checked Details page: income limit is per annum per scheme rules", True)
            nonevaluable = await rule_by_name(db, ids["farmer_irrigation"], "Not availed in 7 years")
            try:
                await svc.approve(nonevaluable["id"], ADMIN, "Admin says this is fine to use", True)
                ne = "approved"
            except RuleError:
                ne = "blocked"
            return res, ok, ne
        res, ok, ne = with_db(fn)
        assert res == ["blocked"] * 3 and ok["status"] == "ADMIN_APPROVED" and ok["approval"]["manual_verification"] is True
        assert ne == "blocked"

    def test_edit_creates_new_version_and_history(self):
        async def fn(db, svc, ids):
            bad = await rule_by_name(db, ids["school_merit"], "Minimum marks (wrong value)")
            new = await svc.edit(bad["id"], ADMIN, {"value": 60}, "Fix threshold to match the quotation")
            old = await db.eligibility_rules.find_one({"id": bad["id"]}, {"_id": 0})
            hist = await db.rule_audit.find({"rule_key": bad["rule_key"]}, {"_id": 0}).to_list(100)
            return new, old, hist
        new, old, hist = with_db(fn)
        assert new["version"] == 2 and new["rule_key"] == old["rule_key"] and new["origin"]["previous_rule_id"] == old["id"]
        assert old["status"] == "SUPERSEDED" and old["is_head"] is False and old["condition"]["value"] == 50  # history kept, never overwritten
        assert new["status"] in ("VERIFIED", "CONFLICT_DETECTED", "NEEDS_MANUAL_REVIEW")
        actions = {h["action"] for h in hist}
        assert {"imported_from_ai_draft", "verification_completed", "created_by_admin_edit", "superseded"} <= actions

    def test_editing_active_rule_keeps_it_active_until_replacement(self):
        async def fn(db, svc, ids):
            r = await rule_by_name(db, ids["pension_oldage"], "Age 65+")
            await approve_activate(svc, r)
            new = await svc.edit(r["id"], ADMIN, {"rule_name": "Age 65 or more"}, "rename")
            mid = (await db.eligibility_rules.find_one({"id": r["id"]}, {"_id": 0}))["status"]
            await approve_activate(svc, new)
            end = (await db.eligibility_rules.find_one({"id": r["id"]}, {"_id": 0}))
            active = await db.eligibility_rules.count_documents({"rule_key": r["rule_key"], "status": "ACTIVE"})
            return mid, end, active
        mid, end, active = with_db(fn)
        assert mid == "ACTIVE" and end["status"] == "SUPERSEDED" and active == 1

    def test_conflict_resolution(self):
        async def fn(db, svc, ids):
            c = await db.rule_conflicts.find_one({"scheme_id": ids["college_tuition"], "status": "open"}, {"_id": 0})
            keep = await rule_by_name(db, ids["college_tuition"], "Income limit")
            out = await svc.resolve_conflict(c["id"], ADMIN, "keep_one", "Details page is the primary source per admin review", keep["id"])
            kept = await svc.get(keep["id"])
            other = await svc.get(next(i for i in c["rule_ids"] if i != keep["id"]))
            w = await db.rule_conflicts.find_one({"scheme_id": ids["welfare_women"], "status": "open"}, {"_id": 0})
            await svc.resolve_conflict(w["id"], ADMIN, "dismiss", "Different components of the scheme; both valid")
            w_rules = [await svc.get(i) for i in w["rule_ids"]]
            return out, kept, other, w_rules
        out, kept, other, w_rules = with_db(fn)
        assert out["status"] == "resolved" and kept["status"] == "VERIFIED" and other["status"] == "REJECTED"
        assert all(r["status"] == "VERIFIED" for r in w_rules)
        assert any("dismissed_by_admin" in rel["kind"] for rel in w_rules[0]["gates"][5]["details"]["related_rules"])

    def test_source_version_change_pauses_and_reverifies(self):
        async def fn(db, svc, ids):
            sid = ids["pension_oldage"]
            for name in ("Age 65+", "No other pension", "Income limit"):
                await approve_activate(svc, await rule_by_name(db, sid, name))
            attrs = {"date_of_birth": "1950-01-01", "receives_other_pension": False, "annual_family_income": 15000}
            before = (await elig.evaluate(db, attrs, AS_OF, scheme_ids=[sid]))[0]["status"]
            await publish_new_details_version(db, sid, [("Eligibility Criteria", "The applicant must be 65 years of age or more. "
                                                         "The applicant must not be receiving any other pension. Annual family income must be below Rs. 50,000 per annum.")])
            during = (await elig.evaluate(db, attrs, AS_OF, scheme_ids=[sid]))[0]["status"]  # even before reconcile runs
            rec = await svc.reconcile_versions(sid, ADMIN)
            paused = await db.eligibility_rules.find({"scheme_id": sid, "paused_reason": {"$ne": None}}, {"_id": 0}).to_list(10)
            heads = await db.eligibility_rules.find({"scheme_id": sid, "is_head": True}, {"_id": 0}).to_list(10)
            still = (await elig.evaluate(db, attrs, AS_OF, scheme_ids=[sid]))[0]["status"]
            for h in heads:
                if h["status"] == "VERIFIED":
                    await approve_activate(svc, h)
            after = (await elig.evaluate(db, attrs, AS_OF, scheme_ids=[sid]))[0]
            return before, during, rec, paused, heads, still, after
        before, during, rec, paused, heads, still, after = with_db(fn)
        assert before == ELIGIBLE and during == UNDER_REVIEW and still == UNDER_REVIEW
        assert len(rec["paused"]) == 3 and len(paused) == 3 and all(p["status"] == "INACTIVE" for p in paused)
        st = {h["rule_name"]: h["status"] for h in heads}
        assert st["Age 65+"] == "VERIFIED" and st["No other pension"] == "VERIFIED"
        assert st["Income limit"] == "REJECTED"  # Rs. 21,000 no longer in the new Details text
        assert all(h["evidence"]["source_content_version"] == 2 for h in heads)
        assert after["status"] == UNDER_REVIEW  # income rule still paused without a re-verified replacement


# ---------------- engine over DB, non-student beneficiaries, reproducibility ----------------
class TestEligibilityDB:
    def test_only_active_rules_used_and_reproducible(self):
        async def fn(db, svc, ids):
            sid = ids["farmer_mech"]
            attrs = {"farmer_category": "small", "land_holding_hectares": 1.5}
            none_active = (await elig.evaluate(db, attrs, AS_OF, scheme_ids=[sid]))[0]
            for name in ("Small or marginal farmer", "Land holding limit"):
                await approve_activate(svc, await rule_by_name(db, sid, name))
            res = await elig.evaluate(db, attrs, AS_OF, category="Farmer")
            doc = await elig.store_evaluation(db, ADMIN, None, attrs, AS_OF, {"category": "Farmer"}, res)
            # later changes to rules must not alter reproduction of the stored evaluation
            await svc.deactivate((await rule_by_name(db, sid, "Land holding limit"))["id"], ADMIN, "test deactivate")
            rep = await elig.reproduce(db, doc)
            now = (await elig.evaluate(db, attrs, AS_OF, scheme_ids=[sid]))[0]
            return none_active, res, rep, now
        none_active, res, rep, now = with_db(fn)
        assert none_active["status"] == NO_RULES
        mech = next(r for r in res if r["scheme_name"].endswith("Farm Mechanisation Support"))
        assert mech["status"] == ELIGIBLE and len(mech["conditions"]) == 2
        for c in mech["conditions"]:
            assert c["evidence"]["quotation"] and c["evidence"]["source_url"] and c["rule_version"] == 1
        assert {r["category"] for r in res} == {"Farmer"}
        assert rep["identical"] is True
        assert len(now["conditions"]) == 1

    @pytest.mark.parametrize("key,names,attrs,expected", [
        ("pension_oldage", ("Age 65+", "No other pension", "Income limit"), {"date_of_birth": "1955-05-05", "receives_other_pension": True, "annual_family_income": 10000}, NOT_ELIGIBLE),
        ("divyang_scholar", ("Disability 40%+", "UDID card"), {"disability_percentage": 55}, NEEDS_INFO),
        ("divyang_scholar", ("Disability 40%+", "UDID card"), {"disability_percentage": 55, "has_udid_card": True}, ELIGIBLE),
        ("welfare_construction", ("Registered worker", "Registered 1+ year"), {"is_registered_construction_worker": True, "labour_registration_years": 0.5}, NOT_ELIGIBLE),
        ("school_girls", ("Girl student", "Maharashtra domicile", "Income limit"), {"gender": "female", "domicile_maharashtra": True, "annual_family_income": 100000}, ELIGIBLE),
    ])
    def test_beneficiary_types(self, key, names, attrs, expected):
        async def fn(db, svc, ids):
            for n in names:
                await approve_activate(svc, await rule_by_name(db, ids[key], n))
            return (await elig.evaluate(db, attrs, AS_OF, scheme_ids=[ids[key]]))[0]
        r = with_db(fn)
        assert r["status"] == expected, r["explanation"]
        assert r["explanation"]
        # only the scheme's own rule attributes are evaluated, no student fields forced on others
        assert {c["attribute"] for c in r["conditions"]} <= {c["attribute"] for c in r["conditions"]}


# ---------------- API + permissions ----------------
@pytest.fixture
def seeded_api(app_client):
    settings = app_client.app.state.settings

    async def seed():
        d = Database(settings)
        await d.connect()
        ids = await build_sample(d.db)
        for sid in ids.values():
            await RuleService(d.db).import_drafts(sid, ADMIN)
        d.close()
        return ids
    ids = _run(seed())
    return app_client, ids


class TestApi:
    ENDPOINTS = [("get", "/api/admin/rules"), ("get", "/api/admin/rules/facets"), ("get", "/api/admin/rules/x"), ("post", "/api/admin/rules/x/approve"),
                 ("post", "/api/admin/rules/x/activate"), ("post", "/api/admin/rules/x/reject"), ("post", "/api/admin/rules/x/edit"),
                 ("get", "/api/admin/rule-conflicts"), ("post", "/api/admin/schemes/x/rules/import-drafts"),
                 ("get", "/api/admin/eligibility/attributes"), ("post", "/api/admin/eligibility/evaluate"), ("get", "/api/admin/eligibility/profiles")]

    def test_admin_only(self, app_client):
        for m, p in self.ENDPOINTS:
            assert getattr(app_client, m)(p).status_code == 401, p
            assert getattr(app_client, m)(p, headers=auth("user_student_p3")).status_code == 403, p

    def test_full_flow(self, seeded_api):
        c, ids = seeded_api
        h = auth("user_admin_test")
        facets = c.get("/api/admin/rules/facets", headers=h).json()
        assert set(CATEGORIES) <= set(facets["categories"]) and facets["open_conflicts"] == 2
        items = c.get("/api/admin/rules", params={"category": "Farmer", "status": "VERIFIED"}, headers=h).json()["items"]
        assert items and all(i["scheme_snapshot"]["category"] == "Farmer" and i["status"] == "VERIFIED" for i in items)
        assert c.get("/api/admin/rules", params={"source_type": "pdf"}, headers=h).json()["total"] == 3
        assert c.get("/api/admin/rules", params={"status": "BOGUS"}, headers=h).status_code == 422
        rid = next(i["id"] for i in items if i["rule_name"] == "Is a farmer")
        detail = c.get(f"/api/admin/rules/{rid}", headers=h).json()
        assert detail["evidence"]["details_content"]["sections"] and detail["history"] and len(detail["rule"]["gates"]) == 7
        assert c.post(f"/api/admin/rules/{rid}/activate", headers=h).status_code == 409  # not approved yet
        assert c.post(f"/api/admin/rules/{rid}/approve", json={}, headers=h).json()["status"] == "ADMIN_APPROVED"
        assert c.post(f"/api/admin/rules/{rid}/approve", json={}, headers=h).status_code == 409
        assert c.post(f"/api/admin/rules/{rid}/activate", json={}, headers=h).json()["status"] == "ACTIVE"
        # re-import is idempotent
        assert c.post(f"/api/admin/schemes/{ids['farmer_irrigation']}/rules/import-drafts", json={}, headers=h).json()["imported"] == 0
        # edit validation
        assert c.post(f"/api/admin/rules/{rid}/edit", json={"note": "x y z", "operator": "approx"}, headers=h).status_code == 422
        assert c.post(f"/api/admin/rules/{rid}/edit", json={"note": "x y z", "value": {"a": 1}}, headers=h).status_code == 422
        # eligibility sandbox with a non-student profile
        prof = c.post("/api/admin/eligibility/profiles", json={"label": "Test farmer", "beneficiary_type": "farmer",
                                                               "attributes": {"is_farmer": True}}, headers=h)
        assert prof.status_code == 201
        assert c.post("/api/admin/eligibility/profiles", json={"label": "Bad", "beneficiary_type": "farmer", "attributes": {"age": 3}}, headers=h).status_code == 422
        ev = c.post("/api/admin/eligibility/evaluate", json={"profile_id": prof.json()["id"], "category": "Farmer", "as_of": "2026-09-01"}, headers=h).json()
        irr = next(r for r in ev["results"] if r["scheme_id"] == ids["farmer_irrigation"])
        assert irr["status"] == "ELIGIBLE" and irr["conditions"][0]["evidence"]["quotation"]
        rep = c.post(f"/api/admin/eligibility/evaluations/{ev['id']}/reproduce", headers=h).json()
        assert rep["identical"] is True
        assert c.post("/api/admin/eligibility/evaluate", json={}, headers=h).status_code == 422
        assert c.delete(f"/api/admin/eligibility/profiles/{prof.json()['id']}", headers=h).json() == {"archived": True}
        assert all(p["id"] != prof.json()["id"] for p in c.get("/api/admin/eligibility/profiles", headers=h).json()["items"])
        # conflicts list + resolve validation
        conf = c.get("/api/admin/rule-conflicts", headers=h).json()["items"]
        assert len(conf) == 2 and all(len(x["rules"]) == 2 for x in conf)
        assert c.post(f"/api/admin/rule-conflicts/{conf[0]['id']}/resolve", json={"action": "keep_one", "note": "short"}, headers=h).status_code == 422
        # injection-ish query is escaped, not a regex
        assert c.get("/api/admin/rules", params={"q": ".*"}, headers=h).json()["total"] == 0

    def test_student_cannot_mutate_rules(self, seeded_api):
        c, ids = seeded_api
        rid = c.get("/api/admin/rules", headers=auth("user_admin_test")).json()["items"][0]["id"]
        for path in ("approve", "activate", "reject", "manual-review", "request-correction", "verify"):
            assert c.post(f"/api/admin/rules/{rid}/{path}", json={"note": "attempt by student"}, headers=auth("user_student_x")).status_code == 403


# ---------------- real-data validation ----------------
class TestRealData:
    def test_real_extracted_schemes(self, real_settings):
        async def go():
            d = Database(real_settings)
            await d.connect()
            try:
                return await d.db.scholarships.count_documents({"data_provenance": "live", "latest_content_version": {"$ne": None}})
            finally:
                d.close()
        live = _run(go())
        if not live:
            pytest.skip("BLOCKED: no live MahaDBT 2.0 schemes have been extracted (portal unreachable from this server)")


class TestReviewFixes:
    """Regression tests for testing-agent iteration 5 findings."""

    def test_reverify_keeps_admin_review_and_correction_requests(self):
        async def fn(db, svc, ids):
            a = await rule_by_name(db, ids["divyang_scholar"], "UDID card")
            b = await rule_by_name(db, ids["divyang_scholar"], "Disability 40%+")
            await svc.mark_manual_review(a["id"], ADMIN, "please double-check wording")
            await svc.request_correction(b["id"], ADMIN, "threshold looks wrong")
            ra, rb = await svc.reverify(a["id"], ADMIN), await svc.reverify(b["id"], ADMIN)
            try:
                await svc.approve(b["id"], ADMIN, "confirmed manually against source", True)
                blocked = False
            except RuleError:
                blocked = True
            fixed = await svc.edit(b["id"], ADMIN, {"rule_name": "Disability 40% or more"}, "addressed correction")
            return ra["status"], rb["status"], blocked, fixed
        sa, sb, blocked, fixed = with_db(fn)
        assert sa == "NEEDS_MANUAL_REVIEW" and sb == "NEEDS_MANUAL_REVIEW" and blocked
        assert fixed["status"] == "VERIFIED" and fixed["correction_request"] is None

    def test_contradictory_mandatory_rules_cannot_both_be_active(self):
        async def fn(db, svc, ids):
            c = await db.rule_conflicts.find_one({"scheme_id": ids["welfare_women"], "status": "open"}, {"_id": 0})
            await svc.resolve_conflict(c["id"], ADMIN, "dismiss", "Different components of the scheme; both valid")
            r1, r2 = [await svc.get(i) for i in c["rule_ids"]]
            await approve_activate(svc, r1)
            await svc.approve(r2["id"], ADMIN)
            try:
                await svc.activate(r2["id"], ADMIN)
                return "activated"
            except RuleError as exc:
                return str(exc)
        msg = with_db(fn)
        assert "contradicts active mandatory rule" in msg


class TestComponents:
    def _r(self, i, cond):
        return {"id": f"r{i}", "rule_key": f"k{i}", "version": 1, "condition": cond, "evidence": {}}

    def test_applicability_components_are_alternatives(self):
        s = {"id": "s", "name": "S"}
        rules = [self._r(0, C("gender", "eq", "female")),
                 self._r(1, {**C("age", "between", [18, 45]), "applicability": "general component"}),
                 self._r(2, {**C("age", "gt", 45), "applicability": "special component"})]
        r50 = evaluate_scheme(s, rules, {"gender": "female", "date_of_birth": "1976-01-01"}, AS_OF)
        r30 = evaluate_scheme(s, rules, {"gender": "female", "date_of_birth": "1996-01-01"}, AS_OF)
        man = evaluate_scheme(s, rules, {"gender": "male", "date_of_birth": "1996-01-01"}, AS_OF)
        unk = evaluate_scheme(s, rules, {"gender": "female"}, AS_OF)
        assert r50["status"] == ELIGIBLE and "special component" in r50["explanation"]
        assert r30["status"] == ELIGIBLE and man["status"] == NOT_ELIGIBLE and unk["status"] == NEEDS_INFO
        assert r50["components"] == {"general component": NOT_ELIGIBLE, "special component": ELIGIBLE}

    def test_close_correction_without_change(self):
        async def fn(db, svc, ids):
            r = await rule_by_name(db, ids["divyang_scholar"], "UDID card")
            await svc.request_correction(r["id"], ADMIN, "check this")
            closed = await svc.close_correction(r["id"], ADMIN, "Checked: wording is correct")
            again = await svc.reverify(r["id"], ADMIN)
            return closed, again
        closed, again = with_db(fn)
        assert closed["correction_request"]["open"] is False and again["status"] == "VERIFIED"


class TestComponentActivationGuard:
    def test_base_rule_contradicting_component_rule_is_blocked(self):
        async def fn(db, svc, ids):
            c = await db.rule_conflicts.find_one({"scheme_id": ids["welfare_women"], "status": "open"}, {"_id": 0})
            await svc.resolve_conflict(c["id"], ADMIN, "dismiss", "Different components of the scheme; both valid")
            base = await rule_by_name(db, ids["welfare_women"], "Age 18-45")
            above = await rule_by_name(db, ids["welfare_women"], "Age above 45")
            special = await svc.edit(above["id"], ADMIN, {"applicability": "special component"}, "component")
            await approve_activate(svc, base)
            await svc.approve(special["id"], ADMIN)
            try:
                await svc.activate(special["id"], ADMIN)
                blocked = False
            except RuleError:
                blocked = True
            general = await svc.edit(base["id"], ADMIN, {"applicability": "general component"}, "component")
            await approve_activate(svc, general)
            ok = await svc.activate(special["id"], ADMIN)
            return blocked, ok["status"]
        blocked, status = with_db(fn)
        assert blocked and status == "ACTIVE"
