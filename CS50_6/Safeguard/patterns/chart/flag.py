import os
import numpy as np
import pandas as pd


PATTERN_NAME = "flag"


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
    open_col = _first_existing(data.columns, ["open", "Open", "open_price"])
    high_col = _first_existing(data.columns, ["high", "High", "high_price"])
    low_col = _first_existing(data.columns, ["low", "Low", "low_price"])
    close_col = _first_existing(data.columns, ["close", "Close", "close_price"])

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


def _detect_flag_on_group(
    g: pd.DataFrame,
    pole_window: int = 10,
    flag_window: int = 15,
    min_pole_return: float = 0.04,
    max_flag_retrace: float = 0.45,
    min_flag_r2: float = 0.50,
):
    rows = []

    g = g.sort_values("timestamp").reset_index(drop=True)

    highs = g["high"].to_numpy(dtype=float)
    lows = g["low"].to_numpy(dtype=float)
    closes = g["close"].to_numpy(dtype=float)
    times = g["timestamp"].to_numpy()
    ticker = g["ticker"].iloc[0]

    min_total = pole_window + flag_window
    if len(g) < min_total:
        return rows

    for end_idx in range(min_total - 1, len(g)):
        pole_start = end_idx - (pole_window + flag_window) + 1
        pole_end = pole_start + pole_window - 1
        flag_start = pole_end + 1
        flag_end = end_idx

        pole_closes = closes[pole_start:pole_end + 1]
        pole_highs = highs[pole_start:pole_end + 1]
        pole_lows = lows[pole_start:pole_end + 1]

        flag_highs = highs[flag_start:flag_end + 1]
        flag_lows = lows[flag_start:flag_end + 1]
        flag_closes = closes[flag_start:flag_end + 1]

        if (
            len(pole_closes) < pole_window or
            len(flag_closes) < flag_window or
            np.any(np.isnan(pole_closes)) or
            np.any(np.isnan(flag_closes)) or
            np.any(np.isnan(flag_highs)) or
            np.any(np.isnan(flag_lows))
        ):
            continue

        pole_return = (pole_closes[-1] - pole_closes[0]) / max(abs(pole_closes[0]), 1e-8)

        # bullish flag
        if pole_return >= min_pole_return:
            pullback = (np.max(flag_highs) - np.min(flag_lows)) / max(abs(pole_closes[-1] - pole_closes[0]), 1e-8)
            if pullback > max_flag_retrace:
                continue

            high_slope, high_intercept = _fit_line(flag_highs)
            low_slope, low_intercept = _fit_line(flag_lows)
            if np.isnan(high_slope) or np.isnan(low_slope):
                continue

            # The flag phase typically slopes slightly downward or moves sideways, with roughly parallel upper and lower boundaries
            if high_slope > 0.01 * np.mean(flag_closes) or low_slope > 0.01 * np.mean(flag_closes):
                continue

            slope_gap = abs(high_slope - low_slope) / max((abs(high_slope) + abs(low_slope)) / 2.0, 1e-8)
            if slope_gap > 0.6:
                continue

            high_r2 = _r_squared(flag_highs, high_slope, high_intercept)
            low_r2 = _r_squared(flag_lows, low_slope, low_intercept)
            if np.isnan(high_r2) or np.isnan(low_r2):
                continue
            if high_r2 < min_flag_r2 or low_r2 < min_flag_r2:
                continue

            confidence = min(1.0, (
                min(pole_return / 0.10, 1.0) +
                high_r2 +
                low_r2 +
                (1.0 - min(pullback / max_flag_retrace, 1.0))
            ) / 4.0)

            rows.append({
                "ticker": ticker,
                "pattern_name": PATTERN_NAME,
                "pattern_start_time": pd.to_datetime(times[pole_start], errors="coerce"),
                "pattern_end_time": pd.to_datetime(times[flag_end], errors="coerce"),
                "pattern_direction": "bullish",
                "pattern_type": "continuation",
                "confidence": round(float(confidence), 4),
                "start_index": int(pole_start),
                "end_index": int(flag_end),
            })

        # bearish flag
        elif pole_return <= -min_pole_return:
            bounce = (np.max(flag_highs) - np.min(flag_lows)) / max(abs(pole_closes[-1] - pole_closes[0]), 1e-8)
            if bounce > max_flag_retrace:
                continue

            high_slope, high_intercept = _fit_line(flag_highs)
            low_slope, low_intercept = _fit_line(flag_lows)
            if np.isnan(high_slope) or np.isnan(low_slope):
                continue

            # Bearish flag phase typically slopes slightly upward or moves sideways
            if high_slope < -0.01 * np.mean(flag_closes) or low_slope < -0.01 * np.mean(flag_closes):
                continue

            slope_gap = abs(high_slope - low_slope) / max((abs(high_slope) + abs(low_slope)) / 2.0, 1e-8)
            if slope_gap > 0.6:
                continue

            high_r2 = _r_squared(flag_highs, high_slope, high_intercept)
            low_r2 = _r_squared(flag_lows, low_slope, low_intercept)
            if np.isnan(high_r2) or np.isnan(low_r2):
                continue
            if high_r2 < min_flag_r2 or low_r2 < min_flag_r2:
                continue

            confidence = min(1.0, (
                min(abs(pole_return) / 0.10, 1.0) +
                high_r2 +
                low_r2 +
                (1.0 - min(bounce / max_flag_retrace, 1.0))
            ) / 4.0)

            rows.append({
                "ticker": ticker,
                "pattern_name": PATTERN_NAME,
                "pattern_start_time": pd.to_datetime(times[pole_start], errors="coerce"),
                "pattern_end_time": pd.to_datetime(times[flag_end], errors="coerce"),
                "pattern_direction": "bearish",
                "pattern_type": "continuation",
                "confidence": round(float(confidence), 4),
                "start_index": int(pole_start),
                "end_index": int(flag_end),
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
        all_rows.extend(_detect_flag_on_group(g))

    return results_to_df(all_rows)


if __name__ == "__main__":
    csv_file = "market_data_financial.csv"

    if not os.path.exists(csv_file):
        raise FileNotFoundError(f"{csv_file} not found")

    df = pd.read_csv(csv_file)
    result = detect(df)

    print(result.head(20))
    print(f"\nTotal {PATTERN_NAME} detections: {len(result)}")