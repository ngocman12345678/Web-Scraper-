from fastapi import Depends, FastAPI, HTTPException
from fastapi.testclient import TestClient
import pytest

from OAT import (
    AntiFingerprintingMiddleware,
    CredentialDefenseGuard,
    FormAntiSpamGuard,
    InventoryHoldManager,
    RequestHardeningMiddleware,
    SignedUrlManager,
    SlidingWindowRateLimiter,
    UniqueActionGuard,
    VoucherTokenGuard,
    validate_pagination_bounds,
)


def test_sliding_window_rate_limiter_enforces_429():
    app = FastAPI()
    limiter = SlidingWindowRateLimiter(max_requests=2, window_seconds=60)

    @app.get("/ping", dependencies=[Depends(limiter.as_dependency("ping"))])
    async def ping():
        return {"ok": True}

    client = TestClient(app)
    assert client.get("/ping").status_code == 200
    assert client.get("/ping").status_code == 200
    blocked = client.get("/ping")
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers


def test_oat_002_voucher_token_guard_throttles_bruteforce():
    guard = VoucherTokenGuard(max_failures=3, window_seconds=60)
    secret_code = guard.generate_secure_token()
    guard.register_token(secret_code)

    assert guard.verify("1.2.3.4", "wrong-1", now=100.0) is False
    assert guard.verify("1.2.3.4", "wrong-2", now=101.0) is False
    assert guard.verify("1.2.3.4", "wrong-3", now=102.0) is False

    with pytest.raises(HTTPException) as exc:
        guard.verify("1.2.3.4", secret_code, now=103.0)
    assert exc.value.status_code == 429

    # Different client with valid token succeeds
    assert guard.verify("5.6.7.8", secret_code, now=103.0) is True


def test_oat_004_018_anti_fingerprinting_middleware():
    app = FastAPI()
    app.add_middleware(AntiFingerprintingMiddleware, hide_docs_in_prod=True)

    @app.get("/hello")
    async def hello():
        return {"msg": "hi"}

    client = TestClient(app)
    res = client.get("/hello")
    assert res.status_code == 200
    assert "server" not in {k.lower() for k in res.headers.keys()}
    assert res.headers["X-Content-Type-Options"] == "nosniff"
    assert res.headers["X-Frame-Options"] == "DENY"

    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 404


def test_oat_007_008_credential_defense_exponential_lockout():
    guard = CredentialDefenseGuard(max_failures=2, base_lockout_seconds=30, max_lockout_seconds=300)
    guard.assert_allowed("10.0.0.1", "alice", now=1000.0)
    assert guard.record_failure("10.0.0.1", "alice", now=1000.0) == 0
    assert guard.record_failure("10.0.0.1", "alice", now=1001.0) == 30

    with pytest.raises(HTTPException) as exc:
        guard.assert_allowed("10.0.0.1", "alice", now=1010.0)
    assert exc.value.status_code == 429

    # Allowed again after lockout expires, and success clears state
    guard.assert_allowed("10.0.0.1", "alice", now=1040.0)
    guard.record_success("10.0.0.1", "alice")
    assert guard.record_failure("10.0.0.1", "alice", now=1050.0) == 0


def test_oat_011_pagination_bounds_and_signed_urls():
    assert validate_pagination_bounds(offset=0, limit=50) == (0, 50)
    with pytest.raises(HTTPException) as exc_lim:
        validate_pagination_bounds(offset=0, limit=500, max_limit=50)
    assert exc_lim.value.status_code == 400

    with pytest.raises(HTTPException) as exc_off:
        validate_pagination_bounds(offset=5000, limit=20, max_offset=2000)
    assert exc_off.value.status_code == 400

    signer = SignedUrlManager("super-secret-signing-key-2026")
    qs = signer.build_signed_query("/media/book-1.jpg", ttl_seconds=60, now=1000)
    params = dict(part.split("=", 1) for part in qs.split("&"))
    assert signer.verify("/media/book-1.jpg", expires_at=int(params["exp"]), signature=params["sig"], now=1030) is True
    assert signer.verify("/media/book-1.jpg", expires_at=int(params["exp"]), signature=params["sig"], now=1061) is False
    assert signer.verify("/media/other.jpg", expires_at=int(params["exp"]), signature=params["sig"], now=1030) is False


def test_oat_014_015_request_hardening_middleware():
    app = FastAPI()
    app.add_middleware(RequestHardeningMiddleware, max_body_bytes=64, max_query_length=50)

    @app.post("/submit")
    async def submit():
        return {"ok": True}

    client = TestClient(app)
    assert client.get("/.env").status_code == 404
    assert client.get("/.git/config").status_code == 404
    assert client.get("/wp-login.php").status_code == 404
    assert client.post("/submit", content=b"x" * 100).status_code == 413
    assert client.post("/submit?q=" + ("a" * 60), content=b"ok").status_code == 414
    assert client.post("/submit", content=b"ok").status_code == 200


def test_oat_016_017_019_spam_and_skewing_guards():
    spam_guard = FormAntiSpamGuard(min_submit_seconds=2.0)
    spam_guard.validate(honeypot_value="", form_rendered_at=100.0, now=103.0)

    with pytest.raises(HTTPException):
        spam_guard.validate(honeypot_value="http://spam.example", form_rendered_at=100.0, now=105.0)

    with pytest.raises(HTTPException):
        spam_guard.validate(honeypot_value="", form_rendered_at=100.0, now=100.5)

    vote_guard = UniqueActionGuard()
    assert vote_guard.record_once("user-1", "story-42") is True
    with pytest.raises(HTTPException) as exc_dup:
        vote_guard.record_once("user-1", "story-42")
    assert exc_dup.value.status_code == 409


def test_oat_021_inventory_hold_ttl_and_quota():
    mgr = InventoryHoldManager({"LIMITED-1": 3}, hold_ttl_seconds=60, max_qty_per_actor_per_sku=2)
    assert mgr.reserve("bot-1", "LIMITED-1", 2, now=100.0) == 1
    assert mgr.available_stock("LIMITED-1", now=100.0) == 1

    # Per-actor quota blocks hoarding remaining stock
    with pytest.raises(HTTPException) as exc_quota:
        mgr.reserve("bot-1", "LIMITED-1", 1, now=110.0)
    assert exc_quota.value.status_code == 409

    # Expired holds automatically release inventory
    assert mgr.available_stock("LIMITED-1", now=165.0) == 3
    assert mgr.reserve("real-user", "LIMITED-1", 2, now=165.0) == 1


def test_oat_lab_api_endpoints(tmp_path):
    from web_scraper.api.app import create_app

    app = create_app(db_path=tmp_path / "oat_lab.db")
    with TestClient(app) as client:
        dash = client.get("/")
        assert dash.status_code == 200
        assert 'data-workspace-tab="oat"' in dash.text

        sc_res = client.get("/api/oat/scenarios")
        assert sc_res.status_code == 200
        scenarios = sc_res.json()["scenarios"]
        assert len(scenarios) == 7

        run_res = client.post("/api/oat/test", json={"scenario_id": "all"})
        assert run_res.status_code == 200
        results = run_res.json()["results"]
        assert len(results) == 7
        for r in results:
            assert r["before"]["protected"] is False
            assert r["after"]["protected"] is True
            assert len(r["before"]["steps"]) >= 2
            assert len(r["after"]["steps"]) >= 2
            assert any(step["blocked"] for step in r["after"]["steps"])

        assert client.post("/api/oat/test", json={"scenario_id": "unknown"}).status_code == 404
