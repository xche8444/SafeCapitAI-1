import time


class CommentaryCache:
    """In-memory TTL cache keyed by (ticker, lang). Thread-safe for read-heavy workloads."""

    def __init__(self, ttl: int = 1800):
        self._store: dict = {}
        self._ttl = ttl

    def get(self, key: str):
        entry = self._store.get(key)
        if entry and time.time() - entry["ts"] < self._ttl:
            return entry["value"]
        return None

    def set(self, key: str, value):
        self._store[key] = {"value": value, "ts": time.time()}

    def invalidate(self, key: str):
        self._store.pop(key, None)
