"""
ensemble_model/meta_learner.py

Simplified two-stage ensemble.

Stage 1 (pre-trained, frozen)
  context_predictor_{interval}.pkl  → ctx_proba[3]   (via bridge.py)
  VADER / FinBERT aggregates        → sent_feats[5]  (via bridge.py)

Stage 2 (trained here)
  FundamentalsModel (OOF during training) → fund_proba[3]
  Meta-learner on [ctx_proba + sent_feats + fund_proba] = 11 features

Total training: one FundamentalsModel (5-fold OOF) + one Meta-Learner.
No sub-model retraining from scratch.
"""
from __future__ import annotations

import logging
import pickle
import time
from pathlib import Path
from typing import List

import numpy as np
import pandas as pd
from sklearn.metrics import classification_report, f1_score
from sklearn.model_selection import TimeSeriesSplit

from .config import (
    CLASSES,
    IDX_TO_CLASS,
    INTERVAL_SENTIMENT_FEATURES,
    INTERVAL_USE_FUNDAMENTALS,
    MODELS_DIR,
    N_CLASSES,
    N_FOLDS,
    RANDOM_STATE,
)
from .bridge import SENT_FEATURE_COLS
from .fundamentals_model import FundamentalsModel

logger = logging.getLogger(__name__)

_META_FILENAME = "meta_learner.pkl"

# Column names fed into the meta-learner
_CTX_COLS  = ["ctx_prob_neg", "ctx_prob_neu", "ctx_prob_pos"]
_LEGACY_SENT_COLS = ["news_score", "news_diff", "x_score", "x_diff", "combined_score"]
_SENT_COLS = SENT_FEATURE_COLS
_FUND_COLS = ["fund_prob_pos", "fund_prob_neu", "fund_prob_neg"]  # order from FundamentalsModel
META_FEATURE_COLS = _CTX_COLS + _SENT_COLS + _FUND_COLS
LEGACY_META_FEATURE_COLS = _CTX_COLS + _LEGACY_SENT_COLS + _FUND_COLS


def meta_feature_cols_for_interval(interval: str) -> list[str]:
    sent_cols = INTERVAL_SENTIMENT_FEATURES.get(interval, _SENT_COLS)
    fund_cols = _FUND_COLS if INTERVAL_USE_FUNDAMENTALS.get(interval, True) else []
    return _CTX_COLS + sent_cols + fund_cols


def _build_meta_clf():
    try:
        import lightgbm as lgb
        return lgb.LGBMClassifier(
            objective="multiclass",
            num_class=N_CLASSES,
            n_estimators=200,
            learning_rate=0.03,
            max_depth=4,
            num_leaves=15,
            min_child_samples=5,
            subsample=0.8,
            colsample_bytree=0.7,
            reg_alpha=0.5,
            reg_lambda=2.0,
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
            n_estimators=200,
            learning_rate=0.03,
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


# ── OOF helper for FundamentalsModel ─────────────────────────────────────────

def _fund_oof(X_fund: pd.DataFrame, y: pd.Series, n_folds: int = N_FOLDS):
    """
    Train FundamentalsModel with TimeSeriesSplit OOF.

    Returns
    -------
    oof_proba   : np.ndarray (N, 3) — unbiased proba for meta-learner training
    final_model : FundamentalsModel trained on the full dataset (for inference)
    """
    n = len(X_fund)
    oof = np.full((n, N_CLASSES), 1.0 / N_CLASSES)
    tscv = TimeSeriesSplit(n_splits=n_folds)

    logger.info("FundamentalsModel OOF: %d samples, %d folds", n, n_folds)
    for fold, (tr_idx, val_idx) in enumerate(tscv.split(X_fund), 1):
        y_tr = y.iloc[tr_idx]
        if len(np.unique(y_tr)) < 2:
            logger.warning("  fold %d/%d skipped — single class in train split", fold, n_folds)
            continue
        logger.info("  fold %d/%d  train=%d  val=%d …", fold, n_folds, len(tr_idx), len(val_idx))
        t0 = time.time()
        m = FundamentalsModel()
        m.fit(X_fund.iloc[tr_idx], y_tr)
        fold_proba = m.predict_proba(X_fund.iloc[val_idx])
        oof[val_idx] = fold_proba
        fold_f1 = f1_score(y.iloc[val_idx], fold_proba.argmax(axis=1),
                           average="macro", zero_division=0)
        logger.info("  fold %d/%d  macro-F1=%.3f  (%.1fs)", fold, n_folds, fold_f1, time.time() - t0)

    overall_f1 = f1_score(y, oof.argmax(axis=1), average="macro", zero_division=0)
    logger.info("FundamentalsModel OOF macro-F1=%.3f", overall_f1)

    logger.info("FundamentalsModel final fit (N=%d) …", n)
    t0 = time.time()
    final = FundamentalsModel()
    final.fit(X_fund, y)
    logger.info("FundamentalsModel final fit done (%.1fs)", time.time() - t0)
    return oof, final


# ── Main ensemble class ───────────────────────────────────────────────────────

class EnsembleMetaLearner:
    """
    Lightweight stacking ensemble using pre-trained Safeguard models.

    Training  (fast):
        learner = EnsembleMetaLearner()
        learner.fit(X_ctx, X_sent, X_fund, y)
        learner.save("1h")

    Inference:
        learner = EnsembleMetaLearner().load("1h")
        result  = learner.predict_one(X_ctx, X_sent, X_fund)
    """

    def __init__(self, interval: str = "1h"):
        self.interval = interval
        self.fund_model  = FundamentalsModel()
        self._meta_model = None
        self.meta_feature_cols_ = meta_feature_cols_for_interval(interval)

    # ── Training ──────────────────────────────────────────────────────────────

    def fit(
        self,
        X_ctx:  pd.DataFrame,
        X_sent: pd.DataFrame,
        X_fund: pd.DataFrame,
        y: pd.Series,
    ) -> "EnsembleMetaLearner":
        """
        Steps
        -----
        1. OOF-train FundamentalsModel → fund_oof_proba (unbiased)
        2. Build meta-feature matrix: ctx_proba + sent_feats + fund_oof_proba
        3. Train meta-learner on the 11-column matrix
        """
        logger.info("=== EnsembleMetaLearner.fit() N=%d ===", len(y))

        # Step 1: fundamentals OOF
        fund_oof, self.fund_model = _fund_oof(X_fund, y)

        # Step 2: build meta-X
        meta_X = self._assemble(X_ctx, X_sent, fund_oof)
        logger.info("Meta-feature matrix: %s", meta_X.shape)

        # Step 3: train meta-learner
        from sklearn.utils.class_weight import compute_sample_weight
        self.meta_feature_cols_ = meta_feature_cols_for_interval(self.interval)
        self._meta_model = _build_meta_clf()
        clf_name = type(self._meta_model).__name__
        logger.info("Training %s on %d samples × %d features …",
                    clf_name, meta_X.shape[0], meta_X.shape[1])
        t0 = time.time()
        sw = compute_sample_weight("balanced", y)
        self._meta_model.fit(meta_X, y, sample_weight=sw)
        logger.info("%s fit done (%.1fs)", clf_name, time.time() - t0)

        train_preds = meta_X.pipe(self._meta_model.predict)
        train_f1    = f1_score(y, train_preds, average="macro", zero_division=0)
        logger.info("Meta-learner in-sample macro-F1: %.3f  (optimistic — not OOF)", train_f1)
        logger.info("\n%s", classification_report(y, train_preds,
                                                  target_names=CLASSES, zero_division=0))
        return self

    # ── Internal helpers ──────────────────────────────────────────────────────

    def _assemble(
        self,
        X_ctx:  pd.DataFrame,
        X_sent: pd.DataFrame,
        fund_proba: "np.ndarray | pd.DataFrame",
    ) -> pd.DataFrame:
        """Stack ctx + sent + fund_proba into a single (N, 11) DataFrame."""
        if isinstance(fund_proba, np.ndarray):
            fund_df = pd.DataFrame(fund_proba, columns=_FUND_COLS)
        else:
            fund_df = fund_proba.rename(columns=dict(zip(fund_proba.columns, _FUND_COLS)))

        return pd.concat(
            [
                X_ctx.reset_index(drop=True),
                X_sent.reset_index(drop=True),
                fund_df.reset_index(drop=True),
            ],
            axis=1,
        ).reindex(columns=self.meta_feature_cols_, fill_value=0.0)

    # ── Inference ─────────────────────────────────────────────────────────────

    def predict_proba(
        self,
        X_ctx:  pd.DataFrame,
        X_sent: pd.DataFrame,
        X_fund: pd.DataFrame,
    ) -> np.ndarray:
        """Returns (N, 3): [P(positive), P(neutral), P(negative)]."""
        if self._meta_model is None:
            raise RuntimeError("Not fitted — call fit() or load() first.")
        fund_proba = self.fund_model.predict_proba(X_fund)
        meta_X     = self._assemble(X_ctx, X_sent, fund_proba)
        return self._meta_model.predict_proba(meta_X)

    def predict(
        self,
        X_ctx:  pd.DataFrame,
        X_sent: pd.DataFrame,
        X_fund: pd.DataFrame,
    ) -> List[str]:
        probs = self.predict_proba(X_ctx, X_sent, X_fund)
        return [IDX_TO_CLASS[int(i)] for i in probs.argmax(axis=1)]

    def predict_one(
        self,
        X_ctx:  pd.DataFrame,
        X_sent: pd.DataFrame,
        X_fund: pd.DataFrame,
    ) -> dict:
        """Single-sample inference with sub-model breakdown."""
        probs      = self.predict_proba(X_ctx, X_sent, X_fund)[0]
        fund_probs = self.fund_model.predict_proba(X_fund)[0]
        verdict    = IDX_TO_CLASS[int(probs.argmax())]

        return {
            "verdict":       verdict.capitalize(),
            "probabilities": {c: float(probs[i]) for i, c in enumerate(CLASSES)},
            "sub_scores": {
                "context":      {
                    "negative": float(X_ctx["ctx_prob_neg"].iloc[0]),
                    "neutral":  float(X_ctx["ctx_prob_neu"].iloc[0]),
                    "positive": float(X_ctx["ctx_prob_pos"].iloc[0]),
                },
                "sentiment":    {
                    "news_score":        float(X_sent["news_score"].iloc[0]),
                    "news_article_count": float(X_sent.get("news_article_count", pd.Series([0.0])).iloc[0]),
                    "has_news":          float(X_sent.get("has_news", pd.Series([0.0])).iloc[0]),
                    "x_score":           float(X_sent["x_score"].iloc[0]),
                    "x_post_count":      float(X_sent.get("x_post_count", pd.Series([0.0])).iloc[0]),
                    "has_x":             float(X_sent.get("has_x", pd.Series([0.0])).iloc[0]),
                    "combined_score":    float(X_sent["combined_score"].iloc[0]),
                },
                "fundamentals": {c: float(fund_probs[i]) for i, c in enumerate(CLASSES)},
            },
        }

    # ── Save / Load ───────────────────────────────────────────────────────────

    def _meta_path(self, interval: str) -> Path:
        p = MODELS_DIR / interval / _META_FILENAME
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    def save(self, interval: str = "1h") -> None:
        self.fund_model.save(interval)
        meta_path = self._meta_path(interval)
        with open(meta_path, "wb") as f:
            pickle.dump({
                "meta_model": self._meta_model,
                "feature_cols": self.meta_feature_cols_,
                "interval": self.interval,
            }, f)
        logger.info("Saved meta-learner → %s", meta_path)

    def load(self, interval: str = "1h") -> "EnsembleMetaLearner":
        self.fund_model.load(interval)
        meta_path = self._meta_path(interval)
        if not meta_path.exists():
            raise FileNotFoundError(f"No meta-learner at {meta_path}")
        with open(meta_path, "rb") as f:
            obj = pickle.load(f)
        self._meta_model = obj["meta_model"]
        self.interval = obj.get("interval", interval)
        self.meta_feature_cols_ = obj.get("feature_cols") or LEGACY_META_FEATURE_COLS
        logger.info("Loaded meta-learner from %s", meta_path)
        return self
