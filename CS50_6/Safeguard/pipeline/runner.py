"""
pipeline/runner.py — Pattern Detection Layer
Responsibility: Receive a DataFrame, call all modules under patterns/ that contain detect(),
      and map the results into the complete field format required by the detected_patterns table
"""
import importlib
import numpy as np
import pandas as pd
from datetime import timedelta


# ── Pattern Metadata Registry ────────────────────────────────────────────────────────
# key: module relative path, starting from Safeguard/
# value: supplementary static metadata required by the DB schema
#
# direction / context_label are inherent properties of the pattern itself,
# and are not inferred from detect()
# typical_bars: how many K-lines the pattern usually spans, used to estimate start_time
PATTERN_REGISTRY = {
    # ── candlestick ──────────────────────────────────────────────────────────
    "patterns.candlestick.bullish_engulfing": {
        "pattern_name": "Bullish Engulfing",
        "pattern_family": "candlestick",
        "direction": "bullish",
        "context_label": "Positive",
        "typical_bars": 2,
    },
    "patterns.candlestick.bearish_engulfing": {
        "pattern_name": "Bearish Engulfing",
        "pattern_family": "candlestick",
        "direction": "bearish",
        "context_label": "Negative",
        "typical_bars": 2,
    },
    "patterns.candlestick.doji": {
        "pattern_name": "Doji",
        "pattern_family": "candlestick",
        "direction": "neutral",
        "context_label": "Neutral",
        "typical_bars": 1,
    },
    "patterns.candlestick.hammer": {
        "pattern_name": "Hammer",
        "pattern_family": "candlestick",
        "direction": "bullish",
        "context_label": "Positive",
        "typical_bars": 1,
    },
    "patterns.candlestick.inv_hammer": {
        "pattern_name": "Inverted Hammer",
        "pattern_family": "candlestick",
        "direction": "bullish",
        "context_label": "Positive",
        "typical_bars": 1,
    },
    "patterns.candlestick.shooting_star": {
        "pattern_name": "Shooting Star",
        "pattern_family": "candlestick",
        "direction": "bearish",
        "context_label": "Negative",
        "typical_bars": 1,
    },
    "patterns.candlestick.spinning_top": {
        "pattern_name": "Spinning Top",
        "pattern_family": "candlestick",
        "direction": "neutral",
        "context_label": "Neutral",
        "typical_bars": 1,
    },
    "patterns.candlestick.morning_star": {
        "pattern_name": "Morning Star",
        "pattern_family": "candlestick",
        "direction": "bullish",
        "context_label": "Positive",
        "typical_bars": 3,
    },
    "patterns.candlestick.evening_star": {
        "pattern_name": "Evening Star",
        "pattern_family": "candlestick",
        "direction": "bearish",
        "context_label": "Negative",
        "typical_bars": 3,
    },
    "patterns.candlestick.harami": {
        "pattern_name": "Harami",
        "pattern_family": "candlestick",
        "direction": "neutral",
        "context_label": "Neutral",
        "typical_bars": 2,
    },
    # ── chart ─────────────────────────────────────────────────────────────
    "patterns.chart.head_shoulders": {
        "pattern_name": "Head & Shoulders",
        "pattern_family": "chart",
        "direction": "bearish",
        "context_label": "Negative",
        "typical_bars": 20,
    },
    "patterns.chart.inv_head_shoulders": {
        "pattern_name": "Inverse Head & Shoulders",
        "pattern_family": "chart",
        "direction": "bullish",
        "context_label": "Positive",
        "typical_bars": 20,
    },
    "patterns.chart.double_top": {
        "pattern_name": "Double Top",
        "pattern_family": "chart",
        "direction": "bearish",
        "context_label": "Negative",
        "typical_bars": 15,
    },
    "patterns.chart.double_bottom": {
        "pattern_name": "Double Bottom",
        "pattern_family": "chart",
        "direction": "bullish",
        "context_label": "Positive",
        "typical_bars": 15,
    },
    "patterns.chart.triple_top": {
        "pattern_name": "Triple Top",
        "pattern_family": "chart",
        "direction": "bearish",
        "context_label": "Negative",
        "typical_bars": 20,
    },
    "patterns.chart.triple_bottom": {
        "pattern_name": "Triple Bottom",
        "pattern_family": "chart",
        "direction": "bullish",
        "context_label": "Positive",
        "typical_bars": 20,
    },
    "patterns.chart.ascending_triangle": {
        "pattern_name": "Ascending Triangle",
        "pattern_family": "chart",
        "direction": "bullish",
        "context_label": "Positive",
        "typical_bars": 15,
    },
    "patterns.chart.descending_triangle": {
        "pattern_name": "Descending Triangle",
        "pattern_family": "chart",
        "direction": "bearish",
        "context_label": "Negative",
        "typical_bars": 15,
    },
    "patterns.chart.symmetrical_triangle": {
        "pattern_name": "Symmetrical Triangle",
        "pattern_family": "chart",
        "direction": "neutral",
        "context_label": "Neutral",
        "typical_bars": 15,
    },
    "patterns.chart.flag": {
        "pattern_name": "Flag",
        "pattern_family": "chart",
        "direction": "bullish",
        "context_label": "Positive",
        "typical_bars": 10,
    },
    "patterns.chart.pennant": {
        "pattern_name": "Pennant",
        "pattern_family": "chart",
        "direction": "bullish",
        "context_label": "Positive",
        "typical_bars": 10,
    },
    "patterns.chart.rising_wedge": {
        "pattern_name": "Rising Wedge",
        "pattern_family": "chart",
        "direction": "bearish",
        "context_label": "Negative",
        "typical_bars": 15,
    },
    "patterns.chart.falling_wedge": {
        "pattern_name": "Falling Wedge",
        "pattern_family": "chart",
        "direction": "bullish",
        "context_label": "Positive",
        "typical_bars": 15,
    },
    "patterns.chart.cup_and_handle": {
        "pattern_name": "Cup & Handle",
        "pattern_family": "chart",
        "direction": "bullish",
        "context_label": "Positive",
        "typical_bars": 30,
    },
    "patterns.chart.rectangle": {
        "pattern_name": "Rectangle",
        "pattern_family": "chart",
        "direction": "neutral",
        "context_label": "Neutral",
        "typical_bars": 15,
    },
    "patterns.chart.megaphone": {
        "pattern_name": "Megaphone",
        "pattern_family": "chart",
        "direction": "neutral",
        "context_label": "Neutral",
        "typical_bars": 15,
    },
    "patterns.chart.diamond_top": {
        "pattern_name": "Diamond Top",
        "pattern_family": "chart",
        "direction": "bearish",
        "context_label": "Negative",
        "typical_bars": 20,
    },
    "patterns.chart.diamond_bottom": {
        "pattern_name": "Diamond Bottom",
        "pattern_family": "chart",
        "direction": "bullish",
        "context_label": "Positive",
        "typical_bars": 20,
    },
    "patterns.chart.ascending_channel": {
        "pattern_name": "Ascending Channel",
        "pattern_family": "chart",
        "direction": "bullish",
        "context_label": "Positive",
        "typical_bars": 20,
    },
    "patterns.chart.descending_channel": {
        "pattern_name": "Descending Channel",
        "pattern_family": "chart",
        "direction": "bearish",
        "context_label": "Negative",
        "typical_bars": 20,
    },
    # ── Harmonic─────────────────────────────────────────────────────────────
    # harmonic_runner has been removed. Harmonic patterns are now uniformly detected through PATTERN_REGISTRY
    # detect() returns a DataFrame containing x_idx/d_idx/x_time/d_time/direction/confidence
    # _build_record_from_df_row calls score_pattern for the harmonic family to calculate trend scores
    "patterns.harmonic.gartley": {
        "pattern_name": "Gartley",
        "pattern_family": "harmonic",
        "direction": "bullish",  #The `detect()` function will overwrite the actual direction.
        "context_label": "Positive",
        "typical_bars": 40,
    },
    "patterns.harmonic.bat": {
        "pattern_name": "Bat",
        "pattern_family": "harmonic",
        "direction": "bullish",
        "context_label": "Positive",
        "typical_bars": 40,
    },
    "patterns.harmonic.butterfly": {
        "pattern_name": "Butterfly",
        "pattern_family": "harmonic",
        "direction": "bullish",
        "context_label": "Positive",
        "typical_bars": 40,
    },
    "patterns.harmonic.crab": {
        "pattern_name": "Crab",
        "pattern_family": "harmonic",
        "direction": "bullish",
        "context_label": "Positive",
        "typical_bars": 40,
    },
    "patterns.harmonic.shark": {
        "pattern_name": "Shark",
        "pattern_family": "harmonic",
        "direction": "neutral",
        "context_label": "Neutral",
        "typical_bars": 40,
    },
    "patterns.harmonic.cypher": {
        "pattern_name": "Cypher",
        "pattern_family": "harmonic",
        "direction": "bullish",
        "context_label": "Positive",
        "typical_bars": 40,
    },
}


def _to_timestamp(val) -> pd.Timestamp | None:
    """Converts any time value to a Timestamp with UTC timezone; returns None on failure."""
    if val is None:
        return None
    try:
        if isinstance(val, float) and np.isnan(val):
            return None
    except TypeError:
        pass
    try:
        ts = pd.Timestamp(val)
        if ts.tzinfo is None:
            ts = ts.tz_localize("UTC")
        return ts
    except Exception:
        return None


def _extract_raw_confidence(row: pd.Series, family: str) -> float:
    """
    Extract the pattern-specific confidence from a row of the DataFrame returned by detect().
    This value is passed to scorer.py for further processing and is not directly written to the DB.

    Priority:
      1. "score" column (float)
      2. "confidence" column (float or "high"/"medium"/"low" string)
      3. family-based fallback（chart=0.75, candlestick=0.60）
    """
    for key in ("score", "confidence"):
        raw = row.get(key) if key in row.index else None
        if raw is None:
            continue
        if isinstance(raw, str):
            raw = {"high": 0.90, "medium": 0.70, "low": 0.50}.get(raw.lower())
            if raw is None:
                continue
        try:
            return round(float(min(1.0, max(0.0, raw))), 4)
        except (TypeError, ValueError):
            pass
    return 0.75 if family == "chart" else 0.60


def _build_pattern_record(
    ticker: str,
    meta: dict,
    ref_time,
    close_arr: np.ndarray,
    n: int,
) -> dict:
    """
    Fallback: build a record from a truthy non-DataFrame return value.
    Uses the last bar as reference. Score/trend fields are filled by scorer.py.
    """
    bars   = meta["typical_bars"]
    family = meta["pattern_family"]
    ref_ts = _to_timestamp(ref_time)

    return {
        "ticker":             ticker,
        "pattern_name":       meta["pattern_name"],
        "pattern_family":     family,
        "direction":          meta["direction"],
        "pattern_start_time": ref_ts - timedelta(hours=bars - 1) if ref_ts else None,
        "pattern_end_time":   ref_ts,
        "duration_bars":      bars,
        "duration_hours":     float(bars),
        "reference_time":     ref_ts,
        "context_label":      meta["context_label"],
        "raw_confidence":     0.75 if family == "chart" else 0.60,  
    }


def _build_record_from_df_row(
    ticker: str,
    meta: dict,
    row: pd.Series,
    close_arr: np.ndarray,
    n: int,
) -> dict:
    """
    Build a raw detected_patterns record from a single row of a detect() DataFrame.

    The score/trend calculation is no longer performed here; it is handled uniformly by scorer.py.
    It is only responsible for: extracting the time field, completing the direction/family metadata, and passing through raw_confidence.
    Harmonic additionally reserves x_idx / d_idx for scorer.py to accurately locate the trend window.
    """
    family = meta["pattern_family"]
    bars   = meta["typical_bars"]

    # harmonic: direction This comes from the line (actual direction) returned by detect(), taking precedence over the meta static value.
    if family == "harmonic" and "direction" in row.index and pd.notna(row.get("direction")):
        direction     = str(row["direction"])
        context_label = {"bullish": "Positive", "bearish": "Negative", "neutral": "Neutral"}.get(direction, "Neutral")
    else:
        direction     = meta["direction"]
        context_label = meta["context_label"]

    # ── Time field ──────────────────────────────────────
    end_time   = _to_timestamp(
        row.get("pattern_end_time") or row.get("d_time") or row.get("signal_time")
    )
    start_time = _to_timestamp(
        row.get("pattern_start_time") or row.get("x_time")
    )
    if end_time is None and start_time is not None:
        end_time = start_time
    if start_time is None and end_time is not None:
        start_time = end_time - timedelta(hours=bars - 1)

    record = {
        "ticker":             ticker,
        "pattern_name":       meta["pattern_name"],
        "pattern_family":     family,
        "direction":          direction,
        "pattern_start_time": start_time,
        "pattern_end_time":   end_time,
        "duration_bars":      bars,
        "duration_hours":     float(bars),
        "reference_time":     end_time,
        "context_label":      context_label,
        "raw_confidence":     _extract_raw_confidence(row, family),  # Used in scorer.py, without specifying DB
    }

    # harmonic: Preserves the precise bar index for scorer.py trend positioning.
    if family == "harmonic":
        record["x_idx"] = int(row.get("x_idx", 0))
        record["d_idx"] = int(row.get("d_idx", max(0, n - 1)))

    return record


def run_all_patterns(ticker: str, df: pd.DataFrame) -> list:
    """
    Run all registered pattern detection modules on the given DataFrame.

    Returns:
        list of dict, each record corresponds to a row in the detected_patterns table
    """
    df = df.copy()

    # Standardize column names (for compatibility with different data sources)
    col_map = {"Open": "Open", "High": "High", "Low": "Low",
               "Close": "Close", "Volume": "Volume"}
    df.rename(columns={k.lower(): v for k, v in col_map.items()}, inplace=True)

    # Standardize column names for each patterns/ module, do not add Time alias here,
    # otherwise timestamp + Time existing simultaneously will cause duplicate keys error

    # Inject ticker column: modules like shooting_star / spinning_top have strict column checks
    if "ticker" not in df.columns:
        df["ticker"] = ticker

    # The `close` array is used by the scorer to make trend judgments.
    close_col = "Close" if "Close" in df.columns else "close"
    close_arr = df[close_col].to_numpy(dtype=float) if close_col in df.columns else np.array([])
    n = len(close_arr)

    # The timestamp of the last candlestick (for fallback purposes)
    ts_col = "timestamp" if "timestamp" in df.columns else None
    last_ts = _to_timestamp(df[ts_col].iloc[-1]) if ts_col else None

    results = []

    for module_path, meta in PATTERN_REGISTRY.items():
        try:
            mod = importlib.import_module(module_path)
        except ModuleNotFoundError:
            continue

        if not hasattr(mod, "detect"):
            continue

        try:
            raw = mod.detect(df)
        except Exception as e:
            print(f"[runner] {meta['pattern_name']} error detected: {e}")
            continue

        # -- Path A: DataFrame return (candlestick / chart / harmonic main path) --
        if isinstance(raw, pd.DataFrame):
            if raw.empty:
                continue
            for _, row in raw.iterrows():
                rec = _build_record_from_df_row(ticker, meta, row, close_arr, n)
                if rec["reference_time"] is not None:
                    results.append(rec)

        # -- Path B: list of dict return --
        elif isinstance(raw, list):
            for item in raw:
                if isinstance(item, dict):
                    rec = _build_record_from_df_row(
                        ticker, meta, pd.Series(item), close_arr, n
                    )
                else:
                    rec = _build_pattern_record(ticker, meta, last_ts, close_arr, n)
                if rec["reference_time"] is not None:
                    results.append(rec)

        # -- Path C: True / other truthy values (legacy module fallback) --
        elif raw:
            rec = _build_pattern_record(ticker, meta, last_ts, close_arr, n)
            if rec["reference_time"] is not None:
                results.append(rec)

    return results
