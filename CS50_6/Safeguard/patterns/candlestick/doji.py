import pandas as pd

from detect.utils import standardize_ohlc_columns, results_to_df


def detect(df: pd.DataFrame) -> pd.DataFrame:
    """
    Detect Doji candles only.

    Rule:
    A candle is considered a doji when the real body is very small
    relative to the full candle range.

    Required columns after standardization:
    - ticker
    - timestamp
    - open
    - high
    - low
    - close
    """
    data = standardize_ohlc_columns(df).copy()

    required = ["ticker", "timestamp", "open", "high", "low", "close"]
    missing = [c for c in required if c not in data.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}")

    data["timestamp"] = pd.to_datetime(data["timestamp"], errors="coerce", utc=True).dt.tz_localize(None)
    data = data.dropna(subset=["timestamp", "open", "high", "low", "close"]).copy()
    data = data.sort_values(["ticker", "timestamp"]).reset_index(drop=True)

    results = []

    for ticker, g in data.groupby("ticker"):
        g = g.sort_values("timestamp").reset_index(drop=True)

        for i in range(len(g)):
            row = g.loc[i]

            o = float(row["open"])
            h = float(row["high"])
            l = float(row["low"])
            c = float(row["close"])

            candle_range = h - l
            body = abs(c - o)

            # skip invalid candle
            if candle_range <= 0:
                continue

            # Calibrated threshold to improve agreement with TA-Lib.
            is_doji = body <= 0.14 * candle_range

            if not is_doji:
                continue

            # Smaller body = closer to a perfect Doji = higher confidence
            # body_ratio ∈ [0, 0.14] → confidence ∈ [1.0, 0.5]
            body_ratio = body / candle_range
            score = round(0.5 + 0.5 * (1 - body_ratio / 0.14), 4)
            direction_bias = "neutral"

            results.append({
                "ticker": ticker,
                "pattern": "doji",
                "pattern_start_time": row["timestamp"],
                "pattern_end_time": row["timestamp"],
                "start_index": i,
                "end_index": i,
                "duration_bars": 1,
                "duration_minutes": None,
                "direction_bias": direction_bias,
                "score": score,
                "pre_trend_ok": None,
                "post_trend_ok": None,
                "extra": {
                    "body": round(body, 6),
                    "range": round(candle_range, 6),
                    "body_ratio": round(body / candle_range, 6)
                }
            })

    return results_to_df(results)


if __name__ == "__main__":
    csv_file = "market_data_financial.csv"
    df = pd.read_csv(csv_file)
    out = detect(df)
    print(out.head())
    print(f"Total detections: {len(out)}")