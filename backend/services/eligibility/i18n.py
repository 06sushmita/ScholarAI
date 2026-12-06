"""Backend localization templates for deterministic eligibility explanations (en, mr, hi)."""

SUPPORTED_LANGUAGES = ("en", "mr", "hi")

OP_TEXT_I18N = {
    "en": {
        "eq": "equal to", "neq": "not equal to", "lt": "less than", "lte": "at most",
        "gt": "greater than", "gte": "at least", "between": "between", "in": "one of",
        "not_in": "not one of", "is_true": "is yes", "is_false": "is no", "exists": "is provided",
    },
    "mr": {
        "eq": "बरोबर", "neq": "बरोबर नाही", "lt": "पेक्षा कमी", "lte": "कमाल",
        "gt": "पेक्षा जास्त", "gte": "किमान", "between": "दरम्यान", "in": "यापैकी एक",
        "not_in": "यापैकी नाही", "is_true": "होय आहे", "is_false": "नाही आहे", "exists": "दिलेले आहे",
    },
    "hi": {
        "eq": "के बराबर", "neq": "के बराबर नहीं", "lt": "से कम", "lte": "अधिकतम",
        "gt": "से अधिक", "gte": "न्यूनतम", "between": "के बीच", "in": "इनमें से एक",
        "not_in": "इनमें से नहीं", "is_true": "हाँ है", "is_false": "नहीं है", "exists": "दिया गया है",
    },
}

ATTR_LABEL_I18N = {
    "mr": {
        "age": "वय",
        "date_of_birth": "जन्मतारीख",
        "gender": "लिंग",
        "state": "राज्य",
        "district": "जिल्हा",
        "taluka": "तालुका",
        "domicile_maharashtra": "महाराष्ट्र अधिवास",
        "category": "प्रवर्ग / जात",
        "annual_family_income": "वार्षिक कौटुंबिक उत्पन्न",
        "education_level": "शिक्षण स्तर",
        "course": "अभ्यासक्रम",
        "current_year_of_study": "अभ्यासाचे वर्ष",
        "admission_type": "प्रवेश प्रकार (CAP)",
        "previous_exam_percentage": "मागील परीक्षेची टक्केवारी",
        "disability": "दिव्यांग",
        "disability_percentage": "दिव्यांगत्व टक्केवारी",
        "hostel_resident": "वसतिगृह रहिवासी",
    },
    "hi": {
        "age": "आयु",
        "date_of_birth": "जन्म तिथि",
        "gender": "लिंग",
        "state": "राज्य",
        "district": "जिला",
        "taluka": "तालुका",
        "domicile_maharashtra": "महाराष्ट्र अधिवास",
        "category": "श्रेणी / जाति",
        "annual_family_income": "वार्षिक पारिवारिक आय",
        "education_level": "शिक्षा स्तर",
        "course": "पाठ्यक्रम",
        "current_year_of_study": "अध्ययन का वर्ष",
        "admission_type": "प्रवेश प्रकार (CAP)",
        "previous_exam_percentage": "पिछली परीक्षा प्रतिशत",
        "disability": "दिव्यांग",
        "disability_percentage": "दिव्यांगता प्रतिशत",
        "hostel_resident": "छात्रावास निवासी",
    },
}


def attr_label(attribute: str, default_label: str, lang: str = "en") -> str:
    if lang not in ("mr", "hi"):
        return default_label
    return ATTR_LABEL_I18N.get(lang, {}).get(attribute, default_label)


def op_label(operator: str, lang: str = "en") -> str:
    table = OP_TEXT_I18N.get(lang, OP_TEXT_I18N["en"])
    return table.get(operator, operator)


def format_paused_explanation(lang: str = "en") -> str:
    if lang == "mr":
        return "या योजनेचा मूळ मजकूर बदलला आहे; प्रशासकाने पुन्हा पडताळणी करेपर्यंत नियम तात्पुरते थांबवले आहेत."
    if lang == "hi":
        return "इस योजना की स्रोत सामग्री बदल गई है; व्यवस्थापक द्वारा पुनः सत्यापन होने तक नियम अस्थायी रूप से रोके गए हैं।"
    return "This scheme's source content changed; its rules are paused until an administrator re-verifies them. No result is given."


def format_no_rules_explanation(lang: str = "en") -> str:
    if lang == "mr":
        return "या योजनेसाठी अद्याप प्रशासकाने मंजूर केलेले सक्रिय नियम नाहीत, त्यामुळे निकाल दिलेला नाही."
    if lang == "hi":
        return "इस योजना के लिए अभी तक व्यवस्थापक द्वारा स्वीकृत सक्रिय नियम नहीं हैं, इसलिए कोई परिणाम नहीं दिया गया है।"
    return "No administrator-approved active rules exist for this scheme yet, so no result is given."


def format_explanation(status: str, mandatory_count: int, sat: list, unsat: list, unk: list, missing: list, lang: str = "en") -> str:
    if lang == "mr":
        if status == "NOT_ELIGIBLE":
            return f"पात्र नाही: {len(unsat)} अनिवार्य अट(अटी) पूर्ण होत नाहीत — {'; '.join(unsat)}."
        if status == "NEEDS_MORE_INFORMATION" and mandatory_count:
            tail = f" गहाळ माहिती: {', '.join(missing)}." if missing else ""
            return f"अधिक माहिती आवश्यक: {len(unk)} अनिवार्य अट(अटी) तपासता आल्या नाहीत — {'; '.join(unk)}.{tail}"
        if status == "NEEDS_MORE_INFORMATION":
            return "या योजनेसाठी फक्त ऐच्छिक अटी मंजूर आहेत, त्यामुळे पात्रतेची खात्री देता येत नाही."
        return f"पात्र: सर्व {mandatory_count} अनिवार्य अट(अटी) पूर्ण होत आहेत — {'; '.join(sat)}."

    if lang == "hi":
        if status == "NOT_ELIGIBLE":
            return f"पात्र नहीं: {len(unsat)} अनिवार्य शर्त(शर्तें) पूरी नहीं होतीं — {'; '.join(unsat)}."
        if status == "NEEDS_MORE_INFORMATION" and mandatory_count:
            tail = f" अनुपलब्ध जानकारी: {', '.join(missing)}." if missing else ""
            return f"अधिक जानकारी आवश्यक: {len(unk)} अनिवार्य शर्त(शर्तें) जांची नहीं जा सकीं — {'; '.join(unk)}.{tail}"
        if status == "NEEDS_MORE_INFORMATION":
            return "इस योजना के लिए केवल वैकल्पिक शर्तें स्वीकृत हैं, इसलिए पात्रता की पुष्टि नहीं की जा सकती।"
        return f"पात्र: सभी {mandatory_count} अनिवार्य शर्त(शर्तें) पूरी होती हैं — {'; '.join(sat)}."

    if status == "NOT_ELIGIBLE":
        return f"Not eligible: {len(unsat)} mandatory condition(s) are not met — {'; '.join(unsat)}."
    if status == "NEEDS_MORE_INFORMATION" and mandatory_count:
        tail = f" Missing: {', '.join(missing)}." if missing else ""
        return f"More information needed: {len(unk)} mandatory condition(s) could not be checked — {'; '.join(unk)}.{tail}"
    if status == "NEEDS_MORE_INFORMATION":
        return "Only optional conditions are approved for this scheme, so eligibility cannot be confirmed."
    return f"Eligible: all {mandatory_count} mandatory condition(s) are met — {'; '.join(sat)}."
