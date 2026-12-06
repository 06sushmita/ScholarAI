"""Polite HTTP fetcher for MahaDBT 2.0: robots first, host allow-list, GR block, rate limit, retries."""
import asyncio
import re
import time
import urllib.robotparser
from dataclasses import dataclass, field
from typing import Optional
from urllib.parse import urljoin, urlparse

import httpx

from config import Settings
from utils.source_policy import is_allowed_source, is_gr_link

USER_AGENT = "MaharashtraScholarshipAssistant/0.2 (eligibility research; respectful crawler)"
RETRYABLE_STATUS = {429, 500, 502, 503, 504}
MAX_RETRY_AFTER_SECONDS = 60
MAX_REDIRECTS = 5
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
    content: bytes = b""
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
            headers={"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.9"},
            cookies={"GUEST_LANGUAGE_ID": "en_US"},
            timeout=self._s.mahadbt_timeout_seconds, follow_redirects=False, transport=self._transport,
            proxy=None if self._transport else self._s.mahadbt_proxy_url)
        return self

    async def __aexit__(self, *exc):
        await self._client.aclose()

    async def load_robots(self) -> str:
        """Returns 'parsed' or 'absent'; raises RobotsUnavailable so the caller stops crawling."""
        res = await self._get(f"{self._s.mahadbt_base_url}/robots.txt", check_robots=False)
        if res.error and res.status_code != 404:
            raise RobotsUnavailable(res.error)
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

    async def _follow(self, url: str, check_robots: bool, result: FetchResult):
        """GET with manual redirects: every hop is checked against GR, host and robots rules before it is requested."""
        current, result.redirects = url, []
        for _ in range(MAX_REDIRECTS + 1):
            resp = await self._client.get(current)
            if not resp.is_redirect:
                return resp, current
            nxt = urljoin(current, resp.headers.get("location", ""))
            result.redirects.append(nxt)
            if is_gr_link(nxt):
                return None, "redirect_to_gr_blocked"
            if not is_allowed_source(nxt):
                return None, "redirect_outside_allowed_host"
            if check_robots and not self.robots_allows(nxt):
                return None, "redirect_disallowed_by_robots"
            current = nxt
            await self._throttle()
        return None, "too_many_redirects"

    async def _get(self, url: str, check_robots: bool) -> FetchResult:
        if check_robots and not self.robots_allows(url):
            return FetchResult(url=url, error="disallowed_by_robots", blocked_by_policy=True)
        result = FetchResult(url=url)
        for attempt in range(self._s.mahadbt_max_retries + 1):
            await self._throttle()
            result.attempts = attempt + 1
            try:
                resp, final = await self._follow(url, check_robots, result)
            except httpx.HTTPError as exc:
                result.error, result.retryable = type(exc).__name__, True
                await self._sleep(min(2 ** attempt, 30))
                continue
            if resp is None:
                result.error, result.blocked_by_policy, result.retryable = final, True, False
                result.final_url = result.redirects[-1] if result.redirects else None
                return result
            result.status_code = resp.status_code
            result.final_url = final
            result.content_type = resp.headers.get("content-type")
            result.text = resp.text if "html" in (result.content_type or "") or "text" in (result.content_type or "") else ""
            result.content = resp.content if resp.status_code == 200 else b""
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
            if resp.status_code == 200 and detect_login_wall(result.final_url, result.text):
                result.login_required = True
                result.error = "login_required"
            return result
        return result
