"""
pipeline/scorer.py — Family-based Scoring and Filtering Layer
================================================================
Responsibilities: Receive the raw pattern list output by runner.py,
      score candlestick / chart / harmonic patterns separately,
      filter out low-quality patterns, and return a result list with complete scoring fields.

Scoring logic for the three families:
  candlestick — three-group strategy
    Group A, single-candle directional patterns: Hammer / Inverted Hammer / Shooting Star
        score = 0.35 + shape_bonus(max=0.30) + pre_trend(0.25) + post_trend(0.10)
        Threshold 0.60: pre-trend alignment is required. Single-candle patterns without trend support are discarded
    Group B, multi-candle directional patterns: Engulfing / Morning Star / Evening Star
        score = 0.40 + shape_bonus(max=0.25) + pre_trend(0.25) + post_trend(0.10)
        Threshold 0.55: the internal structure of the pattern already contains information, so patterns with medium quality can be inserted into the database
    Group C, neutral hesitation patterns: Doji / Spinning Top / Harami
        score = 0.40 + shape_bonus(max=0.20) + trend_clarity(0.20)
        Threshold 0.65: they must appear at the end of a clear trend, which is the strictest threshold among the three groups
  
  chart       — pattern fit 40% + pre-trend alignment 35% + post-trend validation 25%
  harmonic    — bidirectional validation using both pre-trend and post-trend
                Fibonacci accuracy is already guaranteed by detect()
                returns 0.40 / 0.70 / 1.00

Filtering thresholds, patterns below the threshold are directly discarded and not written into the DB:
  candlestick : 0.60
  chart       : 0.55
  harmonic    : 0.40

Visualization threshold:
  Charts are generated only when score >= 0.70 for all families, filtered in visualization.py
================================================================
"""
from __future__ import annotations

import numpy as np

# ── Trend-detection constants ────────────────────────────────────────────────
_SLOPE_THRESHOLD = 0.0003
_SWING_WINDOW    = 3
_EXPECTED_PRIOR  = {"bullish": "down", "bearish": "up",  "neutral": None}
_EXPECTED_POST   = {"bullish": "up",   "bearish": "down", "neutral": None}


# ════════════════════════════════════════════════════════════════
#  Trend detection helpers (migrated from score.py)
# ════════════════════════════════════════════════════════════════

def _linear_slope(values: np.ndarray) -> float:
    n = len(values)
    if n < 2:
        return 0.0
    x      = np.arange(n, dtype=float)
    x_mean = x.mean()
    y_mean = values.mean()
    denom  = ((x - x_mean) ** 2).sum()
    if denom == 0:
        return 0.0
    slope = ((x - x_mean) * (values - y_mean)).sum() / denom
    base  = abs(values[0]) if values[0] != 0 else 1.0
    return float(slope / base)


def _lower_low(close: np.ndarray, end_idx: int, window: int) -> bool:
    s2, s1 = end_idx - 2 * window, end_idx - window
    if s2 < 0:
        return False
    return float(close[s1:end_idx].min()) < float(close[s2:s1].min())


def _higher_high(close: np.ndarray, end_idx: int, window: int) -> bool:
    s2, s1 = end_idx - 2 * window, end_idx - window
    if s2 < 0:
        return False
    return float(close[s1:end_idx].max()) > float(close[s2:s1].max())


def _lower_low_after(close: np.ndarray, start_idx: int, window: int, n: int) -> bool:
    if start_idx + 2 * window >= n:
        return False
    return (float(close[start_idx + 1 : start_idx + window + 1].min()) <
            float(close[start_idx + window + 1 : start_idx + 2 * window + 1].min()))


def _higher_high_after(close: np.ndarray, start_idx: int, window: int, n: int) -> bool:
    if start_idx + 2 * window >= n:
        return False
    return (float(close[start_idx + 1 : start_idx + window + 1].max()) >
            float(close[start_idx + window + 1 : start_idx + 2 * window + 1].max()))


def _harmonic_quality_note(score: float, trend_before: str, trend_after: str) -> str:
    """Quality description for harmonic patterns (verbose, with trend context)."""
    if score >= 1.00:
        return f"Confirmed (pre={trend_before}, post={trend_after})"
    if score >= 0.70:
        if trend_before in ("up", "down"):
            return f"Pre-trend confirmed ({trend_before})"
        return f"Post-trend confirmed ({trend_after})"
    return f"Shape detected, unconfirmed (pre={trend_before}, post={trend_after})"


def detect_trend_before(
    close: np.ndarray,
    end_idx: int,
    window: int = 10,
    swing_window: int = _SWING_WINDOW,
    slope_threshold: float = _SLOPE_THRESHOLD,
) -> str:
    start = max(0, end_idx - window)
    if end_idx <= start:
        return "flat"
    slope = _linear_slope(close[start:end_idx])
    ll    = _lower_low(close, end_idx, swing_window)
    hh    = _higher_high(close, end_idx, swing_window)
    if slope < -slope_threshold or ll:
        return "flat" if (slope > slope_threshold and not ll) else "down"
    if slope > slope_threshold or hh:
        return "flat" if (slope < -slope_threshold and not hh) else "up"
    return "flat"


def detect_trend_after(
    close: np.ndarray,
    start_idx: int,
    n: int,
    window: int = 10,
    swing_window: int = _SWING_WINDOW,
    slope_threshold: float = _SLOPE_THRESHOLD,
) -> str:
    end = min(n, start_idx + window + 1)
    if end <= start_idx + 1:
        return "flat"
    segment = close[start_idx + 1 : end]
    if len(segment) == 0:
        return "flat"
    slope = _linear_slope(segment)
    ll    = _lower_low_after(close, start_idx, swing_window, n)
    hh    = _higher_high_after(close, start_idx, swing_window, n)
    if slope < -slope_threshold or ll:
        return "flat" if (slope > slope_threshold and not ll) else "down"
    if slope > slope_threshold or hh:
        return "flat" if (slope < -slope_threshold and not hh) else "up"
    return "flat"


def score_pattern(
    direction: str,
    trend_before: str,
    trend_after: str,
) -> tuple[float, str]:
    """Table 1 scoring: minimum 0.40, never returns 0."""
    score = 0.40
    ep = _EXPECTED_PRIOR.get(direction)
    eq = _EXPECTED_POST.get(direction)
    if ep is not None and trend_before == ep:
        score += 0.30
    if eq is not None and trend_after == eq:
        score += 0.30
    score = round(score, 2)
    return score, _harmonic_quality_note(score, trend_before, trend_after)

# ── Family-based Filtering Thresholds ─────────────────────────────────────────────────────────────
SCORE_THRESHOLDS: dict[str, float] = {
    "candlestick_A": 0.60,   # Single-candle directional patterns (Hammer / Inverted Hammer / Shooting Star)
    "candlestick_B": 0.55,   # Multi-candle directional patterns (Engulfing / Morning Star / Evening Star)
    "candlestick_C": 0.65,   # Neutral hesitation patterns (Doji / Spinning Top / Harami)
    "chart":         0.55,   # Moderate threshold, patterns with misaligned pre-trends are unlikely to pass
    "harmonic":      0.40,   # Rare signals, all retained (0.40 is the minimum base score)
}

VISUALIZATION_THRESHOLD = 0.70

# ── Candlestick Three Groups ───────────────────────────────────────────────────────
# Group A: single-candle directional patterns — direction is expressed through shadow/body ratios and strongly depends on pre-trend confirmation
_CANDLE_GROUP_A = {"Hammer", "Inverted Hammer", "Shooting Star"}
# Group B: multi-candle directional patterns — internal structure already implies trend reversal information, such as engulfing / morning star / evening star
_CANDLE_GROUP_B = {"Bullish Engulfing", "Bearish Engulfing", "Morning Star", "Evening Star"}
# Group C: neutral hesitation patterns — do not express a fixed direction, only check whether the pre-trend is clear
_CANDLE_GROUP_C = {"Doji", "Spinning Top", "Harami"}

# ── Trend judgment windows for each time interval, measured by number of K-line bars ────────────────────────────────────────
# 1h: high-frequency bars, so the window is smaller; 1d: daily bars need more bars to judge the trend; 1wk: each bar already contains one week of information
_TREND_WINDOWS: dict[str, dict[str, int]] = {
    "30m": {"candlestick": 8,  "chart": 32, "harmonic": 16},
    "1h":  {"candlestick": 5,  "chart": 20, "harmonic": 10},
    "1d":  {"candlestick": 10, "chart": 40, "harmonic": 20},
    "1wk": {"candlestick": 3,  "chart": 15, "harmonic": 8},
}

# Mapping between direction and expected trend
_EXPECTED_BEFORE = {"bullish": "down", "bearish": "up"}
_EXPECTED_AFTER  = {"bullish": "up",   "bearish": "down"}


def _trend_matches(trend: str, direction: str, side: str) -> bool:
    """Check whether the actual trend is consistent with the expected pattern direction."""
    if direction == "neutral":
        return False
    expected = _EXPECTED_BEFORE if side == "before" else _EXPECTED_AFTER
    return trend == expected.get(direction)

def _shape_bonus(raw_confidence: float, max_bonus: float) -> float:
    """
    Linearly map raw_confidence [0.5, 1.0] to [0, max_bonus].
    raw_confidence = 0.50 → bonus = 0.00, meaning the pattern barely passes the detection threshold
    raw_confidence = 0.75 → bonus = max_bonus / 2
    raw_confidence = 1.00 → bonus = max_bonus, meaning the highest-quality pattern
    """
    return round(max(0.0, min(max_bonus, (raw_confidence - 0.50) / 0.50 * max_bonus)), 4)



# ════════════════════════════════════════════════════════════════
#  Scoring Functions for Each Family
# ════════════════════════════════════════════════════════════════

def _score_candlestick(
    record: dict, close_arr: np.ndarray, n: int, windows: dict
) -> tuple[float, str, str, str]:
    """
    Candlestick three-group scoring strategy
    ─────────────────────────────────────────────────────────────
    Group A, single-candle directional patterns: Hammer / Inverted Hammer / Shooting Star
        score = 0.35 + shape_bonus(max=0.30) + pre_trend(0.25) + post_trend(0.10)
        Single-candle patterns often produce false signals, so pre-trend confirmation is the core factor.
        post_trend has a low weight of 0.10, because confirmation after one 1h candle may not be sufficient immediately.

    Group B, multi-candle directional patterns: Bullish/Bearish Engulfing / Morning Star / Evening Star
        score = 0.40 + shape_bonus(max=0.25) + pre_trend(0.25) + post_trend(0.10)
        The internal structure already implies a trend reversal, since the first candle must be an opposite-direction body.
        The base score is aligned with harmonic patterns.
        The upper limit of shape_bonus is slightly lower at 0.25 to prevent shape from dominating the score alone.

    Group C, neutral hesitation patterns: Doji / Spinning Top / Harami
        score = 0.40 + shape_bonus(max=0.20) + trend_clarity(0.20)
        These patterns do not express a fixed direction, so trend direction alignment is not checked.
        As long as the pre-trend has a clear direction, meaning not flat, add 0.20.
        This means hesitation signals appearing at the end of a trend are more valuable.

    Return (score, quality_note, trend_before, trend_after)
    """
    shape     = float(record.get("raw_confidence", 0.60))
    direction = record.get("direction", "neutral")
    name      = record.get("pattern_name", "")
    window    = windows["candlestick"]

    if n > 0:
        ref_idx = max(0, n - 1)
        tb = detect_trend_before(close_arr, ref_idx, window=window)
        ta = detect_trend_after(close_arr, ref_idx, n, window=window)
    else:
        tb = ta = "flat"

    # ── Group C: neutral hesitation patterns ─────────────────────────────────────────────────────
    if name in _CANDLE_GROUP_C or direction == "neutral":
        bonus   = _shape_bonus(shape, max_bonus=0.20)
        clarity = 0.20 if tb in ("up", "down") else 0.0
        score   = round(min(1.0, 0.40 + bonus + clarity), 4)
        return score, _quality_note(score, "candlestick_C"), tb, ta

    # ── Group A: single-candle directional patterns ────────────────────────────────────────────────────
    if name in _CANDLE_GROUP_A:
        bonus = _shape_bonus(shape, max_bonus=0.30)
        pre   = 0.25 if _trend_matches(tb, direction, "before") else 0.0
        post  = 0.10 if _trend_matches(ta, direction, "after")  else 0.0
        score = round(min(1.0, 0.35 + bonus + pre + post), 4)
        return score, _quality_note(score, "candlestick_A"), tb, ta

    # ── Group B: multi-candle directional patterns, default fallback including newly added future patterns ─────────────────
    bonus = _shape_bonus(shape, max_bonus=0.25)
    pre   = 0.25 if _trend_matches(tb, direction, "before") else 0.0
    post  = 0.10 if _trend_matches(ta, direction, "after")  else 0.0
    score = round(min(1.0, 0.40 + bonus + pre + post), 4)
    return score, _quality_note(score, "candlestick_B"), tb, ta

def _score_chart(
    record: dict, close_arr: np.ndarray, n: int, windows: dict
) -> tuple[float, str, str, str]:
    """
    Chart pattern scoring
    ─────────────────────────────────────────────────────────────
    Chart patterns are meaningful only when there is a clear pre-trend,
    so the pre-trend has the highest weight.

    score = shape_fit × 0.40
          + pre_trend_match  × 0.35
          + post_trend_match × 0.25

    Neutral direction patterns, such as rectangles and symmetrical triangles,
    do not depend on trend, so shape_fit is used directly.
    Return (score, quality_note, trend_before, trend_after)
    """
    shape     = float(record.get("raw_confidence", 0.75))
    direction = record.get("direction", "neutral")
    window    = windows["chart"]

    if n > 0:
        ref_idx = max(0, n - 1)
        tb = detect_trend_before(close_arr, ref_idx, window=window)
        ta = detect_trend_after(close_arr, ref_idx, n, window=window // 2)
    else:
        tb = ta = "flat"

    if direction == "neutral":
        score = round(min(1.0, shape), 4)
    else:
        score  = shape * 0.40
        score += 0.35 if _trend_matches(tb, direction, "before") else 0.0
        score += 0.25 if _trend_matches(ta, direction, "after")  else 0.0
        score  = round(min(1.0, score), 4)

    return score, _quality_note(score, "chart"), tb, ta


def _score_harmonic(
    record: dict, close_arr: np.ndarray, n: int, windows: dict
) -> tuple[float, str, str, str]:
    """
    Harmonic pattern scoring
    ─────────────────────────────────────────────────────────────
    Fibonacci ratio accuracy has already been verified inside detect(),
    so only bidirectional trend validation is performed here.
    Use x_idx / d_idx, exact bar indexes, to locate the pattern interval
    and avoid end-position approximation.

    score = 0.40, base
          + 0.30, pre-trend alignment
          + 0.30, post-trend alignment
    Return (score, quality_note, trend_before, trend_after)
    """
    direction = record.get("direction", "neutral")
    x_idx     = int(record.get("x_idx", 0))
    d_idx     = int(record.get("d_idx", max(0, n - 1)))
    window    = windows["harmonic"]

    if n > 0:
        x_idx = max(0, min(x_idx, n - 1))
        d_idx = max(0, min(d_idx, n - 1))
        tb = detect_trend_before(close_arr, x_idx, window=window)
        ta = detect_trend_after(close_arr, d_idx, n, window=window)
    else:
        tb = ta = "flat"

    score, note = score_pattern(direction, tb, ta)
    return score, note, tb, ta


# ── Family to scoring function mapping ────────────────────────────────────────────────────────
_SCORERS: dict[str, callable] = {
    "candlestick": _score_candlestick,
    "chart":       _score_chart,
    "harmonic":    _score_harmonic,
}


# ════════════════════════════════════════════════════════════════
#  quality_note Generation
# ════════════════════════════════════════════════════════════════

def _quality_note(score: float, family: str) -> str:
    """
    Generate a readable confidence description based on the distance
    between the score and the family threshold.
    harmonic generates its own note through score_pattern(), so this function is not used.
    """
    threshold = SCORE_THRESHOLDS.get(family, 0.55)
    if score >= threshold + 0.25:
        return "High confidence"
    if score >= threshold + 0.05:
        return "Medium confidence"
    return "Low confidence"


# ════════════════════════════════════════════════════════════════
#  Main Entry Point
# ════════════════════════════════════════════════════════════════

def score_and_filter(results: list[dict], df, interval: str = "1h") -> list[dict]:
    """
    Score the raw pattern list returned by runner.py and filter it by family threshold.

    Args:
        results  : Return value of run_all_patterns(), list[dict]
                   Each record should contain raw_confidence for candlestick/chart
                   or x_idx / d_idx for harmonic
        df       : Original OHLCV DataFrame, which should contain a Close or close column
        interval : K-line interval, '1h' / '1d' / '1wk', which determines the trend judgment window size

    Returns:
        Filtered list[dict], with the following fields completed:
            score / quality_note / trend_before / trend_after
        Temporary fields, raw_confidence / x_idx / d_idx, are removed and will not be written into the DB
    """
    windows = _TREND_WINDOWS.get(interval, _TREND_WINDOWS["1h"])

    close_col = "Close" if "Close" in df.columns else "close"
    close_arr = (
        df[close_col].to_numpy(dtype=float)
        if close_col in df.columns
        else np.array([], dtype=float)
    )
    n = len(close_arr)

    kept = dropped = 0
    scored: list[dict] = []

    for record in results:
        family    = record.get("pattern_family", "candlestick")
        scorer_fn = _SCORERS.get(family, _score_candlestick)

        score, note, tb, ta = scorer_fn(record, close_arr, n, windows)

        # Select the corresponding threshold by candlestick group, while other families use global thresholds
        if family == "candlestick":
            name = record.get("pattern_name", "")
            if name in _CANDLE_GROUP_A:
                threshold = SCORE_THRESHOLDS["candlestick_A"]
            elif name in _CANDLE_GROUP_C:
                threshold = SCORE_THRESHOLDS["candlestick_C"]
            else:                               # Group B and unknown patterns
                threshold = SCORE_THRESHOLDS["candlestick_B"]
        else:
            threshold = SCORE_THRESHOLDS.get(family, 0.55)

        if score < threshold:
            dropped += 1
            continue

        rec = record.copy()
        rec["score"]        = score
        rec["quality_note"] = note
        rec["trend_before"] = tb
        rec["trend_after"]  = ta
        # Remove temporary intermediate fields, not written into the DB
        rec.pop("raw_confidence", None)
        rec.pop("x_idx", None)
        rec.pop("d_idx", None)

        scored.append(rec)
        kept += 1

    total = kept + dropped
    # Log candlestick thresholds by group
    print(f"[scorer] {total} detected → {kept} kept, {dropped} filtered out "
          f"(thresholds: "
          f"candlestick_A={SCORE_THRESHOLDS['candlestick_A']} "
          f"candlestick_B={SCORE_THRESHOLDS['candlestick_B']} "
          f"candlestick_C={SCORE_THRESHOLDS['candlestick_C']}, "
          f"chart={SCORE_THRESHOLDS['chart']}, "
          f"harmonic={SCORE_THRESHOLDS['harmonic']})")
    return scored