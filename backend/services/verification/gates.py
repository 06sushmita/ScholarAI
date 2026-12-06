"""Seven mandatory verification gates. Pure, deterministic functions over a pre-loaded context; no LLM.

Each gate returns {"gate", "name", "result": pass|fail|review|conflict|pending, "issues": [...], "details": {...}}.
fail -> REJECTED, conflict -> CONFLICT_DETECTED, review -> NEEDS_MANUAL_REVIEW, all pass -> VERIFIED (Gate 7 = admin).
"""
import re

from services.eligibility.attributes import ATTRIBUTES, NON_EVALUABLE, OPS_BY_TYPE
from services.processing.pipeline import ANNUAL_WORDS, operator_issues, quoted_numbers
from utils.common import normalize_text
from utils.source_policy import is_gr_link

GATE_NAMES = {1: "Source verification", 2: "Exact quotation verification", 3: "Scheme association verification",
              4: "Section and page verification", 5: "Condition and numerical verification",
              6: "Consistency and conflict verification", 7: "Admin approval"}
VALID_OPERATORS = {"eq", "neq", "in", "not_in", "lt", "lte", "gt", "gte", "between", "is_true", "is_false", "exists"}
MIN_QUOTE_CHARS, MIN_QUOTE_WORDS = 12, 3
NEGATION = re.compile(r"\b(not eligible|ineligible|shall not|will not|cannot|excluded|are not|is not)\b|पात्र\s+नाही|नसावे", re.I)
MONTHLY = re.compile(r"\b(per month|monthly|a month|p\.m\.)|मासिक|दरमहा", re.I)
ACRES = re.compile(r"\bacres?\b|एकर", re.I)
MONTHS_AGE = re.compile(r"\bmonths?\b|महिने", re.I)
HAS_NUMBER = re.compile(r"\d")


def norm(text) -> str:
    return normalize_text(text).casefold().replace("’", "'").replace("“", '"').replace("”", '"')


def _kw(k: str) -> str:
    """Short ASCII keywords (sc, st, nt) must be whole words; longer ones may be word prefixes (disab -> disability)."""
    if k.isascii() and k.isalpha() and len(k) <= 4:
        return rf"\b{re.escape(k)}\b"
    return rf"(?<![a-z]){re.escape(k)}" if k.isascii() else re.escape(k)


def _g(n, result, issues=(), **details):
    return {"gate": n, "name": GATE_NAMES[n], "result": result, "issues": sorted(set(issues)), "details": details}


def _worst(issue_levels: dict) -> str:
    for level in ("fail", "conflict", "review"):
        if level in issue_levels.values():
            return level
    return "pass"


def _result(n, levels: dict, **details):
    return _g(n, _worst(levels), list(levels), **details)


def source_text(rule, ctx) -> str:
    ev = rule["evidence"]
    if ev.get("source_type") == "pdf":
        page = (ctx.get("pages") or {}).get(ev.get("page_number"))
        return page or ""
    content = ctx.get("content") or {}
    return content.get("full_text") or "\n".join(s.get("text") or "" for s in content.get("sections") or [])


def _all_source_text(rule, ctx) -> str:
    if rule["evidence"].get("source_type") == "pdf":
        return "\n".join((ctx.get("pages") or {}).values())
    return source_text(rule, ctx)


# ---------- Gate 1 ----------
def gate1_source(rule, ctx):
    ev, levels, details = rule["evidence"], {}, {}
    st = ev.get("source_type")
    scheme = ctx.get("scheme")
    if st == "details_page":
        content = ctx.get("content")
        if not ev.get("source_content_version") or content is None:
            levels["source_version_unavailable"] = "fail"
        else:
            if ev.get("source_content_id") and content["id"] != ev["source_content_id"]:
                levels["source_content_id_mismatch"] = "fail"
            if not (content.get("full_text") or any((s.get("text") or "").strip() for s in content.get("sections") or [])):
                levels["source_content_empty"] = "fail"
            if ev.get("source_url") and ev["source_url"] != content.get("source_url"):
                levels["source_url_mismatch"] = "review"
            latest = (scheme or {}).get("latest_content_version")
            if latest and ev["source_content_version"] != latest:
                levels["source_version_outdated"] = "review"
                details["latest_content_version"] = latest
        rec = ctx.get("source_record")
        if rec is None:
            levels["source_record_missing"] = "fail"
        elif rec.get("source_type") != "details_page" or rec.get("status") != "success":
            levels["source_record_not_a_successful_details_fetch"] = "fail"
    elif st == "pdf":
        doc = ctx.get("document")
        if doc is None:
            levels["document_missing"] = "fail"
        else:
            if doc.get("linked") is False:
                levels["document_no_longer_linked_from_details"] = "fail"
            if is_gr_link(doc.get("url") or "", doc.get("title") or ""):
                levels["gr_document_excluded_by_policy"] = "fail"
            if doc.get("document_type") != "pdf":
                levels["document_not_pdf"] = "fail"
            snap = ctx.get("document_source_record")
            if snap is None or snap.get("scheme_id") != rule["scheme_id"] or snap.get("source_type") != "details_page":
                levels["document_not_from_scheme_details_snapshot"] = "fail"
            if not ctx.get("pages"):
                levels["document_text_version_unavailable"] = "fail"
            if ev.get("document_content_hash") and doc.get("content_hash") and ev["document_content_hash"] != doc["content_hash"]:
                levels["document_content_changed"] = "review"
            if ev.get("source_url") and ev["source_url"] != doc.get("url"):
                levels["source_url_mismatch"] = "review"
    else:
        levels["unknown_source_type"] = "fail"
    details["pdf_required"] = False
    return _result(1, levels, **details)


# ---------- Gate 2 ----------
def gate2_quotation(rule, ctx):
    ev, cond, levels = rule["evidence"], rule["condition"], {}
    q = norm(ev.get("quotation"))
    text = norm(_all_source_text(rule, ctx))
    if not q:
        return _g(2, "fail", ["quotation_missing"])
    if len(q) < MIN_QUOTE_CHARS or len(q.split()) < MIN_QUOTE_WORDS:
        levels["quotation_incomplete"] = "fail"
    if not text:
        levels["source_text_unavailable"] = "fail"
    elif q not in text:
        levels["quotation_belongs_to_other_scheme" if ctx.get("quote_in_other_scheme") else "quotation_not_found_in_source"] = "fail"
        if ctx.get("quote_in_other_scheme"):
            return _result(2, levels, other_scheme_id=ctx["quote_in_other_scheme"])
    if "..." in q or "…" in q:
        levels["quotation_contains_ellipsis"] = "review"
    attr = cond.get("attribute")
    spec = ATTRIBUTES.get(attr)
    if spec and spec["keywords"] and not any(re.search(_kw(k), q) for k in spec["keywords"]):
        levels["quotation_does_not_mention_attribute"] = "review"
    ow = norm(cond.get("original_wording"))
    if ow and ow != q and ow not in text:
        levels["paraphrase_differs_from_source"] = "review"
    if NEGATION.search(q) and cond.get("operator") in ("is_true", "eq", "in", "exists"):
        levels["negative_wording_check_operator"] = "review"
    return _result(2, levels)


# ---------- Gate 3 ----------
def gate3_scheme(rule, ctx):
    levels, scheme, snap = {}, ctx.get("scheme"), rule.get("scheme_snapshot") or {}
    if scheme is None:
        return _g(3, "fail", ["scheme_missing"])
    for k in ("name", "category", "department"):
        if norm(snap.get(k)) != norm(scheme.get(k)):
            levels[f"scheme_{k}_mismatch"] = "fail"
    for key in ("content", "source_record", "document", "draft_set"):
        obj = ctx.get(key)
        if obj is not None and obj.get("scheme_id") != rule["scheme_id"]:
            levels[f"{key}_belongs_to_other_scheme"] = "fail"
    if ctx.get("quote_in_other_scheme"):
        levels["quotation_belongs_to_other_scheme"] = "fail"
    content = ctx.get("content")
    if content and content.get("title"):
        t, n = norm(content["title"]), norm(scheme.get("name"))
        if t and n and t not in n and n not in t:
            levels["details_title_differs_from_scheme_name"] = "review"
    return _result(3, levels, scheme_id=scheme["id"], scheme_name=scheme.get("name"), category=scheme.get("category"),
                   department=scheme.get("department"))


# ---------- Gate 4 ----------
def gate4_location(rule, ctx):
    ev, levels = rule["evidence"], {}
    q = norm(ev.get("quotation"))
    if ev.get("source_type") == "pdf":
        pages = ctx.get("pages") or {}
        found = sorted(p for p, t in pages.items() if q and q in norm(t))
        pn = ev.get("page_number")
        if pn is None:
            levels["page_number_missing"] = "review"
        elif pn not in pages:
            levels["page_number_not_in_document"] = "fail"
        elif q and pn not in found and found:
            levels["page_number_incorrect"] = "fail"
        if not ev.get("section_heading"):
            levels["document_heading_missing"] = "review"
        return _result(4, levels, quotation_found_on_pages=found)
    sections = (ctx.get("content") or {}).get("sections") or []
    hits = [i for i, s in enumerate(sections) if q and q in norm(s.get("text"))]
    heading = ev.get("section_heading")
    match = [i for i, s in enumerate(sections) if norm(s.get("heading")) == norm(heading)] if heading else []
    if not heading:
        if not (hits and all(not sections[i].get("heading") for i in hits)):
            levels["section_heading_missing"] = "review"
    elif not match:
        levels["section_heading_not_in_source"] = "fail"
    elif hits and not set(match) & set(hits):
        levels["quotation_not_in_cited_section"] = "fail"
    loc = [{"section_index": i, "heading": sections[i].get("heading")} for i in hits]
    return _result(4, levels, content_location=loc)


# ---------- Gate 5 ----------
def _bound_numbers(op, value):
    if op == "between":
        return list(value) if isinstance(value, list) else []
    return [value]


def gate5_condition(rule, ctx):
    cond, ev, levels = rule["condition"], rule["evidence"], {}
    attr, op, value = cond.get("attribute"), cond.get("operator"), cond.get("value")
    q = ev.get("quotation") or ""
    if attr in NON_EVALUABLE:
        return _g(5, "review", ["attribute_not_deterministically_evaluable"])
    spec = ATTRIBUTES.get(attr)
    if spec is None:
        return _g(5, "fail", ["unknown_attribute"])
    if op in (None, "unclear"):
        return _g(5, "review", ["operator_unclear"])
    if op not in VALID_OPERATORS:
        return _g(5, "fail", ["invalid_operator"])
    if op not in OPS_BY_TYPE[spec["type"]]:
        return _g(5, "fail", ["operator_incompatible_with_attribute_type"], attribute_type=spec["type"])
    if cond.get("mandatory") is None:
        levels["mandatory_status_unclear"] = "review"
    t = spec["type"]
    if t == "number" and op != "exists":
        nums = _bound_numbers(op, value)
        if op == "between" and (len(nums) != 2 or any(isinstance(n, bool) or not isinstance(n, (int, float)) for n in nums) or nums[0] > nums[1]):
            levels["invalid_range"] = "fail"
        elif any(isinstance(n, bool) or not isinstance(n, (int, float)) for n in nums):
            levels["non_numeric_threshold"] = "fail"
        else:
            in_quote = quoted_numbers(q)
            if not in_quote:
                levels["no_number_in_quotation"] = "review"
            elif any(not any(abs(x - n) < 1e-6 for x in in_quote) for n in nums):
                levels["threshold_not_found_in_quotation"] = "fail"
            for n in nums:
                if spec["min"] is not None and n < spec["min"] or spec["max"] is not None and n > spec["max"]:
                    levels["value_out_of_range"] = "fail"
        if op in ("lt", "lte", "gt", "gte"):
            for issue in operator_issues(q, op):
                levels[issue] = "review" if issue in ("boundary_wording_ambiguous", "operator_unclear") else "fail"
            if not any(w.search(q) for w in (re.compile(r"\b(below|less|under|lower|more|above|greater|exceed\w*|up ?to|maximum|minimum|at least|at most|not exceeding|or less|or more|limit)\b", re.I),
                                              re.compile(r"पेक्षा|पर्यंत|कमाल|किमान|मर्यादा"))):
                levels["comparison_wording_not_found"] = "review"
    elif t == "date" and op != "exists":
        if not any(HAS_NUMBER.search(str(n)) for n in _bound_numbers(op, value)):
            levels["invalid_date_value"] = "fail"
    elif t == "bool":
        if op == "eq" and not isinstance(value, bool):
            levels["boolean_value_required"] = "fail"
    elif t in ("enum", "string") and op != "exists":
        vals = value if op in ("in", "not_in") else [value]
        if op in ("in", "not_in") and (not isinstance(value, list) or not value):
            levels["list_value_required"] = "fail"
        elif any(not isinstance(v, str) or not v.strip() for v in vals):
            levels["text_value_required"] = "fail"
        elif t == "enum" and any(v not in spec["values"] for v in vals):
            levels["value_not_allowed_for_attribute"] = "fail"
    # units and periods are preserved, never silently converted
    if attr == "annual_family_income":
        if cond.get("value_basis") == "monthly" or MONTHLY.search(q):
            levels["income_period_not_annual"] = "review"
        elif not ANNUAL_WORDS.search(q):
            levels["income_period_not_confirmed_annual"] = "review"
    if attr == "land_holding_hectares" and ACRES.search(q):
        levels["unit_conversion_required_acres_to_hectares"] = "review"
    if attr == "age" and MONTHS_AGE.search(q):
        levels["unit_conversion_required_months"] = "review"
    for issue in (rule.get("origin") or {}).get("ai_issues") or []:
        if issue in ("candidate_quotation_unverified", "mandatory_status_unclear", "boundary_wording_ambiguous"):
            levels.setdefault(f"ai_flag:{issue}", "review")
    return _result(5, levels, attribute_type=t, unit=spec["unit"])


# ---------- Gate 6 ----------
def _interval(op, v):
    if op == "between" and isinstance(v, list) and len(v) == 2:
        return (v[0], True, v[1], True)
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        return None
    return {"lt": (None, False, v, False), "lte": (None, False, v, True), "gt": (v, False, None, False),
            "gte": (v, True, None, False), "eq": (v, True, v, True)}.get(op)


def _empty_intersection(a, b) -> bool:
    lo = max([x for x in (a[0], b[0]) if x is not None], default=None)
    hi = min([x for x in (a[2], b[2]) if x is not None], default=None)
    if lo is None or hi is None:
        return False
    if lo > hi:
        return True
    if lo == hi:
        lo_inc = all(inc for (val, inc) in ((a[0], a[1]), (b[0], b[1])) if val == lo)
        hi_inc = all(inc for (val, inc) in ((a[2], a[3]), (b[2], b[3])) if val == hi)
        return not (lo_inc and hi_inc)
    return False


def compare_rules(a, b):
    """Returns (kind, level) for two rules on the same attribute/applicability, or None."""
    ca, cb = a["condition"], b["condition"]
    if ca.get("attribute") != cb.get("attribute") or norm(ca.get("applicability")) != norm(cb.get("applicability")):
        return None
    t = (ATTRIBUTES.get(ca["attribute"]) or {}).get("type")
    same = ca.get("operator") == cb.get("operator") and ca.get("value") == cb.get("value")
    cross = a["evidence"].get("source_type") != b["evidence"].get("source_type")
    if same:
        if ca.get("mandatory") != cb.get("mandatory"):
            return ("mandatory_flag_differs", "conflict")
        return ("corroborated", "pass") if cross else ("duplicate_rule", "review")
    if t in ("number", "date"):
        ia, ib = _interval(ca.get("operator"), ca.get("value")), _interval(cb.get("operator"), cb.get("value"))
        if ia and ib:
            if _empty_intersection(ia, ib):
                return ("contradictory_conditions", "conflict")
            if (ia[0] is None) == (ib[0] is None) and (ia[2] is None) == (ib[2] is None):
                return ("details_vs_document_threshold_mismatch" if cross else "different_thresholds", "conflict")
        return None
    if t == "bool":
        ta = {"is_true": True, "is_false": False}.get(ca.get("operator"), ca.get("value"))
        tb = {"is_true": True, "is_false": False}.get(cb.get("operator"), cb.get("value"))
        if isinstance(ta, bool) and isinstance(tb, bool) and ta != tb:
            return ("contradictory_conditions", "conflict")
        return None
    sa = set(map(norm, ca["value"] if isinstance(ca.get("value"), list) else [ca.get("value")]))
    sb = set(map(norm, cb["value"] if isinstance(cb.get("value"), list) else [cb.get("value")]))
    pos = {"eq", "in"}
    if ca.get("operator") in pos and cb.get("operator") in pos and not sa & sb:
        return ("contradictory_conditions", "conflict")
    if ca.get("operator") in pos and cb.get("operator") in ("neq", "not_in") and sa <= sb:
        return ("contradictory_conditions", "conflict")
    if cb.get("operator") in pos and ca.get("operator") in ("neq", "not_in") and sb <= sa:
        return ("contradictory_conditions", "conflict")
    return None


def gate6_consistency(rule, ctx):
    levels, found = {}, []
    dismissed = ctx.get("dismissed_pairs") or set()
    for other in ctx.get("peer_rules") or []:
        if other["id"] == rule["id"] or other["rule_key"] == rule["rule_key"]:
            continue
        hit = compare_rules(rule, other)
        if not hit or hit[1] == "pass" and hit[0] != "corroborated":
            continue
        kind, level = hit
        if level == "conflict" and frozenset((rule["rule_key"], other["rule_key"])) in dismissed:
            level, kind = "pass", f"{kind}_dismissed_by_admin"
        found.append({"rule_id": other["id"], "rule_key": other["rule_key"], "rule_name": other.get("rule_name"), "kind": kind, "level": level,
                      "other_source_type": other["evidence"].get("source_type")})
        if level != "pass":
            levels[kind] = level
    return _result(6, levels, related_rules=found)


def gate7_pending(rule):
    a = rule.get("approval") or {}
    if a.get("approved_by"):
        return _g(7, "pass", [], approved_by=a["approved_by"], approved_at=a.get("approved_at"))
    return _g(7, "pending", [], note="Awaiting administrator approval")


def run_gates(rule, ctx) -> list:
    return [gate1_source(rule, ctx), gate2_quotation(rule, ctx), gate3_scheme(rule, ctx), gate4_location(rule, ctx),
            gate5_condition(rule, ctx), gate6_consistency(rule, ctx), gate7_pending(rule)]


def status_from_gates(gates: list) -> str:
    results = [g["result"] for g in gates if g["gate"] != 7]
    if "fail" in results:
        return "REJECTED"
    if "conflict" in results:
        return "CONFLICT_DETECTED"
    if "review" in results:
        return "NEEDS_MANUAL_REVIEW"
    return "VERIFIED"
