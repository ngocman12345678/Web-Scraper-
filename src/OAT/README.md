# OWASP Automated Threats (OAT) — Bộ Mẫu Phòng Thủ (Defensive Settings)

Thư mục `src/OAT/` chứa các module **phòng thủ mẫu chuẩn OWASP** (dành cho FastAPI / Starlette / Python) giúp bạn kiểm chứng và áp dụng trực tiếp vào các dự án web thực tế không phụ thuộc Cloudflare.

> **Lưu ý kiến trúc production:** Các ví dụ trong thư mục này lưu state trong bộ nhớ (in-memory) để chạy kiểm chứng độc lập không cần cài đặt thêm hạ tầng. Khi triển khai nhiều worker/server thực tế, thay cấu trúc dict/deque bằng **Redis** (`INCR` + `EXPIRE` / Lua script).

## Ánh xạ mã OAT → File cài đặt phòng thủ

| Mã OAT | Mối đe dọa | Module phòng thủ mẫu | Cơ chế chính |
|---|---|---|---|
| **OAT-001, OAT-002, OAT-010** | Carding, Token Cracking, Card Cracking | [oat_002_token_cracking.py](oat_002_token_cracking.py) | Sinh token entropy cao (`secrets`), so sánh constant-time (`hmac.compare_digest`), giới hạn số lần nhập sai theo IP (`HTTP 429`). |
| **OAT-004, OAT-018** | Fingerprinting, Footprinting | [oat_004_018_fingerprinting.py](oat_004_018_fingerprinting.py) | Middleware xóa header tiết lộ công nghệ (`Server`, `X-Powered-By`), thêm header bảo mật, ẩn `/docs` & `/openapi.json` trên môi trường production. |
| **OAT-005, OAT-006, OAT-021** | Scalping, Expediting, Denial of Inventory | [oat_021_inventory_defense.py](oat_021_inventory_defense.py) | Giới hạn hạn mức giữ hàng theo từng user/SKU và tự động nhả tồn kho khi hết hạn TTL (`HTTP 409`). |
| **OAT-007, OAT-008** | Credential Cracking, Credential Stuffing | [oat_007_008_credential_defense.py](oat_007_008_credential_defense.py) | Khóa tạm thời tăng dần theo hàm mũ (exponential backoff) theo cặp `(IP, username)` và IP, trả thông báo lỗi chung tránh dò tên tài khoản. |
| **OAT-011** | Scraping | [oat_011_scraping_defense.py](oat_011_scraping_defense.py) + [rate_limiter.py](rate_limiter.py) | Giới hạn `limit` / `offset` sâu, cấp **Signed URL có thời hạn** (HMAC-SHA256) cho tài nguyên bảo vệ, kết hợp Sliding Window Rate Limiter. |
| **OAT-014, OAT-015** | Vulnerability Scanning, L7 DoS | [oat_014_015_dos_scan_defense.py](oat_014_015_dos_scan_defense.py) | Chặn sớm các đường dẫn dò quét phổ biến (`/.env`, `/.git`, `/wp-admin`...), giới hạn kích thước body (`HTTP 413`) và độ dài query string (`HTTP 414`). |
| **OAT-016, OAT-017, OAT-019** | Skewing, Spamming, Account Creation | [oat_016_017_019_spam_skewing.py](oat_016_017_019_spam_skewing.py) | Kiểm tra trường bẫy Honeypot, thời gian điền form tối thiểu, và chống lặp hành động/bình chọn (`UniqueActionGuard` → `HTTP 409`). |

## Cách gắn nhanh vào ứng dụng FastAPI

```python
from fastapi import Depends, FastAPI
from OAT import (
    AntiFingerprintingMiddleware,
    CredentialDefenseGuard,
    RequestHardeningMiddleware,
    SlidingWindowRateLimiter,
)

app = FastAPI()

# 1. Middleware chống dò quét, giới hạn payload & ẩn thông tin server
app.add_middleware(RequestHardeningMiddleware, max_body_bytes=1_048_576)
app.add_middleware(AntiFingerprintingMiddleware, hide_docs_in_prod=True)

# 2. Rate limiter cho từng endpoint nhạy cảm
api_limiter = SlidingWindowRateLimiter(max_requests=30, window_seconds=60)
login_guard = CredentialDefenseGuard(max_failures=5, base_lockout_seconds=30)

@app.get("/api/items", dependencies=[Depends(api_limiter.as_dependency("items"))])
async def list_items():
    return {"items": []}
```

## Chạy kiểm chứng toàn bộ các module phòng thủ

```bash
cd /Users/mn20/Projects/web-scraper
uv run pytest tests/test_oat_defenses.py -v
```
