"""
llm_breaker.py — process-wide circuit breaker for the shared Groq quota.

All Groq callers (Layer 3 commentary, portfolio commentary, news/agent
scoring) share one API key and one TPD/RPM budget. When any caller hits a
429, we record "blocked until T"; other callers check is_blocked() before
spending a request, so we stop hammering Groq during a known rate-limit
window and don't push the recovery time further out.

In-process only (single Flask worker). For multi-worker setups this would
need Redis.
"""

import re
import time
import logging
import threading
from typing import Optional

logger = logging.getLogger(__name__)

# Hard ceiling so a malformed retry-after can't lock us out forever.
_MAX_BLOCK_SECONDS = 900  # 15 minutes
_DEFAULT_BLOCK_SECONDS = 60.0

_lock = threading.Lock()
_blocked_until: float = 0.0  # monotonic seconds; 0 means not blocked

# Matches Groq's "try again in 9m26.784s" / "1h2m3s" / "45s" form.
_TRY_AGAIN_RE = re.compile(r"try again in\s+([0-9hms\.]+)", re.IGNORECASE)
_DURATION_RE = re.compile(
    r"^(?:(\d+)h)?(?:(\d+)m)?(?:(\d+(?:\.\d+)?)s)?$",
    re.IGNORECASE,
)


def parse_retry_after(text: str) -> Optional[float]:
    """Extract "try again in Xm Ys" from a 429 message body. Returns seconds or None."""
    if not text:
        return None
    m = _TRY_AGAIN_RE.search(text)
    if not m:
        return None
    token = m.group(1).rstrip(".")  # drop sentence-ending period: "9m26.784s." -> "9m26.784s"
    parts = _DURATION_RE.match(token)
    if not parts:
        return None
    h, mn, s = parts.groups()
    total = 0.0
    if h:
        total += int(h) * 3600
    if mn:
        total += int(mn) * 60
    if s:
        total += float(s)
    return total if total > 0 else None


def extract_retry_after_from_exc(exc) -> Optional[float]:
    """Best-effort retry-after extraction from an SDK exception (headers, then body)."""
    try:
        headers = getattr(getattr(exc, "response", None), "headers", None) or {}
        for k in ("retry-after-ms", "Retry-After-Ms"):
            if k in headers:
                return float(headers[k]) / 1000.0
        for k in ("retry-after", "Retry-After"):
            if k in headers:
                return float(headers[k])
    except (TypeError, ValueError, AttributeError):
        pass
    return parse_retry_after(str(exc) if exc else "")


def is_blocked() -> bool:
    return time.monotonic() < _blocked_until


def seconds_remaining() -> float:
    return max(0.0, _blocked_until - time.monotonic())


def mark_rate_limited(retry_after_seconds: Optional[float], source: str = "unknown") -> None:
    """Open the breaker until now + retry_after. Earlier expiries are ignored."""
    global _blocked_until
    seconds = retry_after_seconds if (retry_after_seconds and retry_after_seconds > 0) else _DEFAULT_BLOCK_SECONDS
    seconds = min(seconds, _MAX_BLOCK_SECONDS)
    with _lock:
        new_until = time.monotonic() + seconds
        if new_until > _blocked_until:
            _blocked_until = new_until
            logger.warning("LLM breaker tripped by %s; blocking Groq calls for %.1fs", source, seconds)


def reset() -> None:
    """Force-close the breaker (test hook / manual override)."""
    global _blocked_until
    with _lock:
        _blocked_until = 0.0
