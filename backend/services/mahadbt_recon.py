"""Phase 0 reconnaissance probe for MahaDBT 2.0 (no extraction, no GRs).

Checks robots.txt and reachability of public listing pages politely.
"""
import time
import urllib.robotparser
from datetime import datetime, timezone

import httpx

from utils.source_policy import MAHADBT2_BASE, is_allowed_source

USER_AGENT = "MaharashtraScholarshipAssistant/0.1 (research; respectful crawler)"
PROBE_PATHS = ("/", "/college-student", "/school-student")
REQUEST_INTERVAL_SECONDS = 3
TIMEOUT_SECONDS = 20


def robots_allows(robots_txt: str, url: str) -> bool:
    parser = urllib.robotparser.RobotFileParser()
    parser.parse(robots_txt.splitlines())
    return parser.can_fetch(USER_AGENT, url)


def _fetch(client: httpx.Client, url: str) -> dict:
    try:
        resp = client.get(url)
        return {"url": url, "status_code": resp.status_code, "content_type": resp.headers.get("content-type"),
                "bytes": len(resp.content), "error": None, "body": resp.text}
    except httpx.HTTPError as exc:
        return {"url": url, "status_code": None, "content_type": None, "bytes": 0, "error": type(exc).__name__, "body": ""}


def run_probe() -> dict:
    report = {"portal": MAHADBT2_BASE, "started_at": datetime.now(timezone.utc).isoformat(), "robots": None, "pages": []}
    with httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT_SECONDS, follow_redirects=True) as client:
        robots = _fetch(client, f"{MAHADBT2_BASE}/robots.txt")
        report["robots"] = {k: v for k, v in robots.items() if k != "body"}
        for path in PROBE_PATHS:
            url = f"{MAHADBT2_BASE}{path}"
            if not is_allowed_source(url):
                continue
            if robots["status_code"] == 200 and not robots_allows(robots["body"], url):
                report["pages"].append({"url": url, "skipped": "disallowed_by_robots"})
                continue
            time.sleep(REQUEST_INTERVAL_SECONDS)
            page = _fetch(client, url)
            page["mentions_details"] = "details" in page.pop("body").lower()
            report["pages"].append(page)
    report["reachable"] = any(p.get("status_code") == 200 for p in report["pages"])
    report["finished_at"] = datetime.now(timezone.utc).isoformat()
    return report
