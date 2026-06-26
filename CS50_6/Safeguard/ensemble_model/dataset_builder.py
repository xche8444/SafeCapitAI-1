"""
ensemble_model/dataset_builder.py

Simplified dataset builder for the new ensemble architecture.

For each detected_pattern row it collects:
  X_ctx  (N, 3)  — predict_proba from pre-trained context_predictor
  X_sent (N, 5)  — sentiment features (news + X/Twitter)
  X_fund (N, 16) — fundamentals features (8 calendar/event + 8 financial ratios)
  y      (N,)    — forward-return label: 0=positive, 1=neutral, 2=negative

The context_predictor is NOT retrained here — its predictions are used
directly as features for the meta-learner.

Run:
  python -m ensemble_model.dataset_builder --interval 1h
"""
from __future__ import annotations

import logging
import os
import time
from datetime import timezone
from typing import Optional, Tuple

import numpy as np
import pandas as pd

from .config import CLASS_TO_IDX, LABEL_FORWARD_BARS, LABEL_NEUTRAL_THRESHOLD
from .bridge import (CTX_FEATURE_COLS, SENT_FEATURE_COLS,
                     batch_get_context_proba, get_sentiment_features)
from .feature_extractor import FUNDAMENTALS_FEATURE_COLS, extract_fundamentals_features

logger = logging.getLogger(__name__)


# ── DB helpers ────────────────────────────────────────────────────────────────

def _main_conn():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from db.connection import get_connection
    return get_connection()


def _news_conn() -> Optional[object]:
    url = os.environ.get("DATABASE_URL_NEWS")
    if not url:
        return None
    try:
        import psycopg2
        return psycopg2.connect(url)
    except Exception as exc:
        logger.warning("News DB unavailable: %s", exc)
        return None


def _fetch_patterns(conn, interval: str, min_score: float) -> pd.DataFrame:
    sql = """
        SELECT id, ticker, pattern_name, pattern_family, direction,
               reference_time, score, base_score, model_confidence,
               trend_before, trend_after, duration_bars, context_label
        FROM detected_patterns
        WHERE time_interval = %s AND score IS NOT NULL AND score >= %s
        ORDER BY reference_time ASC
    """
    with conn.cursor() as cur:
        cur.execute(sql, (interval, min_score))
        cols = [d[0] for d in cur.description]
        return pd.DataFrame(cur.fetchall(), columns=cols)


def _fetch_ohlcv(conn, ticker: str, interval: str) -> pd.DataFrame:
    sql = """
        SELECT timestamp,
               open_price AS open, high_price AS high,
               low_price  AS low,  close_price AS close,
               volume
        FROM market_data
        WHERE ticker = %s AND time_interval = %s
        ORDER BY timestamp ASC
    """
    with conn.cursor() as cur:
        cur.execute(sql, (ticker, interval))
        cols = [d[0] for d in cur.description]
        df = pd.DataFrame(cur.fetchall(), columns=cols)
    if not df.empty:
        df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    return df


def _fetch_news_agg(nc, ticker: str, ref_time) -> Optional[dict]:
    if nc is None:
        return None
    # Read from news_store (permanent archive with 5 years of history) instead
    # of news_cache (rolling 60-day frontend view that gets auto-cleaned).
    for table in ("news_aggregate", "news_store"):
        try:
            sql = f"""
                SELECT avg_pos, avg_neg, total_score, article_count
                FROM {table}
                WHERE ticker = %s AND created_at <= %s
                ORDER BY created_at DESC LIMIT 1
            """
            with nc.cursor() as cur:
                cur.execute(sql, (ticker, ref_time))
                row = cur.fetchone()
            if row:
                return {
                    "avg_pos":       float(row[0] or 0.333),
                    "avg_neg":       float(row[1] or 0.333),
                    "total_score":   float(row[2] or 0.5),
                    "article_count": float(row[3] or 0),
                }
        except Exception:
            continue
    return None


def _fetch_x_agg(nc, ticker: str, ref_time) -> Optional[dict]:
    if nc is None:
        return None
    try:
        sql = """
            SELECT AVG(pos_prob), AVG(neg_prob), COUNT(*)
            FROM x_stock_posts
            WHERE ticker = %s
              AND created_at <= %s
              AND created_at >= %s - INTERVAL '48 hours'
        """
        with nc.cursor() as cur:
            cur.execute(sql, (ticker, ref_time, ref_time))
            row = cur.fetchone()
        if row and row[2] and int(row[2]) > 0:
            avg_pos = float(row[0] or 0.333)
            avg_neg = float(row[1] or 0.333)
            net     = float(np.clip((avg_pos - avg_neg) * 3.5, -1.0, 1.0))
            return {
                "avg_pos":     avg_pos,
                "avg_neg":     avg_neg,
                "total_score": (net + 1) / 2,
                "post_count":  int(row[2]),
            }
    except Exception:
        pass
    return None


# ── Financial ratio helpers ───────────────────────────────────────────────────

def _yfinance_target_price(ticker: str) -> Optional[float]:
    """Fallback: fetch analyst mean target price from yfinance (free, no API key)."""
    try:
        import yfinance as yf
        info = yf.Ticker(ticker).info
        val = info.get("targetMeanPrice") or info.get("targetMedianPrice")
        return float(val) if val is not None else None
    except Exception as exc:
        logger.debug("yfinance target price failed for %s: %s", ticker, exc)
    return None


def _fetch_financial_metrics(conn, ticker: str) -> Optional[dict]:
    """Fetch the most recent row from fundamentals_metrics for one ticker.

    If analyst_target_price is NULL in DB (Alpha Vantage free tier doesn't
    provide it), falls back to yfinance targetMeanPrice.
    """
    sql = """
        SELECT pe_ratio, roe, profit_margin, current_ratio,
               debt_to_equity, revenue_growth, analyst_target_price
        FROM fundamentals_metrics
        WHERE symbol = %s
        LIMIT 1
    """
    try:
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
        logger.warning("_fetch_financial_metrics failed for %s: %s", ticker, exc)
    return None


def _fetch_qualitative_risk(conn, ticker: str) -> Optional[float]:
    """Fetch the latest qualitative_risk_score from report_summaries for one ticker."""
    sql = """
        SELECT rs.qualitative_risk_score
        FROM report_summaries rs
        JOIN company_reports cr ON rs.report_id = cr.id
        WHERE cr.symbol = %s
        ORDER BY rs.updated_at DESC
        LIMIT 1
    """
    try:
        with conn.cursor() as cur:
            cur.execute(sql, (ticker,))
            row = cur.fetchone()
        if row and row[0] is not None:
            return float(row[0])
    except Exception as exc:
        logger.warning("_fetch_qualitative_risk failed for %s: %s", ticker, exc)
    return None


# ── yfinance point-in-time financial history (fixes look-ahead bias) ──────────

def _get_yf_val(df: pd.DataFrame, row_names: list, col) -> Optional[float]:
    """Safely extract one numeric value from a yfinance financial DataFrame."""
    for name in row_names:
        if name in df.index:
            try:
                val = df.loc[name, col]
                if pd.notna(val):
                    return float(val)
            except Exception:
                continue
    return None


def _fetch_yf_financial_history(ticker: str) -> Optional[pd.DataFrame]:
    """
    Fetch quarterly financial history from yfinance once per ticker.

    Returns a DataFrame indexed by quarter-end date (tz-naive) with columns:
        roe, profit_margin, current_ratio, debt_to_equity, revenue_growth, eps_ttm

    Each row represents what a model could have known AFTER that quarter's
    report was published — used by _lookup_financials_at() to eliminate
    look-ahead bias during training.
    """
    try:
        import yfinance as yf
        t   = yf.Ticker(ticker)
        inc = t.quarterly_income_stmt    # rows=metrics, cols=quarter dates
        bs  = t.quarterly_balance_sheet

        if inc is None or inc.empty:
            logger.warning("yfinance: no quarterly income stmt for %s", ticker)
            return None

        inc_cols = sorted(inc.columns)          # ascending chronological order
        bs_cols  = sorted(bs.columns) if (bs is not None and not bs.empty) else []

        records      = []
        rev_history  = []   # running list of quarterly revenues for YoY calc

        for i, dt in enumerate(inc_cols):
            rec = {"report_date": pd.Timestamp(dt).tz_localize(None)}

            ni  = _get_yf_val(inc, ["Net Income", "NetIncome",
                                     "Net Income Common Stockholders"], dt)
            rev = _get_yf_val(inc, ["Total Revenue", "TotalRevenue"], dt)
            rev_history.append(rev)

            # TTM = trailing-twelve-month sum of last 4 quarters
            ttm_slice = range(max(0, i - 3), i + 1)
            ni_ttm  = sum((_get_yf_val(inc, ["Net Income", "NetIncome",
                                              "Net Income Common Stockholders"],
                                        inc_cols[j]) or 0.0)
                          for j in ttm_slice)
            rev_ttm = sum((_get_yf_val(inc, ["Total Revenue", "TotalRevenue"],
                                        inc_cols[j]) or 0.0)
                          for j in ttm_slice)

            # Balance sheet: find nearest quarter ≤ income-stmt date
            eq = cr = de = None
            if bs_cols:
                bs_dt = max((d for d in bs_cols if d <= dt), default=None)
                if bs_dt is not None:
                    eq = _get_yf_val(bs, ["Stockholders Equity", "StockholdersEquity",
                                           "Common Stock Equity"], bs_dt)
                    ca = _get_yf_val(bs, ["Current Assets", "CurrentAssets"], bs_dt)
                    cl = _get_yf_val(bs, ["Current Liabilities",
                                           "CurrentLiabilities"], bs_dt)
                    td = _get_yf_val(bs, ["Total Debt", "TotalDebt",
                                           "Long Term Debt And Capital Lease Obligation",
                                           "Total Liabilities Net Minority Interest"],
                                      bs_dt)
                    if ca and cl and cl > 0:
                        cr = ca / cl
                    if td and eq and eq != 0:
                        de = td / abs(eq)

            rec["roe"]            = (ni_ttm / eq)      if eq and eq > 0 else None
            rec["profit_margin"]  = (ni_ttm / rev_ttm) if rev_ttm != 0 else None
            rec["current_ratio"]  = cr
            rec["debt_to_equity"] = de

            # YoY revenue growth: current quarter vs same quarter one year ago
            if i >= 4 and rev is not None and rev_history[i - 4] not in (None, 0):
                rec["revenue_growth"] = (rev - rev_history[i - 4]) / abs(rev_history[i - 4])
            else:
                rec["revenue_growth"] = None

            # EPS (TTM) for historical PE computation at inference time
            shares = _get_yf_val(inc, ["Basic Average Shares", "BasicAverageShares",
                                        "Diluted Average Shares",
                                        "DilutedAverageShares"], dt)
            rec["eps_ttm"] = (ni_ttm / shares) if shares and shares > 0 else None

            records.append(rec)

        if not records:
            return None

        df_hist = pd.DataFrame(records).set_index("report_date").sort_index()
        logger.info("yfinance fin history for %s: %d quarters", ticker, len(df_hist))
        return df_hist

    except Exception as exc:
        logger.warning("_fetch_yf_financial_history failed for %s: %s", ticker, exc)
        return None


def _lookup_financials_at(
    fin_hist:    Optional[pd.DataFrame],
    ref_ts:      "pd.Timestamp",
    close_price: float,
    db_fallback: Optional[dict] = None,
) -> dict:
    """
    Return point-in-time financial metrics available at ref_ts.

    Priority:
      1. Most recent yfinance quarterly snapshot whose report_date ≤ ref_ts
      2. DB snapshot (db_fallback) for any field still missing after step 1
      3. analyst_target_price always comes from db_fallback (no historical source)
      4. PE ratio: historical close / TTM EPS (from step 1); falls back to DB
    """
    result: dict = {}

    if fin_hist is not None and not fin_hist.empty:
        ref_naive = ref_ts.tz_localize(None) if ref_ts.tzinfo else ref_ts
        mask = fin_hist.index <= ref_naive
        if mask.any():
            row = fin_hist.loc[mask].iloc[-1]
            for col in ("roe", "profit_margin", "current_ratio",
                        "debt_to_equity", "revenue_growth"):
                val = row.get(col)
                if val is not None and pd.notna(val):
                    result[col] = float(val)

            # Historical PE = OHLCV close / TTM EPS
            eps_ttm = row.get("eps_ttm")
            if eps_ttm and pd.notna(eps_ttm) and abs(eps_ttm) > 1e-6 and close_price > 0:
                result["pe_ratio"] = float(close_price / abs(eps_ttm))

    # Fill any remaining gaps from DB snapshot
    if db_fallback:
        for key in ("pe_ratio", "roe", "profit_margin", "current_ratio",
                    "debt_to_equity", "revenue_growth", "analyst_target_price"):
            if key not in result and db_fallback.get(key) is not None:
                result[key] = float(db_fallback[key])

    result["current_price"] = close_price
    return result


def _fetch_yf_earnings_history(ticker: str) -> list:
    """
    Fetch historical + upcoming earnings dates from yfinance (free, ~2 years window).

    Returns list of dicts: {report_date, eps_estimate, eps_actual, symbol}.
    Used by extract_fundamentals_features() to compute:
      - days_to_next_earnings, earnings_in_7d, earnings_in_30d (future events)
      - eps_surprise, has_eps_actual (past events)
    """
    try:
        import yfinance as yf
        ed = yf.Ticker(ticker).earnings_dates
        if ed is None or ed.empty:
            return []
        records = []
        for dt, row in ed.iterrows():
            try:
                ts = pd.Timestamp(dt)
                report_date = (ts.tz_localize(None) if ts.tzinfo else ts).strftime("%Y-%m-%d")
            except Exception:
                report_date = str(dt)[:10]
            eps_est = row.get("EPS Estimate")
            eps_act = row.get("Reported EPS")
            records.append({
                "report_date":  report_date,
                "eps_estimate": float(eps_est) if eps_est is not None and pd.notna(eps_est) else None,
                "eps_actual":   float(eps_act) if eps_act is not None and pd.notna(eps_act) else None,
                "symbol":       ticker,
            })
        return records
    except Exception as exc:
        logger.warning("_fetch_yf_earnings_history failed for %s: %s", ticker, exc)
        return []


# ── Bulk news/X fetch + in-memory lookup (replaces N per-pattern SQL calls) ───

def _get_vader():
    """Singleton VaderModel — loaded once per process (NLTK, no GPU needed)."""
    if not hasattr(_get_vader, "_model"):
        from news_analysis.sentiment.vader_model import VaderModel
        _get_vader._model = VaderModel()
    return _get_vader._model


def _fetch_news_bulk(nc, ticker: str) -> pd.DataFrame:
    """
    Fetch news articles from news_store, score each with VADER.
    Returns DataFrame with columns: created_at, pos_prob, neg_prob
    (same interface as _fetch_x_bulk so _lookup_* functions are uniform).

    Reads news_store (permanent archive, ~5 years of history) — NOT
    news_cache, which only holds the last 60 days for the frontend.
    """
    if nc is None:
        return pd.DataFrame()
    try:
        # IMPORTANT: prefer published_at (when the article actually came out)
        # over fetched_at (when WE inserted the row). The legacy code used
        # the opposite COALESCE order, which made every historical article
        # appear to have "happened today" and broke point-in-time lookups
        # for training. fetched_at is only the fallback when published_at
        # is missing.
        sql = """
            SELECT COALESCE(published_at, fetched_at), title, content
            FROM news_store
            WHERE ticker = %s
            ORDER BY COALESCE(published_at, fetched_at) ASC
        """
        with nc.cursor() as cur:
            cur.execute(sql, (ticker,))
            rows = cur.fetchall()
        if not rows:
            return pd.DataFrame()
        model = _get_vader()
        records = []
        for ts, title, content in rows:
            text = (title or "") + ". " + (content or "")
            raw = model.score_text(text).get("raw_probs", {})
            if ts:
                _t = pd.Timestamp(ts)
                _t = _t.tz_convert("UTC") if _t.tzinfo else _t.tz_localize("UTC")
            else:
                _t = None
            records.append({
                "created_at": _t,
                "pos_prob":   raw.get("positive", 0.0),
                "neg_prob":   raw.get("negative", 0.0),
            })
        df = pd.DataFrame(records).dropna(subset=["created_at"])
        df["created_at"] = pd.to_datetime(df["created_at"], utc=True)
        return df
    except Exception as exc:
        logger.warning("_fetch_news_bulk failed for %s: %s", ticker, exc)
    return pd.DataFrame()


def _fetch_x_bulk(nc, ticker: str) -> pd.DataFrame:
    """
    Fetch X/Twitter posts from x_stock_posts, score each with VADER.
    Returns DataFrame with columns: created_at, pos_prob, neg_prob
    """
    if nc is None:
        return pd.DataFrame()
    try:
        sql = """
            SELECT created_at, clean_text
            FROM x_stock_posts
            WHERE ticker = %s
            ORDER BY created_at ASC
        """
        with nc.cursor() as cur:
            cur.execute(sql, (ticker,))
            rows = cur.fetchall()
        if not rows:
            return pd.DataFrame()
        model = _get_vader()
        records = []
        for ts, text in rows:
            raw = model.score_text(text or "").get("raw_probs", {})
            if ts:
                _t = pd.Timestamp(ts)
                _t = _t.tz_convert("UTC") if _t.tzinfo else _t.tz_localize("UTC")
            else:
                _t = None
            records.append({
                "created_at": _t,
                "pos_prob":   raw.get("positive", 0.0),
                "neg_prob":   raw.get("negative", 0.0),
            })
        df = pd.DataFrame(records).dropna(subset=["created_at"])
        df["created_at"] = pd.to_datetime(df["created_at"], utc=True)
        return df
    except Exception as exc:
        logger.warning("_fetch_x_bulk failed for %s: %s", ticker, exc)
    return pd.DataFrame()


def _lookup_news(news_df: pd.DataFrame, ref_ts: "pd.Timestamp") -> Optional[dict]:
    """
    Aggregate up to 10 most-recent articles at or before ref_ts.
    news_df has columns: created_at, pos_prob, neg_prob (from _fetch_news_bulk).
    """
    if news_df.empty:
        return None
    mask = news_df["created_at"] <= ref_ts
    if not mask.any():
        return None
    recent = news_df.loc[mask].tail(10)
    avg_pos = float(recent["pos_prob"].mean())
    avg_neg = float(recent["neg_prob"].mean())
    net     = float(np.clip((avg_pos - avg_neg) * 3.5, -1.0, 1.0))
    latest_ts = recent["created_at"].max()
    age_hours = max(0.0, (ref_ts - latest_ts).total_seconds() / 3600.0)
    return {
        "avg_pos":       avg_pos,
        "avg_neg":       avg_neg,
        "total_score":   (net + 1) / 2,
        "article_count": float(len(recent)),
        "age_hours":     float(age_hours),
    }


def _lookup_x(x_df: pd.DataFrame, ref_ts: "pd.Timestamp") -> Optional[dict]:
    """Aggregate X posts in the 48-hour window before ref_ts from an in-memory DataFrame."""
    if x_df.empty:
        return None
    window_start = ref_ts - pd.Timedelta(hours=48)
    subset = x_df[(x_df["created_at"] >= window_start) & (x_df["created_at"] <= ref_ts)]
    if subset.empty:
        return None
    avg_pos = float(subset["pos_prob"].mean() or 0.333)
    avg_neg = float(subset["neg_prob"].mean() or 0.333)
    net     = float(np.clip((avg_pos - avg_neg) * 3.5, -1.0, 1.0))
    latest_ts = subset["created_at"].max()
    age_hours = max(0.0, (ref_ts - latest_ts).total_seconds() / 3600.0)
    return {
        "avg_pos":     avg_pos,
        "avg_neg":     avg_neg,
        "total_score": (net + 1) / 2,
        "post_count":  len(subset),
        "age_hours":   float(age_hours),
    }


# ── Label computation ─────────────────────────────────────────────────────────

def _compute_label(ohlcv: pd.DataFrame, ref_idx: int, interval: str) -> tuple[Optional[int], Optional[float]]:
    """Returns (label, forward_return). Both None if not enough future bars."""
    fwd       = LABEL_FORWARD_BARS.get(interval, 5)
    threshold = LABEL_NEUTRAL_THRESHOLD.get(interval, 0.01)
    if ref_idx + fwd >= len(ohlcv):
        return None, None
    c_now = float(ohlcv["close"].iat[ref_idx])
    c_fwd = float(ohlcv["close"].iat[ref_idx + fwd])
    if c_now == 0:
        return None, None
    ret = (c_fwd - c_now) / c_now
    if ret > threshold:
        label = CLASS_TO_IDX["positive"]
    elif ret < -threshold:
        label = CLASS_TO_IDX["negative"]
    else:
        label = CLASS_TO_IDX["neutral"]
    return label, ret


# ── Per-ticker processor (shared by build_training_dataset + export_dataset) ──

def _process_ticker(
    ticker:       str,
    pat_list:     list,        # pattern dicts sorted by reference_time ASC
    ohlcv:        pd.DataFrame,
    nc,                        # news DB connection or None
    interval:     str,
    metrics_data: Optional[dict] = None,      # snapshot from fundamentals_metrics (DB fallback)
    risk_score:   Optional[float] = None,     # qualitative_risk_score from report_summaries
    fin_hist:     Optional[pd.DataFrame] = None,  # yfinance quarterly history (point-in-time)
    yf_earnings:  Optional[list] = None,          # yfinance earnings dates list
) -> tuple[list, list, list, list, list, list]:
    """
    Build feature rows for all labeled patterns of one ticker.

    Returns (ctx_rows, sent_rows, fund_rows, labels, future_returns) — five parallel lists.
    Each ctx_row is a dict with keys ctx_prob_neg/neu/pos + _reference_time.
    Returns five empty lists when no pattern can be labeled.
    """
    # PASS 1: compute forward-return labels + assemble context_predictor inputs
    valid:      list[tuple] = []   # (i, pat, ref_ts, ref_idx, label, fwd_ret)
    ctx_inputs: list[tuple] = []

    for i, pat in enumerate(pat_list):
        ref_ts = pd.Timestamp(pat["reference_time"])
        ref_ts = (ref_ts.tz_localize("UTC") if ref_ts.tzinfo is None
                  else ref_ts.tz_convert("UTC"))

        cands = np.where(ohlcv["timestamp"] <= ref_ts)[0]
        if len(cands) == 0:
            continue
        ref_idx = int(cands[-1])

        label, fwd_ret = _compute_label(ohlcv, ref_idx, interval)
        if label is None:
            continue

        window      = pat_list[max(0, i - 4): i + 1]
        window_rev  = list(reversed(window))
        ohlcv_slice = ohlcv.iloc[max(0, ref_idx - 59): ref_idx + 1]
        close_arr   = ohlcv_slice["close"].values.astype(float)
        vol_arr     = (ohlcv_slice["volume"].values.astype(float)
                       if "volume" in ohlcv_slice.columns else None)

        valid.append((i, pat, ref_ts, ref_idx, label, fwd_ret))
        ctx_inputs.append((window_rev, close_arr, vol_arr, len(close_arr) - 1))

    if not valid:
        return [], [], [], [], [], []

    # BATCH: one predict_proba call for all valid patterns in this ticker
    ctx_probas = batch_get_context_proba(ctx_inputs, interval)  # (n_valid, 3)

    # BULK: SQL queries for the whole ticker instead of N×K per-pattern queries
    news_df = _fetch_news_bulk(nc, ticker)
    x_df    = _fetch_x_bulk(nc, ticker)
    # Pre-fetch ALL agent_scores rows for this ticker so the per-pattern
    # bridge call can do in-memory lookup (1 query vs N queries — typically
    # 100-1000x speedup for training).
    from ensemble_model.bridge import fetch_agent_scores_for_ticker
    agent_df = fetch_agent_scores_for_ticker(ticker)

    # PASS 2: in-memory sentiment lookup + fundamentals (no more per-pattern SQL)
    ctx_rows_t:   list[dict]  = []
    sent_rows_t:  list[dict]  = []
    fund_rows_t:  list[dict]  = []
    labels_t:     list[int]   = []
    fwd_rets_t:   list[float] = []
    meta_rows_t:  list[dict]  = []
    n_valid      = len(valid)
    log_step     = max(1, n_valid // 5)   # log ~5 progress lines per ticker

    for row_i, (i, pat, ref_ts, ref_idx, label, fwd_ret) in enumerate(valid):
        if row_i % log_step == 0:
            logger.info("  %s  [%d/%d patterns]", ticker, row_i, n_valid)

        ref_time   = ref_ts.to_pydatetime()
        news_data  = _lookup_news(news_df, ref_ts)
        x_data     = _lookup_x(x_df, ref_ts)
        # Pass ticker + as_of + agent_df:
        # - as_of filters out agent_scores generated AFTER ref_time (no look-ahead)
        # - agent_df is the pre-fetched per-ticker bulk → in-memory lookup, no SQL
        sent_feats = get_sentiment_features(
            news_data, x_data,
            ticker=ticker, as_of=ref_time, agent_df=agent_df,
        )

        # Point-in-time financial metrics — eliminates look-ahead bias
        close_price = float(ohlcv["close"].iat[ref_idx])
        pit_metrics = _lookup_financials_at(fin_hist, ref_ts, close_price, db_fallback=metrics_data)
        if risk_score is not None:
            pit_metrics["qualitative_risk_score"] = risk_score

        earnings_events = yf_earnings if yf_earnings is not None else []
        fund_feats = extract_fundamentals_features(ref_time, earnings_events, metrics_data=pit_metrics)

        proba = ctx_probas[row_i]
        ctx_rows_t.append({
            "ctx_prob_neg":    float(proba[0]),
            "ctx_prob_neu":    float(proba[1]),
            "ctx_prob_pos":    float(proba[2]),
            "_reference_time": ref_ts,
        })
        sent_rows_t.append(sent_feats)
        fund_rows_t.append(fund_feats)
        labels_t.append(label)
        fwd_rets_t.append(float(fwd_ret))
        meta_rows_t.append({
            "ticker":         ticker,
            "reference_time": ref_ts,
            "pattern_id":     pat.get("id"),
            "pattern_name":   pat.get("pattern_name"),
            "pattern_family": pat.get("pattern_family"),
            "direction":      pat.get("direction"),
        })

    logger.info("  %s  done: %d/%d labeled", ticker, n_valid, len(pat_list))
    return ctx_rows_t, sent_rows_t, fund_rows_t, labels_t, fwd_rets_t, meta_rows_t


# ── Main entry point ──────────────────────────────────────────────────────────

def build_training_dataset(
    interval: str = "1h",
    min_score: float = 0.0,
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.Series, pd.Series]:
    """
    Build training dataset by querying detected_patterns + market_data + news DB.

    Returns
    -------
    X_ctx          : DataFrame (N, 3)  context_predictor probabilities
    X_sent         : DataFrame (N, 5)  sentiment features
    X_fund         : DataFrame (N, 13) fundamentals features
    y              : Series    (N,)    forward-return labels
    ref_times      : Series    (N,)    UTC reference_time per row
    future_returns : Series    (N,)    raw forward returns (used for backtest/IC)
    """
    conn = _main_conn()
    nc   = _news_conn()

    patterns = _fetch_patterns(conn, interval, min_score)
    if patterns.empty:
        logger.warning("No patterns found for interval=%s", interval)
        return pd.DataFrame(), pd.DataFrame(), pd.DataFrame(), pd.Series(dtype=int), pd.Series(dtype="datetime64[ns, UTC]"), pd.Series(dtype=float), pd.DataFrame()

    logger.info("Loaded %d pattern rows (interval=%s)", len(patterns), interval)

    ctx_rows, sent_rows, fund_rows, labels, fwd_rets, meta_rows = [], [], [], [], [], []
    ticker_groups = list(patterns.groupby("ticker"))
    n_tickers     = len(ticker_groups)
    nc_url        = os.environ.get("DATABASE_URL_NEWS")

    # ── Progress display (tqdm if available, else plain logging) ──────────────
    try:
        from tqdm import tqdm as _tqdm
        pbar = _tqdm(
            total=len(patterns),
            desc=f"dataset [{interval}]",
            unit="pat",
            dynamic_ncols=True,
        )
    except ImportError:
        pbar = None

    for t_idx, (ticker, grp) in enumerate(ticker_groups, 1):
        grp   = grp.sort_values("reference_time").reset_index(drop=True)
        n_pat = len(grp)

        # ── Reconnect main DB every ticker to avoid SSL timeout ───────────
        try:
            conn.close()
        except Exception:
            pass
        conn = _main_conn()

        # ── Reconnect news DB every ticker ────────────────────────────────
        if nc:
            try:
                nc.close()
            except Exception:
                pass
        nc = _news_conn() if nc_url else None

        ohlcv = _fetch_ohlcv(conn, ticker, interval)
        if ohlcv.empty:
            logger.warning("  No OHLCV for %s/%s — skipping", ticker, interval)
            if pbar:
                pbar.update(n_pat)
            else:
                logger.info("[%d/%d] %s — skipped (no OHLCV)", t_idx, n_tickers, ticker)
            continue

        pat_list     = grp.to_dict("records")
        metrics_data = _fetch_financial_metrics(conn, ticker)
        risk_score   = _fetch_qualitative_risk(conn, ticker)
        fin_hist     = _fetch_yf_financial_history(ticker)
        yf_earnings  = _fetch_yf_earnings_history(ticker)
        t0           = time.time()

        ctx_t, sent_t, fund_t, labels_t, frets_t, meta_t = _process_ticker(
            ticker, pat_list, ohlcv, nc, interval,
            metrics_data=metrics_data, risk_score=risk_score,
            fin_hist=fin_hist, yf_earnings=yf_earnings,
        )
        n_valid = len(labels_t)

        ctx_rows.extend(ctx_t)
        sent_rows.extend(sent_t)
        fund_rows.extend(fund_t)
        labels.extend(labels_t)
        fwd_rets.extend(frets_t)
        meta_rows.extend(meta_t)

        elapsed = time.time() - t0
        if pbar:
            pbar.update(n_pat)
            pbar.set_postfix({
                "ticker":  ticker,
                "labeled": f"{n_valid}/{n_pat}",
                "total":   len(labels),
            })
        else:
            logger.info("[%d/%d] %s — %d/%d labeled (%.1fs)",
                        t_idx, n_tickers, ticker, n_valid, n_pat, elapsed)

    if pbar:
        pbar.close()

    if nc:
        try:
            nc.close()
        except Exception:
            pass

    if not labels:
        logger.warning("Zero labeled samples — check DB contents.")
        return pd.DataFrame(), pd.DataFrame(), pd.DataFrame(), pd.Series(dtype=int), pd.Series(dtype="datetime64[ns, UTC]"), pd.Series(dtype=float), pd.DataFrame()

    ctx_df = pd.DataFrame(ctx_rows)
    ref_times = pd.Series(ctx_df["_reference_time"].values, name="reference_time")

    X_ctx          = ctx_df[CTX_FEATURE_COLS].fillna(1 / 3)
    X_sent         = pd.DataFrame(sent_rows, columns=SENT_FEATURE_COLS).fillna(0.5)
    X_fund         = pd.DataFrame(fund_rows, columns=FUNDAMENTALS_FEATURE_COLS).fillna(0.0)
    y              = pd.Series(labels, name="label", dtype=int)
    future_returns = pd.Series(fwd_rets, name="future_return", dtype=float)

    logger.info("Dataset ready: %d samples | dist: %s",
                len(y), y.value_counts().sort_index().to_dict())
    meta = pd.DataFrame(meta_rows)
    return X_ctx, X_sent, X_fund, y, ref_times, future_returns, meta


# ── CLI smoke-test ────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import argparse
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    p = argparse.ArgumentParser()
    p.add_argument("--interval", default="1h", choices=["1h", "1d", "1wk"])
    args = p.parse_args()
    Xc, Xs, Xf, y, rt, fr, meta = build_training_dataset(interval=args.interval)
    print(f"X_ctx  : {Xc.shape}")
    print(f"X_sent : {Xs.shape}")
    print(f"X_fund : {Xf.shape}")
    print(f"y dist : {y.value_counts().sort_index().to_dict()}")
    print(f"meta   : {meta.shape}")
    print(f"time range: {rt.min()} → {rt.max()}")
