"""
ensemble_model/bridge.py

Thin wrappers that call existing Safeguard models so the ensemble
can reuse them without retraining.

  get_context_proba(patterns, ohlcv_df, interval) -> np.ndarray[3]
      Calls the pre-trained context_predictor_{interval}.pkl and returns
      [P(Negative), P(Neutral), P(Positive)].

  get_sentiment_features(news_data, x_data) -> dict[str, float]
      Converts VADER/FinBERT aggregate dicts to 5 numeric features.
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent))

logger = logging.getLogger(__name__)

_UNIFORM_PRIOR = np.array([1 / 3, 1 / 3, 1 / 3], dtype=float)

SENT_FEATURE_COLS = [
    "news_score",
    "news_diff",
    "news_article_count",
    "news_age_hours",
    "has_news",
    "x_score",
    "x_diff",
    "x_post_count",
    "x_age_hours",
    "has_x",
    "combined_score",
    "sentiment_coverage",
]
CTX_FEATURE_COLS  = ["ctx_prob_neg", "ctx_prob_neu", "ctx_prob_pos"]

_UNIFORM_3 = np.array([1 / 3, 1 / 3, 1 / 3], dtype=float)


# ── Context predictor bridge ──────────────────────────────────────────────────

def get_context_proba(
    patterns: List[dict],
    ohlcv_df: Optional[Any] = None,
    interval: str = "1h",
) -> np.ndarray:
    """
    Call the pre-trained context_predictor for `interval` and return
    [P(Negative), P(Neutral), P(Positive)].
    Falls back to uniform [1/3, 1/3, 1/3] when model unavailable.

    patterns  : List of pattern dicts, newest-first (same convention as
                predict_context in context_predictor.py).
    ohlcv_df  : Optional OHLCV DataFrame with columns close/volume, sorted
                ascending by timestamp. Used to compute price context features.
    """
    try:
        from pipeline.context_predictor import predict_context_proba

        close_arr = vol_arr = ref_idx = None
        if ohlcv_df is not None and len(ohlcv_df) > 1:
            close_arr = ohlcv_df["close"].values.astype(float)
            if "volume" in ohlcv_df.columns:
                vol_arr = ohlcv_df["volume"].values.astype(float)
            ref_idx = len(close_arr) - 1

        proba = predict_context_proba(patterns, close_arr, vol_arr, ref_idx, interval)
        if proba is not None:
            return np.asarray(proba, dtype=float)
    except Exception as exc:
        logger.debug("get_context_proba failed (%s): %s", interval, exc)

    return _UNIFORM_PRIOR.copy()


def batch_get_context_proba(
    inputs: list,
    interval: str = "1h",
) -> np.ndarray:
    """
    Batch version — build all feature vectors then call predict_proba once.

    inputs : list of (patterns, close_arr, vol_arr, ref_idx) tuples.
    Returns: np.ndarray shape (N, 3).  Failed rows keep uniform prior.
    """
    N = len(inputs)
    if N == 0:
        return np.empty((0, 3), dtype=float)
    try:
        from pipeline.context_predictor import batch_predict_context_proba
        return batch_predict_context_proba(inputs, interval)
    except Exception as exc:
        logger.debug("batch_get_context_proba failed (%s): %s", interval, exc)
        return np.tile(_UNIFORM_3, (N, 1))


# ── Sentiment bridge ──────────────────────────────────────────────────────────

def _try_load_agent_features(ticker: str, as_of: Optional[Any] = None) -> Optional[Dict[str, float]]:
    """Load most-recent agent_scores rows for this ticker; return the 12-feature dict.

    Returns None if no agent rows exist (caller falls back to VADER path).
    Keeps the same feature column names as VADER output so the meta_learner
    sees a uniform input contract. The `x_*` columns are reused for the
    consolidated social signal (reddit + stocktwits) now that X is dropped.

    Parameters
    ----------
    ticker : str
    as_of  : datetime | pandas.Timestamp | None
        If provided, only consider agent_scores whose window_end <= as_of.
        Critical for training: prevents look-ahead bias by ensuring each
        historical sample only sees agent scores that were generated
        BEFORE that sample's reference time.
        If None (live inference), use the latest available.
    """
    import os
    try:
        import psycopg2
    except ImportError:
        return None
    url = os.getenv("DATABASE_URL_NEWS")
    if not url:
        return None
    try:
        conn = psycopg2.connect(url)
    except Exception as exc:
        logger.debug("[bridge] agent DB connect failed: %s", exc)
        return None

    # Normalize as_of to a Python datetime if provided.
    cutoff = None
    if as_of is not None:
        try:
            import pandas as pd
            if isinstance(as_of, pd.Timestamp):
                cutoff = as_of.to_pydatetime()
            else:
                cutoff = as_of
        except Exception:
            cutoff = as_of

    try:
        cur = conn.cursor()
        if cutoff is not None:
            # Point-in-time: only scores generated at or before `cutoff`
            cur.execute(
                """
                SELECT DISTINCT ON (source_type)
                       source_type, score, confidence, sample_count, scored_at
                FROM agent_scores
                WHERE ticker = %s
                  AND source_type IN ('news', 'social')
                  AND window_end <= %s
                ORDER BY source_type, scored_at DESC
                """,
                (ticker, cutoff),
            )
        else:
            cur.execute(
                """
                SELECT DISTINCT ON (source_type)
                       source_type, score, confidence, sample_count, scored_at
                FROM agent_scores
                WHERE ticker = %s AND source_type IN ('news', 'social')
                ORDER BY source_type, scored_at DESC
                """,
                (ticker,),
            )
        rows = cur.fetchall()
        cur.close()
    finally:
        conn.close()

    if not rows:
        return None

    from datetime import datetime, timezone
    now = datetime.now(timezone.utc)

    def _to_legacy(score: float) -> float:
        # agent score in [-1, 1] -> legacy score in [0, 1]
        return (float(score) + 1.0) / 2.0

    news_score = 0.5
    news_diff = 0.0
    news_count = 0.0
    news_age_hours = 999.0
    has_news = 0.0
    x_score = 0.5
    x_diff = 0.0
    x_count = 0.0
    x_age_hours = 999.0
    has_x = 0.0

    for source_type, score, confidence, sample_count, scored_at in rows:
        score = float(score)
        confidence = float(confidence) if confidence is not None else 0.5
        sample_count = int(sample_count or 0)
        age_h = ((now - scored_at).total_seconds() / 3600.0) if scored_at else 999.0
        if source_type == "news":
            news_score = _to_legacy(score)
            news_diff = score * confidence   # signed, magnitude carries confidence
            news_count = float(sample_count)
            news_age_hours = age_h
            has_news = 1.0
        elif source_type == "social":
            x_score = _to_legacy(score)
            x_diff = score * confidence
            x_count = float(sample_count)
            x_age_hours = age_h
            has_x = 1.0

    if has_news == 0.0 and has_x == 0.0:
        return None

    news_w = 0.6 if has_news else 0.0
    x_w = 0.4 if has_x else 0.0
    total_w = news_w + x_w
    combined = (news_w * news_score + x_w * x_score) / total_w if total_w > 0 else 0.5

    return {
        "news_score":         news_score,
        "news_diff":          news_diff,
        "news_article_count": news_count,
        "news_age_hours":     news_age_hours,
        "has_news":           has_news,
        "x_score":            x_score,
        "x_diff":             x_diff,
        "x_post_count":       x_count,
        "x_age_hours":        x_age_hours,
        "has_x":              has_x,
        "combined_score":     combined,
        "sentiment_coverage": (has_news + has_x) / 2.0,
    }


# ── Bulk-prefetch optimization for training ──────────────────────────────────
#
# When dataset_builder iterates over thousands of historical patterns for
# one ticker, calling _try_load_agent_features per pattern means thousands
# of network roundtrips. fetch_agent_scores_for_ticker() pulls ALL agent
# scores for a ticker in ONE query; lookup_agent_features_from_df() then
# does in-memory point-in-time filtering. ~1000x speedup for training.

def fetch_agent_scores_for_ticker(ticker: str):
    """One-shot bulk fetch of all agent_scores rows for one ticker.

    Returns a pandas DataFrame with columns:
      source_type, score, confidence, sample_count, window_end, scored_at
    Empty DataFrame if no rows or DB unavailable.
    """
    import os
    try:
        import pandas as pd
        import psycopg2
    except ImportError:
        import pandas as pd
        return pd.DataFrame()
    url = os.getenv("DATABASE_URL_NEWS")
    if not url:
        return pd.DataFrame()
    try:
        conn = psycopg2.connect(url)
    except Exception as exc:
        logger.debug("[bridge] bulk agent fetch connect failed: %s", exc)
        return pd.DataFrame()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT source_type, score, confidence, sample_count, window_end, scored_at
            FROM agent_scores
            WHERE ticker = %s AND source_type IN ('news', 'social')
            ORDER BY scored_at DESC
            """,
            (ticker,),
        )
        rows = cur.fetchall()
        cur.close()
    finally:
        conn.close()
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows, columns=[
        "source_type", "score", "confidence", "sample_count",
        "window_end", "scored_at",
    ])
    # Coerce numerics
    df["score"] = df["score"].astype(float)
    df["confidence"] = df["confidence"].astype(float)
    df["sample_count"] = df["sample_count"].fillna(0).astype(int)
    df["window_end"] = pd.to_datetime(df["window_end"], utc=True)
    df["scored_at"] = pd.to_datetime(df["scored_at"], utc=True)
    return df


def _agent_features_from_df(agent_df, as_of: Optional[Any]) -> Optional[Dict[str, float]]:
    """In-memory equivalent of _try_load_agent_features using a pre-fetched DataFrame."""
    if agent_df is None or len(agent_df) == 0:
        return None
    try:
        import pandas as pd
    except ImportError:
        return None

    # Apply point-in-time filter
    if as_of is not None:
        cutoff = as_of
        if isinstance(cutoff, pd.Timestamp):
            cutoff_ts = cutoff
        else:
            cutoff_ts = pd.Timestamp(cutoff)
        if cutoff_ts.tzinfo is None:
            cutoff_ts = cutoff_ts.tz_localize("UTC")
        filtered = agent_df[agent_df["window_end"] <= cutoff_ts]
    else:
        filtered = agent_df

    if len(filtered) == 0:
        return None

    # DISTINCT ON (source_type) ORDER BY scored_at DESC
    latest = (
        filtered.sort_values("scored_at", ascending=False)
                .drop_duplicates("source_type", keep="first")
    )
    if len(latest) == 0:
        return None

    from datetime import datetime, timezone
    now = datetime.now(timezone.utc)

    def _to_legacy(s: float) -> float:
        return (float(s) + 1.0) / 2.0

    news_score = 0.5
    news_diff = 0.0
    news_count = 0.0
    news_age_hours = 999.0
    has_news = 0.0
    x_score = 0.5
    x_diff = 0.0
    x_count = 0.0
    x_age_hours = 999.0
    has_x = 0.0

    for _, row in latest.iterrows():
        score = float(row["score"])
        confidence = float(row["confidence"]) if row["confidence"] is not None else 0.5
        sample_count = int(row["sample_count"] or 0)
        scored_at = row["scored_at"]
        age_h = ((now - scored_at.to_pydatetime()).total_seconds() / 3600.0
                 if pd.notna(scored_at) else 999.0)
        if row["source_type"] == "news":
            news_score = _to_legacy(score)
            news_diff = score * confidence
            news_count = float(sample_count)
            news_age_hours = age_h
            has_news = 1.0
        elif row["source_type"] == "social":
            x_score = _to_legacy(score)
            x_diff = score * confidence
            x_count = float(sample_count)
            x_age_hours = age_h
            has_x = 1.0

    if has_news == 0.0 and has_x == 0.0:
        return None

    news_w = 0.6 if has_news else 0.0
    x_w = 0.4 if has_x else 0.0
    total_w = news_w + x_w
    combined = (news_w * news_score + x_w * x_score) / total_w if total_w > 0 else 0.5

    return {
        "news_score":         news_score,
        "news_diff":          news_diff,
        "news_article_count": news_count,
        "news_age_hours":     news_age_hours,
        "has_news":           has_news,
        "x_score":            x_score,
        "x_diff":             x_diff,
        "x_post_count":       x_count,
        "x_age_hours":        x_age_hours,
        "has_x":              has_x,
        "combined_score":     combined,
        "sentiment_coverage": (has_news + has_x) / 2.0,
    }


def get_sentiment_features(
    news_data: Optional[Dict[str, Any]] = None,
    x_data: Optional[Dict[str, Any]] = None,
    ticker: Optional[str] = None,
    prefer_agent: bool = True,
    as_of: Optional[Any] = None,
    agent_df: Optional[Any] = None,
) -> Dict[str, float]:
    """
    Convert news and X/Twitter aggregate dicts to 5 numeric features.
    Always returns finite values — missing data falls back to neutral defaults.

    Returns dict with keys: news_score, news_diff, x_score, x_diff,
                            combined_score

    When `ticker` is provided and `prefer_agent=True` (default), this first
    tries to read agent_scores from the DB and uses those if available.
    Falls back to the legacy VADER-derived path otherwise. The feature
    column names are identical in both paths so the meta_learner is
    unaffected by the switch.

    Parameters
    ----------
    as_of : datetime | None
        For training/historical replay: only use agent_scores generated at
        or before this timestamp (prevents look-ahead bias). Live inference
        should leave this as None to use the most recent score.
    """
    if ticker and prefer_agent:
        # Fast path: caller pre-fetched the ticker's agent_scores into a DataFrame
        # (training loop in dataset_builder uses this to avoid per-pattern SQL).
        if agent_df is not None:
            agent_features = _agent_features_from_df(agent_df, as_of=as_of)
            if agent_features is not None:
                return agent_features
        else:
            # Live inference path: single SQL query
            agent_features = _try_load_agent_features(ticker, as_of=as_of)
            if agent_features is not None:
                return agent_features

    news_score = 0.5
    news_diff  = 0.0
    x_score    = 0.5
    x_diff     = 0.0
    news_count = 0.0
    x_count    = 0.0
    news_age_hours = 999.0
    x_age_hours    = 999.0

    if news_data:
        news_score = float(news_data.get("total_score", 0.5))
        avg_pos    = float(news_data.get("avg_pos", 0.333))
        avg_neg    = float(news_data.get("avg_neg", 0.333))
        news_diff  = avg_pos - avg_neg
        news_count = float(news_data.get("article_count", 0))
        news_age_hours = float(news_data.get("age_hours", news_age_hours))

    if x_data:
        x_score = float(x_data.get("total_score", 0.5))
        avg_pos  = float(x_data.get("avg_pos", 0.333))
        avg_neg  = float(x_data.get("avg_neg", 0.333))
        x_diff   = avg_pos - avg_neg
        x_count  = float(x_data.get("post_count", 0))
        x_age_hours = float(x_data.get("age_hours", x_age_hours))

    news_w  = 0.6 if news_count > 0 else 0.0
    x_w     = 0.4 if x_count    > 0 else 0.0
    total_w = news_w + x_w
    combined = (news_w * news_score + x_w * x_score) / total_w if total_w > 0 else 0.5
    has_news = 1.0 if news_count > 0 else 0.0
    has_x    = 1.0 if x_count > 0 else 0.0

    return {
        "news_score":         news_score,
        "news_diff":          news_diff,
        "news_article_count": news_count,
        "news_age_hours":     news_age_hours,
        "has_news":           has_news,
        "x_score":            x_score,
        "x_diff":             x_diff,
        "x_post_count":       x_count,
        "x_age_hours":        x_age_hours,
        "has_x":              has_x,
        "combined_score":     combined,
        "sentiment_coverage": (has_news + has_x) / 2.0,
    }
