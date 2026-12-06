"""Headless-browser rendering for MahaDBT pages that only show content after JavaScript runs.

Used only when a normal fetch cannot see the content. Every browser request passes the same
policy as the HTTP fetcher: MahaDBT 2.0 host only, robots.txt, never GR. No CAPTCHA/login bypass.
"""
import asyncio
import logging
from dataclasses import dataclass
from typing import Callable, Optional

from services.mahadbt.http_client import detect_login_wall
from services.mahadbt.parser import DETAILS_LABEL_RE, NEXT_LABEL_RE
from utils.source_policy import is_allowed_source, is_gr_link

logger = logging.getLogger("app.browser")
MIN_TEXT = 80
_FIND_JS = """([pattern, mark]) => {
  const re = new RegExp(pattern, 'i');
  const label = (el) => ((el.tagName === 'INPUT' ? el.value : el.innerText) || el.title || el.getAttribute('aria-label') || '').trim();
  const els = Array.from(document.querySelectorAll('a,button,input')).filter((el) => re.test(label(el)));
  els.forEach((el, i) => el.setAttribute(mark, String(i)));
  return els.length;
}"""
_DIALOG_JS = """() => {
  const sel = '[role=dialog], dialog[open], .modal.show, .modal.in, .modal[style*="block"], .popup, .details-panel';
  const d = Array.from(document.querySelectorAll(sel)).filter((e) => e.offsetParent !== null || e.tagName === 'DIALOG').pop();
  return d ? '<html><body>' + d.outerHTML + '</body></html>' : null;
}"""


@dataclass
class RenderResult:
    url: str
    final_url: Optional[str] = None
    html: str = ""
    error: Optional[str] = None
    login_required: bool = False

    @property
    def ok(self) -> bool:
        return self.error is None and not self.login_required


class BrowserUnavailable(Exception):
    pass


class BrowserRenderer:
    """route_handler (tests only) serves simulated responses: fn(url) -> (status, content_type, body, headers)."""

    def __init__(self, settings, robots_allows: Callable[[str], bool], sleep=asyncio.sleep, route_handler=None):
        self._s, self._robots_allows, self._sleep, self._route_handler = settings, robots_allows, sleep, route_handler
        self._pw = self._browser = None
        self.renders = 0

    @property
    def available(self) -> bool:
        return bool(self._s.mahadbt_browser_enabled and (self._s.mahadbt_browser_path or self._route_handler))

    async def _ensure(self):
        if self._browser is not None:
            return
        if not self.available:
            raise BrowserUnavailable("browser_rendering_unavailable")
        from playwright.async_api import async_playwright
        self._pw = await async_playwright().start()
        kwargs = {"headless": True, "args": ["--no-sandbox", "--disable-dev-shm-usage"]}
        if self._s.mahadbt_browser_path:
            kwargs["executable_path"] = self._s.mahadbt_browser_path
        if self._s.mahadbt_proxy_url:
            from urllib.parse import urlsplit
            u = urlsplit(self._s.mahadbt_proxy_url)
            kwargs["proxy"] = {"server": f"{u.scheme}://{u.hostname}:{u.port}", "username": u.username or "", "password": u.password or ""}
        self._browser = await self._pw.chromium.launch(**kwargs)

    async def close(self):
        if self._browser is not None:
            await self._browser.close()
        if self._pw is not None:
            await self._pw.stop()
        self._browser = self._pw = None

    async def _route(self, route):
        url = route.request.url
        if url.startswith("data:"):
            return await route.continue_()
        if is_gr_link(url) or not is_allowed_source(url) or not self._robots_allows(url):
            return await route.abort("blockedbyclient")
        if self._route_handler is None:
            return await route.continue_()
        status, ctype, body, headers = self._route_handler(url)
        await route.fulfill(status=status, content_type=ctype, body=body, headers=headers)

    async def _new_page(self):
        await self._ensure()
        ctx = await self._browser.new_context(
            user_agent="MaharashtraScholarshipAssistant/0.2 (eligibility research; respectful crawler)",
            locale="en-US",
        )
        await ctx.add_cookies([{"name": "GUEST_LANGUAGE_ID", "value": "en_US", "url": self._s.mahadbt_base_url}])
        await ctx.route("**/*", self._route)
        return ctx, await ctx.new_page()

    async def _settle(self, page):
        timeout = self._s.mahadbt_render_timeout_seconds * 1000
        try:
            await page.wait_for_load_state("networkidle", timeout=timeout)
        except Exception:
            pass
        try:  # wait until real text is on the page, not just a loading shell
            await page.wait_for_function(f"document.body && document.body.innerText.trim().length >= {MIN_TEXT}", timeout=timeout / 2)
        except Exception:
            pass

    async def _goto(self, page, url) -> Optional[str]:
        if is_gr_link(url) or not is_allowed_source(url) or not self._robots_allows(url):
            return "blocked_by_policy"
        await self._sleep(self._s.mahadbt_request_interval_seconds)
        try:
            resp = await page.goto(url, wait_until="domcontentloaded", timeout=self._s.mahadbt_render_timeout_seconds * 1000)
        except Exception as exc:
            return f"browser_navigation_failed ({type(exc).__name__})"
        if resp is not None and resp.status != 200:
            return f"http_{resp.status}"
        await self._settle(page)
        return None

    async def _result(self, url, page, html=None) -> RenderResult:
        html = html if html is not None else await page.content()
        self.renders += 1
        res = RenderResult(url=url, final_url=page.url, html=html)
        if detect_login_wall(page.url, html):
            res.login_required, res.error = True, "login_required"
        return res

    async def render(self, url: str) -> RenderResult:
        ctx, page = await self._new_page()
        try:
            err = await self._goto(page, url)
            return RenderResult(url=url, final_url=page.url, error=err) if err else await self._result(url, page)
        finally:
            await ctx.close()

    async def _click_next(self, page) -> bool:
        count = await page.evaluate(_FIND_JS, [NEXT_LABEL_RE.pattern, "data-msea-next"])
        for i in range(count):
            el = page.locator(f'[data-msea-next="{i}"]')
            if await el.is_enabled() and await el.get_attribute("aria-disabled") != "true":
                before = await page.content()
                await self._sleep(self._s.mahadbt_request_interval_seconds)
                await el.click()
                await self._settle(page)
                return await page.content() != before
        return False

    async def listing_pages(self, url: str, max_pages: int) -> tuple[list[RenderResult], Optional[str]]:
        """Renders a listing and follows its Next control; returns one result per page."""
        ctx, page = await self._new_page()
        try:
            err = await self._goto(page, url)
            if err:
                return [], err
            pages = [await self._result(url, page)]
            while len(pages) < max_pages and pages[-1].ok and await self._click_next(page):
                pages.append(await self._result(url, page))
            return pages, None
        finally:
            await ctx.close()

    async def open_details(self, listing_url: str, page_no: int, control_index: int) -> RenderResult:
        """Opens the listing, moves to page_no and clicks that scheme's own Details control."""
        ctx, page = await self._new_page()
        try:
            err = await self._goto(page, listing_url)
            if err:
                return RenderResult(url=listing_url, error=err)
            for _ in range(page_no - 1):
                if not await self._click_next(page):
                    return RenderResult(url=listing_url, error="listing_page_not_reachable")
            count = await page.evaluate(_FIND_JS, [DETAILS_LABEL_RE.pattern, "data-msea-details"])
            if control_index >= count:
                return RenderResult(url=listing_url, error="details_control_not_found")
            before_url, before_pages = page.url, len(ctx.pages)
            await self._sleep(self._s.mahadbt_request_interval_seconds)
            await page.locator(f'[data-msea-details="{control_index}"]').click()
            await page.wait_for_timeout(500)
            target = ctx.pages[-1] if len(ctx.pages) > before_pages else page
            await self._settle(target)
            if target is page and page.url == before_url:
                dialog = await page.evaluate(_DIALOG_JS)
                if not dialog:  # never fall back to the whole listing page: that would mix schemes
                    return RenderResult(url=listing_url, final_url=page.url, error="details_content_not_opened")
                return await self._result(listing_url, page, dialog)
            if is_gr_link(target.url) or not is_allowed_source(target.url):
                return RenderResult(url=listing_url, final_url=target.url, error="details_redirect_blocked")
            return await self._result(listing_url, target)
        finally:
            await ctx.close()
