"""Reusable in-memory Sliding Window Rate Limiter for FastAPI (production: back with Redis)."""

from __future__ import annotations

import threading
import time
from collections import deque
from dataclasses import dataclass

from fastapi import HTTPException, Request


@dataclass(slots=True)
class RateLimitResult:
    allowed: bool
    remaining: int
    retry_after_seconds: int


class SlidingWindowRateLimiter:
    """Limits requests per key (IP / user / IP+route) within a rolling time window."""

    def __init__(self, max_requests: int = 60, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._buckets: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def check(self, key: str, *, now: float | None = None) -> RateLimitResult:
        current = time.monotonic() if now is None else now
        cutoff = current - self.window_seconds

        with self._lock:
            bucket = self._buckets.setdefault(key, deque())
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= self.max_requests:
                retry_after = max(1, int(self.window_seconds - (current - bucket[0])) + 1)
                return RateLimitResult(allowed=False, remaining=0, retry_after_seconds=retry_after)

            bucket.append(current)
            return RateLimitResult(
                allowed=True,
                remaining=self.max_requests - len(bucket),
                retry_after_seconds=0,
            )

    def as_dependency(self, scope: str = "default"):
        """Return a FastAPI Depends()-compatible callable that enforces HTTP 429."""

        async def _enforce(request: Request) -> None:
            client_ip = request.client.host if request.client else "unknown"
            result = self.check(f"{scope}:{client_ip}")
            if not result.allowed:
                raise HTTPException(
                    status_code=429,
                    detail="Too many requests. Please slow down.",
                    headers={"Retry-After": str(result.retry_after_seconds)},
                )

        return _enforce
