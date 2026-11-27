# Web Scraper Studio

Framework cào dữ liệu web tổng quát viết bằng Python, hỗ trợ cả **Static HTML** (`httpx` + `BeautifulSoup`/`lxml`) và **Dynamic JS** (`Playwright Chromium`), đi kèm **Web Dashboard**, **REST API** (FastAPI) và **CLI**.

## Tính năng chính

- **3 chế độ cào dữ liệu**:
  - `auto`: Cào nhanh bằng `httpx`; nếu trang đầu không có dữ liệu hoặc phát hiện SPA/JS shell sẽ tự động fallback sang Playwright Chromium.
  - `static`: Cào HTML tĩnh tốc độ cao với retry + exponential backoff.
  - `dynamic`: Render JavaScript đầy đủ qua Playwright (hỗ trợ `wait_for_selector`, `wait_until`, cuộn trang `scroll_to_bottom`, `extra_wait_ms`).
- **Chế độ cào mặc định (Default Auto-Discovery)**: Khi không khai báo `fields` (`fields: []`), hệ thống tự động thu thập 3 nhóm dữ liệu chuẩn hóa (`type`, `title`, `url`, `source`, `extra`):
  - **Link ảnh (`image`)**: `og:image`, `twitter:image`, `<img>` (`src`, `data-src`, `data-original`, `srcset`), `<picture><source>`, CSS `background-image`.
  - **Link sản phẩm (`product_link`)**: JSON-LD `Product`/`ItemList`, link khớp pattern/card sản phẩm, hoặc fallback các link nội dung chính trên trang.
  - **API / JSON liên quan (`api_json`)**: XHR/Fetch JSON bắt trực tiếp từ mạng (khi dùng Playwright/Auto), `application/ld+json`, `__NEXT_DATA__`/`__NUXT_DATA__`, và các endpoint `/api/`, `/graphql`, `/wp-json/`, `.json` tham chiếu trong HTML/JS.
- **Trích xuất dữ liệu linh hoạt**: CSS selector theo item container, lấy text / inner HTML / attribute (`href`, `src`, `title`, ...), tự động chuẩn hóa URL tương đối, trích xuất danh sách (`multiple: true`), lọc bằng `regex`, và phân trang tự động (`next_selector`).
- **Xuất dữ liệu đa định dạng**: `CSV` (UTF-8 BOM tương thích Excel), `JSON` (UTF-8), và `Excel (.xlsx)` (format header, freeze pane, auto-fit độ rộng cột).
- **Web Dashboard & REST API**: Quản lý job nền, xem trước 1 trang (`Preview`), lưu Template tái sử dụng, xem log thực thi, tìm kiếm & phân trang dữ liệu ngay trên trình duyệt.
- **Tuân thủ `robots.txt`**: Kiểm tra `robots.txt` theo domain (có thể bật/tắt theo từng cấu hình).

## Cài đặt

Yêu cầu Python >= 3.12 và [uv](https://docs.astral.sh/uv/).

```bash
cd /Users/mn20/Projects/web-scraper
uv sync --python 3.12
uv run playwright install chromium
```

## Cách sử dụng

### 1. Khởi chạy Web Dashboard & REST API

```bash
uv run scraper serve --host 127.0.0.1 --port 8000
```

Mở trình duyệt tại:
- Dashboard: `http://127.0.0.1:8000`
- Swagger API Docs: `http://127.0.0.1:8000/docs`

### 2. Chạy cào dữ liệu trực tiếp qua CLI

```bash
# Xuất Excel (.xlsx)
uv run scraper run --config configs/quotes_example.yaml --format xlsx --output data/exports/quotes.xlsx

# Xuất CSV hoặc JSON
uv run scraper run --config configs/books_example.yaml --format csv
uv run scraper run --config configs/books_example.yaml --format json
```

## Cấu trúc Config (`ScrapeConfig`)

```yaml
url: "https://quotes.toscrape.com/"
mode: "auto" # auto | static | dynamic
item_selector: ".quote" # bỏ trống nếu cào 1 bản ghi duy nhất trên trang
respect_robots: true
timeout_seconds: 30.0
max_retries: 2
fields:
  - name: "text"
    selector: ".text"
    attr: "text" # text | html | href | src | title | ...
    multiple: false
    regex: null
    default: null
    resolve_url: true
pagination:
  next_selector: "li.next a"
  max_pages: 3
  delay_ms: 500
dynamic:
  wait_for_selector: null
  wait_until: "networkidle" # load | domcontentloaded | networkidle
  extra_wait_ms: 500
  scroll_to_bottom: false
  scroll_steps: 3
headers: {}
```

## REST API Endpoints chính

| Method | Endpoint | Mô tả |
|---|---|---|
| `GET` | `/api/health` | Health check |
| `GET` | `/api/stats` | Thống kê tổng quan job & bản ghi |
| `POST` | `/api/preview` | Test trích xuất nhanh 1 trang |
| `GET` | `/api/jobs` | Danh sách job (lọc theo `?status=`) |
| `POST` | `/api/jobs` | Tạo và chạy job cào dữ liệu nền |
| `GET` | `/api/jobs/{job_id}` | Chi tiết job, cấu hình & logs |
| `GET` | `/api/jobs/{job_id}/items` | Lấy dữ liệu đã cào (`offset`, `limit`, `search`) |
| `POST` | `/api/jobs/{job_id}/rerun` | Chạy lại từ cấu hình job cũ |
| `POST` | `/api/jobs/{job_id}/cancel` | Hủy job đang chạy |
| `DELETE` | `/api/jobs/{job_id}` | Xóa job và dữ liệu |
| `GET` | `/api/jobs/{job_id}/export?format=csv\|json\|xlsx` | Tải file kết quả |
| `GET` / `POST` / `DELETE` | `/api/templates` | Quản lý template cấu hình |

## Chạy kiểm thử (Tests)

```bash
uv run pytest -v
```
# Web-Scraper-
