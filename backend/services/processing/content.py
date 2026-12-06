"""Deterministic Details-content processing and PDF page extraction (PyMuPDF, no OCR)."""
import pymupdf

from services.mahadbt.parser import FIELD_KEYWORDS
from utils.common import normalize_text
from utils.source_policy import is_gr_link

GROUPS = {
    "eligibility": {"eligibility_criteria", "income_limits", "category_requirements", "education_requirements",
                    "course_requirements", "domicile_requirements"},
    "benefits": {"benefits"},
    "required_documents": {"required_documents"},
    "application_conditions": {"application_conditions", "renewal_conditions", "important_dates"},
    "description": {"description", "objectives"},
}
MIN_PAGE_CHARS = 20


def classify_heading(heading: str) -> str:
    h = (heading or "").casefold()
    fields = {f for f, words in FIELD_KEYWORDS.items() if any(w in h for w in words)}
    for group, members in GROUPS.items():
        if fields & members:
            return group
    return "other"


def process_details(content: dict) -> dict:
    """Group original Details sections; keeps original text alongside normalized text."""
    sections, groups = [], {g: [] for g in [*GROUPS, "other"]}
    for i, sec in enumerate(content.get("sections") or []):
        original = sec.get("text") or ""
        item = {"index": i, "heading": sec.get("heading"), "original_text": original,
                "normalized_text": normalize_text(original), "group": classify_heading(sec.get("heading"))}
        sections.append(item)
        groups[item["group"]].append(i)
    issues = []
    if not sections or not any(s["normalized_text"] for s in sections):
        status = "empty_content"
        issues.append("no_text")
    elif not content.get("source_url"):
        status, issues = "failed", issues + ["source_url_missing"]
    else:
        if not groups["eligibility"]:
            issues.append("eligibility_section_not_identified")
        status = "processed" if not issues else "partially_processed"
    return {"sections": sections, "groups": groups, "status": status,
            "quality": {"issues": issues, "section_count": len(sections),
                        "char_count": sum(len(s["normalized_text"]) for s in sections),
                        "missing_groups": [g for g in GROUPS if not groups[g]]}}


def extract_pdf(data: bytes) -> dict:
    """Page-wise text; empty pages are kept and flagged, never dropped."""
    if not data or not data.lstrip()[:5].startswith(b"%PDF"):
        return {"status": "failed", "error": "not_a_pdf", "pages": []}
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:
        return {"status": "failed", "error": f"corrupted_pdf ({type(exc).__name__})", "pages": []}
    pages, errors = [], []
    with doc:
        if doc.needs_pass:
            return {"status": "failed", "error": "encrypted_pdf", "pages": []}
        for number, page in enumerate(doc, start=1):
            try:
                text = page.get_text("text") or ""
            except Exception as exc:
                errors.append(f"page_{number}:{type(exc).__name__}")
                text = ""
            clean = text.strip()
            pages.append({"page_number": number, "text": clean or None, "char_count": len(clean),
                          "has_text": len(clean) >= MIN_PAGE_CHARS, "has_images": bool(page.get_images())})
        title = (doc.metadata or {}).get("title") or None
    with_text = sum(p["has_text"] for p in pages)
    if not pages:
        status, error = "empty_content", "no_pages"
    elif with_text == 0:
        status = "requires_manual_review"
        error = "no_extractable_text (possibly scanned; OCR is not used)" if any(p["has_images"] for p in pages) else "no_extractable_text"
    elif with_text < len(pages) or errors:
        status, error = "partially_processed", f"{len(pages) - with_text} page(s) without extractable text" + (f"; {', '.join(errors)}" if errors else "")
    else:
        status, error = "processed", None
    return {"status": status, "error": error, "pages": pages, "page_count": len(pages), "pdf_title": title}


def document_quality(doc: dict, scheme: dict, duplicates: int) -> list:
    issues = []
    if doc.get("scheme_id") != scheme.get("id"):
        issues.append("scheme_mismatch")
    if not doc.get("url"):
        issues.append("source_url_missing")
    if is_gr_link(doc.get("url") or "", doc.get("title") or ""):
        issues.append("gr_document_excluded")
    if duplicates:
        issues.append("duplicate_document_content")
    return issues
