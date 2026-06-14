from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

try:
    from database.db_pool import get_cursor
except Exception:  # pragma: no cover
    get_cursor = None  # type: ignore


_INTERVAL_WINDOWS = {
    "1h": 200,
    "1d": 200,
    "1wk": 200,
}


_FAMILY_WEIGHTS = {
    "candlestick": 1,
    "chart": 2,
    "harmonic": 3,
}


def _normalize_symbol(symbol: str | None) -> str:
    return (symbol or "").strip().upper()


def _normalize_interval(interval: str | None) -> str:
    value = (interval or "1d").strip().lower()
    return value if value in _INTERVAL_WINDOWS else "1d"


def _normalize_score(raw_score: float) -> int:
    # Keep compatible with the old UI's 1-100 style score without importing
    # the old pipeline.config dependency tree.
    return max(1, min(100, int(round(50 + raw_score * 10))))


def _aggregate_rows(rows: List[Tuple[Any, ...]]) -> Tuple[str, int, List[str], List[Dict[str, Any]]]:
    raw_score = 0.0
    details: List[str] = []
    patterns: List[Dict[str, Any]] = []

    for pattern_name, direction, family, score, ref_time in rows:
        family_key = (family or "candlestick").lower()
        weight = _FAMILY_WEIGHTS.get(family_key, 1)

        if direction == "bullish":
            raw_score += weight
            details.append(f"+{weight} ({pattern_name})")
        elif direction == "bearish":
            raw_score -= weight
            details.append(f"-{weight} ({pattern_name})")

        patterns.append({
            "pattern": pattern_name,
            "signal": direction,
            "family": family,
            "score": score,
            "time": ref_time.isoformat() if hasattr(ref_time, "isoformat") else ref_time,
        })

    final = "bullish" if raw_score > 0 else "bearish" if raw_score < 0 else "neutral"
    return final, _normalize_score(raw_score), details, patterns


def get_chart_pattern_summary(symbol: str, interval: str = "1d") -> Optional[Dict[str, Any]]:
    if get_cursor is None:
        raise RuntimeError("Database pool is unavailable")

    ticker = _normalize_symbol(symbol)
    selected_interval = _normalize_interval(interval)

    if not ticker:
        raise ValueError("symbol is required")

    interval_rows: Dict[str, List[Tuple[Any, ...]]] = {}

    with get_cursor() as cur:
        for item_interval, window in _INTERVAL_WINDOWS.items():
            cur.execute(
                """
                SELECT pattern_name, direction, pattern_family, score,
                       COALESCE(pattern_end_time, pattern_start_time, reference_time) AS ref_time
                FROM detected_patterns
                WHERE ticker = %s AND time_interval = %s
                ORDER BY ref_time DESC NULLS LAST
                LIMIT %s
                """,
                (ticker, item_interval, window),
            )
            interval_rows[item_interval] = cur.fetchall() or []

        cur.execute(
            """
            SELECT overall_technical_context, explanation_text, context_window_end_time
            FROM pattern_context_last5
            WHERE ticker = %s
            ORDER BY context_window_end_time DESC NULLS LAST
            LIMIT 1
            """,
            (ticker,),
        )
        context_row = cur.fetchone()

    selected_rows = interval_rows.get(selected_interval, [])
    fallback_rows = selected_rows or interval_rows.get("1h", []) or interval_rows.get("1d", []) or interval_rows.get("1wk", [])

    if not fallback_rows:
        return None

    final, score, details, patterns = _aggregate_rows(fallback_rows)
    short_final, short_score, _, short_patterns = _aggregate_rows(interval_rows.get("1h", []))
    mid_final, mid_score, _, mid_patterns = _aggregate_rows(interval_rows.get("1d", []))
    long_final, long_score, _, long_patterns = _aggregate_rows(interval_rows.get("1wk", []))

    interpretation = f"{ticker}: Overall {final} trend based on recent chart pattern analysis."
    last_updated = None

    if context_row:
        ctx_overall, ctx_explanation, ctx_time = context_row
        context_map = {"Positive": "bullish", "Negative": "bearish", "Neutral": "neutral"}
        final = context_map.get(ctx_overall, final)
        if ctx_explanation:
            interpretation = ctx_explanation
        if ctx_time:
            last_updated = ctx_time.isoformat() if hasattr(ctx_time, "isoformat") else ctx_time

    return {
        "symbol": ticker,
        "interval": selected_interval,
        "topPatterns": patterns[:5],
        "timeframeSummary": {
            "shortTerm": {
                "trend": short_final,
                "value": short_score,
                "confidence": short_score,
                "patterns": [p["pattern"] for p in short_patterns[:10]],
            } if short_patterns else None,
            "midTerm": {
                "trend": mid_final,
                "value": mid_score,
                "confidence": mid_score,
                "patterns": [p["pattern"] for p in mid_patterns[:10]],
            } if mid_patterns else None,
            "longTerm": {
                "trend": long_final,
                "value": long_score,
                "confidence": long_score,
                "patterns": [p["pattern"] for p in long_patterns[:10]],
            } if long_patterns else None,
        },
        "overallSignal": final,
        "confidence": score,
        "score": score,
        "interpretation": interpretation,
        "details": details,
        "cached": True,
        "lastUpdated": last_updated,
    }
