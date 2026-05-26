from __future__ import annotations

import threading
import time
from collections import deque


class SlidingWindowLimiter:
    def __init__(self) -> None:
        self._events: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def check(self, key: str, *, limit: int, window_seconds: int) -> tuple[bool, int]:
        if limit <= 0 or window_seconds <= 0:
            return True, 0

        now = time.time()
        window_start = now - window_seconds

        with self._lock:
            queue = self._events.setdefault(key, deque())
            while queue and queue[0] < window_start:
                queue.popleft()

            if len(queue) >= limit:
                retry_after = max(1, int(queue[0] + window_seconds - now))
                return False, retry_after

            queue.append(now)
            return True, 0


RATE_LIMITER = SlidingWindowLimiter()
