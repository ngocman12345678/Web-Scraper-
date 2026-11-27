from functools import partial
from http.server import BaseHTTPRequestHandler, SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import threading

import pytest

from web_scraper.core.engine import ScrapeEngine
from web_scraper.core.fetcher import FetchHTTPError
from web_scraper.models import DynamicOptions, FieldRule, PaginationConfig, ScrapeConfig

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


class _QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format, *args):  # noqa: A002
        pass


@pytest.fixture()
def fixture_server():
    handler = partial(_QuietHandler, directory=str(FIXTURES_DIR))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    try:
        yield f"http://{host}:{port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


async def test_static_mode_with_pagination(fixture_server):
    config = ScrapeConfig(
        url=f"{fixture_server}/static_page1.html",
        mode="static",
        item_selector="article.product-card",
        fields=[
            FieldRule(name="id", selector="", attr="data-id"),
            FieldRule(name="title", selector="h2.title a"),
            FieldRule(name="link", selector="h2.title a", attr="href"),
            FieldRule(name="price", selector=".price", regex=r"([\d\.]+₫)"),
            FieldRule(name="tags", selector=".tags li", multiple=True),
        ],
        pagination=PaginationConfig(next_selector="a.next", max_pages=5, delay_ms=0),
        respect_robots=False,
    )

    engine = ScrapeEngine()
    result = await engine.run(config)
    assert result.mode_used == "static"
    assert result.pages_crawled == 2
    assert len(result.items) == 3
    assert result.items[0]["id"] == "101"
    assert result.items[0]["link"] == f"{fixture_server}/products/ao-thun-101"
    assert result.items[2]["title"] == "Giày thể thao năng động"


async def test_dynamic_mode_playwright_renders_js(fixture_server):
    config = ScrapeConfig(
        url=f"{fixture_server}/dynamic_js.html",
        mode="dynamic",
        item_selector=".product-card",
        fields=[
            FieldRule(name="title", selector="h2.title a"),
            FieldRule(name="link", selector="h2.title a", attr="href"),
            FieldRule(name="price", selector=".price"),
        ],
        dynamic=DynamicOptions(
            wait_for_selector=".product-card",
            wait_until="domcontentloaded",
            extra_wait_ms=200,
        ),
        respect_robots=False,
    )

    engine = ScrapeEngine()
    result = await engine.run(config)
    assert result.mode_used == "dynamic"
    assert result.pages_crawled == 1
    assert len(result.items) == 2
    assert result.items[0]["title"] == "Laptop Siêu Nhẹ"
    assert result.items[1]["price"] == "1.850.000₫"


async def test_auto_mode_falls_back_to_dynamic(fixture_server):
    config = ScrapeConfig(
        url=f"{fixture_server}/dynamic_js.html",
        mode="auto",
        item_selector=".product-card",
        fields=[
            FieldRule(name="title", selector="h2.title a"),
            FieldRule(name="price", selector=".price"),
        ],
        dynamic=DynamicOptions(
            wait_for_selector=".product-card",
            wait_until="domcontentloaded",
            extra_wait_ms=200,
        ),
        respect_robots=False,
    )

    engine = ScrapeEngine()
    result = await engine.run(config)
    assert result.mode_used == "dynamic"
    assert len(result.items) == 2
    assert any("falling back to Dynamic JS" in log.message for log in result.logs)


async def test_default_mode_static_discovery(fixture_server):
    config = ScrapeConfig(
        url=f"{fixture_server}/ecommerce_default.html",
        mode="static",
        respect_robots=False,
    )

    engine = ScrapeEngine()
    result = await engine.run(config)
    assert result.mode_used == "static"
    types = {item["type"] for item in result.items}
    assert types == {"image", "product_link", "api_json"}

    urls = {item["url"] for item in result.items}
    assert f"{fixture_server}/img/phone.jpg" in urls
    assert f"{fixture_server}/san-pham/dien-thoai-xyz" in urls
    assert f"{fixture_server}/api/v1/products?page=1" in urls


async def test_default_mode_auto_fallback_captures_live_xhr_api(fixture_server):
    config = ScrapeConfig(
        url=f"{fixture_server}/dynamic_api.html",
        mode="auto",
        dynamic=DynamicOptions(
            wait_for_selector=".product-card",
            wait_until="networkidle",
            extra_wait_ms=200,
        ),
        respect_robots=False,
    )

    engine = ScrapeEngine()
    result = await engine.run(config)
    assert result.mode_used == "dynamic"

    image_urls = {i["url"] for i in result.items if i["type"] == "image"}
    product_urls = {i["url"] for i in result.items if i["type"] == "product_link"}
    xhr_apis = [
        i for i in result.items if i["type"] == "api_json" and i["source"] == "network-xhr"
    ]

    assert f"{fixture_server}/img/laptop.png" in image_urls
    assert f"{fixture_server}/products/laptop-pro" in product_urls
    assert any(i["url"] == f"{fixture_server}/api/products.json" for i in xhr_apis)
    assert any("Laptop Pro" in i["extra"] for i in xhr_apis)


def _start_custom_server(handler_cls):
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    return server, thread, f"http://{host}:{port}"


async def test_auto_mode_falls_back_on_static_403():
    attempts = {"count": 0}

    class _Fallback403Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):  # noqa: A002
            pass

        def do_GET(self):
            attempts["count"] += 1
            if attempts["count"] == 1:
                self.send_response(403)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(b"<html><body>403 Forbidden</body></html>")
                return

            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(
                b"""<!DOCTYPE html><html><body>
                <article class="product-card">
                  <a href="/products/item-403">Recovered Item</a>
                  <span class="price">100.000\xe2\x82\xab</span>
                </article>
                </body></html>"""
            )

    server, thread, base_url = _start_custom_server(_Fallback403Handler)
    try:
        config = ScrapeConfig(
            url=f"{base_url}/",
            mode="auto",
            item_selector="article.product-card",
            fields=[FieldRule(name="title", selector="a")],
            dynamic=DynamicOptions(wait_until="domcontentloaded", extra_wait_ms=0),
            respect_robots=False,
        )
        engine = ScrapeEngine()
        result = await engine.run(config)
        assert result.mode_used == "dynamic"
        assert len(result.items) == 1
        assert result.items[0]["title"] == "Recovered Item"
        assert any(
            "HTTP 403 — falling back to Dynamic JS" in log.message for log in result.logs
        )
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


async def test_auto_mode_raises_clear_error_when_both_static_and_dynamic_403():
    class _Always403Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):  # noqa: A002
            pass

        def do_GET(self):
            self.send_response(403)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"<html><body>Blocked</body></html>")

    server, thread, base_url = _start_custom_server(_Always403Handler)
    try:
        config = ScrapeConfig(
            url=f"{base_url}/",
            mode="auto",
            dynamic=DynamicOptions(wait_until="domcontentloaded", extra_wait_ms=0),
            respect_robots=False,
        )
        logs: list[tuple[str, str]] = []
        engine = ScrapeEngine(log_callback=lambda lvl, msg: logs.append((lvl, msg)))
        with pytest.raises(FetchHTTPError) as exc_info:
            await engine.run(config)

        assert exc_info.value.status_code == 403
        assert "403" in str(exc_info.value)
        assert any("HTTP 403 — falling back to Dynamic JS" in msg for _, msg in logs)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


async def test_default_mode_preview_balanced_sampling(fixture_server):
    config = ScrapeConfig(
        url=f"{fixture_server}/ecommerce_default.html",
        mode="static",
        respect_robots=False,
    )
    engine = ScrapeEngine()
    preview = await engine.preview(config, limit=6)
    assert preview.total_found >= 6
    assert len(preview.items) == 6
    types = {item["type"] for item in preview.items}
    assert "product_link" in types
    assert "image" in types
    assert "api_json" in types
