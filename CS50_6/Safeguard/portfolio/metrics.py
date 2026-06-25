"""Portfolio-level performance metrics.

All metrics operate on a BacktestResult's equity_curve / daily_returns
and produce dimensionless ratios — no dollar amounts anywhere.

Why not extend strategy_evaluator.py? It's pattern-level (signal → trade).
This module is portfolio-level (weights → equity curve). Different inputs,
different math. They're complementary, not replacements.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Optional

import numpy as np
import pandas as pd

from .backtest_engine import BacktestResult

_TRADING_DAYS = 252
_SQRT_TRADING_DAYS = float(np.sqrt(_TRADING_DAYS))


@dataclass
class PortfolioMetrics:
    """Bundle of portfolio-level performance numbers, all as ratios/percentages."""
    # Returns
    total_return: float = 0.0           # cumulative, e.g. 0.285 = +28.5%
    annualized_return: float = 0.0      # geometric annualized
    # Risk
    volatility_annualized: float = 0.0  # annualized stdev of daily returns
    downside_vol_annualized: float = 0.0
    max_drawdown: float = 0.0           # negative number, e.g. -0.098 = -9.8%
    max_drawdown_duration_days: int = 0
    # Risk-adjusted
    sharpe_ratio: float = 0.0
    sortino_ratio: float = 0.0
    calmar_ratio: float = 0.0           # ann_return / |max_dd|
    # Activity / breadth
    n_trades: int = 0
    n_rebalances: int = 0
    avg_holdings: float = 0.0           # average number of positions over time
    turnover_per_year: float = 0.0      # gross weight changes per year
    # Outcome breakdown
    pct_days_positive: float = 0.0      # fraction of days with positive return
    # Benchmark comparison (filled when benchmark_returns provided)
    benchmark_total_return: Optional[float] = None
    benchmark_sharpe: Optional[float] = None
    excess_return: Optional[float] = None
    information_ratio: Optional[float] = None
    tracking_error: Optional[float] = None

    def as_dict(self) -> dict:
        return asdict(self)


def _max_drawdown_with_duration(equity: pd.Series) -> tuple[float, int]:
    """True peak-to-trough drawdown on equity curve, plus longest drawdown duration in periods."""
    if equity.empty:
        return 0.0, 0
    peaks = equity.cummax()
    dd = (equity - peaks) / peaks
    max_dd = float(dd.min()) if len(dd) else 0.0
    # Longest run of below-peak periods
    in_dd = dd < 0
    if not in_dd.any():
        return max_dd, 0
    longest = cur = 0
    for v in in_dd:
        if v:
            cur += 1
            longest = max(longest, cur)
        else:
            cur = 0
    return max_dd, int(longest)


def _sharpe(daily_returns: pd.Series, risk_free_daily: float = 0.0) -> float:
    if len(daily_returns) < 2:
        return 0.0
    excess = daily_returns - risk_free_daily
    sd = float(excess.std(ddof=1))
    if sd < 1e-12:
        return 0.0
    return float(excess.mean() / sd) * _SQRT_TRADING_DAYS


def _sortino(daily_returns: pd.Series, risk_free_daily: float = 0.0) -> float:
    if len(daily_returns) < 2:
        return 0.0
    excess = daily_returns - risk_free_daily
    downside = excess[excess < 0]
    if downside.empty:
        return 0.0
    sd = float(downside.std(ddof=1))
    if sd < 1e-12:
        return 0.0
    return float(excess.mean() / sd) * _SQRT_TRADING_DAYS


def _turnover(holdings: pd.DataFrame) -> float:
    """Sum of absolute weight changes between consecutive periods."""
    if holdings.empty or len(holdings) < 2:
        return 0.0
    diff = holdings.diff().abs().sum(axis=1)
    return float(diff.sum())


def evaluate_portfolio(
    result: BacktestResult,
    benchmark_returns: Optional[pd.Series] = None,
) -> PortfolioMetrics:
    """Compute the full metric bundle from a BacktestResult.

    Parameters
    ----------
    result            : the BacktestResult to evaluate
    benchmark_returns : optional series of daily returns (same index as
                        result.daily_returns) for comparison metrics.
                        Typically a buy-and-hold equal-weight basket.
    """
    m = PortfolioMetrics()

    rets = result.daily_returns.dropna()
    eq = result.equity_curve.dropna()
    if rets.empty or eq.empty:
        return m

    # Returns
    m.total_return = float(eq.iloc[-1] / eq.iloc[0] - 1.0)
    n_days = len(rets)
    years = max(n_days / _TRADING_DAYS, 1e-9)
    m.annualized_return = float((1.0 + m.total_return) ** (1.0 / years) - 1.0)

    # Risk
    m.volatility_annualized = float(rets.std(ddof=1)) * _SQRT_TRADING_DAYS
    downside = rets[rets < 0]
    m.downside_vol_annualized = float(downside.std(ddof=1)) * _SQRT_TRADING_DAYS if len(downside) > 1 else 0.0
    m.max_drawdown, m.max_drawdown_duration_days = _max_drawdown_with_duration(eq)

    # Risk-adjusted
    m.sharpe_ratio = _sharpe(rets)
    m.sortino_ratio = _sortino(rets)
    m.calmar_ratio = float(m.annualized_return / abs(m.max_drawdown)) if m.max_drawdown < 0 else 0.0

    # Activity
    m.n_trades = len(result.trade_log)
    m.n_rebalances = int(result.metadata.get("n_rebalances", 0))
    if not result.holdings.empty:
        m.avg_holdings = float((result.holdings > 0).sum(axis=1).mean())
        m.turnover_per_year = _turnover(result.holdings) / years
    m.pct_days_positive = float((rets > 0).mean())

    # Benchmark comparison
    if benchmark_returns is not None and len(benchmark_returns) > 0:
        bench = benchmark_returns.reindex(rets.index).fillna(0.0)
        bench_eq = (1.0 + bench).cumprod()
        m.benchmark_total_return = float(bench_eq.iloc[-1] - 1.0)
        m.benchmark_sharpe = _sharpe(bench)
        m.excess_return = m.total_return - m.benchmark_total_return
        excess = rets - bench
        te = float(excess.std(ddof=1)) * _SQRT_TRADING_DAYS
        m.tracking_error = te
        if te > 1e-12:
            m.information_ratio = float(excess.mean() * _TRADING_DAYS / te)

    return m


def equal_weight_buy_and_hold_returns(
    prices: pd.DataFrame,
    tickers: Optional[list[str]] = None,
) -> pd.Series:
    """Compute daily returns of an equal-weight buy-and-hold basket of `tickers`.

    Used as the natural benchmark for our top-K strategy: 'what if we just held
    all 21 (or whichever subset) equally?'
    """
    if tickers:
        prices = prices[[c for c in tickers if c in prices.columns]]
    prices = prices.dropna(how="all").ffill()
    if prices.empty:
        return pd.Series(dtype=float)
    rets = prices.pct_change().fillna(0.0)
    return rets.mean(axis=1)
