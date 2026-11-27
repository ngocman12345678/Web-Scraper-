"""OAT-004 (Fingerprinting) & OAT-018 (Footprinting) — Defensive HTTP header & surface hardening.

Defensive controls:
1. Strip or neutralize technology-identifying response headers (`Server`, `X-Powered-By`).
2. Add baseline defensive security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`).
3. Block common footprinting/docs endpoints in production mode (`/docs`, `/redoc`, `/openapi.json`).
"""

from __future__ import annotations

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

DOCS_PATHS = {"/docs", "/redoc", "/openapi.json"}


class AntiFingerprintingMiddleware(BaseHTTPMiddleware):
    """Hardens response headers and optionally hides API schema endpoints in production."""

    def __init__(self, app, *, hide_docs_in_prod: bool = False) -> None:
        super().__init__(app)
        self.hide_docs_in_prod = hide_docs_in_prod

    async def dispatch(self, request: Request, call_next) -> Response:
        if self.hide_docs_in_prod and request.url.path in DOCS_PATHS:
            return JSONResponse({"detail": "Not Found"}, status_code=404)

        response = await call_next(request)

        # Remove technology disclosure headers if present
        for header_name in ("server", "x-powered-by", "x-aspnet-version"):
            if header_name in response.headers:
                del response.headers[header_name]

        # Standard defensive headers
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response
