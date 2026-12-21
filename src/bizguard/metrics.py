"""Lightweight metrics for bizguard: an optional callback plus an in-memory counter.

Metrics are a side channel. A broken counter or callback never changes the verdict.
"""

from __future__ import annotations

import threading
from typing import Any

from .decisions import Decision


class Metrics:
    """Thread-safe counters over decisions and latency.

    Use it as the guard's ``metrics`` sink:

        metrics = Metrics()
        guard = Guard(policy, metrics=metrics)
        ...
        print(metrics.snapshot())
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._checks = 0
        self._by_action: dict[str, int] = {}
        self._by_reason: dict[str, int] = {}
        self._total_us = 0.0
        self._max_us = 0.0

    def __call__(self, decision: Decision, latency_us: float) -> None:
        with self._lock:
            self._checks += 1
            action = decision.action.value
            self._by_action[action] = self._by_action.get(action, 0) + 1
            reason = decision.reason_code
            self._by_reason[reason] = self._by_reason.get(reason, 0) + 1
            self._total_us += latency_us
            if latency_us > self._max_us:
                self._max_us = latency_us

    def snapshot(self) -> dict[str, Any]:
        """A point-in-time copy of the counters."""
        with self._lock:
            average = self._total_us / self._checks if self._checks else 0.0
            return {
                "checks": self._checks,
                "by_action": dict(self._by_action),
                "by_reason": dict(self._by_reason),
                "avg_us": round(average, 2),
                "max_us": round(self._max_us, 2),
            }