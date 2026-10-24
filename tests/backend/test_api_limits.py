from __future__ import annotations

import gc
import sys
import unittest
from pathlib import Path
from unittest.mock import patch


BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from services import assistant_runtime_guards  # noqa: E402
from services.assistant_runtime_guards import try_acquire_session_gate  # noqa: E402
from services.bounded_cache import BoundedLRUDict, BoundedTTLCache  # noqa: E402
from services.request_limiter import SlidingWindowLimiter  # noqa: E402


class BoundedLRUDictTests(unittest.TestCase):
    def test_evicts_the_least_recently_used_entry(self):
        cache = BoundedLRUDict(max_entries=2)
        cache["a"] = 1
        cache["b"] = 2
        cache["a"]  # touch: b becomes the least recently used
        cache["c"] = 3

        self.assertEqual(len(cache), 2)
        self.assertNotIn("b", cache)
        self.assertEqual(cache["a"], 1)
        self.assertEqual(cache["c"], 3)

    def test_get_returns_default_for_missing_keys(self):
        cache = BoundedLRUDict(max_entries=1)
        self.assertIsNone(cache.get("missing"))
        self.assertEqual(cache.get("missing", {}), {})


class BoundedTTLCacheTests(unittest.TestCase):
    def test_entries_expire(self):
        with patch("services.bounded_cache.time.monotonic", return_value=1000.0):
            cache = BoundedTTLCache(max_entries=10, ttl_seconds=60)
            cache.set("actor", "state")
            self.assertEqual(cache.get("actor"), "state")

        with patch("services.bounded_cache.time.monotonic", return_value=1061.0):
            self.assertIsNone(cache.get("actor"))
            self.assertEqual(len(cache), 0)

    def test_reads_refresh_the_expiry(self):
        cache = BoundedTTLCache(max_entries=10, ttl_seconds=60)
        with patch("services.bounded_cache.time.monotonic", return_value=1000.0):
            cache.set("actor", "state")
        with patch("services.bounded_cache.time.monotonic", return_value=1050.0):
            self.assertEqual(cache.get("actor"), "state")
        with patch("services.bounded_cache.time.monotonic", return_value=1100.0):
            self.assertEqual(cache.get("actor"), "state")

    def test_entry_count_is_capped(self):
        cache = BoundedTTLCache(max_entries=3, ttl_seconds=600)
        for index in range(10):
            cache.set(f"actor-{index}", index)
        self.assertEqual(len(cache), 3)
        self.assertEqual(cache.get("actor-9"), 9)

    def test_get_or_create_reuses_state(self):
        cache = BoundedTTLCache(max_entries=4, ttl_seconds=600)
        first = cache.get_or_create("actor", list)
        first.append("hit")
        second = cache.get_or_create("actor", list)
        self.assertIs(first, second)
        self.assertEqual(second, ["hit"])


class SlidingWindowLimiterTests(unittest.TestCase):
    def test_limit_is_enforced_inside_the_window(self):
        limiter = SlidingWindowLimiter(max_keys=10)
        self.assertTrue(limiter.check("actor", limit=2, window_seconds=60)[0])
        self.assertTrue(limiter.check("actor", limit=2, window_seconds=60)[0])
        allowed, retry_after = limiter.check("actor", limit=2, window_seconds=60)
        self.assertFalse(allowed)
        self.assertGreaterEqual(retry_after, 1)

    def test_key_space_stays_bounded(self):
        limiter = SlidingWindowLimiter(max_keys=5)
        for index in range(50):
            limiter.check(f"actor-{index}", limit=10, window_seconds=60)
        self.assertLessEqual(limiter.tracked_keys(), 5)

    def test_prune_drops_idle_keys(self):
        limiter = SlidingWindowLimiter(max_keys=100)
        limiter.check("actor", limit=10, window_seconds=60)
        self.assertEqual(limiter.prune(window_seconds=0), 1)
        self.assertEqual(limiter.tracked_keys(), 0)


class SessionGateTests(unittest.TestCase):
    def tearDown(self):
        assistant_runtime_guards._SESSION_LOCKS.clear()

    def test_released_session_gates_are_not_retained(self):
        handle = try_acquire_session_gate("session-from-client")
        self.assertIsNotNone(handle)
        self.assertEqual(len(assistant_runtime_guards._SESSION_LOCKS), 1)

        handle.release()
        del handle
        gc.collect()

        self.assertEqual(len(assistant_runtime_guards._SESSION_LOCKS), 0)

    def test_random_session_ids_do_not_accumulate(self):
        for index in range(200):
            handle = try_acquire_session_gate(f"random-{index}")
            self.assertIsNotNone(handle)
            handle.release()
            del handle
        gc.collect()
        self.assertEqual(len(assistant_runtime_guards._SESSION_LOCKS), 0)


if __name__ == "__main__":
    unittest.main()
