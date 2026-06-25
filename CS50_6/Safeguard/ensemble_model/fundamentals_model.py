"""
ensemble_model/fundamentals_model.py

Small 3-class classifier trained on 8 fundamentals features:
  days_to_next_earnings, earnings_in_7d, earnings_in_30d, eps_surprise,
  has_eps_actual, total_events_7d, high_importance_events_7d, us_events_7d

During training, earnings data is sparse (mostly defaults), so the model
learns a baseline prior. At live inference it receives real Finnhub data
and produces more informative earnings-window signals.

Saved to: models/ensemble/{interval}/fundamentals_model.pkl
"""
from __future__ import annotations

import logging
import pickle
from pathlib import Path

import numpy as np
import pandas as pd

from .config import MODELS_DIR, N_CLASSES, RANDOM_STATE
from .feature_extractor import FUNDAMENTALS_FEATURE_COLS

logger = logging.getLogger(__name__)

_FILENAME = "fundamentals_model.pkl"


def _build_clf():
    try:
        import lightgbm as lgb
        return lgb.LGBMClassifier(
            objective="multiclass",
            num_class=N_CLASSES,
            n_estimators=150,
            learning_rate=0.05,
            max_depth=4,
            num_leaves=15,
            min_child_samples=5,
            subsample=0.8,
            reg_alpha=0.5,
            reg_lambda=3.0,
            random_state=RANDOM_STATE,
            verbose=-1,
        )
    except ImportError:
        pass
    try:
        import xgboost as xgb
        return xgb.XGBClassifier(
            objective="multi:softprob",
            num_class=N_CLASSES,
            n_estimators=150,
            learning_rate=0.05,
            max_depth=4,
            random_state=RANDOM_STATE,
        )
    except ImportError:
        pass
    from sklearn.linear_model import LogisticRegression
    return LogisticRegression(
        max_iter=1000,
        C=0.5,
        random_state=RANDOM_STATE,
    )


class FundamentalsModel:
    """3-class classifier on 8 fundamentals features."""

    def __init__(self):
        self._model = None
        self.feature_cols_: list[str] = []

    # ── persistence helpers ───────────────────────────────────────────────────

    def _path(self, interval: str) -> Path:
        p = MODELS_DIR / interval / _FILENAME
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    def exists(self, interval: str) -> bool:
        return self._path(interval).exists()

    # ── training ─────────────────────────────────────────────────────────────

    def fit(self, X: pd.DataFrame, y: pd.Series) -> "FundamentalsModel":
        from sklearn.utils.class_weight import compute_sample_weight
        available = [c for c in FUNDAMENTALS_FEATURE_COLS if c in X.columns]
        self.feature_cols_ = available or list(X.columns)
        self._model = _build_clf()
        sw = compute_sample_weight("balanced", y)
        self._model.fit(X[self.feature_cols_], y, sample_weight=sw)
        return self

    # ── inference ────────────────────────────────────────────────────────────

    def predict_proba(self, X: pd.DataFrame) -> np.ndarray:
        """Returns shape (N, 3): [P(positive), P(neutral), P(negative)]."""
        if self._model is None:
            raise RuntimeError("Not fitted — call fit() or load() first.")
        X_aligned = X.reindex(columns=self.feature_cols_, fill_value=0.0)
        return self._model.predict_proba(X_aligned)

    # ── save / load ───────────────────────────────────────────────────────────

    def save(self, interval: str) -> None:
        path = self._path(interval)
        with open(path, "wb") as f:
            pickle.dump({"model": self._model, "feature_cols": self.feature_cols_}, f)
        logger.info("Saved fundamentals model → %s", path)

    def load(self, interval: str) -> "FundamentalsModel":
        path = self._path(interval)
        if not path.exists():
            raise FileNotFoundError(f"No fundamentals model at {path}")
        with open(path, "rb") as f:
            obj = pickle.load(f)
        self._model        = obj["model"]
        self.feature_cols_ = obj["feature_cols"]
        logger.info("Loaded fundamentals model from %s", path)
        return self
