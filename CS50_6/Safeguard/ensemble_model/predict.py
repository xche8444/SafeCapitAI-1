"""
ensemble_model/predict.py

Production inference entry point.

Typical call from a Flask route:

    from ensemble_model.predict import predict_for_ticker
    result = predict_for_ticker(
        ticker="AAPL",
        interval="1h",
        news_data={"total_score": 0.61, "avg_pos": 0.42, "avg_neg": 0.18,
                   "article_count": 8},
        x_data={"total_score": 0.55, "avg_pos": 0.35, "avg_neg": 0.20,
                "post_count": 12},
        latest_patterns=[...],           # list of pattern dicts, newest-first
        earnings_events=[{"report_date": "2025-07-24", "eps_estimate": 1.4}],
        economic_events=[{"event_date": "2025-05-07", "importance": "high",
                          "country": "US"}],
    )
    # returns:
    # {
    #   "verdict": "Positive",
    #   "probabilities": {"positive": 0.63, "neutral": 0.24, "negative": 0.13},
    #   "sub_scores": { "context": {...}, "sentiment": {...}, "fundamentals": {...} }
    # }
"""
from __future__ import annotations

import logging
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent))

from ensemble_model.bridge import get_context_proba, get_sentiment_features
from ensemble_model.feature_extractor import extract_fundamentals_features

logger = logging.getLogger(__name__)

# Singleton cache keyed by interval
_ensembles: Dict[str, Any] = {}


def _get_ensemble(interval: str):
    if interval not in _ensembles:
        from ensemble_model.meta_learner import EnsembleMetaLearner
        ens = EnsembleMetaLearner(interval=interval).load(interval=interval)
        _ensembles[interval] = ens
    return _ensembles[interval]


# ── Live sentiment fetch from news DB ────────────────────────────────────────

def _fetch_live_news_data(ticker: str) -> Optional[dict]:
    """
    Fetch news sentiment using the same VADER pipeline as the UI (/api/news).
    Reads raw articles from news_cache, scores with VaderModel, aggregates.
    """
    nc_url = os.environ.get("DATABASE_URL_NEWS")
    if not nc_url:
        return None
    try:
        import psycopg2
        nc = psycopg2.connect(nc_url)
        with nc.cursor() as cur:
            cur.execute(
                "SELECT title, content, COALESCE(fetched_at, published_at) FROM news_cache "
                "WHERE ticker = %s ORDER BY fetched_at DESC LIMIT 10",
                (ticker,),
            )
            rows = cur.fetchall()
        nc.close()
        if not rows:
            return None

        from news_analysis.sentiment.vader_model import VaderModel
        from news_analysis.aggregator import aggregate_scores
        model = VaderModel()
        scores = [model.score_text((r[0] or "") + ". " + (r[1] or "")) for r in rows]
        agg = aggregate_scores(scores)
        latest_ts = max((pd.Timestamp(r[2]) for r in rows if r[2] is not None), default=None)
        age_hours = 999.0
        if latest_ts is not None:
            latest_ts = latest_ts.tz_convert("UTC") if latest_ts.tzinfo else latest_ts.tz_localize("UTC")
            age_hours = max(0.0, (pd.Timestamp.now(tz="UTC") - latest_ts).total_seconds() / 3600.0)
        return {
            "total_score":   agg["total_score"],
            "avg_pos":       agg.get("avg_pos", 0.333),
            "avg_neg":       agg.get("avg_neg", 0.333),
            "article_count": agg["article_count"],
            "age_hours":     age_hours,
        }
    except Exception as exc:
        logger.warning("News live fetch failed for %s: %s", ticker, exc)
    return None


def _fetch_live_x_data(ticker: str) -> Optional[dict]:
    """
    Fetch X/Twitter sentiment using the same VADER pipeline as the UI (/api/x_posts).
    Reads clean_text from x_stock_posts, scores with VaderModel, aggregates.
    """
    nc_url = os.environ.get("DATABASE_URL_NEWS")
    if not nc_url:
        return None
    try:
        import psycopg2
        nc = psycopg2.connect(nc_url)
        with nc.cursor() as cur:
            cur.execute(
                "SELECT clean_text, created_at FROM x_stock_posts "
                "WHERE ticker = %s ORDER BY created_at DESC LIMIT 10",
                (ticker,),
            )
            rows = cur.fetchall()
        nc.close()
        if not rows:
            return None

        from news_analysis.sentiment.vader_model import VaderModel
        from news_analysis.aggregator import aggregate_scores
        model = VaderModel()
        scores = [model.score_text(r[0] or "") for r in rows if r[0]]
        if not scores:
            return None
        agg = aggregate_scores(scores)
        latest_ts = max((pd.Timestamp(r[1]) for r in rows if r[1] is not None), default=None)
        age_hours = 999.0
        if latest_ts is not None:
            latest_ts = latest_ts.tz_convert("UTC") if latest_ts.tzinfo else latest_ts.tz_localize("UTC")
            age_hours = max(0.0, (pd.Timestamp.now(tz="UTC") - latest_ts).total_seconds() / 3600.0)
        return {
            "total_score": agg["total_score"],
            "avg_pos":     agg.get("avg_pos", 0.333),
            "avg_neg":     agg.get("avg_neg", 0.333),
            "post_count":  agg["article_count"],
            "age_hours":   age_hours,
        }
    except Exception as exc:
        logger.warning("X live fetch failed for %s: %s", ticker, exc)
    return None


# ── Financial ratio fetchers ──────────────────────────────────────────────────

def _yfinance_target_price(ticker: str) -> Optional[float]:
    """Fetch analyst mean target price from yfinance (free fallback)."""
    try:
        import yfinance as yf
        info = yf.Ticker(ticker).info
        val = info.get("targetMeanPrice") or info.get("targetMedianPrice")
        return float(val) if val is not None else None
    except Exception as exc:
        logger.debug("yfinance target price failed for %s: %s", ticker, exc)
    return None


def _fetch_live_financial_metrics(ticker: str) -> Optional[dict]:
    """Fetch financial ratios from fundamentals_metrics for live inference.

    Falls back to yfinance for analyst_target_price when DB value is NULL.
    """
    try:
        from db.connection import get_connection
        conn = get_connection()
        sql = """
            SELECT pe_ratio, roe, profit_margin, current_ratio,
                   debt_to_equity, revenue_growth, analyst_target_price
            FROM fundamentals_metrics
            WHERE symbol = %s
            LIMIT 1
        """
        with conn.cursor() as cur:
            cur.execute(sql, (ticker,))
            row = cur.fetchone()
        if row:
            target = row[6]
            if target is None:
                target = _yfinance_target_price(ticker)
            return {
                "pe_ratio":             row[0],
                "roe":                  row[1],
                "profit_margin":        row[2],
                "current_ratio":        row[3],
                "debt_to_equity":       row[4],
                "revenue_growth":       row[5],
                "analyst_target_price": target,
            }
    except Exception as exc:
        logger.warning("Financial metrics fetch failed for %s: %s", ticker, exc)
    return None


def _fetch_live_qualitative_risk(ticker: str) -> Optional[float]:
    """Fetch the latest qualitative_risk_score from report_summaries."""
    try:
        from db.connection import get_connection
        conn = get_connection()
        sql = """
            SELECT rs.qualitative_risk_score
            FROM report_summaries rs
            JOIN company_reports cr ON rs.report_id = cr.id
            WHERE cr.symbol = %s
            ORDER BY rs.updated_at DESC
            LIMIT 1
        """
        with conn.cursor() as cur:
            cur.execute(sql, (ticker,))
            row = cur.fetchone()
        if row and row[0] is not None:
            return float(row[0])
    except Exception as exc:
        logger.warning("Qualitative risk fetch failed for %s: %s", ticker, exc)
    return None


# ── OHLCV fetch (for price context features) ──────────────────────────────────

def _fetch_ohlcv(ticker: str, interval: str, n_bars: int = 60) -> Optional[pd.DataFrame]:
    try:
        from db.connection import get_connection
        conn = get_connection()
        sql = """
            SELECT timestamp,
                   open_price AS open, high_price AS high,
                   low_price  AS low,  close_price AS close,
                   volume
            FROM market_data
            WHERE ticker = %s AND time_interval = %s
            ORDER BY timestamp DESC LIMIT %s
        """
        with conn.cursor() as cur:
            cur.execute(sql, (ticker, interval, n_bars))
            cols = [d[0] for d in cur.description]
            rows = cur.fetchall()
        if not rows:
            return None
        df = pd.DataFrame(rows, columns=cols)
        df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
        return df.sort_values("timestamp").reset_index(drop=True)
    except Exception as exc:
        logger.warning("OHLCV fetch failed %s/%s: %s", ticker, interval, exc)
        return None


def _fetch_latest_patterns(ticker: str, interval: str, limit: int = 5) -> List[dict]:
    """Pull the most recent detected_patterns rows for (ticker, interval)."""
    try:
        from db.connection import get_connection
        conn = get_connection()
        sql = """
            SELECT pattern_name, pattern_family, direction,
                   score, base_score, model_confidence,
                   trend_before, trend_after, duration_bars,
                   context_label, reference_time
            FROM detected_patterns
            WHERE ticker = %s AND time_interval = %s
            ORDER BY reference_time DESC LIMIT %s
        """
        with conn.cursor() as cur:
            cur.execute(sql, (ticker, interval, limit))
            cols = [d[0] for d in cur.description]
            rows = cur.fetchall()
        return [dict(zip(cols, r)) for r in rows]  # newest-first
    except Exception as exc:
        logger.warning("Pattern fetch failed %s/%s: %s", ticker, interval, exc)
        return []


# ── Public API ────────────────────────────────────────────────────────────────

def predict_for_ticker(
    ticker: str,
    interval: str = "1h",
    news_data: Optional[dict] = None,
    x_data: Optional[dict] = None,
    latest_patterns: Optional[List[dict]] = None,
    earnings_events: Optional[List[dict]] = None,
) -> dict:
    """
    Run full ensemble inference for one ticker.

    Parameters
    ----------
    ticker          : e.g. "AAPL"
    interval        : "1h" | "1d" | "1wk"
    news_data       : Aggregated news sentiment dict (or None → neutral defaults)
    x_data          : Aggregated X/Twitter sentiment dict (or None → neutral defaults)
    latest_patterns : List of pattern dicts newest-first (auto-fetched from DB if None)
    earnings_events : Historical + upcoming earnings dates (auto-fetched via yfinance if None)

    Returns
    -------
    {
        "verdict": "Positive" | "Neutral" | "Negative",
        "probabilities": {"positive": float, "neutral": float, "negative": float},
        "sub_scores": {
            "context":      {"negative": float, "neutral": float, "positive": float},
            "sentiment":    {"news_score": float, "x_score": float, "combined_score": float},
            "fundamentals": {"positive": float, "neutral": float, "negative": float},
        }
    }
    """
    ensemble = _get_ensemble(interval)

    if latest_patterns is None:
        latest_patterns = _fetch_latest_patterns(ticker, interval)

    ohlcv_df = _fetch_ohlcv(ticker, interval)

    # Auto-fetch live sentiment when not provided by caller
    if news_data is None:
        news_data = _fetch_live_news_data(ticker)
    if x_data is None:
        x_data = _fetch_live_x_data(ticker)

    # ── Feature extraction ────────────────────────────────────────────────────
    ctx_proba  = get_context_proba(latest_patterns, ohlcv_df, interval)
    # Pass ticker so bridge prefers agent_scores DB rows when available,
    # falling back to the VADER-derived news_data/x_data otherwise.
    sent_feats = get_sentiment_features(news_data, x_data, ticker=ticker)

    # Build metrics_data for financial ratio features
    fin_metrics  = _fetch_live_financial_metrics(ticker)
    risk_score   = _fetch_live_qualitative_risk(ticker)
    metrics_data: Optional[dict] = None
    if fin_metrics is not None or risk_score is not None:
        metrics_data = dict(fin_metrics or {})
        if risk_score is not None:
            metrics_data["qualitative_risk_score"] = risk_score
        # Use latest close as current_price for analyst_upside_norm
        if ohlcv_df is not None and not ohlcv_df.empty:
            metrics_data["current_price"] = float(ohlcv_df["close"].iloc[-1])

    fund_feats = extract_fundamentals_features(
        reference_time=datetime.now(timezone.utc),
        earnings_events=earnings_events or [],
        metrics_data=metrics_data,
    )

    X_ctx  = pd.DataFrame([{
        "ctx_prob_neg": float(ctx_proba[0]),
        "ctx_prob_neu": float(ctx_proba[1]),
        "ctx_prob_pos": float(ctx_proba[2]),
    }])
    X_sent = pd.DataFrame([sent_feats])
    X_fund = pd.DataFrame([fund_feats]).fillna(0.0)

    return ensemble.predict_one(X_ctx, X_sent, X_fund)


# ── CLI smoke-test ────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import json
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    ticker   = sys.argv[1] if len(sys.argv) > 1 else "AAPL"
    interval = sys.argv[2] if len(sys.argv) > 2 else "1h"
    result   = predict_for_ticker(ticker, interval)
    print(json.dumps(result, indent=2))
