"""In-process sliding-window rate limiting for tool calls.

Single-process and in-memory: each ``RateLimiter`` tracks timestamps per bucket.
Counts only; it never stores arguments. A shared limiter can be passed to several
guards in the same process.
"""

from __future__ import annotations

import threading
import time
from collections import deque

Bucket = tuple[str, str]


class RateLimiter:
    """A thread-safe sliding-window counter keyed by ``(tool, bucket)``."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hits: dict[Bucket, deque[float]] = {}

    def allow(self, key: Bucket, max_calls: int, window_seconds: float, *, now: float | None = None) -> bool:
        """Record a hit and return True if the call is within the window budget."""
        moment = time.monotonic() if now is None else now
        cutoff = moment - window_seconds
        with self._lock:
            hits = self._hits.setdefault(key, deque())
            while hits and hits[0] <= cutoff:
                hits.popleft()
            if len(hits) >= max_calls:
                return False
            hits.append(moment)
            return True

    def reset(self, key: Bucket | None = None) -> None:
        """Forget one bucket, or every bucket when *key* is None."""
        with self._lock:
            if key is None:
                self._hits.clear()
            else:
                self._hits.pop(key, None)