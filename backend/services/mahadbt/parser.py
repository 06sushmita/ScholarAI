"""HTML parsers for MahaDBT 2.0 listing and Details pages.

Layouts are not assumed to be uniform: entries are found by their "Details" control,
and Details content is split by whatever headings/labels the page uses. GR links are never followed.
"""
import re
from dataclasses import dataclass, field
from typing import Optional
from urllib.parse import parse_qs, urljoin, urlparse

from bs4 import BeautifulSoup, Tag

from utils.common import normalize_text
from utils.source_policy import is_allowed_source, is_gr_link

DETAILS_LABEL_RE = re.compile(r"^\s*(view\s+)?(scheme\s+)?details?\s*$|^\s*तपशील\s*$|^\s*अधिक\s+माहिती\s*$", re.IGNORECASE)
ACTION_LABEL_RE = re.compile(r"^\s*(?:(?:view\s+)?(?:scheme\s+)?details?|apply(?:\s+now)?|tentative\s+benefits?|g\.?\s*r\.?\s*s?|government\s+resolutions?|शासन\s+निर्णय|अर्ज\s+करा|तपशील)\s*$", re.IGNORECASE)
URL_IN_JS_RE = re.compile(r"['\"]((?:https?://|/)[^'\"]+)['\"]")
DOC_EXT_RE = re.compile(r"\.(pdf|docx?|xlsx?|odt|ods)(\?|#|$)", re.IGNORECASE)
HEADING_TAGS = ["h1", "h2", "h3", "h4", "h5", "h6"]

FIELD_KEYWORDS = {
    "description": ["description", "about", "scheme information", "introduction", "overview", "योजनेची माहिती", "वर्णन"],
    "objectives": ["objective", "purpose", "aim", "उद्देश"],
    "benefits": ["benefit", "amount", "assistance", "stipend", "allowance", "लाभ"],
    "eligibility_criteria": ["eligibility", "eligible", "who can apply", "पात्रता"],
    "income_limits": ["income", "उत्पन्न"],
    "category_requirements": ["caste", "category", "community", "जात", "प्रवर्ग"],
    "education_requirements": ["education", "qualification", "academic", "marks", "percentage", "शैक्षणिक"],
    "course_requirements": ["course", "programme", "program", "अभ्यासक्रम"],
    "domicile_requirements": ["domicile", "resident", "residence", "अधिवास", "रहिवासी"],
    "required_documents": ["document", "certificate", "कागदपत्र"],
    "application_conditions": ["condition", "terms", "rules", "guideline", "अटी", "नियम"],
    "renewal_conditions": ["renewal", "नूतनीकरण"],
    "important_dates": ["date", "deadline", "last date", "schedule", "तारीख", "दिनांक"],
}


@dataclass
class ListingEntry:
    name: str
    department: Optional[str]
    category: Optional[str]
    details_url: Optional[str]
    gr_links_ignored: int = 0
    control_index: Optional[int] = None
    scheme_identifier: Optional[str] = None
    inline_details_html: Optional[str] = None


@dataclass
class DetailsExtraction:
    title: Optional[str]
    sections: list
    fields: dict
    documents: list
    full_text: str
    gr_links_excluded: int = 0
    requires_javascript: bool = False
    status: str = "failed"
    notes: list = field(default_factory=list)


def _text(el) -> str:
    return normalize_text(el.get_text(" ", strip=True)) if el is not None else ""


def _control_url(el: Tag, base_url: str) -> Optional[str]:
    for attr in ("href", "data-href", "data-url", "data-link", "formaction"):
        val = el.get(attr)
        if val and not val.strip().lower().startswith(("javascript:", "#")):
            return urljoin(base_url, val.strip())
    for attr in ("onclick", "href"):
        match = URL_IN_JS_RE.search(el.get(attr) or "")
        if match:
            return urljoin(base_url, match.group(1))
    return None


def _entry_container(control: Tag) -> Tag:
    node = control
    for _ in range(6):
        parent = node.parent
        if parent is None or parent.name in ("body", "html", "[document]"):
            break
        node = parent
        if _scheme_name(node):
            if node.name in ("tr", "li", "article", "section") or "card" in " ".join(node.get("class", [])) or len(_text(node)) > 0:
                return node
    return node


def _scheme_name(container: Tag) -> Optional[str]:
    for sel in ["[data-scheme-name]", ".scheme-name", ".scheme-title", "h1", "h2", "h3", "h4", "h5", "h6", "strong", "b", "td", "span", "p"]:
        for el in container.select(sel):
            name = normalize_text(el.get("data-scheme-name") or _text(el))
            if name and not ACTION_LABEL_RE.match(name) and len(name) >= 4 and not el.find(["a", "button"]):
                return name
    return None


def _labelled(container: Tag, keyword: str) -> Optional[str]:
    attr = container.get(f"data-{keyword}")
    if attr:
        return normalize_text(attr)
    el = container.select_one(f".{keyword}, [class*='{keyword}']")
    if el is not None and _text(el):
        return re.sub(rf"^{keyword}\s*:\s*", "", _text(el), flags=re.IGNORECASE)
    return None


def _department(container: Tag) -> Optional[str]:
    direct = _labelled(container, "department")
    if direct:
        return direct
    for prev in container.find_all_previous(["h2", "h3", "h4", "caption", "legend"] + ["div", "span"], limit=60):
        classes = " ".join(prev.get("class", [])) if isinstance(prev, Tag) else ""
        if prev.name in ("h2", "h3", "h4", "caption", "legend") or "department" in classes or prev.get("data-department"):
            text = normalize_text(prev.get("data-department") or _text(prev))
            if text and not ACTION_LABEL_RE.match(text):
                return text
    return None


def _identifier(container: Tag, control: Tag, url: Optional[str]) -> Optional[str]:
    for el in (control, container):
        for attr in ("data-scheme-id", "data-schemeid", "data-id"):
            if el.get(attr):
                return normalize_text(el.get(attr))
    if url:
        qs = parse_qs(urlparse(url).query)
        for key in ("schemeId", "schemeid", "scheme_id", "SchemeId", "id"):
            if qs.get(key):
                return qs[key][0]
    return None


def control_label(control: Tag) -> str:
    return normalize_text(control.get("value") if control.name == "input" else _text(control)) or normalize_text(control.get("title") or control.get("aria-label"))


MODAL_ID_RE = re.compile(r"openModal\s*\(\s*['\"]([^'\"]+)['\"]\s*\)", re.IGNORECASE)


def _inline_modal_html(soup: BeautifulSoup, control: Tag) -> Optional[str]:
    onclick = control.get("onclick") or ""
    m = MODAL_ID_RE.search(onclick)
    if not m:
        return None
    modal_id = m.group(1).strip()
    if is_gr_link(modal_id, modal_id) or "benefit" in modal_id.lower():
        return None
    modal = soup.find(id=modal_id)
    return str(modal) if modal is not None else None


def _row_fields(container: Tag, control: Tag) -> tuple[Optional[str], Optional[str]]:
    """For 4+ column MahaDBT tables (Department | Category/Note | Scheme Name | Actions), pick exact columns."""
    if container.name != "tr":
        return None, None
    tds = container.find_all("td", recursive=False)
    if len(tds) < 4:
        return None, None
    action_idx = next((i for i, td in enumerate(tds) if control in td.descendants), -1)
    if action_idx < 3:
        return None, None
    name = normalize_text(_text(tds[2]))
    dept = normalize_text(_text(tds[0]))
    if not name or ACTION_LABEL_RE.match(name) or len(name) < 4:
        return None, None
    return name, (dept if dept and not ACTION_LABEL_RE.match(dept) else None)


def parse_listing(html: str, base_url: str) -> list[ListingEntry]:
    soup = BeautifulSoup(html or "", "html.parser")
    entries, seen, ordinal = [], set(), -1
    for control in soup.find_all(["a", "button", "input"]):
        label = control_label(control)
        if not DETAILS_LABEL_RE.match(label or ""):
            continue
        ordinal += 1  # position among Details controls, used to click the same control in a browser
        container = _entry_container(control)
        row_name, row_dept = _row_fields(container, control)
        name = row_name or _scheme_name(container)
        if not name:
            continue
        url = _control_url(control, base_url)
        if url and is_gr_link(url, label):
            url = None
        gr_count = sum(1 for a in container.find_all(["a", "button"]) if is_gr_link(a.get("href") or "", _text(a)))
        department = row_dept or _department(container)
        key = (name.casefold(), (department or "").casefold(), url or f"#control-{ordinal}")
        if key in seen:
            continue
        seen.add(key)
        entries.append(ListingEntry(name=name, department=department, category=_labelled(container, "category"),
                                    details_url=url, gr_links_ignored=gr_count, control_index=ordinal,
                                    scheme_identifier=_identifier(container, control, url),
                                    inline_details_html=_inline_modal_html(soup, control)))
    return entries


def has_static_listing_without_details(html: str) -> bool:
    """True for server-rendered pages (e.g. /farmer) that list schemes or Apply links without Details controls."""
    soup = BeautifulSoup(html or "", "html.parser")
    for tag in soup(["script", "style", "noscript", "nav", "header", "footer"]):
        tag.decompose()
    root = soup.select_one("main, [role=main], article") or soup.body or soup
    if len(_text(root)) < 300:
        return False
    has_list_items = len(root.find_all("li")) >= 2
    has_apply = any(re.search(r"\bapply\b", control_label(el) or "", re.I) for el in root.find_all(["a", "button"]))
    return has_list_items or has_apply


NEXT_LABEL_RE = re.compile(r"^\s*(next|next\s+page|पुढील|→|›|»|>|>>)\s*$", re.IGNORECASE)


def find_next_page(html: str, base_url: str) -> tuple[Optional[str], bool]:
    """Returns (next page URL, has a script-only next control)."""
    soup = BeautifulSoup(html or "", "html.parser")
    js_only = False
    for el in soup.select("a[rel~=next], link[rel~=next]") + soup.find_all(["a", "button"]):
        if el.name != "link" and not ("next" in (el.get("rel") or []) or NEXT_LABEL_RE.match(control_label(el) or "")):
            continue
        if el.has_attr("disabled") or el.get("aria-disabled") == "true" or "disabled" in " ".join(el.get("class", [])):
            continue
        url = _control_url(el, base_url)
        if url and not is_gr_link(url):
            return url, False
        js_only = True
    return None, js_only


CATEGORY_WORDS = re.compile(r"student|विद्यार्थी|farmer|शेतकरी|pension|निवृत्ती|पेन्शन|divyang|दिव्यांग|disab|women|महिला|labou?r|कामगार|welfare|कल्याण|assistance|सहाय्य|beneficiar|लाभार्थी", re.I)
CATEGORY_CONTAINER = re.compile(r"categor|beneficiar|user-?type|tile", re.I)
NON_CATEGORY = re.compile(r"login|log in|sign|register|registration|apply|home|contact|faq|help|about|grievance|track|status|notice|"
                          r"download|privacy|terms|sitemap|logout|language|english|मराठी|लॉगिन|नोंदणी|details?$|तपशील", re.I)


def parse_categories(html: str, base_url: str) -> list[dict]:
    """Scheme categories offered on the homepage, found by wording or category-like containers (not a fixed list)."""
    soup = BeautifulSoup(html or "", "html.parser")
    for tag in soup(["script", "style", "noscript", "footer"]):
        tag.decompose()
    out, seen = [], set()
    for el in soup.find_all(["a", "button"]):
        label = control_label(el)
        url = _control_url(el, base_url)
        if not label or not url or not (3 <= len(label) <= 90) or NON_CATEGORY.search(label) or is_gr_link(url, label):
            continue
        if not is_allowed_source(url) or urlparse(url).path in ("", "/") or DOC_EXT_RE.search(url):
            continue
        in_container = any(CATEGORY_CONTAINER.search(" ".join(p.get("class", [])) + " " + (p.get("id") or ""))
                           for p in [el, *el.parents] if isinstance(p, Tag))
        if not (CATEGORY_WORDS.search(label) or in_container):
            continue
        clean = url.split("#")[0]
        if clean in seen:
            continue
        seen.add(clean)
        out.append({"name": label, "url": clean})
    return out


GENERIC_TITLE = re.compile(r"^(scheme\s+)?details?$|^तपशील$|^mahadbt|^scheme information$", re.I)


SECTION_FIELDS = {"description", "objectives", "benefits", "eligibility_criteria", "income_limits", "required_documents",
                  "application_conditions", "renewal_conditions", "important_dates"}


def title_conflict(title: Optional[str], name: str, other_names: set, full_text: str = "") -> bool:
    """True when the Details page clearly belongs to a different scheme than the one whose button was opened."""
    t, n = normalize_text(title).casefold(), normalize_text(name).casefold()
    if not t or GENERIC_TITLE.search(t) or t == n or set(_classify(t)) & SECTION_FIELDS:  # a section heading such as "Eligibility" is not a scheme name
        return False
    if t in other_names:
        return True
    tw, nw = set(re.findall(r"\w+", t)), set(re.findall(r"\w+", n))
    overlap = len(tw & nw) / max(len(tw | nw), 1)
    return overlap < 0.34 and n not in normalize_text(full_text).casefold()


def _classify(heading: str) -> list[str]:
    h = heading.casefold()
    return [fld for fld, words in FIELD_KEYWORDS.items() if any(w in h for w in words)]


def _sections(root: Tag) -> list[dict]:
    sections, current = [], {"heading": None, "parts": []}
    label_tags = set(HEADING_TAGS) | {"dt", "th"}

    def flush():
        text = normalize_text(" ".join(current["parts"]))
        if text:
            sections.append({"heading": current["heading"], "text": text})

    for el in root.find_all(True):
        is_bold_heading = (
            el.name in ("strong", "b", "label")
            and len(_text(el)) < 120
            and (
                _text(el).endswith(":")
                or (el.parent is not None and el.parent.name == "p" and normalize_text(_text(el.parent)) == normalize_text(_text(el)))
            )
        )
        if el.name in label_tags or is_bold_heading:
            if el.name == "th" and el.find_next_sibling("td") is not None:
                flush()
                current = {"heading": _text(el).rstrip(":"), "parts": [_text(el.find_next_sibling("td"))]}
                continue
            flush()
            current = {"heading": _text(el).rstrip(":").strip(), "parts": []}
            if el.name in ("strong", "b", "label") and el.parent is not None:
                rest = _text(el.parent).replace(_text(el), "", 1)
                if rest:
                    current["parts"].append(rest)
            continue
        if el.name in ("p", "li", "dd", "td", "span", "div") and not el.find(["p", "li", "dd", "td", "div", "table", "ul", "ol"] + HEADING_TAGS):
            if el.find_parent("th") or el.find_previous_sibling("th"):
                continue
            text = _text(el)
            if text and (el.parent is None or el.parent.name not in ("strong", "b", "label")):
                if el.find(["strong", "b", "label"]) and _text(el.find(["strong", "b", "label"])).endswith(":"):
                    continue
                current["parts"].append(text)
    flush()
    return sections


def parse_details(html: str, url: str) -> DetailsExtraction:
    soup = BeautifulSoup(html or "", "html.parser")
    had_scripts = bool(soup.find("script")) or bool(soup.find("noscript"))
    for tag in soup(["script", "style", "noscript", "nav", "header", "footer", "form", "iframe", "svg"]):
        tag.decompose()
    root = soup.select_one("main, [role=main], #scheme-details, .scheme-details, .details, article") or soup.body or soup
    title_el = root.find(["h1", "h2"]) or soup.find("title")
    documents, gr_excluded, seen_urls = [], 0, set()
    for a in root.find_all("a"):
        href = a.get("href")
        if not href or href.startswith(("#", "javascript:", "mailto:")):
            continue
        absolute, label = urljoin(url, href.strip()), _text(a)
        if is_gr_link(absolute, label):
            gr_excluded += 1
            a.decompose()
            continue
        ext = DOC_EXT_RE.search(absolute)
        if ext and absolute not in seen_urls and absolute.startswith("https://"):
            seen_urls.add(absolute)
            documents.append({"title": label or None, "url": absolute, "document_type": ext.group(1).lower()})
    sections = _sections(root)
    fields: dict = {}
    for sec in sections:
        for fld in _classify(sec["heading"] or ""):
            fields.setdefault(fld, []).append({"heading": sec["heading"], "text": sec["text"]})
    full_text = "\n".join(f"{s['heading'] + ': ' if s['heading'] else ''}{s['text']}" for s in sections)
    result = DetailsExtraction(title=_text(title_el) or None, sections=sections, fields=fields, documents=documents,
                               full_text=full_text, gr_links_excluded=gr_excluded)
    if len(full_text) < 80:
        result.requires_javascript = had_scripts
        result.status = "failed"
        result.notes.append("details_content_empty_or_script_rendered" if had_scripts else "details_content_empty")
    elif fields:
        result.status = "extracted"
    else:
        result.status = "partially_extracted"
        result.notes.append("no_recognised_section_headings")
    return result
