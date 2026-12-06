"""Deterministic eligibility engine (three-valued logic). No LLM is involved anywhere in this module.

Input: approved ACTIVE rule documents + a beneficiary attribute dict + an evaluation reference date.
Same inputs always give the same output (the result hash covers inputs and outputs).
"""
import json
from datetime import date

from services.eligibility.attributes import ATTRIBUTES, OPS_BY_TYPE, resolve_value
from services.eligibility.i18n import attr_label, format_explanation, format_no_rules_explanation, format_paused_explanation, op_label
from utils.common import normalize_text, sha256

TRUE, FALSE, UNKNOWN = "TRUE", "FALSE", "UNKNOWN"
ELIGIBLE, NOT_ELIGIBLE, NEEDS_INFO = "ELIGIBLE", "NOT_ELIGIBLE", "NEEDS_MORE_INFORMATION"
NO_RULES, UNDER_REVIEW = "NO_ACTIVE_RULES", "UNDER_REVIEW"
ENGINE_VERSION = "1.0.0"
OP_TEXT = {"eq": "equal to", "neq": "not equal to", "lt": "less than", "lte": "at most", "gt": "greater than", "gte": "at least",
           "between": "between", "in": "one of", "not_in": "not one of", "is_true": "is yes", "is_false": "is no", "exists": "is provided"}


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _cmp_key(t, v):
    if t == "date":
        try:
            return date.fromisoformat(str(v))
        except ValueError:
            return None
    return _num(v)


def _norm_s(v):
    return str(v).strip().casefold()


def evaluate_condition(cond: dict, attrs: dict, as_of: date) -> tuple:
    """Returns (TRUE|FALSE|UNKNOWN, reason). Missing or unusable values are UNKNOWN, never assumed."""
    name, op, expected = cond.get("attribute"), cond.get("operator"), cond.get("value")
    spec = ATTRIBUTES.get(name)
    if spec is None or op not in OPS_BY_TYPE[spec["type"]]:
        return UNKNOWN, "rule_not_evaluable"
    value, present = resolve_value(attrs, name, as_of)
    if op == "exists":
        return (TRUE, "value_provided") if present else (UNKNOWN, "missing_information")
    if not present:
        return UNKNOWN, "missing_information"
    t = spec["type"]
    if t == "bool":
        if not isinstance(value, bool):
            return UNKNOWN, "invalid_profile_value"
        target = True if op == "is_true" else False if op == "is_false" else expected
        if not isinstance(target, bool):
            return UNKNOWN, "rule_not_evaluable"
        return (TRUE if value is target else FALSE), "compared"
    if t in ("number", "date"):
        v = _cmp_key(t, value)
        if v is None:
            return UNKNOWN, "invalid_profile_value"
        if op == "between":
            if not (isinstance(expected, list) and len(expected) == 2):
                return UNKNOWN, "rule_not_evaluable"
            lo, hi = _cmp_key(t, expected[0]), _cmp_key(t, expected[1])
            if lo is None or hi is None:
                return UNKNOWN, "rule_not_evaluable"
            return (TRUE if lo <= v <= hi else FALSE), "compared"
        e = _cmp_key(t, expected)
        if e is None:
            return UNKNOWN, "rule_not_evaluable"
        res = {"eq": v == e, "neq": v != e, "lt": v < e, "lte": v <= e, "gt": v > e, "gte": v >= e}[op]
        return (TRUE if res else FALSE), "compared"
    # enum / string
    if op in ("in", "not_in"):
        if not isinstance(expected, list) or not expected:
            return UNKNOWN, "rule_not_evaluable"
        hit = _norm_s(value) in {_norm_s(x) for x in expected}
        return (TRUE if hit == (op == "in") else FALSE), "compared"
    if expected is None or isinstance(expected, (list, dict)):
        return UNKNOWN, "rule_not_evaluable"
    same = _norm_s(value) == _norm_s(expected)
    return (TRUE if same == (op == "eq") else FALSE), "compared"


def _fmt(v):
    if isinstance(v, list):
        return " and ".join(map(str, v)) if len(v) == 2 else ", ".join(map(str, v))
    return "—" if v is None else str(v)


def _condition_text(c: dict, lang: str = "en") -> str:
    default_label = (ATTRIBUTES.get(c["attribute"]) or {}).get("label", c["attribute"])
    label = attr_label(c["attribute"], default_label, lang)
    tail = "" if c["operator"] in ("is_true", "is_false", "exists") else f" {_fmt(c.get('value'))}"
    unit = f" {c['unit']}" if c.get("unit") and c["operator"] not in ("is_true", "is_false", "exists") else ""
    return f"{label} {op_label(c['operator'], lang)}{tail}{unit}"


def evaluate_scheme(scheme: dict, rules: list, attrs: dict, as_of: date, paused: bool = False, lang: str = "en") -> dict:
    """Mandatory FALSE -> NOT_ELIGIBLE; else mandatory UNKNOWN -> NEEDS_MORE_INFORMATION; else ELIGIBLE.
    Optional conditions are reported but never decide the outcome."""
    base_info = {"scheme_id": scheme["id"], "scheme_name": scheme.get("name"), "category": scheme.get("category"),
            "department": scheme.get("department"), "data_provenance": scheme.get("data_provenance"),
            "details_url": scheme.get("details_url"),
            "rule_versions": sorted(f"{r['rule_key']}@v{r['version']}" for r in rules)}
    if paused:
        return {**base_info, "status": UNDER_REVIEW, "conditions": [], "satisfied": [], "not_satisfied": [], "missing_information": [],
                "missing_fields": [], "optional": [], "explanation": format_paused_explanation(lang)}
    if not rules:
        return {**base_info, "status": NO_RULES, "conditions": [], "satisfied": [], "not_satisfied": [], "missing_information": [],
                "missing_fields": [], "optional": [], "explanation": format_no_rules_explanation(lang)}
    conds = []
    for r in sorted(rules, key=lambda x: (x["rule_key"], x["version"])):
        c = r["condition"]
        outcome, reason = evaluate_condition(c, attrs, as_of)
        value, present = resolve_value(attrs, c["attribute"], as_of)
        ev = r.get("evidence") or {}
        conds.append({"rule_id": r["id"], "rule_key": r["rule_key"], "rule_version": r["version"], "rule_name": r.get("rule_name"),
                      "attribute": c["attribute"], "operator": c["operator"], "expected_value": c.get("value"), "unit": c.get("unit"),
                      "mandatory": bool(c.get("mandatory")), "result": outcome, "reason": reason,
                      "component": normalize_text(c.get("applicability")) or None,
                      "profile_value": value if present else None, "condition_text": _condition_text(c, lang),
                      "evidence": {k: ev.get(k) for k in ("source_type", "source_url", "quotation", "section_heading", "page_number",
                                                          "source_content_version", "document_id", "source_record_id")}})
    mandatory = [c for c in conds if c["mandatory"]]
    base = [c for c in mandatory if not c["component"]]
    components = sorted({c["component"] for c in mandatory if c["component"]})
    # Rules without a component always apply. Each named component (approved "applicability") is an alternative path:
    # the scheme is satisfied by the base rules plus ALL rules of at least ONE component.
    paths = {comp: base + [c for c in mandatory if c["component"] == comp] for comp in components} or {None: base}
    path_status = {comp: _combine(cs) for comp, cs in paths.items()}
    order = [ELIGIBLE, NEEDS_INFO, NOT_ELIGIBLE]
    best = min(path_status, key=lambda k: (order.index(path_status[k]), k or ""))
    status = path_status[best] if mandatory else NEEDS_INFO  # only optional rules approved -> nothing mandatory to confirm
    if components:  # report against the best path so the explanation matches the decision
        mandatory = paths[best]
    sat = [c["condition_text"] for c in mandatory if c["result"] == TRUE]
    unsat = [c["condition_text"] for c in mandatory if c["result"] == FALSE]
    missing_attrs = sorted({c["attribute"] for c in mandatory if c["result"] == UNKNOWN and c["reason"] in ("missing_information", "invalid_profile_value")})
    missing = [attr_label(a, (ATTRIBUTES.get(a) or {}).get("label", a), lang) for a in missing_attrs]
    missing_fields = []
    for a in missing_attrs:
        spec = ATTRIBUTES.get(a) or {}
        field_name = spec.get("derived_from") or a
        field_spec = ATTRIBUTES.get(field_name) or spec
        missing_fields.append({
            "attribute": field_name,
            "label": attr_label(field_name, field_spec.get("label", field_name), lang),
            "type": field_spec.get("type", "string"),
            "unit": field_spec.get("unit"),
            "values": field_spec.get("values"),
        })
    optional = [{"condition_text": c["condition_text"], "result": c["result"]} for c in conds if not c["mandatory"]]
    unk = [c["condition_text"] for c in mandatory if c["result"] == UNKNOWN]
    expl = format_explanation(status, len(mandatory), sat, unsat, unk, missing, lang)
    if components:
        expl += f" Scheme components: {', '.join(components)}; " + (f"best match: {best}." if best else "")
    return {**base_info, "status": status, "conditions": conds, "components": {k or "all": v for k, v in path_status.items()} if components else None, "satisfied": sat, "not_satisfied": unsat,
            "missing_information": missing, "missing_fields": missing_fields, "optional": optional, "explanation": expl}


def _combine(conds: list) -> str:
    if any(c["result"] == FALSE for c in conds):
        return NOT_ELIGIBLE
    if any(c["result"] == UNKNOWN for c in conds):
        return NEEDS_INFO
    return ELIGIBLE if conds else NEEDS_INFO


def result_hash(attrs: dict, as_of: date, results: list) -> str:
    payload = {"engine": ENGINE_VERSION, "as_of": as_of.isoformat(), "attrs": attrs,
               "results": [{k: r[k] for k in ("scheme_id", "status", "rule_versions")} | {"conds": [(c["rule_id"], c["result"]) for c in r["conditions"]]}
                           for r in sorted(results, key=lambda x: x["scheme_id"])]}
    return sha256(json.dumps(payload, sort_keys=True, default=str))
