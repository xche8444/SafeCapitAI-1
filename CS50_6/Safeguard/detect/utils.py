from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pandas as pd


@dataclass
class _Config:
    # ── General parameters ────────────────────────────────────────────────
    small_body_ratio: float = 0.35
    long_shadow_ratio: float = 2.0
    slope_length: int = 20
    ma_length: int = 20
    harmonic_window: int = 60
    pivot_window: int = 3
    fib_tolerance: float = 0.08
    chart_window: int = 60
    triangle_window: int = 60
    top_tolerance: float = 0.03
    support_tolerance: float = 0.03
    breakout_tolerance: float = 0.01



CFG = _Config()


def standardize_ohlc_columns(df: pd.DataFrame) -> pd.DataFrame:
    data = df.copy()
    data.columns = [str(col).strip() for col in data.columns]

    rename_map: dict[str, str] = {}
    canonical_columns = set(data.columns)

    for col in data.columns:
        lowered = col.lower()

        if lowered in {"timestamp", "time", "datetime", "date"}:
            target = "timestamp"
        elif lowered in {"open", "o", "open_price", "open price"}:
            target = "open"
        elif lowered in {"high", "h", "high_price", "high price"}:
            target = "high"
        elif lowered in {"low", "l", "low_price", "low price"}:
            target = "low"
        elif lowered in {"close", "c", "close_price", "close price", "adj close", "adj_close"}:
            target = "close"
        elif lowered in {"ticker", "symbol", "stock", "code"}:
            target = "ticker"
        elif lowered in {"volume", "vol"}:
            target = "volume"
        else:
            target = None

        if target is None or col == target:
            continue

        # Allow repeated standardization without creating duplicate canonical columns.
        if target in canonical_columns:
            continue

        rename_map[col] = target
        canonical_columns.add(target)

    data = data.rename(columns=rename_map)
    data = data.loc[:, ~data.columns.duplicated()].copy()

    required = {"open", "high", "low", "close"}
    missing = sorted(required - set(data.columns))
    if missing:
        raise ValueError(f"Missing required columns: {missing}")

    if "timestamp" not in data.columns:
        data["timestamp"] = pd.RangeIndex(start=0, stop=len(data), step=1)
    if "ticker" not in data.columns:
        data["ticker"] = "UNKNOWN"
    if "volume" not in data.columns:
        data["volume"] = pd.NA

    data["timestamp"] = pd.to_datetime(data["timestamp"], errors="coerce")

    for col in ["open", "high", "low", "close"]:
        data[col] = pd.to_numeric(data[col], errors="coerce")

    data = data.dropna(subset=["timestamp", "open", "high", "low", "close"]).copy()
    data = data.sort_values(["ticker", "timestamp"]).reset_index(drop=True)

    # Provide aliases expected by other legacy modules.
    data["time"] = data["timestamp"]
    data["Open"] = data["open"]
    data["High"] = data["high"]
    data["Low"] = data["low"]
    data["Close"] = data["close"]
    if "Volume" not in data.columns:
        data["Volume"] = data["volume"]

    return data


def results_to_df(rows: list[dict[str, Any]] | None) -> pd.DataFrame:
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows)


def candle_features(open_price: float, high_price: float, low_price: float, close_price: float) -> dict[str, float]:
    body = abs(close_price - open_price)
    candle_range = high_price - low_price
    upper_shadow = high_price - max(open_price, close_price)
    lower_shadow = min(open_price, close_price) - low_price

    return {
        "body": float(body),
        "range": float(candle_range),
        "upper_shadow": float(upper_shadow),
        "lower_shadow": float(lower_shadow),
        "body_ratio": float(body / candle_range) if candle_range > 0 else 0.0,
    }


def make_result(
    df: pd.DataFrame,
    ticker: str,
    pattern: str | None = None,
    pattern_name: str | None = None,
    pattern_type: str | None = None,
    direction_bias: str | None = None,
    direction: str | None = None,
    start_idx: int | None = None,
    end_idx: int | None = None,
    pre_trend_ok: bool | None = None,
    pre_ok: bool | None = None,
    post_trend_ok: bool | None = None,
    post_ok: bool | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    label = pattern_name or pattern or "unknown"
    direction_value = direction_bias or direction or "neutral"
    start_index = int(start_idx or 0)
    end_index = int(end_idx if end_idx is not None else start_index)

    time_col = "timestamp" if "timestamp" in df.columns else "time"
    start_time = df.iloc[start_index][time_col] if time_col in df.columns and len(df) > start_index else None
    end_time = df.iloc[end_index][time_col] if time_col in df.columns and len(df) > end_index else start_time

    return {
        "ticker": ticker,
        "pattern": label,
        "pattern_name": label,
        "pattern_type": pattern_type,
        "direction": direction_value,
        "direction_bias": direction_value,
        "pattern_start_time": start_time,
        "pattern_end_time": end_time,
        "signal_time": end_time,
        "start_index": start_index,
        "end_index": end_index,
        "pre_trend_ok": pre_trend_ok if pre_trend_ok is not None else pre_ok,
        "post_trend_ok": post_trend_ok if post_trend_ok is not None else post_ok,
        "extra": extra or {},
    }