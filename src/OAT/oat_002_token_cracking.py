"""OAT-002 (Token Cracking) — Defensive controls for voucher/coupon/reset-token validation.

Threats mitigated:
- OAT-002: Token Cracking (enumerating coupon codes, gift cards, reset tokens).
- OAT-001 / OAT-010 (conceptual parallel): high-velocity invalid submission attempts.

Defensive controls:
1. Cryptographically strong token generation (high entropy, >= 128 bits).
2. Constant-time comparison (`hmac.compare_digest`) to prevent timing side-channels.
3. Strict per-IP failed-attempt rate limiting + cooldown window.
4. Uniform error response (never reveal whether a token prefix/format exists).
"""

from __future__ import annotations

import hmac
import secrets
import threading
import time
from collections import deque

from fastapi import HTTPException


class VoucherTokenGuard:
    """Validates high-entropy tokens with constant-time matching and brute-force throttling."""

    def __init__(
        self,
        *,
        valid_tokens: set[str] | None = None,
        max_failures: int = 5,
        window_seconds: int = 300,
    ) -> None:
        self._valid_tokens: set[str] = set(valid_tokens or set())
        self.max_failures = max_failures
        self.window_seconds = window_seconds
        self._failures: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    @staticmethod
    def generate_secure_token(num_bytes: int = 16) -> str:
        """Generate a URL-safe random token (>= 128 bits of entropy)."""
        return secrets.token_urlsafe(num_bytes)

    def register_token(self, token: str) -> None:
        with self._lock:
            self._valid_tokens.add(token)

    def verify(self, client_key: str, candidate: str, *, now: float | None = None) -> bool:
        """Verify token in constant time; raises HTTP 429 after too many failed attempts."""
        current = time.monotonic() if now is None else now
        cutoff = current - self.window_seconds

        with self._lock:
            fails = self._failures.setdefault(client_key, deque())
            while fails and fails[0] <= cutoff:
                fails.popleft()

            if len(fails) >= self.max_failures:
                retry_after = max(1, int(self.window_seconds - (current - fails[0])) + 1)
                raise HTTPException(
                    status_code=429,
                    detail="Too many invalid token attempts. Try again later.",
                    headers={"Retry-After": str(retry_after)},
                )

            matched = False
            for real_token in self._valid_tokens:
                if hmac.compare_digest(candidate, real_token):
                    matched = True
            if matched:
                return True

            fails.append(current)
            return False
