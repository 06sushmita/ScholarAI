"""SAMPLE DEVELOPMENT DATA for Phase 3 (clearly labelled, never real MahaDBT information).

data_provenance = "sample", and URLs use the reserved ".invalid" domain,
so nothing here can be mistaken for live portal data. Several rules are deliberately flawed to exercise the gates.

Usage: cd /app/backend && python -m scripts.phase3_sample_data      (idempotent seed into DB_NAME)
"""
import asyncio
import os

from utils.common import new_id, now_iso, sha256

SAMPLE_BASE = "https://demo.invalid/mahadbt"
CATEGORIES = ["School Student", "College Student", "Farmer", "Pensioner / Special Assistance", "Divyang",
              "Women Empowerment, Labour and Other Welfare"]
ELIG = "Eligibility Criteria"


def R(name, attr, op, value, quote, section=ELIG, mandatory="mandatory", page=None, unit=None, basis=None, expect="VERIFIED", note=None):
    return {"name": name, "attr": attr, "op": op, "value": value, "quote": quote, "section": section, "mandatory": mandatory,
            "page": page, "unit": unit, "basis": basis, "expect": expect, "note": note}


SCHEMES = [
    {"key": "school_girls", "category": CATEGORIES[0], "name": "Pre-Matric Scholarship for Girls", "dept": "School Education Department",
     "sections": [(ELIG, "The applicant must be a girl student studying in Class 5 to Class 10 in a recognised school. The applicant must be domiciled in Maharashtra. "
                         "Annual family income should not exceed Rs. 1,00,000 per annum."), ("Benefits", "Rs. 500 per month for 10 months.")],
     "pdf": None,
     "rules": [R("Girl student", "gender", "eq", "female", "The applicant must be a girl student studying in Class 5 to Class 10"),
               R("Maharashtra domicile", "domicile_maharashtra", "is_true", None, "The applicant must be domiciled in Maharashtra."),
               R("Income limit", "annual_family_income", "lte", 100000, "Annual family income should not exceed Rs. 1,00,000 per annum.", unit="INR", basis="annual")]},
    {"key": "school_merit", "category": CATEGORIES[0], "name": "Merit Scholarship for Secondary Students", "dept": "School Education Department",
     "sections": [(ELIG, "The student must have secured at least 60% marks in the previous annual examination. The student must belong to the Scheduled Caste category.")],
     "pdf": ["Guideline document for testing.", "Annual income of parents must be below Rs. 2.5 lakh per annum."],
     "rules": [R("Minimum marks", "previous_exam_percentage", "gte", 60, "The student must have secured at least 60% marks in the previous annual examination."),
               R("Scheduled Caste", "category", "eq", "SC", "The student must belong to the Scheduled Caste category."),
               R("Income (guideline PDF)", "annual_family_income", "lt", 250000, "Annual income of parents must be below Rs. 2.5 lakh per annum.", page=2),
               R("Minimum marks (wrong value)", "previous_exam_percentage", "gte", 50, "The student must have secured at least 60% marks in the previous annual examination.",
                 expect="REJECTED", note="incorrect numerical value")]},
    {"key": "college_tuition", "category": CATEGORIES[1], "name": "Post-Matric Tuition Fee Scholarship", "dept": "Social Justice Department",
     "sections": [(ELIG, "Annual family income must be below Rs. 2,50,000 per annum. The applicant must be admitted through the CAP process.")],
     "pdf": ["Tuition fee guideline for automated tests only.", "The annual family income limit is up to Rs. 3,00,000 per annum."],
     "rules": [R("Income limit", "annual_family_income", "lt", 250000, "Annual family income must be below Rs. 2,50,000 per annum.", expect="CONFLICT_DETECTED",
                 note="conflicts with the guideline PDF"),
               R("CAP admission", "admission_type", "eq", "cap", "The applicant must be admitted through the CAP process."),
               R("Income limit (wrong operator)", "annual_family_income", "gt", 250000, "Annual family income must be below Rs. 2,50,000 per annum.",
                 expect="REJECTED", note="incorrect comparison operator"),
               R("Attendance (fabricated)", "attendance_percentage", "gte", 75, "Applicants must have at least 75% attendance in the previous year.",
                 expect="REJECTED", note="quotation not in source"),
               R("Income limit (guideline PDF)", "annual_family_income", "lte", 300000, "The annual family income limit is up to Rs. 3,00,000 per annum.", page=2,
                 expect="CONFLICT_DETECTED", note="Details vs PDF conflict")]},
    {"key": "college_hostel", "category": CATEGORIES[1], "name": "Hostel Maintenance Allowance", "dept": "Social Justice Department",
     "sections": [(ELIG, "The student must reside in a government recognised hostel. The applicant must be domiciled in Maharashtra.")],
     "pdf": None,
     "rules": [R("Hostel resident", "hostel_resident", "is_true", None, "The student must reside in a government recognised hostel."),
               R("Maharashtra domicile", "domicile_maharashtra", "is_true", None, "The applicant must be domiciled in Maharashtra."),
               R("CAP admission (other scheme)", "admission_type", "eq", "cap", "The applicant must be admitted through the CAP process.",
                 expect="REJECTED", note="quotation belongs to a different scheme")]},
    {"key": "farmer_irrigation", "category": CATEGORIES[2], "name": "Micro Irrigation Subsidy", "dept": "Agriculture Department",
     "sections": [(ELIG, "The applicant must be a farmer holding a 7/12 land record in his own name. Land holding should be at most 5 hectares. "
                         "The applicant must not have availed this subsidy in the last 7 years.")],
     "pdf": None,
     "rules": [R("Is a farmer", "is_farmer", "is_true", None, "The applicant must be a farmer holding a 7/12 land record in his own name."),
               R("Has 7/12 record", "has_7_12_extract", "is_true", None, "The applicant must be a farmer holding a 7/12 land record in his own name."),
               R("Land holding limit", "land_holding_hectares", "lte", 5, "Land holding should be at most 5 hectares.", unit="hectares"),
               R("Not availed in 7 years", "other", "exists", None, "The applicant must not have availed this subsidy in the last 7 years.",
                 expect="NEEDS_MANUAL_REVIEW", note="not deterministically evaluable")]},
    {"key": "farmer_mech", "category": CATEGORIES[2], "name": "Farm Mechanisation Support", "dept": "Agriculture Department",
     "sections": [(ELIG, "Only small and marginal farmers are eligible."), ("Land holding", "Land holding: up to 2 hectares of cultivable land.")],
     "pdf": None,
     "rules": [R("Small or marginal farmer", "farmer_category", "in", ["small", "marginal"], "Only small and marginal farmers are eligible."),
               R("Land holding limit", "land_holding_hectares", "lte", 2, "Land holding: up to 2 hectares of cultivable land.", section="Land holding", unit="hectares"),
               R("Land holding (wrong section)", "land_holding_hectares", "lte", 2, "Land holding: up to 2 hectares of cultivable land.", section=ELIG,
                 expect="REJECTED", note="incorrect section reference")]},
    {"key": "pension_oldage", "category": CATEGORIES[3], "name": "Old Age Special Assistance Pension", "dept": "Special Assistance Department",
     "sections": [(ELIG, "The applicant must be 65 years of age or more. The applicant must not be receiving any other pension. "
                         "Annual family income must be below Rs. 21,000 per annum.")],
     "pdf": None,
     "rules": [R("Age 65+", "age", "gte", 65, "The applicant must be 65 years of age or more.", unit="years"),
               R("No other pension", "receives_other_pension", "is_false", None, "The applicant must not be receiving any other pension."),
               R("Income limit", "annual_family_income", "lt", 21000, "Annual family income must be below Rs. 21,000 per annum.", unit="INR", basis="annual")]},
    {"key": "pension_widow", "category": CATEGORIES[3], "name": "Widow Pension Support", "dept": "Special Assistance Department",
     "sections": [(ELIG, "The applicant must be a widow. Age must be at least 18 years.")],
     "pdf": ["Widow pension guideline cover page.", "The applicant must be a widow residing in Maharashtra."],
     "rules": [R("Widow", "is_widow", "is_true", None, "The applicant must be a widow. Age must be at least 18 years."),
               R("Adult", "age", "gte", 18, "Age must be at least 18 years.", unit="years"),
               R("Widow (PDF, wrong page)", "is_widow", "is_true", None, "The applicant must be a widow residing in Maharashtra.", page=1,
                 expect="REJECTED", note="incorrect PDF page number")]},
    {"key": "divyang_scholar", "category": CATEGORIES[4], "name": "Divyang Scholarship Assistance", "dept": "Divyang Welfare Department",
     "sections": [(ELIG, "The applicant must have a disability of at least 40% certified by a competent authority. The applicant must hold a UDID card.")],
     "pdf": None,
     "rules": [R("Disability 40%+", "disability_percentage", "gte", 40, "The applicant must have a disability of at least 40% certified by a competent authority.", unit="percent"),
               R("UDID card", "has_udid_card", "is_true", None, "The applicant must hold a UDID card.")]},
    {"key": "divyang_devices", "category": CATEGORIES[4], "name": "Assistive Devices Grant", "dept": "Divyang Welfare Department",
     "sections": [(ELIG, "The applicant must have a disability of 40% or more. Family income should be up to Rs. 1.5 lakh.")],
     "pdf": None,
     "rules": [R("Disability 40%+", "disability_percentage", "gte", 40, "The applicant must have a disability of 40% or more.", unit="percent"),
               R("Income limit (period unclear)", "annual_family_income", "lte", 150000, "Family income should be up to Rs. 1.5 lakh.",
                 expect="NEEDS_MANUAL_REVIEW", note="income period not stated as annual")]},
    {"key": "welfare_construction", "category": CATEGORIES[5], "name": "Construction Worker Education Assistance", "dept": "Labour Department",
     "sections": [(ELIG, "The applicant must be a registered construction worker. Registration must be at least 1 year old.")],
     "pdf": None,
     "rules": [R("Registered worker", "is_registered_construction_worker", "is_true", None, "The applicant must be a registered construction worker."),
               R("Registered 1+ year", "labour_registration_years", "gte", 1, "Registration must be at least 1 year old.", unit="years")]},
    {"key": "welfare_women", "category": CATEGORIES[5], "name": "Single Women Self-Employment Support", "dept": "Women and Child Development Department",
     "sections": [(ELIG, "The applicant must be a woman aged between 18 and 45 years. Applicants above 45 years of age are eligible for the special component.")],
     "pdf": None,
     "rules": [R("Woman", "gender", "eq", "female", "The applicant must be a woman aged between 18 and 45 years."),
               R("Age 18-45", "age", "between", [18, 45], "The applicant must be a woman aged between 18 and 45 years.", unit="years", expect="CONFLICT_DETECTED"),
               R("Age above 45", "age", "gt", 45, "Applicants above 45 years of age are eligible for the special component.", unit="years",
                 expect="CONFLICT_DETECTED", note="contradicts the 18-45 rule")]},
]


def _pdf_url(key):
    return f"{SAMPLE_BASE}/{key}/guidelines.pdf"


async def build_sample(db, only=None) -> dict:
    """Inserts the SAMPLE schemes (Details content, source records, linked PDFs, AI draft sets). Returns {key: scheme_id}."""
    now, ids = now_iso(), {}
    for spec in SCHEMES:
        if only and spec["key"] not in only:
            continue
        existing = await db.scholarships.find_one({"dedupe_key": sha256(f"sample|{spec['key']}")}, {"_id": 0, "id": 1})
        if existing:
            ids[spec["key"]] = existing["id"]
            continue
        sid, rec_id, content_id = new_id(), new_id(), new_id()
        url = f"{SAMPLE_BASE}/{spec['key']}/details"
        sections = [{"heading": h, "text": t} for h, t in spec["sections"]]
        full = "\n".join(f"{h}\n{t}" for h, t in spec["sections"])
        await db.scholarships.insert_one({
            "id": sid, "dedupe_key": sha256(f"sample|{spec['key']}"), "name": spec["name"], "department": spec["dept"], "category": spec["category"],
            "details_url": url, "listing_url": f"{SAMPLE_BASE}/listing", "source_portal": "mahadbt2", "data_provenance": "sample",
            "extraction_status": "extracted", "failure_reason": None, "retryable": None, "attempt_count": 1, "latest_content_version": 1,
            "last_successful_extraction_at": now, "last_attempt_at": now, "review_status": "none",
            "document_status": "documents_linked" if spec["pdf"] else "no_linked_documents", "linked_document_count": 1 if spec["pdf"] else 0,
            "created_at": now, "updated_at": now})
        await db.scheme_source_records.insert_one({"id": rec_id, "scheme_id": sid, "run_id": "sample", "source_type": "details_page", "url": url,
                                                   "final_url": url, "http_status": 200, "content_type": "text/html", "status": "success",
                                                   "content_hash": sha256(full), "retrieved_at": now})
        await db.scheme_extracted_content.insert_one({"id": content_id, "scheme_id": sid, "source_record_id": rec_id, "version": 1,
                                                      "content_hash": sha256(full), "source_url": url, "title": spec["name"], "sections": sections,
                                                      "fields": {}, "full_text": full, "status": "extracted", "extracted_at": now})
        doc_id = None
        if spec["pdf"]:
            doc_id = new_id()
            await db.documents.insert_one({"id": doc_id, "scheme_id": sid, "source_record_id": rec_id, "url": _pdf_url(spec["key"]),
                                           "title": "Scheme guidelines", "document_type": "pdf", "retrieval_status": "downloaded",
                                           "downloaded_at": now, "discovered_at": now, "linked": True, "processing_status": "processed",
                                           "latest_extraction_version": 1, "content_hash": sha256("|".join(spec["pdf"])), "page_count": len(spec["pdf"])})
            await db.document_pages.insert_many([{"id": new_id(), "document_id": doc_id, "scheme_id": sid, "page_number": i + 1, "extraction_version": 1,
                                                  "text": t, "char_count": len(t), "has_text": True, "extracted_at": now} for i, t in enumerate(spec["pdf"])])
        conditions = []
        for r in spec["rules"]:
            pdf = r["page"] is not None
            conditions.append({"id": new_id(), "rule_name": r["name"], "description": r["name"], "student_attribute": r["attr"],
                               "operator": r["op"], "expected_value": r["value"], "data_type": None, "mandatory": r["mandatory"], "applicability": None,
                               "quotation": r["quote"], "source_type": "pdf" if pdf else "details_page",
                               "source_url": _pdf_url(spec["key"]) if pdf else url, "page_number": r["page"],
                               "section_heading": "Scheme guidelines" if pdf else r["section"], "candidate_id": None, "unit": r["unit"],
                               "value_basis": r["basis"], "issues": [], "verification_status": "verified", "sample_expected_status": r["expect"]})
        await db.scholarship_rules.insert_one({"id": new_id(), "scheme_id": sid, "version": 1, "status": "draft", "conditions": conditions,
                                               "extraction_run_id": "sample", "source_content_id": None, "source_content_versions": [1],
                                               "source_segments": [], "unmapped_count": 0, "approved_by": None, "approved_at": None,
                                               "created_at": now, "updated_at": now, "data_provenance": "sample"})
        ids[spec["key"]] = sid
    return ids


async def publish_new_details_version(db, scheme_id, sections) -> int:
    """Simulates a changed Details page: stores a new content version + source record and marks it current."""
    latest = await db.scheme_extracted_content.find_one({"scheme_id": scheme_id}, {"_id": 0, "version": 1, "source_url": 1}, sort=[("version", -1)])
    version, now, rec_id = latest["version"] + 1, now_iso(), new_id()
    full = "\n".join(f"{h}\n{t}" for h, t in sections)
    await db.scheme_source_records.insert_one({"id": rec_id, "scheme_id": scheme_id, "run_id": "sample", "source_type": "details_page",
                                               "url": latest["source_url"], "final_url": latest["source_url"], "http_status": 200,
                                               "status": "success", "content_hash": sha256(full), "retrieved_at": now})
    scheme = await db.scholarships.find_one({"id": scheme_id}, {"_id": 0, "name": 1})
    await db.scheme_extracted_content.insert_one({"id": new_id(), "scheme_id": scheme_id, "source_record_id": rec_id, "version": version,
                                                  "content_hash": sha256(full), "source_url": latest["source_url"], "title": scheme["name"],
                                                  "sections": [{"heading": h, "text": t} for h, t in sections], "fields": {}, "full_text": full,
                                                  "status": "extracted", "extracted_at": now})
    await db.scholarships.update_one({"id": scheme_id}, {"$set": {"latest_content_version": version, "updated_at": now}})
    return version


async def activate_demo_rules(db, svc, ids) -> dict:
    """Demo only: approve and switch on every rule that passed all checks, so students see real outcomes."""
    from services.verification.service import RuleError
    actor = {"user_id": "system:demo-seed"}
    done, skipped = 0, []
    for rule in await db.eligibility_rules.find({"scheme_id": {"$in": list(ids.values())}, "is_head": True,
                                                  "status": {"$in": ["VERIFIED", "ADMIN_APPROVED"]}}, {"_id": 0}).to_list(500):
        try:
            if rule["status"] == "VERIFIED":
                await svc.approve(rule["id"], actor, note="Demo data: approved automatically")
            await svc.activate(rule["id"], actor, note="Demo data: switched on automatically")
            done += 1
        except RuleError as exc:
            skipped.append((rule["rule_name"], str(exc)))
    return {"activated": done, "skipped": skipped}


async def _main():
    from dotenv import load_dotenv
    from motor.motor_asyncio import AsyncIOMotorClient

    from config import load_settings
    from database import Database
    load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
    settings = load_settings()
    database = Database(settings)
    await database.connect()
    db = AsyncIOMotorClient(settings.mongo_url)[settings.db_name]
    ids = await build_sample(db)
    from services.verification.service import RuleService
    svc = RuleService(db)
    for sid in ids.values():
        if not await db.eligibility_rules.count_documents({"scheme_id": sid}, limit=1):
            await svc.import_drafts(sid, {"user_id": "system:demo-seed"})
    print(await activate_demo_rules(db, svc, ids))
    print(f"SAMPLE data ready: {len(ids)} schemes across {len(CATEGORIES)} categories")


if __name__ == "__main__":
    asyncio.run(_main())
