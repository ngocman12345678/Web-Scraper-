"""Multi-genre discovery, cross-genre AND/NOT intersection crawler, and local multi-tag filter."""

from __future__ import annotations

import asyncio
import re
import time
from typing import Any
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlunparse

from bs4 import BeautifulSoup, Tag

from web_scraper.core.fetcher import (
    DEFAULT_USER_AGENT,
    DynamicFetcher,
    FetchHTTPError,
    FetchResult,
    RobotsChecker,
    StaticFetcher,
)
from web_scraper.core.parser import (
    _UTILITY_PATH_RE,
    _extract_best_img_url,
    extract_default_items,
    looks_like_js_shell,
)
from web_scraper.models import (
    GenreCrawlStat,
    GenreDiscoverRequest,
    GenreDiscoverResponse,
    GenreIntersectRequest,
    GenreIntersectResponse,
    GenreItem,
    ScrapeConfig,
    TagStat,
)

FALLBACK_HTTP_STATUSES = {403, 406, 429}

# Matches common Vietnamese & global comic/novel/book genre URLs:
# e.g. /the-loai/hanh-dong, /tim-truyen/chuyen-sinh, /genre/fantasy, /catalogue/category/books/travel_2/index.html
_GENRE_URL_RE = re.compile(
    r"(?:"
    r"/(?:the-loai|theloai|loai-truyen|genres?|categories|category|tags?|danh-muc)/[^/?#]+"
    r"|/catalogue/category/books/[^/?#]+"
    r"|/tim-truyen/[a-z0-9][a-z0-9_-]+"
    r"|[?&](?:genre|genres|the-loai|theloai|category|tag)=[^&#]+"
    r")",
    re.IGNORECASE,
)

_GENRE_CONTAINER_RE = re.compile(
    r"(?:genre|genres|the-loai|theloai|category|categories|tag-list|megamenu|nav-category|list-cat)",
    re.IGNORECASE,
)

_GENRE_TOGGLE_LABEL_RE = re.compile(
    r"^(?:thể\s*loại|the\s*loai|genres?|categories|danh\s*mục\s*thể\s*loại)$",
    re.IGNORECASE,
)

# Exclude individual story/product/article detail pages & sort-variant links from genre discovery
_NON_GENRE_URL_RE = re.compile(
    r"(?:"
    r"/(?:nhap-vai|truyen-tranh|truyen|doc-truyen|story|stories|novel|comic|manga|chapter|chuong|blog|news|tin-tuc|product|products|san-pham)/[^/?#]+"
    r"|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
    r"|[?&](?:sort|order|orderby)="
    r")",
    re.IGNORECASE,
)

_SKIP_GENRE_NAMES = {
    "tất cả",
    "tat ca",
    "all",
    "books",
    "trang chủ",
    "trang chu",
    "home",
    "thể loại",
    "the loai",
    "danh mục",
    "danh muc",
    "categories",
    "genres",
    "xem thêm",
    "xem tất cả",
    "mới cập nhật",
    "mới nhất",
    "đề xuất",
    "chơi nhiều",
    "truyện mới",
    "top tuần",
    "top tháng",
    "top ngày",
    "bảng xếp hạng",
    "lịch sử",
    "theo dõi",
    "tìm truyện",
    "đăng nhập",
    "đăng ký",
    "đăng xuất",
    "login",
    "register",
}

_TRAILING_COUNT_RE = re.compile(r"\s*[\(\[\{]\s*\d+\s*[\)\]\}]\s*$")
_CHAPTER_RE = re.compile(r"(?:chapter|chương|chuong|chap|tập|tap)\s*[\d.]+", re.IGNORECASE)
_INLINE_GENRE_TEXT_RE = re.compile(
    r"(?:thể\s*loại|the\s*loai|genres?|categories|tags?)\s*:\s*([^\n\r|]+)",
    re.IGNORECASE,
)

_AUTO_NEXT_SELECTORS = (
    'a[rel="next"]',
    "li.next a",
    "a.next",
    ".pagination li.active + li a",
    ".pagination strong + a",
    ".pager .next a",
    ".wp-pagenavi a.nextpostslink",
    'a[aria-label*="Next" i]',
    'a[title*="Next" i]',
    'a[title*="Trang sau" i]',
)

_TAG_FIELD_KEYS = (
    "genres",
    "tags",
    "the_loai",
    "theloai",
    "category",
    "categories",
    "genre",
    "tag",
)


def _clean_text(value: str | None) -> str:
    if not value:
        return ""
    return " ".join(value.split())


def _normalize_tag_key(tag: str) -> str:
    return _clean_text(tag).casefold()


def normalize_url_key(url: str) -> str:
    """Normalize an item/genre URL for reliable cross-page deduplication and intersection."""
    parsed = urlparse(url.strip())
    path = parsed.path or "/"
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")
    # Preserve meaningful non-tracking query params
    kept_qs = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if k.lower() not in {"utm_source", "utm_medium", "utm_campaign", "ref", "fbclid"}
    ]
    query_str = urlencode(sorted(kept_qs))
    return urlunparse((parsed.scheme.lower(), parsed.netloc.lower(), path, "", query_str, ""))


def _clean_genre_name(raw: str) -> str:
    cleaned = _TRAILING_COUNT_RE.sub("", _clean_text(raw)).strip(" -•·|/→←↑↓»›<>")
    return cleaned


def _find_labeled_genre_containers(soup: BeautifulSoup) -> set[int]:
    """Find dropdown/sidebar containers whose heading or toggle button says 'Thể loại' / 'Genres'."""
    container_ids: set[int] = set()
    for el in soup.find_all(["a", "button", "span", "div", "h2", "h3", "h4", "label"]):
        # Only inspect compact label elements (not huge wrappers)
        if len(el.find_all(True)) > 3:
            continue
        label_txt = _clean_genre_name(el.get_text(" ", strip=True))
        if not _GENRE_TOGGLE_LABEL_RE.match(label_txt):
            continue
        parent = el.parent
        if isinstance(parent, Tag) and parent.name not in {"body", "html", "nav", "header"}:
            container_ids.add(id(parent))
        for sib in el.find_next_siblings(["ul", "div", "ol", "table"], limit=2):
            container_ids.add(id(sib))
    return container_ids


def extract_genre_links(html: str, base_url: str) -> list[GenreItem]:
    """Auto-discover genre/category links from a comic, novel, or catalog page."""
    soup = BeautifulSoup(html, "lxml")
    base_parsed = urlparse(base_url)
    base_host = base_parsed.netloc.lower()
    labeled_containers = _find_labeled_genre_containers(soup)

    discovered: list[GenreItem] = []
    seen_urls: set[str] = set()
    seen_names: set[str] = set()

    for anchor in soup.find_all("a", href=True):
        href = anchor.get("href")
        if isinstance(href, list):
            href = href[0] if href else ""
        href_str = str(href).strip()
        if not href_str or href_str.lower().startswith(("javascript:", "mailto:", "tel:", "#")):
            continue

        resolved = urljoin(base_url, href_str)
        parsed = urlparse(resolved)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            continue
        if base_host and parsed.netloc.lower() != base_host:
            continue
        if _UTILITY_PATH_RE.match(parsed.path or "/"):
            continue

        # Skip pagination links inside genre menus
        if re.search(r"(?:[?&]page=\d+|/page-\d+|/page/\d+)", resolved, re.IGNORECASE):
            continue

        path_and_query = f"{parsed.path}?{parsed.query}" if parsed.query else parsed.path
        if _NON_GENRE_URL_RE.search(path_and_query):
            continue
        url_is_genre = bool(_GENRE_URL_RE.search(path_and_query))

        in_genre_container = False
        if not url_is_genre:
            for parent in anchor.parents:
                if not isinstance(parent, Tag):
                    continue
                if parent.name in {"body", "html"}:
                    break
                if id(parent) in labeled_containers:
                    in_genre_container = True
                    break
                cls_id = " ".join([*(parent.get("class") or []), str(parent.get("id") or "")])
                if _GENRE_CONTAINER_RE.search(cls_id):
                    in_genre_container = True
                    break

        if not (url_is_genre or in_genre_container):
            continue

        raw_name = anchor.get_text(" ", strip=True) or str(anchor.get("title") or "")
        name = _clean_genre_name(raw_name)
        if not name or len(name) > 50 or len(name) < 2:
            continue
        if name.casefold() in _SKIP_GENRE_NAMES:
            continue
        if name.isdigit():
            continue

        norm_url = normalize_url_key(resolved)
        name_key = _normalize_tag_key(name)
        if norm_url in seen_urls or name_key in seen_names:
            continue

        seen_urls.add(norm_url)
        seen_names.add(name_key)
        discovered.append(GenreItem(name=name, url=resolved))

    return discovered


def detect_next_page_url(html: str, base_url: str) -> str | None:
    """Automatically detect the next pagination URL on a genre/catalog page."""
    soup = BeautifulSoup(html, "lxml")

    for sel in _AUTO_NEXT_SELECTORS:
        el = soup.select_one(sel)
        if el is not None and el.get("href"):
            href = el.get("href")
            if isinstance(href, list):
                href = href[0] if href else ""
            href_str = str(href).strip()
            if href_str and not href_str.startswith(("javascript:", "#")):
                return urljoin(base_url, href_str)

    for container in soup.select(".pagination, .pager, .page-numbers, nav[aria-label*='page' i]"):
        for anchor in container.find_all("a", href=True):
            txt = _clean_text(anchor.get_text(" ", strip=True)).lower()
            if txt in {"›", "»", ">", "next", "trang sau", "tiếp", "sau"}:
                href = anchor.get("href")
                if isinstance(href, list):
                    href = href[0] if href else ""
                href_str = str(href).strip()
                if href_str and not href_str.startswith(("javascript:", "#")):
                    return urljoin(base_url, href_str)

    return None


def _extract_card_metadata(soup: BeautifulSoup, base_url: str) -> dict[str, dict[str, Any]]:
    """Extract extra per-story metadata (chapter, thumbnail, inline genres) keyed by normalized URL."""
    meta_by_url: dict[str, dict[str, Any]] = {}
    base_host = urlparse(base_url).netloc.lower()

    card_candidates = soup.select(
        "article.product_pod, article.product-card, div.item, div.product-card, "
        "div.book-item, div.story-item, li.story-item, .list-stories .item, .items .item"
    )
    if not card_candidates:
        # Support modern Tailwind/CSS-grid cards (direct grid children containing a link + image)
        grid_cards = [
            el
            for el in soup.select('div[class*="grid"] > div, section[class*="grid"] > div')
            if el.find("a", href=True) and el.find("img")
        ]
        card_candidates = grid_cards or soup.select("article, .card, .item, li")

    for card in card_candidates:
        # Ignore site-wide chrome (header/footer/nav)
        if any(
            isinstance(p, Tag) and p.name in {"header", "footer", "nav"}
            for p in card.parents
        ):
            continue
        # Find primary story anchor inside card
        primary_url: str | None = None
        primary_title = ""
        for a in card.find_all("a", href=True):
            href = a.get("href")
            if isinstance(href, list):
                href = href[0] if href else ""
            href_s = str(href).strip()
            if not href_s or href_s.startswith(("javascript:", "mailto:", "tel:", "#")):
                continue
            resolved = urljoin(base_url, href_s)
            resolved_parsed = urlparse(resolved)
            if base_host and resolved_parsed.netloc.lower() != base_host:
                continue
            resolved_path = resolved_parsed.path or "/"
            if resolved_path == "/":
                continue
            if _GENRE_URL_RE.search(resolved_path) or _UTILITY_PATH_RE.match(resolved_path):
                continue
            if re.match(r"^/(?:blog|news|tin-tuc)(?:/|$)", resolved_path, re.IGNORECASE):
                continue
            if _CHAPTER_RE.search(_clean_text(a.get_text(" ", strip=True))):
                continue
            primary_url = resolved
            primary_title = _clean_text(
                str(a.get("title") or "") or a.get_text(" ", strip=True)
            )
            if primary_title:
                break

        if not primary_url:
            continue

        norm_key = normalize_url_key(primary_url)
        card_text = card.get_text("\n", strip=True)

        chapter = ""
        chap_match = _CHAPTER_RE.search(card_text)
        if chap_match:
            chapter = _clean_text(chap_match.group(0))

        image_url = ""
        img_el = card.find("img")
        if img_el is not None:
            image_url = _extract_best_img_url(img_el, base_url) or ""
            if not primary_title:
                primary_title = _clean_text(str(img_el.get("alt") or ""))

        inline_genres: list[str] = []
        seen_g: set[str] = set()
        for ga in card.find_all("a", href=True):
            ghref = str(ga.get("href") or "")
            if _GENRE_URL_RE.search(ghref) or (
                isinstance(ga.parent, Tag)
                and _GENRE_CONTAINER_RE.search(" ".join(ga.parent.get("class") or []))
            ):
                gname = _clean_genre_name(ga.get_text(" ", strip=True))
                gkey = _normalize_tag_key(gname)
                if gname and gkey not in seen_g and gkey not in _SKIP_GENRE_NAMES:
                    seen_g.add(gkey)
                    inline_genres.append(gname)

        for m in _INLINE_GENRE_TEXT_RE.finditer(card_text):
            for part in re.split(r"[,;/•·]", m.group(1)):
                gname = _clean_genre_name(part)
                gkey = _normalize_tag_key(gname)
                if gname and len(gname) <= 40 and gkey not in seen_g and gkey not in _SKIP_GENRE_NAMES:
                    seen_g.add(gkey)
                    inline_genres.append(gname)

        existing = meta_by_url.get(norm_key, {})
        meta_by_url[norm_key] = {
            "title": primary_title or existing.get("title", ""),
            "url": primary_url,
            "image": image_url or existing.get("image", ""),
            "chapter": chapter or existing.get("chapter", ""),
            "inline_genres": inline_genres or existing.get("inline_genres", []),
        }

    return meta_by_url


def extract_genre_page_stories(
    html: str, base_url: str
) -> tuple[list[dict[str, Any]], str | None]:
    """Extract story/product items from a genre listing page plus next-page URL."""
    soup = BeautifulSoup(html, "lxml")
    card_meta = _extract_card_metadata(soup, base_url)
    default_items = extract_default_items(html, base_url)

    stories: list[dict[str, Any]] = []
    seen_keys: set[str] = set()

    # 1. Start from product_link items discovered by extract_default_items
    for item in default_items:
        if item.get("type") != "product_link":
            continue
        url = str(item.get("url") or "").strip()
        if not url or _GENRE_URL_RE.search(urlparse(url).path):
            continue
        norm_key = normalize_url_key(url)
        if norm_key in seen_keys:
            continue
        seen_keys.add(norm_key)

        extra_str = str(item.get("extra") or "")
        thumb_from_extra = ""
        for part in extra_str.split("|"):
            part_s = part.strip()
            if part_s.startswith("thumb="):
                thumb_from_extra = part_s.removeprefix("thumb=").strip()

        meta = card_meta.get(norm_key, {})
        stories.append(
            {
                "norm_key": norm_key,
                "title": _clean_text(str(item.get("title") or "")) or meta.get("title", ""),
                "url": url,
                "image": meta.get("image") or thumb_from_extra,
                "chapter": meta.get("chapter", ""),
                "inline_genres": list(meta.get("inline_genres", [])),
            }
        )

    # 2. Include any structured cards missed by URL heuristics (e.g., novel URLs without /truyen/ prefix)
    for norm_key, meta in card_meta.items():
        if norm_key in seen_keys or not meta.get("title"):
            continue
        seen_keys.add(norm_key)
        stories.append(
            {
                "norm_key": norm_key,
                "title": meta["title"],
                "url": meta["url"],
                "image": meta.get("image", ""),
                "chapter": meta.get("chapter", ""),
                "inline_genres": list(meta.get("inline_genres", [])),
            }
        )

    next_url = detect_next_page_url(html, base_url)
    return stories, next_url


class MultiGenreEngine:
    """Discovers genre menus and runs multi-genre AND/OR/NOT intersection crawls."""

    async def _fetch_html_with_auto(
        self,
        url: str,
        config: ScrapeConfig,
        static_fetcher: StaticFetcher,
        dynamic_holder: dict[str, DynamicFetcher | None],
        effective_mode_holder: dict[str, str],
    ) -> FetchResult:
        mode = effective_mode_holder["mode"]
        if mode == "static":
            try:
                res = await static_fetcher.fetch(url, config)
                if config.mode == "auto" and looks_like_js_shell(res.html):
                    effective_mode_holder["mode"] = "dynamic"
                else:
                    return res
            except FetchHTTPError as exc:
                if config.mode == "auto" and exc.status_code in FALLBACK_HTTP_STATUSES:
                    effective_mode_holder["mode"] = "dynamic"
                else:
                    raise

        if dynamic_holder["fetcher"] is None:
            dyn = DynamicFetcher(config)
            await dyn.__aenter__()
            dynamic_holder["fetcher"] = dyn
        return await dynamic_holder["fetcher"].fetch(url)

    async def discover(self, req: GenreDiscoverRequest) -> GenreDiscoverResponse:
        t0 = time.perf_counter()
        config = ScrapeConfig(
            url=req.url,
            mode=req.mode,
            respect_robots=req.respect_robots,
            headers=req.headers,
        )
        user_agent = config.headers.get("User-Agent", DEFAULT_USER_AGENT)
        robots = RobotsChecker(user_agent=user_agent, timeout_seconds=config.timeout_seconds)
        if config.respect_robots and not await robots.can_fetch(config.url):
            raise PermissionError(f"Blocked by robots.txt for URL: {config.url}")

        static_fetcher = StaticFetcher()
        dynamic_holder: dict[str, DynamicFetcher | None] = {"fetcher": None}
        mode_holder = {"mode": "static" if req.mode in ("static", "auto") else "dynamic"}

        try:
            try:
                fetch_res = await self._fetch_html_with_auto(
                    req.url, config, static_fetcher, dynamic_holder, mode_holder
                )
            except FetchHTTPError as exc:
                parsed_req = urlparse(req.url)
                origin_url = f"{parsed_req.scheme}://{parsed_req.netloc}/"
                if exc.status_code == 404 and parsed_req.path not in {"", "/"}:
                    fetch_res = await self._fetch_html_with_auto(
                        origin_url, config, static_fetcher, dynamic_holder, mode_holder
                    )
                else:
                    raise

            genres = extract_genre_links(fetch_res.html, fetch_res.final_url)

            if not genres and req.mode == "auto" and mode_holder["mode"] == "static":
                mode_holder["mode"] = "dynamic"
                fetch_res = await self._fetch_html_with_auto(
                    req.url, config, static_fetcher, dynamic_holder, mode_holder
                )
                genres = extract_genre_links(fetch_res.html, fetch_res.final_url)
        finally:
            if dynamic_holder["fetcher"] is not None:
                await dynamic_holder["fetcher"].__aexit__(None, None, None)

        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        return GenreDiscoverResponse(
            url=req.url,
            mode_used=mode_holder["mode"],
            genres=genres,
            elapsed_ms=elapsed_ms,
        )

    async def intersect(self, req: GenreIntersectRequest) -> GenreIntersectResponse:
        t0 = time.perf_counter()
        first_url = req.genres[0].url
        base_cfg = ScrapeConfig(
            url=first_url,
            mode=req.mode,
            respect_robots=req.respect_robots,
            headers=req.headers,
        )
        user_agent = base_cfg.headers.get("User-Agent", DEFAULT_USER_AGENT)
        robots = RobotsChecker(user_agent=user_agent, timeout_seconds=base_cfg.timeout_seconds)
        static_fetcher = StaticFetcher()
        dynamic_holder: dict[str, DynamicFetcher | None] = {"fetcher": None}
        mode_holder = {"mode": "static" if req.mode in ("static", "auto") else "dynamic"}
        fetch_lock = asyncio.Lock()

        async def fetch_page(target_url: str) -> FetchResult:
            if base_cfg.respect_robots and not await robots.can_fetch(target_url):
                raise PermissionError(f"Blocked by robots.txt for URL: {target_url}")
            if mode_holder["mode"] == "static":
                try:
                    res = await static_fetcher.fetch(target_url, base_cfg)
                    if req.mode == "auto" and looks_like_js_shell(res.html):
                        async with fetch_lock:
                            mode_holder["mode"] = "dynamic"
                    else:
                        return res
                except FetchHTTPError as exc:
                    if req.mode == "auto" and exc.status_code in FALLBACK_HTTP_STATUSES:
                        async with fetch_lock:
                            mode_holder["mode"] = "dynamic"
                    else:
                        raise

            async with fetch_lock:
                if dynamic_holder["fetcher"] is None:
                    dyn = DynamicFetcher(base_cfg)
                    await dyn.__aenter__()
                    dynamic_holder["fetcher"] = dyn
                dyn_fetcher = dynamic_holder["fetcher"]
            return await dyn_fetcher.fetch(target_url)

        sem = asyncio.Semaphore(3)

        async def crawl_one_genre(
            genre: GenreItem, role: str
        ) -> tuple[GenreCrawlStat, list[dict[str, Any]]]:
            visited: set[str] = set()
            current_url: str | None = genre.url
            pages = 0
            collected: list[dict[str, Any]] = []
            seen_in_genre: set[str] = set()

            async with sem:
                while current_url and pages < req.max_pages_per_genre:
                    norm_page = normalize_url_key(current_url)
                    if norm_page in visited:
                        break
                    visited.add(norm_page)

                    fetch_res = await fetch_page(current_url)
                    page_stories, next_url = extract_genre_page_stories(
                        fetch_res.html, fetch_res.final_url
                    )
                    pages += 1
                    for st in page_stories:
                        if st["norm_key"] not in seen_in_genre:
                            seen_in_genre.add(st["norm_key"])
                            collected.append(st)

                    if next_url and pages < req.max_pages_per_genre:
                        current_url = next_url
                    else:
                        break

            stat = GenreCrawlStat(
                name=genre.name,
                url=genre.url,
                role=role,  # type: ignore[arg-type]
                pages_crawled=pages,
                items_found=len(collected),
            )
            return stat, collected

        try:
            tasks = [crawl_one_genre(g, "include") for g in req.genres] + [
                crawl_one_genre(g, "exclude") for g in req.exclude_genres
            ]
            results = await asyncio.gather(*tasks)
        finally:
            if dynamic_holder["fetcher"] is not None:
                await dynamic_holder["fetcher"].__aexit__(None, None, None)

        include_count = len(req.genres)
        include_results = results[:include_count]
        exclude_results = results[include_count:]

        stats = [stat for stat, _ in results]
        excluded_keys: set[str] = set()
        excluded_tag_norms = {_normalize_tag_key(g.name) for g in req.exclude_genres}
        for _, ex_stories in exclude_results:
            for st in ex_stories:
                excluded_keys.add(st["norm_key"])

        required_genres = [(g.name, _normalize_tag_key(g.name)) for g in req.genres]

        merged: dict[str, dict[str, Any]] = {}
        order_index: dict[str, int] = {}
        seq = 0

        for (genre_obj, (_, stories)) in zip(req.genres, include_results):
            g_norm = _normalize_tag_key(genre_obj.name)
            for st in stories:
                nkey = st["norm_key"]
                if nkey in excluded_keys:
                    continue
                if nkey not in merged:
                    order_index[nkey] = seq
                    seq += 1
                    merged[nkey] = {
                        "title": st["title"],
                        "url": st["url"],
                        "image": st["image"],
                        "chapter": st["chapter"],
                        "matched_genre_norms": set(),
                        "all_genres": [],
                        "all_genre_norms": set(),
                    }
                rec = merged[nkey]
                if not rec["title"] and st["title"]:
                    rec["title"] = st["title"]
                if not rec["image"] and st["image"]:
                    rec["image"] = st["image"]
                if not rec["chapter"] and st["chapter"]:
                    rec["chapter"] = st["chapter"]

                rec["matched_genre_norms"].add(g_norm)
                if g_norm not in rec["all_genre_norms"]:
                    rec["all_genre_norms"].add(g_norm)
                    rec["all_genres"].append(genre_obj.name)

                for ig in st.get("inline_genres", []):
                    ig_norm = _normalize_tag_key(ig)
                    if ig_norm and ig_norm not in rec["all_genre_norms"]:
                        rec["all_genre_norms"].add(ig_norm)
                        rec["all_genres"].append(ig)

        keyword_norm = _clean_text(req.keyword).casefold()
        final_items: list[dict[str, Any]] = []

        for nkey, rec in merged.items():
            # Exclude if inline genres contain an excluded tag
            if excluded_tag_norms & rec["all_genre_norms"]:
                continue

            # Determine which requested genres match (via crawled genre page OR explicit inline genre tag)
            matched_names: list[str] = []
            for orig_name, req_norm in required_genres:
                if req_norm in rec["matched_genre_norms"] or req_norm in rec["all_genre_norms"]:
                    matched_names.append(orig_name)

            if req.match_mode == "all" and len(matched_names) < len(required_genres):
                continue
            if req.match_mode == "any" and len(matched_names) == 0:
                continue

            if keyword_norm and keyword_norm not in rec["title"].casefold():
                continue

            # Put matched requested genres first, then extra inline genres
            ordered_genres = list(matched_names)
            seen_ordered = {_normalize_tag_key(x) for x in ordered_genres}
            for g in rec["all_genres"]:
                gk = _normalize_tag_key(g)
                if gk not in seen_ordered:
                    seen_ordered.add(gk)
                    ordered_genres.append(g)

            final_items.append(
                {
                    "_order": order_index[nkey],
                    "title": rec["title"] or rec["url"],
                    "genres": ordered_genres,
                    "matched_count": f"{len(matched_names)}/{len(required_genres)}",
                    "chapter": rec["chapter"],
                    "url": rec["url"],
                    "image": rec["image"],
                }
            )

        final_items.sort(key=lambda x: (-len(x["genres"]), x["_order"]))
        for item in final_items:
            item.pop("_order", None)

        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        return GenreIntersectResponse(
            match_mode=req.match_mode,
            mode_used=mode_holder["mode"],
            total_matched=len(final_items),
            items=final_items,
            stats=stats,
            elapsed_ms=elapsed_ms,
        )


# ---------------------------------------------------------------------------
# Local Saved Library Multi-Tag Extraction & Filtering
# ---------------------------------------------------------------------------


def extract_item_tags(item: dict[str, Any]) -> list[str]:
    """Extract normalized tag/genre strings from any stored job item dictionary."""
    tags: list[str] = []
    seen: set[str] = set()

    for key in item.keys():
        if key.lower() not in _TAG_FIELD_KEYS:
            continue
        val = item[key]
        raw_parts: list[str] = []
        if isinstance(val, list):
            raw_parts = [str(v) for v in val if v is not None]
        elif isinstance(val, str) and val.strip():
            raw_parts = re.split(r"[,;|/•·]", val)

        for part in raw_parts:
            cleaned = _clean_genre_name(part)
            norm = _normalize_tag_key(cleaned)
            if cleaned and norm not in seen:
                seen.add(norm)
                tags.append(cleaned)

    return tags


def aggregate_library_tags(items: list[dict[str, Any]]) -> list[TagStat]:
    """Aggregate unique tags and their item frequencies across stored items."""
    counts: dict[str, int] = {}
    display_names: dict[str, str] = {}

    for item in items:
        for tag in extract_item_tags(item):
            norm = _normalize_tag_key(tag)
            counts[norm] = counts.get(norm, 0) + 1
            if norm not in display_names:
                display_names[norm] = tag

    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], display_names[kv[0]].casefold()))
    return [TagStat(name=display_names[norm], count=cnt) for norm, cnt in ranked]


def filter_library_items(
    items: list[dict[str, Any]],
    *,
    include_tags: list[str],
    exclude_tags: list[str],
    match_mode: str = "all",
    keyword: str = "",
) -> list[dict[str, Any]]:
    """Filter stored items by multiple tags (AND/OR), excluded tags (NOT), and keyword."""
    inc_norms = [_normalize_tag_key(t) for t in include_tags if _clean_text(t)]
    exc_norms = {_normalize_tag_key(t) for t in exclude_tags if _clean_text(t)}
    kw_norm = _clean_text(keyword).casefold()

    matched: list[dict[str, Any]] = []
    for item in items:
        item_tags = extract_item_tags(item)
        item_tag_norms = {_normalize_tag_key(t) for t in item_tags}

        if exc_norms and (exc_norms & item_tag_norms):
            continue

        if inc_norms:
            if match_mode == "all":
                if not all(req in item_tag_norms for req in inc_norms):
                    continue
            else:
                if not any(req in item_tag_norms for req in inc_norms):
                    continue

        if kw_norm:
            haystack = " ".join(
                str(v) for k, v in item.items() if k != "image" and v is not None
            ).casefold()
            if kw_norm not in haystack:
                continue

        matched.append(item)

    return matched
