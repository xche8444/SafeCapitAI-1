"""Agent + portfolio API endpoints.

Exposes:
  GET  /api/agent/score?symbol=AAPL
       → {ticker, news: {...}, social: {...}, fundamentals: {...}}

  GET  /api/portfolio/snapshot?max_positions=5
       → {generated_at, holdings: [...], commentary: "...", scores: {...}}

Read-mostly endpoints — no LLM calls except for the portfolio-level
commentary (and even that is cached for 30 minutes).
"""
from __future__ import annotations

import logging
import os
import sys
import time
from typing import Optional

from flask import Blueprint, jsonify, request


agent_bp = Blueprint("agent", __name__)
logger = logging.getLogger(__name__)


def _ensure_safeguard_on_path() -> None:
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    if root not in sys.path:
        sys.path.insert(0, root)


def _connect_news_db():
    import psycopg2
    url = os.getenv("DATABASE_URL_NEWS")
    if not url:
        raise RuntimeError("DATABASE_URL_NEWS is not set")
    return psycopg2.connect(url)


# ── Per-ticker agent breakdown ───────────────────────────────────────────────

@agent_bp.route("/agent/score", methods=["GET"])
def get_agent_score():
    """Return latest agent_scores rows for one ticker (3 sources)."""
    symbol = (request.args.get("symbol") or "AAPL").upper()
    try:
        conn = _connect_news_db()
        try:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT DISTINCT ON (source_type)
                    source_type, score, confidence,
                    key_drivers, reasoning, sample_count, scored_at
                FROM agent_scores
                WHERE ticker = %s
                ORDER BY source_type, scored_at DESC
                """,
                (symbol,),
            )
            rows = cur.fetchall()
            cur.close()
        finally:
            conn.close()
    except Exception as exc:
        logger.exception("/agent/score failed for %s: %s", symbol, exc)
        return jsonify({"ok": False, "error": str(exc)}), 500

    out = {"ticker": symbol, "news": None, "social": None, "fundamentals": None}
    for source_type, score, confidence, drivers, reasoning, n, scored_at in rows:
        out[source_type] = {
            "score": float(score),                              # -1.0 .. +1.0
            "score_pct": round((float(score) + 1) * 50, 1),     # 0 .. 100 display value
            "confidence": float(confidence),
            "key_drivers": list(drivers) if drivers else [],
            "reasoning": reasoning or "",
            "sample_count": int(n or 0),
            "scored_at": scored_at.isoformat() if scored_at else None,
        }
    return jsonify(out)


# ── Portfolio snapshot (cached) ──────────────────────────────────────────────

_snapshot_cache: dict = {}
_SNAPSHOT_TTL = 1800  # 30 minutes — refresh on backend restart or after TTL


@agent_bp.route("/portfolio/snapshot", methods=["GET"])
def get_portfolio_snapshot():
    """Compute the current top-K portfolio recommendation from latest agent scores.

    Caches the result for 30 minutes to avoid re-computing on every page load.
    Force refresh with ?refresh=1.
    """
    max_positions = int(request.args.get("max_positions", 5))
    force = request.args.get("refresh", "").lower() in ("1", "true", "yes")
    cache_key = f"snapshot:{max_positions}"

    now = time.time()
    if not force:
        cached = _snapshot_cache.get(cache_key)
        if cached and (now - cached["t"]) < _SNAPSHOT_TTL:
            return jsonify(cached["data"])

    _ensure_safeguard_on_path()

    try:
        # 1. Pull latest agent scores per ticker (one per source_type)
        snapshot_rows: dict[str, dict] = {}
        conn = _connect_news_db()
        try:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT DISTINCT ON (ticker, source_type)
                    ticker, source_type, score, confidence,
                    key_drivers, reasoning, scored_at
                FROM agent_scores
                ORDER BY ticker, source_type, scored_at DESC
                """
            )
            for r in cur.fetchall():
                t, src, score, conf, drivers, reasoning, scored_at = r
                snapshot_rows.setdefault(t, {})[src] = {
                    "score": float(score),
                    "confidence": float(conf),
                    "key_drivers": list(drivers) if drivers else [],
                    "reasoning": reasoning or "",
                    "scored_at": scored_at.isoformat() if scored_at else None,
                }
            cur.close()
        finally:
            conn.close()

        if not snapshot_rows:
            return jsonify({"ok": False, "error": "no agent scores in DB; run bulk_refresh first"}), 503

        # 2. Build combined per-ticker score: equal mix of news + social + fundamentals
        combined_scores: dict[str, float] = {}
        for ticker, by_src in snapshot_rows.items():
            vals = [d["score"] for d in by_src.values() if d.get("score") is not None]
            if not vals:
                continue
            avg_signed = sum(vals) / len(vals)             # [-1, 1]
            combined_scores[ticker] = (avg_signed + 1) / 2  # [0, 1] for portfolio_manager

        # 3. Decide holdings
        from portfolio.config import PortfolioConfig
        from portfolio.portfolio_manager import decide_targets

        cfg = PortfolioConfig(max_positions=max_positions)
        decision = decide_targets(combined_scores, config=cfg)

        # 4. Holdings detail with each ticker's reasoning
        holdings = []
        for ticker, weight in sorted(
            decision.target_weights.items(), key=lambda kv: -kv[1]
        ):
            if weight <= 0:
                continue
            src_data = snapshot_rows.get(ticker, {})
            holdings.append({
                "ticker": ticker,
                "weight_pct": round(weight * 100, 1),
                "combined_score": round(combined_scores.get(ticker, 0.5), 3),
                "news":         src_data.get("news"),
                "social":       src_data.get("social"),
                "fundamentals": src_data.get("fundamentals"),
            })

        # 5. Portfolio-level commentary (LLM, best-effort)
        commentary = ""
        try:
            from portfolio.metrics import PortfolioMetrics
            from portfolio.report import generate_portfolio_commentary
            # No backtest in live snapshot — pass minimal metrics
            stub_metrics = PortfolioMetrics()
            top_narratives = {h["ticker"]: snapshot_rows.get(h["ticker"], {}) for h in holdings}
            commentary = generate_portfolio_commentary(
                stub_metrics,
                {h["ticker"]: h["weight_pct"] / 100 for h in holdings},
                top_narratives,
            )
        except Exception as comm_exc:
            logger.warning("portfolio commentary failed: %s", comm_exc)
            commentary = "Live AI commentary unavailable — showing rule-based snapshot only."

        # 6. Universe ranking (all tickers with scores, not just held)
        ranking = sorted(
            [{"ticker": t, "score": round(s, 3)} for t, s in combined_scores.items()],
            key=lambda x: -x["score"],
        )

        from datetime import datetime, timezone
        data = {
            "ok": True,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "max_positions": max_positions,
            "cash_pct": round((1 - sum(h["weight_pct"] for h in holdings) / 100) * 100, 1),
            "holdings": holdings,
            "ranking": ranking,
            "commentary": commentary,
        }
        _snapshot_cache[cache_key] = {"t": now, "data": data}
        return jsonify(data)

    except Exception as exc:
        logger.exception("/portfolio/snapshot failed: %s", exc)
        return jsonify({"ok": False, "error": str(exc)}), 500
