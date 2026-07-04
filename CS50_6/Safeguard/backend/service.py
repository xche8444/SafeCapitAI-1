"""
backend/service.py — API business layer
Responsibility: provide CRUD operations for routes; writes are delegated to db/writer.py
"""
import sys
import os
import json
import numpy as np
from datetime import datetime, timezone, timedelta
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from db.connection import get_connection
from db.writer import insert_detected_pattern, insert_detected_patterns
from pipeline.config import FAMILY_WEIGHTS, normalize_score_to_1_100

_INTERVAL_WINDOWS = {
    "30m": 200,
    "1h": 200,
    "4h": 200,
    "1d": 200,
    "1wk": 200,
}


def _normalize_ticker(ticker: str | None) -> str:
    return (ticker or "").strip().upper()


_ensemble_cache_ready = False


def _ensure_ensemble_cache_table() -> None:
    """Create the ensemble_predictions cache table once per process."""
    global _ensemble_cache_ready
    if _ensemble_cache_ready:
        return
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS ensemble_predictions (
                    ticker        TEXT        NOT NULL,
                    interval      TEXT        NOT NULL,
                    computed_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    verdict       TEXT        NOT NULL,
                    probabilities JSONB       NOT NULL,
                    sub_scores    JSONB       NOT NULL,
                    PRIMARY KEY (ticker, interval, computed_at)
                )
                """
            )
            cur.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_ensemble_latest
                    ON ensemble_predictions (ticker, interval, computed_at DESC)
                """
            )
            conn.commit()
        _ensemble_cache_ready = True
    finally:
        conn.close()


def _safe_ensemble_result(ticker: str, interval: str, max_age_min: int = 30) -> dict | None:
    """Return the ensemble result for ticker/interval, via a 30-min DB cache.

    Cache hit (fresh row in ensemble_predictions) → return it (~10ms), avoiding
    18+ DB queries + 9 pkl loads + a yfinance earnings pull. Miss/stale → run the
    model, persist, and return. Returns None only if the model itself fails.
    """
    import logging
    _ensure_ensemble_cache_table()
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT verdict, probabilities, sub_scores
                FROM ensemble_predictions
                WHERE ticker = %s AND interval = %s
                  AND computed_at > NOW() - (%s * INTERVAL '1 minute')
                ORDER BY computed_at DESC
                LIMIT 1
                """,
                (ticker, interval, max_age_min),
            )
            row = cur.fetchone()
        if row:
            return {"verdict": row[0], "probabilities": row[1], "sub_scores": row[2]}

        # Cache miss/stale → compute fresh.
        from ensemble_model.predict import predict_for_ticker
        from ensemble_model.dataset_builder import _fetch_yf_earnings_history
        earnings_events = _fetch_yf_earnings_history(ticker)
        result = predict_for_ticker(ticker, interval, earnings_events=earnings_events or None)

        # Persist best-effort; a cache-write error must not fail the request.
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO ensemble_predictions
                        (ticker, interval, verdict, probabilities, sub_scores)
                    VALUES (%s, %s, %s, %s::jsonb, %s::jsonb)
                    ON CONFLICT (ticker, interval, computed_at) DO NOTHING
                    """,
                    (ticker, interval, result["verdict"],
                     json.dumps(result["probabilities"]), json.dumps(result["sub_scores"])),
                )
                conn.commit()
        except Exception as exc:
            conn.rollback()
            logging.getLogger(__name__).warning(
                "ensemble cache write failed for %s/%s: %s", ticker, interval, exc
            )
        return result
    except Exception as exc:
        logging.getLogger(__name__).warning(
            "Ensemble predict failed for %s/%s: %s", ticker, interval, exc
        )
        return None
    finally:
        conn.close()


def _aggregate_rows(rows: list[tuple]) -> tuple[str, int, list[str], list[dict]]:
    raw_score = 0
    details = []
    patterns = []
    for pattern_name, direction, family, _, _ in rows:
        w = FAMILY_WEIGHTS.get(family or "candlestick", 1)
        if direction == "bullish":
            raw_score += w
            details.append(f"+{w} ({pattern_name})")
        elif direction == "bearish":
            raw_score -= w
            details.append(f"-{w} ({pattern_name})")
        patterns.append({"pattern": pattern_name, "signal": direction, "family": family})
    
    final = "bullish" if raw_score > 0 else ("bearish" if raw_score < 0 else "neutral")

    normalized_score = normalize_score_to_1_100(raw_score)

    return final, normalized_score, details, patterns


# CREATE
def save_pattern(record: dict, conn=None, cur=None, auto_commit: bool = True):
    """
    Validate and persist a pattern record via the shared writer.
    Skips records where both start and end times are None.

    Uses COALESCE upsert in writer.py: on conflict, fills NULL fields
    without overwriting existing values.
    """
    start = record.get("pattern_start_time")
    end = record.get("pattern_end_time")
    if start is None and end is None:
        return

    pattern = {
        "ticker": record.get("ticker"),
        "pattern_name": record.get("pattern_name"),
        "pattern_family": record.get("pattern_family", "technical"),
        "direction": record.get("direction", "neutral"),
        "pattern_start_time": start,
        "pattern_end_time": end,
        "duration_bars": record.get("duration_bars", 1),
        "duration_hours": record.get("duration_hours", 1.0),
        "reference_time": record.get("reference_time") or end or start,
        "context_label": record.get("context_label", "Neutral"),
        "score": record.get("score"),
        "quality_note": record.get("quality_note"),
        "trend_before": record.get("trend_before"),
        "trend_after": record.get("trend_after"),
        "base_score": record.get("base_score"),
        "model_confidence": record.get("model_confidence"),
        "boost_model": record.get("boost_model"),
        "time_interval": record.get("time_interval", "1h"),
    }
    insert_detected_pattern(pattern, conn=conn, cur=cur, auto_commit=auto_commit)


def save_patterns_batch(records: list[dict]) -> int:
    """Batch save multiple detected patterns with one database connection."""
    patterns = []
    for record in records:
        start = record.get("pattern_start_time")
        end = record.get("pattern_end_time")
        if start is None and end is None:
            continue

        patterns.append({
            "ticker": record.get("ticker"),
            "pattern_name": record.get("pattern_name"),
            "pattern_family": record.get("pattern_family", "technical"),
            "direction": record.get("direction", "neutral"),
            "pattern_start_time": start,
            "pattern_end_time": end,
            "duration_bars": record.get("duration_bars", 1),
            "duration_hours": record.get("duration_hours", 1.0),
            "reference_time": record.get("reference_time") or end or start,
            "context_label": record.get("context_label", "Neutral"),
            "score": record.get("score"),
            "quality_note": record.get("quality_note"),
            "trend_before": record.get("trend_before"),
            "trend_after": record.get("trend_after"),
            "base_score": record.get("base_score"),
            "model_confidence": record.get("model_confidence"),
            "boost_model": record.get("boost_model"),
            "time_interval": record.get("time_interval", "1h"),
        })

    return insert_detected_patterns(patterns)


# READ
def get_all_patterns(ticker=None, limit: int = 200, time_interval: str | None = None):
    conn = get_connection()
    cur = conn.cursor()

    conditions = []
    params: list = []

    if ticker:
        conditions.append("ticker = %s")
        params.append(ticker)
    if time_interval:
        conditions.append("time_interval = %s")
        params.append(time_interval)

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    params.append(limit)

    cur.execute(
        f"""
        SELECT id, pattern_name, direction, pattern_start_time, pattern_end_time, score, time_interval
        FROM detected_patterns
        {where}
        ORDER BY COALESCE(pattern_end_time, pattern_start_time) DESC NULLS LAST
        LIMIT %s
        """,
        params,
    )
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [
        {
            "id": r[0], "name": r[1], "signal": r[2],
            "time": r[3], "end_time": r[4], "score": r[5],
            "time_interval": r[6],
        }
        for r in rows
    ]

def get_detection_interval_status(ticker: str, intervals: list[str] | None = None) -> dict:
    ticker = _normalize_ticker(ticker)
    intervals = intervals or list(_INTERVAL_WINDOWS.keys())

    if not ticker:
        return {interval: False for interval in intervals}

    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            """
            SELECT time_interval, COUNT(*)::int
            FROM detected_patterns
            WHERE ticker = %s
              AND time_interval = ANY(%s)
            GROUP BY time_interval
            """,
            (ticker, intervals),
        )
        rows = cur.fetchall()
    finally:
        cur.close()
        conn.close()

    counts = {row[0]: row[1] for row in rows}
    return {interval: counts.get(interval, 0) > 0 for interval in intervals}


# ── Trend Indicator (technical-analysis plan task 1-c) ────────────────
# A single headline market-direction indicator, shown prominently on the
# analysis screen to convey the overall picture "at a glance". Five states:
#     Bullish · Bearish · Sideways · Reversal Risk · High Volatility
# It reuses the multi-timeframe pattern trends built for the trend panel
# (task 1-b) for direction/reversal, and adds a real ATR-based volatility
# read for the "High Volatility" state.

_TREND_TF_WEIGHTS = {"1wk": 4.0, "1d": 3.0, "4h": 2.0, "1h": 1.5, "30m": 1.0}
_HIGHER_TFS = ("1wk", "1d", "4h")
_LOWER_TFS = ("1h", "30m")
# ATR(14)/price fraction at/above which the market is flagged "High Volatility".
_HIGH_VOL_ATR_PCT = float(os.getenv("TREND_HIGH_VOL_ATR_PCT", "0.05"))
# Weighted-vote magnitude needed to call a clear Bullish/Bearish direction.
_DIRECTION_THRESHOLD = float(os.getenv("TREND_DIRECTION_THRESHOLD", "2.0"))


def _tf_signed(trend) -> int:
    """Map a trend label to +1 (up) / -1 (down) / 0 (neutral or missing)."""
    t = (trend or "").strip().lower()
    if t in ("bullish", "positive"):
        return 1
    if t in ("bearish", "negative"):
        return -1
    return 0


def classify_trend_indicator(trends: dict, volatility_pct: float | None = None) -> dict:
    """Pure classifier for the headline trend indicator.

    Args:
        trends: maps a timeframe key (30m/1h/4h/1d/1wk) to a trend label
                ('bullish'/'bearish'/'neutral'/None).
        volatility_pct: ATR(14)/price fraction, or None when unavailable.

    Returns a dict: {state, confidence, reason, score, strength, volatilityPct}.
    """
    weighted = 0.0
    max_weight = 0.0
    coverage = 0
    for k, w in _TREND_TF_WEIGHTS.items():
        s = _tf_signed(trends.get(k))
        if s != 0:
            weighted += s * w
            max_weight += w
            coverage += 1

    higher_net = sum(_tf_signed(trends.get(k)) * _TREND_TF_WEIGHTS[k] for k in _HIGHER_TFS)
    lower_net = sum(_tf_signed(trends.get(k)) * _TREND_TF_WEIGHTS[k] for k in _LOWER_TFS)
    strength = (abs(weighted) / max_weight) if max_weight else 0.0

    if strength >= 0.66 and coverage >= 3:
        confidence = "High"
    elif strength >= 0.33 and coverage >= 2:
        confidence = "Medium"
    else:
        confidence = "Low"

    # Precedence: a real volatility spike first, then a higher/lower-timeframe
    # conflict (reversal), then the weighted direction.
    if volatility_pct is not None and volatility_pct >= _HIGH_VOL_ATR_PCT:
        state = "High Volatility"
        reason = (
            f"Elevated volatility (ATR {volatility_pct * 100:.1f}% of price) — "
            "manage position size and avoid over-trading."
        )
        confidence = "High" if volatility_pct >= _HIGH_VOL_ATR_PCT * 1.5 else "Medium"
    elif max_weight == 0:
        state = "Sideways"
        reason = "No directional pattern signal across timeframes yet."
        confidence = "Low"
    elif (higher_net > 0 and lower_net < 0) or (higher_net < 0 and lower_net > 0):
        state = "Reversal Risk"
        hi = "bullish" if higher_net > 0 else "bearish"
        lo = "bullish" if lower_net > 0 else "bearish"
        reason = (
            f"Higher timeframes {hi} while lower timeframes {lo} — "
            "possible turning point."
        )
    elif weighted >= _DIRECTION_THRESHOLD:
        state = "Bullish"
        reason = "Upward agreement across weighted timeframes."
    elif weighted <= -_DIRECTION_THRESHOLD:
        state = "Bearish"
        reason = "Downward agreement across weighted timeframes."
    else:
        state = "Sideways"
        reason = "Mixed or weak signals — no clear directional edge."

    return {
        "state": state,
        "confidence": confidence,
        "reason": reason,
        "score": round(weighted, 2),
        "strength": round(strength, 2),
        "volatilityPct": round(volatility_pct, 4) if volatility_pct is not None else None,
    }


def _compute_volatility_pct(ticker: str) -> float | None:
    """ATR(14)/close on daily bars as a volatility read.

    Guarded end to end: disabled via TREND_INDICATOR_VOLATILITY=0, and any
    failure (network, sparse data) returns None so the indicator degrades to
    direction-only rather than erroring on the cached path.
    """
    if os.getenv("TREND_INDICATOR_VOLATILITY", "1") == "0":
        return None
    try:
        from pipeline.fetcher import fetch_ohlcv

        df = fetch_ohlcv(ticker, period="3mo", interval="1d")
        if df is None or df.empty or len(df) < 15:
            return None

        high = df["High"].astype(float).to_numpy()
        low = df["Low"].astype(float).to_numpy()
        close = df["Close"].astype(float).to_numpy()
        prev_close = close[:-1]
        true_range = np.maximum(
            high[1:] - low[1:],
            np.maximum(np.abs(high[1:] - prev_close), np.abs(low[1:] - prev_close)),
        )
        atr = float(np.mean(true_range[-14:]))
        ref = float(close[-1])
        if ref <= 0:
            return None
        return atr / ref
    except Exception as exc:  # pragma: no cover - defensive I/O guard
        print(f"[trend-indicator] volatility calc failed for {ticker}: {exc}")
        return None


# CACHED DETECTION RESULT
def get_cached_detection_result(ticker: str) -> dict | None:
    """
    Reconstruct a detection result from DB in the same format as detection_tasks.py.
    Returns None if no data exists; the route layer then decides whether to trigger live detection.

    Return format matches /api/run-detection:
        {patterns, final, score, details, interpretation, cached: True, last_updated}
    """
    conn = get_connection()
    cur = conn.cursor()

    interval_rows: dict[str, list[tuple]] = {}
    for interval, window in _INTERVAL_WINDOWS.items():
        cur.execute(
            """
            SELECT pattern_name, direction, pattern_family, score,
                   COALESCE(pattern_end_time, pattern_start_time) AS ref_time
            FROM detected_patterns
            WHERE ticker = %s AND time_interval = %s
            ORDER BY ref_time DESC NULLS LAST
            LIMIT %s
            """,
            (ticker, interval, window),
        )
        interval_rows[interval] = cur.fetchall()

    # Read context_last5 (overall direction + explanation text)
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
    ctx = cur.fetchone()
    cur.close()
    conn.close()

    rows_1h = interval_rows.get("1h", [])
    rows_4h = interval_rows.get("4h", [])
    
    micro_final, micro_score, _, micro_patterns = _aggregate_rows(interval_rows.get("30m", []))
    short_final, short_score, _, short_patterns = _aggregate_rows(rows_1h)
    four_hour_final, four_hour_score, _, four_hour_patterns = _aggregate_rows(rows_4h)
    mid_final, mid_score, _, mid_patterns = _aggregate_rows(interval_rows.get("1d", []))
    
    long_final, long_score, _, long_patterns = _aggregate_rows(interval_rows.get("1wk", []))
    patterns = short_patterns
    details = []
    final = short_final
    score = short_score

    print("30m rows:", len(micro_patterns))
    print("1h rows :", len(short_patterns))
    print("4h rows :", len(four_hour_patterns))
    print("1d rows :", len(mid_patterns))
    print("1wk rows:", len(long_patterns))

    # context_last5 provides a more precise overall direction (preferred)
    interpretation = f"{ticker}: Overall {final} trend based on recent pattern analysis."
    last_updated = None
    if ctx:
        ctx_overall, ctx_explanation, ctx_time = ctx
        # Positive/Negative/Neutral → bullish/bearish/neutral
        _map = {"Positive": "bullish", "Negative": "bearish", "Neutral": "neutral"}
        final = _map.get(ctx_overall, final)
        if ctx_explanation:
            interpretation = ctx_explanation
        if ctx_time:
            last_updated = ctx_time.isoformat()

    # Ensemble model: single call for AGGREGATED, separate calls per timeframe
    # AGGREGATED uses 1d (balanced timeframe) with real news/social data already
    # fetched inside predict_for_ticker via _fetch_live_news_data/_fetch_live_x_data
    # Run the three timeframes concurrently — they're independent, so this is
    # ~3x faster on a cache miss. Prime the cache table once first (single
    # thread) so the workers don't race on CREATE TABLE.
    _ensure_ensemble_cache_table()
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=3) as _ex:
        _futs = {itv: _ex.submit(_safe_ensemble_result, ticker, itv)
                 for itv in ("1d", "1h", "1wk")}
        res_agg = _futs["1d"].result()
        res_1h  = _futs["1h"].result()
        res_1wk = _futs["1wk"].result()

    def _verdict(res):
        return res["verdict"].lower() if res else None

    # Per-timeframe ensemble confidence = max class probability × 100.
    # None when that interval's ensemble is unavailable, so the UI can show
    # "model unavailable" instead of silently showing a rule-based number.
    def _conf(res):
        return round(max(res["probabilities"].values()) * 100) if res else None

        # Multi-timeframe trend must come from real detected pattern rows only.
    # Do not use ensemble/default fallback to create fake timeframe trends.
    agg_trend = None
    agg_confidence = None

    short_trend = short_final
    mid_trend = mid_final
    long_trend = long_final

    # Headline trend indicator (task 1-c). Only feed a timeframe into the
    # classifier when it actually has detected patterns, so empty timeframes
    # do not masquerade as a "neutral" vote.
    _tf_trends = {
        "30m": micro_final if micro_patterns else None,
        "1h": short_final if short_patterns else None,
        "4h": four_hour_final if four_hour_patterns else None,
        "1d": mid_final if mid_patterns else None,
        "1wk": long_final if long_patterns else None,
    }
    trend_indicator = classify_trend_indicator(
        _tf_trends, _compute_volatility_pct(ticker)
    )

    return {
        "patterns":           patterns,
        "final":              final,
        "score":              score,
        "ensemble_confidence": agg_confidence,
        "details":            details,
        "interpretation":     interpretation,
        "cached":             True,
        "last_updated":       last_updated,
        "trendIndicator":     trend_indicator,

        "microTerm": ({
            "trend": micro_final,
            "value": micro_score,
            "confidence": None,
            "patterns": [p["pattern"] for p in micro_patterns[:10]],
        } if micro_patterns else None),

        "fourHourTerm": ({
            "trend": four_hour_final,
            "value": four_hour_score,
            "confidence": None,
            "patterns": [p["pattern"] for p in four_hour_patterns[:10]],
        } if four_hour_patterns else None),

        "shortTerm": ({
            "trend": short_trend,
            "value": short_score,
            "confidence": None,
            "patterns": [p["pattern"] for p in short_patterns[:10]],
        } if short_patterns else None),

        "midTerm": ({
            "trend": mid_trend,
            "value": mid_score,
            "confidence": None,
            "patterns": [p["pattern"] for p in mid_patterns[:10]],
        } if mid_patterns else None),

        "longTerm": ({
            "trend": long_trend,
            "value": long_score,
            "confidence": None,
            "patterns": [p["pattern"] for p in long_patterns[:10]],
        } if long_patterns else None),
    }



def get_patterns_summary(ticker: str | None = None, time_interval: str | None = None) -> dict:
    conn = get_connection()
    cur = conn.cursor()

    conditions = []
    params: list = []
    if ticker:
        conditions.append("ticker = %s")
        params.append(ticker)
    if time_interval:
        conditions.append("time_interval = %s")
        params.append(time_interval)
    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    cur.execute(
        f"""
        SELECT
            COUNT(*)::int,
            COUNT(*) FILTER (WHERE direction = 'bullish')::int,
            COUNT(*) FILTER (WHERE direction = 'bearish')::int,
            COUNT(*) FILTER (WHERE direction = 'neutral')::int
        FROM detected_patterns
        {where}
        """,
        params,
    )
    total, bullish, bearish, neutral = cur.fetchone()
    cur.close()
    conn.close()
    return {
        "total": total or 0,
        "bullish": bullish or 0,
        "bearish": bearish or 0,
        "neutral": neutral or 0,
    }


# FUNDAMENTALS METRICS CACHE

def ensure_fundamentals_metrics_table() -> None:
    """Create fundamentals_metrics table if it does not exist.

    This table caches real API data, so the frontend does not need to trigger
    external API calls on every page refresh.
    """
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS fundamentals_metrics (
            id SERIAL PRIMARY KEY,
            symbol VARCHAR(20) NOT NULL UNIQUE,
            company_name TEXT,
            sector TEXT,
            industry TEXT,
            description TEXT,
            market_cap BIGINT,
            pe_ratio DOUBLE PRECISION,
            eps DOUBLE PRECISION,
            roe DOUBLE PRECISION,
            profit_margin DOUBLE PRECISION,
            operating_margin DOUBLE PRECISION,
            revenue_growth DOUBLE PRECISION,
            analyst_target_price DOUBLE PRECISION,
            debt_to_equity DOUBLE PRECISION,
            current_ratio DOUBLE PRECISION,
            free_cash_flow DOUBLE PRECISION,
            source TEXT,
            raw_payload JSONB,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
        """
    )
    cur.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_fundamentals_metrics_symbol
        ON fundamentals_metrics(symbol)
        """
    )
    cur.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_fundamentals_metrics_updated_at
        ON fundamentals_metrics(updated_at DESC)
        """
    )
    conn.commit()
    cur.close()
    conn.close()


# FUNDAMENTALS SCORES CACHE

def ensure_fundamentals_scores_table() -> None:
    """Create fundamentals_scores table if it does not exist."""
    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS fundamentals_scores (
            id SERIAL PRIMARY KEY,
            symbol VARCHAR(20) NOT NULL UNIQUE,
            score DOUBLE PRECISION,
            components JSONB,
            source TEXT,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
        """
    )

    cur.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_fundamentals_scores_symbol
        ON fundamentals_scores(symbol)
        """
    )

    cur.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_fundamentals_scores_updated_at
        ON fundamentals_scores(updated_at DESC)
        """
    )

    conn.commit()
    cur.close()
    conn.close()


def get_latest_fundamentals_score(symbol: str) -> dict | None:
    """Return latest stored fundamentals-only score for a symbol."""
    symbol = _normalize_ticker(symbol)
    if not symbol:
        return None

    ensure_fundamentals_scores_table()

    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        """
        SELECT
            symbol,
            score,
            components,
            source,
            updated_at
        FROM fundamentals_scores
        WHERE symbol = %s
        LIMIT 1
        """,
        (symbol,),
    )

    row = cur.fetchone()
    cur.close()
    conn.close()

    if not row:
        return None

    components = row[2]
    if isinstance(components, str):
        try:
            components = json.loads(components)
        except json.JSONDecodeError:
            components = None

    updated_at = row[4]

    return {
        "symbol": row[0],
        "score": row[1],
        "components": components,
        "source": row[3],
        "updated_at": updated_at.isoformat() if updated_at else None,
        "cached": True,
    }


def upsert_fundamentals_score(
    symbol: str,
    score: float | None,
    components: dict | None = None,
    source: str | None = None,
) -> dict | None:
    """Insert or update fundamentals-only score for a symbol."""
    symbol = _normalize_ticker(symbol)
    if not symbol:
        return None

    ensure_fundamentals_scores_table()

    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        """
        INSERT INTO fundamentals_scores (
            symbol,
            score,
            components,
            source,
            updated_at
        )
        VALUES (%s, %s, %s::jsonb, %s, NOW())
        ON CONFLICT (symbol)
        DO UPDATE SET
            score = EXCLUDED.score,
            components = EXCLUDED.components,
            source = EXCLUDED.source,
            updated_at = NOW()
        RETURNING updated_at
        """,
        (
            symbol,
            score,
            json.dumps(components or {}),
            source,
        ),
    )

    updated_at = cur.fetchone()[0]

    conn.commit()
    cur.close()
    conn.close()

    return {
        "symbol": symbol,
        "score": score,
        "components": components or {},
        "source": source,
        "updated_at": updated_at.isoformat() if updated_at else None,
        "cached": False,
    }


def get_cached_fundamentals_metrics(
    symbol: str,
    max_age_hours: int = 24,
) -> dict | None:
    """Return cached fundamentals metrics if available and not expired."""
    symbol = _normalize_ticker(symbol)
    if not symbol:
        return None

    ensure_fundamentals_metrics_table()

    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT
            symbol,
            company_name,
            sector,
            industry,
            description,
            market_cap,
            pe_ratio,
            eps,
            roe,
            profit_margin,
            operating_margin,
            revenue_growth,
            analyst_target_price,
            debt_to_equity,
            current_ratio,
            free_cash_flow,
            source,
            raw_payload,
            updated_at
        FROM fundamentals_metrics
        WHERE symbol = %s
        LIMIT 1
        """,
        (symbol,),
    )
    row = cur.fetchone()
    cur.close()
    conn.close()

    if not row:
        return None

    updated_at = row[18]
    if updated_at is None:
        return None

    if updated_at.tzinfo is None:
        updated_at = updated_at.replace(tzinfo=timezone.utc)

    if datetime.now(timezone.utc) - updated_at > timedelta(hours=max_age_hours):
        return None

    raw_payload = row[17]
    if isinstance(raw_payload, str):
        try:
            raw_payload = json.loads(raw_payload)
        except json.JSONDecodeError:
            raw_payload = None

    return {
        "symbol": row[0],
        "company_name": row[1],
        "sector": row[2],
        "industry": row[3],
        "description": row[4],
        "market_cap": row[5],
        "pe_ratio": row[6],
        "eps": row[7],
        "roe": row[8],
        "profit_margin": row[9],
        "operating_margin": row[10],
        "revenue_growth": row[11],
        "analyst_target_price": row[12],
        "debt_to_equity": row[13],
        "current_ratio": row[14],
        "free_cash_flow": row[15],
        "source": row[16],
        "raw_payload": raw_payload,
        "updated_at": updated_at.isoformat(),
        "cached": True,
    }


def upsert_fundamentals_metrics(symbol: str, metrics: dict) -> dict | None:
    """Insert or update fundamentals metrics returned by a real external API."""
    symbol = _normalize_ticker(symbol or metrics.get("symbol"))
    if not symbol or not metrics:
        return None

    ensure_fundamentals_metrics_table()

    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO fundamentals_metrics (
            symbol,
            company_name,
            sector,
            industry,
            description,
            market_cap,
            pe_ratio,
            eps,
            roe,
            profit_margin,
            operating_margin,
            revenue_growth,
            analyst_target_price,
            debt_to_equity,
            current_ratio,
            free_cash_flow,
            source,
            raw_payload,
            updated_at
        )
        VALUES (
            %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s, %s, %s, %s::jsonb, NOW()
        )
        ON CONFLICT (symbol)
        DO UPDATE SET
            company_name = EXCLUDED.company_name,
            sector = EXCLUDED.sector,
            industry = EXCLUDED.industry,
            description = EXCLUDED.description,
            market_cap = EXCLUDED.market_cap,
            pe_ratio = EXCLUDED.pe_ratio,
            eps = EXCLUDED.eps,
            roe = EXCLUDED.roe,
            profit_margin = EXCLUDED.profit_margin,
            operating_margin = EXCLUDED.operating_margin,
            revenue_growth = EXCLUDED.revenue_growth,
            analyst_target_price = EXCLUDED.analyst_target_price,
            debt_to_equity = EXCLUDED.debt_to_equity,
            current_ratio = EXCLUDED.current_ratio,
            free_cash_flow = EXCLUDED.free_cash_flow,
            source = EXCLUDED.source,
            raw_payload = EXCLUDED.raw_payload,
            updated_at = NOW()
        RETURNING updated_at
        """,
        (
            symbol,
            metrics.get("company_name"),
            metrics.get("sector"),
            metrics.get("industry"),
            metrics.get("description"),
            metrics.get("market_cap"),
            metrics.get("pe_ratio"),
            metrics.get("eps"),
            metrics.get("roe"),
            metrics.get("profit_margin"),
            metrics.get("operating_margin"),
            metrics.get("revenue_growth"),
            metrics.get("analyst_target_price"),
            metrics.get("debt_to_equity"),
            metrics.get("current_ratio"),
            metrics.get("free_cash_flow"),
            metrics.get("source"),
            json.dumps(metrics),
        ),
    )
    updated_at = cur.fetchone()[0]
    conn.commit()
    cur.close()
    conn.close()

    saved = dict(metrics)
    saved["symbol"] = symbol
    saved["updated_at"] = updated_at.isoformat() if updated_at else None
    saved["cached"] = False
    return saved


# COMPANY REPORTS / WHITE PAPER SUMMARY CACHE

def ensure_company_report_tables() -> None:
    """Create company_reports and report_summaries tables if they do not exist."""
    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS company_reports (
            id SERIAL PRIMARY KEY,
            symbol VARCHAR(20) NOT NULL,
            report_type VARCHAR(20) NOT NULL,
            fiscal_year INTEGER,
            filing_date DATE,
            report_url TEXT,
            source TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT uq_company_reports UNIQUE (symbol, report_type, fiscal_year)
        )
        """
    )

    cur.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_company_reports_symbol
        ON company_reports(symbol)
        """
    )

    cur.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_company_reports_filing_date
        ON company_reports(filing_date DESC)
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS report_summaries (
            id SERIAL PRIMARY KEY,
            report_id INTEGER NOT NULL REFERENCES company_reports(id) ON DELETE CASCADE,
            business_summary TEXT,
            risk_summary TEXT,
            mda_summary TEXT,
            qualitative_risk_score DOUBLE PRECISION,
            model_name TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT uq_report_summaries_report_id UNIQUE (report_id)
        )
        """
    )

    cur.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_report_summaries_report_id
        ON report_summaries(report_id)
        """
    )

    conn.commit()
    cur.close()
    conn.close()


def get_latest_report_summary(symbol: str, report_type: str = "10-K") -> dict | None:
    """Return the latest cached company report summary for a symbol.

    This only reads existing cached summaries. It does not generate mock summaries.
    """
    symbol = _normalize_ticker(symbol)
    report_type = (report_type or "10-K").strip().upper()
    if not symbol:
        return None

    ensure_company_report_tables()

    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT
            cr.id,
            cr.symbol,
            cr.report_type,
            cr.fiscal_year,
            cr.filing_date,
            cr.report_url,
            cr.source,
            rs.business_summary,
            rs.risk_summary,
            rs.mda_summary,
            rs.qualitative_risk_score,
            rs.model_name,
            rs.updated_at
        FROM company_reports cr
        JOIN report_summaries rs ON rs.report_id = cr.id
        WHERE cr.symbol = %s
          AND cr.report_type = %s
        ORDER BY cr.filing_date DESC NULLS LAST, cr.fiscal_year DESC NULLS LAST, rs.updated_at DESC
        LIMIT 1
        """,
        (symbol, report_type),
    )
    row = cur.fetchone()
    cur.close()
    conn.close()

    if not row:
        return None

    filing_date = row[4]
    updated_at = row[12]

    return {
        "report_id": row[0],
        "symbol": row[1],
        "report_type": row[2],
        "fiscal_year": row[3],
        "filing_date": filing_date.isoformat() if filing_date else None,
        "report_url": row[5],
        "source": row[6],
        "business_summary": row[7],
        "risk_summary": row[8],
        "mda_summary": row[9],
        "qualitative_risk_score": row[10],
        "model_name": row[11],
        "updated_at": updated_at.isoformat() if updated_at else None,
        "cached": True,
    }


def upsert_company_report(
    symbol: str,
    report_type: str,
    fiscal_year: int | None = None,
    filing_date=None,
    report_url: str | None = None,
    source: str | None = None,
) -> int | None:
    """Insert or update company report metadata and return report id."""
    symbol = _normalize_ticker(symbol)
    report_type = (report_type or "10-K").strip().upper()
    if not symbol:
        return None

    ensure_company_report_tables()

    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO company_reports (
            symbol,
            report_type,
            fiscal_year,
            filing_date,
            report_url,
            source,
            updated_at
        )
        VALUES (%s, %s, %s, %s, %s, %s, NOW())
        ON CONFLICT (symbol, report_type, fiscal_year)
        DO UPDATE SET
            filing_date = EXCLUDED.filing_date,
            report_url = EXCLUDED.report_url,
            source = EXCLUDED.source,
            updated_at = NOW()
        RETURNING id
        """,
        (symbol, report_type, fiscal_year, filing_date, report_url, source),
    )
    report_id = cur.fetchone()[0]
    conn.commit()
    cur.close()
    conn.close()
    return report_id


def upsert_report_summary(
    report_id: int,
    business_summary: str | None = None,
    risk_summary: str | None = None,
    mda_summary: str | None = None,
    qualitative_risk_score: float | None = None,
    model_name: str | None = None,
) -> dict | None:
    """Insert or update a cached AI/report summary for an existing company report."""
    if not report_id:
        return None

    ensure_company_report_tables()

    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO report_summaries (
            report_id,
            business_summary,
            risk_summary,
            mda_summary,
            qualitative_risk_score,
            model_name,
            updated_at
        )
        VALUES (%s, %s, %s, %s, %s, %s, NOW())
        ON CONFLICT (report_id)
        DO UPDATE SET
            business_summary = EXCLUDED.business_summary,
            risk_summary = EXCLUDED.risk_summary,
            mda_summary = EXCLUDED.mda_summary,
            qualitative_risk_score = EXCLUDED.qualitative_risk_score,
            model_name = EXCLUDED.model_name,
            updated_at = NOW()
        RETURNING updated_at
        """,
        (
            report_id,
            business_summary,
            risk_summary,
            mda_summary,
            qualitative_risk_score,
            model_name,
        ),
    )
    updated_at = cur.fetchone()[0]
    conn.commit()
    cur.close()
    conn.close()

    return {
        "report_id": report_id,
        "business_summary": business_summary,
        "risk_summary": risk_summary,
        "mda_summary": mda_summary,
        "qualitative_risk_score": qualitative_risk_score,
        "model_name": model_name,
        "updated_at": updated_at.isoformat() if updated_at else None,
        "cached": False,
    }


# DELETE
def delete_pattern(pattern_id):
    conn = get_connection()
    c = conn.cursor()
    c.execute("DELETE FROM detected_patterns WHERE id = %s", (pattern_id,))
    conn.commit()
    conn.close()


# MARKET DATA READ
def get_market_data(
    ticker: str,
    start_time,
    end_time,
    time_interval: "str | None" = None,
) -> "pd.DataFrame":
    """
    Query market_data table from cloud DB for a given ticker and time range.
    Used by boost_model.py for offline feature computation and outcome labeling.
    Returns DataFrame with columns: timestamp, open_price, high_price, low_price,
    close_price, volume — ordered by timestamp ASC.

    time_interval : optional filter ("1h" / "1d" / "1wk").
      When supplied, only rows matching that interval are returned, ensuring
      that label horizons and feature windows stay consistent per interval.
      When None (legacy), all rows are returned (backward-compatible).
    """
    import pandas as pd

    conn = get_connection()
    cur = conn.cursor()

    if time_interval:
        cur.execute(
            """
            SELECT timestamp, open_price, high_price, low_price, close_price, volume
            FROM market_data
            WHERE ticker = %s
              AND timestamp >= %s
              AND timestamp <= %s
              AND time_interval = %s
            ORDER BY timestamp ASC
            """,
            (ticker, start_time, end_time, time_interval),
        )
    else:
        cur.execute(
            """
            SELECT timestamp, open_price, high_price, low_price, close_price, volume
            FROM market_data
            WHERE ticker = %s
              AND timestamp >= %s
              AND timestamp <= %s
            ORDER BY timestamp ASC
            """,
            (ticker, start_time, end_time),
        )

    rows = cur.fetchall()
    cur.close()
    conn.close()

    if not rows:
        return pd.DataFrame(columns=["timestamp", "open_price", "high_price",
                                     "low_price", "close_price", "volume"])
    return pd.DataFrame(rows, columns=["timestamp", "open_price", "high_price",
                                       "low_price", "close_price", "volume"])


# RECENT BOOSTED
def get_recent_boosted_patterns(
    ticker: str | None = None,
    limit: int = 5,
    time_interval: str | None = None,
) -> list[dict]:
    """
    Return the most recent N pattern records with ML boost fields, for front-end display.
    Fields: pattern_name, direction, pattern_end_time, score,
            base_score, model_confidence, boost_model, ticker, time_interval
    """
    conn = get_connection()
    cur = conn.cursor()

    conditions = []
    params: list = []

    if ticker:
        conditions.append("ticker = %s")
        params.append(ticker)
    if time_interval:
        conditions.append("time_interval = %s")
        params.append(time_interval)

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    params.append(limit)

    cur.execute(
        f"""
        SELECT ticker, pattern_name, direction, pattern_end_time,
               score, base_score, model_confidence, boost_model, time_interval
        FROM detected_patterns
        {where}
        ORDER BY pattern_end_time DESC NULLS LAST
        LIMIT %s
        """,
        params,
    )
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [
        {
            "ticker":           r[0],
            "pattern_name":     r[1],
            "direction":        r[2],
            "pattern_end_time": r[3].isoformat() if r[3] else None,
            "score":            float(r[4]) if r[4] is not None else None,
            "base_score":       float(r[5]) if r[5] is not None else None,
            "model_confidence": float(r[6]) if r[6] is not None else None,
            "boost_model":      r[7],
            "time_interval":    r[8],
        }
        for r in rows
    ]


# UPDATE
def update_pattern(pattern_id, name, time, signal):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
        UPDATE detected_patterns
        SET pattern_name = %s, direction = %s, pattern_start_time = %s
        WHERE id = %s
        """,
        (name, signal, time, pattern_id),
    )
    conn.commit()
    cur.close()
    conn.close()
