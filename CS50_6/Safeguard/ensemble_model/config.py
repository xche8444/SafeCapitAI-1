"""
ensemble_model/config.py
Constants shared across the fusion/stacking ensemble.
"""
from pathlib import Path

# ── Label definition ─────────────────────────────────────────────────────────
# Index 0=positive, 1=neutral, 2=negative (matches sklearn convention: sorted)
CLASSES = ["positive", "neutral", "negative"]
CLASS_TO_IDX = {c: i for i, c in enumerate(CLASSES)}
IDX_TO_CLASS = {i: c for i, c in enumerate(CLASSES)}
N_CLASSES = 3

# ── Forward-return labelling ──────────────────────────────────────────────────
LABEL_FORWARD_BARS: dict[str, int] = {"1h": 5, "1d": 5, "1wk": 3}

# Fixed %-based neutral zone (fraction, not percentage).
# Interpretation: if |close_fwd / close_now - 1| < threshold → neutral.
#   1h  : 5-hour return < 0.5% = sideways
#   1d  : 5-day  return < 1.5% = sideways
#   1wk : 3-week return < 4.0% = sideways
# Calibrate so neutral ≈ 20-35% of samples. Raise the value if neutral is
# still too rare after re-exporting; lower it if neutral becomes the majority.
LABEL_NEUTRAL_THRESHOLD: dict[str, float] = {"1h": 0.005, "1d": 0.015, "1wk": 0.040}

# Kept for reference only — no longer used in labelling.
# LABEL_ATR_MULTIPLIER was retired because ATR before a pattern breakout is
# systematically smaller than the post-pattern forward return, producing
# near-zero neutral samples regardless of the multiplier value.
LABEL_ATR_MULTIPLIER: dict[str, float] = {"1h": 1.0, "1d": 1.5, "1wk": 2.0}

# ── OOF training ─────────────────────────────────────────────────────────────
N_FOLDS = 5
RANDOM_STATE = 42
MIN_TRAIN_SAMPLES = 50  # warn if below this

# ── Model persistence ────────────────────────────────────────────────────────
_SAFEGUARD_ROOT = Path(__file__).parent.parent
MODELS_DIR = _SAFEGUARD_ROOT / "models" / "ensemble"  # /{interval}/ appended at runtime

# ── Encoding maps (same as boost_model.py) ──────────────────────────────────
DIR_ENC = {"bullish": 1, "neutral": 0, "bearish": -1}
TREND_ENC = {"up": 1, "flat": 0, "down": -1}
FAMILY_ENC = {"chart": 3, "harmonic": 2, "candlestick": 1}
CONTEXT_ENC = {"Positive": 1, "Neutral": 0, "Negative": -1}

# ── Sentiment score defaults (used when live data is unavailable) ─────────────
# Represents a truly uncertain / no-signal state.
DEFAULT_SENTIMENT = {
    "news_score": 0.5,
    "news_avg_pos": 0.333,
    "news_avg_neg": 0.333,
    "news_avg_neu": 0.334,
    "news_article_count": 0.0,
    "news_pos_neg_diff": 0.0,
    "x_score": 0.5,
    "x_avg_pos": 0.333,
    "x_avg_neg": 0.333,
    "x_avg_neu": 0.334,
    "x_post_count": 0.0,
    "x_pos_neg_diff": 0.0,
    "combined_score": 0.5,
}

# ── Fundamentals defaults ────────────────────────────────────────────────────
DEFAULT_FUNDAMENTALS = {
    # Calendar / event features (5)
    "days_to_next_earnings": 90.0,
    "earnings_in_7d": 0.0,
    "earnings_in_30d": 0.0,
    "eps_surprise": 0.0,
    "has_eps_actual": 0.0,
    # Financial ratio features — normalised to [0, 1] (8)
    "pe_ratio_norm": 0.5,           # clip(pe, 0, 100) / 100; 0.5 = unknown
    "roe_norm": 0.5,                # (clip(roe, -0.5, 1.0) + 0.5) / 1.5
    "profit_margin_norm": 0.5,      # (clip(pm, -0.5, 0.5) + 0.5) / 1.0
    "current_ratio_norm": 0.4,      # clip(cr, 0, 5) / 5
    "debt_to_equity_norm": 0.3,     # clip(de, 0, 5) / 5
    "revenue_growth_norm": 0.5,     # (clip(rg, -0.5, 1.0) + 0.5) / 1.5
    "analyst_upside_norm": 0.5,     # (clip(upside, -0.5, 1.0) + 0.5) / 1.5
    "qualitative_risk_norm": 0.5,   # clip(risk_score, 0, 10) / 10
}


# Interval-specific meta-learner inputs. Short horizons should not be forced
# to listen to slow-moving factors such as fundamentals.
INTERVAL_SENTIMENT_FEATURES: dict[str, list[str]] = {
    # Intraday: only recent news coverage is expected to matter reliably.
    "1h": [
        "news_score",
        "news_diff",
        "news_article_count",
        "news_age_hours",
        "has_news",
    ],
    # Daily: news and social sentiment can both contribute.
    "1d": [
        "news_score",
        "news_diff",
        "news_article_count",
        "news_age_hours",
        "has_news",
        "x_score",
        "x_diff",
        "x_post_count",
        "x_age_hours",
        "has_x",
        "combined_score",
        "sentiment_coverage",
    ],
    # Weekly: keep all sentiment features; fundamentals are added separately.
    "1wk": [
        "news_score",
        "news_diff",
        "news_article_count",
        "news_age_hours",
        "has_news",
        "x_score",
        "x_diff",
        "x_post_count",
        "x_age_hours",
        "has_x",
        "combined_score",
        "sentiment_coverage",
    ],
}

INTERVAL_USE_FUNDAMENTALS: dict[str, bool] = {
    "1h": False,
    "1d": False,
    "1wk": True,
}
