"""
ensemble_model/train.py

Simplified training pipeline for the Safeguard stacking ensemble.

Usage (from Safeguard/ directory):
    python -m ensemble_model.train --interval 1h
    python -m ensemble_model.train --interval 1d --test-size 0.15
    python -m ensemble_model.train --interval 1wk --min-score 0.55

Steps
-----
1. Build dataset from DB using pre-trained context_predictor (fast — no retraining)
2. Chronological 80/20 train/test split
3. OOF-train FundamentalsModel + train Meta-Learner (11 features, very fast)
4. Evaluate on hold-out set, save models to models/ensemble/{interval}/
"""
from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import classification_report, f1_score

sys.path.insert(0, str(Path(__file__).parent.parent))

from ensemble_model.config import CLASSES, IDX_TO_CLASS, MIN_TRAIN_SAMPLES
from ensemble_model.dataset_builder import build_training_dataset
from ensemble_model.meta_learner import EnsembleMetaLearner

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("ensemble_model.train")

INTERVAL_IC_FACTORS = {
    "1h":  ["ensemble", "context", "news"],
    "1d":  ["ensemble", "context", "news", "social", "sentiment"],
    "1wk": ["ensemble", "context", "news", "social", "sentiment", "fundamentals"],
}


# ── Helpers ───────────────────────────────────────────────────────────────────

def _time_split(X_ctx, X_sent, X_fund, y, ref_times: pd.Series, test_size: float,
                future_returns: pd.Series = None, meta: pd.DataFrame = None):
    """
    Globally chronological split — sorts all rows by ref_times before cutting.
    This prevents cross-ticker leakage that would occur when rows are ordered
    ticker-by-ticker (alphabetical) instead of by global wall-clock time.
    """
    order = ref_times.argsort().values        # ascending time index
    n     = len(y)
    cut   = int(n * (1.0 - test_size))

    tr_idx = order[:cut]
    te_idx = order[cut:]

    def sel(df, idx):
        return df.iloc[idx].reset_index(drop=True) if not df.empty else df

    fr_tr = future_returns.iloc[tr_idx].reset_index(drop=True) if future_returns is not None else None
    fr_te = future_returns.iloc[te_idx].reset_index(drop=True) if future_returns is not None else None
    rt_tr = ref_times.iloc[tr_idx].reset_index(drop=True)
    rt_te = ref_times.iloc[te_idx].reset_index(drop=True)
    meta_tr = meta.iloc[tr_idx].reset_index(drop=True) if meta is not None and not meta.empty else None
    meta_te = meta.iloc[te_idx].reset_index(drop=True) if meta is not None and not meta.empty else None
    return (
        sel(X_ctx,  tr_idx), sel(X_ctx,  te_idx),
        sel(X_sent, tr_idx), sel(X_sent, te_idx),
        sel(X_fund, tr_idx), sel(X_fund, te_idx),
        y.iloc[tr_idx].reset_index(drop=True),
        y.iloc[te_idx].reset_index(drop=True),
        rt_tr, rt_te,
        meta_tr, meta_te,
        fr_tr, fr_te,
    )


def _evaluate(ensemble: EnsembleMetaLearner, X_ctx, X_sent, X_fund, y_test):
    probs  = ensemble.predict_proba(X_ctx, X_sent, X_fund)
    preds  = probs.argmax(axis=1)
    test_f1 = f1_score(y_test, preds, average="macro", zero_division=0)
    logger.info("Hold-out macro-F1: %.3f", test_f1)
    logger.info("\n%s", classification_report(y_test, preds,
                                              target_names=CLASSES, zero_division=0))
    logger.info("--- Confidence calibration ---")
    for idx, name in IDX_TO_CLASS.items():
        mask = np.array(y_test) == idx
        if mask.sum() > 0:
            avg_conf = float(probs[mask, idx].mean())
            logger.info("  %s: avg prob when true = %.3f  (N=%d)",
                        name, avg_conf, mask.sum())
    return test_f1


def _save_performance(ensemble, interval, test_f1, Xc_te, Xs_te, Xf_te, y_te, rt_te, meta_te, fr_te):
    """Compute backtest + IC on the test set and write performance.json."""
    import json
    from ensemble_model.config import MODELS_DIR
    from ensemble_model.strategy_evaluator import run_portfolio_backtest
    from ensemble_model.ic_evaluator import run_ic_analysis

    perf: dict = {
        "interval":       interval,
        "n_test_samples": int(len(y_te)),
        "holdout_f1":     round(float(test_f1), 4) if test_f1 is not None else None,
    }

    # ── Backtest ──────────────────────────────────────────────────────────
    if fr_te is not None and len(fr_te) > 0:
        probs = ensemble.predict_proba(Xc_te, Xs_te, Xf_te)
        preds = probs.argmax(axis=1)
        confidence = np.abs(probs[:, 0] - probs[:, 2])
        pbt = run_portfolio_backtest(
            preds,
            fr_te.values,
            rt_te,
            tickers=meta_te["ticker"] if meta_te is not None and "ticker" in meta_te.columns else None,
            confidence=confidence,
            interval=interval,
            cost_bps=10.0,
            max_positions=5,
            output_dir=MODELS_DIR / interval,
        )
        perf.update({
            "portfolio_eval": {
                "sharpe":            round(float(pbt["portfolio_sharpe"]), 3) if np.isfinite(pbt["portfolio_sharpe"]) else None,
                "win_rate":          round(float(pbt["portfolio_win_rate"]), 4) if np.isfinite(pbt["portfolio_win_rate"]) else None,
                "total_return":      round(float(pbt["portfolio_total_return"]), 6),
                "max_drawdown":      round(float(pbt["portfolio_max_drawdown"]), 6),
                "avg_period_return": round(float(pbt["portfolio_avg_period_return"]), 6) if np.isfinite(pbt["portfolio_avg_period_return"]) else None,
                "exposure":          round(float(pbt["portfolio_exposure"]), 4),
                "turnover":          round(float(pbt["portfolio_turnover"]), 4),
                "periods":           int(pbt["portfolio_periods"]),
                "n_trades":          int(pbt["n_trades"]),
                "max_positions":     int(pbt["max_positions"]),
                "holding_bars":      int(pbt["holding_bars"]),
                "cost_bps":          round(float(pbt["cost_bps"]), 2),
            },
        })
        # Backward-compatible aliases for existing UI consumers. These now point
        # to the position-level portfolio evaluation, not active-trade diagnostics.
        perf.update({
            "sharpe":           perf["portfolio_eval"]["sharpe"],
            "win_rate":         perf["portfolio_eval"]["win_rate"],
            "avg_return_trade": perf["portfolio_eval"]["avg_period_return"],
            "bh_avg_return":    0.0,
            "n_trades":         perf["portfolio_eval"]["n_trades"],
            "n_long":           0,
            "n_short":          0,
        })

        # ── IC analysis ──────────────────────────────────────────────────
        include_factors = INTERVAL_IC_FACTORS.get(interval)
        ic_df = run_ic_analysis(
            Xc_te,
            Xs_te,
            Xf_te,
            fr_te,
            ensemble=ensemble,
            interval=interval,
            include_factors=include_factors,
        )
        factor_ic:   dict = {}
        factor_icir: dict = {}
        factor_sig:  dict = {}
        for _, row in ic_df.iterrows():
            name = row["factor"]
            factor_ic[name]   = round(float(row["IC"]),   4) if pd.notna(row["IC"])   else None
            factor_icir[name] = round(float(row["ICIR"]), 3) if pd.notna(row["ICIR"]) else None
            factor_sig[name]  = bool(row["significant"])
        perf["factor_order"] = include_factors or list(factor_ic.keys())
        perf["factor_ic"]          = factor_ic
        perf["factor_icir"]        = factor_icir
        perf["factor_significant"] = factor_sig
    else:
        logger.warning("No future_returns for test set — backtest/IC skipped in performance.json")

    out_path = MODELS_DIR / interval / "performance.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w") as f:
        json.dump(perf, f, indent=2)
    logger.info("performance.json saved → %s", out_path)


def _load_parquet(interval: str):
    data_dir = Path(__file__).parent.parent / "data" / "ensemble"

    def resolve(stem: str) -> Path | None:
        # Prefer pickle fallback in environments without pyarrow/fastparquet.
        # Existing parquet files may still be present from older exports.
        for suffix in (".pkl", ".parquet"):
            path = data_dir / f"{stem}_{interval}{suffix}"
            if path.exists():
                return path
        return None

    def read(path: Path) -> pd.DataFrame:
        if path.suffix == ".parquet":
            return pd.read_parquet(path)
        if path.suffix == ".pkl":
            return pd.read_pickle(path)
        raise ValueError(f"Unsupported dataset file: {path}")

    required = {
        "X_ctx":  resolve("X_ctx"),
        "X_sent": resolve("X_sent"),
        "X_fund": resolve("X_fund"),
        "y":      resolve("y"),
    }
    missing = [name for name, path in required.items() if path is None]
    if missing:
        logger.error(
            "Exported dataset files not found for: %s\n"
            "Run first: python -m ensemble_model.export_dataset --interval %s",
            ", ".join(missing), interval,
        )
        sys.exit(1)

    X_ctx  = read(required["X_ctx"])
    X_sent = read(required["X_sent"])
    X_fund = read(required["X_fund"])
    y      = read(required["y"])["label"]

    rt_path = resolve("ref_times")
    if rt_path is not None:
        ref_times = read(rt_path).iloc[:, 0]
    else:
        logger.warning("ref_times export not found; using positional order for split")
        ref_times = pd.Series(range(len(y)), name="reference_time")

    fr_path = resolve("future_returns")
    if fr_path is not None:
        future_returns = read(fr_path).iloc[:, 0]
    else:
        logger.warning("future_returns export not found; backtest/IC will be skipped")
        future_returns = None

    meta_path = resolve("meta")
    if meta_path is not None:
        meta = read(meta_path)
    else:
        logger.warning("meta export not found; portfolio backtest will use UNKNOWN tickers")
        meta = pd.DataFrame({
            "ticker": ["UNKNOWN"] * len(y),
            "reference_time": ref_times,
        })

    logger.info("Loaded exported dataset: %d samples", len(y))
    return X_ctx, X_sent, X_fund, y, ref_times, future_returns, meta

# ── Main ──────────────────────────────────────────────────────────────────────

def main(
    interval: str = "1h",
    test_size: float = 0.2,
    min_score: float = 0.0,
    from_export: bool = False,
):
    t0 = time.time()

    # ── STEP 1: Dataset ───────────────────────────────────────────────────────
    logger.info("=" * 60)
    logger.info("STEP 1/4  %s  [interval=%s]",
                "Loading parquet" if from_export else "Building dataset", interval)
    logger.info("=" * 60)

    if from_export:
        X_ctx, X_sent, X_fund, y, ref_times, future_returns, meta = _load_parquet(interval)
    else:
        X_ctx, X_sent, X_fund, y, ref_times, future_returns, meta = build_training_dataset(
            interval=interval, min_score=min_score
        )

    if len(y) == 0:
        logger.error("No training data.  Run the scheduler first to populate detected_patterns.")
        sys.exit(1)

    if len(y) < MIN_TRAIN_SAMPLES:
        logger.warning("Only %d samples — reliability may be low.", len(y))

    logger.info("Dataset: %d samples  (%.1fs)", len(y), time.time() - t0)
    logger.info("Label dist: %s", y.value_counts().sort_index().to_dict())

    # ── STEP 2: Train / test split ────────────────────────────────────────────
    logger.info("=" * 60)
    logger.info("STEP 2/4  Chronological split  [test=%.0f%%]", test_size * 100)
    logger.info("=" * 60)
    t2 = time.time()

    (
        Xc_tr, Xc_te,
        Xs_tr, Xs_te,
        Xf_tr, Xf_te,
        y_tr,  y_te,
        rt_tr, rt_te,
        meta_tr, meta_te,
        fr_tr, fr_te,
    ) = _time_split(X_ctx, X_sent, X_fund, y, ref_times, test_size, future_returns, meta)

    logger.info("Train: %d  |  Test: %d  (%.2fs)", len(y_tr), len(y_te), time.time() - t2)
    logger.info("Train dist: %s", y_tr.value_counts().sort_index().to_dict())
    logger.info("Test  dist: %s", y_te.value_counts().sort_index().to_dict())

    # ── STEP 3: Train ensemble ────────────────────────────────────────────────
    logger.info("=" * 60)
    logger.info("STEP 3/4  FundamentalsModel OOF + Meta-Learner")
    logger.info("=" * 60)
    logger.info("(5-fold OOF on %d training samples, then meta-learner fit)", len(y_tr))

    t3 = time.time()
    ensemble = EnsembleMetaLearner(interval=interval)
    ensemble.fit(Xc_tr, Xs_tr, Xf_tr, y_tr)
    logger.info("STEP 3 done in %.1fs", time.time() - t3)

    # ── STEP 4: Evaluate + save ───────────────────────────────────────────────
    logger.info("=" * 60)
    logger.info("STEP 4/4  Evaluation & save")
    logger.info("=" * 60)

    test_f1 = None
    if len(y_te) >= 3:
        test_f1 = _evaluate(ensemble, Xc_te, Xs_te, Xf_te, y_te)
    else:
        logger.warning("Test set too small (%d) — skipping evaluation.", len(y_te))

    ensemble.save(interval=interval)

    # ── Save performance.json (read by /api/ensemble/performance) ─────────
    _save_performance(ensemble, interval, test_f1,
                      Xc_te, Xs_te, Xf_te, y_te, rt_te, meta_te, fr_te)

    logger.info("=== Done in %.1fs.  Models saved to models/ensemble/%s/ ===",
                time.time() - t0, interval)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Train Safeguard ensemble model")
    parser.add_argument("--interval",    default="1h", choices=["1h", "1d", "1wk"])
    parser.add_argument("--test-size",   type=float, default=0.2)
    parser.add_argument("--min-score",   type=float, default=0.0,
                        help="Minimum pattern score (e.g. 0.55 for high-quality only)")
    parser.add_argument("--from-export", action="store_true",
                        help="Load from data/ensemble/*.parquet instead of querying DB")
    args = parser.parse_args()
    main(interval=args.interval, test_size=args.test_size,
         min_score=args.min_score, from_export=args.from_export)
