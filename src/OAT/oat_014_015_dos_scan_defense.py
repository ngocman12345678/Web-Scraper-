"""OAT-014 (Vulnerability Scanning) & OAT-015 (Layer-7 DoS) — Request hardening middleware.

Defensive controls:
1. Enforce maximum HTTP request body size (`Content-Length` check -> HTTP 413) to prevent memory exhaustion.
2. Immediately reject common automated vulnerability scanner probe paths (`.env`, `.git`, `wp-login.php`, etc.).
3. Enforce maximum query string length to protect search/filter endpoints from oversized inputs.
"""

from __future__ import annotations

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

DEFAULT_BLOCKED_PROBE_PREFIXES = (
    "/.env",
    "/.git",
    "/.svn",
    "/wp-login.php",
    "/wp-admin",
    "/xmlrpc.php",
    "/phpmyadmin",
    "/actuator",
)


class RequestHardeningMiddleware(BaseHTTPMiddleware):
    """Mitigates automated vulnerability probes and oversized L7 DoS payloads."""

    def __init__(
        self,
        app,
        *,
        max_body_bytes: int = 1_048_576,  # 1 MiB
        max_query_length: int = 1024,
        blocked_prefixes: tuple[str, ...] = DEFAULT_BLOCKED_PROBE_PREFIXES,
    ) -> None:
        super().__init__(app)
        self.max_body_bytes = max_body_bytes
        self.max_query_length = max_query_length
        self.blocked_prefixes = tuple(p.lower() for p in blocked_prefixes)

    async def dispatch(self, request: Request, call_next) -> Response:
        path_lower = request.url.path.lower()
        if any(path_lower.startswith(prefix) for prefix in self.blocked_prefixes):
            return JSONResponse({"detail": "Not Found"}, status_code=404)

        if len(request.url.query) > self.max_query_length:
            return JSONResponse(
                {"detail": "Query string exceeds maximum allowed length."},
                status_code=414,
            )

        content_length = request.headers.get("content-length")
        if content_length:
            try:
                if int(content_length) > self.max_body_bytes:
                    return JSONResponse(
                        {"detail": "Request payload too large."},
                        status_code=413,
                    )
            except ValueError:
                return JSONResponse({"detail": "Invalid Content-Length header."}, status_code=400)

        return await call_next(request)
