"""
pipeline/config.py — Global Parameter Configuration, Single Source of Truth

All constants shared across modules are defined here and imported by each module.
They are no longer hardcoded separately, which avoids missing updates when changes are made.
"""

# ── Pattern Family Weights ───────────────────────────────────────────
#
# Integer weights: used for direction voting in aggregator.py / service.py
#   Each pattern contributes ±w votes. Chart patterns have the strongest signal,
#   due to longer duration and higher reliability.
FAMILY_WEIGHTS: dict[str, int] = {
    "candlestick": 1,
    "harmonic":    2,
    "chart":       3,
}

# Floating point weights: used for continuous signal weighting in context_builder.py, including time decay
#   chart=1.0 is used as the reference, harmonic=85%, candlestick=60%
#   The relative order is consistent with the integer weights, but the scale is normalized
#   to fit the exponential decay formula.
FAMILY_WEIGHTS_CONTEXT: dict[str, float] = {
    "chart":       1.00,
    "harmonic":    0.85,
    "candlestick": 0.60,
}

# ── Context Builder Parameters ──────────────────────────────────────────
CONTEXT_NEUTRAL_THRESHOLD = 0.20   # |aggregate| < this value → Neutral
CONTEXT_TAU_HOURS         = 48.0   # Time decay half-life, in hours


# ── Direction Score Normalization ──────────────────────────────────────────────────
# Map the signed weighted vote count, which can be a positive or negative integer,
# to a 1-100 score, where 50 is neutral.
# Smooth saturation: the constant 30 controls the saturation speed.
# Originally, aggregator.py and service.py each copied the same formula.
# It is extracted here for shared use to avoid updating one place but missing another.
_NORMALIZE_SATURATION = 30


def normalize_score_to_1_100(raw_score: int) -> int:
    """Map a signed weighted vote sum to a 1-100 sentiment score, where 50 = neutral."""
    if raw_score == 0:
        return 50
    norm = 50 + 50 * (raw_score / (abs(raw_score) + _NORMALIZE_SATURATION))
    return int(round(max(1, min(100, norm))))
