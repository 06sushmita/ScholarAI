"""MahaDBT 2.0 source policy: only Details pages / linked docs on the official host, never GRs."""
import re
from urllib.parse import urlparse

MAHADBT2_HOST = "mahadbt2.maharashtra.gov.in"
MAHADBT2_BASE = f"https://{MAHADBT2_HOST}"
GR_HOSTS = {"gr.maharashtra.gov.in"}
_GR_LABEL_RE = re.compile(r"(^|[^a-z])g\.?\s?r\.?s?($|[^a-z])|government\s+resolutions?|शासन\s+निर्णय|शासननिर्णय", re.IGNORECASE)
_GR_PATH_RE = re.compile(r"(^|[/_\-.=])(grs?|g\.r|govt?[-_]?resolutions?|government[-_]?resolutions?)([/_\-.?&=]|$)", re.IGNORECASE)


def is_allowed_source(url: str) -> bool:
    parsed = urlparse(url or "")
    return parsed.scheme == "https" and (parsed.hostname or "").lower() == MAHADBT2_HOST


def is_gr_link(url: str, label: str = "") -> bool:
    parsed = urlparse(url or "")
    host = (parsed.hostname or "").lower()
    target = f"{parsed.path}?{parsed.query}" if parsed.query else parsed.path
    return host in GR_HOSTS or bool(_GR_PATH_RE.search(target)) or bool(_GR_LABEL_RE.search(label or ""))
