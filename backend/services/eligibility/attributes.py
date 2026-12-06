"""Flexible beneficiary attribute registry shared by rule verification and the eligibility engine.

Attributes are grouped by beneficiary context. None of them is universally required: a scheme is evaluated
only on the attributes its own approved rules reference, so student fields are never forced onto farmers,
pensioners, Divyang or welfare beneficiaries.
"""
from datetime import date
from typing import Optional

CASTE_CATEGORIES = ["OPEN", "EWS", "SC", "ST", "OBC", "SBC", "SEBC", "VJ_A", "NT_B", "NT_C", "NT_D", "OTHER"]
GENDERS = ["female", "male", "transgender", "prefer_not_to_say"]
EDUCATION_LEVELS = ["pre_matric", "ssc", "hsc", "iti", "diploma", "undergraduate", "postgraduate", "doctorate", "other"]
BENEFICIARY_TYPES = ["school_student", "college_student", "farmer", "pensioner", "divyang", "woman", "labour_worker", "other"]
NUMBER_OPS = {"eq", "neq", "lt", "lte", "gt", "gte", "between", "exists"}
BOOL_OPS = {"is_true", "is_false", "eq", "exists"}
ENUM_OPS = {"eq", "neq", "in", "not_in", "exists"}
STRING_OPS = {"eq", "neq", "in", "not_in", "exists"}
DATE_OPS = {"eq", "lt", "lte", "gt", "gte", "between", "exists"}
OPS_BY_TYPE = {"number": NUMBER_OPS, "bool": BOOL_OPS, "enum": ENUM_OPS, "string": STRING_OPS, "date": DATE_OPS}


def _a(type_, group, label, unit=None, values=None, keywords=(), derived_from=None, minimum=None, maximum=None):
    return {"type": type_, "group": group, "label": label, "unit": unit, "values": values, "keywords": list(keywords),
            "derived_from": derived_from, "min": minimum, "max": maximum}


# keywords: words that must appear in a quotation for it to plausibly support a rule on that attribute (Gate 2)
ATTRIBUTES = {
    # --- common ---
    "age": _a("number", "common", "Age", "years", keywords=("age", "aged", "years old", "वय", "वर्षे"), derived_from="date_of_birth", minimum=0, maximum=120),
    "date_of_birth": _a("date", "common", "Date of birth", keywords=("birth", "जन्म")),
    "gender": _a("enum", "common", "Gender", values=GENDERS, keywords=("girl", "female", "women", "woman", "male", "boy", "gender", "transgender", "मुली", "महिला")),
    "state": _a("string", "common", "State", keywords=("state", "maharashtra", "राज्य")),
    "district": _a("string", "common", "District", keywords=("district", "जिल्हा")),
    "taluka": _a("string", "common", "Taluka", keywords=("taluka", "तालुका")),
    "domicile_maharashtra": _a("bool", "common", "Domiciled in Maharashtra", keywords=("domicile", "domiciled", "resident", "अधिवास", "रहिवासी")),
    "category": _a("enum", "common", "Caste / social category", values=CASTE_CATEGORIES,
                   keywords=("caste", "category", "scheduled", "tribe", "backward", "sc", "st", "obc", "vjnt", "nt", "sbc", "ews", "sebc", "जाती", "प्रवर्ग")),
    "subcategory": _a("string", "common", "Sub-caste", keywords=("caste", "sub", "जात")),
    "religion": _a("string", "common", "Religion", keywords=("religion", "minority", "muslim", "christian", "buddhist", "sikh", "parsi", "jain", "धर्म", "अल्पसंख्याक")),
    "annual_family_income": _a("number", "common", "Annual family income", "INR per year",
                               keywords=("income", "उत्पन्न"), minimum=0),
    "marital_status": _a("enum", "common", "Marital status", values=["unmarried", "married", "widowed", "divorced", "separated"],
                         keywords=("married", "unmarried", "widow", "divorc", "marital", "विवाह", "विधवा")),
    "ration_card_type": _a("enum", "common", "Ration card", values=["yellow_bpl", "antyodaya", "orange", "white", "none"],
                           keywords=("ration", "शिधापत्रिका", "bpl", "antyodaya")),
    "bpl_status": _a("bool", "common", "Below poverty line", keywords=("bpl", "poverty", "दारिद्र्य")),
    "has_aadhaar_linked_bank_account": _a("bool", "common", "Aadhaar-linked bank account", keywords=("aadhaar", "bank", "आधार", "बँक")),
    "employment_status": _a("enum", "common", "Employment status", values=["unemployed", "self_employed", "private", "government", "retired", "student"],
                            keywords=("employ", "job", "service", "नोकरी", "रोजगार")),
    "family_size": _a("number", "common", "Family members", "persons", keywords=("family", "members", "children", "कुटुंब"), minimum=0),
    # --- students ---
    "education_level": _a("enum", "student", "Education level", values=EDUCATION_LEVELS,
                          keywords=("class", "standard", "std", "ssc", "hsc", "matric", "diploma", "degree", "graduate", "phd", "course", "इयत्ता", "शिक्षण")),
    "course": _a("string", "student", "Course", keywords=("course", "programme", "program", "अभ्यासक्रम")),
    "institution": _a("string", "student", "Institution", keywords=("institution", "college", "school", "institute", "संस्था", "महाविद्यालय")),
    "institution_type": _a("enum", "student", "Institution type", values=["government", "aided", "unaided", "private", "other"],
                           keywords=("government", "aided", "unaided", "private", "recognised", "recognized", "अनुदानित")),
    "university": _a("string", "student", "University", keywords=("university", "विद्यापीठ")),
    "admission_year": _a("number", "student", "Admission year", keywords=("admission", "admitted", "प्रवेश")),
    "academic_year": _a("string", "student", "Academic year", keywords=("academic year", "शैक्षणिक वर्ष")),
    "current_year_of_study": _a("number", "student", "Year of study", keywords=("year", "वर्ष"), minimum=1, maximum=8),
    "admission_type": _a("enum", "student", "Admission type", values=["cap", "institute_level", "management", "other"],
                         keywords=("cap", "admission", "management", "quota", "प्रवेश")),
    "previous_exam_percentage": _a("number", "student", "Previous exam marks", "percent",
                                   keywords=("marks", "percent", "%", "percentage", "गुण", "टक्के"), minimum=0, maximum=100),
    "attendance_percentage": _a("number", "student", "Attendance", "percent", keywords=("attendance", "उपस्थिती"), minimum=0, maximum=100),
    "gap_years": _a("number", "student", "Education gap", "years", keywords=("gap", "break", "खंड"), minimum=0),
    "hostel_resident": _a("bool", "student", "Lives in hostel", keywords=("hostel", "वसतिगृह")),
    # --- farmers ---
    "is_farmer": _a("bool", "farmer", "Is a farmer", keywords=("farmer", "agricultur", "cultivat", "शेतकरी")),
    "land_holding_hectares": _a("number", "farmer", "Land holding", "hectares", keywords=("hectare", "land", "acre", "हेक्टर", "जमीन"), minimum=0),
    "farmer_category": _a("enum", "farmer", "Farmer category", values=["marginal", "small", "semi_medium", "medium", "large"],
                          keywords=("marginal", "small", "farmer", "अल्प", "अत्यल्प")),
    "has_7_12_extract": _a("bool", "farmer", "Has 7/12 land record", keywords=("7/12", "7 / 12", "satbara", "सातबारा", "७/१२")),
    "irrigation_available": _a("bool", "farmer", "Irrigation available", keywords=("irrigat", "सिंचन")),
    "crop_type": _a("string", "farmer", "Crop", keywords=("crop", "पीक")),
    # --- pensioners / special assistance ---
    "receives_other_pension": _a("bool", "pensioner", "Receives another pension", keywords=("pension", "निवृत्ती", "वेतन")),
    "monthly_pension_amount": _a("number", "pensioner", "Monthly pension", "INR per month", keywords=("pension", "month"), minimum=0),
    "is_destitute": _a("bool", "pensioner", "Destitute", keywords=("destitute", "निराधार")),
    "is_widow": _a("bool", "pensioner", "Widow", keywords=("widow", "विधवा")),
    # --- Divyang ---
    "disability": _a("bool", "divyang", "Has a disability", keywords=("disab", "divyang", "handicap", "दिव्यांग", "अपंग")),
    "disability_percentage": _a("number", "divyang", "Disability percentage", "percent",
                                keywords=("disab", "divyang", "%", "percent", "दिव्यांग", "टक्के"), minimum=0, maximum=100),
    "disability_type": _a("string", "divyang", "Disability type", keywords=("blind", "deaf", "locomotor", "disab", "दिव्यांग")),
    "has_udid_card": _a("bool", "divyang", "Has UDID / disability certificate", keywords=("udid", "certificate", "प्रमाणपत्र")),
    # --- women, labour and other welfare ---
    "is_single_woman": _a("bool", "welfare", "Single woman", keywords=("single", "abandoned", "परित्यक्ता", "एकल")),
    "is_registered_construction_worker": _a("bool", "welfare", "Registered construction worker",
                                            keywords=("construction", "worker", "labour", "बांधकाम", "कामगार")),
    "labour_registration_years": _a("number", "welfare", "Years registered as worker", "years",
                                    keywords=("registered", "registration", "नोंदणी"), minimum=0),
    "occupation": _a("string", "welfare", "Occupation", keywords=("occupation", "work", "व्यवसाय")),
    "family_condition": _a("string", "welfare", "Family condition", keywords=("parent", "orphan", "family", "अनाथ", "पालक")),
}
# Accepted from AI drafts but never deterministically evaluable -> always manual review at Gate 5.
NON_EVALUABLE = ["required_document", "renewal", "other"]
ALL_ATTRIBUTE_NAMES = list(ATTRIBUTES) + NON_EVALUABLE


class AttributeError_(ValueError):
    pass


def coerce_value(name: str, value):
    """Validate a single profile value against the registry. Returns the stored value or raises AttributeError_."""
    spec = ATTRIBUTES.get(name)
    if spec is None:
        raise AttributeError_(f"{name}: unknown attribute")
    if value is None:
        return None
    t = spec["type"]
    if t == "number":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise AttributeError_(f"{name}: must be a number")
        if spec["min"] is not None and value < spec["min"] or spec["max"] is not None and value > spec["max"]:
            raise AttributeError_(f"{name}: out of range")
        return value
    if t == "bool":
        if not isinstance(value, bool):
            raise AttributeError_(f"{name}: must be true or false")
        return value
    if t == "date":
        try:
            return date.fromisoformat(str(value)).isoformat()
        except ValueError as exc:
            raise AttributeError_(f"{name}: must be YYYY-MM-DD") from exc
    if not isinstance(value, str) or not value.strip() or len(value) > 200 or any(c in value for c in "<>\x00"):
        raise AttributeError_(f"{name}: must be non-empty text without < or >")
    value = value.strip()
    if t == "enum" and value not in spec["values"]:
        raise AttributeError_(f"{name}: must be one of {', '.join(spec['values'])}")
    return value


def validate_attributes(attrs: dict) -> dict:
    """Only known attributes are stored; missing keys stay missing (= UNKNOWN), never defaulted."""
    if not isinstance(attrs, dict):
        raise AttributeError_("attributes must be an object")
    out, errors = {}, []
    for k, v in attrs.items():
        if k in ATTRIBUTES and ATTRIBUTES[k]["derived_from"]:
            errors.append(f"{k}: derived from {ATTRIBUTES[k]['derived_from']}, do not set directly")
            continue
        try:
            cv = coerce_value(k, v)
        except AttributeError_ as exc:
            errors.append(str(exc))
            continue
        if cv is not None:
            out[k] = cv
    if errors:
        raise AttributeError_("; ".join(errors))
    return out


def age_on(dob_iso: Optional[str], as_of: date) -> Optional[int]:
    if not dob_iso:
        return None
    try:
        dob = date.fromisoformat(dob_iso)
    except ValueError:
        return None
    if dob > as_of:
        return None
    return as_of.year - dob.year - ((as_of.month, as_of.day) < (dob.month, dob.day))


def resolve_value(attrs: dict, name: str, as_of: date):
    """Returns (value, present). Derived attributes are computed from their base as of the evaluation date."""
    if name == "age":
        if attrs.get("age") is not None:  # never stored directly via API, but tolerate legacy data
            return attrs["age"], True
        a = age_on(attrs.get("date_of_birth"), as_of)
        return a, a is not None
    v = attrs.get(name)
    return v, v is not None


STUDENT_PROFILE_MAP = {k: k for k in ("date_of_birth", "gender", "state", "district", "taluka", "category", "subcategory", "religion",
                                      "annual_family_income", "domicile_maharashtra", "education_level", "course", "institution",
                                      "university", "admission_year", "academic_year", "current_year_of_study", "admission_type",
                                      "previous_exam_percentage", "gap_years", "disability", "disability_percentage", "hostel_resident")}


def from_student_profile(profile: dict) -> dict:
    return {a: profile[k] for k, a in STUDENT_PROFILE_MAP.items() if profile.get(k) is not None}


def registry_payload() -> dict:
    return {"attributes": [{"name": k, **{x: v[x] for x in ("type", "group", "label", "unit", "values", "derived_from", "min", "max")},
                            "operators": sorted(OPS_BY_TYPE[v["type"]])} for k, v in ATTRIBUTES.items()],
            "non_evaluable": NON_EVALUABLE, "beneficiary_types": BENEFICIARY_TYPES}
