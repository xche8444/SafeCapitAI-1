"""
pipeline/context_builder.py — Recent 5 Patterns Comprehensive Analysis Layer
Responsibilities:
  1. Retrieve the most recent 5 patterns for a given stock from detected_patterns
  2. Task 2: Weighted direction voting → Positive / Neutral / Negative
             Prefer using the ML model (context_predictor); fall back to rule-based aggregation when no model is available
  3. Write the results into the pattern_context_last5 table

Call timing: Called after new data is written into detected_patterns each time
"""
import math
import sys
import os
from datetime import datetime, timezone

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from db.connection import get_connection
from pipeline.config import (
    FAMILY_WEIGHTS_CONTEXT as _FAMILY_WEIGHTS,
    CONTEXT_NEUTRAL_THRESHOLD as _NEUTRAL_THRESHOLD,
    CONTEXT_TAU_HOURS as _TAU_HOURS,
)


def _try_ml_predict(
    patterns: list,
    close_arr=None,
    vol_arr=None,
    ref_idx=None,
    interval: str = "1h",
) -> str | None:
    """
    Try to call the Task 2 ML model to predict the trend.
    Return None if the model file does not exist or prediction fails, falling back to rule-based aggregation.
    Pass close_arr / vol_arr / ref_idx to the model when available to obtain real price features.
    The interval determines which context_predictor_{interval}.pkl to load.
    """
    try:
        from pipeline.context_predictor import predict_context
        return predict_context(patterns, close_arr=close_arr,
                               vol_arr=vol_arr, ref_idx=ref_idx,
                               interval=interval)
    except Exception:
        return None


def get_last5_patterns(conn, ticker: str, interval: str = "1h") -> list:
    """
    Retrieve the most recent 5 records from detected_patterns,
    ordered by reference_time in descending order.
    The interval filter ensures that short term, medium term, and long term
    patterns are not mixed together.
    """
    cur = conn.cursor()
    cur.execute(
        """
        SELECT pattern_name, direction, context_label,
               reference_time, pattern_start_time, pattern_end_time,
               score, pattern_family, duration_bars,
               trend_before, trend_after, base_score, model_confidence
        FROM detected_patterns
        WHERE ticker = %s
          AND time_interval = %s
        ORDER BY reference_time DESC
        LIMIT 5
        """,
        (ticker, interval),
    )
    rows = cur.fetchall()
    cur.close()

    return [
        {
            "pattern_name":       r[0],
            "direction":          r[1],
            "context_label":      r[2],
            "reference_time":     r[3],
            "pattern_start_time": r[4],
            "pattern_end_time":   r[5],
            "score":              float(r[6]) if r[6] is not None else 0.5,
            "pattern_family":     r[7] or "candlestick",
            "duration_bars":      int(r[8]) if r[8] is not None else 1,
            "trend_before":       r[9] or "flat",
            "trend_after":        r[10] or "flat",
            "base_score":         float(r[11]) if r[11] is not None else None,
            "model_confidence":   float(r[12]) if r[12] is not None else None,
        }
        for r in rows
    ]


def _align_ohlcv_to_reference(df, ref_time):
    """
    Sort OHLCV data and return the row index closest to the latest pattern's
    reference_time. This mirrors context_predictor training, where price
    features are anchored at each sample's reference_time rather than the most
    recent market bar.
    """
    if df is None or df.empty:
        return df, None

    time_col = next(
        (col for col in ("timestamp", "Datetime", "Date", "time") if col in df.columns),
        None,
    )
    if time_col is None or ref_time is None:
        return df, len(df) - 1

    aligned = df.copy()
    aligned[time_col] = pd.to_datetime(aligned[time_col], errors="coerce", utc=True)
    aligned = aligned.dropna(subset=[time_col]).sort_values(time_col).reset_index(drop=True)
    if aligned.empty:
        return aligned, None

    ref_ts = pd.Timestamp(ref_time)
    if ref_ts.tzinfo is None:
        ref_ts = ref_ts.tz_localize("UTC")
    else:
        ref_ts = ref_ts.tz_convert("UTC")

    ts_arr = aligned[time_col].values
    diffs = np.abs((ts_arr - ref_ts.to_datetime64()).astype("int64"))
    return aligned, int(np.argmin(diffs))


def compute_overall_context(patterns: list, close_arr=None, vol_arr=None, ref_idx=None, interval: str = "1h") -> tuple[str, str]:
    """
    Task 2: Predict the overall market context based on the weighted direction votes of the most recent 5 patterns.

    Each pattern's vote contribution:
        vote_i = direction_sign x score x family_weight x recency_weight
        recency_weight = exp(-hours_since_detection / τ)

    Prefer using the ML model (context_predictor.pkl); fall back to rule-based voting when no model is available.

    Returns:
        (overall: str, explanation: str)
        overall ∈ {"Positive", "Neutral", "Negative"}
    """
    now = datetime.now(timezone.utc)
    total_weight    = 0.0
    weighted_signal = 0.0

    for p in patterns:
        direction = p.get("direction", "neutral")
        score     = float(p.get("score") or 0.5)
        family    = p.get("pattern_family", "candlestick")
        ref_time  = p.get("reference_time")

        if ref_time is None:
            hours_ago = 24.0
        else:
            if hasattr(ref_time, "tzinfo") and ref_time.tzinfo is None:
                ref_time = ref_time.replace(tzinfo=timezone.utc)
            hours_ago = max(0.0, (now - ref_time).total_seconds() / 3600.0)

        family_w  = _FAMILY_WEIGHTS.get(family, 0.6)
        recency_w = math.exp(-hours_ago / _TAU_HOURS)
        sign = 1 if direction == "bullish" else (-1 if direction == "bearish" else 0)

        w = family_w * recency_w
        weighted_signal += sign * score * w
        total_weight    += w

    # ── ML Prediction, preferred ─────────────────────────────────────────────────────
    overall = _try_ml_predict(patterns, close_arr=close_arr,
                               vol_arr=vol_arr, ref_idx=ref_idx,
                               interval=interval)

    # ── Rule-based voting, fallback ───────────────────────────────────────────────────
    if overall is None:
        if total_weight > 0:
            aggregate = weighted_signal / total_weight
        else:
            aggregate = 0.0

        if aggregate > _NEUTRAL_THRESHOLD:
            overall = "Positive"
        elif aggregate < -_NEUTRAL_THRESHOLD:
            overall = "Negative"
        else:
            overall = "Neutral"

    bullish = sum(1 for p in patterns if p["direction"] == "bullish")
    bearish = sum(1 for p in patterns if p["direction"] == "bearish")
    agg_str = (f"{weighted_signal / total_weight:.2f}"
               if total_weight > 0 else "N/A")
    explanation = (
        f"Based on the last {len(patterns)} detected patterns: "
        f"{bullish} bullish, {bearish} bearish. "
        f"Weighted signal: {agg_str}. "
        f"Overall technical context: {overall}."
    )

    return overall, explanation


def build_context_for_ticker(ticker: str, ohlcv_df=None, interval: str = "1h") -> bool:
    """
    Main function: calculate and write pattern_context_last5 for the specified stock.

    ohlcv_df : Optional OHLCV DataFrame already fetched by the caller, in yfinance format.
               If not provided, the corresponding interval data is automatically fetched
               for price feature calculation.
    interval : "1h" | "1d" | "1wk", determines which interval of patterns and models to use.
    Returns:
        True  — Successfully written
        False — Fewer than 5 patterns, skipped
    """
    # Automatic lookback window for each interval
    _FETCH_PERIOD = {"30m": "7d", "1h": "7d", "1d": "60d", "1wk": "2y"}

    conn = get_connection()

    patterns = get_last5_patterns(conn, ticker, interval=interval)

    if len(patterns) < 5:
        print(f"[{ticker}/{interval}] Fewer than 5 patterns, currently {len(patterns)}, skipped")
        conn.close()
        return False

    # ── Extract OHLCV arrays for price features ──────────────────────────────────────
    close_arr = vol_arr = None
    ref_idx   = None
    try:
        df = ohlcv_df
        if df is None or df.empty:
            from pipeline.fetcher import fetch_ohlcv
            period = _FETCH_PERIOD.get(interval, "7d")
            df = fetch_ohlcv(ticker, period=period, interval=interval)
        if df is not None and not df.empty:
            df, ref_idx = _align_ohlcv_to_reference(df, patterns[0]["reference_time"])
            close_col = "Close" if "Close" in df.columns else "close_price"
            vol_col   = "Volume" if "Volume" in df.columns else "volume"
            close_arr = df[close_col].values.astype(float)
            vol_arr   = df[vol_col].values.astype(float) if vol_col in df.columns else None
    except Exception:
        pass  # Price features fall back to neutral defaults without blocking the main process

    # Time window
    # patterns are already sorted by reference_time DESC, [0] is the newest, [4] is the oldest
    context_window_end_time = patterns[0]["reference_time"]
    window_end_time         = patterns[0]["pattern_end_time"]
    window_start_time       = patterns[4]["pattern_start_time"]

    overall, explanation = compute_overall_context(
        patterns, close_arr=close_arr, vol_arr=vol_arr,
        ref_idx=ref_idx, interval=interval,
    )

    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO pattern_context_last5 (
            ticker,
            context_window_end_time,
            window_start_time,
            window_end_time,
            pattern_1, pattern_2, pattern_3, pattern_4, pattern_5,
            direction_1, direction_2, direction_3, direction_4, direction_5,
            context_1, context_2, context_3, context_4, context_5,
            overall_technical_context,
            explanation_text
        ) VALUES (
            %s, %s, %s, %s,
            %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s,
            %s, %s
        )
        ON CONFLICT (ticker, context_window_end_time,
                     window_start_time, window_end_time) DO UPDATE
            SET overall_technical_context = EXCLUDED.overall_technical_context,
                explanation_text          = EXCLUDED.explanation_text
        """,
        (
            ticker,
            context_window_end_time,
            window_start_time,
            window_end_time,
            # pattern names 
            patterns[0]["pattern_name"], patterns[1]["pattern_name"],
            patterns[2]["pattern_name"], patterns[3]["pattern_name"],
            patterns[4]["pattern_name"],
            # directions
            patterns[0]["direction"], patterns[1]["direction"],
            patterns[2]["direction"], patterns[3]["direction"],
            patterns[4]["direction"],
            # context labels
            patterns[0]["context_label"], patterns[1]["context_label"],
            patterns[2]["context_label"], patterns[3]["context_label"],
            patterns[4]["context_label"],
            overall,
            explanation,
        ),
    )

    conn.commit()
    cur.close()
    conn.close()

    print(f"[{ticker}/{interval}] context_last5 written: {overall}")
    return True


def build_context_for_all(tickers: list, interval: str = "1h") -> None:
    """Batch calculate and write context for all stocks for the specified interval."""
    print(f"\nStart calculating pattern_context_last5 [{interval}]...")
    for ticker in tickers:
        try:
            build_context_for_ticker(ticker, interval=interval)
        except Exception as e:
            print(f"[{ticker}/{interval}] context_builder error: {e}")
    print("Completed\n")


if __name__ == "__main__":
    from news_analysis.tickers import get_active_tickers
    build_context_for_all(get_active_tickers())
