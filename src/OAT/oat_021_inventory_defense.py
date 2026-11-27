"""OAT-005 (Scalping), OAT-006 (Expediting) & OAT-021 (Denial of Inventory) — Inventory hold guard.

Defensive controls:
1. Short TTL reservation holds: items added to cart/held automatically expire if checkout is not completed.
2. Per-user / per-session maximum hold quota: prevents a single bot from locking all stock.
3. Atomic stock check & automatic cleanup of expired holds before granting new reservations.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass

from fastapi import HTTPException


@dataclass(slots=True)
class _Hold:
    actor_id: str
    sku: str
    quantity: int
    expires_at: float


class InventoryHoldManager:
    """Manages TTL-bounded inventory reservations with per-actor quotas."""

    def __init__(
        self,
        initial_stock: dict[str, int],
        *,
        hold_ttl_seconds: int = 300,
        max_qty_per_actor_per_sku: int = 2,
    ) -> None:
        self._stock: dict[str, int] = dict(initial_stock)
        self.hold_ttl_seconds = hold_ttl_seconds
        self.max_qty_per_actor_per_sku = max_qty_per_actor_per_sku
        self._holds: list[_Hold] = []
        self._lock = threading.Lock()

    def _purge_expired(self, current: float) -> None:
        self._holds = [h for h in self._holds if h.expires_at > current]

    def available_stock(self, sku: str, *, now: float | None = None) -> int:
        current = time.monotonic() if now is None else now
        with self._lock:
            self._purge_expired(current)
            total = self._stock.get(sku, 0)
            held = sum(h.quantity for h in self._holds if h.sku == sku)
            return max(0, total - held)

    def reserve(
        self,
        actor_id: str,
        sku: str,
        quantity: int = 1,
        *,
        now: float | None = None,
    ) -> int:
        """Reserve `quantity` units for `actor_id` with TTL; returns remaining available stock."""
        if quantity < 1:
            raise HTTPException(status_code=400, detail="Quantity must be >= 1.")

        current = time.monotonic() if now is None else now
        with self._lock:
            self._purge_expired(current)
            actor_held = sum(
                h.quantity for h in self._holds if h.actor_id == actor_id and h.sku == sku
            )
            if actor_held + quantity > self.max_qty_per_actor_per_sku:
                raise HTTPException(
                    status_code=409,
                    detail=f"Reservation limit exceeded (max {self.max_qty_per_actor_per_sku} per user).",
                )

            total = self._stock.get(sku, 0)
            total_held = sum(h.quantity for h in self._holds if h.sku == sku)
            remaining = total - total_held
            if quantity > remaining:
                raise HTTPException(status_code=409, detail="Insufficient available inventory.")

            self._holds.append(
                _Hold(
                    actor_id=actor_id,
                    sku=sku,
                    quantity=quantity,
                    expires_at=current + self.hold_ttl_seconds,
                )
            )
            return remaining - quantity
