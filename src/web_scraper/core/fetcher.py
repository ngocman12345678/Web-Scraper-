"""Static (httpx) and Dynamic (Playwright) fetchers with robots.txt support."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx

from web_scraper.models import ScrapeConfig

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)

DEFAULT_STATIC_HEADERS = {
    "User-Agent": DEFAULT_USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "vi-VN,vi;q=0.9,en-US;q=0.8,en;q=0.7",
}

RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


class FetchHTTPError(RuntimeError):
    """Raised when the target site returns an HTTP 4xx/5xx error response."""

    def __init__(self, status_code: int, url: str, action: str = "fetching") -> None:
        self.status_code = status_code
        self.url = url
        if status_code in {403, 429}:
            message = (
                f"HTTP {status_code} while {action} {url}: "
                "Access denied / rate-limited by target site — "
                "trang đích chặn truy cập tự động hoặc yêu cầu xác minh"
            )
        else:
            message = f"HTTP {status_code} while {action} {url}"
        super().__init__(message)


@dataclass(slots=True)
class FetchResult:
    """Result returned by StaticFetcher or DynamicFetcher."""

    url: str
    final_url: str
    status_code: int
    html: str
    mode: Literal["static", "dynamic"]
    captured_apis: list[dict[str, Any]] = field(default_factory=list)


class RobotsChecker:
    """In-memory cached robots.txt checker per scrape run."""

    def __init__(self, user_agent: str = DEFAULT_USER_AGENT, timeout_seconds: float = 10.0) -> None:
        self.user_agent = user_agent
        self.timeout_seconds = timeout_seconds
        self._cache: dict[str, RobotFileParser | None] = {}

    async def can_fetch(self, url: str) -> bool:
        """Return True if robots.txt allows fetching the target URL."""
        parsed = urlparse(url)
        origin = f"{parsed.scheme}://{parsed.netloc}"

        if origin not in self._cache:
            robots_url = f"{origin}/robots.txt"
            parser: RobotFileParser | None = None
            try:
                async with httpx.AsyncClient(
                    follow_redirects=True,
                    timeout=min(self.timeout_seconds, 10.0),
                    headers={"User-Agent": self.user_agent},
                ) as client:
                    resp = await client.get(robots_url)
                    if resp.status_code == 200:
                        rp = RobotFileParser()
                        rp.set_url(robots_url)
                        rp.parse(resp.text.splitlines())
                        parser = rp
            except Exception:
                parser = None
            self._cache[origin] = parser

        rp = self._cache[origin]
        if rp is None:
            return True
        return rp.can_fetch(self.user_agent, url)


class StaticFetcher:
    """Asynchronous HTTP fetcher using httpx with retry and backoff."""

    async def fetch(self, url: str, config: ScrapeConfig) -> FetchResult:
        headers = {**DEFAULT_STATIC_HEADERS, **config.headers}
        last_error: Exception | None = None

        async with httpx.AsyncClient(
            follow_redirects=True,
            timeout=config.timeout_seconds,
            headers=headers,
        ) as client:
            for attempt in range(config.max_retries + 1):
                try:
                    response = await client.get(url)
                    if response.status_code in RETRYABLE_STATUS_CODES and attempt < config.max_retries:
                        await asyncio.sleep(0.5 * (2**attempt))
                        continue

                    if response.status_code >= 400:
                        raise FetchHTTPError(response.status_code, url, action="fetching")

                    return FetchResult(
                        url=url,
                        final_url=str(response.url),
                        status_code=response.status_code,
                        html=response.text,
                        mode="static",
                    )
                except httpx.TransportError as exc:
                    last_error = exc
                    if attempt < config.max_retries:
                        await asyncio.sleep(0.5 * (2**attempt))
                        continue
                    raise RuntimeError(f"Network error while fetching {url}: {exc}") from exc

        raise RuntimeError(f"Failed to fetch {url}: {last_error}")


class DynamicFetcher:
    """Playwright Chromium headless browser fetcher reusing one browser instance."""

    def __init__(
        self,
        config: ScrapeConfig,
        log_fn: Callable[[str, str], None] | None = None,
    ) -> None:
        self.config = config
        self._log_fn = log_fn
        self._playwright = None
        self._browser = None
        self._context = None

    async def __aenter__(self) -> DynamicFetcher:
        from playwright.async_api import async_playwright

        self._playwright = await async_playwright().start()
        self._browser = await self._playwright.chromium.launch(headless=True)

        headers = dict(self.config.headers)
        user_agent = headers.pop("User-Agent", headers.pop("user-agent", DEFAULT_USER_AGENT))
        self._context = await self._browser.new_context(
            user_agent=user_agent,
            extra_http_headers=headers,
        )
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        if self._context is not None:
            await self._context.close()
            self._context = None
        if self._browser is not None:
            await self._browser.close()
            self._browser = None
        if self._playwright is not None:
            await self._playwright.stop()
            self._playwright = None

    async def fetch(self, url: str) -> FetchResult:
        if self._context is None:
            raise RuntimeError("DynamicFetcher must be entered with 'async with'")

        page = await self._context.new_page()
        timeout_ms = int(self.config.timeout_seconds * 1000)
        dyn = self.config.dynamic
        captured_apis: list[dict[str, Any]] = []
        seen_api_urls: set[str] = set()
        pending_tasks: set[asyncio.Task[None]] = set()
        static_exts = (".js", ".css", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".woff", ".woff2", ".ico")

        async def _capture_response(response) -> None:
            try:
                if response.status >= 400:
                    return
                resp_url = response.url
                if resp_url in seen_api_urls:
                    return
                headers = await response.all_headers()
                ctype = (headers.get("content-type") or "").lower()
                rtype = response.request.resource_type
                path_lower = urlparse(resp_url).path.lower()
                is_json_ctype = "json" in ctype
                if path_lower.endswith(static_exts) and not is_json_ctype:
                    return
                is_api_url = (
                    "/api/" in path_lower
                    or "/graphql" in path_lower
                    or "/wp-json/" in path_lower
                    or path_lower.endswith(".json")
                )
                if not (is_json_ctype or rtype in {"xhr", "fetch"} or is_api_url):
                    return

                seen_api_urls.add(resp_url)
                preview = ""
                try:
                    body_text = await response.text()
                    preview = " ".join(body_text.split())[:400]
                except Exception:
                    preview = ""

                captured_apis.append(
                    {
                        "url": resp_url,
                        "status": response.status,
                        "content_type": ctype.split(";", 1)[0].strip(),
                        "resource_type": rtype,
                        "preview": preview,
                    }
                )
            except Exception:
                return

        def _on_response(response) -> None:
            task = asyncio.create_task(_capture_response(response))
            pending_tasks.add(task)
            task.add_done_callback(pending_tasks.discard)

        page.on("response", _on_response)
        try:
            try:
                response = await page.goto(url, wait_until=dyn.wait_until, timeout=timeout_ms)
            except Exception as nav_exc:
                if dyn.wait_until == "networkidle" and "Timeout" in str(nav_exc):
                    if self._log_fn:
                        self._log_fn(
                            "WARNING",
                            f"networkidle timed out on {url}; retrying with domcontentloaded",
                        )
                    response = await page.goto(
                        url, wait_until="domcontentloaded", timeout=timeout_ms
                    )
                else:
                    raise
            status_code = response.status if response else 200

            if dyn.wait_for_selector:
                try:
                    await page.wait_for_selector(dyn.wait_for_selector, timeout=timeout_ms)
                except Exception as exc:
                    if self._log_fn:
                        self._log_fn(
                            "WARNING",
                            f"Timed out waiting for selector '{dyn.wait_for_selector}' on {url}: {exc}",
                        )

            if dyn.scroll_to_bottom:
                for _ in range(dyn.scroll_steps):
                    await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                    await page.wait_for_timeout(300)

            if dyn.extra_wait_ms > 0:
                await page.wait_for_timeout(dyn.extra_wait_ms)

            if pending_tasks:
                try:
                    await asyncio.wait_for(
                        asyncio.gather(*list(pending_tasks), return_exceptions=True),
                        timeout=2.0,
                    )
                except asyncio.TimeoutError:
                    pass

            html = await page.content()
            final_url = page.url
            if status_code >= 400:
                raise FetchHTTPError(status_code, url, action="rendering")

            return FetchResult(
                url=url,
                final_url=final_url,
                status_code=status_code,
                html=html,
                mode="dynamic",
                captured_apis=captured_apis,
            )
        finally:
            await page.close()
