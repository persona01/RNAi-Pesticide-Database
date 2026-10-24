"""Per-worker sliding-window request limiting.

The limiter is process-local by design; the authoritative abuse boundary is the
reverse proxy. Its own responsibility is to stay bounded when the key space is
chosen by clients.
"""

from __future__ import annotations

import os
import threading
import time
from collections import OrderedDict, deque

DEFAULT_MAX_KEYS = 20_000


def _configured_max_keys() -> int:
    raw = os.getenv("RATE_LIMITER_MAX_KEYS", "").strip()
    if not raw:
        return DEFAULT_MAX_KEYS
    try:
        return max(1, int(raw))
    except ValueError:
        return DEFAULT_MAX_KEYS


class SlidingWindowLimiter:
    def __init__(self, max_keys: int | None = None) -> None:
        self._events: OrderedDict[str, deque[float]] = OrderedDict()
        self._lock = threading.Lock()
        self._max_keys = max_keys if max_keys is not None else _configured_max_keys()

    def check(self, key: str, *, limit: int, window_seconds: int) -> tuple[bool, int]:
        if limit <= 0 or window_seconds <= 0:
            return True, 0

        now = time.time()
        window_start = now - window_seconds

        with self._lock:
            queue = self._events.get(key)
            if queue is None:
                queue = deque()
                self._events[key] = queue
            else:
                self._events.move_to_end(key)

            while queue and queue[0] < window_start:
                queue.popleft()

            if len(queue) >= limit:
                retry_after = max(1, int(queue[0] + window_seconds - now))
                return False, retry_after

            queue.append(now)
            self._evict_locked(window_seconds)
            return True, 0

    def tracked_keys(self) -> int:
        with self._lock:
            return len(self._events)

    def prune(self, window_seconds: int = 86400) -> int:
        """Drop keys whose events have all expired; return how many were removed."""
        cutoff = time.time() - window_seconds
        removed = 0
        with self._lock:
            for key in [key for key, queue in self._events.items() if not queue or queue[-1] < cutoff]:
                self._events.pop(key, None)
                removed += 1
        return removed

    def _evict_locked(self, window_seconds: int) -> None:
        if len(self._events) <= self._max_keys:
            return
        # Prefer dropping idle/expired keys before paying for a live one.
        cutoff = time.time() - window_seconds
        for key in [key for key, queue in self._events.items() if not queue or queue[-1] < cutoff]:
            self._events.pop(key, None)
            if len(self._events) <= self._max_keys:
                return
        while len(self._events) > self._max_keys:
            self._events.popitem(last=False)


RATE_LIMITER = SlidingWindowLimiter()
