"""Canonical ticker list for the 21-stock watchlist.

Source of truth is the main DB's `assets` table; this module caches it
in-process and falls back to a hardcoded list if the DB is unavailable.
"""
from __future__ import annotations

import logging
from typing import List, Optional

logger = logging.getLogger(__name__)

# Fallback list (matches assets table snapshot 2026-05-25).
_FALLBACK_TICKERS: List[str] = [
    "AAPL", "BA", "BAC", "BRK-B", "CAT", "CVX", "GOOGL", "GS",
    "JNJ", "JPM", "MA", "META", "MS", "MSFT", "NVDA", "PG",
    "UNH", "USO", "V", "WMT", "XOM",
]

_cache: Optional[List[str]] = None


def get_active_tickers(refresh: bool = False) -> List[str]:
    """Return the watchlist tickers (cached per process)."""
    global _cache
    if _cache is not None and not refresh:
        return _cache

    try:
        import sys
        import os
        sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
        from db.connection import get_connection

        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT ticker FROM assets ORDER BY ticker")
            tickers = [r[0] for r in cur.fetchall()]
            cur.close()

        if tickers:
            _cache = tickers
            return _cache
    except Exception as exc:
        logger.warning("get_active_tickers DB lookup failed, using fallback: %s", exc)

    _cache = list(_FALLBACK_TICKERS)
    return _cache
