"""Bounded in-memory containers for per-worker request state.

Every structure here is deliberately process-local. The deployment runs several
Gunicorn workers, so these are fairness and cost guards, never a security or
correctness boundary. The single guarantee each helper makes is that it cannot
grow without bound when keys come from clients.
"""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from typing import Any, Callable, Hashable


class BoundedLRUDict(OrderedDict):
    """An ``OrderedDict`` that evicts the least recently used entry.

    ``dict``-style access keeps working, so callers may keep using ``in``,
    ``cache[key]`` and ``cache[key] = value`` without rewrites.

    Gunicorn runs several request threads per worker and the stats warm-up runs
    in a background thread, so reads and writes overlap. Without the lock a
    reader can lose its key to an eviction between the lookup and
    ``move_to_end`` and raise ``KeyError`` from a cache hit.
    """

    def __init__(self, max_entries: int = 128):
        super().__init__()
        self.max_entries = max(1, int(max_entries))
        self._lock = threading.RLock()

    def __getitem__(self, key):
        with self._lock:
            value = super().__getitem__(key)
            self.move_to_end(key)
            return value

    def get(self, key, default=None):
        try:
            return self[key]
        except KeyError:
            return default

    def __setitem__(self, key, value):
        with self._lock:
            super().__setitem__(key, value)
            self.move_to_end(key)
            while len(self) > self.max_entries:
                self.popitem(last=False)

    def setdefault(self, key, default=None):
        with self._lock:
            if key in self:
                return self[key]
            self[key] = default
            return default


class BoundedTTLCache:
    """A thread-safe mapping with a sliding TTL and a hard entry cap.

    Reads refresh the entry's expiry (sliding window) and its recency, so an
    active actor keeps its state while idle actors are dropped.
    """

    def __init__(self, max_entries: int = 10_000, ttl_seconds: float = 1_800.0):
        self.max_entries = max(1, int(max_entries))
        self.ttl_seconds = max(1.0, float(ttl_seconds))
        self._entries: OrderedDict[Hashable, tuple[float, Any]] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key, default=None):
        now = time.monotonic()
        with self._lock:
            item = self._entries.get(key)
            if item is None:
                return default
            expires_at, value = item
            if expires_at <= now:
                self._entries.pop(key, None)
                return default
            self._entries[key] = (now + self.ttl_seconds, value)
            self._entries.move_to_end(key)
            return value

    def get_or_create(self, key, factory: Callable[[], Any]):
        now = time.monotonic()
        with self._lock:
            item = self._entries.get(key)
            if item is not None and item[0] > now:
                value = item[1]
                self._entries[key] = (now + self.ttl_seconds, value)
                self._entries.move_to_end(key)
                return value
            value = factory()
            self._entries[key] = (now + self.ttl_seconds, value)
            self._entries.move_to_end(key)
            self._evict_locked()
            return value

    def set(self, key, value) -> None:
        now = time.monotonic()
        with self._lock:
            self._entries[key] = (now + self.ttl_seconds, value)
            self._entries.move_to_end(key)
            self._evict_locked()

    def pop(self, key, default=None):
        with self._lock:
            item = self._entries.pop(key, None)
            return default if item is None else item[1]

    def prune(self) -> int:
        """Drop expired entries and return how many were removed."""
        now = time.monotonic()
        removed = 0
        with self._lock:
            for key in [key for key, (expires_at, _) in self._entries.items() if expires_at <= now]:
                self._entries.pop(key, None)
                removed += 1
        return removed

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._entries)

    def _evict_locked(self) -> None:
        while len(self._entries) > self.max_entries:
            self._entries.popitem(last=False)
