"""
ensemble_model/inspect_model.py

Standalone diagnostic script — loads a trained ensemble and prints:
  1. Meta-learner feature importance  (LightGBM gain / split)
  2. FundamentalsModel feature importance
  3. IC analysis per factor           (Spearman rank correlation vs returns)
  4. Permutation importance           (model-agnostic, shows real impact)
  5. Factor Sharpe                    (directional Sharpe per factor)
  6. Label & feature distribution summary

Usage (from Safeguard/ directory):
  python -m ensemble_model.inspect_model --interval 1h
  python -m ensemble_model.inspect_model --interval 1d --top 15

Requires:
  - Trained models in models/ensemble/{interval}/
  - Parquet data in data/ensemble/*_{interval}.parquet
    (run export_dataset first, then train)
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("inspect_model")

DATA_DIR = Path(__file__).parent.parent / "data" / "ensemble"


# ── Data loader ───────────────────────────────────────────────────────────────

def _load_parquet(interval: str):
    files = {
        "X_ctx":  DATA_DIR / f"X_ctx_{interval}.parquet",
        "X_sent": DATA_DIR / f"X_sent_{interval}.parquet",
        "X_fund": DATA_DIR / f"X_fund_{interval}.parquet",
        "y":      DATA_DIR / f"y_{interval}.parquet",
    }
    missing = [str(p) for p in files.values() if not p.exists()]
    if missing:
        logger.error("Missing parquet files:\n  %s", "\n  ".join(missing))
        logger.error("Run first:  python -m ensemble_model.export_dataset --interval %s", interval)
        sys.exit(1)

    X_ctx  = pd.read_parquet(files["X_ctx"])
    X_sent = pd.read_parquet(files["X_sent"])
    X_fund = pd.read_parquet(files["X_fund"])
    y      = pd.read_parquet(files["y"])["label"]

    fret_path = DATA_DIR / f"future_returns_{interval}.parquet"
    future_returns = (
        pd.read_parquet(fret_path).iloc[:, 0]
        if fret_path.exists() else None
    )
    if future_returns is None:
        logger.warning("future_returns parquet not found — IC / Sharpe analysis will be skipped")

    logger.info("Loaded: %d samples  [interval=%s]", len(y), interval)
    logger.info("Label dist: %s", y.value_counts().sort_index().to_dict())
    return X_ctx, X_sent, X_fund, y, future_returns


# ── Section 1: Meta-learner feature importance ────────────────────────────────

def _meta_feature_importance(ensemble, top: int) -> None:
    meta = ensemble._meta_model
    from ensemble_model.meta_learner import META_FEATURE_COLS

    print(f"\n{'='*65}")
    print(f"  1. Meta-learner feature importance  ({type(meta).__name__})")
    print(f"{'='*65}")

    try:
        # LightGBM / XGBoost: feature_importances_ contains gain-based scores
        importances = meta.feature_importances_
        imp_df = (
            pd.DataFrame({"feature": META_FEATURE_COLS, "importance": importances})
            .sort_values("importance", ascending=False)
            .head(top)
        )
        total = imp_df["importance"].sum()
        imp_df["share_%"] = (imp_df["importance"] / total * 100).round(1)

        # Group by factor type
        group_map = {
            "ctx_prob_neg": "context", "ctx_prob_neu": "context", "ctx_prob_pos": "context",
            "news_score":   "sentiment", "news_diff":  "sentiment",
            "x_score":      "sentiment", "x_diff":     "sentiment",
            "combined_score": "sentiment",
            "fund_prob_pos": "fundamentals", "fund_prob_neu": "fundamentals",
            "fund_prob_neg": "fundamentals",
        }
        imp_df["group"] = imp_df["feature"].map(group_map).fillna("other")

        print(f"\n  {'Feature':<20} {'Importance':>12}  {'Share%':>8}  Group")
        print(f"  {'-'*55}")
        for _, row in imp_df.iterrows():
            print(f"  {row['feature']:<20} {row['importance']:>12.1f}  {row['share_%']:>7.1f}%  {row['group']}")

        # Group summary
        group_summary = (
            imp_df.groupby("group")["share_%"].sum()
            .sort_values(ascending=False)
        )
        print(f"\n  Group totals:")
        for grp, share in group_summary.items():
            bar = "█" * int(share / 2)
            print(f"    {grp:<15} {share:>5.1f}%  {bar}")

    except AttributeError:
        # Logistic Regression: use coefficient norms
        coef = np.abs(meta.coef_).mean(axis=0)
        imp_df = (
            pd.DataFrame({"feature": META_FEATURE_COLS, "importance": coef})
            .sort_values("importance", ascending=False)
            .head(top)
        )
        print(f"\n  {'Feature':<20} {'|coef|':>10}")
        for _, row in imp_df.iterrows():
            print(f"  {row['feature']:<20} {row['importance']:>10.4f}")


# ── Section 2: FundamentalsModel feature importance ───────────────────────────

def _fund_feature_importance(ensemble, top: int) -> None:
    fund_clf = ensemble.fund_model._model
    feat_cols = ensemble.fund_model.feature_cols_

    print(f"\n{'='*65}")
    print(f"  2. FundamentalsModel feature importance  ({type(fund_clf).__name__})")
    print(f"{'='*65}")

    try:
        importances = fund_clf.feature_importances_
        imp_df = (
            pd.DataFrame({"feature": feat_cols, "importance": importances})
            .sort_values("importance", ascending=False)
            .head(top)
        )
        total = imp_df["importance"].sum()
        imp_df["share_%"] = (imp_df["importance"] / total * 100).round(1)

        print(f"\n  {'Feature':<25} {'Importance':>12}  {'Share%':>8}")
        print(f"  {'-'*50}")
        for _, row in imp_df.iterrows():
            print(f"  {row['feature']:<25} {row['importance']:>12.1f}  {row['share_%']:>7.1f}%")

    except AttributeError:
        print("  (LogisticRegression — no feature_importances_; showing |coef| means)")
        coef = np.abs(fund_clf.coef_).mean(axis=0)
        for name, c in sorted(zip(feat_cols, coef), key=lambda x: -x[1])[:top]:
            print(f"  {name:<25} {c:.4f}")


# ── Section 3: IC analysis ────────────────────────────────────────────────────

def _ic_analysis(X_ctx, X_sent, X_fund, future_returns, ensemble) -> None:
    if future_returns is None:
        print(f"\n{'='*65}")
        print("  3. IC Analysis — SKIPPED (no future_returns parquet)")
        print(f"{'='*65}")
        return

    from ensemble_model.ic_evaluator import run_ic_analysis
    print(f"\n{'='*65}")
    print("  3. IC Analysis  (already printed above during run_ic_analysis)")
    print(f"{'='*65}")
    ic_df = run_ic_analysis(X_ctx, X_sent, X_fund, future_returns, ensemble=ensemble)
    print(ic_df.to_string(index=False))


# ── Section 4: Permutation importance ────────────────────────────────────────

def _permutation_importance(ensemble, X_ctx, X_sent, X_fund, y, n_repeats: int = 5) -> None:
    from sklearn.inspection import permutation_importance
    from sklearn.metrics import f1_score
    from ensemble_model.meta_learner import META_FEATURE_COLS

    print(f"\n{'='*65}")
    print("  4. Permutation Importance  (test-set macro-F1 drop when feature shuffled)")
    print(f"{'='*65}")

    # Build the full meta-feature matrix directly
    fund_proba = ensemble.fund_model.predict_proba(X_fund)
    fund_df    = pd.DataFrame(fund_proba, columns=["fund_prob_pos", "fund_prob_neu", "fund_prob_neg"])
    meta_X = pd.concat(
        [X_ctx.reset_index(drop=True), X_sent.reset_index(drop=True), fund_df],
        axis=1,
    ).reindex(columns=META_FEATURE_COLS, fill_value=0.0)

    # Custom scorer: macro-F1
    def _scorer(estimator, X, y_true):
        return f1_score(y_true, estimator.predict(X), average="macro", zero_division=0)

    result = permutation_importance(
        ensemble._meta_model, meta_X, y,
        scoring=_scorer,
        n_repeats=n_repeats,
        random_state=42,
    )

    imp_df = (
        pd.DataFrame({
            "feature":  META_FEATURE_COLS,
            "mean_drop": result.importances_mean,
            "std_drop":  result.importances_std,
        })
        .sort_values("mean_drop", ascending=False)
    )

    print(f"\n  {'Feature':<20} {'F1 drop (mean)':>15}  {'±std':>8}")
    print(f"  {'-'*50}")
    for _, row in imp_df.iterrows():
        direction = "↓" if row["mean_drop"] > 0.005 else "~"
        print(f"  {row['feature']:<20} {row['mean_drop']:>+15.4f}  ±{row['std_drop']:.4f}  {direction}")


# ── Section 5: Factor Sharpe ──────────────────────────────────────────────────

def _factor_sharpe(X_ctx, X_sent, future_returns, interval) -> None:
    if future_returns is None:
        print(f"\n{'='*65}")
        print("  5. Factor Sharpe — SKIPPED (no future_returns parquet)")
        print(f"{'='*65}")
        return

    from ensemble_model.strategy_evaluator import factor_sharpes

    print(f"\n{'='*65}")
    print(f"  5. Per-factor Directional Sharpe  [{interval}]")
    print(f"{'='*65}")
    sharpes = factor_sharpes(X_ctx, X_sent, future_returns.values, interval=interval)

    print(f"\n  {'Factor':<16} {'Sharpe':>8}")
    print(f"  {'-'*28}")
    for name, sh in sorted(sharpes.items(), key=lambda x: -abs(x[1]) if np.isfinite(x[1]) else 0):
        sh_str = f"{sh:>8.3f}" if np.isfinite(sh) else "     n/a"
        print(f"  {name:<16} {sh_str}")


# ── Section 6: Feature distributions ─────────────────────────────────────────

def _feature_distributions(X_ctx, X_sent, X_fund) -> None:
    print(f"\n{'='*65}")
    print("  6. Feature distribution summary  (mean ± std  |  % at default 0.5)")
    print(f"{'='*65}")

    for name, df in [("Context", X_ctx), ("Sentiment", X_sent), ("Fundamentals", X_fund)]:
        print(f"\n  [{name}]")
        print(f"  {'Feature':<26} {'mean':>7}  {'std':>7}  {'min':>7}  {'max':>7}  {'@0.5%':>7}")
        print(f"  {'-'*65}")
        for col in df.columns:
            s = df[col]
            at_default = (s == 0.5).mean() * 100
            print(f"  {col:<26} {s.mean():>7.3f}  {s.std():>7.3f}  {s.min():>7.3f}  {s.max():>7.3f}  {at_default:>6.1f}%")


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Inspect trained ensemble model")
    parser.add_argument("--interval",   default="1h",  choices=["1h", "1d", "1wk"])
    parser.add_argument("--top",        type=int, default=11,
                        help="Number of top features to show in importance tables")
    parser.add_argument("--no-permutation", action="store_true",
                        help="Skip permutation importance (slow on large datasets)")
    args = parser.parse_args()

    # ── Load data ─────────────────────────────────────────────────────────────
    X_ctx, X_sent, X_fund, y, future_returns = _load_parquet(args.interval)

    # ── Load model ───────────────────────────────────────────────────────────
    from ensemble_model.meta_learner import EnsembleMetaLearner
    try:
        ensemble = EnsembleMetaLearner().load(interval=args.interval)
        logger.info("Model loaded: %s  |  fund model: %s",
                    type(ensemble._meta_model).__name__,
                    type(ensemble.fund_model._model).__name__)
    except FileNotFoundError as e:
        logger.error("Model not found: %s", e)
        logger.error("Run first:  python -m ensemble_model.train --interval %s --from-export",
                     args.interval)
        sys.exit(1)

    print(f"\n{'#'*65}")
    print(f"  Ensemble Model Inspection  [{args.interval}]  N={len(y)}")
    print(f"{'#'*65}")
    print(f"  Label dist: {y.value_counts().sort_index().to_dict()}")

    _meta_feature_importance(ensemble, top=args.top)
    _fund_feature_importance(ensemble, top=args.top)
    _ic_analysis(X_ctx, X_sent, X_fund, future_returns, ensemble)

    if not args.no_permutation:
        _permutation_importance(ensemble, X_ctx, X_sent, X_fund, y)
    else:
        print("\n  [Permutation importance skipped via --no-permutation]")

    _factor_sharpe(X_ctx, X_sent, future_returns, args.interval)
    _feature_distributions(X_ctx, X_sent, X_fund)

    print(f"\n{'#'*65}")
    print("  Done.")
    print(f"{'#'*65}\n")


if __name__ == "__main__":
    main()
