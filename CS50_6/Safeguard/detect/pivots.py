"""
pivots.py  —  Shared swing high/low (Pivot) extraction module
================================================================
All harmonic pattern detectors import Pivot and find_pivots() from this module.

Tunable parameters (pass when calling find_pivots):
---------------------------------------------------------------
left : int, default 2
    Number of candlesticks to look left when identifying a local extreme.
    Larger → only more significant swing highs/lows are recognized, fewer pivots;
    Smaller → more sensitive to small moves, more pivots and more noise.

right : int, default 2
    Number of candlesticks to look right; same meaning as left.
    left and right can be asymmetric, e.g. left=3, right=2 means
    stricter on historical bars but more lenient on recent data (suits live detection).

min_swing_pct : float, default 0.003 (i.e. 0.3%)
    Minimum price move between adjacent pivots (as a fraction of the prior pivot price).
    Used to filter "direction change with almost no price movement" noise pivots.
    - High-volatility assets (crypto): increase to 0.005~0.01
    - Low-volatility assets (bonds, index ETFs): decrease to 0.001

strict : bool, default True
    True  → extreme-value check uses strict inequality (>); flat-top/flat-bottom bars do not trigger
    False → uses >=; more tolerant of consolidation/platform-style price action
================================================================
"""

from __future__ import annotations
from dataclasses import dataclass
from typing import List
import numpy as np
import pandas as pd


@dataclass
class Pivot:
    """A single swing extreme point."""
    idx: int        # Row index in the original DataFrame
    ts: object      # Timestamp
    price: float    # Extreme price (high for swing highs, low for swing lows)
    kind: str       # "H" (high) or "L" (low)

    def __repr__(self):
        return f"Pivot({self.kind} idx={self.idx} price={self.price:.4f})"


# ----------------------------------------------------------------
# Internal tools
# ----------------------------------------------------------------

def _is_pivot_high(highs: np.ndarray, i: int, left: int, right: int, strict: bool) -> bool:
    if i - left < 0 or i + right >= len(highs):
        return False
    center = highs[i]
    window = np.concatenate([highs[i - left:i], highs[i + 1:i + right + 1]])
    if strict:
        return bool(np.all(center > window))
    else:
        return bool(center >= window.max())


def _is_pivot_low(lows: np.ndarray, i: int, left: int, right: int, strict: bool) -> bool:
    if i - left < 0 or i + right >= len(lows):
        return False
    center = lows[i]
    window = np.concatenate([lows[i - left:i], lows[i + 1:i + right + 1]])
    if strict:
        return bool(np.all(center < window))
    else:
        return bool(center <= window.min())


def _compress(pivots: List[Pivot], min_swing_pct: float) -> List[Pivot]:
    """
    Three-step compression:
    1. Merge consecutive same-direction pivots, keeping the more extreme one
    2. Filter adjacent pivot pairs whose price move is too small (< min_swing_pct)
    3. Merge again to ensure the sequence strictly alternates H-L-H-L...
    """
    if not pivots:
        return []

    # Step 1: Merge consecutive same-direction pivots
    merged: List[Pivot] = [pivots[0]]
    for p in pivots[1:]:
        last = merged[-1]
        if p.kind == last.kind:
            if (p.kind == "H" and p.price >= last.price) or \
               (p.kind == "L" and p.price <= last.price):
                merged[-1] = p
        else:
            merged.append(p)

    # Step 2: Filter small swings
    filtered: List[Pivot] = [merged[0]]
    for p in merged[1:]:
        last = filtered[-1]
        move_pct = abs(p.price - last.price) / max(abs(last.price), 1e-12)
        if move_pct >= min_swing_pct:
            filtered.append(p)
        else:
            # Swing too small; keep the more extreme one
            if (p.kind == "H" and p.price > last.price) or \
               (p.kind == "L" and p.price < last.price):
                filtered[-1] = p

    # Step 3: Ensure strict alternation again
    result: List[Pivot] = [filtered[0]]
    for p in filtered[1:]:
        last = result[-1]
        if p.kind != last.kind:
            result.append(p)
        else:
            if (p.kind == "H" and p.price >= last.price) or \
               (p.kind == "L" and p.price <= last.price):
                result[-1] = p

    return result


# ----------------------------------------------------------------
# Public Interface
# ----------------------------------------------------------------

def find_pivots(
    df: pd.DataFrame,
    left: int = 2,
    right: int = 2,
    min_swing_pct: float = 0.003,
    strict: bool = True,
    high_col: str = "high",
    low_col: str = "low",
    time_col: str = "time",
) -> List[Pivot]:
    """
    Extract a compressed swing high/low sequence from an OHLC DataFrame.

    Parameters
    ----------
    df            : Standardized OHLC DataFrame
    left          : Left-side confirmation window size (number of candlesticks)
    right         : Right-side confirmation window size (number of candlesticks)
    min_swing_pct : Minimum price move ratio between adjacent pivots (noise filter)
    strict        : True = strict inequality; False = lenient (allows flat tops/bottoms)
    high_col      : Column name for high price
    low_col       : Column name for low price
    time_col      : Column name for time

    Returns
    -------
    List[Pivot]  Strictly alternating H-L-H-L... pivot list
    """
    highs = df[high_col].to_numpy(dtype=float)
    lows  = df[low_col].to_numpy(dtype=float)
    times = df[time_col].to_numpy()
    n = len(df)

    raw: List[Pivot] = []
    for i in range(left, n - right):
        is_h = _is_pivot_high(highs, i, left, right, strict)
        is_l = _is_pivot_low(lows,   i, left, right, strict)

        if is_h and is_l:
            # Both high and low simultaneously (very short-term price action); decide by which extreme is farther from close
            close = float(df["close"].iloc[i]) if "close" in df.columns else (highs[i] + lows[i]) / 2
            if abs(highs[i] - close) >= abs(close - lows[i]):
                raw.append(Pivot(i, times[i], float(highs[i]), "H"))
            else:
                raw.append(Pivot(i, times[i], float(lows[i]),  "L"))
        elif is_h:
            raw.append(Pivot(i, times[i], float(highs[i]), "H"))
        elif is_l:
            raw.append(Pivot(i, times[i], float(lows[i]),  "L"))

    return _compress(raw, min_swing_pct)


def standardize_ohlc(df: pd.DataFrame) -> pd.DataFrame:
    """
    Normalize common column names to: time, open, high, low, close, ticker.
    All detectors call this function before calling find_pivots.
    """
    data = df.copy()
    data.columns = data.columns.str.strip()
    lower_map = {c.lower().strip(): c for c in data.columns}

    def pick(*candidates):
        for c in candidates:
            if c in lower_map:
                return lower_map[c]
        return None

    rename = {}
    for target, candidates in [
        ("time",   ["time", "datetime", "date", "timestamp"]),
        ("open",   ["open", "open_price", "o"]),
        ("high",   ["high", "high_price", "h"]),
        ("low",    ["low",  "low_price",  "l"]),
        ("close",  ["close","close_price","adj_close","adj close","c"]),
        ("ticker", ["ticker","symbol","code","stock"]),
        ("volume", ["volume","vol"]),
    ]:
        src = pick(*candidates)
        if src and src not in rename.values():
            rename[src] = target

    data = data.rename(columns=rename)

    missing = [c for c in ["open", "high", "low", "close"] if c not in data.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}, current columns: {list(data.columns)}")

    if "time" not in data.columns:
        data["time"] = pd.RangeIndex(len(data))
    if "ticker" not in data.columns:
        data["ticker"] = "UNKNOWN"

    data["time"] = pd.to_datetime(data["time"], errors="coerce")
    for col in ["open", "high", "low", "close"]:
        data[col] = pd.to_numeric(data[col], errors="coerce")
    if "volume" in data.columns:
        data["volume"] = pd.to_numeric(data["volume"], errors="coerce")

    data = data.dropna(subset=["high", "low", "close"]).reset_index(drop=True)
    data = data.sort_values(["ticker", "time"]).reset_index(drop=True)
    return data


# ----------------------------------------------------------------
# extract_pivots — Provided for use by the chart morphology module
# ----------------------------------------------------------------

def extract_pivots(
    df: pd.DataFrame,
    start: int,
    end: int,
    pivot_window: int = 2,
) -> List[dict]:
    """
    Extract swing highs/lows within df[start:end] and return a list of dicts.

    Each dict format:
        {'type': 'H' | 'L', 'idx': int, 'price': float}

    Parameters:
        df           : Standardized OHLC DataFrame (must contain high / low columns)
        start        : Start row index (inclusive)
        end          : End row index (inclusive)
        pivot_window : Number of candlesticks to look on each side for extreme confirmation
                       (i.e. left=right=pivot_window)

    Notes:
        Internally calls find_pivots() and converts the returned Pivot dataclasses
        to the dict format expected by chart pattern modules.
    """
    if start < 0:
        start = 0
    if end >= len(df):
        end = len(df) - 1
    if start >= end:
        return []

    window_df = df.iloc[start: end + 1].reset_index(drop=True)

    # Ensure column name compatibility
    col_map = {}
    lower = {c.lower().strip(): c for c in window_df.columns}
    for target, candidates in [
        ("high",  ["high", "High", "high_price"]),
        ("low",   ["low",  "Low",  "low_price"]),
        ("close", ["close","Close","close_price"]),
        ("time",  ["time", "Time", "datetime", "Datetime", "timestamp"]),
    ]:
        for c in candidates:
            if c in window_df.columns and target not in window_df.columns:
                col_map[c] = target
                break
    if col_map:
        window_df = window_df.rename(columns=col_map)

    if "time" not in window_df.columns:
        window_df["time"] = range(len(window_df))

    try:
        pivots = find_pivots(
            window_df,
            left=pivot_window,
            right=pivot_window,
            min_swing_pct=0.001,
            strict=True,
        )
    except Exception:
        return []

    return [
        {
            "type":  p.kind,       # 'H' or 'L'
            "idx":   p.idx + start,  # Restore to original df index
            "price": p.price,
        }
        for p in pivots
    ]


# ----------------------------------------------------------------
# fit_line — Perform linear regression on a set of (idx, price) points
# ----------------------------------------------------------------

def fit_line(points: List[tuple]) -> tuple[float, float]:
    """
    Perform linear regression on [(idx, price), ...] and return (slope, intercept).

    Used by symmetrical_triangle and similar patterns to fit upper/lower trend lines.

    Parameters:
        points : List of (x, y) tuples

    Returns:
        (slope, intercept)  — y = slope * x + intercept
        Returns (0.0, 0.0) if there are fewer than 2 points.
    """
    if len(points) < 2:
        return 0.0, 0.0

    xs = np.array([p[0] for p in points], dtype=float)
    ys = np.array([p[1] for p in points], dtype=float)

    x_mean = xs.mean()
    y_mean = ys.mean()
    denom  = ((xs - x_mean) ** 2).sum()

    if denom == 0:
        return 0.0, float(y_mean)

    slope     = float(((xs - x_mean) * (ys - y_mean)).sum() / denom)
    intercept = float(y_mean - slope * x_mean)
    return slope, intercept
