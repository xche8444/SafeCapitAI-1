"""
pipeline/boost/ — ML boost layer subpackage.

Public API is identical to the old pipeline/boost_model.py so all existing
import sites work without change after updating to:
    from pipeline.boost import (...)
"""
from ._constants import (
    HORIZON,
    OUTCOME_THRESHOLD,
    MIN_SAMPLES,
    TRAIN_RATIO,
    RANDOM_SEED,
    ATR_PERIOD,
    ATR_MULTIPLIER,
    MAX_WAIT_BARS,
    _DIR_ENC,
    _TREND_ENC,
    _EXPECTED_AFTER,
    FEATURE_COLS_CANDLESTICK,
    FEATURE_COLS_CHART,
    FEATURE_COLS,
    FEATURE_COLS_GENERAL,
    _FAMILY_FEATURE_COLS,
    GROUP_A_PATTERNS_CHART,
    GROUP_A_PATTERNS_CANDLESTICK,
    GROUP_C_CANDLESTICK,
    GROUP_A_PATTERNS,
    _CHART_REVERSAL_NAMES,
    _CHART_CONTINUATION_NAMES,
    _chart_group_enc,
    _PATTERN_NAME_ENC,
    _to_slug,
)

from .storage import (
    MODELS_DIR,
    get_models_dir,
    _entry_cache,
    _save_entry,
    _load_entry,
    get_model_f1,
    model_key_exists,
)

from .features import (
    _rsi,
    _atr_pct,
    _volume_ratio,
    _price_change_before,
    _volume_trend,
    _rsi_delta,
    _volume_contraction,
    _volume_breakout,
    _candle_shape,
    _macd_histogram,
    _bb_position,
    _compute_atr_absolute,
    _pattern_tightness,
)

from .labels import (
    _compute_outcome,
    _compute_outcome_adaptive,
    _compute_breakout_outcome,
)

from .trainer import (
    build_features,
    diagnose_per_pattern,
    _make_fresh_model,
    _make_candidates,
    _eval_one,
    compare,
    train_per_pattern,
    train_general,
)

from .predictor import (
    _build_feat_vector,
    predict,
)

_CONTEXT_EXPORTS = {
    "CONTEXT_MODEL_KEY",
    "CONTEXT_PRICE_HORIZON",
    "CONTEXT_HORIZON_GRID",
    "CONTEXT_PRICE_THRESHOLD",
    "_ctx_model_key",
    "_build_context_vec",
    "build_context_features",
    "train_context_model",
    "predict_context",
}


def __getattr__(name: str):
    """Lazy compatibility exports for the moved context predictor module."""
    if name in _CONTEXT_EXPORTS:
        from pipeline import context_predictor
        return getattr(context_predictor, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

__all__ = [
    # constants
    "HORIZON", "OUTCOME_THRESHOLD", "MIN_SAMPLES", "TRAIN_RATIO", "RANDOM_SEED",
    "ATR_PERIOD", "ATR_MULTIPLIER", "MAX_WAIT_BARS",
    "_DIR_ENC", "_TREND_ENC", "_EXPECTED_AFTER",
    "FEATURE_COLS_CANDLESTICK", "FEATURE_COLS_CHART", "FEATURE_COLS",
    "FEATURE_COLS_GENERAL", "_FAMILY_FEATURE_COLS",
    "GROUP_A_PATTERNS_CHART", "GROUP_A_PATTERNS_CANDLESTICK",
    "GROUP_C_CANDLESTICK", "GROUP_A_PATTERNS",
    "_CHART_REVERSAL_NAMES", "_CHART_CONTINUATION_NAMES",
    "_chart_group_enc", "_PATTERN_NAME_ENC", "_to_slug",
    # storage
    "MODELS_DIR", "get_models_dir", "_entry_cache",
    "_save_entry", "_load_entry", "get_model_f1", "model_key_exists",
    # features
    "_rsi", "_atr_pct", "_volume_ratio", "_price_change_before",
    "_volume_trend", "_rsi_delta", "_volume_contraction", "_volume_breakout",
    "_candle_shape", "_macd_histogram", "_bb_position",
    "_compute_atr_absolute", "_pattern_tightness",
    # labels
    "_compute_outcome", "_compute_outcome_adaptive", "_compute_breakout_outcome",
    # trainer
    "build_features", "diagnose_per_pattern",
    "_make_fresh_model", "_make_candidates", "_eval_one",
    "compare", "train_per_pattern", "train_general",
    # predictor
    "_build_feat_vector", "predict",
    # context
    "CONTEXT_MODEL_KEY", "CONTEXT_PRICE_HORIZON", "CONTEXT_HORIZON_GRID",
    "CONTEXT_PRICE_THRESHOLD",
    "_ctx_model_key",
    "_build_context_vec", "build_context_features",
    "train_context_model", "predict_context",
]
