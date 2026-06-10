from __future__ import annotations

import unittest
from unittest.mock import patch

from backend.app.cache import TTLCache


class TTLCacheTests(unittest.TestCase):
    def test_get_returns_none_for_missing_key(self) -> None:
        cache = TTLCache()

        self.assertIsNone(cache.get("missing"))

    def test_set_then_get_returns_cached_value_before_expiry(self) -> None:
        cache = TTLCache()

        with patch("backend.app.cache.time.time", return_value=100.0):
            cache.set("market:germany", {"name": "Germany"}, ttl_seconds=30)

        with patch("backend.app.cache.time.time", return_value=120.0):
            self.assertEqual(cache.get("market:germany"), {"name": "Germany"})

    def test_get_returns_none_and_removes_value_after_expiry(self) -> None:
        cache = TTLCache()

        with patch("backend.app.cache.time.time", return_value=100.0):
            cache.set("company:abc", {"id": "abc"}, ttl_seconds=10)

        with patch("backend.app.cache.time.time", return_value=111.0):
            self.assertIsNone(cache.get("company:abc"))

        self.assertNotIn("company:abc", cache._store)

    def test_get_or_set_uses_loader_only_on_cache_miss(self) -> None:
        cache = TTLCache()
        loader_calls = 0

        def loader() -> dict[str, str]:
            nonlocal loader_calls
            loader_calls += 1
            return {"value": "loaded"}

        with patch("backend.app.cache.time.time", return_value=200.0):
            first = cache.get_or_set("filters", ttl_seconds=60, loader=loader)

        with patch("backend.app.cache.time.time", return_value=220.0):
            second = cache.get_or_set("filters", ttl_seconds=60, loader=loader)

        self.assertEqual(first, {"value": "loaded"})
        self.assertEqual(second, {"value": "loaded"})
        self.assertEqual(loader_calls, 1)

    def test_get_or_set_reloads_after_expiry(self) -> None:
        cache = TTLCache()
        loader_calls = 0

        def loader() -> dict[str, int]:
            nonlocal loader_calls
            loader_calls += 1
            return {"version": loader_calls}

        with patch("backend.app.cache.time.time", return_value=300.0):
            first = cache.get_or_set("overview", ttl_seconds=15, loader=loader)

        with patch("backend.app.cache.time.time", return_value=320.0):
            second = cache.get_or_set("overview", ttl_seconds=15, loader=loader)

        self.assertEqual(first, {"version": 1})
        self.assertEqual(second, {"version": 2})
        self.assertEqual(loader_calls, 2)

    def test_clear_removes_all_cached_entries(self) -> None:
        cache = TTLCache()

        with patch("backend.app.cache.time.time", return_value=400.0):
            cache.set("markets", ["germany"], ttl_seconds=30)
            cache.set("companies", ["abc"], ttl_seconds=30)

        cache.clear()

        self.assertEqual(cache._store, {})


if __name__ == "__main__":
    unittest.main()
