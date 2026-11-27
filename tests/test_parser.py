from pathlib import Path

from web_scraper.core.parser import (
    extract_default_items,
    extract_items,
    extract_next_url,
    looks_like_js_shell,
)
from web_scraper.models import FieldRule

SAMPLE_HTML = """
<html>
  <body>
    <h1 class="page-heading">Danh mục <em>Sản phẩm</em></h1>
    <div class="card" data-code="P01">
      <a class="title" href="/p/1">Sản phẩm <b>Một</b></a>
      <span class="price">Giá: 150.000đ</span>
      <img src="/img/1.png" />
      <span class="tag">A</span>
      <span class="tag">B</span>
    </div>
    <div class="card" data-code="P02">
      <a class="title" href="https://cdn.example.com/p/2">Sản phẩm Hai</a>
      <span class="price">Liên hệ</span>
    </div>
    <a class="next-btn" href="/page/2?sort=asc">Next</a>
  </body>
</html>
"""


def test_extract_single_page_item_without_item_selector():
    fields = [
        FieldRule(name="heading_text", selector="h1.page-heading"),
        FieldRule(name="heading_html", selector="h1.page-heading", attr="html"),
    ]
    items = extract_items(SAMPLE_HTML, "https://example.com/list", None, fields)
    assert len(items) == 1
    assert items[0]["heading_text"] == "Danh mục Sản phẩm"
    assert items[0]["heading_html"] == "Danh mục <em>Sản phẩm</em>"


def test_extract_multiple_items_with_urls_regex_multiple_and_default():
    fields = [
        FieldRule(name="code", selector="", attr="data-code"),
        FieldRule(name="title", selector="a.title"),
        FieldRule(name="link", selector="a.title", attr="href"),
        FieldRule(name="image", selector="img", attr="src", default="no-image"),
        FieldRule(name="price_num", selector=".price", regex=r"([\d\.]+)", default="0"),
        FieldRule(name="tags", selector=".tag", multiple=True),
    ]
    items = extract_items(SAMPLE_HTML, "https://example.com/list", ".card", fields)
    assert len(items) == 2

    assert items[0] == {
        "code": "P01",
        "title": "Sản phẩm Một",
        "link": "https://example.com/p/1",
        "image": "https://example.com/img/1.png",
        "price_num": "150.000",
        "tags": ["A", "B"],
    }
    assert items[1] == {
        "code": "P02",
        "title": "Sản phẩm Hai",
        "link": "https://cdn.example.com/p/2",
        "image": "no-image",
        "price_num": "0",
        "tags": [],
    }


def test_extract_next_url_and_js_shell_detection():
    next_url = extract_next_url(SAMPLE_HTML, "https://example.com/list", "a.next-btn")
    assert next_url == "https://example.com/page/2?sort=asc"
    assert extract_next_url(SAMPLE_HTML, "https://example.com/list", "a.missing") is None

    spa_html = '<html><body><div id="root"></div><script src="/app.js"></script></body></html>'
    assert looks_like_js_shell(spa_html) is True


def test_extract_default_items_images_products_and_apis():
    fixture_path = Path(__file__).resolve().parent / "fixtures" / "ecommerce_default.html"
    html = fixture_path.read_text(encoding="utf-8")
    base_url = "https://shop.example.com/danh-muc"

    items = extract_default_items(html, base_url)
    by_type = {}
    for item in items:
        by_type.setdefault(item["type"], []).append(item)

    assert set(by_type.keys()) == {"image", "product_link", "api_json"}

    image_urls = {r["url"] for r in by_type.get("image", [])}
    assert "https://shop.example.com/img/og-banner.jpg" in image_urls
    assert "https://shop.example.com/img/phone.jpg" in image_urls
    assert "https://shop.example.com/img/lazy.webp" in image_urls

    product_urls = {r["url"] for r in by_type.get("product_link", [])}
    assert "https://shop.example.com/san-pham/dien-thoai-xyz" in product_urls
    assert "https://shop.example.com/san-pham/tai-nghe-studio-pro" in product_urls
    assert "https://shop.example.com/login" not in product_urls

    api_records = by_type.get("api_json", [])
    api_urls = {r["url"] for r in api_records}
    api_sources = {r["source"] for r in api_records}
    assert "https://shop.example.com/api/v1/products?page=1" in api_urls
    assert "json-ld" in api_sources
    assert "embedded-json" in api_sources
    assert "html-api-ref" in api_sources


def test_extract_default_items_data_href_and_page_urls():
    html = """
    <html>
      <body>
        <nav>
          <a href="/danh-muc/dien-thoai">Điện thoại</a>
          <a href="/blog/huong-dan-chon-mua">Hướng dẫn chọn mua</a>
          <a href="/login">Đăng nhập</a>
          <a href="/register">Đăng ký</a>
          <a href="/cart">Giỏ hàng</a>
          <a href="/checkout">Thanh toán</a>
          <a href="/privacy">Chính sách</a>
          <a href="/terms">Điều khoản</a>
          <a href="/contact">Liên hệ</a>
          <a href="/about">Giới thiệu</a>
          <a href="/logout">Đăng xuất</a>
          <a href="#top">Lên đầu trang</a>
          <a href="javascript:void(0)">JS</a>
          <a href="mailto:test@example.com">Email</a>
          <a href="tel:0909123456">Gọi</a>
        </nav>
        <main>
          <article class="product-card" data-href="/san-pham/ban-phim-co">
            <img src="/img/kb.jpg" alt="Bàn phím cơ" />
            <h3>Bàn phím cơ K8</h3>
            <span class="price">1.500.000₫</span>
          </article>
          <div class="item-card" data-url="/dp/B09V3KXJPB" data-title="Tai nghe Chống Ồn">
            <span class="price">$199</span>
          </div>
          <div data-url="/api/v1/feed.json"></div>
          <a href="/api/v1/feed.json">Feed API</a>
          <a href="/dien-thoai-flagship-p12345.html">Flagship P12345</a>
          <a href="/ao-khoac-i.111.222">Áo khoác</a>
          <a href="/san-pham/ban-phim-co">Xem lại bàn phím cơ</a>
          <a href="/page/2">Trang 2</a>
        </main>
      </body>
    </html>
    """
    items = extract_default_items(html, "https://shop.example.com/")
    by_type = {}
    for item in items:
        by_type.setdefault(item["type"], []).append(item)

    product_records = by_type.get("product_link", [])
    product_urls = {r["url"] for r in product_records}
    assert "https://shop.example.com/san-pham/ban-phim-co" in product_urls
    assert "https://shop.example.com/dp/B09V3KXJPB" in product_urls
    assert "https://shop.example.com/dien-thoai-flagship-p12345.html" in product_urls
    assert "https://shop.example.com/ao-khoac-i.111.222" in product_urls
    assert "https://shop.example.com/api/v1/feed.json" not in product_urls

    kb_record = next(r for r in product_records if r["url"].endswith("/san-pham/ban-phim-co"))
    assert kb_record["title"] == "Bàn phím cơ K8"
    assert "price=1.500.000" in kb_record["extra"]
    assert "thumb=https://shop.example.com/img/kb.jpg" in kb_record["extra"]

    dp_record = next(r for r in product_records if r["url"].endswith("/dp/B09V3KXJPB"))
    assert dp_record["title"] == "Tai nghe Chống Ồn"

    url_records = by_type.get("url", [])
    url_set = {r["url"] for r in url_records}
    assert url_set == {
        "https://shop.example.com/danh-muc/dien-thoai",
        "https://shop.example.com/blog/huong-dan-chon-mua",
        "https://shop.example.com/page/2",
    }
    assert all(r["source"] == "page-link" and r["extra"] == "" for r in url_records)

    api_urls = {r["url"] for r in by_type.get("api_json", [])}
    assert "https://shop.example.com/api/v1/feed.json" in api_urls


def test_extract_default_items_non_product_page_emits_url_capped_at_50():
    links_html = "\n".join(
        f'<a href="/blog/bai-viet-{i}">Bài viết {i}</a>' for i in range(1, 66)
    )
    html = f"""
    <html>
      <body>
        <a href="/login">Đăng nhập</a>
        <a href="/about">Về chúng tôi</a>
        {links_html}
      </body>
    </html>
    """
    items = extract_default_items(html, "https://news.example.com/blog")
    by_type = {}
    for item in items:
        by_type.setdefault(item["type"], []).append(item)

    assert by_type.get("product_link", []) == []
    url_records = by_type.get("url", [])
    assert len(url_records) == 50
    assert all(r["type"] == "url" and r["source"] == "page-link" for r in url_records)
    assert url_records[0]["url"] == "https://news.example.com/blog/bai-viet-1"
    assert url_records[49]["url"] == "https://news.example.com/blog/bai-viet-50"


def test_extract_default_items_category_urls_and_product_pod_priority():
    html = """
    <html>
      <body>
        <aside>
          <a href="/catalogue/category/books/travel_2/index.html">Travel</a>
          <a href="/catalogue/category/books/mystery_3/index.html">Mystery</a>
        </aside>
        <section>
          <article class="product_pod">
            <a href="/catalogue/a-light-in-the-attic_1000/index.html">
              <img src="/media/cache/2c/da/thumb.jpg" alt="A Light in the Attic" />
            </a>
            <h3><a href="/catalogue/a-light-in-the-attic_1000/index.html" title="A Light in the Attic">A Light in the ...</a></h3>
            <p class="price_color">£51.77</p>
          </article>
        </section>
      </body>
    </html>
    """
    items = extract_default_items(html, "https://books.toscrape.com/")
    assert items[0]["type"] == "product_link"
    assert items[0]["source"] == "product-card"
    assert items[0]["url"] == "https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html"

    url_records = [i for i in items if i["type"] == "url"]
    assert {r["url"] for r in url_records} == {
        "https://books.toscrape.com/catalogue/category/books/travel_2/index.html",
        "https://books.toscrape.com/catalogue/category/books/mystery_3/index.html",
    }

    first_image_idx = next(idx for idx, it in enumerate(items) if it["type"] == "image")
    last_product_idx = max(idx for idx, it in enumerate(items) if it["type"] == "product_link")
    assert last_product_idx < first_image_idx


def test_extract_default_items_lazy_data_original_and_no_false_vietnamese_d_price():
    html = """
    <html>
      <body>
        <div class="item">
          <a href="https://hinettruyen.com/truyen-tranh/do-de-cua-ta-deu-la-dai-phan-phai">
            <img class="lazy image-thumb"
                 src="/assets/images/thumb-default.jpg"
                 data-retries="https://image1.kcgsbok.com/nettruyen/thumb/do-de-cua-ta-deu-la-dai-phan-phai.jpg"
                 data-original="https://image1.kcgsbok.com/nettruyen/thumb/do-de-cua-ta-deu-la-dai-phan-phai.jpg"
                 alt="Đồ Đệ Của Ta Đều Là Đại Phản Phái"
                 referrerpolicy="origin" />
          </a>
          <div class="slide-caption">
            <h3>
              <a href="https://hinettruyen.com/truyen-tranh/do-de-cua-ta-deu-la-dai-phan-phai">
                Đồ Đệ Của Ta Đều Là Đại Phản Phái
              </a>
            </h3>
          </div>
        </div>
      </body>
    </html>
    """
    items = extract_default_items(html, "https://hinettruyen.com/")
    products = [i for i in items if i["type"] == "product_link"]
    images = [i for i in items if i["type"] == "image"]

    assert len(products) == 1
    assert products[0]["title"] == "Đồ Đệ Của Ta Đều Là Đại Phản Phái"
    assert (
        products[0]["extra"]
        == "thumb=https://image1.kcgsbok.com/nettruyen/thumb/do-de-cua-ta-deu-la-dai-phan-phai.jpg"
    )
    assert "price=" not in products[0]["extra"]
    assert "thumb-default.jpg" not in products[0]["extra"]

    assert len(images) == 1
    assert (
        images[0]["url"]
        == "https://image1.kcgsbok.com/nettruyen/thumb/do-de-cua-ta-deu-la-dai-phan-phai.jpg"
    )


def test_extract_items_auto_infers_containers_when_item_selector_omitted():
    fields = [
        FieldRule(name="title", selector="a.title"),
        FieldRule(name="link", selector="a.title", attr="href"),
        FieldRule(name="price", selector=".price"),
    ]
    items = extract_items(SAMPLE_HTML, "https://example.com/list", None, fields)
    assert len(items) == 2
    assert items[0]["title"] == "Sản phẩm Một"
    assert items[0]["link"] == "https://example.com/p/1"
    assert items[1]["title"] == "Sản phẩm Hai"
    assert items[1]["link"] == "https://cdn.example.com/p/2"
