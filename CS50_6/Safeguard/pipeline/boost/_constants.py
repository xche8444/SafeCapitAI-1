"""
pipeline/boost/_constants.py — shared constants, encoding maps, feature column lists.
All values here are pure data (no I/O, no ML deps).
"""
from __future__ import annotations

# ── ML hyperparameters ────────────────────────────────────────────
HORIZON           = {"candlestick": 15, "chart": 20}
OUTCOME_THRESHOLD = 0.005
MIN_SAMPLES       = 50
TRAIN_RATIO       = 0.8
RANDOM_SEED       = 42

# ATR-adaptive outcome labeling
ATR_PERIOD     = 14
# ATR target multiplier per interval: longer bars need a larger move to be meaningful
ATR_MULTIPLIER = {"1h": 1.0, "1d": 1.5, "1wk": 2.0}
MAX_WAIT_BARS  = {"candlestick": 30, "chart": 50}

_NEUTRAL_CHART_PATTERNS: frozenset = frozenset({
    "Rectangle", "Symmetrical Triangle", "Megaphone",
})

# ── Encoding maps ─────────────────────────────────────────────────
_DIR_ENC        = {"bullish": 1, "bearish": -1, "neutral": 0}
_TREND_ENC      = {"up": 1, "down": -1, "flat": 0}
_EXPECTED_AFTER = {"bullish": "up", "bearish": "down", "neutral": "flat"}

# ── Feature column lists (per family) ────────────────────────────
FEATURE_COLS_CANDLESTICK = [
    "duration_bars", "direction_enc",
    "volume_ratio",  "volume_trend",
    "rsi",           "rsi_delta",
    "atr_pct",       "price_change_before",
    "body_ratio", "lower_wick_ratio", "upper_wick_ratio", "candle_return",
]

FEATURE_COLS_CHART = [
    "duration_bars", "direction_enc", "group_enc",
    "volume_ratio",  "volume_contraction", "volume_breakout",
    "rsi",           "rsi_delta",
    "atr_pct",       "price_change_before",
    "macd_hist",     "bb_position",        "pattern_tightness",
]

# harmonic / other families: legacy feature set (includes rule-layer outputs)
FEATURE_COLS = [
    "base_score", "duration_bars", "direction_enc",
    "trend_before_enc", "trend_after_enc",
    "volume_ratio", "atr_pct", "rsi", "price_change_before",
]
FEATURE_COLS_GENERAL = FEATURE_COLS + ["pattern_name_enc"]

_FAMILY_FEATURE_COLS: dict[str, list[str]] = {
    "candlestick": FEATURE_COLS_CANDLESTICK,
    "chart":       FEATURE_COLS_CHART,
}

# ── Pattern groups ────────────────────────────────────────────────
GROUP_A_PATTERNS_CHART = [
    "Rectangle", "Cup & Handle", "Ascending Channel",
    "Rising Wedge", "Pennant", "Symmetrical Triangle",
    "Descending Channel", "Falling Wedge", "Double Bottom", "Triple Bottom",
]
GROUP_A_PATTERNS_CANDLESTICK = [
    "Hammer", "Inverted Hammer", "Shooting Star",
]
GROUP_C_CANDLESTICK: set[str] = {"Doji", "Spinning Top", "Harami"}

GROUP_A_PATTERNS = GROUP_A_PATTERNS_CHART  # backward-compat alias

# ── Chart pattern subgroup encoding ───────────────────────────────
_CHART_REVERSAL_NAMES = {
    "Head & Shoulders", "Inverse Head & Shoulders",
    "Double Top", "Double Bottom",
    "Triple Top", "Triple Bottom",
    "Diamond Top", "Diamond Bottom",
}
_CHART_CONTINUATION_NAMES = {
    "Flag", "Pennant", "Cup & Handle",
    "Ascending Channel", "Descending Channel",
    "Rising Wedge", "Falling Wedge",
}


def _chart_group_enc(pattern_name: str) -> int:
    """0=reversal, 1=continuation, 2=breakout/other."""
    if pattern_name in _CHART_REVERSAL_NAMES:
        return 0
    if pattern_name in _CHART_CONTINUATION_NAMES:
        return 1
    return 2


# pattern name → integer encoding per interval; populated at training time
_PATTERN_NAME_ENC: dict[str, dict[str, int]] = {}


def _to_slug(pattern_name: str) -> str:
    """'Cup & Handle' → 'cup_and_handle' for model file naming."""
    return (
        pattern_name.lower()
        .replace(" & ", "_and_")
        .replace(" ", "_")
        .replace("&", "and")
    )
