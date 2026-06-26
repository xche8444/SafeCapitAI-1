"""
ensemble_model/feature_extractor.py

Stateless functions that turn raw DB records / API responses into flat
feature dicts for each of the three sub-models.

All functions return Dict[str, float] — no NaN, no None values.
Missing values are filled with domain-appropriate defaults so that the
caller can safely do pd.DataFrame([feats]).
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, Optional

import numpy as np
import pandas as pd

from .config import (
    CONTEXT_ENC, DEFAULT_FUNDAMENTALS, DEFAULT_SENTIMENT,
    DIR_ENC, FAMILY_ENC, TREND_ENC,
)

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════════════
# Shared market-indicator helpers (mirrors pipeline/boost_model.py)
# ═══════════════════════════════════════════════════════════════════════════

def _rsi(close: np.ndarray, period: int = 14) -> float:
    if len(close) < period + 1:
        return 50.0
    deltas = np.diff(close[-(period + 1):].astype(float))
    gains = np.where(deltas > 0, deltas, 0.0)
    losses = np.where(deltas < 0, -deltas, 0.0)
    avg_gain = gains.mean()
    avg_loss = losses.mean()
    if avg_loss == 0:
        return 100.0
    return float(100.0 - 100.0 / (1.0 + avg_gain / avg_loss))


def _rsi_delta(close: np.ndarray, lookback: int = 5, period: int = 14) -> float:
    """RSI change over the last `lookback` bars — measures momentum shift."""
    if len(close) < period + lookback + 1:
        return 0.0
    rsi_now = _rsi(close, period)
    rsi_prev = _rsi(close[:-lookback], period)
    return float(rsi_now - rsi_prev)


def _atr_pct(df: pd.DataFrame, period: int = 14) -> float:
    """ATR(14) / close[-1] — normalised volatility measure."""
    if len(df) < period + 1:
        return 0.0
    high = df["high"].values.astype(float)
    low = df["low"].values.astype(float)
    close = df["close"].values.astype(float)
    tr = np.maximum(
        high[1:] - low[1:],
        np.maximum(np.abs(high[1:] - close[:-1]), np.abs(low[1:] - close[:-1])),
    )
    atr = float(tr[-period:].mean())
    ref = float(close[-1])
    return atr / ref if ref > 0 else 0.0


def _macd_hist(close: np.ndarray, fast: int = 12, slow: int = 26, signal: int = 9) -> float:
    """(MACD line - signal line) / close[-1] — normalised histogram."""
    if len(close) < slow + signal:
        return 0.0
    c = pd.Series(close.astype(float))
    ema_f = c.ewm(span=fast, adjust=False).mean().values
    ema_s = c.ewm(span=slow, adjust=False).mean().values
    macd_line = ema_f - ema_s
    sig_line = pd.Series(macd_line).ewm(span=signal, adjust=False).mean().values
    hist = float(macd_line[-1] - sig_line[-1])
    ref = float(close[-1])
    return hist / ref if ref > 0 else 0.0


def _price_change_pct(close: np.ndarray, window: int = 10) -> float:
    if len(close) < window + 1:
        return 0.0
    return float((close[-1] - close[-window - 1]) / close[-window - 1])


def _volume_ratio(volume: np.ndarray, window: int = 20) -> float:
    if len(volume) < window + 1:
        return 1.0
    mean = float(volume[-window - 1:-1].mean())
    return float(volume[-1] / mean) if mean > 0 else 1.0


# ═══════════════════════════════════════════════════════════════════════════
# 1. TECHNICAL FEATURES
#    Source: detected_patterns row + OHLCV slice + optional context row
# ═══════════════════════════════════════════════════════════════════════════

TECHNICAL_FEATURE_COLS = [
    # --- Pattern-level ---
    "pattern_score",       # final (boosted) score [0.4, 1.0]
    "base_score",          # pre-boost rule-based score
    "model_confidence",    # ML boost confidence [0, 1]
    "boost_delta",         # pattern_score - base_score
    "direction_enc",       # bullish=1 / neutral=0 / bearish=-1
    "family_enc",          # chart=3 / harmonic=2 / candlestick=1
    "trend_before_enc",    # up=1 / flat=0 / down=-1
    "duration_bars",
    "pattern_context_enc", # context_label encoded: Positive=1 / Neutral=0 / Negative=-1
    # --- Market indicators at reference_time ---
    "rsi",
    "rsi_delta",
    "macd_hist",
    "atr_pct",
    "price_change_10",
    "volume_ratio",
    # --- Context from pattern_context_last5 ---
    "overall_ctx_enc",     # overall_technical_context encoded
    "ctx_bullish_count",   # number of bullish patterns in last 5
    "ctx_bearish_count",
]


def extract_technical_features(
    row: Dict[str, Any],
    ohlcv_df: Optional[pd.DataFrame],
    context_row: Optional[Dict[str, Any]] = None,
) -> Dict[str, float]:
    """
    Build technical feature dict for one detected_patterns record.

    Parameters
    ----------
    row         : detected_patterns record (dict); must have at minimum 'score'.
    ohlcv_df    : OHLCV DataFrame sorted ascending, ending at reference_time.
                  Columns: open, high, low, close, volume.
    context_row : pattern_context_last5 record (dict), optional.
    """
    f: Dict[str, float] = {}

    score = float(row.get("score") or 0.5)
    base = float(row.get("base_score") or score)
    f["pattern_score"]       = score
    f["base_score"]          = base
    f["model_confidence"]    = float(row.get("model_confidence") or 0.5)
    f["boost_delta"]         = score - base
    f["direction_enc"]       = float(DIR_ENC.get(str(row.get("direction", "neutral")).lower(), 0))
    f["family_enc"]          = float(FAMILY_ENC.get(str(row.get("pattern_family", "candlestick")).lower(), 1))
    f["trend_before_enc"]    = float(TREND_ENC.get(str(row.get("trend_before", "flat")).lower(), 0))
    f["duration_bars"]       = float(row.get("duration_bars") or 1)
    f["pattern_context_enc"] = float(CONTEXT_ENC.get(str(row.get("context_label", "Neutral")), 0))

    # Market indicators
    if ohlcv_df is not None and len(ohlcv_df) >= 2:
        close = ohlcv_df["close"].values.astype(float)
        f["rsi"]             = _rsi(close)
        f["rsi_delta"]       = _rsi_delta(close)
        f["macd_hist"]       = _macd_hist(close)
        f["atr_pct"]         = _atr_pct(ohlcv_df)
        f["price_change_10"] = _price_change_pct(close, window=10)
        vol = ohlcv_df.get("volume", ohlcv_df.get("Volume"))
        f["volume_ratio"]    = _volume_ratio(vol.values.astype(float)) if vol is not None else 1.0
    else:
        f["rsi"]             = 50.0
        f["rsi_delta"]       = 0.0
        f["macd_hist"]       = 0.0
        f["atr_pct"]         = 0.0
        f["price_change_10"] = 0.0
        f["volume_ratio"]    = 1.0

    # Context window (last-5 patterns)
    if context_row:
        f["overall_ctx_enc"]   = float(CONTEXT_ENC.get(str(context_row.get("overall_technical_context", "Neutral")), 0))
        dirs = [context_row.get(f"direction_{i}") for i in range(1, 6)]
        dirs = [d for d in dirs if d]
        f["ctx_bullish_count"] = float(sum(1 for d in dirs if str(d).lower() == "bullish"))
        f["ctx_bearish_count"] = float(sum(1 for d in dirs if str(d).lower() == "bearish"))
    else:
        f["overall_ctx_enc"]   = 0.0
        f["ctx_bullish_count"] = 0.0
        f["ctx_bearish_count"] = 0.0

    return f


# ═══════════════════════════════════════════════════════════════════════════
# 2. SENTIMENT FEATURES
#    Source: news_analysis/aggregator.py output + X/Twitter aggregate
# ═══════════════════════════════════════════════════════════════════════════

SENTIMENT_FEATURE_COLS = [
    "news_score",          # [0, 1] from news_analysis/aggregator.py
    "news_avg_pos",        # mean positive raw_prob across articles
    "news_avg_neg",
    "news_avg_neu",
    "news_article_count",
    "news_pos_neg_diff",   # avg_pos - avg_neg (directional signal)
    "x_score",
    "x_avg_pos",
    "x_avg_neg",
    "x_avg_neu",
    "x_post_count",
    "x_pos_neg_diff",
    "combined_score",      # weighted blend: 0.6×news + 0.4×x (weight=0 if no data)
]


def extract_sentiment_features(
    news_data: Optional[Dict[str, Any]],
    x_data: Optional[Dict[str, Any]],
) -> Dict[str, float]:
    """
    Build sentiment feature dict.

    Parameters
    ----------
    news_data : Output of news_analysis/aggregator.py — expects keys:
                total_score, avg_pos, avg_neg, avg_neu, article_count
    x_data    : Aggregate of X/Twitter posts — expects keys:
                total_score, avg_pos, avg_neg, avg_neu, post_count
    """
    f: Dict[str, float] = dict(DEFAULT_SENTIMENT)  # start from safe defaults

    if news_data:
        f["news_score"]        = float(news_data.get("total_score", 0.5))
        f["news_avg_pos"]      = float(news_data.get("avg_pos", 0.333))
        f["news_avg_neg"]      = float(news_data.get("avg_neg", 0.333))
        f["news_avg_neu"]      = float(news_data.get("avg_neu", 0.334))
        f["news_article_count"]= float(news_data.get("article_count", 0))
        f["news_pos_neg_diff"] = f["news_avg_pos"] - f["news_avg_neg"]

    if x_data:
        f["x_score"]           = float(x_data.get("total_score", 0.5))
        f["x_avg_pos"]         = float(x_data.get("avg_pos", 0.333))
        f["x_avg_neg"]         = float(x_data.get("avg_neg", 0.333))
        f["x_avg_neu"]         = float(x_data.get("avg_neu", 0.334))
        f["x_post_count"]      = float(x_data.get("post_count", 0))
        f["x_pos_neg_diff"]    = f["x_avg_pos"] - f["x_avg_neg"]

    # Weighted combination (only count sources that actually have data)
    news_w = 0.6 if f["news_article_count"] > 0 else 0.0
    x_w    = 0.4 if f["x_post_count"] > 0 else 0.0
    total_w = news_w + x_w
    if total_w > 0:
        f["combined_score"] = (news_w * f["news_score"] + x_w * f["x_score"]) / total_w
    else:
        f["combined_score"] = 0.5

    return f


# ═══════════════════════════════════════════════════════════════════════════
# 3. FUNDAMENTALS FEATURES
#    Source: Finnhub earnings + economic calendar
# ═══════════════════════════════════════════════════════════════════════════

FUNDAMENTALS_FEATURE_COLS = [
    # ── Calendar / event features (5) ─────────────────────────────────────
    "days_to_next_earnings",      # calendar days until next report (cap 365)
    "earnings_in_7d",             # binary: earnings within 7 days
    "earnings_in_30d",            # binary: earnings within 30 days
    "eps_surprise",               # (actual - estimate) / |estimate| — most recent
    "has_eps_actual",             # binary: actual EPS available (post-announcement)
    # ── Financial ratio features — normalised to [0, 1] (8) ──────────────
    "pe_ratio_norm",              # clip(pe, 0, 100) / 100
    "roe_norm",                   # (clip(roe, -0.5, 1.0) + 0.5) / 1.5
    "profit_margin_norm",         # (clip(pm, -0.5, 0.5) + 0.5) / 1.0
    "current_ratio_norm",         # clip(cr, 0, 5) / 5
    "debt_to_equity_norm",        # clip(de, 0, 5) / 5
    "revenue_growth_norm",        # (clip(rg, -0.5, 1.0) + 0.5) / 1.5
    "analyst_upside_norm",        # (clip((target-price)/price, -0.5, 1.0)+0.5)/1.5
    "qualitative_risk_norm",      # clip(risk_score, 0, 10) / 10
]


def extract_fundamentals_features(
    reference_time: datetime,
    earnings_events: list,
    metrics_data: Optional[Dict[str, Any]] = None,
) -> Dict[str, float]:
    """
    Build fundamentals feature dict relative to reference_time.

    Parameters
    ----------
    reference_time  : The pattern's reference_time (timezone-aware UTC preferred).
    earnings_events : List of dicts — keys:
                      report_date (YYYY-MM-DD), eps_estimate, eps_actual, symbol.
    metrics_data    : Dict of financial metrics — keys: pe_ratio, roe,
                      profit_margin, current_ratio, debt_to_equity,
                      revenue_growth, analyst_target_price, current_price,
                      qualitative_risk_score.
    """
    f: Dict[str, float] = dict(DEFAULT_FUNDAMENTALS)

    if hasattr(reference_time, "date"):
        ref_date = reference_time.date()
    else:
        ref_date = reference_time  # already a date

    # ── Earnings ──────────────────────────────────────────────────────────
    future_earn, past_earn = [], []
    for ev in earnings_events:
        try:
            ev_date = datetime.strptime(str(ev.get("report_date", "")), "%Y-%m-%d").date()
            delta = (ev_date - ref_date).days
            if delta >= 0:
                future_earn.append((delta, ev))
            else:
                past_earn.append((abs(delta), ev))
        except (ValueError, TypeError):
            continue

    if future_earn:
        future_earn.sort(key=lambda x: x[0])
        days, _ = future_earn[0]
        f["days_to_next_earnings"] = float(min(days, 365))
        f["earnings_in_7d"]        = 1.0 if days <= 7 else 0.0
        f["earnings_in_30d"]       = 1.0 if days <= 30 else 0.0

    # EPS surprise from the most recent past earnings report
    if past_earn:
        past_earn.sort(key=lambda x: x[0])
        _, recent = past_earn[0]
        est = recent.get("eps_estimate")
        act = recent.get("eps_actual")
        if est not in (None, 0) and act is not None:
            f["eps_surprise"]  = float((act - est) / abs(est))
            f["has_eps_actual"] = 1.0

    # ── Financial ratio features ──────────────────────────────────────────────
    if metrics_data:
        pe = metrics_data.get("pe_ratio")
        if pe is not None:
            f["pe_ratio_norm"] = float(np.clip(pe, 0, 100) / 100)

        roe = metrics_data.get("roe")
        if roe is not None:
            f["roe_norm"] = float((np.clip(roe, -0.5, 1.0) + 0.5) / 1.5)

        pm = metrics_data.get("profit_margin")
        if pm is not None:
            f["profit_margin_norm"] = float(np.clip(pm, -0.5, 0.5) + 0.5)

        cr = metrics_data.get("current_ratio")
        if cr is not None:
            f["current_ratio_norm"] = float(np.clip(cr, 0, 5) / 5)

        de = metrics_data.get("debt_to_equity")
        if de is not None:
            f["debt_to_equity_norm"] = float(np.clip(de, 0, 5) / 5)

        rg = metrics_data.get("revenue_growth")
        if rg is not None:
            f["revenue_growth_norm"] = float((np.clip(rg, -0.5, 1.0) + 0.5) / 1.5)

        target = metrics_data.get("analyst_target_price")
        price = metrics_data.get("current_price")
        if target is not None and price is not None and price > 0:
            upside = (target - price) / price
            f["analyst_upside_norm"] = float((np.clip(upside, -0.5, 1.0) + 0.5) / 1.5)

        risk = metrics_data.get("qualitative_risk_score")
        if risk is not None:
            f["qualitative_risk_norm"] = float(np.clip(risk, 0, 10) / 10)

    return f
