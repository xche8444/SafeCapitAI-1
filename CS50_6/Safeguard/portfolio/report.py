"""Portfolio-level report builder.

Produces a structured dict that combines:
  - Quantitative portfolio metrics (Sharpe, drawdown, etc.) — all ratios
  - Current holdings snapshot (weights, not dollar amounts)
  - Per-ticker agent narratives (read from agent_scores table)
  - Portfolio-level AI commentary (one synthesizing agent call)

The dict can be JSON-serialized for the frontend, or rendered to HTML.

NOTE: This is the END-USER report. The existing generate_report.py builds
a developer-facing ensemble model test report and is unaffected.
"""
from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from typing import Iterable, Optional

import pandas as pd
import psycopg2

from .backtest_engine import BacktestResult
from .metrics import PortfolioMetrics

try:
    from openai import RateLimitError
    from Layer3_model.llm_breaker import (
        extract_retry_after_from_exc,
        is_blocked,
        mark_rate_limited,
    )
    _BREAKER_AVAILABLE = True
except ImportError:  # keep portfolio module importable even if Layer3 isn't on sys.path
    _BREAKER_AVAILABLE = False

logger = logging.getLogger(__name__)


# ── narrative loaders (per-ticker) ────────────────────────────────────────────

def _connect_news_db():
    url = os.getenv("DATABASE_URL_NEWS")
    if not url:
        raise RuntimeError("DATABASE_URL_NEWS is not set")
    return psycopg2.connect(url)


def load_ticker_narratives(tickers: Iterable[str]) -> dict[str, dict]:
    """Load the most recent agent narrative per (ticker, source_type)."""
    out: dict[str, dict] = {t: {} for t in tickers}
    if not list(tickers):
        return out
    conn = _connect_news_db()
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT DISTINCT ON (ticker, source_type)
                ticker, source_type, score, confidence,
                key_drivers, reasoning, sample_count, scored_at
            FROM agent_scores
            WHERE ticker = ANY(%s)
            ORDER BY ticker, source_type, scored_at DESC
        """, (list(tickers),))
        for r in cur.fetchall():
            t, src, score, conf, drivers, reasoning, n, scored_at = r
            out.setdefault(t, {})[src] = {
                "score": float(score),
                "confidence": float(conf),
                "key_drivers": list(drivers) if drivers else [],
                "reasoning": reasoning or "",
                "sample_count": int(n or 0),
                "scored_at": scored_at.isoformat() if scored_at else None,
            }
        cur.close()
    finally:
        conn.close()
    return out


# ── portfolio-level commentary (single LLM call) ──────────────────────────────

def generate_portfolio_commentary(
    metrics: PortfolioMetrics,
    current_holdings: dict[str, float],
    top_ticker_narratives: dict[str, dict],
) -> str:
    """Ask the agent to write one paragraph summarizing portfolio performance.

    Returns a fallback string on any failure (never raises).
    """
    if _BREAKER_AVAILABLE and is_blocked():
        return _fallback_commentary(metrics)
    try:
        from news_analysis.agent.client import build_scoring_client
    except ImportError:
        return _fallback_commentary(metrics)

    try:
        client, model = build_scoring_client()
    except Exception as exc:
        logger.warning("portfolio commentary client init failed: %s", exc)
        return _fallback_commentary(metrics)

    # Build a compact prompt
    holding_lines = [
        f"  {t}: {w*100:.0f}% weight"
        for t, w in sorted(current_holdings.items(), key=lambda kv: -kv[1])
        if w > 0
    ]
    drivers_lines = []
    for t, narrative in list(top_ticker_narratives.items())[:5]:
        news = narrative.get("news") or {}
        if news.get("reasoning"):
            drivers_lines.append(f"  {t}: {news['reasoning']}")

    user_prompt = f"""You are reporting on a small-cap watchlist portfolio's recent backtest.
Write ONE paragraph (3-5 sentences) for a client, focusing on:
  - What the numbers indicate about strategy quality
  - Concentration / risk observations
  - One forward-looking caveat

Metrics:
  Total return:        {metrics.total_return*100:+.1f}%
  Annualized return:   {metrics.annualized_return*100:+.1f}%
  Sharpe ratio:        {metrics.sharpe_ratio:.2f}
  Max drawdown:        {metrics.max_drawdown*100:+.1f}% over {metrics.max_drawdown_duration_days} days
  Calmar ratio:        {metrics.calmar_ratio:.2f}
  Days positive:       {metrics.pct_days_positive*100:.0f}%
  Benchmark return:    {(metrics.benchmark_total_return or 0)*100:+.1f}%
  Information ratio:   {metrics.information_ratio if metrics.information_ratio else 'n/a'}

Current holdings (top-weighted):
{chr(10).join(holding_lines) if holding_lines else '  (all cash)'}

Top ticker drivers:
{chr(10).join(drivers_lines) if drivers_lines else '  (no per-ticker narrative available)'}

Avoid restating raw numbers verbatim; interpret them. Do NOT mention dollar amounts.
Write in plain English, no bullet points, no markdown."""

    try:
        resp = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": "You are a buy-side portfolio analyst writing concise client-facing commentary."},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.3,
            max_tokens=300,
        )
        text = (resp.choices[0].message.content or "").strip()
        return text or _fallback_commentary(metrics)
    except Exception as exc:
        if _BREAKER_AVAILABLE and isinstance(exc, RateLimitError):
            mark_rate_limited(extract_retry_after_from_exc(exc), source="portfolio_commentary")
        logger.warning("portfolio commentary LLM call failed: %s", exc)
        return _fallback_commentary(metrics)


def _fallback_commentary(metrics: PortfolioMetrics) -> str:
    parts = []
    if metrics.sharpe_ratio >= 1.0:
        parts.append("Risk-adjusted returns are strong.")
    elif metrics.sharpe_ratio >= 0.5:
        parts.append("Risk-adjusted returns are moderate.")
    else:
        parts.append("Risk-adjusted returns are weak.")
    if metrics.max_drawdown < -0.15:
        parts.append("Drawdown was material, suggesting elevated downside risk.")
    excess = metrics.excess_return
    if excess is not None:
        if excess > 0.02:
            parts.append("The strategy outperformed the equal-weight benchmark.")
        elif excess < -0.02:
            parts.append("The strategy underperformed the equal-weight benchmark.")
        else:
            parts.append("Performance was roughly in line with the equal-weight benchmark.")
    return " ".join(parts)


# ── report builder ───────────────────────────────────────────────────────────

def build_portfolio_report(
    metrics: PortfolioMetrics,
    backtest: BacktestResult,
    include_ai_commentary: bool = True,
) -> dict:
    """Assemble the end-user report structure (returns a dict).

    Structure (all values are %s, ratios, days, or counts — never dollars):
    {
      "generated_at": "...",
      "period": {"start": "...", "end": "..."},
      "portfolio_metrics": {...},
      "current_holdings": [{ticker, weight_pct, agent_score, drivers, reasoning}, ...],
      "trade_summary": {n_trades, n_rebalances, turnover_per_year},
      "portfolio_commentary": "<one paragraph from agent>"
    }
    """
    period = {
        "start": backtest.metadata.get("start"),
        "end": backtest.metadata.get("end"),
    }

    # Current holdings = last row of holdings dataframe, ticker-keyed
    current_holdings: dict[str, float] = {}
    if not backtest.holdings.empty:
        last = backtest.holdings.iloc[-1]
        current_holdings = {t: float(w) for t, w in last.items() if w > 0}

    # Pull narratives for held tickers
    narratives = load_ticker_narratives(list(current_holdings.keys()))

    # Per-ticker holdings list, sorted by weight desc
    holdings_view = []
    for ticker in sorted(current_holdings, key=lambda t: -current_holdings[t]):
        narrative = narratives.get(ticker, {})
        news_n = narrative.get("news") or {}
        social_n = narrative.get("social") or {}
        fund_n = narrative.get("fundamentals") or {}
        holdings_view.append({
            "ticker": ticker,
            "weight_pct": round(current_holdings[ticker] * 100, 1),
            "news":         {"score": news_n.get("score"), "reasoning": news_n.get("reasoning"),
                             "drivers": news_n.get("key_drivers", [])},
            "social":       {"score": social_n.get("score"), "reasoning": social_n.get("reasoning"),
                             "drivers": social_n.get("key_drivers", [])},
            "fundamentals": {"score": fund_n.get("score"), "reasoning": fund_n.get("reasoning"),
                             "drivers": fund_n.get("key_drivers", [])},
        })

    # Portfolio commentary
    commentary = ""
    if include_ai_commentary:
        commentary = generate_portfolio_commentary(metrics, current_holdings, narratives)
    else:
        commentary = _fallback_commentary(metrics)

    # Format metrics as display-friendly (no raw decimals confusion)
    m = metrics.as_dict()
    metrics_view = {
        # Returns
        "total_return_pct":         round(m["total_return"] * 100, 2),
        "annualized_return_pct":    round(m["annualized_return"] * 100, 2),
        # Risk
        "volatility_annualized_pct": round(m["volatility_annualized"] * 100, 2),
        "max_drawdown_pct":          round(m["max_drawdown"] * 100, 2),
        "max_drawdown_duration_days": m["max_drawdown_duration_days"],
        # Risk-adjusted
        "sharpe_ratio":  round(m["sharpe_ratio"], 3),
        "sortino_ratio": round(m["sortino_ratio"], 3),
        "calmar_ratio":  round(m["calmar_ratio"], 3),
        # Activity
        "pct_days_positive": round(m["pct_days_positive"] * 100, 1),
        "avg_holdings":      round(m["avg_holdings"], 2),
        "turnover_per_year": round(m["turnover_per_year"], 2),
        # Benchmark
        "benchmark_total_return_pct": round(m["benchmark_total_return"] * 100, 2) if m["benchmark_total_return"] is not None else None,
        "excess_return_pct":          round(m["excess_return"] * 100, 2) if m["excess_return"] is not None else None,
        "information_ratio":          round(m["information_ratio"], 3) if m["information_ratio"] is not None else None,
    }

    trade_summary = {
        "n_trades": metrics.n_trades,
        "n_rebalances": metrics.n_rebalances,
        "turnover_per_year": round(metrics.turnover_per_year, 2),
    }

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "period": period,
        "portfolio_metrics": metrics_view,
        "current_holdings": holdings_view,
        "trade_summary": trade_summary,
        "portfolio_commentary": commentary,
    }


# ── plain-text rendering (for printing / debug) ───────────────────────────────

def render_text_report(report: dict) -> str:
    lines = []
    lines.append("=" * 70)
    lines.append("  PORTFOLIO REPORT")
    lines.append(f"  Period:  {report['period']['start']}  →  {report['period']['end']}")
    lines.append(f"  Generated: {report['generated_at']}")
    lines.append("=" * 70)
    lines.append("")

    m = report["portfolio_metrics"]
    lines.append("[ Portfolio Metrics ]")
    lines.append(f"  Total return:          {m['total_return_pct']:+.2f}%")
    lines.append(f"  Annualized return:     {m['annualized_return_pct']:+.2f}%")
    lines.append(f"  Sharpe ratio:          {m['sharpe_ratio']:.2f}")
    lines.append(f"  Sortino ratio:         {m['sortino_ratio']:.2f}")
    lines.append(f"  Calmar ratio:          {m['calmar_ratio']:.2f}")
    lines.append(f"  Annualized volatility: {m['volatility_annualized_pct']:.2f}%")
    lines.append(f"  Max drawdown:          {m['max_drawdown_pct']:+.2f}% over {m['max_drawdown_duration_days']} days")
    lines.append(f"  Days positive:         {m['pct_days_positive']:.1f}%")
    if m.get("benchmark_total_return_pct") is not None:
        lines.append("")
        lines.append("[ vs Equal-weight Benchmark ]")
        lines.append(f"  Benchmark return:      {m['benchmark_total_return_pct']:+.2f}%")
        lines.append(f"  Excess return:         {m['excess_return_pct']:+.2f}%")
        lines.append(f"  Information ratio:     {m['information_ratio']:.2f}")
    lines.append("")

    ts = report["trade_summary"]
    lines.append(f"[ Activity ]  trades={ts['n_trades']}  rebalances={ts['n_rebalances']}  turnover/yr={ts['turnover_per_year']:.2f}")
    lines.append("")

    lines.append(f"[ Current Holdings ({len(report['current_holdings'])}) ]")
    for h in report["current_holdings"]:
        lines.append(f"  {h['ticker']:6s}  {h['weight_pct']:5.1f}%  "
                     f"news={_fmt(h['news']['score'])}  "
                     f"social={_fmt(h['social']['score'])}  "
                     f"fund={_fmt(h['fundamentals']['score'])}")
        for src in ("news", "social", "fundamentals"):
            reasoning = h[src]["reasoning"]
            if reasoning:
                lines.append(f"      [{src}] {reasoning[:100]}")
    lines.append("")

    lines.append("[ Portfolio Commentary (AI) ]")
    lines.append("  " + report["portfolio_commentary"])
    lines.append("=" * 70)
    return "\n".join(lines)


def _fmt(v) -> str:
    if v is None:
        return "  -  "
    return f"{v:+.2f}"
