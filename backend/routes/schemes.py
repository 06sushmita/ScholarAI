"""Public, read-only scheme APIs (data comes only from MahaDBT 2.0 Details pages)."""
import re
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, Request

from db_schema import SCHEME_STATUSES
from routes.deps import get_db

router = APIRouter(prefix="/api/schemes", tags=["schemes"])
PUBLIC_FIELDS = {"_id": 0, "dedupe_key": 0}
SOURCE_FIELDS = {"_id": 0, "raw_html": 0}
EDUCATION_SCHEME_FILTER = {
    "$or": [
        {"category": {"$regex": r"College Student|School Student", "$options": "i"}},
        {"name": {"$regex": r"scholarship|pre-matric|post-matric|student|educational|tuition|hostel|fellowship|pre-examination training|aiims|shikshan|vidyarthi|freeship|stipend", "$options": "i"}},
    ]
}


def scheme_filter(status: Optional[str], department: Optional[str], q: Optional[str], category: Optional[str] = None) -> dict:
    query = {}
    if category:
        query["category"] = category
    if status:
        query["extraction_status"] = status
    if department:
        query["department"] = department
    if q:
        query["name"] = {"$regex": re.escape(q), "$options": "i"}
    return query


@router.get("")
async def list_schemes(request: Request, q: Optional[str] = Query(None, max_length=100),
                       department: Optional[str] = Query(None, max_length=200),
                       category: Optional[str] = Query(None, max_length=200),
                       status: Optional[str] = Query(None, pattern="^(" + "|".join(SCHEME_STATUSES) + ")$"),
                       extracted_only: bool = Query(False),
                       education_only: bool = Query(True),
                       page: int = Query(1, ge=1, le=1000), page_size: int = Query(20, ge=1, le=100)):
    db = get_db(request)
    query = scheme_filter(status, department, q, category)
    if extracted_only and not status:
        query["extraction_status"] = {"$in": ["extracted", "partially_extracted"]}
    if education_only:
        query = {"$and": [query, EDUCATION_SCHEME_FILTER]} if query else dict(EDUCATION_SCHEME_FILTER)
    total = await db.scholarships.count_documents(query)
    items = await db.scholarships.find(query, PUBLIC_FIELDS).sort("name", 1).skip((page - 1) * page_size).limit(page_size).to_list(page_size)
    facet_filter = EDUCATION_SCHEME_FILTER if education_only else {}
    departments = sorted(d for d in await db.scholarships.distinct("department", facet_filter) if d)
    categories = sorted(c for c in await db.scholarships.distinct("category", facet_filter) if c)
    return {"items": items, "total": total, "page": page, "page_size": page_size, "departments": departments, "categories": categories}


@router.get("/{scheme_id}")
async def get_scheme(scheme_id: str, request: Request):
    db = get_db(request)
    scheme = await db.scholarships.find_one({"id": scheme_id}, PUBLIC_FIELDS)
    if scheme is None:
        raise HTTPException(status_code=404, detail="Scheme not found")
    content = None
    if scheme.get("latest_content_version"):
        content = await db.scheme_extracted_content.find_one({"scheme_id": scheme_id, "version": scheme["latest_content_version"]}, {"_id": 0})
    documents = await db.documents.find({"scheme_id": scheme_id}, {"_id": 0}).sort("discovered_at", 1).to_list(200)
    return {"scheme": scheme, "content": content, "documents": documents}


@router.get("/{scheme_id}/sources")
async def get_sources(scheme_id: str, request: Request, limit: int = Query(50, ge=1, le=200)):
    db = get_db(request)
    if not await db.scholarships.count_documents({"id": scheme_id}, limit=1):
        raise HTTPException(status_code=404, detail="Scheme not found")
    records = await db.scheme_source_records.find({"scheme_id": scheme_id}, SOURCE_FIELDS).sort("retrieved_at", -1).limit(limit).to_list(limit)
    versions = await db.scheme_extracted_content.find({"scheme_id": scheme_id}, {"_id": 0, "id": 1, "version": 1, "content_hash": 1,
                                                                                  "source_url": 1, "source_record_id": 1, "status": 1,
                                                                                  "extracted_at": 1}).sort("version", -1).to_list(100)
    return {"source_records": records, "content_versions": versions}
