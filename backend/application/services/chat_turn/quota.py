"""Anonymous turn quota — in-process rolling 24h window keyed by anon cookie id.

Single-container deployment makes an in-process dict acceptable for v1.
# TODO: move to the Redis layer in application/cache/price_cache.py when scaling
# beyond one backend container.
"""

import os
import threading
import time
from collections import deque
from datetime import datetime, timedelta, timezone
from typing import Deque, Dict, Optional, Tuple

DEFAULT_LIMIT = 3
WINDOW_SECONDS = 24 * 3600
_MAX_TRACKED_IDS = 50_000  # memory guard


def configured_limit() -> int:
    try:
        return max(1, int(os.getenv("CHAT_ANON_TURN_LIMIT", str(DEFAULT_LIMIT))))
    except ValueError:
        return DEFAULT_LIMIT


class AnonQuota:
    def __init__(self, limit: Optional[int] = None, window_seconds: int = WINDOW_SECONDS):
        self._limit = limit
        self._window = window_seconds
        self._hits: Dict[str, Deque[float]] = {}
        self._lock = threading.Lock()

    @property
    def limit(self) -> int:
        return self._limit if self._limit is not None else configured_limit()

    def _prune(self, bucket: Deque[float], now: float) -> None:
        cutoff = now - self._window
        while bucket and bucket[0] < cutoff:
            bucket.popleft()

    def check_and_increment(self, anon_id: str) -> Tuple[bool, int, str]:
        """Returns (allowed, remaining_after, reset_at_iso)."""
        now = time.time()
        with self._lock:
            if anon_id not in self._hits and len(self._hits) >= _MAX_TRACKED_IDS:
                self._hits.clear()  # crude but bounded; anon quota is best-effort
            bucket = self._hits.setdefault(anon_id, deque())
            self._prune(bucket, now)
            limit = self.limit
            if len(bucket) >= limit:
                reset_at = datetime.fromtimestamp(bucket[0] + self._window, tz=timezone.utc)
                return False, 0, reset_at.isoformat()
            bucket.append(now)
            remaining = limit - len(bucket)
            reset_at = datetime.fromtimestamp(bucket[0] + self._window, tz=timezone.utc)
            return True, remaining, reset_at.isoformat()

    def peek(self, anon_id: str) -> Tuple[int, str]:
        """Remaining turns without consuming one."""
        now = time.time()
        with self._lock:
            bucket = self._hits.get(anon_id)
            limit = self.limit
            if not bucket:
                return limit, (datetime.now(timezone.utc) + timedelta(seconds=self._window)).isoformat()
            self._prune(bucket, now)
            remaining = max(0, limit - len(bucket))
            anchor = bucket[0] if bucket else now
            reset_at = datetime.fromtimestamp(anchor + self._window, tz=timezone.utc)
            return remaining, reset_at.isoformat()
