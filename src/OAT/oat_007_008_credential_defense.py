"""OAT-007 (Credential Cracking) & OAT-008 (Credential Stuffing) — Login defense guard.

Defensive controls:
1. Track failed login attempts per `(client_ip, username)` AND per `client_ip`.
2. Apply exponential backoff lockout after threshold failures.
3. Clear per-account failure state on successful authentication.
4. Always return a generic authentication failure message (prevent username enumeration).
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass

from fastapi import HTTPException


@dataclass(slots=True)
class _AttemptState:
    failures: int = 0
    locked_until: float = 0.0


class CredentialDefenseGuard:
    """Protects login endpoints against brute-force cracking and credential stuffing."""

    def __init__(
        self,
        *,
        max_failures: int = 5,
        max_ip_failures: int | None = None,
        base_lockout_seconds: int = 30,
        max_lockout_seconds: int = 900,
    ) -> None:
        self.max_failures = max_failures
        self.max_ip_failures = max_ip_failures if max_ip_failures is not None else max_failures * 3
        self.base_lockout_seconds = base_lockout_seconds
        self.max_lockout_seconds = max_lockout_seconds
        self._states: dict[str, _AttemptState] = {}
        self._lock = threading.Lock()

    def _keys(self, client_ip: str, username: str) -> tuple[str, str]:
        norm_user = username.strip().lower()
        return f"ip_user:{client_ip}:{norm_user}", f"ip:{client_ip}"

    def assert_allowed(self, client_ip: str, username: str, *, now: float | None = None) -> None:
        """Raise HTTP 429 if the account+IP pair or IP is currently locked out."""
        current = time.monotonic() if now is None else now
        with self._lock:
            for key in self._keys(client_ip, username):
                st = self._states.get(key)
                if st and st.locked_until > current:
                    retry_after = max(1, int(st.locked_until - current) + 1)
                    raise HTTPException(
                        status_code=429,
                        detail="Too many failed login attempts. Please try again later.",
                        headers={"Retry-After": str(retry_after)},
                    )

    def record_failure(self, client_ip: str, username: str, *, now: float | None = None) -> int:
        """Record a failed login and return lockout seconds applied (0 if below threshold)."""
        current = time.monotonic() if now is None else now
        applied_lockout = 0
        ip_user_key, ip_key = self._keys(client_ip, username)
        thresholds = ((ip_user_key, self.max_failures), (ip_key, self.max_ip_failures))
        with self._lock:
            for key, threshold in thresholds:
                st = self._states.setdefault(key, _AttemptState())
                st.failures += 1
                if st.failures >= threshold:
                    exponent = st.failures - threshold
                    lockout = min(
                        self.max_lockout_seconds,
                        self.base_lockout_seconds * (2**exponent),
                    )
                    st.locked_until = current + lockout
                    applied_lockout = max(applied_lockout, lockout)
        return applied_lockout

    def record_success(self, client_ip: str, username: str) -> None:
        """Reset per-(IP, username) failure count after a valid login."""
        ip_user_key, _ = self._keys(client_ip, username)
        with self._lock:
            self._states.pop(ip_user_key, None)
