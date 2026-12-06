"""MongoDB collection specs: $jsonSchema validators + indexes. Timestamps are ISO-8601 strings."""
from pymongo import ASCENDING, DESCENDING, IndexModel

SCHEME_STATUSES = ["discovered", "details_accessed", "extracted", "partially_extracted", "failed", "inaccessible", "pending_review"]
RULE_STATUSES = ["draft", "pending_review", "approved", "active", "rejected", "superseded"]
ROLES = ["admin", "student"]
PROCESSING_STATUSES = ["processed", "partially_processed", "failed", "empty_content", "requires_manual_review"]

S = {"bsonType": "string"}
S_NULL = {"bsonType": ["string", "null"]}
INT = {"bsonType": ["int", "long"]}
INT_NULL = {"bsonType": ["int", "long", "null"]}
NUM_NULL = {"bsonType": ["int", "long", "double", "null"]}
BOOL_NULL = {"bsonType": ["bool", "null"]}


def _schema(required, properties):
    return {"$jsonSchema": {"bsonType": "object", "required": required, "properties": properties}}


def _ix(*keys, unique=False, name=None):
    fields = [(k[1:], DESCENDING) if k.startswith("-") else (k, ASCENDING) for k in keys]
    return IndexModel(fields, unique=unique, name=name or "_".join(k.strip("-") for k in keys) + ("_u" if unique else ""))


COLLECTIONS = {
    "users": {
        "validator": _schema(["user_id", "role"], {
            "user_id": S, "role": {"enum": ROLES + ["member"]}, "email": S_NULL, "env": S_NULL,
            "created_at": S_NULL, "updated_at": S_NULL,
        }),
        "indexes": [_ix("user_id", unique=True), _ix("role"), _ix("env")],
    },
    "student_profiles": {
        "validator": _schema(["id", "user_id", "full_name", "created_at", "updated_at"], {
            "id": S, "user_id": S, "full_name": S, "date_of_birth": S_NULL, "gender": S_NULL,
            "state": S_NULL, "district": S_NULL, "taluka": S_NULL, "category": S_NULL, "subcategory": S_NULL,
            "religion": S_NULL, "annual_family_income": INT_NULL, "domicile_maharashtra": BOOL_NULL,
            "education_level": S_NULL, "course": S_NULL, "institution": S_NULL, "university": S_NULL,
            "admission_year": INT_NULL, "academic_year": S_NULL, "current_year_of_study": INT_NULL,
            "admission_type": S_NULL, "previous_exam_percentage": NUM_NULL, "gap_years": INT_NULL,
            "disability": BOOL_NULL, "disability_percentage": NUM_NULL, "hostel_resident": BOOL_NULL,
            "created_at": S, "updated_at": S,
        }),
        "indexes": [_ix("id", unique=True), _ix("user_id", unique=True)],
    },
    "scholarships": {
        "validator": _schema(["id", "dedupe_key", "name", "extraction_status", "source_portal", "created_at", "updated_at"], {
            "id": S, "dedupe_key": S, "name": S, "department": S_NULL, "category": S_NULL,
            "details_url": S_NULL, "listing_url": S_NULL, "source_portal": {"enum": ["mahadbt2"]},
            "data_provenance": {"enum": ["live", "manually_verified", "sample"]},
            "extraction_status": {"enum": SCHEME_STATUSES}, "failure_reason": S_NULL, "retryable": BOOL_NULL,
            "attempt_count": INT, "latest_content_version": INT_NULL, "last_successful_extraction_at": S_NULL,
            "last_attempt_at": S_NULL, "review_status": {"enum": ["none", "pending_review", "reviewed"]},
            "created_at": S, "updated_at": S,
        }),
        "indexes": [_ix("id", unique=True), _ix("dedupe_key", unique=True), _ix("extraction_status"),
                    _ix("department"), _ix("-updated_at"), _ix("review_status"), _ix("category", "extraction_status"),
                    _ix("document_status")],
    },
    "scheme_categories": {
        "validator": _schema(["id", "name", "url", "source", "first_seen_at"], {
            "id": S, "name": S, "url": S, "source": {"enum": ["homepage", "configured"]},
            "status": {"enum": ["listed", "unavailable", None]}, "page_count": INT_NULL, "last_scheme_count": INT_NULL,
            "extraction_method": S_NULL, "first_seen_at": S, "last_seen_at": S_NULL, "last_run_id": S_NULL,
        }),
        "indexes": [_ix("id", unique=True), _ix("url", unique=True), _ix("name")],
    },
    "scholarship_rules": {
        "validator": _schema(["id", "scheme_id", "version", "status", "created_at"], {
            "id": S, "scheme_id": S, "version": INT, "status": {"enum": RULE_STATUSES},
            "source_content_id": S_NULL, "conditions": {"bsonType": ["array", "null"]},
            "approved_by": S_NULL, "approved_at": S_NULL, "created_at": S, "updated_at": S_NULL,
        }),
        "indexes": [_ix("id", unique=True), _ix("scheme_id", "version", unique=True), _ix("scheme_id", "status")],
    },
    "scheme_source_records": {
        "validator": _schema(["id", "source_type", "url", "status", "retrieved_at"], {
            "id": S, "scheme_id": S_NULL, "run_id": S_NULL, "source_type": {"enum": ["homepage", "listing_page", "details_page"]},
            "url": S, "final_url": S_NULL, "http_status": INT_NULL, "content_type": S_NULL,
            "status": {"enum": ["success", "failed", "login_required", "blocked_by_policy"]},
            "error": S_NULL, "attempts": INT_NULL, "content_hash": S_NULL, "raw_html": S_NULL,
            "retrieved_at": S,
        }),
        "indexes": [_ix("id", unique=True), _ix("scheme_id", "-retrieved_at"), _ix("run_id")],
    },
    "scheme_extracted_content": {
        "validator": _schema(["id", "scheme_id", "source_record_id", "version", "content_hash", "source_url", "extracted_at"], {
            "id": S, "scheme_id": S, "source_record_id": S, "version": INT, "content_hash": S, "source_url": S,
            "title": S_NULL, "sections": {"bsonType": "array"}, "fields": {"bsonType": "object"},
            "full_text": S_NULL, "status": {"enum": ["extracted", "partially_extracted"]}, "extracted_at": S,
        }),
        "indexes": [_ix("id", unique=True), _ix("scheme_id", "version", unique=True), _ix("scheme_id", "content_hash", unique=True)],
    },
    "discovery_logs": {
        "validator": _schema(["id", "status", "started_at"], {
            "id": S, "trigger": S_NULL, "triggered_by": S_NULL, "scheme_id": S_NULL,
            "status": {"enum": ["running", "completed", "completed_with_errors", "failed"]},
            "summary": {"bsonType": ["object", "null"]}, "events": {"bsonType": "array"},
            "error": S_NULL, "started_at": S, "finished_at": S_NULL,
        }),
        "indexes": [_ix("id", unique=True), _ix("-started_at"), _ix("status")],
    },
    "documents": {
        "validator": _schema(["id", "scheme_id", "url", "document_type", "retrieval_status", "discovered_at"], {
            "id": S, "scheme_id": S, "source_record_id": S_NULL, "url": S, "title": S_NULL, "document_type": S,
            "retrieval_status": {"enum": ["registered", "downloaded", "failed", "inaccessible"]},
            "downloaded_at": S_NULL, "discovered_at": S, "last_seen_at": S_NULL,
        }),
        "indexes": [_ix("id", unique=True), _ix("scheme_id", "url", unique=True), _ix("scheme_id", "linked")],
    },
    "eligibility_results": {
        "validator": _schema(["id", "user_id", "scheme_id", "rule_version", "result", "evaluated_at"], {
            "id": S, "user_id": S, "scheme_id": S, "rule_id": S_NULL, "rule_version": INT,
            "result": {"enum": ["TRUE", "FALSE", "UNKNOWN"]}, "condition_results": {"bsonType": ["array", "null"]},
            "evaluated_at": S,
        }),
        "indexes": [_ix("id", unique=True), _ix("user_id", "scheme_id"), _ix("user_id", "-evaluated_at")],
    },
    "audit_logs": {
        "validator": _schema(["id", "action", "created_at"], {
            "id": S, "actor_user_id": S_NULL, "action": S, "target_type": S_NULL, "target_id": S_NULL,
            "details": {"bsonType": ["object", "null"]}, "created_at": S,
        }),
        "indexes": [_ix("id", unique=True), _ix("-created_at"), _ix("actor_user_id"), _ix("target_type", "target_id")],
    },
    "processed_content": {
        "validator": _schema(["id", "scheme_id", "source_content_id", "source_content_version", "status", "processed_at"], {
            "id": S, "scheme_id": S, "source_content_id": S, "source_content_version": INT, "source_url": S_NULL,
            "status": {"enum": PROCESSING_STATUSES}, "groups": {"bsonType": "object"}, "sections": {"bsonType": "array"},
            "quality": {"bsonType": "object"}, "processed_at": S,
        }),
        "indexes": [_ix("id", unique=True), _ix("scheme_id", "source_content_version", unique=True), _ix("scheme_id", "-processed_at")],
    },
    "document_pages": {
        "validator": _schema(["id", "document_id", "scheme_id", "page_number", "extraction_version", "has_text", "extracted_at"], {
            "id": S, "document_id": S, "scheme_id": S, "page_number": INT, "extraction_version": INT,
            "text": S_NULL, "char_count": INT_NULL, "has_text": {"bsonType": "bool"}, "extracted_at": S,
        }),
        "indexes": [_ix("id", unique=True), _ix("document_id", "extraction_version", "page_number", unique=True), _ix("scheme_id")],
    },
    "candidate_conditions": {
        "validator": _schema(["id", "scheme_id", "extraction_run_id", "quotation_verified", "created_at"], {
            "id": S, "scheme_id": S, "extraction_run_id": S, "extraction_version": INT_NULL, "source_type": S_NULL,
            "source_url": S_NULL, "page_number": INT_NULL, "section_heading": S_NULL, "quotation": S_NULL,
            "quotation_verified": {"bsonType": "bool"}, "created_at": S,
        }),
        "indexes": [_ix("id", unique=True), _ix("scheme_id", "extraction_version"), _ix("extraction_run_id")],
    },
    "unmapped_conditions": {
        "validator": _schema(["id", "scheme_id", "extraction_run_id", "reason", "status", "created_at"], {
            "id": S, "scheme_id": S, "extraction_run_id": S, "extraction_version": INT_NULL, "reason": S,
            "status": {"enum": ["open", "resolved"]}, "quotation": S_NULL, "source_url": S_NULL, "page_number": INT_NULL,
            "created_at": S,
        }),
        "indexes": [_ix("id", unique=True), _ix("scheme_id", "status"), _ix("extraction_run_id")],
    },
    "extraction_runs": {
        "validator": _schema(["id", "scheme_id", "kind", "status", "started_at"], {
            "id": S, "scheme_id": S, "kind": {"enum": ["content_processing", "rule_extraction"]},
            "status": {"enum": ["running", "completed", "completed_with_issues", "failed"]}, "triggered_by": S_NULL,
            "llm_calls": {"bsonType": "array"}, "events": {"bsonType": "array"}, "error": S_NULL,
            "started_at": S, "finished_at": S_NULL,
        }),
        "indexes": [_ix("id", unique=True), _ix("scheme_id", "kind", "-started_at"), _ix("status")],
    },
}
