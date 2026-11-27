from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import threading
import time

from fastapi.testclient import TestClient
import pytest

from web_scraper.api.app import create_app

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


@pytest.fixture()
def client(tmp_path):
    app = create_app(db_path=tmp_path / "test_scraper.db")
    with TestClient(app) as tc:
        yield tc


def test_dashboard_and_static_assets(client):
    res_index = client.get("/")
    assert res_index.status_code == 200
    assert "Web Scraper Studio" in res_index.text

    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/styles.css").status_code == 200
    assert client.get("/api/health").json() == {"status": "ok"}


def test_templates_crud(client):
    res_list = client.get("/api/templates")
    assert res_list.status_code == 200
    templates = res_list.json()
    assert len(templates) >= 2

    create_payload = {
        "name": "Custom Test Template",
        "description": "Test description",
        "config": {
            "url": "https://example.com",
            "mode": "static",
            "item_selector": ".item",
            "fields": [{"name": "title", "selector": "h2"}],
        },
    }
    res_create = client.post("/api/templates", json=create_payload)
    assert res_create.status_code == 201
    created = res_create.json()
    assert created["name"] == "Custom Test Template"

    res_del = client.delete(f"/api/templates/{created['id']}")
    assert res_del.status_code == 200
    assert res_del.json()["deleted"] is True


def test_preview_and_full_job_lifecycle(client, fixture_server):
    config = {
        "url": f"{fixture_server}/static_page1.html",
        "mode": "static",
        "item_selector": "article.product-card",
        "fields": [
            {"name": "title", "selector": "h2.title a"},
            {"name": "price", "selector": ".price"},
            {"name": "tags", "selector": ".tags li", "multiple": True},
        ],
        "pagination": {"next_selector": "a.next", "max_pages": 3, "delay_ms": 0},
        "respect_robots": False,
    }

    # 1. Preview
    res_preview = client.post("/api/preview", json={"config": config, "limit": 1})
    assert res_preview.status_code == 200
    prev = res_preview.json()
    assert prev["mode_used"] == "static"
    assert prev["total_found"] == 2
    assert len(prev["items"]) == 1
    assert prev["next_page_url"] == f"{fixture_server}/static_page2.html"

    # 2. Create job
    res_job = client.post("/api/jobs", json={"name": "Catalog Scrape", "config": config})
    assert res_job.status_code == 201
    job_id = res_job.json()["id"]

    # 3. Poll until completed
    detail = None
    for _ in range(50):
        r = client.get(f"/api/jobs/{job_id}")
        assert r.status_code == 200
        detail = r.json()
        if detail["status"] in ("completed", "failed", "cancelled"):
            break
        time.sleep(0.05)

    assert detail is not None
    assert detail["status"] == "completed"
    assert detail["items_count"] == 3
    assert detail["pages_crawled"] == 2

    # 4. Items query & search
    items_res = client.get(f"/api/jobs/{job_id}/items?offset=0&limit=10").json()
    assert items_res["total"] == 3
    assert len(items_res["items"]) == 3

    search_res = client.get(f"/api/jobs/{job_id}/items?search=Quần").json()
    assert search_res["total"] == 1

    # 5. Export formats
    csv_res = client.get(f"/api/jobs/{job_id}/export?format=csv")
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.headers["content-type"]
    assert "Áo thun cotton cao cấp" in csv_res.content.decode("utf-8-sig")

    json_res = client.get(f"/api/jobs/{job_id}/export?format=json")
    assert json_res.status_code == 200
    assert len(json_res.json()) == 3

    xlsx_res = client.get(f"/api/jobs/{job_id}/export?format=xlsx")
    assert xlsx_res.status_code == 200
    assert "spreadsheetml" in xlsx_res.headers["content-type"]
    assert len(xlsx_res.content) > 100

    # 6. Stats & Rerun & Delete
    stats = client.get("/api/stats").json()
    assert stats["total_jobs"] >= 1
    assert stats["completed_jobs"] >= 1
    assert stats["total_items"] >= 3

    rerun = client.post(f"/api/jobs/{job_id}/rerun")
    assert rerun.status_code == 201
    rerun_id = rerun.json()["id"]
    assert rerun_id != job_id

    for _ in range(50):
        r = client.get(f"/api/jobs/{rerun_id}")
        if r.json()["status"] in ("completed", "failed", "cancelled"):
            break
        time.sleep(0.05)

    assert client.delete(f"/api/jobs/{job_id}").status_code == 200
    assert client.get(f"/api/jobs/{job_id}").status_code == 404
    assert client.delete(f"/api/jobs/{rerun_id}").status_code == 200


def test_default_mode_preview_and_job_without_fields_or_name(client, fixture_server):
    minimal_config = {
        "url": f"{fixture_server}/ecommerce_default.html",
        "mode": "static",
        "respect_robots": False,
    }

    prev_res = client.post("/api/preview", json={"config": minimal_config, "limit": 20})
    assert prev_res.status_code == 200
    prev = prev_res.json()
    assert prev["total_found"] >= 5
    types = {item["type"] for item in prev["items"]}
    assert types == {"image", "product_link", "api_json"}

    job_res = client.post("/api/jobs", json={"name": "", "config": minimal_config})
    assert job_res.status_code == 201
    created = job_res.json()
    assert created["name"].startswith("Auto Scrape - ")
    job_id = created["id"]

    detail = None
    for _ in range(50):
        r = client.get(f"/api/jobs/{job_id}")
        detail = r.json()
        if detail["status"] in ("completed", "failed", "cancelled"):
            break
        time.sleep(0.05)

    assert detail is not None
    assert detail["status"] == "completed"
    assert detail["items_count"] >= 5
    assert client.delete(f"/api/jobs/{job_id}").status_code == 200


def _wait_for_job(client: TestClient, job_id: str) -> dict:
    detail = None
    for _ in range(60):
        r = client.get(f"/api/jobs/{job_id}")
        assert r.status_code == 200
        detail = r.json()
        if detail["status"] in ("completed", "failed", "cancelled"):
            return detail
        time.sleep(0.05)
    assert detail is not None
    return detail


def test_follow_link_endpoint_standalone_and_with_parent(client, fixture_server):
    # 1. Invalid URL rejected with 422
    bad_res = client.post("/api/jobs/follow", json={"url": "javascript:alert(1)"})
    assert bad_res.status_code == 422

    # 2. Standalone follow with title
    target_url = f"{fixture_server}/ecommerce_default.html"
    res_titled = client.post(
        "/api/jobs/follow",
        json={
            "url": target_url,
            "title": "Trang sản phẩm mẫu",
            "mode": "static",
            "respect_robots": False,
        },
    )
    assert res_titled.status_code == 201
    titled_job = res_titled.json()
    assert titled_job["name"] == "Cào tiếp: Trang sản phẩm mẫu"
    assert titled_job["config"]["fields"] == []
    assert titled_job["config"]["mode"] == "static"
    assert titled_job["config"]["respect_robots"] is False

    titled_done = _wait_for_job(client, titled_job["id"])
    assert titled_done["status"] == "completed"
    assert titled_done["items_count"] >= 5

    # 3. Standalone follow without title builds name from netloc + path
    res_untitled = client.post(
        "/api/jobs/follow",
        json={
            "url": target_url,
            "mode": "static",
            "respect_robots": False,
        },
    )
    assert res_untitled.status_code == 201
    untitled_job = res_untitled.json()
    host_port = fixture_server.replace("http://", "")
    assert untitled_job["name"] == f"Cào tiếp: {host_port}/ecommerce_default.html"
    _wait_for_job(client, untitled_job["id"])

    # 4. Create a parent job with custom settings & fields
    parent_config = {
        "url": f"{fixture_server}/static_page1.html",
        "mode": "static",
        "item_selector": "article.product-card",
        "fields": [
            {"name": "title", "selector": "h2.title a"},
            {"name": "price", "selector": ".price"},
        ],
        "headers": {"X-Test-Header": "follow-inherit"},
        "dynamic": {"extra_wait_ms": 250, "scroll_to_bottom": True},
        "timeout_seconds": 15.0,
        "max_retries": 1,
        "respect_robots": False,
    }
    parent_res = client.post("/api/jobs", json={"name": "Parent Job", "config": parent_config})
    assert parent_res.status_code == 201
    parent_id = parent_res.json()["id"]
    _wait_for_job(client, parent_id)

    # 5. Follow with parent_job_id (inherit_fields=False default)
    child_default_res = client.post(
        "/api/jobs/follow",
        json={
            "url": f"{fixture_server}/static_page2.html",
            "title": "Trang 2 Auto",
            "parent_job_id": parent_id,
        },
    )
    assert child_default_res.status_code == 201
    child_default = child_default_res.json()
    assert child_default["config"]["headers"] == {"X-Test-Header": "follow-inherit"}
    assert child_default["config"]["dynamic"]["extra_wait_ms"] == 250
    assert child_default["config"]["dynamic"]["scroll_to_bottom"] is True
    assert child_default["config"]["timeout_seconds"] == 15.0
    assert child_default["config"]["max_retries"] == 1
    assert child_default["config"]["mode"] == "static"
    assert child_default["config"]["respect_robots"] is False
    assert child_default["config"]["item_selector"] is None
    assert child_default["config"]["fields"] == []

    child_default_done = _wait_for_job(client, child_default["id"])
    assert child_default_done["status"] == "completed"
    assert child_default_done["items_count"] >= 1

    # 6. Follow with parent_job_id and inherit_fields=True
    child_fields_res = client.post(
        "/api/jobs/follow",
        json={
            "url": f"{fixture_server}/static_page2.html",
            "title": "Trang 2 Custom Fields",
            "parent_job_id": parent_id,
            "inherit_fields": True,
        },
    )
    assert child_fields_res.status_code == 201
    child_fields = child_fields_res.json()
    assert child_fields["config"]["item_selector"] == "article.product-card"
    assert len(child_fields["config"]["fields"]) == 2

    child_fields_done = _wait_for_job(client, child_fields["id"])
    assert child_fields_done["status"] == "completed"
    assert child_fields_done["items_count"] == 1

    # Cleanup
    for jid in (
        titled_job["id"],
        untitled_job["id"],
        parent_id,
        child_default["id"],
        child_fields["id"],
    ):
        assert client.delete(f"/api/jobs/{jid}").status_code == 200


def test_preview_returns_html_and_dashboard_has_inspector_tabs(client, fixture_server):
    dash = client.get("/")
    assert dash.status_code == 200
    assert 'data-preview-tab="inspector"' in dash.text
    assert 'data-preview-tab="html"' in dash.text
    assert 'id="attrSuggestions"' in dash.text

    res = client.post(
        "/api/preview",
        json={
            "config": {
                "url": f"{fixture_server}/static_page1.html",
                "mode": "static",
                "respect_robots": False,
            },
            "limit": 10,
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["final_url"] == f"{fixture_server}/static_page1.html"
    assert data["html_truncated"] is False
    assert "<article class=\"product-card\"" in data["html"]
    assert "Áo thun cotton cao cấp" in data["html"]
