"""Interactive Before/After local test runner for OWASP OAT defensive controls."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from httpx import ASGITransport, AsyncClient

from OAT.oat_002_token_cracking import VoucherTokenGuard
from OAT.oat_004_018_fingerprinting import AntiFingerprintingMiddleware
from OAT.oat_007_008_credential_defense import CredentialDefenseGuard
from OAT.oat_011_scraping_defense import SignedUrlManager, validate_pagination_bounds
from OAT.oat_014_015_dos_scan_defense import RequestHardeningMiddleware
from OAT.oat_016_017_019_spam_skewing import FormAntiSpamGuard, UniqueActionGuard
from OAT.oat_021_inventory_defense import InventoryHoldManager
from OAT.rate_limiter import SlidingWindowRateLimiter

OAT_SCENARIOS: list[dict[str, Any]] = [
    {
        "id": "oat-002",
        "code": "OAT-002",
        "title": "Token / Voucher Cracking — Dò mã giảm giá",
        "description": "Ngăn bot thử hàng loạt mã voucher/gift-code để tìm mã hợp lệ.",
        "real_world_case": (
            "Shop phát hành mã giảm 50% riêng cho khách VIP (SALE50-9X8K). "
            "Nếu API kiểm tra mã không giới hạn số lần nhập sai, bot có thể thử liên tiếp "
            "hàng nghìn mã cho đến khi đoán trúng."
        ),
        "sample_data": [
            {"label": "Mã hợp lệ trong DB", "value": "SALE50-9X8K (Giảm 50% đơn hàng)"},
            {"label": "IP gửi request", "value": "203.113.10.5"},
            {"label": "Chuỗi 6 mã bot thử", "value": "SALE50-0001 → SALE50-0002 → SALE50-0003 → FREE100 → VIP2026 → SALE50-9X8K"},
            {"label": "Cấu hình phòng thủ", "value": "Tối đa 3 lần sai / 300s • So sánh constant-time (hmac.compare_digest)"},
        ],
        "module_file": "src/OAT/oat_002_token_cracking.py",
        "code_snippet": (
            "guard = VoucherTokenGuard(max_failures=3, window_seconds=300)\n"
            "token = guard.generate_secure_token()\n"
            "guard.register_token(token)\n"
            "ok = guard.verify(client_ip, candidate_code)  # Trả HTTP 429 sau 3 lần sai"
        ),
    },
    {
        "id": "oat-004-018",
        "code": "OAT-004 / OAT-018",
        "title": "Fingerprinting & Footprinting — Lộ công nghệ & sơ đồ API",
        "description": "Ẩn header tiết lộ phiên bản server/framework và khóa tài liệu API nội bộ trên môi trường production.",
        "real_world_case": (
            "Dự án deploy lên server nhưng quên tắt Swagger (/docs, /openapi.json) và giữ nguyên "
            "header 'Server: uvicorn/0.54.0 Python/3.12'. Bot dò quét chỉ cần 2 request là biết rõ "
            "toàn bộ endpoint và phiên bản thư viện đang chạy."
        ),
        "sample_data": [
            {"label": "Endpoint ứng dụng", "value": "GET /api/info (mặc định trả Server & X-Powered-By)"},
            {"label": "Đường dẫn lộ schema", "value": "GET /docs và GET /openapi.json"},
            {"label": "Security Headers thêm vào", "value": "X-Content-Type-Options: nosniff, X-Frame-Options: DENY, Referrer-Policy"},
        ],
        "module_file": "src/OAT/oat_004_018_fingerprinting.py",
        "code_snippet": (
            "app.add_middleware(\n"
            "    AntiFingerprintingMiddleware,\n"
            "    hide_docs_in_prod=True,\n"
            ")"
        ),
    },
    {
        "id": "oat-007-008",
        "code": "OAT-007 / OAT-008",
        "title": "Credential Cracking & Stuffing — Dò mật khẩu đăng nhập",
        "description": "Chặn thử mật khẩu liên tục bằng cơ chế khóa tăng dần theo hàm mũ (exponential backoff).",
        "real_world_case": (
            "Tài khoản khách hàng nguyenvana@shop.vn bị bot thử lần lượt các mật khẩu phổ biến "
            "hoặc mật khẩu bị lộ từ web khác. Nếu không có cơ chế khóa tạm thời, bot có thể thử "
            "hàng trăm lần mỗi phút."
        ),
        "sample_data": [
            {"label": "Tài khoản mục tiêu", "value": "nguyenvana@shop.vn (IP: 10.0.0.5)"},
            {"label": "4 mật khẩu thử sai", "value": "123456 → nguyenvana123 → qwerty2026 → admin@123"},
            {"label": "Cấu hình phòng thủ", "value": "Khóa sau 2 lần sai (30s → 60s → 120s..., tối đa 300s)"},
        ],
        "module_file": "src/OAT/oat_007_008_credential_defense.py",
        "code_snippet": (
            "login_guard = CredentialDefenseGuard(max_failures=2, base_lockout_seconds=30)\n"
            "login_guard.assert_allowed(client_ip, username)\n"
            "# Nếu sai mật khẩu:\n"
            "login_guard.record_failure(client_ip, username)"
        ),
    },
    {
        "id": "oat-011",
        "code": "OAT-011",
        "title": "Scraping Defense — Chống cào dồn dập, quét sâu & hotlink ảnh",
        "description": "Kết hợp Rate Limit, giới hạn phân trang sâu (offset/limit) và Signed URL có thời hạn cho ảnh/tài nguyên.",
        "real_world_case": (
            "Web truyện có 10.000 bộ truyện và ảnh bìa độc quyền. Bot gọi API danh sách dồn dập, "
            "nhảy thẳng ?offset=5000&limit=500 làm chậm database và lấy link ảnh tĩnh đi nhúng ở web khác."
        ),
        "sample_data": [
            {"label": "Dữ liệu danh mục mẫu", "value": "3 truyện: Đấu Phá Thương Khung, Phàm Nhân Tu Tiên, Đồ Đệ Đại Phản Phái"},
            {"label": "Test 1 — Rate limit", "value": "Gọi GET /catalog 4 lần liên tiếp (giới hạn 2 req / 60s)"},
            {"label": "Test 2 — Deep offset", "value": "Truy vấn ?offset=5000&limit=500 (giới hạn limit≤50, offset≤2000)"},
            {"label": "Test 3 — Signed URL ảnh", "value": "/media/dau-pha.jpg ký HMAC-SHA256 với TTL = 60 giây"},
        ],
        "module_file": "src/OAT/oat_011_scraping_defense.py",
        "code_snippet": (
            "limiter = SlidingWindowRateLimiter(max_requests=2, window_seconds=60)\n"
            "validate_pagination_bounds(offset=offset, limit=limit, max_limit=50, max_offset=2000)\n"
            "signer = SignedUrlManager(secret_key)\n"
            "is_valid = signer.verify(path, expires_at=exp, signature=sig)"
        ),
    },
    {
        "id": "oat-014-015",
        "code": "OAT-014 / OAT-015",
        "title": "Vulnerability Scanning & Layer-7 DoS — Quét file nhạy cảm & quá tải payload",
        "description": "Chặn sớm đường dẫn dò quét cấu hình và giới hạn kích thước body/query để tránh ngốn RAM & CPU.",
        "real_world_case": (
            "Bot quét tự động gửi request tới /.env, /.git/config để tìm mật khẩu DB, đồng thời "
            "bắn payload rác dung lượng lớn vào POST /submit và chuỗi tìm kiếm siêu dài vào GET /search."
        ),
        "sample_data": [
            {"label": "Probe 1 (Scanner)", "value": "GET /.env (dò file biến môi trường)"},
            {"label": "Probe 2 (Body lớn)", "value": "POST /submit với body 512 bytes (ngưỡng cho phép: 128 bytes)"},
            {"label": "Probe 3 (Query dài)", "value": "GET /search?q=xxx... dài 122 ký tự (ngưỡng cho phép: 80 ký tự)"},
        ],
        "module_file": "src/OAT/oat_014_015_dos_scan_defense.py",
        "code_snippet": (
            "app.add_middleware(\n"
            "    RequestHardeningMiddleware,\n"
            "    max_body_bytes=128,\n"
            "    max_query_length=80,\n"
            ")"
        ),
    },
    {
        "id": "oat-016-017-019",
        "code": "OAT-016 / 017 / 019",
        "title": "Skewing, Spamming & Account Creation — Chống spam form & vote ảo",
        "description": "Dùng trường bẫy Honeypot, kiểm tra thời gian điền form tối thiểu và chống bình chọn trùng lặp.",
        "real_world_case": (
            "Web truyện có mục bình luận và bình chọn 'Truyện hay nhất tuần'. Bot tự động điền toàn bộ "
            "ô input (kể cả ô ẩn) rồi submit trong 0.3 giây, hoặc dùng cùng 1 tài khoản vote nhiều lần để đẩy top ảo."
        ),
        "sample_data": [
            {"label": "Case 1 — Honeypot", "value": "Ô ẩn website='http://spam-quang-cao.example' bị bot tự điền"},
            {"label": "Case 2 — Tốc độ bot", "value": "Submit form sau 0.3 giây mở trang (yêu cầu tối thiểu ≥ 2.0 giây)"},
            {"label": "Case 3 — Vote lặp", "value": "user-01 bình chọn 2 lần liên tiếp cho 'truyen-dau-pha'"},
        ],
        "module_file": "src/OAT/oat_016_017_019_spam_skewing.py",
        "code_snippet": (
            "spam_guard = FormAntiSpamGuard(min_submit_seconds=2.0)\n"
            "spam_guard.validate(honeypot_value=hp, form_rendered_at=rendered_at)\n"
            "vote_guard = UniqueActionGuard()\n"
            "vote_guard.record_once(user_id, target_id)"
        ),
    },
    {
        "id": "oat-021",
        "code": "OAT-005 / 006 / 021",
        "title": "Scalping & Denial of Inventory — Chống gom sạch hàng tồn kho",
        "description": "Giới hạn số lượng giữ chỗ tối đa theo từng tài khoản và tự động nhả tồn kho sau thời gian TTL.",
        "real_world_case": (
            "Shop mở Flash Sale 5 chiếc iPhone 16 giá ưu đãi. Một tài khoản bot lập tức thêm toàn bộ "
            "5 chiếc vào giỏ để giữ chỗ nhưng không thanh toán, khiến khách thật vào sau thấy báo 'Hết hàng'."
        ),
        "sample_data": [
            {"label": "Sản phẩm Flash Sale", "value": "SKU: IPHONE-16-FLASH • Tồn kho ban đầu: 5 chiếc"},
            {"label": "Hạn mức & TTL", "value": "Tối đa 2 chiếc / tài khoản • Tự nhả giữ chỗ sau 60 giây"},
            {"label": "Người tham gia", "value": "bot-gom-hang (cố ôm 2 + 3 chiếc) & khach-that-minh (đặt mua 1 chiếc)"},
        ],
        "module_file": "src/OAT/oat_021_inventory_defense.py",
        "code_snippet": (
            "mgr = InventoryHoldManager(\n"
            "    {'IPHONE-16-FLASH': 5},\n"
            "    hold_ttl_seconds=60,\n"
            "    max_qty_per_actor_per_sku=2,\n"
            ")\n"
            "remaining = mgr.reserve(user_id, 'IPHONE-16-FLASH', quantity=2)"
        ),
    },
]

_SCENARIO_META_BY_ID = {s["id"]: s for s in OAT_SCENARIOS}


async def _run_oat_002() -> tuple[dict[str, Any], dict[str, Any]]:
    valid_token = "SALE50-9X8K"
    attempts = ["SALE50-0001", "SALE50-0002", "SALE50-0003", "FREE100", "VIP2026", valid_token]

    before_steps = []
    for idx, code in enumerate(attempts, start=1):
        ok = code == valid_token
        before_steps.append(
            {
                "step": f"Lần #{idx}: IP 203.113.10.5 thử mã '{code}'",
                "status": 200 if ok else 400,
                "blocked": False,
                "detail": (
                    "Đoán trúng mã giảm 50% SALE50-9X8K vì không bị chặn tốc độ thử!"
                    if ok
                    else "Sai mã — server vẫn cho thử tiếp không giới hạn"
                ),
            }
        )

    guard = VoucherTokenGuard(valid_tokens={valid_token}, max_failures=3, window_seconds=300)
    after_steps = []
    for idx, code in enumerate(attempts, start=1):
        try:
            ok = guard.verify("203.113.10.5", code, now=1000.0 + idx)
            after_steps.append(
                {
                    "step": f"Lần #{idx}: IP 203.113.10.5 thử mã '{code}'",
                    "status": 200 if ok else 400,
                    "blocked": False,
                    "detail": "Mã hợp lệ" if ok else f"Sai mã (ghi nhận lần sai {idx}/3)",
                }
            )
        except HTTPException as exc:
            retry = exc.headers.get("Retry-After", "?") if exc.headers else "?"
            after_steps.append(
                {
                    "step": f"Lần #{idx}: IP 203.113.10.5 thử mã '{code}'",
                    "status": exc.status_code,
                    "blocked": True,
                    "detail": f"Đã chặn brute-force (HTTP 429, Retry-After: {retry}s) — không thể dò tới mã thật",
                }
            )

    return (
        {
            "summary": "Không giới hạn số lần thử — bot thử đến lần #6 thì đoán trúng mã VIP SALE50-9X8K.",
            "protected": False,
            "steps": before_steps,
        },
        {
            "summary": "Chặn ngay từ lần #4 (HTTP 429) — mã VIP SALE50-9X8K ở lần #6 bị từ chối hoàn toàn.",
            "protected": True,
            "steps": after_steps,
        },
    )


async def _run_oat_004_018() -> tuple[dict[str, Any], dict[str, Any]]:
    async def probe(protected: bool) -> dict[str, Any]:
        app = FastAPI()
        if protected:
            app.add_middleware(AntiFingerprintingMiddleware, hide_docs_in_prod=True)

        @app.get("/api/info")
        async def info():
            resp = JSONResponse({"app": "ShopDemo", "status": "ok"})
            resp.headers["Server"] = "uvicorn/0.54.0 Python/3.12"
            resp.headers["X-Powered-By"] = "FastAPI-Internal"
            return resp

        steps = []
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://oat-lab.local") as client:
            r_info = await client.get("/api/info")
            leaked = [h for h in ("server", "x-powered-by") if h in {k.lower() for k in r_info.headers}]
            sec_hdrs = [
                h
                for h in ("X-Content-Type-Options", "X-Frame-Options", "Referrer-Policy")
                if h in r_info.headers
            ]
            steps.append(
                {
                    "step": "GET /api/info (đọc response headers)",
                    "status": r_info.status_code,
                    "blocked": protected and len(leaked) == 0,
                    "detail": (
                        f"Đã xóa Server/X-Powered-By • Đã bật: {', '.join(sec_hdrs)}"
                        if not leaked
                        else f"Lộ phiên bản: Server='{r_info.headers.get('server')}', X-Powered-By='{r_info.headers.get('x-powered-by')}'"
                    ),
                }
            )

            for path in ("/docs", "/openapi.json"):
                r = await client.get(path)
                steps.append(
                    {
                        "step": f"GET {path}",
                        "status": r.status_code,
                        "blocked": r.status_code == 404,
                        "detail": (
                            "Đã ẩn hoàn toàn trên production (404 Not Found)"
                            if r.status_code == 404
                            else "Công khai danh sách toàn bộ endpoint API (200 OK)"
                        ),
                    }
                )

        return {
            "summary": (
                "Header công nghệ đã được ẩn, bật đủ security headers và khóa /docs, /openapi.json."
                if protected
                else "Lộ header Server/X-Powered-By và công khai toàn bộ OpenAPI schema."
            ),
            "protected": protected,
            "steps": steps,
        }

    return await probe(False), await probe(True)


async def _run_oat_007_008() -> tuple[dict[str, Any], dict[str, Any]]:
    wrong_passwords = ["123456", "nguyenvana123", "qwerty2026", "admin@123"]
    before_steps = [
        {
            "step": f"Lần #{i}: đăng nhập nguyenvana@shop.vn với mật khẩu '{pwd}'",
            "status": 401,
            "blocked": False,
            "detail": "Sai mật khẩu — hệ thống vẫn cho thử tiếp không giới hạn",
        }
        for i, pwd in enumerate(wrong_passwords, start=1)
    ]

    guard = CredentialDefenseGuard(max_failures=2, base_lockout_seconds=30, max_lockout_seconds=300)
    after_steps = []
    for i, pwd in enumerate(wrong_passwords, start=1):
        t = 1000.0 + i
        try:
            guard.assert_allowed("10.0.0.5", "nguyenvana@shop.vn", now=t)
            lockout = guard.record_failure("10.0.0.5", "nguyenvana@shop.vn", now=t)
            after_steps.append(
                {
                    "step": f"Lần #{i}: đăng nhập nguyenvana@shop.vn với mật khẩu '{pwd}'",
                    "status": 401,
                    "blocked": False,
                    "detail": (
                        f"Sai mật khẩu lần 2/2 — kích hoạt khóa tạm {lockout} giây"
                        if lockout > 0
                        else f"Sai mật khẩu (ghi nhận {i}/2)"
                    ),
                }
            )
        except HTTPException as exc:
            retry = exc.headers.get("Retry-After", "?") if exc.headers else "?"
            after_steps.append(
                {
                    "step": f"Lần #{i}: đăng nhập nguyenvana@shop.vn với mật khẩu '{pwd}'",
                    "status": exc.status_code,
                    "blocked": True,
                    "detail": f"Tài khoản + IP bị khóa tạm (HTTP 429, Retry-After: {retry}s)",
                }
            )

    return (
        {
            "summary": "Cho phép thử 4/4 mật khẩu liên tục — dễ bị brute-force / credential stuffing.",
            "protected": False,
            "steps": before_steps,
        },
        {
            "summary": "Khóa tạm thời theo hàm mũ ngay sau 2 lần sai (HTTP 429 + Retry-After).",
            "protected": True,
            "steps": after_steps,
        },
    )


async def _run_oat_011() -> tuple[dict[str, Any], dict[str, Any]]:
    sample_stories = [
        "Đấu Phá Thương Khung",
        "Phàm Nhân Tu Tiên",
        "Đồ Đệ Của Ta Đều Là Đại Phản Phái",
    ]
    signer = SignedUrlManager("oat-lab-demo-secret-key-2026")
    qs = signer.build_signed_query("/media/dau-pha.jpg", ttl_seconds=60, now=1000)
    params = dict(part.split("=", 1) for part in qs.split("&"))

    before_steps = [
        {
            "step": "Gọi GET /catalog 4 lần liên tiếp (không rate limit)",
            "status": 200,
            "blocked": False,
            "detail": f"Cả 4/4 lần trả dữ liệu ({len(sample_stories)} truyện) không giới hạn",
        },
        {
            "step": "Truy vấn phân trang sâu: GET /catalog?offset=5000&limit=500",
            "status": 200,
            "blocked": False,
            "detail": "DB phải quét sâu 5.500 dòng mỗi request → dễ làm chậm toàn site",
        },
        {
            "step": "Mở link ảnh /media/dau-pha.jpg không có chữ ký hết hạn",
            "status": 200,
            "blocked": False,
            "detail": "Ảnh truy cập vĩnh viễn không kiểm soát, dễ bị web khác hotlink",
        },
    ]

    app = FastAPI()
    limiter = SlidingWindowRateLimiter(max_requests=2, window_seconds=60)

    @app.get("/catalog", dependencies=[Depends(limiter.as_dependency("catalog"))])
    async def catalog():
        return {"items": sample_stories}

    after_steps = []
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://oat-lab.local") as client:
        statuses = [(await client.get("/catalog")).status_code for _ in range(4)]
        after_steps.append(
            {
                "step": "Gọi GET /catalog 4 lần liên tiếp (giới hạn 2 req/60s)",
                "status": statuses[-1],
                "blocked": 429 in statuses,
                "detail": f"Kết quả 4 lần gọi: {statuses} — chặn HTTP 429 từ lần #3",
            }
        )

    try:
        validate_pagination_bounds(offset=5000, limit=500, max_limit=50, max_offset=2000)
        pag_status, pag_blocked, pag_detail = 200, False, "Cho phép"
    except HTTPException as exc:
        pag_status, pag_blocked, pag_detail = exc.status_code, True, f"Từ chối HTTP 400: {exc.detail}"
    after_steps.append(
        {
            "step": "Truy vấn phân trang sâu: GET /catalog?offset=5000&limit=500",
            "status": pag_status,
            "blocked": pag_blocked,
            "detail": pag_detail,
        }
    )

    valid_now = signer.verify(
        "/media/dau-pha.jpg", expires_at=int(params["exp"]), signature=params["sig"], now=1030
    )
    valid_expired = signer.verify(
        "/media/dau-pha.jpg", expires_at=int(params["exp"]), signature=params["sig"], now=1100
    )
    after_steps.append(
        {
            "step": f"Kiểm tra Signed URL /media/dau-pha.jpg?exp={params['exp']}&sig={params['sig'][:10]}…",
            "status": 403 if not valid_expired else 200,
            "blocked": not valid_expired,
            "detail": f"Lúc t+30s (còn hạn): {'Hợp lệ (200)' if valid_now else 'Lỗi'} • Lúc t+100s (hết TTL 60s): {'Từ chối (403)' if not valid_expired else 'Lọt'}",
        }
    )

    return (
        {
            "summary": "Bot cào dồn dập, quét offset 5000 gây nghẽn DB và hotlink ảnh vĩnh viễn.",
            "protected": False,
            "steps": before_steps,
        },
        {
            "summary": "Chặn tốc độ (429), chặn phân trang sâu (400) và từ chối Signed URL hết hạn (403).",
            "protected": True,
            "steps": after_steps,
        },
    )


async def _run_oat_014_015() -> tuple[dict[str, Any], dict[str, Any]]:
    async def probe(protected: bool) -> dict[str, Any]:
        app = FastAPI()
        if protected:
            app.add_middleware(
                RequestHardeningMiddleware,
                max_body_bytes=128,
                max_query_length=80,
            )

        @app.get("/{full_path:path}")
        async def catch_all(full_path: str):
            return {"path": full_path, "note": "Handler reached"}

        @app.post("/submit")
        async def submit(request: Request):
            body = await request.body()
            return {"received_bytes": len(body)}

        steps = []
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://oat-lab.local") as client:
            r_env = await client.get("/.env")
            steps.append(
                {
                    "step": "GET /.env (bot dò file chứa API key / mật khẩu DB)",
                    "status": r_env.status_code,
                    "blocked": r_env.status_code == 404,
                    "detail": "Chặn sớm tại middleware (404)" if r_env.status_code == 404 else "Lọt vào router ứng dụng (200)",
                }
            )
            r_big = await client.post("/submit", content=b"A" * 512)
            steps.append(
                {
                    "step": "POST /submit với body rác 512 bytes (giới hạn 128 bytes)",
                    "status": r_big.status_code,
                    "blocked": r_big.status_code == 413,
                    "detail": "Từ chối payload quá lớn (HTTP 413)" if r_big.status_code == 413 else "Ứng dụng đọc hết 512 bytes vào RAM (200)",
                }
            )
            r_q = await client.get("/search?q=" + ("x" * 120))
            steps.append(
                {
                    "step": "GET /search?q=xxx... dài 122 ký tự (giới hạn 80 ký tự)",
                    "status": r_q.status_code,
                    "blocked": r_q.status_code == 414,
                    "detail": "Từ chối query quá dài (HTTP 414)" if r_q.status_code == 414 else "Ứng dụng vẫn chạy truy vấn tìm kiếm quá dài (200)",
                }
            )

        return {
            "summary": (
                "Chặn sớm đường dẫn dò quét (404), payload quá lớn (413) và query quá dài (414)."
                if protected
                else "Mọi request dò quét và payload/query quá khổ đều đi thẳng vào ứng dụng."
            ),
            "protected": protected,
            "steps": steps,
        }

    return await probe(False), await probe(True)


async def _run_oat_016_017_019() -> tuple[dict[str, Any], dict[str, Any]]:
    before_steps = [
        {
            "step": "Gửi bình luận có điền ô ẩn website='http://spam-quang-cao.example'",
            "status": 200,
            "blocked": False,
            "detail": "Bình luận rác vẫn được lưu vào database",
        },
        {
            "step": "Submit form đăng ký chỉ sau 0.3 giây mở trang",
            "status": 200,
            "blocked": False,
            "detail": "Tài khoản bot được tạo thành công dù nhanh bất thường",
        },
        {
            "step": "user-01 bình chọn 2 lần liên tiếp cho 'truyen-dau-pha'",
            "status": 200,
            "blocked": False,
            "detail": "Cả 2 lượt đều được cộng điểm (đẩy top ảo)",
        },
    ]

    spam_guard = FormAntiSpamGuard(min_submit_seconds=2.0)
    vote_guard = UniqueActionGuard()
    after_steps = []

    try:
        spam_guard.validate(
            honeypot_value="http://spam-quang-cao.example",
            form_rendered_at=100.0,
            now=105.0,
        )
        after_steps.append({"step": "Gửi bình luận có điền ô ẩn Honeypot", "status": 200, "blocked": False, "detail": "Cho phép"})
    except HTTPException as exc:
        after_steps.append(
            {
                "step": "Gửi bình luận có điền ô ẩn website='http://spam-quang-cao.example'",
                "status": exc.status_code,
                "blocked": True,
                "detail": f"Chặn bot điền ô bẫy Honeypot (HTTP 400: {exc.detail})",
            }
        )

    try:
        spam_guard.validate(honeypot_value="", form_rendered_at=100.0, now=100.3)
        after_steps.append({"step": "Submit form sau 0.3 giây", "status": 200, "blocked": False, "detail": "Cho phép"})
    except HTTPException as exc:
        after_steps.append(
            {
                "step": "Submit form đăng ký chỉ sau 0.3 giây mở trang",
                "status": exc.status_code,
                "blocked": True,
                "detail": f"Chặn thao tác quá nhanh < 2.0s (HTTP 400: {exc.detail})",
            }
        )

    vote_guard.record_once("user-01", "truyen-dau-pha")
    try:
        vote_guard.record_once("user-01", "truyen-dau-pha")
        after_steps.append({"step": "user-01 vote lần 2 cho 'truyen-dau-pha'", "status": 200, "blocked": False, "detail": "Cho phép"})
    except HTTPException as exc:
        after_steps.append(
            {
                "step": "user-01 bình chọn lần 2 cho 'truyen-dau-pha'",
                "status": exc.status_code,
                "blocked": True,
                "detail": "Chặn bình chọn trùng lặp cùng user + truyện (HTTP 409)",
            }
        )

    return (
        {
            "summary": "Form rác, đăng ký tự động và bình chọn lặp đều lọt qua dễ dàng.",
            "protected": False,
            "steps": before_steps,
        },
        {
            "summary": "Honeypot + kiểm tra thời gian điền chặn spam (400), UniqueActionGuard chặn vote trùng (409).",
            "protected": True,
            "steps": after_steps,
        },
    )


async def _run_oat_021() -> tuple[dict[str, Any], dict[str, Any]]:
    before_steps = [
        {
            "step": "bot-gom-hang thêm 5/5 chiếc IPHONE-16-FLASH vào giỏ",
            "status": 200,
            "blocked": False,
            "detail": "Giữ sạch 5/5 sản phẩm — tồn kho còn 0",
        },
        {
            "step": "khach-that-minh đặt mua 1 chiếc IPHONE-16-FLASH",
            "status": 409,
            "blocked": False,
            "detail": "Báo Hết hàng vì bot đã khóa toàn bộ tồn kho không có TTL",
        },
    ]

    mgr = InventoryHoldManager(
        {"IPHONE-16-FLASH": 5},
        hold_ttl_seconds=60,
        max_qty_per_actor_per_sku=2,
    )
    after_steps = []
    rem = mgr.reserve("bot-gom-hang", "IPHONE-16-FLASH", 2, now=100.0)
    after_steps.append(
        {
            "step": "bot-gom-hang giữ 2 chiếc IPHONE-16-FLASH đầu tiên",
            "status": 200,
            "blocked": False,
            "detail": f"Trong hạn mức (2/2 chiếc) — kho còn {rem} chiếc",
        }
    )
    try:
        mgr.reserve("bot-gom-hang", "IPHONE-16-FLASH", 3, now=105.0)
        after_steps.append({"step": "bot-gom-hang cố giữ thêm 3 chiếc", "status": 200, "blocked": False, "detail": "Cho phép"})
    except HTTPException as exc:
        after_steps.append(
            {
                "step": "bot-gom-hang cố giữ thêm 3 chiếc còn lại",
                "status": exc.status_code,
                "blocked": True,
                "detail": f"Chặn vượt hạn mức 2 chiếc/user (HTTP 409: {exc.detail})",
            }
        )
    rem_user = mgr.reserve("khach-that-minh", "IPHONE-16-FLASH", 1, now=110.0)
    avail_after_ttl = mgr.available_stock("IPHONE-16-FLASH", now=175.0)
    after_steps.append(
        {
            "step": "khach-that-minh mua 1 chiếc & kiểm tra sau hết hạn TTL 60s",
            "status": 200,
            "blocked": True,
            "detail": f"khach-that-minh mua thành công (còn {rem_user} chiếc) • Sau TTL 60s, giỏ chưa thanh toán tự nhả về {avail_after_ttl}/5 chiếc",
        }
    )

    return (
        {
            "summary": "1 tài khoản bot ôm sạch 5/5 iPhone Flash Sale khiến khách thật không thể mua.",
            "protected": False,
            "steps": before_steps,
        },
        {
            "summary": "Giới hạn 2 chiếc/tài khoản chặn gom hàng (409), khách thật vẫn mua được và kho tự nhả sau 60s.",
            "protected": True,
            "steps": after_steps,
        },
    )


_SCENARIO_RUNNERS = {
    "oat-002": _run_oat_002,
    "oat-004-018": _run_oat_004_018,
    "oat-007-008": _run_oat_007_008,
    "oat-011": _run_oat_011,
    "oat-014-015": _run_oat_014_015,
    "oat-016-017-019": _run_oat_016_017_019,
    "oat-021": _run_oat_021,
}


async def run_oat_scenario(scenario_id: str) -> dict[str, Any]:
    meta = _SCENARIO_META_BY_ID.get(scenario_id)
    runner = _SCENARIO_RUNNERS.get(scenario_id)
    if meta is None or runner is None:
        raise ValueError(f"Unknown OAT scenario: {scenario_id}")
    before, after = await runner()
    return {
        **meta,
        "before": before,
        "after": after,
    }


async def run_all_oat_scenarios() -> list[dict[str, Any]]:
    return list(await asyncio.gather(*(run_oat_scenario(s["id"]) for s in OAT_SCENARIOS)))
