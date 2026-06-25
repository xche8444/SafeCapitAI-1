"""
pipeline/boost/features.py — technical indicator calculation functions.
All functions are pure (no DB, no ML imports).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ._constants import ATR_PERIOD


# ── Original indicators ───────────────────────────────────────────

def _rsi(close: np.ndarray, period: int = 14) -> float:
    if len(close) < period + 1:
        return 50.0
    deltas = np.diff(close[-(period + 1):])
    gains  = deltas[deltas > 0].mean() if (deltas > 0).any() else 0.0
    losses = -deltas[deltas < 0].mean() if (deltas < 0).any() else 1e-9
    rs = gains / losses
    return round(100 - 100 / (1 + rs), 4)


def _atr_pct(ohlcv: pd.DataFrame, ref_idx: int, period: int = 14) -> float:
    """ATR(14) / close[ref_idx] — removes price-level dimension."""
    start = max(0, ref_idx - period)
    sub   = ohlcv.iloc[start: ref_idx + 1]
    if len(sub) < 2:
        return 0.0
    high  = sub["high_price"].values
    low   = sub["low_price"].values
    close = sub["close_price"].values
    tr = np.maximum(
        high[1:] - low[1:],
        np.maximum(np.abs(high[1:] - close[:-1]), np.abs(low[1:] - close[:-1])),
    )
    atr       = tr.mean()
    ref_close = close[-1]
    return round(float(atr / ref_close) if ref_close > 0 else 0.0, 6)


def _volume_ratio(ohlcv: pd.DataFrame, ref_idx: int, window: int = 20) -> float:
    """Signal bar volume / rolling-window mean volume."""
    if "volume" not in ohlcv.columns:
        return 1.0
    recent_start = max(0, ref_idx - window)
    recent_vol   = ohlcv["volume"].iloc[recent_start: ref_idx + 1].mean()
    if recent_vol == 0 or pd.isna(recent_vol):
        return 1.0
    return round(float(ohlcv["volume"].iloc[ref_idx] / recent_vol), 4)


def _price_change_before(ohlcv: pd.DataFrame, ref_idx: int, window: int) -> float:
    """Price return over the window bars before the pattern signal."""
    start = max(0, ref_idx - window)
    if start >= ref_idx:
        return 0.0
    p_start = ohlcv["close_price"].iloc[start]
    p_end   = ohlcv["close_price"].iloc[ref_idx]
    if p_start == 0 or pd.isna(p_start):
        return 0.0
    return round(float((p_end - p_start) / p_start), 6)


# ── v2 additions ──────────────────────────────────────────────────

def _volume_trend(ohlcv: pd.DataFrame, ref_idx: int, window: int = 10) -> float:
    """Normalised volume slope over window bars, clipped to [-1, 1]."""
    if "volume" not in ohlcv.columns:
        return 0.0
    start = max(0, ref_idx - window)
    vols  = ohlcv["volume"].iloc[start: ref_idx + 1].values.astype(float)
    if len(vols) < 3:
        return 0.0
    mean_vol = vols.mean()
    if mean_vol == 0:
        return 0.0
    x     = np.arange(len(vols), dtype=float)
    slope = float(np.polyfit(x, vols / mean_vol, 1)[0])
    return round(float(np.clip(slope, -1.0, 1.0)), 4)


def _rsi_delta(close_arr: np.ndarray, ref_idx: int,
               period: int = 14, lookback: int = 5) -> float:
    """RSI change over the last `lookback` bars (momentum shift signal)."""
    if ref_idx < period + lookback:
        return 0.0
    rsi_now  = _rsi(close_arr[: ref_idx + 1], period)
    rsi_prev = _rsi(close_arr[: ref_idx - lookback + 1], period)
    return round(float(rsi_now - rsi_prev), 2)


def _volume_contraction(ohlcv: pd.DataFrame,
                        pattern_start_idx: int, ref_idx: int) -> float:
    """Normalised volume slope inside the pattern window; negative = shrinking volume."""
    if "volume" not in ohlcv.columns:
        return 0.0
    vols = ohlcv["volume"].iloc[pattern_start_idx: ref_idx + 1].values.astype(float)
    if len(vols) < 3:
        return 0.0
    mean_vol = vols.mean()
    if mean_vol == 0:
        return 0.0
    x     = np.arange(len(vols), dtype=float)
    slope = float(np.polyfit(x, vols / mean_vol, 1)[0])
    return round(float(np.clip(slope, -1.0, 1.0)), 4)


def _volume_breakout(ohlcv: pd.DataFrame,
                     ref_idx: int, pattern_start_idx: int) -> float:
    """Signal-bar volume / pattern-window mean volume; >1 = breakout on volume."""
    if "volume" not in ohlcv.columns:
        return 1.0
    pattern_vols = ohlcv["volume"].iloc[pattern_start_idx: ref_idx].values.astype(float)
    if len(pattern_vols) == 0:
        return 1.0
    avg = pattern_vols.mean()
    if avg == 0 or pd.isna(avg):
        return 1.0
    return round(float(ohlcv["volume"].iloc[ref_idx]) / avg, 4)


def _candle_shape(ohlcv: pd.DataFrame,
                  ref_idx: int) -> tuple[float, float, float, float]:
    """
    Geometric candle features from raw OHLCV (no rule-layer dependency).
    Returns (body_ratio, lower_wick_ratio, upper_wick_ratio, candle_return).
    """
    row = ohlcv.iloc[ref_idx]
    o = float(row["open_price"])
    h = float(row["high_price"])
    l = float(row["low_price"])
    c = float(row["close_price"])
    total_range = h - l
    if total_range == 0:
        return 0.0, 0.0, 0.0, 0.0
    body             = abs(c - o)
    lower_wick       = min(o, c) - l
    upper_wick       = h - max(o, c)
    body_ratio       = round(body / total_range, 4)
    lower_wick_ratio = round(lower_wick / total_range, 4)
    upper_wick_ratio = round(upper_wick / total_range, 4)
    candle_return    = round((c - o) / o, 6) if o != 0 else 0.0
    return body_ratio, lower_wick_ratio, upper_wick_ratio, candle_return


def _macd_histogram(close: np.ndarray, ref_idx: int,
                    fast: int = 12, slow: int = 26, signal: int = 9) -> float:
    """MACD histogram normalised by close price.
    Returns (MACD line − signal line) / close[ref_idx], making the value
    comparable across tickers with very different price levels.
    """
    arr = close[: ref_idx + 1].astype(float)
    if len(arr) < slow + signal:
        return 0.0

    def _ema(x: np.ndarray, n: int) -> np.ndarray:
        k = 2.0 / (n + 1)
        out = np.empty(len(x))
        out[0] = x[0]
        for i in range(1, len(x)):
            out[i] = x[i] * k + out[i - 1] * (1 - k)
        return out

    macd_line = _ema(arr, fast) - _ema(arr, slow)
    sig_line  = _ema(macd_line, signal)
    raw       = macd_line[-1] - sig_line[-1]
    ref_close = arr[-1]
    return round(raw / ref_close if ref_close > 0 else 0.0, 6)


def _bb_position(close: np.ndarray, ref_idx: int, period: int = 20) -> float:
    """Bollinger Band position: (close − lower) / (upper − lower), clipped [0, 1]."""
    arr = close[max(0, ref_idx - period + 1): ref_idx + 1].astype(float)
    if len(arr) < 3:
        return 0.5
    mean = arr.mean()
    std  = arr.std()
    if std == 0:
        return 0.5
    upper = mean + 2 * std
    lower = mean - 2 * std
    pos = (float(close[ref_idx]) - lower) / (upper - lower)
    return round(float(np.clip(pos, 0.0, 1.0)), 4)


def _compute_atr_absolute(ohlcv: pd.DataFrame, ref_idx: int,
                           period: int = ATR_PERIOD) -> float:
    """Absolute ATR in price units at ref_idx."""
    start = max(0, ref_idx - period)
    sub   = ohlcv.iloc[start: ref_idx + 1]
    if len(sub) < 2:
        return 0.0
    high  = sub["high_price"].values
    low   = sub["low_price"].values
    close = sub["close_price"].values
    tr = np.maximum(
        high[1:] - low[1:],
        np.maximum(np.abs(high[1:] - close[:-1]), np.abs(low[1:] - close[:-1])),
    )
    return float(tr.mean())


def _pattern_tightness(ohlcv: pd.DataFrame,
                        pattern_start_idx: int, ref_idx: int) -> float:
    """(Pattern high − low) / ATR — lower = tighter consolidation."""
    sub = ohlcv.iloc[pattern_start_idx: ref_idx + 1]
    if sub.empty:
        return 1.0
    ph  = float(sub["high_price"].max())
    pl  = float(sub["low_price"].min())
    atr = _compute_atr_absolute(ohlcv, ref_idx)
    if atr == 0:
        return 1.0
    return round((ph - pl) / atr, 4)
