"""Unified scraping engine handling auto-fallback, pagination, robots, and cancellation."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from web_scraper.core.fetcher import (
    DEFAULT_USER_AGENT,
    DynamicFetcher,
    FetchHTTPError,
    FetchResult,
    RobotsChecker,
    StaticFetcher,
)
from web_scraper.core.parser import (
    extract_default_items,
    extract_items,
    extract_next_url,
    looks_like_js_shell,
)
from web_scraper.models import JobLogEntry, PreviewResponse, ScrapeConfig


FALLBACK_HTTP_STATUSES = {403, 406, 429}
MAX_PREVIEW_HTML_CHARS = 1_000_000


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(slots=True)
class ScrapeRunResult:
    """Full output of a completed ScrapeEngine run."""

    items: list[dict[str, Any]]
    item_records: list[tuple[int, dict[str, Any]]]
    pages_crawled: int
    mode_used: str
    logs: list[JobLogEntry] = field(default_factory=list)
    next_page_url: str | None = None
    first_page_html: str = ""
    first_page_url: str = ""


class ScrapeEngine:
    """Orchestrates fetching, parsing, auto JS fallback, and pagination."""

    def __init__(
        self,
        log_callback: Callable[[str, str], None] | None = None,
        cancel_check: Callable[[], bool] | None = None,
    ) -> None:
        self._external_log = log_callback
        self._cancel_check = cancel_check
        self._logs: list[JobLogEntry] = []

    def _log(self, level: str, message: str) -> None:
        entry = JobLogEntry(timestamp=_now_iso(), level=level.upper(), message=message)
        self._logs.append(entry)
        if self._external_log:
            self._external_log(entry.level, entry.message)

    def _check_cancelled(self) -> None:
        if self._cancel_check and self._cancel_check():
            raise asyncio.CancelledError("Scrape job cancelled by user")

    @staticmethod
    def _extract(fetch_result: FetchResult, config: ScrapeConfig) -> list[dict[str, Any]]:
        if len(config.fields) == 0:
            return extract_default_items(
                fetch_result.html,
                fetch_result.final_url,
                captured_apis=fetch_result.captured_apis,
            )
        return extract_items(
            fetch_result.html,
            fetch_result.final_url,
            config.item_selector,
            config.fields,
        )

    async def run(self, config: ScrapeConfig) -> ScrapeRunResult:
        """Execute a full scrape across configured pagination pages."""
        self._logs = []
        is_default_mode = len(config.fields) == 0
        if is_default_mode:
            self._log(
                "INFO",
                "No custom fields specified — running default auto-discovery (images, product links, API/JSON)",
            )

        static_fetcher = StaticFetcher()
        user_agent = config.headers.get(
            "User-Agent", config.headers.get("user-agent", DEFAULT_USER_AGENT)
        )
        robots = RobotsChecker(user_agent=user_agent, timeout_seconds=config.timeout_seconds)

        active_mode = config.mode
        effective_mode = "static" if active_mode in ("static", "auto") else "dynamic"
        visited: set[str] = set()
        seen_default_keys: set[tuple[str, str]] = set()
        current_url: str | None = config.url
        page_num = 1
        all_items: list[dict[str, Any]] = []
        item_records: list[tuple[int, dict[str, Any]]] = []
        pages_crawled = 0
        last_next_url: str | None = None
        first_page_html = ""
        first_page_url = ""

        dynamic_fetcher: DynamicFetcher | None = None
        try:
            if active_mode == "dynamic":
                dynamic_fetcher = DynamicFetcher(config, log_fn=self._log)
                await dynamic_fetcher.__aenter__()

            while current_url and page_num <= config.pagination.max_pages:
                self._check_cancelled()
                if current_url in visited:
                    self._log("INFO", f"Stopping pagination: already visited {current_url}")
                    break
                visited.add(current_url)

                if config.respect_robots:
                    allowed = await robots.can_fetch(current_url)
                    if not allowed:
                        msg = f"Blocked by robots.txt for URL: {current_url}"
                        self._log("ERROR", msg)
                        raise PermissionError(msg)

                self._log("INFO", f"Page {page_num}: fetching {current_url} (mode={effective_mode})")

                if effective_mode == "static":
                    try:
                        fetch_result = await static_fetcher.fetch(current_url, config)
                        page_items = self._extract(fetch_result, config)
                        should_fallback = (
                            active_mode == "auto"
                            and page_num == 1
                            and (
                                len(page_items) == 0
                                or (is_default_mode and looks_like_js_shell(fetch_result.html))
                            )
                        )
                        fallback_reason = (
                            "JS shell detected"
                            if looks_like_js_shell(fetch_result.html)
                            else "Static fetch returned 0 items"
                        )
                    except FetchHTTPError as exc:
                        if (
                            active_mode == "auto"
                            and page_num == 1
                            and exc.status_code in FALLBACK_HTTP_STATUSES
                        ):
                            should_fallback = True
                            fallback_reason = f"Static fetch received HTTP {exc.status_code}"
                        else:
                            raise

                    if should_fallback:
                        self._log(
                            "WARNING",
                            f"{fallback_reason} — falling back to Dynamic JS (Playwright)",
                        )
                        effective_mode = "dynamic"
                        if dynamic_fetcher is None:
                            dynamic_fetcher = DynamicFetcher(config, log_fn=self._log)
                            await dynamic_fetcher.__aenter__()
                        fetch_result = await dynamic_fetcher.fetch(current_url)
                        page_items = self._extract(fetch_result, config)
                else:
                    if dynamic_fetcher is None:
                        dynamic_fetcher = DynamicFetcher(config, log_fn=self._log)
                        await dynamic_fetcher.__aenter__()
                    fetch_result = await dynamic_fetcher.fetch(current_url)
                    page_items = self._extract(fetch_result, config)

                if is_default_mode:
                    deduped_items: list[dict[str, Any]] = []
                    for item in page_items:
                        key = (str(item.get("type") or ""), str(item.get("url") or ""))
                        if key not in seen_default_keys:
                            seen_default_keys.add(key)
                            deduped_items.append(item)
                    page_items = deduped_items

                if page_num == 1:
                    first_page_html = fetch_result.html
                    first_page_url = fetch_result.final_url

                pages_crawled += 1
                self._log(
                    "INFO",
                    f"Page {page_num}: extracted {len(page_items)} items (status={fetch_result.status_code})",
                )
                for item in page_items:
                    all_items.append(item)
                    item_records.append((page_num, item))

                next_url = extract_next_url(
                    fetch_result.html,
                    fetch_result.final_url,
                    config.pagination.next_selector,
                )
                last_next_url = next_url

                if (
                    next_url
                    and next_url not in visited
                    and page_num < config.pagination.max_pages
                ):
                    delay_s = config.pagination.delay_ms / 1000.0
                    if delay_s > 0:
                        await asyncio.sleep(delay_s)
                    current_url = next_url
                    page_num += 1
                else:
                    break
        finally:
            if dynamic_fetcher is not None:
                await dynamic_fetcher.__aexit__(None, None, None)

        self._log(
            "INFO",
            f"Completed: {len(all_items)} items across {pages_crawled} page(s) using {effective_mode} mode",
        )
        return ScrapeRunResult(
            items=all_items,
            item_records=item_records,
            pages_crawled=pages_crawled,
            mode_used=effective_mode,
            logs=list(self._logs),
            next_page_url=last_next_url,
            first_page_html=first_page_html,
            first_page_url=first_page_url,
        )

    @staticmethod
    def _sample_preview_items(
        items: list[dict[str, Any]],
        limit: int,
        is_default_mode: bool,
    ) -> list[dict[str, Any]]:
        if not is_default_mode or len(items) <= limit:
            return items[:limit]

        priority_order = ("product_link", "api_json", "url", "image")
        buckets: dict[str, list[dict[str, Any]]] = {k: [] for k in priority_order}
        other_keys: list[str] = []
        for item in items:
            item_type = str(item.get("type") or "")
            if item_type not in buckets:
                buckets[item_type] = []
                other_keys.append(item_type)
            buckets[item_type].append(item)

        group_order = [*priority_order, *other_keys]
        indices: dict[str, int] = {k: 0 for k in group_order}
        picked_by_group: dict[str, list[dict[str, Any]]] = {k: [] for k in group_order}
        total_picked = 0

        while total_picked < limit:
            progressed = False
            for key in group_order:
                idx = indices[key]
                group = buckets[key]
                if idx < len(group):
                    picked_by_group[key].append(group[idx])
                    indices[key] = idx + 1
                    total_picked += 1
                    progressed = True
                    if total_picked >= limit:
                        break
            if not progressed:
                break

        sampled: list[dict[str, Any]] = []
        for key in group_order:
            sampled.extend(picked_by_group[key])
        return sampled

    async def preview(self, config: ScrapeConfig, limit: int = 5) -> PreviewResponse:
        """Run a single-page preview and return up to `limit` sample items."""
        preview_pagination = config.pagination.model_copy(update={"max_pages": 1})
        preview_config = config.model_copy(update={"pagination": preview_pagination})

        t0 = time.perf_counter()
        result = await self.run(preview_config)
        elapsed_ms = int((time.perf_counter() - t0) * 1000)

        sampled_items = self._sample_preview_items(
            result.items,
            limit,
            is_default_mode=(len(config.fields) == 0),
        )

        raw_html = result.first_page_html or ""
        truncated = len(raw_html) > MAX_PREVIEW_HTML_CHARS
        preview_html = raw_html[:MAX_PREVIEW_HTML_CHARS] if truncated else raw_html

        return PreviewResponse(
            mode_used=result.mode_used,
            total_found=len(result.items),
            items=sampled_items,
            next_page_url=result.next_page_url,
            final_url=result.first_page_url or config.url,
            html=preview_html,
            html_truncated=truncated,
            elapsed_ms=elapsed_ms,
            logs=result.logs,
        )
