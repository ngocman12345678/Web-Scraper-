"""OAT-011 (Scraping) — Defensive pagination bounds & signed expiring media URLs.

Defensive controls:
1. Enforce strict pagination bounds (`max_limit`, `max_offset`) to prevent deep-offset DB exhaustion.
2. Issue short-lived HMAC-signed URLs (`SignedUrlManager`) for protected media/export assets so
   direct links expire and cannot be hotlinked indefinitely.
"""

from __future__ import annotations

import hashlib
import hmac
import time
from urllib.parse import urlencode

from fastapi import HTTPException


def validate_pagination_bounds(
    *,
    offset: int,
    limit: int,
    max_limit: int = 50,
    max_offset: int = 2000,
) -> tuple[int, int]:
    """Enforce safe pagination limits; prefer cursor pagination beyond `max_offset`."""
    if offset < 0 or limit < 1:
        raise HTTPException(status_code=400, detail="Invalid pagination parameters.")
    if limit > max_limit:
        raise HTTPException(
            status_code=400,
            detail=f"Requested limit exceeds maximum allowed ({max_limit}).",
        )
    if offset > max_offset:
        raise HTTPException(
            status_code=400,
            detail="Deep offset pagination is disabled; use cursor pagination or narrower filters.",
        )
    return offset, limit


class SignedUrlManager:
    """Generates and verifies HMAC-SHA256 expiring URLs for protected media/assets."""

    def __init__(self, secret_key: str) -> None:
        if not secret_key or len(secret_key) < 16:
            raise ValueError("secret_key must be at least 16 characters")
        self._secret = secret_key.encode("utf-8")

    def _sign(self, resource_path: str, expires_at: int) -> str:
        payload = f"{resource_path}:{expires_at}".encode("utf-8")
        return hmac.new(self._secret, payload, hashlib.sha256).hexdigest()

    def build_signed_query(
        self, resource_path: str, *, ttl_seconds: int = 120, now: int | None = None
    ) -> str:
        current = int(time.time()) if now is None else int(now)
        expires_at = current + ttl_seconds
        sig = self._sign(resource_path, expires_at)
        return urlencode({"exp": str(expires_at), "sig": sig})

    def verify(
        self,
        resource_path: str,
        *,
        expires_at: int,
        signature: str,
        now: int | None = None,
    ) -> bool:
        current = int(time.time()) if now is None else int(now)
        if expires_at < current:
            return False
        expected = self._sign(resource_path, expires_at)
        return hmac.compare_digest(signature, expected)
