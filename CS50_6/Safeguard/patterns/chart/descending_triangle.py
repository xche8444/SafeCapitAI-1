import os
import numpy as np
import pandas as pd


PATTERN_NAME = "descending_triangle"


def results_to_df(rows):
    columns = [
        "ticker",
        "pattern_name",
        "pattern_start_time",
        "pattern_end_time",
        "pattern_direction",
        "pattern_type",
        "confidence",
        "start_index",
        "end_index",
    ]
    if not rows:
        return pd.DataFrame(columns=columns)
    return pd.DataFrame(rows, columns=columns)


def _first_existing(columns, candidates):
    for c in candidates:
        if c in columns:
            return c
    return None


def standardize_ohlc_columns(df: pd.DataFrame) -> pd.DataFrame:
    data = df.copy()

    col_map = {}

    ticker_col = _first_existing(data.columns, ["ticker", "Ticker", "symbol", "Symbol"])
    time_col = _first_existing(data.columns, ["timestamp", "time", "Time", "Datetime", "datetime", "Date", "date"])
    open_col = _first_existing(data.columns, ["open", "Open", "open_price", "Open_price", "OpenPrice"])
    high_col = _first_existing(data.columns, ["high", "High", "high_price", "High_price", "HighPrice"])
    low_col = _first_existing(data.columns, ["low", "Low", "low_price", "Low_price", "LowPrice"])
    close_col = _first_existing(data.columns, ["close", "Close", "close_price", "Close_price", "ClosePrice"])

    if ticker_col is not None:
        col_map[ticker_col] = "ticker"
    if time_col is not None:
        col_map[time_col] = "timestamp"
    if open_col is not None:
        col_map[open_col] = "open"
    if high_col is not None:
        col_map[high_col] = "high"
    if low_col is not None:
        col_map[low_col] = "low"
    if close_col is not None:
        col_map[close_col] = "close"

    data = data.rename(columns=col_map)

    required_cols = ["open", "high", "low", "close"]
    missing = [c for c in required_cols if c not in data.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}")

    if "timestamp" not in data.columns:
        data["timestamp"] = pd.RangeIndex(start=0, stop=len(data), step=1)

    if "ticker" not in data.columns:
        data["ticker"] = "UNKNOWN"

    return data


def _fit_line(y: np.ndarray):
    if len(y) < 2:
        return np.nan, np.nan
    x = np.arange(len(y), dtype=float)
    try:
        slope, intercept = np.polyfit(x, y, 1)
        return float(slope), float(intercept)
    except Exception:
        return np.nan, np.nan


def _r_squared(y: np.ndarray, slope: float, intercept: float) -> float:
    if len(y) < 2:
        return np.nan
    x = np.arange(len(y), dtype=float)
    y_hat = slope * x + intercept
    ss_res = np.sum((y - y_hat) ** 2)
    ss_tot = np.sum((y - np.mean(y)) ** 2)
    if ss_tot == 0:
        return 1.0
    return float(1 - ss_res / ss_tot)


def _count_support_touches(lows: np.ndarray, support_level: float, tolerance_ratio: float) -> int:
    tol = abs(support_level) * tolerance_ratio
    return int(np.sum(np.abs(lows - support_level) <= tol))


def _detect_descending_triangle_on_group(
    g: pd.DataFrame,
    window: int = 30,
    support_zone_ratio: float = 0.015,
    max_support_slope_ratio: float = 0.15,
    min_resistance_r2: float = 0.55,
    min_support_touches: int = 3,
):
    rows = []

    g = g.sort_values("timestamp").reset_index(drop=True)

    highs = g["high"].to_numpy(dtype=float)
    lows = g["low"].to_numpy(dtype=float)
    closes = g["close"].to_numpy(dtype=float)
    times = g["timestamp"].to_numpy()
    ticker = g["ticker"].iloc[0]

    if len(g) < window:
        return rows

    for end_idx in range(window - 1, len(g)):
        start_idx = end_idx - window + 1

        high_seg = highs[start_idx:end_idx + 1]
        low_seg = lows[start_idx:end_idx + 1]
        close_seg = closes[start_idx:end_idx + 1]

        if np.any(np.isnan(high_seg)) or np.any(np.isnan(low_seg)) or np.any(np.isnan(close_seg)):
            continue

        high_slope, high_intercept = _fit_line(high_seg)
        low_slope, low_intercept = _fit_line(low_seg)

        if np.isnan(high_slope) or np.isnan(low_slope):
            continue

        if not (high_slope < 0):
            continue

        avg_price = float(np.mean(close_seg))
        if avg_price <= 0:
            continue

        support_slope_ratio = abs(low_slope) / avg_price
        if support_slope_ratio > max_support_slope_ratio / window:
            continue

        high_r2 = _r_squared(high_seg, high_slope, high_intercept)
        if np.isnan(high_r2) or high_r2 < min_resistance_r2:
            continue

        support_level = float(np.median(low_seg))
        support_touches = _count_support_touches(low_seg, support_level, support_zone_ratio)
        if support_touches < min_support_touches:
            continue

        seg_n = max(3, window // 5)
        start_range = float(np.max(high_seg[:seg_n]) - np.min(low_seg[:seg_n]))
        end_range = float(np.max(high_seg[-seg_n:]) - np.min(low_seg[-seg_n:]))

        if start_range <= 0 or end_range <= 0:
            continue
        if not (end_range < start_range):
            continue

        last_x = float(window - 1)
        last_resistance = high_slope * last_x + high_intercept
        if last_resistance <= support_level:
            continue

        confidence = (high_r2 + min(1.0, support_touches / max(min_support_touches, 1))) / 2.0

        rows.append({
            "ticker": ticker,
            "pattern_name": PATTERN_NAME,
            "pattern_start_time": pd.to_datetime(times[start_idx], errors="coerce"),
            "pattern_end_time": pd.to_datetime(times[end_idx], errors="coerce"),
            "pattern_direction": "bearish",
            "pattern_type": "continuation_or_reversal",
            "confidence": round(float(confidence), 4),
            "start_index": int(start_idx),
            "end_index": int(end_idx),
        })

    return rows


def detect(df: pd.DataFrame) -> pd.DataFrame:
    data = standardize_ohlc_columns(df).copy()

    if "timestamp" in data.columns:
        data["timestamp"] = pd.to_datetime(data["timestamp"], errors="coerce")

    data = data.dropna(subset=["open", "high", "low", "close"]).copy()

    if data.empty:
        return results_to_df([])

    if data["timestamp"].isna().all():
        data["timestamp"] = pd.RangeIndex(start=0, stop=len(data), step=1)

    all_rows = []
    for _, g in data.groupby("ticker", dropna=False):
        all_rows.extend(_detect_descending_triangle_on_group(g))

    return results_to_df(all_rows)


if __name__ == "__main__":
    csv_file = "market_data_financial.csv"

    if not os.path.exists(csv_file):
        raise FileNotFoundError(f"{csv_file} not found")

    df = pd.read_csv(csv_file)
    result = detect(df)

    print(result.head(20))
    print(f"\nTotal {PATTERN_NAME} detections: {len(result)}")