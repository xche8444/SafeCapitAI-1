"""
ensemble_model/strategy_evaluator.py

Financial performance evaluation for ensemble model predictions.

Strategy: signal-based long/short on each prediction window.
  - Predicted Positive (class 0) → long  (+1 × forward_return)
  - Predicted Negative (class 2) → short (-1 × forward_return)
  - Predicted Neutral  (class 1) → flat  (0, no trade)

Metrics computed:
  - Sharpe Ratio     (annualised)
  - Max Drawdown     (peak-to-trough on cumulative equity)
  - Win Rate         (% of trades with positive P&L)
  - Total Return     (cumulative strategy return)
  - vs Buy-and-Hold  (comparison benchmark)
"""
from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

# Annualisation factors per interval
# 1h  : ~252 trading days × 6.5 hours/day ≈ 1638 bars/year
# 1d  : 252 trading days/year
# 1wk : 52 weeks/year
_ANNUALISE = {
    "1h":  np.sqrt(252 * 6.5),
    "1d":  np.sqrt(252),
    "1wk": np.sqrt(52),
}

# CLASS_TO_IDX: 0=positive, 1=neutral, 2=negative  (from config.py)
_LONG  = 0
_FLAT  = 1
_SHORT = 2

_TRADING_DAYS_PER_YEAR = 252


def _cumulative_pnl(strategy_rets: np.ndarray) -> np.ndarray:
    """
    Arithmetic cumulative P&L (dollar value starting at 0).
    Uses cumsum, not cumprod, because these are CROSS-SECTIONAL pattern samples,
    not a sequential single-portfolio time series. Compounding (cumprod) would
    produce astronomical numbers by multiplying independent trade returns.
    """
    return np.cumsum(strategy_rets)


def _max_drawdown(pnl: np.ndarray) -> float:
    """
    Maximum peak-to-trough drawdown on the arithmetic P&L curve.
    Returns a negative value in return units (e.g. -0.15 = worst 15% retracement
    from peak, measured as fraction of peak P&L).
    Returns 0.0 if peak P&L is never positive (no baseline to draw down from).
    """
    peak = np.maximum.accumulate(pnl)
    # Avoid division by zero when peak ≤ 0
    safe_peak = np.where(peak > 0, peak, np.nan)
    dd = (pnl - peak) / safe_peak
    return float(np.nanmin(dd)) if np.any(peak > 0) else 0.0


def _sharpe(rets: np.ndarray, annualise: float) -> float:
    """Annualised Sharpe ratio. Returns nan if std==0."""
    std = rets.std()
    if std < 1e-12:
        return float("nan")
    return float(rets.mean() / std * annualise)


def run_backtest(
    predictions: np.ndarray,
    future_returns: np.ndarray,
    interval: str = "1d",
    label: str = "Ensemble",
) -> dict:
    """
    Simulate a pattern-level directional check and compute financial metrics.

    Parameters
    ----------
    predictions    : (N,) integer array of class predictions (0/1/2)
    future_returns : (N,) float array of raw forward returns
    interval       : one of "1h", "1d", "1wk"
    label          : name for logging

    Returns
    -------
    dict with keys: sharpe, max_drawdown, win_rate, total_return,
                    bh_return, bh_sharpe, n_trades, n_long, n_short
    """
    preds = np.asarray(predictions, dtype=int)
    frets = np.asarray(future_returns, dtype=float)
    ann   = _ANNUALISE.get(interval, np.sqrt(252))

    # Assign directional signals
    signals = np.where(preds == _LONG, 1.0,
              np.where(preds == _SHORT, -1.0, 0.0))

    # Strategy returns (only when signal != 0)
    strat_rets_all = signals * frets

    n_trades = int((signals != 0).sum())
    n_long   = int((signals > 0).sum())
    n_short  = int((signals < 0).sum())

    # Active-trade returns only (exclude flat periods from Sharpe)
    active_mask  = signals != 0
    active_rets  = strat_rets_all[active_mask]

    sharpe        = _sharpe(active_rets, ann) if n_trades > 0 else float("nan")
    pnl_curve     = _cumulative_pnl(strat_rets_all)
    max_dd        = _max_drawdown(pnl_curve)
    # Total return = arithmetic sum of all trade P&L (assumes $1 per trade)
    total_return  = float(active_rets.sum())   if n_trades > 0 else 0.0
    avg_per_trade = float(active_rets.mean())  if n_trades > 0 else float("nan")
    win_rate      = float((active_rets > 0).mean()) if n_trades > 0 else float("nan")

    # Buy-and-hold benchmark: average return across all samples (long only)
    bh_return = float(frets.mean())
    bh_sharpe = _sharpe(frets, ann)

    result = {
        "sharpe":          sharpe,
        "max_drawdown":    max_dd,
        "win_rate":        win_rate,
        "total_return":    total_return,
        "avg_per_trade":   avg_per_trade,
        "bh_return":       bh_return,
        "bh_sharpe":       bh_sharpe,
        "n_trades":        n_trades,
        "n_long":          n_long,
        "n_short":         n_short,
    }

    _log_backtest(result, interval, label, len(preds))
    return result


def run_portfolio_backtest(
    predictions: np.ndarray,
    future_returns: np.ndarray,
    reference_times,
    tickers=None,
    confidence=None,
    interval: str = "1d",
    cost_bps: float = 10.0,
    max_positions: int = 5,
    holding_bars: int | None = None,
    label: str = "Ensemble",
    output_dir: str | Path | None = None,
) -> dict:
    """
    Position-level portfolio evaluation.

    Rules:
      1. Walk through a complete time grid for the interval.
      2. Close positions whose holding window has ended.
      3. At each signal time, ignore tickers that are already held.
      4. Open up to max_positions total holdings, ranked by confidence.
      5. Realised trade P&L is booked at exit and divided by max_positions.
    """
    preds = np.asarray(predictions, dtype=int)
    frets = np.asarray(future_returns, dtype=float)
    ann   = _ANNUALISE.get(interval, np.sqrt(252))
    times = pd.to_datetime(reference_times)
    ticker_arr = np.asarray(tickers if tickers is not None else ["UNKNOWN"] * len(preds), dtype=object)
    conf_arr = np.asarray(confidence if confidence is not None else np.ones(len(preds)), dtype=float)

    horizon = int(holding_bars or {"1h": 5, "1d": 5, "1wk": 3}.get(interval, 5))
    freq = {"1h": "h", "1d": "D", "1wk": "7D"}.get(interval, "D")
    offset = {
        "1h": pd.Timedelta(hours=horizon),
        "1d": pd.Timedelta(days=horizon),
        "1wk": pd.Timedelta(weeks=horizon),
    }.get(interval, pd.Timedelta(days=horizon))

    signals = np.where(preds == _LONG, 1.0,
              np.where(preds == _SHORT, -1.0, 0.0))
    cost = float(cost_bps) / 10000.0

    df = pd.DataFrame({
        "reference_time": times,
        "ticker": ticker_arr,
        "signal": signals,
        "future_return": frets,
        "confidence": conf_arr,
    }).dropna(subset=["reference_time", "future_return"])
    df = df[df["signal"] != 0].copy()

    if df.empty:
        return {
            "portfolio_sharpe": float("nan"),
            "portfolio_total_return": 0.0,
            "portfolio_max_drawdown": 0.0,
            "portfolio_win_rate": float("nan"),
            "portfolio_avg_period_return": float("nan"),
            "portfolio_exposure": 0.0,
            "portfolio_turnover": 0.0,
            "portfolio_periods": 0,
            "n_trades": 0,
            "max_positions": max_positions,
            "holding_bars": horizon,
            "cost_bps": cost_bps,
        }

    df = df.sort_values(["reference_time", "confidence"], ascending=[True, False])
    df = df.drop_duplicates(["reference_time", "ticker"], keep="first")
    grouped = {ts: g for ts, g in df.groupby("reference_time", sort=True)}

    start = df["reference_time"].min()
    end = df["reference_time"].max() + offset
    timeline = pd.date_range(start=start, end=end, freq=freq)

    holdings: list[dict] = []
    trades: list[dict] = []
    periods: list[dict] = []

    for ts in timeline:
        realised = 0.0
        closed_now = []
        still_open = []
        for pos in holdings:
            if pos["exit_time"] <= ts:
                realised += pos["net_return"] / max_positions
                closed_now.append(pos)
            else:
                still_open.append(pos)
        holdings = still_open

        selected = []
        candidates = grouped.get(ts)
        if candidates is not None:
            held_tickers = {pos["ticker"] for pos in holdings}
            slots = max(0, max_positions - len(holdings))
            for _, row in candidates.iterrows():
                if slots <= 0:
                    break
                ticker = row["ticker"]
                if ticker in held_tickers:
                    continue
                direction = int(row["signal"])
                gross = float(direction * row["future_return"])
                net = gross - cost
                pos = {
                    "entry_time": ts,
                    "exit_time": ts + offset,
                    "ticker": ticker,
                    "direction": "long" if direction > 0 else "short",
                    "confidence": float(row["confidence"]),
                    "gross_return": gross,
                    "cost_bps": float(cost_bps),
                    "net_return": net,
                }
                holdings.append(pos)
                trades.append(pos.copy())
                selected.append(ticker)
                held_tickers.add(ticker)
                slots -= 1

        periods.append({
            "timestamp": ts,
            "selected_tickers": ",".join(map(str, selected)),
            "closed_tickers": ",".join(str(pos["ticker"]) for pos in closed_now),
            "n_positions": len(holdings),
            "portfolio_return": realised,
        })

    period_df = pd.DataFrame(periods)
    trade_df = pd.DataFrame(trades)

    period_rets = period_df["portfolio_return"].values.astype(float)
    pnl_curve = _cumulative_pnl(period_rets)
    sharpe = _sharpe(period_rets, ann)
    max_dd = _max_drawdown(pnl_curve)
    active_periods = period_df["portfolio_return"].values != 0

    result = {
        "portfolio_sharpe":            sharpe,
        "portfolio_total_return":      float(period_rets.sum()),
        "portfolio_max_drawdown":      max_dd,
        "portfolio_win_rate":          float((period_rets[active_periods] > 0).mean()) if active_periods.any() else float("nan"),
        "portfolio_avg_period_return": float(period_rets.mean()),
        "portfolio_exposure":          float((period_df["n_positions"] > 0).mean()),
        "portfolio_turnover":          float(len(trade_df) / len(period_df)) if len(period_df) else 0.0,
        "portfolio_periods":           int(len(period_df)),
        "n_trades":                    int(len(trade_df)),
        "max_positions":               int(max_positions),
        "holding_bars":                int(horizon),
        "cost_bps":                    float(cost_bps),
    }

    if output_dir is not None:
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        trade_df.to_csv(out / "portfolio_trades.csv", index=False)
        period_df.assign(equity_curve=pnl_curve).to_csv(out / "portfolio_periods.csv", index=False)

    _log_portfolio_backtest(result, interval, label, len(preds))
    return result


def _log_backtest(metrics: dict, interval: str, label: str, n_samples: int) -> None:
    sharpe  = f"{metrics['sharpe']:.3f}"  if np.isfinite(metrics["sharpe"])     else "  n/a"
    max_dd  = f"{metrics['max_drawdown']*100:.1f}%" if np.isfinite(metrics["max_drawdown"]) else " n/a"
    wr      = f"{metrics['win_rate']*100:.1f}%"     if np.isfinite(metrics["win_rate"])     else " n/a"
    tot     = f"{metrics['total_return']*100:.2f}%" if np.isfinite(metrics["total_return"]) else " n/a"
    avg_pt  = f"{metrics['avg_per_trade']*100:.4f}%" if np.isfinite(metrics["avg_per_trade"]) else " n/a"
    bh_ret  = f"{metrics['bh_return']*100:.4f}%"
    bh_sh   = f"{metrics['bh_sharpe']:.3f}" if np.isfinite(metrics["bh_sharpe"]) else "  n/a"

    lines = [
        f"\n{'='*60}",
        f"  Pattern-Level Directional Eval  [{interval}]  {label}  N={n_samples}",
        f"  NOTE: cross-sectional patterns — arithmetic P&L, not compounded",
        f"{'='*60}",
        f"  Sharpe Ratio      : {sharpe}  (annualised, active trades only)",
        f"  Max Drawdown      : {max_dd}  (worst peak-to-trough on P&L curve)",
        f"  Win Rate          : {wr}",
        f"  Total Return      : {tot}  (sum of all trade returns, $1/trade)",
        f"  Avg Return/Trade  : {avg_pt}",
        f"  --- Benchmark (avg long return per sample) ---",
        f"  B&H Avg Return    : {bh_ret}",
        f"  B&H Sharpe        : {bh_sh}",
        f"  --- Trade Stats ---",
        f"  Total Trades      : {metrics['n_trades']}  "
        f"(Long={metrics['n_long']}, Short={metrics['n_short']}, "
        f"Flat={n_samples - metrics['n_trades']})",
        f"{'='*60}",
    ]
    logger.info("\n".join(lines))


def _log_portfolio_backtest(metrics: dict, interval: str, label: str, n_samples: int) -> None:
    sharpe = f"{metrics['portfolio_sharpe']:.3f}" if np.isfinite(metrics["portfolio_sharpe"]) else "  n/a"
    wr     = f"{metrics['portfolio_win_rate']*100:.1f}%" if np.isfinite(metrics["portfolio_win_rate"]) else " n/a"
    tot    = f"{metrics['portfolio_total_return']*100:.2f}%"
    dd     = f"{metrics['portfolio_max_drawdown']*100:.1f}%"
    avg    = f"{metrics['portfolio_avg_period_return']*100:.4f}%"
    lines = [
        f"\n{'='*60}",
        f"  Portfolio-Level Backtest  [{interval}]  {label}  N={n_samples}",
        f"  NOTE: timestamp-aggregated equal-weight returns, cost={metrics['cost_bps']:.1f} bps",
        f"{'='*60}",
        f"  Sharpe Ratio      : {sharpe}  (all portfolio periods)",
        f"  Max Drawdown      : {dd}",
        f"  Win Rate          : {wr}",
        f"  Total Return      : {tot}  (arithmetic sum of period returns)",
        f"  Avg Period Return : {avg}",
        f"  Exposure          : {metrics['portfolio_exposure']*100:.1f}%",
        f"  Avg Active Signals: {metrics['portfolio_turnover']:.2f}",
        f"  Periods           : {metrics['portfolio_periods']}",
        f"{'='*60}",
    ]
    logger.info("\n".join(lines))


def factor_sharpes(
    X_ctx: pd.DataFrame,
    X_sent: pd.DataFrame,
    future_returns: np.ndarray,
    interval: str = "1d",
) -> dict[str, float]:
    """
    Quick per-factor directional Sharpe: convert factor score to long/short
    signal using median split, then compute annualised Sharpe.
    Useful for ranking raw factor quality before meta-learning.
    """
    ann = _ANNUALISE.get(interval, np.sqrt(252))
    frets = np.asarray(future_returns, dtype=float)
    results: dict[str, float] = {}

    factor_series: dict[str, np.ndarray] = {}
    if "ctx_prob_pos" in X_ctx.columns and "ctx_prob_neg" in X_ctx.columns:
        factor_series["context"] = (X_ctx["ctx_prob_pos"] - X_ctx["ctx_prob_neg"]).values
    if "news_score" in X_sent.columns:
        factor_series["news"] = X_sent["news_score"].values
    if "x_score" in X_sent.columns:
        factor_series["social"] = X_sent["x_score"].values
    if "combined_score" in X_sent.columns:
        factor_series["sentiment"] = X_sent["combined_score"].values

    for name, fvals in factor_series.items():
        median  = np.nanmedian(fvals)
        signals = np.where(fvals >= median, 1.0, -1.0)
        rets    = signals * frets
        sh      = _sharpe(rets, ann)
        results[name] = sh

    return results
