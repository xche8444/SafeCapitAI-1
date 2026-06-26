import pandas as pd
import numpy as np

from detect.utils import standardize_ohlc_columns, results_to_df


PATTERN_NAME = "morning_star"


def _fix_columns(df: pd.DataFrame) -> pd.DataFrame:
    data = df.copy()

    rename_map = {
        "open_price": "open",
        "high_price": "high",
        "low_price": "low",
        "close_price": "close",
        "timestamp": "time",
    }

    for src, dst in rename_map.items():
        if src in data.columns and dst not in data.columns:
            data[dst] = data[src]

    return data


def _get_ticker_value(df: pd.DataFrame):
    if "ticker" in df.columns and len(df) > 0:
        return df["ticker"].iloc[0]
    return "UNKNOWN"


def _body(row):
    return abs(row["close"] - row["open"])


def _range(row):
    return row["high"] - row["low"]


def _is_downtrend(df: pd.DataFrame, idx: int, lookback=6, min_drop=0.01):
    start = max(0, idx - lookback)
    if idx - start < 3:
        return False

    first_close = df["close"].iloc[start]
    last_close = df["close"].iloc[idx - 1]

    if pd.isna(first_close) or pd.isna(last_close) or first_close <= 0:
        return False

    drop = (first_close - last_close) / first_close
    return drop >= min_drop


def _build_result(df, time_col, i):
    ticker = _get_ticker_value(df)

    row2 = df.iloc[i + 1]
    row3 = df.iloc[i + 2]

    stop_loss = min(df["low"].iloc[i], df["low"].iloc[i + 1], df["low"].iloc[i + 2])
    entry_price = row3["close"]
    risk = entry_price - stop_loss
    target_price = entry_price + 2.0 * risk if risk > 0 else entry_price

    return {
        "ticker": ticker,
        "pattern": PATTERN_NAME,
        "direction": "bullish",
        "pattern_start_time": df[time_col].iloc[i],
        "pattern_end_time": df[time_col].iloc[i + 2],
        "signal_time": df[time_col].iloc[i + 2],
        "entry_price": float(entry_price),
        "stop_loss": float(stop_loss),
        "target_price": float(target_price),
        "candle1_idx": int(i),
        "candle2_idx": int(i + 1),
        "candle3_idx": int(i + 2),
    }


def _detect_one_ticker(df: pd.DataFrame, time_col: str) -> list:
    df = df.reset_index(drop=True).copy()
    results = []
    bodies = (df["close"] - df["open"]).abs()

    for i in range(6, len(df) - 2):
        c1 = df.iloc[i]
        c2 = df.iloc[i + 1]
        c3 = df.iloc[i + 2]

        r1 = _range(c1)
        r2 = _range(c2)
        r3 = _range(c3)

        if min(r1, r2, r3) <= 0:
            continue

        b1 = _body(c1)
        b2 = _body(c2)
        b3 = _body(c3)

        # Candle 1: long bearish candle
        if not (c1["close"] < c1["open"]):
            continue
        if b1 / r1 < 0.45:
            continue

        # Candle 2: small body star
        if b2 / r2 > 0.50:
            continue
        if b2 >= b1 * 0.65:
            continue
        if b2 < b1 * 0.25:
            continue

        # Keep star body in a reasonable range relative to recent body regime.
        recent_avg_body = bodies.iloc[max(0, i - 10):i].mean()
        if pd.notna(recent_avg_body) and recent_avg_body > 0:
            star_rel = b2 / recent_avg_body
            if star_rel < 0.27 or star_rel > 1.00:
                continue

        # Prefer candle 2 to sit below candle 1 body area
        if max(c2["open"], c2["close"]) > c1["close"]:
            continue

        # Candle 3: strong bullish recovery
        if not (c3["close"] > c3["open"]):
            continue
        if b3 / r3 < 0.45:
            continue

        # Candle 3 should penetrate deeply into candle 1 body
        c1_mid = (c1["open"] + c1["close"]) / 2.0
        if c3["close"] < (c1_mid - 0.15 * b1):
            continue

        # Candle 3 should close above candle 2 body top
        if c3["close"] <= max(c2["open"], c2["close"]):
            continue

        results.append(_build_result(df, time_col, i))

    return results


def detect(df: pd.DataFrame) -> pd.DataFrame:
    data = _fix_columns(df)
    data = standardize_ohlc_columns(data).copy()

    time_col = "time"
    if time_col not in data.columns:
        raise ValueError("Missing required time column: timestamp/time")

    data[time_col] = pd.to_datetime(data[time_col], errors="coerce")
    data = data.dropna(subset=[time_col, "open", "high", "low", "close"]).copy()
    data = data.sort_values(time_col).reset_index(drop=True)

    results = []

    if "ticker" in data.columns:
        for _, g in data.groupby("ticker", sort=False):
            g = g.sort_values(time_col).reset_index(drop=True)
            results.extend(_detect_one_ticker(g.copy(), time_col))
    else:
        results.extend(_detect_one_ticker(data.copy(), time_col))

    return results_to_df(results)


if __name__ == "__main__":
    df = pd.read_csv("market_data_financial.csv")
    out = detect(df)
    print(out.tail(20))