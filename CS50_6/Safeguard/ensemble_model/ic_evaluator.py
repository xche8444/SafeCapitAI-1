"""
ensemble_model/ic_evaluator.py

Information Coefficient (IC) analysis for multi-factor evaluation.

IC = Spearman rank correlation between a factor's score and actual future returns.
  - IC > 0.05 : factor has meaningful predictive ability
  - IC > 0.10 : strong factor
  - ICIR = mean(IC) / std(IC) > 0.5 : factor is stable across time

Factors evaluated:
  - context      : ctx_prob_pos - ctx_prob_neg  (technical pattern predictor)
  - news         : news_score
  - social       : x_score
  - sentiment    : combined_score (0.6×news + 0.4×social)
  - fundamentals : fund_prob_pos - fund_prob_neg  (requires trained ensemble)
  - ensemble     : prob_pos - prob_neg            (full meta-learner output)
"""
from __future__ import annotations

import logging
from typing import Optional

import numpy as np
import pandas as pd
from scipy import stats

logger = logging.getLogger(__name__)

# ── Rolling-window size for ICIR computation ──────────────────────────────────
_ICIR_WINDOW = 20   # number of periods per rolling IC window


def _spearman_ic(factor: np.ndarray, fwd_ret: np.ndarray) -> tuple[float, float]:
    """
    Compute Spearman rank IC between factor values and forward returns.
    Returns (ic, p_value). Returns (nan, nan) if fewer than 5 valid pairs.
    """
    mask = np.isfinite(factor) & np.isfinite(fwd_ret)
    if mask.sum() < 5:
        return float("nan"), float("nan")
    corr, pval = stats.spearmanr(factor[mask], fwd_ret[mask])
    return float(corr), float(pval)


def _rolling_icir(factor: np.ndarray, fwd_ret: np.ndarray, window: int = _ICIR_WINDOW) -> float:
    """
    Compute ICIR = mean(rolling_IC) / std(rolling_IC).
    Uses non-overlapping windows to reduce autocorrelation.
    Returns nan if fewer than 3 windows available.
    """
    n = len(factor)
    ics = []
    for start in range(0, n - window + 1, window):
        f_w = factor[start: start + window]
        r_w = fwd_ret[start: start + window]
        ic, _ = _spearman_ic(f_w, r_w)
        if np.isfinite(ic):
            ics.append(ic)
    if len(ics) < 3:
        return float("nan")
    ics_arr = np.array(ics)
    std = ics_arr.std()
    return float(ics_arr.mean() / std) if std > 1e-9 else float("nan")


def _extract_factors(
    X_ctx: pd.DataFrame,
    X_sent: pd.DataFrame,
    X_fund: pd.DataFrame,
    ensemble=None,   # EnsembleMetaLearner instance, optional
) -> dict[str, np.ndarray]:
    """
    Extract scalar factor value per sample for each factor.

    Factor definitions:
      context      : ctx_prob_pos - ctx_prob_neg
      news         : news_score  (0=bearish, 1=bullish)
      social       : x_score
      sentiment    : combined_score (pre-blended in X_sent)
      fundamentals : fund_prob_pos - fund_prob_neg  (from ensemble.fundamentals_model)
      ensemble     : prob_pos - prob_neg             (full meta-learner)
    """
    factors: dict[str, np.ndarray] = {}

    # --- Technical / context factor ---
    if "ctx_prob_pos" in X_ctx.columns and "ctx_prob_neg" in X_ctx.columns:
        factors["context"] = (
            X_ctx["ctx_prob_pos"].values - X_ctx["ctx_prob_neg"].values
        )

    # --- Sentiment factors ---
    if "news_score" in X_sent.columns:
        factors["news"] = X_sent["news_score"].values
    if "x_score" in X_sent.columns:
        factors["social"] = X_sent["x_score"].values
    if "combined_score" in X_sent.columns:
        factors["sentiment"] = X_sent["combined_score"].values

    # --- Fundamentals factor (needs trained model) ---
    if ensemble is not None and hasattr(ensemble, "fund_model"):
        try:
            fund_proba = ensemble.fund_model.predict_proba(X_fund)
            # fund_proba columns order: [pos, neu, neg] per FundamentalsModel convention
            factors["fundamentals"] = fund_proba[:, 0] - fund_proba[:, 2]
        except Exception as exc:
            logger.warning("Could not get fundamentals proba: %s", exc)

    # --- Ensemble (full meta-learner) ---
    if ensemble is not None:
        try:
            ens_proba = ensemble.predict_proba(X_ctx, X_sent, X_fund)
            # predict_proba returns (N, 3): [P(positive), P(neutral), P(negative)]
            factors["ensemble"] = ens_proba[:, 0] - ens_proba[:, 2]
        except Exception as exc:
            logger.warning("Could not get ensemble proba: %s", exc)

    return factors


def run_ic_analysis(
    X_ctx: pd.DataFrame,
    X_sent: pd.DataFrame,
    X_fund: pd.DataFrame,
    future_returns: pd.Series,
    ensemble=None,
    interval: str = "unknown",
    include_factors: "list[str] | None" = None,
) -> pd.DataFrame:
    """
    Compute IC, p-value, and ICIR for each factor.

    Parameters
    ----------
    X_ctx, X_sent, X_fund : feature DataFrames (test set)
    future_returns        : raw forward returns Series, aligned with X rows
    ensemble              : trained EnsembleMetaLearner (optional; enables
                            fundamentals and ensemble factor analysis)
    interval              : label for logging (e.g. "1h")

    Returns
    -------
    DataFrame with columns [factor, IC, p_value, ICIR, significant]
    sorted by |IC| descending.
    """
    fwd = future_returns.values.astype(float)
    factors = _extract_factors(X_ctx, X_sent, X_fund, ensemble)
    if include_factors is not None:
        allowed = set(include_factors)
        factors = {name: values for name, values in factors.items() if name in allowed}

    rows = []
    for name, fvals in factors.items():
        ic, pval = _spearman_ic(fvals, fwd)
        icir     = _rolling_icir(fvals, fwd)
        rows.append({
            "factor":      name,
            "IC":          round(ic,   4) if np.isfinite(ic)   else float("nan"),
            "p_value":     round(pval, 4) if np.isfinite(pval) else float("nan"),
            "ICIR":        round(icir, 3) if np.isfinite(icir) else float("nan"),
            "significant": bool(np.isfinite(ic) and abs(ic) > 0.05 and pval < 0.05),
        })

    result = (
        pd.DataFrame(rows)
        .sort_values("IC", key=lambda s: s.abs(), ascending=False)
        .reset_index(drop=True)
    )

    _log_ic_table(result, interval, n_samples=len(fwd))
    return result


def _log_ic_table(df: pd.DataFrame, interval: str, n_samples: int) -> None:
    header = f"{'Factor':<16} {'IC':>7} {'p-val':>7} {'ICIR':>7} {'Sig?':>6}"
    sep    = "-" * len(header)
    lines  = [
        f"\n{'='*60}",
        f"  IC Analysis  [{interval}]  N={n_samples}",
        f"{'='*60}",
        f"  {header}",
        f"  {sep}",
    ]
    for _, row in df.iterrows():
        ic_str   = f"{row['IC']:>7.4f}"   if pd.notna(row["IC"])   else "    n/a"
        pval_str = f"{row['p_value']:>7.4f}" if pd.notna(row["p_value"]) else "    n/a"
        icir_str = f"{row['ICIR']:>7.3f}"  if pd.notna(row["ICIR"])  else "    n/a"
        sig      = "  YES" if row["significant"] else "   no"
        lines.append(f"  {row['factor']:<16} {ic_str} {pval_str} {icir_str} {sig}")
    lines.append(f"  {sep}")
    lines.append(
        "  IC>0.05 + p<0.05 = significant predictive ability.\n"
        "  ICIR>0.5 = stable factor across time windows.\n"
        f"{'='*60}"
    )
    logger.info("\n".join(lines))
