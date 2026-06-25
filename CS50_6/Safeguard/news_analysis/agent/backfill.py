"""backfill_agent_scores — score all existing data with the agent.

For each ticker:
  - Pull recent news from news_cache
  - Pull recent social (reddit + stocktwits) from their tables
  - Pull current fundamentals snapshot
  - Call AgentScorer on each batch
  - Upsert into agent_scores

Idempotent via UNIQUE (ticker, source_type, model_name, window_end).
Re-running for the same window will UPDATE the existing row only if
the upsert conflict is resolved (we use DO NOTHING by default to avoid
overwriting historical scores; pass --force to overwrite).

Usage:
  python -m news_analysis.agent.backfill              # default: last 7 days, all tickers
  python -m news_analysis.agent.backfill --days 30    # wider window
  python -m news_analysis.agent.backfill --tickers AAPL,NVDA --force
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from typing import Iterable, Optional

import psycopg2

from dotenv import load_dotenv

_ENV_PATH = os.path.join(os.path.dirname(__file__), "..", "..", ".env")
load_dotenv(dotenv_path=_ENV_PATH, override=False)

# Make `news_analysis` importable when run as a script
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from news_analysis.agent.scorer import (  # noqa: E402
    AgentScorer,
    AgentScore,
    MODEL_NAME_NEWS,
    MODEL_NAME_SOCIAL,
    MODEL_NAME_FUNDAMENTALS,
)
from news_analysis.tickers import get_active_tickers  # noqa: E402

logger = logging.getLogger(__name__)


def _connect_news_db():
    url = os.getenv("DATABASE_URL_NEWS")
    if not url:
        raise RuntimeError("DATABASE_URL_NEWS is not set")
    return psycopg2.connect(url)


def _connect_main_db():
    url = os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not set")
    return psycopg2.connect(url)


# ── data loaders ──────────────────────────────────────────────────────────────

def _load_news(ticker: str, days_back: int) -> tuple[list[dict], datetime]:
    """Load news articles for ticker in last N days. Returns (articles, window_end)."""
    sql = """
        SELECT title, content, source, published_at
        FROM news_cache
        WHERE ticker = %s
          AND COALESCE(published_at, fetched_at) >= NOW() - %s::interval
        ORDER BY COALESCE(published_at, fetched_at) DESC
        LIMIT 30
    """
    interval = f"{days_back} days"
    rows: list[dict] = []
    window_end = datetime.now(timezone.utc)
    conn = _connect_news_db()
    try:
        cur = conn.cursor()
        cur.execute(sql, (ticker, interval))
        for r in cur.fetchall():
            content = r[1] or ""
            if content.startswith("[av_meta]"):
                nl = content.find("\n")
                content = content[nl + 1:].lstrip() if nl > 0 else ""
            rows.append({
                "title": r[0] or "",
                "content": content,
                "source": r[2] or "",
                "published_at": r[3].isoformat() if r[3] else "",
            })
        cur.close()
    finally:
        conn.close()
    return rows, window_end


def _load_social(ticker: str, days_back: int) -> tuple[list[dict], datetime]:
    """Load reddit + stocktwits posts for ticker in last N days."""
    interval = f"{days_back} days"
    posts: list[dict] = []
    window_end = datetime.now(timezone.utc)
    conn = _connect_news_db()
    try:
        cur = conn.cursor()

        cur.execute("""
            SELECT title, selftext, score, num_comments
            FROM reddit_stock_posts
            WHERE ticker = %s
              AND COALESCE(created_at, collected_at) >= NOW() - %s::interval
            ORDER BY COALESCE(created_at, collected_at) DESC
            LIMIT 30
        """, (ticker, interval))
        for r in cur.fetchall():
            body = (r[0] or "")
            if r[1]:
                body += ". " + r[1]
            posts.append({
                "source": "reddit",
                "body": body.strip(". "),
                "label": None,
                "score": r[2],
                "comments": r[3],
            })

        cur.execute("""
            SELECT body, sentiment_label, like_count, reply_count
            FROM stocktwits_posts
            WHERE ticker = %s
              AND COALESCE(created_at, collected_at) >= NOW() - %s::interval
            ORDER BY COALESCE(created_at, collected_at) DESC
            LIMIT 30
        """, (ticker, interval))
        for r in cur.fetchall():
            posts.append({
                "source": "stocktwits",
                "body": r[0] or "",
                "label": r[1],
                "score": r[2],
                "comments": r[3],
            })
        cur.close()
    finally:
        conn.close()
    return posts, window_end


def _load_fundamentals(ticker: str) -> tuple[dict, Optional[str], datetime]:
    """Load fundamentals metrics + summary report from main DB."""
    metrics: dict = {}
    summary: Optional[str] = None
    window_end = datetime.now(timezone.utc)
    # Only the most useful fundamental fields. We pull a flat view of the
    # current snapshot — report_summaries joins via company_reports.report_id
    # so we skip it here and let Sprint 3 wire it up properly.
    fund_cols = (
        "pe_ratio", "eps", "roe", "profit_margin", "operating_margin",
        "revenue_growth", "debt_to_equity", "current_ratio",
        "free_cash_flow", "market_cap", "analyst_target_price",
        "sector", "industry",
    )
    try:
        conn = _connect_main_db()
        try:
            cur = conn.cursor()
            cur.execute(
                f"SELECT {', '.join(fund_cols)} FROM fundamentals_metrics "
                "WHERE symbol = %s ORDER BY updated_at DESC LIMIT 1",
                (ticker,),
            )
            row = cur.fetchone()
            if row:
                for i, c in enumerate(fund_cols):
                    v = row[i]
                    if v is None:
                        continue
                    metrics[c] = float(v) if isinstance(v, (int, float)) else str(v)

            # Pull the most recent business+risk summary for this ticker
            # via company_reports.symbol → report_summaries.report_id
            cur.execute(
                """
                SELECT rs.business_summary, rs.risk_summary, rs.mda_summary
                FROM report_summaries rs
                JOIN company_reports cr ON cr.id = rs.report_id
                WHERE cr.symbol = %s
                ORDER BY rs.updated_at DESC NULLS LAST
                LIMIT 1
                """,
                (ticker,),
            )
            r2 = cur.fetchone()
            if r2:
                parts = [p for p in r2 if p]
                summary = "\n\n".join(parts) if parts else None
            cur.close()
        finally:
            conn.close()
    except Exception as exc:
        logger.warning("[fund] %s load failed: %s", ticker, exc)
    return metrics, summary, window_end


# ── persistence ───────────────────────────────────────────────────────────────

def _upsert_agent_score(
    ticker: str,
    source_type: str,
    model_name: str,
    window_start: Optional[datetime],
    window_end: datetime,
    sample_count: int,
    score: AgentScore,
    force: bool,
) -> bool:
    """Insert or update an agent_scores row. Returns True if a row was written."""
    sql_insert = """
        INSERT INTO agent_scores (
            ticker, source_type, model_name, window_start, window_end,
            sample_count, score, confidence, key_drivers, reasoning
        )
        VALUES (
            %s, %s, %s, %s, %s,
            %s, %s, %s, %s::jsonb, %s
        )
    """
    sql_conflict = (
        "ON CONFLICT (ticker, source_type, model_name, window_end) "
        + ("DO UPDATE SET score=EXCLUDED.score, confidence=EXCLUDED.confidence, "
           "key_drivers=EXCLUDED.key_drivers, reasoning=EXCLUDED.reasoning, "
           "sample_count=EXCLUDED.sample_count, scored_at=NOW()" if force else "DO NOTHING")
    )
    sql = sql_insert + " " + sql_conflict
    conn = _connect_news_db()
    try:
        cur = conn.cursor()
        cur.execute(sql, (
            ticker, source_type, model_name,
            window_start, window_end,
            sample_count,
            score.score, score.confidence,
            json.dumps(score.key_drivers), score.reasoning,
        ))
        affected = cur.rowcount
        conn.commit()
        cur.close()
    finally:
        conn.close()
    return affected > 0


def _has_existing_score(ticker: str, source_type: str, model_name: str, window_end: datetime) -> bool:
    """Return True if an agent_scores row already exists for this exact window_end."""
    sql = """
        SELECT 1 FROM agent_scores
        WHERE ticker=%s AND source_type=%s AND model_name=%s
          AND window_end >= %s::timestamptz - interval '1 hour'
          AND window_end <= %s::timestamptz + interval '1 hour'
        LIMIT 1
    """
    conn = _connect_news_db()
    try:
        cur = conn.cursor()
        cur.execute(sql, (ticker, source_type, model_name, window_end, window_end))
        result = cur.fetchone() is not None
        cur.close()
    finally:
        conn.close()
    return result


# ── per-ticker driver ─────────────────────────────────────────────────────────

def score_ticker(
    scorer: AgentScorer,
    ticker: str,
    days_back: int,
    force: bool = False,
    sources: Iterable[str] = ("news", "social", "fundamentals"),
) -> dict:
    """Score one ticker across all sources. Returns per-source summary dict."""
    out: dict = {"ticker": ticker}

    def _record(source_type: str, items: list, model_name: str, window_start, window_end, scoring_call):
        if not force and _has_existing_score(ticker, source_type, model_name, window_end):
            return {"status": "cached", "count": len(items)}
        if not items:
            return {"status": "no_data"}
        score = scoring_call()
        # NEVER persist failed scores — they would pollute the DB with
        # misleading "neutral" rows that the bridge would then surface.
        if not score.ok:
            return {
                "status": "failed",
                "count": len(items),
                "error": score.reasoning,
            }
        written = _upsert_agent_score(
            ticker, source_type, model_name,
            window_start, window_end, len(items), score, force,
        )
        return {
            "status": "scored" if written else "skipped",
            "count": len(items),
            "score": round(score.score, 3),
            "confidence": round(score.confidence, 3),
            "ok": True,
        }

    if "news" in sources:
        articles, window_end = _load_news(ticker, days_back)
        window_start = window_end - timedelta(days=days_back)
        out["news"] = _record(
            "news", articles, MODEL_NAME_NEWS, window_start, window_end,
            lambda: scorer.score_news(ticker, articles),
        )

    if "social" in sources:
        posts, window_end = _load_social(ticker, days_back)
        window_start = window_end - timedelta(days=days_back)
        out["social"] = _record(
            "social", posts, MODEL_NAME_SOCIAL, window_start, window_end,
            lambda: scorer.score_social(ticker, posts),
        )

    if "fundamentals" in sources:
        metrics, summary, window_end = _load_fundamentals(ticker)
        # Fundamentals sample_count is 1 (one snapshot), use a sentinel list
        items = [1] if (metrics or summary) else []
        out["fundamentals"] = _record(
            "fundamentals", items, MODEL_NAME_FUNDAMENTALS, None, window_end,
            lambda: scorer.score_fundamentals(ticker, metrics, summary),
        )

    return out


def backfill(
    tickers: Optional[list[str]] = None,
    days_back: int = 7,
    force: bool = False,
    sources: Iterable[str] = ("news", "social", "fundamentals"),
    rate_limit_sleep: float = 1.5,
) -> list[dict]:
    """Backfill agent scores for the given tickers."""
    if tickers is None:
        tickers = get_active_tickers()
    scorer = AgentScorer()
    results = []
    total = len(tickers)
    for i, ticker in enumerate(tickers, 1):
        try:
            res = score_ticker(scorer, ticker, days_back=days_back, force=force, sources=sources)
            results.append(res)
            logger.info("[%d/%d] %s => %s", i, total, ticker,
                        {k: v for k, v in res.items() if k != "ticker"})
        except Exception as exc:
            logger.error("[%d/%d] %s FAILED: %s", i, total, ticker, exc)
            results.append({"ticker": ticker, "error": str(exc)})
        time.sleep(rate_limit_sleep)  # Groq free tier: ~30 req/min
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Backfill agent scores for tickers.")
    parser.add_argument("--tickers", type=str, default="", help="comma-separated, default=all")
    parser.add_argument("--days", type=int, default=7, help="window in days for news/social")
    parser.add_argument("--force", action="store_true", help="overwrite existing scores")
    parser.add_argument("--sources", type=str, default="news,social,fundamentals")
    parser.add_argument("--sleep", type=float, default=1.5, help="seconds between tickers")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    tickers = [t.strip().upper() for t in args.tickers.split(",") if t.strip()] or None
    sources = tuple(s.strip() for s in args.sources.split(",") if s.strip())

    results = backfill(
        tickers=tickers, days_back=args.days, force=args.force,
        sources=sources, rate_limit_sleep=args.sleep,
    )
    scored = sum(1 for r in results if any(
        isinstance(v, dict) and v.get("status") == "scored"
        for v in r.values()
    ))
    cached = sum(1 for r in results if any(
        isinstance(v, dict) and v.get("status") == "cached"
        for v in r.values()
    ))
    no_data = sum(1 for r in results if any(
        isinstance(v, dict) and v.get("status") == "no_data"
        for v in r.values()
    ))
    errors = sum(1 for r in results if "error" in r)
    print(f"\n=== Backfill summary: scored={scored} cached={cached} no_data={no_data} errors={errors} ===")


if __name__ == "__main__":
    main()
