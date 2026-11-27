"""OAT-016 (Skewing), OAT-017 (Spamming) & OAT-019 (Account Creation) — Form & vote guards.

Defensive controls:
1. Honeypot field check: hidden input that human users leave blank; automated form fillers often populate it.
2. Minimum form fill-time check: reject submissions completed impossibly fast (< 2 seconds after render).
3. `UniqueActionGuard`: enforce 1 vote/rating/review per `(user_or_ip, target_id)` to prevent metric skewing.
"""

from __future__ import annotations

import threading
import time

from fastapi import HTTPException


class FormAntiSpamGuard:
    """Validates form submissions against basic automated spam/account-creation bots."""

    def __init__(self, *, min_submit_seconds: float = 2.0) -> None:
        self.min_submit_seconds = min_submit_seconds

    def validate(
        self,
        *,
        honeypot_value: str = "",
        form_rendered_at: float,
        now: float | None = None,
    ) -> None:
        """Raise HTTP 400 if honeypot is filled or submission happened too fast."""
        if honeypot_value.strip():
            raise HTTPException(status_code=400, detail="Invalid form submission.")

        current = time.time() if now is None else now
        elapsed = current - form_rendered_at
        if elapsed < self.min_submit_seconds:
            raise HTTPException(
                status_code=400,
                detail="Submission too fast. Please wait a moment and try again.",
            )


class UniqueActionGuard:
    """Prevents OAT-016 metric skewing (duplicate votes, ratings, likes per actor & target)."""

    def __init__(self) -> None:
        self._recorded: set[tuple[str, str]] = set()
        self._lock = threading.Lock()

    def record_once(self, actor_id: str, target_id: str) -> bool:
        """Return True on first action; raise HTTP 409 if actor already acted on target."""
        key = (actor_id.strip().lower(), target_id.strip())
        with self._lock:
            if key in self._recorded:
                raise HTTPException(
                    status_code=409,
                    detail="Action already recorded for this item.",
                )
            self._recorded.add(key)
            return True
