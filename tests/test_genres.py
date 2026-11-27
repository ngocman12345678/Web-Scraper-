from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading

from fastapi.testclient import TestClient
import pytest

from web_scraper.api.app import create_app
from web_scraper.core.genres import (
    aggregate_library_tags,
    extract_genre_links,
    extract_genre_page_stories,
    filter_library_items,
)

COMIC_SITE_PAGES = {
    "/": """
    <html><body>
      <nav class="megamenu">
        <a href="/tim-truyen">Tất cả</a>
        <a href="/the-loai/action">Action (120)</a>
        <a href="/tim-truyen/chuyen-sinh">Chuyển Sinh</a>
        <a href="/the-loai/ngon-tinh">Ngôn Tình</a>
        <a href="/the-loai/action?page=2">2</a>
        <a href="/login">Đăng nhập</a>
      </nav>
    </body></html>
    """,
    "/the-loai/action": """
    <html><body>
      <div class="items">
        <div class="item">
          <a href="/truyen-tranh/bo-truyen-a"><img data-original="/img/a.jpg" src="/placeholder.jpg" alt="Bộ Truyện A" /></a>
          <h3><a href="/truyen-tranh/bo-truyen-a">Bộ Truyện A</a></h3>
          <span class="chapter">Chapter 120</span>
        </div>
        <div class="item">
          <a href="/truyen-tranh/bo-truyen-b"><img data-original="/img/b.jpg" alt="Bộ Truyện B" /></a>
          <h3><a href="/truyen-tranh/bo-truyen-b">Bộ Truyện B</a></h3>
          <span class="chapter">Chapter 45</span>
        </div>
      </div>
      <ul class="pagination">
        <li class="active"><a href="/the-loai/action">1</a></li>
        <li><a href="/the-loai/action-p2">2</a></li>
      </ul>
    </body></html>
    """,
    "/the-loai/action-p2": """
    <html><body>
      <div class="items">
        <div class="item">
          <a href="/truyen-tranh/bo-truyen-c"><img data-original="/img/c.jpg" alt="Bộ Truyện C" /></a>
          <h3><a href="/truyen-tranh/bo-truyen-c">Bộ Truyện C</a></h3>
          <span class="chapter">Chapter 300</span>
        </div>
      </div>
    </body></html>
    """,
    "/tim-truyen/chuyen-sinh": """
    <html><body>
      <div class="items">
        <div class="item">
          <a href="/truyen-tranh/bo-truyen-a/"><img data-original="/img/a.jpg" alt="Bộ Truyện A" /></a>
          <h3><a href="/truyen-tranh/bo-truyen-a/">Bộ Truyện A</a></h3>
          <div class="message_main">Thể loại: Action, Chuyển Sinh, Hệ Thống</div>
        </div>
        <div class="item">
          <a href="/truyen-tranh/bo-truyen-c"><img data-original="/img/c.jpg" alt="Bộ Truyện C" /></a>
          <h3><a href="/truyen-tranh/bo-truyen-c">Bộ Truyện C</a></h3>
        </div>
        <div class="item">
          <a href="/truyen-tranh/bo-truyen-d"><img data-original="/img/d.jpg" alt="Bộ Truyện D" /></a>
          <h3><a href="/truyen-tranh/bo-truyen-d">Bộ Truyện D</a></h3>
        </div>
      </div>
    </body></html>
    """,
    "/the-loai/ngon-tinh": """
    <html><body>
      <div class="items">
        <div class="item">
          <a href="/truyen-tranh/bo-truyen-c"><img data-original="/img/c.jpg" alt="Bộ Truyện C" /></a>
          <h3><a href="/truyen-tranh/bo-truyen-c">Bộ Truyện C</a></h3>
        </div>
      </div>
    </body></html>
    """,
}


class _ComicSiteHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):  # noqa: A002
        pass

    def do_GET(self):
        html = COMIC_SITE_PAGES.get(self.path)
        if html is None:
            self.send_response(404)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(html.encode("utf-8"))


@pytest.fixture()
def comic_server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _ComicSiteHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    try:
        yield f"http://{host}:{port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


@pytest.fixture()
def client(tmp_path):
    app = create_app(db_path=tmp_path / "test_genres.db")
    with TestClient(app) as tc:
        yield tc


def test_unit_extract_genre_links_and_stories():
    genres = extract_genre_links(COMIC_SITE_PAGES["/"], "https://comic.example.com/")
    names = [g.name for g in genres]
    assert names == ["Action", "Chuyển Sinh", "Ngôn Tình"]

    stories, next_url = extract_genre_page_stories(
        COMIC_SITE_PAGES["/the-loai/action"],
        "https://comic.example.com/the-loai/action",
    )
    assert len(stories) == 2
    assert stories[0]["title"] == "Bộ Truyện A"
    assert stories[0]["image"] == "https://comic.example.com/img/a.jpg"
    assert stories[0]["chapter"] == "Chapter 120"
    assert next_url == "https://comic.example.com/the-loai/action-p2"


def test_api_discover_and_multi_genre_and_not_intersection(client, comic_server):
    # 1. Discover genres from site homepage
    disc_res = client.post(
        "/api/genres/discover",
        json={"url": f"{comic_server}/", "mode": "static", "respect_robots": False},
    )
    assert disc_res.status_code == 200
    genres = disc_res.json()["genres"]
    genre_map = {g["name"]: g for g in genres}
    assert set(genre_map.keys()) == {"Action", "Chuyển Sinh", "Ngôn Tình"}

    # 2. Intersect: MUST have Action AND Chuyển Sinh, EXCLUDE Ngôn Tình
    # Action (2 pages) has: A, B, C
    # Chuyển Sinh has: A, C, D
    # Intersection (Action ∩ Chuyển Sinh) = {A, C}
    # Exclude Ngôn Tình ({C}) -> Only {A} remains!
    int_res = client.post(
        "/api/genres/intersect",
        json={
            "genres": [genre_map["Action"], genre_map["Chuyển Sinh"]],
            "exclude_genres": [genre_map["Ngôn Tình"]],
            "match_mode": "all",
            "max_pages_per_genre": 2,
            "mode": "static",
            "respect_robots": False,
            "save_as_job": True,
        },
    )
    assert int_res.status_code == 200
    data = int_res.json()
    assert data["total_matched"] == 1
    assert data["job_id"] is not None

    matched_story = data["items"][0]
    assert matched_story["title"] == "Bộ Truyện A"
    assert "Action" in matched_story["genres"]
    assert "Chuyển Sinh" in matched_story["genres"]
    assert "Hệ Thống" in matched_story["genres"]
    assert matched_story["chapter"] == "Chapter 120"

    # 3. Verify saved job is exportable and filterable in Local Multi-Tag Library
    tags_res = client.get("/api/library/tags")
    assert tags_res.status_code == 200
    tag_names = {t["name"] for t in tags_res.json()["tags"]}
    assert {"Action", "Chuyển Sinh", "Hệ Thống"}.issubset(tag_names)

    filt_res = client.post(
        "/api/library/filter",
        json={
            "include_tags": ["Action", "Hệ Thống"],
            "exclude_tags": [],
            "match_mode": "all",
        },
    )
    assert filt_res.status_code == 200
    assert filt_res.json()["total"] == 1
    assert filt_res.json()["offset"] == 0
    assert filt_res.json()["items"][0]["title"] == "Bộ Truyện A"

    # 4. Verify offset/limit pagination on /api/library/filter
    page2_res = client.post(
        "/api/library/filter",
        json={
            "include_tags": ["Action"],
            "exclude_tags": [],
            "match_mode": "all",
            "offset": 1,
            "limit": 1,
        },
    )
    assert page2_res.status_code == 200
    assert page2_res.json()["total"] == 1
    assert page2_res.json()["offset"] == 1
    assert page2_res.json()["limit"] == 1
    assert page2_res.json()["items"] == []


def test_unit_library_tag_aggregation_and_filtering():
    sample = [
        {"title": "Truyện 1", "tags": ["Action", "Manhua", "Trùng Sinh"]},
        {"title": "Truyện 2", "genres": "Action, Fantasy"},
        {"title": "Truyện 3", "tags": ["Action", "Manhua", "Ngược"]},
    ]
    stats = aggregate_library_tags(sample)
    assert stats[0].name == "Action"
    assert stats[0].count == 3

    res = filter_library_items(
        sample,
        include_tags=["action", "manhua"],
        exclude_tags=["ngược"],
        match_mode="all",
    )
    assert len(res) == 1
    assert res[0]["title"] == "Truyện 1"


def test_discover_dropdown_labeled_the_loai_and_404_origin_fallback(client, comic_server):
    # Test 1: Dropdown labeled "Thể loại" with short root slugs (like /tien-hiep/, /trong-sinh/)
    dropdown_html = """
    <html><body>
      <ul class="navbar-nav">
        <li class="dropdown">
          <a href="/the-loai#">Thể loại</a>
          <div class="dropdown-menu">
            <a href="/tien-hiep/">Tiên Hiệp</a>
            <a href="/trong-sinh/">Trọng Sinh</a>
            <a href="/mat-the/">Mạt Thế</a>
          </div>
        </li>
      </ul>
    </body></html>
    """
    found = extract_genre_links(dropdown_html, "https://novel.example.com/")
    assert [g.name for g in found] == ["Tiên Hiệp", "Trọng Sinh", "Mạt Thế"]

    # Test 2: Passing a 404 sub-path like /the-loai# automatically falls back to homepage /
    disc_res = client.post(
        "/api/genres/discover",
        json={
            "url": f"{comic_server}/the-loai#",
            "mode": "static",
            "respect_robots": False,
        },
    )
    assert disc_res.status_code == 200
    names = [g["name"] for g in disc_res.json()["genres"]]
    assert names == ["Action", "Chuyển Sinh", "Ngôn Tình"]


def test_truyennhapvai_genre_discovery_and_tailwind_grid_extraction():
    home_html = """
    <html><body>
      <section id="genres">
        <h2>Ngôn Tình</h2>
        <a href="/genres/tinh-cam">Xem tất cả →</a>
        <div class="grid grid-cols-2">
          <div>
            <img src="/img/cover1.webp" alt="Hợp Đồng Hôn Nhân" />
            <a href="/nhap-vai/hop-dong-hon-nhan-cf3520c8-a295-40e2-81e4-d2d51d37314a">Hợp Đồng Hôn Nhân</a>
          </div>
          <div>
            <img src="/img/cover2.webp" alt="Tiếng Yêu Muộn Màng" />
            <a href="/nhap-vai/tieng-yeu-muon-mang-4030167b-636f-4adc-961a-8722415c602f">Tiếng Yêu Muộn Màng</a>
          </div>
        </div>
      </section>
      <nav aria-label="Sắp xếp truyện">
        <a href="/genres/tinh-cam?sort=popular">Chơi nhiều</a>
        <a href="/genres/tinh-cam?sort=newest">Mới nhất</a>
      </nav>
      <footer>
        <nav aria-label="Thể loại">
          <h2>Thể loại</h2>
          <a href="/genres/tu-tien">Tu tiên</a>
          <a href="/genres/tinh-cam">Ngôn Tình</a>
          <a href="/genres/kinh-di">Kinh dị</a>
        </nav>
      </footer>
    </body></html>
    """
    genres = extract_genre_links(home_html, "https://truyennhapvai.com/")
    assert [(g.name, g.url) for g in genres] == [
        ("Tu tiên", "https://truyennhapvai.com/genres/tu-tien"),
        ("Ngôn Tình", "https://truyennhapvai.com/genres/tinh-cam"),
        ("Kinh dị", "https://truyennhapvai.com/genres/kinh-di"),
    ]

    genre_page_html = """
    <html><body>
      <main>
        <div class="grid grid-cols-2 lg:grid-cols-4">
          <div class="relative rounded-[14px]">
            <img src="/_next/image?url=cover1.webp&amp;w=384" alt="Cuộn Phim Cuối Cùng" />
            <a href="/nhap-vai/cuon-phim-cuoi-cung-c395cb09-b4d4-4f63-9a5d-b98f344a764c">Cuộn Phim Cuối Cùng</a>
          </div>
          <div class="relative rounded-[14px]">
            <img src="/_next/image?url=cover2.webp&amp;w=384" alt="Hợp Đồng Hôn Nhân" />
            <a href="/nhap-vai/hop-dong-hon-nhan-cf3520c8-a295-40e2-81e4-d2d51d37314a">Hợp Đồng Hôn Nhân</a>
          </div>
        </div>
        <nav aria-label="Phân trang truyện">
          <a href="/genres/tinh-cam#danh-sach-truyen">1</a>
          <a rel="next" href="/genres/tinh-cam?page=1#danh-sach-truyen">Tiếp</a>
        </nav>
        <section>
          <a href="/blog/truyen-tinh-cam-nhap-vai-ai">Blog hướng dẫn</a>
        </section>
      </main>
      <footer>
        <div class="grid grid-cols-3">
          <div class="flex items-center">
            <img src="/logo.png" alt="Logo" />
            <a href="/">Trang chủ</a>
            <a href="/blog">Blog</a>
            <a href="https://online.gov.vn/check">Bộ Công Thương</a>
          </div>
        </div>
      </footer>
    </body></html>
    """
    stories, next_url = extract_genre_page_stories(
        genre_page_html, "https://truyennhapvai.com/genres/tinh-cam"
    )
    assert [s["title"] for s in stories] == ["Cuộn Phim Cuối Cùng", "Hợp Đồng Hôn Nhân"]
    assert stories[0]["image"].startswith("https://truyennhapvai.com/_next/image")
    assert next_url == "https://truyennhapvai.com/genres/tinh-cam?page=1#danh-sach-truyen"
