"""Polite HTTP fetcher for MahaDBT 2.0: robots first, host allow-list, GR block, rate limit, retries."""
import asyncio
import re
import time
import urllib.robotparser
from dataclasses import dataclass, field
from typing import Optional
from urllib.parse import urlparse

import httpx

from config import Settings
from utils.source_policy import is_allowed_source, is_gr_link

USER_AGENT = "MaharashtraScholarshipAssistant/0.2 (eligibility research; respectful crawler)"
RETRYABLE_STATUS = {429, 500, 502, 503, 504}
MAX_RETRY_AFTER_SECONDS = 60
_LOGIN_PATH_RE = re.compile(r"(login|signin|sign-in|logon|auth)", re.IGNORECASE)
_PASSWORD_INPUT_RE = re.compile(r"<input[^>]+type=[\"']?password", re.IGNORECASE)
_CAPTCHA_RE = re.compile(r"captcha", re.IGNORECASE)


@dataclass
class FetchResult:
    url: str
    final_url: Optional[str] = None
    status_code: Optional[int] = None
    content_type: Optional[str] = None
    text: str = ""
    error: Optional[str] = None
    attempts: int = 0
    login_required: bool = False
    blocked_by_policy: bool = False
    retryable: bool = False
    redirects: list = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.error is None and self.status_code == 200 and not self.login_required


class RobotsUnavailable(Exception):
    pass


def detect_login_wall(final_url: str, html: str) -> bool:
    path = urlparse(final_url or "").path
    return bool(_LOGIN_PATH_RE.search(path)) or bool(_PASSWORD_INPUT_RE.search(html or "")) or (
        bool(_CAPTCHA_RE.search(html or "")) and len(html or "") < 20000)


class PoliteFetcher:
    def __init__(self, settings: Settings, transport: Optional[httpx.AsyncBaseTransport] = None, sleep=asyncio.sleep):
        self._s = settings
        self._transport = transport
        self._sleep = sleep
        self._robots: Optional[urllib.robotparser.RobotFileParser] = None
        self._last_request = 0.0
        self.rate_limited = False

    async def __aenter__(self):
        self._client = httpx.AsyncClient(
            headers={"User-Agent": USER_AGENT, "Accept-Language": "en-IN,en;q=0.9"},
            timeout=self._s.mahadbt_timeout_seconds, follow_redirects=True, transport=self._transport)
        return self

    async def __aexit__(self, *exc):
        await self._client.aclose()

    async def load_robots(self) -> str:
        """Returns 'parsed' or 'absent'; raises RobotsUnavailable so the caller stops crawling."""
        res = await self._get(f"{self._s.mahadbt_base_url}/robots.txt", check_robots=False)
        parser = urllib.robotparser.RobotFileParser()
        if res.status_code == 200:
            parser.parse(res.text.splitlines())
            self._robots = parser
            return "parsed"
        if res.status_code == 404:
            parser.parse([])
            self._robots = parser
            return "absent"
        raise RobotsUnavailable(res.error or f"HTTP {res.status_code}")

    def robots_allows(self, url: str) -> bool:
        return self._robots is not None and self._robots.can_fetch(USER_AGENT, url)

    async def fetch(self, url: str, label: str = "") -> FetchResult:
        if is_gr_link(url, label):
            return FetchResult(url=url, error="gr_link_blocked", blocked_by_policy=True)
        if not is_allowed_source(url):
            return FetchResult(url=url, error="outside_allowed_host", blocked_by_policy=True)
        if self.rate_limited:
            return FetchResult(url=url, error="stopped_after_rate_limit", retryable=True)
        return await self._get(url, check_robots=True)

    async def _throttle(self):
        wait = self._s.mahadbt_request_interval_seconds - (time.monotonic() - self._last_request)
        if wait > 0:
            await self._sleep(wait)
        self._last_request = time.monotonic()

    async def _get(self, url: str, check_robots: bool) -> FetchResult:
        if check_robots and not self.robots_allows(url):
            return FetchResult(url=url, error="disallowed_by_robots", blocked_by_policy=True)
        result = FetchResult(url=url)
        for attempt in range(self._s.mahadbt_max_retries + 1):
            await self._throttle()
            result.attempts = attempt + 1
            try:
                resp = await self._client.get(url)
            except httpx.HTTPError as exc:
                result.error, result.retryable = type(exc).__name__, True
                await self._sleep(min(2 ** attempt, 30))
                continue
            result.status_code = resp.status_code
            result.final_url = str(resp.url)
            result.redirects = [str(r.url) for r in resp.history]
            result.content_type = resp.headers.get("content-type")
            result.text = resp.text if "html" in (result.content_type or "") or "text" in (result.content_type or "") else ""
            if resp.status_code in RETRYABLE_STATUS:
                result.error, result.retryable = f"http_{resp.status_code}", True
                if resp.status_code == 429:
                    retry_after = resp.headers.get("retry-after", "")
                    delay = int(retry_after) if retry_after.isdigit() else 2 ** (attempt + 2)
                    if delay > MAX_RETRY_AFTER_SECONDS or attempt == self._s.mahadbt_max_retries:
                        self.rate_limited = True
                        return result
                    await self._sleep(delay)
                else:
                    await self._sleep(min(2 ** attempt, 30))
                continue
            result.retryable = False
            result.error = None if resp.status_code == 200 else f"http_{resp.status_code}"
            if resp.status_code == 200 and (
                    (result.final_url != url and not is_allowed_source(result.final_url)) or detect_login_wall(result.final_url, result.text)):
                result.login_required = True
                result.error = "login_required"
            return result
        return result
