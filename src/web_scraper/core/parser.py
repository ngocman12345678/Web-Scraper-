"""HTML parsing and structured data extraction using BeautifulSoup + lxml."""

from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup, Tag

from web_scraper.models import FieldRule

URL_ATTRS = {"href", "src", "data-src", "action"}


def _apply_regex(value: str, pattern: str | None, default: str | None) -> str | None:
    """Apply optional regex post-processing to a string value."""
    if not pattern:
        return value
    match = re.search(pattern, value)
    if not match:
        return default
    if match.groups():
        return match.group(1)
    return match.group(0)


def _extract_value(el: Tag, rule: FieldRule, base_url: str) -> str | None:
    """Extract and normalize a single value from a BeautifulSoup Tag."""
    attr = (rule.attr or "").strip()
    raw_val: str | None

    if attr in ("", "text"):
        text = " ".join(el.get_text(separator=" ", strip=True).split())
        raw_val = text if text != "" else None
    elif attr == "html":
        inner = el.decode_contents().strip()
        raw_val = inner if inner != "" else None
    else:
        attr_val = el.get(attr)
        if attr_val is None:
            raw_val = None
        elif isinstance(attr_val, list):
            joined = " ".join(str(x).strip() for x in attr_val if str(x).strip())
            raw_val = joined if joined else None
        else:
            val_str = str(attr_val).strip()
            if val_str and rule.resolve_url and attr.lower() in URL_ATTRS:
                val_str = urljoin(base_url, val_str)
            raw_val = val_str if val_str != "" else None

    if raw_val is None:
        return rule.default

    return _apply_regex(raw_val, rule.regex, rule.default)


def _is_empty_record(record: dict[str, Any]) -> bool:
    """Return True if all extracted fields in a record are empty."""
    return all(v is None or v == [] or v == "" for v in record.values())


def _infer_item_containers(soup: BeautifulSoup, fields: list[FieldRule]) -> list[Tag]:
    """Automatically infer repeating item containers when item_selector is omitted."""
    anchor_matches: list[Tag] = []
    for rule in fields:
        sel = rule.selector.strip()
        if not sel or rule.multiple:
            continue
        found = soup.select(sel)
        if len(found) > 1:
            anchor_matches = found
            break

    if len(anchor_matches) <= 1:
        return [soup]

    ancestor_counts: dict[int, int] = {}
    for match in anchor_matches:
        curr: Tag | None = match
        while isinstance(curr, Tag):
            tag_id = id(curr)
            ancestor_counts[tag_id] = ancestor_counts.get(tag_id, 0) + 1
            curr = curr.parent if isinstance(curr.parent, Tag) else None

    containers: list[Tag] = []
    seen_ids: set[int] = set()
    for match in anchor_matches:
        curr = match
        while (
            isinstance(curr.parent, Tag)
            and curr.parent.name not in {"body", "html", "[document]"}
            and ancestor_counts.get(id(curr.parent), 0) == 1
        ):
            curr = curr.parent
        cid = id(curr)
        if cid not in seen_ids:
            seen_ids.add(cid)
            containers.append(curr)

    return containers if len(containers) > 1 else [soup]


def extract_items(
    html: str,
    base_url: str,
    item_selector: str | None,
    fields: list[FieldRule],
) -> list[dict[str, Any]]:
    """Extract structured records from an HTML document."""
    soup = BeautifulSoup(html, "lxml")

    selector = (item_selector or "").strip()
    containers: list[Tag]
    if selector:
        containers = soup.select(selector)
    else:
        containers = _infer_item_containers(soup, fields)

    items: list[dict[str, Any]] = []
    for container in containers:
        record: dict[str, Any] = {}
        for rule in fields:
            field_sel = rule.selector.strip()
            if rule.multiple:
                targets = [container] if field_sel == "" else container.select(field_sel)
                values: list[str] = []
                for target in targets:
                    extracted = _extract_value(target, rule, base_url)
                    if extracted is not None:
                        values.append(extracted)
                record[rule.name] = values
            else:
                target = container if field_sel == "" else container.select_one(field_sel)
                if target is None:
                    record[rule.name] = rule.default
                else:
                    record[rule.name] = _extract_value(target, rule, base_url)

        if not _is_empty_record(record):
            items.append(record)

    return items


def extract_next_url(html: str, base_url: str, next_selector: str | None) -> str | None:
    """Resolve the next-page URL from HTML using a CSS selector."""
    selector = (next_selector or "").strip()
    if not selector:
        return None
    soup = BeautifulSoup(html, "lxml")
    anchor = soup.select_one(selector)
    if anchor is None:
        return None
    href = anchor.get("href")
    if not href:
        return None
    if isinstance(href, list):
        href = href[0] if href else ""
    href_str = str(href).strip()
    if not href_str or href_str.startswith(("javascript:", "#")):
        return None
    return urljoin(base_url, href_str)


def looks_like_js_shell(html: str) -> bool:
    """Heuristic check for client-side rendered SPA shells with minimal static text."""
    soup = BeautifulSoup(html, "lxml")
    has_scripts = bool(soup.find("script"))
    if not has_scripts:
        return False

    body = soup.body
    visible_text = " ".join(body.get_text(" ", strip=True).split()) if body else ""
    has_spa_mount = bool(
        soup.select_one("#root, #app, #__next, [data-reactroot], script#__NEXT_DATA__")
    )
    return len(visible_text) < 200 or (has_spa_mount and len(visible_text) < 400)


# ---------------------------------------------------------------------------
# Default Auto-Discovery Mode (images, product links, related API/JSON)
# ---------------------------------------------------------------------------

_CSS_BG_URL_RE = re.compile(r"""url\(\s*['"]?([^'")]+)['"]?\s*\)""", re.IGNORECASE)
_PRODUCT_URL_RE = re.compile(
    r"(?:/product|/products|/san-pham|/sanpham|/sp/|/sp-|/item|/items/|/p/|/pd/|/dp/|/prd/|/prod/|/detail|/goods|/shop/|/buy/|/sku/|/catalogue/|/deal/|/hang-hoa|/mat-hang|/truyen-tranh/|/truyen/|/nhap-vai/|/story/|/stories/|/novel/|/comic/|/manga/|-i\.\d+|-p\d+|-sp\d+)",
    re.IGNORECASE,
)
_CATEGORY_PATH_RE = re.compile(
    r"(?:/category/|/categories/|/danh-muc/|/collections?/|/tag/|/tags/|/page-\d+)",
    re.IGNORECASE,
)
_PRODUCT_CLASS_RE = re.compile(
    r"(?:product|goods|sku|catalog|merch|deal|card|\bitem\b)",
    re.IGNORECASE,
)
_PRICE_RE = re.compile(
    r"(?:[$€£¥₫]\s*\d[\d.,]*|\b\d{1,3}(?:[.,]\d{3})+(?:\s*(?:₫|đ\b|vnd\b|usd\b|\$|€|£|¥))?|\b\d+(?:[.,]\d+)?\s*(?:₫|đ\b|vnd\b|usd\b|\$|€|£|¥))",
    re.IGNORECASE,
)
_IMG_LAZY_ATTRS = (
    "data-original",
    "data-src",
    "data-lazy-src",
    "data-lazy",
    "data-retries",
    "data-echo",
    "data-image",
    "data-thumb",
)
_UTILITY_PATH_RE = re.compile(
    r"^/(?:login|signin|sign-in|register|signup|sign-up|cart|checkout|privacy(?:-policy)?|terms(?:-of-(?:service|use))?|contact(?:-us)?|about(?:-us)?|faq|help|logout|dang-nhap|dang-ky|gio-hang|thanh-toan|lien-he|gioi-thieu)(?:/.*)?$",
    re.IGNORECASE,
)
_MAX_PAGE_LINKS = 50
_ABS_API_URL_RE = re.compile(
    r"""https?://[^\s"'<>`\\]+?(?:/api/|/graphql|/wp-json/|/rest/|\.json(?:\?[^\s"'<>`\\]*)?)""",
    re.IGNORECASE,
)
_REL_API_URL_RE = re.compile(
    r"""["'](/(?:api|v\d+|graphql|wp-json|rest)/[^"'\s<>]+|[^"'\s<>]+\.json(?:\?[^"'\s<>]*)?)["']""",
    re.IGNORECASE,
)
_IGNORED_API_HOSTS = ("schema.org", "w3.org")


def _is_http_url(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def _resolve_http_url(base_url: str, raw_url: str | None) -> str | None:
    if not raw_url:
        return None
    cleaned = raw_url.strip()
    if not cleaned or cleaned.lower().startswith(("data:", "javascript:", "mailto:", "tel:", "#")):
        return None
    resolved = urljoin(base_url, cleaned)
    return resolved if _is_http_url(resolved) else None


def _pick_srcset_url(srcset: str) -> str | None:
    candidates: list[str] = []
    for part in srcset.split(","):
        token = part.strip().split()
        if token:
            candidates.append(token[0])
    return candidates[-1] if candidates else None


def _clean_text(text: str | None) -> str:
    if not text:
        return ""
    return " ".join(text.split())


def _extract_best_img_url(img: Tag, base_url: str) -> str | None:
    """Resolve the best image URL from an <img> tag, preferring lazy-load attributes over placeholder src."""
    for attr in _IMG_LAZY_ATTRS:
        val = img.get(attr)
        if isinstance(val, str) and val.strip():
            resolved = _resolve_http_url(base_url, val)
            if resolved:
                return resolved

    for srcset_attr in ("data-srcset", "srcset"):
        srcset = img.get(srcset_attr)
        if isinstance(srcset, str) and srcset.strip():
            picked = _pick_srcset_url(srcset)
            resolved = _resolve_http_url(base_url, picked)
            if resolved:
                return resolved

    src_val = img.get("src")
    if isinstance(src_val, str) and src_val.strip():
        return _resolve_http_url(base_url, src_val)
    return None


def _extract_default_images(soup: BeautifulSoup, base_url: str) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    seen: set[str] = set()

    def add_image(raw_url: str | None, title: str, source: str) -> None:
        resolved = _resolve_http_url(base_url, raw_url)
        if not resolved or resolved in seen:
            return
        seen.add(resolved)
        records.append(
            {
                "type": "image",
                "title": title,
                "url": resolved,
                "source": source,
                "extra": "",
            }
        )

    for meta in soup.select('meta[property="og:image"], meta[name="twitter:image"]'):
        add_image(meta.get("content"), meta.get("property") or meta.get("name") or "", "meta-image")

    for img in soup.find_all("img"):
        title = _clean_text(img.get("alt") or img.get("title") or "")
        best_url = _extract_best_img_url(img, base_url)
        if best_url:
            add_image(best_url, title, "img")

    for source_el in soup.select("picture source[srcset]"):
        srcset = source_el.get("srcset")
        if isinstance(srcset, str) and srcset.strip():
            add_image(_pick_srcset_url(srcset), "", "picture-source")

    for styled in soup.select("[style]"):
        style_val = styled.get("style") or ""
        if isinstance(style_val, str) and "url(" in style_val.lower():
            for match in _CSS_BG_URL_RE.findall(style_val):
                add_image(match, "", "css-bg")

    return records


def _iter_jsonld_objects(data: Any):
    if isinstance(data, dict):
        yield data
        if "@graph" in data and isinstance(data["@graph"], list):
            for item in data["@graph"]:
                yield from _iter_jsonld_objects(item)
    elif isinstance(data, list):
        for item in data:
            yield from _iter_jsonld_objects(item)


def _format_offer_price(offers: Any) -> str:
    if isinstance(offers, list) and offers:
        offers = offers[0]
    if isinstance(offers, dict):
        price = offers.get("price")
        currency = offers.get("priceCurrency") or ""
        if price is not None:
            return f"{price} {currency}".strip()
    return ""


def _extract_element_title(el: Tag, *, is_anchor: bool) -> str:
    if is_anchor:
        title = _clean_text(el.get_text(" ", strip=True))
        if not title:
            title = _clean_text(str(el.get("title") or el.get("aria-label") or ""))
        if not title:
            inner_img = el.find("img")
            if inner_img is not None:
                title = _clean_text(str(inner_img.get("alt") or inner_img.get("title") or ""))
        return title

    for attr in ("data-title", "title", "aria-label"):
        val = el.get(attr)
        if isinstance(val, str) and val.strip():
            return _clean_text(val)

    heading = el.select_one("h1, h2, h3, h4, .title, .product-title, .name, .product-name")
    if heading is not None:
        heading_text = _clean_text(heading.get_text(" ", strip=True))
        if heading_text:
            return heading_text

    inner_img = el.find("img")
    if inner_img is not None:
        img_title = _clean_text(str(inner_img.get("alt") or inner_img.get("title") or ""))
        if img_title:
            return img_title

    return _clean_text(el.get_text(" ", strip=True))[:120]


def _inspect_product_context(
    el: Tag, base_url: str, resolved_url: str
) -> tuple[bool, bool, str, str]:
    parsed = urlparse(resolved_url)
    path_and_query = f"{parsed.path}?{parsed.query}" if parsed.query else parsed.path
    # Never classify links inside site-wide chrome (<header>, <footer>, <nav>) as product cards
    if any(
        isinstance(p, Tag) and p.name in {"header", "footer", "nav"}
        for p in el.parents
    ):
        return False, False, "", path_and_query

    is_category_url = bool(_CATEGORY_PATH_RE.search(path_and_query))
    url_matches = bool(_PRODUCT_URL_RE.search(path_and_query)) and not is_category_url

    container: Tag | None = None
    for parent in [el, *el.parents]:
        if not isinstance(parent, Tag):
            continue
        if parent.name in {"body", "main", "header", "footer", "nav"}:
            break
        if parent.name in {"article", "div", "li", "section"} or parent is el:
            cls_id = " ".join(
                [
                    *(parent.get("class") or []),
                    str(parent.get("id") or ""),
                ]
            )
            if _PRODUCT_CLASS_RE.search(cls_id):
                container = parent
                break

    near_box = container or (
        el.parent
        if isinstance(el.parent, Tag) and el.parent.name in {"article", "li"}
        else el
    )
    has_card_class = container is not None
    has_img_and_price = False
    detected_price = ""
    thumb_url = ""

    if isinstance(near_box, Tag):
        box_text = near_box.get_text(" ", strip=True)
        price_match = _PRICE_RE.search(box_text)
        if price_match:
            detected_price = price_match.group(0)
        img_el = near_box.find("img")
        if img_el is not None:
            thumb_url = _extract_best_img_url(img_el, base_url) or ""
            if detected_price:
                has_img_and_price = True

    is_product = url_matches or has_card_class or has_img_and_price
    is_card = has_card_class or has_img_and_price
    extra_parts: list[str] = []
    if detected_price:
        extra_parts.append(f"price={detected_price}")
    if thumb_url:
        extra_parts.append(f"thumb={thumb_url}")
    return is_product, is_card, " | ".join(extra_parts), path_and_query


def _extract_default_links(
    soup: BeautifulSoup,
    base_url: str,
    jsonld_docs: list[Any],
    api_urls: set[str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    product_records: list[dict[str, Any]] = []
    seen_products: dict[str, int] = {}

    def add_product(url: str, title: str, source: str, extra: str = "") -> None:
        if url in api_urls:
            return
        if url in seen_products:
            idx = seen_products[url]
            existing = product_records[idx]
            if existing["source"] == "url-pattern" and source == "product-card":
                product_records[idx] = {
                    "type": "product_link",
                    "title": title or existing["title"],
                    "url": url,
                    "source": source,
                    "extra": extra or existing["extra"],
                }
            return
        seen_products[url] = len(product_records)
        product_records.append(
            {
                "type": "product_link",
                "title": title,
                "url": url,
                "source": source,
                "extra": extra,
            }
        )

    # 1. JSON-LD Product / Offer / ItemList
    for doc in jsonld_docs:
        for obj in _iter_jsonld_objects(doc):
            raw_type = obj.get("@type")
            types = set(raw_type) if isinstance(raw_type, list) else {raw_type}
            if types & {"Product", "Offer"}:
                resolved = _resolve_http_url(base_url, obj.get("url"))
                if resolved:
                    add_product(
                        resolved,
                        _clean_text(str(obj.get("name") or "")),
                        "json-ld-product",
                        _format_offer_price(obj.get("offers")),
                    )
            elif "ItemList" in types:
                for el in obj.get("itemListElement") or []:
                    if not isinstance(el, dict):
                        continue
                    item_obj = el.get("item") if isinstance(el.get("item"), dict) else el
                    raw_url = item_obj.get("url") or el.get("url")
                    resolved = _resolve_http_url(base_url, raw_url)
                    if resolved:
                        add_product(
                            resolved,
                            _clean_text(str(item_obj.get("name") or el.get("name") or "")),
                            "json-ld-product",
                            _format_offer_price(item_obj.get("offers")),
                        )

    # 2. Anchor <a href> heuristics
    candidate_page_links: list[tuple[str, str]] = []
    for anchor in soup.find_all("a", href=True):
        href = anchor.get("href")
        if isinstance(href, list):
            href = href[0] if href else ""
        resolved = _resolve_http_url(base_url, str(href))
        if not resolved or resolved in api_urls:
            continue

        parsed = urlparse(resolved)
        if _UTILITY_PATH_RE.match(parsed.path or "/"):
            continue

        anchor_title = _extract_element_title(anchor, is_anchor=True)
        is_product, is_card, extra, _ = _inspect_product_context(anchor, base_url, resolved)
        if is_product:
            source = "product-card" if is_card else "url-pattern"
            add_product(resolved, anchor_title, source, extra)
        else:
            candidate_page_links.append((resolved, anchor_title))

    # 3. Product cards / elements with data-href or data-url attributes
    for el in soup.select("[data-href], [data-url]"):
        for attr_name in ("data-href", "data-url"):
            raw_val = el.get(attr_name)
            if isinstance(raw_val, list):
                raw_val = raw_val[0] if raw_val else ""
            if not isinstance(raw_val, str) or not raw_val.strip():
                continue
            resolved = _resolve_http_url(base_url, raw_val)
            if not resolved or resolved in api_urls:
                continue

            parsed = urlparse(resolved)
            if _UTILITY_PATH_RE.match(parsed.path or "/"):
                continue

            is_product, is_card, extra, _ = _inspect_product_context(el, base_url, resolved)
            if is_product:
                title = _extract_element_title(el, is_anchor=(el.name == "a"))
                source = "product-card" if is_card else "data-attr"
                add_product(resolved, title, source, extra)

    # 4. Non-product, non-utility content links (emitted as type="url", capped at 50)
    page_link_records: list[dict[str, Any]] = []
    seen_page_links: set[str] = set()
    for resolved, title in candidate_page_links:
        if len(page_link_records) >= _MAX_PAGE_LINKS:
            break
        if resolved in seen_products or resolved in api_urls or resolved in seen_page_links:
            continue
        seen_page_links.add(resolved)
        page_link_records.append(
            {
                "type": "url",
                "title": title,
                "url": resolved,
                "source": "page-link",
                "extra": "",
            }
        )

    product_source_priority = {
        "json-ld-product": 0,
        "product-card": 1,
        "data-attr": 2,
        "url-pattern": 3,
    }
    product_records.sort(key=lambda r: product_source_priority.get(r["source"], 9))

    return product_records, page_link_records


def _extract_default_apis(
    soup: BeautifulSoup,
    base_url: str,
    captured_apis: list[dict[str, Any]] | None,
) -> tuple[list[dict[str, Any]], list[Any]]:
    records: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    jsonld_docs: list[Any] = []

    def add_api(url: str, title: str, source: str, extra: str = "") -> None:
        if not url or url in seen_urls:
            return
        parsed = urlparse(url)
        if any(host in parsed.netloc.lower() for host in _IGNORED_API_HOSTS):
            return
        seen_urls.add(url)
        records.append(
            {
                "type": "api_json",
                "title": title,
                "url": url,
                "source": source,
                "extra": extra[:400],
            }
        )

    # 1. Live XHR/Fetch responses captured by Playwright
    for entry in captured_apis or []:
        api_url = str(entry.get("url") or "").strip()
        if not _is_http_url(api_url):
            continue
        status = entry.get("status", "")
        ctype = entry.get("content_type", "")
        title = f"{status} {ctype}".strip() or "network-response"
        add_api(api_url, title, "network-xhr", str(entry.get("preview") or ""))

    # 2. JSON-LD scripts
    for idx, script in enumerate(soup.select('script[type="application/ld+json"]'), start=1):
        raw = (script.string or script.get_text() or "").strip()
        if not raw:
            continue
        try:
            parsed_json = json.loads(raw)
        except Exception:
            continue
        jsonld_docs.append(parsed_json)
        compact = json.dumps(parsed_json, ensure_ascii=False, separators=(",", ":"))
        title = "JSON-LD"
        if isinstance(parsed_json, dict) and parsed_json.get("@type"):
            title = str(parsed_json["@type"])
        add_api(f"{base_url}#json-ld-{idx}", title, "json-ld", compact)

    # 3. Embedded JSON scripts (__NEXT_DATA__, __NUXT_DATA__, type="application/json")
    embedded_idx = 0
    for script in soup.find_all("script"):
        script_type = (script.get("type") or "").strip().lower()
        script_id = (script.get("id") or "").strip()
        if script_type == "application/ld+json":
            continue
        is_json_script = script_type == "application/json" or script_id in {
            "__NEXT_DATA__",
            "__NUXT_DATA__",
        }
        if not is_json_script:
            continue
        raw = (script.string or script.get_text() or "").strip()
        if not raw:
            continue
        try:
            parsed_json = json.loads(raw)
        except Exception:
            continue
        embedded_idx += 1
        compact = json.dumps(parsed_json, ensure_ascii=False, separators=(",", ":"))
        frag = script_id or f"json-{embedded_idx}"
        add_api(f"{base_url}#{frag}", script_id or "embedded-json", "embedded-json", compact)

    # 4. API/JSON URLs referenced in HTML attributes & inline scripts
    for tag in soup.find_all(True):
        for attr_name in ("href", "src", "data-api", "data-url", "data-endpoint", "data-src"):
            val = tag.get(attr_name)
            if not isinstance(val, str):
                continue
            val_s = val.strip()
            if _ABS_API_URL_RE.fullmatch(val_s) or (
                val_s.startswith("/")
                and (
                    "/api/" in val_s
                    or "/graphql" in val_s
                    or "/wp-json/" in val_s
                    or "/rest/" in val_s
                    or val_s.split("?", 1)[0].lower().endswith(".json")
                )
            ):
                resolved = _resolve_http_url(base_url, val_s)
                if resolved:
                    add_api(resolved, attr_name, "html-api-ref", "")

    for script in soup.find_all("script"):
        raw_js = script.string or script.get_text() or ""
        if not raw_js:
            continue
        for match in _ABS_API_URL_RE.findall(raw_js):
            resolved = _resolve_http_url(base_url, match)
            if resolved:
                add_api(resolved, "script-url", "html-api-ref", "")
        for rel_match in _REL_API_URL_RE.findall(raw_js):
            resolved = _resolve_http_url(base_url, rel_match)
            if resolved:
                add_api(resolved, "script-path", "html-api-ref", "")

    return records, jsonld_docs


def extract_default_items(
    html: str,
    base_url: str,
    captured_apis: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Default auto-discovery extractor returning product links, API/JSON records, page URLs, and images."""
    soup = BeautifulSoup(html, "lxml")
    api_records, jsonld_docs = _extract_default_apis(soup, base_url, captured_apis)
    api_urls = {r["url"] for r in api_records}
    image_records = _extract_default_images(soup, base_url)
    product_records, page_link_records = _extract_default_links(
        soup, base_url, jsonld_docs, api_urls
    )
    return [*product_records, *api_records, *page_link_records, *image_records]

