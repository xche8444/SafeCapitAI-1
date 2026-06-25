"""Portfolio-level backtest engine.

Given a score function (date, ticker -> score in [0,1]), simulate the
portfolio that the PortfolioManager rules would produce, and return
the equity curve plus trade log.

Design notes:
  - Equity is tracked as a RELATIVE multiplier starting at 1.0.
    No dollar amounts are used anywhere (per project requirement).
  - Commissions and slippage from PortfolioConfig are charged on every
    weight change > rebalance_threshold.
  - Score function is pluggable; the engine doesn't know or care HOW
    scores are produced (could be ensemble, technical-only, oracle, etc).
  - Default price loader pulls from main DB's market_data table (1d bars).

Score function signature:
    score_fn(date: datetime.date, ticker: str) -> Optional[float]
    Return None if no score available for that (date, ticker); the ticker
    is then ignored for that rebalance.
"""
from __future__ import annotations

import logging
import os
import sys
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Callable, Dict, List, Optional

import numpy as np
import pandas as pd

from .config import PortfolioConfig
from .portfolio_manager import PortfolioManager

logger = logging.getLogger(__name__)


ScoreFn = Callable[[date, str], Optional[float]]


# ── default price loader (main DB) ────────────────────────────────────────────

def _default_price_loader(tickers: List[str], start: date, end: date) -> pd.DataFrame:
    """Load daily closes for tickers in [start, end]. Returns wide DataFrame
    indexed by date with one column per ticker."""
    sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
    from db.connection import get_connection

    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT ticker, timestamp::date as d, close_price
            FROM market_data
            WHERE time_interval = '1d'
              AND ticker = ANY(%s)
              AND timestamp::date BETWEEN %s AND %s
            ORDER BY ticker, timestamp
            """,
            (list(tickers), start, end),
        )
        rows = cur.fetchall()
        cur.close()

    if not rows:
        return pd.DataFrame()

    df = pd.DataFrame(rows, columns=["ticker", "date", "close"])
    df["close"] = df["close"].astype(float)
    wide = df.pivot(index="date", columns="ticker", values="close").sort_index()
    return wide


# ── result containers ────────────────────────────────────────────────────────

@dataclass
class TradeLogEntry:
    date: date
    ticker: str
    action: str          # 'enter' | 'exit' | 'adjust' | 'hold'
    from_weight: float
    to_weight: float
    price: float


@dataclass
class BacktestResult:
    """Outputs of a backtest run."""
    equity_curve: pd.Series = field(default_factory=lambda: pd.Series(dtype=float))   # index=date, value=cum multiplier (1.0 = start)
    daily_returns: pd.Series = field(default_factory=lambda: pd.Series(dtype=float))  # index=date, value=daily simple return
    holdings: pd.DataFrame = field(default_factory=pd.DataFrame)                      # index=date, columns=tickers, values=weights
    trade_log: List[TradeLogEntry] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)


# ── engine ───────────────────────────────────────────────────────────────────

def run_backtest(
    score_fn: ScoreFn,
    tickers: List[str],
    start_date: date,
    end_date: date,
    config: Optional[PortfolioConfig] = None,
    rebalance_every_n_days: int = 5,    # default: weekly
    price_loader: Optional[Callable] = None,
) -> BacktestResult:
    """Run a full portfolio backtest.

    Parameters
    ----------
    score_fn               : function (date, ticker) -> Optional[float in [0,1]]
    tickers                : universe of tickers to consider
    start_date / end_date  : inclusive date range
    config                 : PortfolioConfig (defaults if None)
    rebalance_every_n_days : how often to recompute targets (1 = daily)
    price_loader           : function(tickers, start, end) -> DataFrame.
                             Default reads from market_data.

    Returns
    -------
    BacktestResult
    """
    cfg = config or PortfolioConfig()
    pm = PortfolioManager(cfg)
    loader = price_loader or _default_price_loader

    prices = loader(tickers, start_date, end_date)
    if prices.empty:
        logger.warning("[backtest] no price data for the requested window")
        return BacktestResult(metadata={"warning": "no price data"})

    # Forward-fill missing prices (no trading on holidays, etc.)
    prices = prices.sort_index().ffill()
    dates = prices.index.tolist()

    # State
    current_weights: Dict[str, float] = {}      # ticker -> weight
    equity = 1.0
    equity_series: list[float] = []
    return_series: list[float] = []
    holdings_records: list[dict] = []
    trade_log: list[TradeLogEntry] = []

    last_rebalance_idx = -rebalance_every_n_days   # force first-day rebalance

    for i, d in enumerate(dates):
        # ── 1. Daily mark-to-market (apply yesterday → today price change)
        if i > 0:
            prev_d = dates[i - 1]
            day_ret = 0.0
            for ticker, w in current_weights.items():
                p_prev = prices.at[prev_d, ticker] if ticker in prices.columns else np.nan
                p_now = prices.at[d, ticker] if ticker in prices.columns else np.nan
                if pd.notna(p_prev) and pd.notna(p_now) and p_prev > 0:
                    day_ret += w * (p_now / p_prev - 1.0)
            equity *= (1.0 + day_ret)
            return_series.append(day_ret)
        else:
            return_series.append(0.0)
        equity_series.append(equity)

        # ── 2. Rebalance check
        if i - last_rebalance_idx >= rebalance_every_n_days:
            # Gather scores for this date
            scores: Dict[str, float] = {}
            for t in tickers:
                try:
                    s = score_fn(d if isinstance(d, date) else d.date(), t)
                except Exception as exc:
                    logger.debug("score_fn failed for %s on %s: %s", t, d, exc)
                    s = None
                if s is not None and t in prices.columns and pd.notna(prices.at[d, t]):
                    scores[t] = float(s)

            decision = pm.decide(scores, current_weights=current_weights)
            new_weights = decision.target_weights

            # Log trades + charge friction
            friction_drag = 0.0
            for ticker in set(new_weights.keys()) | set(current_weights.keys()):
                cur_w = current_weights.get(ticker, 0.0)
                new_w = new_weights.get(ticker, 0.0)
                if abs(new_w - cur_w) >= cfg.rebalance_threshold:
                    p = float(prices.at[d, ticker]) if ticker in prices.columns and pd.notna(prices.at[d, ticker]) else 0.0
                    trade_log.append(TradeLogEntry(
                        date=d if isinstance(d, date) else d.date(),
                        ticker=ticker,
                        action=decision.actions.get(ticker, "adjust"),
                        from_weight=cur_w,
                        to_weight=new_w,
                        price=p,
                    ))
                    # Charge round-trip friction on the size of the change
                    friction_drag += abs(new_w - cur_w) * (cfg.commission_per_trade + cfg.slippage_per_trade)

            equity *= (1.0 - friction_drag)
            current_weights = {t: w for t, w in new_weights.items() if w > 0}
            last_rebalance_idx = i

        # ── 3. Snapshot holdings
        snapshot = {"date": d if isinstance(d, date) else d.date()}
        snapshot.update(current_weights)
        holdings_records.append(snapshot)

    result = BacktestResult(
        equity_curve=pd.Series(equity_series, index=dates, name="equity"),
        daily_returns=pd.Series(return_series, index=dates, name="daily_return"),
        holdings=pd.DataFrame(holdings_records).set_index("date").fillna(0.0),
        trade_log=trade_log,
        metadata={
            "start": str(start_date),
            "end": str(end_date),
            "rebalance_every_n_days": rebalance_every_n_days,
            "tickers_considered": tickers,
            "n_rebalances": len(set(t.date for t in trade_log)),
            "n_trades": len(trade_log),
        },
    )
    return result


# ── pluggable score providers ─────────────────────────────────────────────────

def constant_score_fn(score: float = 0.6) -> ScoreFn:
    """Returns a score_fn that gives the same score to every (date, ticker).

    Useful for smoke-testing the engine plumbing without involving the
    ensemble model. With score=0.6 (>= min_score_to_enter) and equal-weight
    portfolio rules, this produces a constant-allocation 'top-N' baseline.
    """
    def _fn(d: date, t: str) -> float:
        return score
    return _fn


def static_score_fn(score_map: Dict[str, float]) -> ScoreFn:
    """Returns a score_fn that uses a fixed per-ticker score for all dates."""
    def _fn(d: date, t: str) -> Optional[float]:
        return score_map.get(t)
    return _fn
