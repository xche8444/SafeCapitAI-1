"""
Compatibility wrapper for the Context Predictor.

The implementation moved to pipeline.context_predictor so the ML boost package
can stay focused on per-pattern boost models. Keep this module to avoid
breaking older imports such as pipeline.boost.context.predict_context.
"""
from pipeline.context_predictor import (
    CONTEXT_MODEL_KEY,
    CONTEXT_PRICE_HORIZON,
    CONTEXT_HORIZON_GRID,
    CONTEXT_PRICE_THRESHOLD,
    _ctx_model_key,
    _build_context_vec,
    build_context_features,
    train_context_model,
    predict_context,
)

__all__ = [
    "CONTEXT_MODEL_KEY",
    "CONTEXT_PRICE_HORIZON",
    "CONTEXT_HORIZON_GRID",
    "CONTEXT_PRICE_THRESHOLD",
    "_ctx_model_key",
    "_build_context_vec",
    "build_context_features",
    "train_context_model",
    "predict_context",
]
