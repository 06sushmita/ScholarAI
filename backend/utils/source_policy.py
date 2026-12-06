"""MahaDBT 2.0 source policy: only Details pages / linked docs on the official host, never GRs."""
import re
from urllib.parse import urlparse

MAHADBT2_HOST = "mahadbt2.maharashtra.gov.in"
MAHADBT2_BASE = f"https://{MAHADBT2_HOST}"
GR_HOSTS = {"gr.maharashtra.gov.in"}
_GR_LABEL_RE = re.compile(r"^\s*(g\.?\s*r\.?\s*s?|government\s+resolutions?|शासन\s+निर्णय)\s*$", re.IGNORECASE)


def is_allowed_source(url: str) -> bool:
    parsed = urlparse(url or "")
    return parsed.scheme == "https" and (parsed.hostname or "").lower() == MAHADBT2_HOST


def is_gr_link(url: str, label: str = "") -> bool:
    host = (urlparse(url or "").hostname or "").lower()
    return host in GR_HOSTS or bool(_GR_LABEL_RE.match(label or ""))
