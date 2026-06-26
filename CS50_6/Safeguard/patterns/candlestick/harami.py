import pandas as pd

from detect.utils import standardize_ohlc_columns, results_to_df


def _to_naive_datetime(series: pd.Series) -> pd.Series:
    """
    Convert a datetime-like series to timezone naive pandas datetime.
    """
    return pd.to_datetime(series, errors="coerce", utc=True).dt.tz_localize(None)


def _body_low(open_price: float, close_price: float) -> float:
    return min(open_price, close_price)


def _body_high(open_price: float, close_price: float) -> float:
    return max(open_price, close_price)


def _is_bullish(open_price: float, close_price: float) -> bool:
    return close_price > open_price


def _is_bearish(open_price: float, close_price: float) -> bool:
    return close_price < open_price


def _get_direction_bias(o1: float, c1: float, o2: float, c2: float) -> str:
    """
    Determine direction from the two-candle Harami structure.

    Bullish Harami:
    - candle 1 bearish
    - candle 2 bullish

    Bearish Harami:
    - candle 1 bullish
    - candle 2 bearish

    Otherwise:
    - neutral
    """
    if _is_bearish(o1, c1) and _is_bullish(o2, c2):
        return "bullish"
    if _is_bullish(o1, c1) and _is_bearish(o2, c2):
        return "bearish"
    return "neutral"


def _is_harami(
    o1: float,
    h1: float,
    l1: float,
    c1: float,
    o2: float,
    h2: float,
    l2: float,
    c2: float,
    body_ratio_2_to_1_max: float = 0.6,
    allow_equal_boundary: bool = True,
) -> bool:
    """
    Detect a generic Harami pattern.

    Core rule:
    - Candle 2 real body must be inside candle 1 real body
    - Candle 1 body should be meaningfully larger than candle 2 body

    This function does NOT force bullish or bearish direction.
    That is handled separately via direction_bias.
    """
    body1 = abs(c1 - o1)
    body2 = abs(c2 - o2)

    range1 = h1 - l1
    range2 = h2 - l2

    # Invalid candles
    if range1 <= 0 or range2 <= 0:
        return False

    # Avoid doji like candle 1
    if body1 <= 0:
        return False

    # Avoid treating tiny prior bodies as valid Harami anchor candles.
    if body1 / range1 < 0.25:
        return False

    body1_low = _body_low(o1, c1)
    body1_high = _body_high(o1, c1)
    body2_low = _body_low(o2, c2)
    body2_high = _body_high(o2, c2)

    if allow_equal_boundary:
        body_inside = (
            body2_low >= body1_low and
            body2_high <= body1_high
        )
    else:
        body_inside = (
            body2_low > body1_low and
            body2_high < body1_high
        )

    if not body_inside:
        return False

    # Candle 2 body should be smaller than candle 1 body
    if body2 > body_ratio_2_to_1_max * body1:
        return False

    return True


def detect(df: pd.DataFrame) -> pd.DataFrame:
    """
    Detect Harami pattern.

    Output pattern name is unified as:
        pattern = 'harami'

    Direction is stored in:
        direction_bias = 'bullish' / 'bearish' / 'neutral'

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

    data["timestamp"] = _to_naive_datetime(data["timestamp"])
    data = data.dropna(subset=["ticker", "timestamp", "open", "high", "low", "close"]).copy()

    for col in ["open", "high", "low", "close"]:
        data[col] = pd.to_numeric(data[col], errors="coerce")

    data = data.dropna(subset=["open", "high", "low", "close"]).copy()
    data = data.sort_values(["ticker", "timestamp"]).reset_index(drop=True)

    results = []

    for ticker, g in data.groupby("ticker"):
        g = g.sort_values("timestamp").reset_index(drop=True)

        if len(g) < 2:
            continue

        for i in range(1, len(g)):
            r1 = g.loc[i - 1]
            r2 = g.loc[i]

            o1, h1, l1, c1 = float(r1["open"]), float(r1["high"]), float(r1["low"]), float(r1["close"])
            o2, h2, l2, c2 = float(r2["open"]), float(r2["high"]), float(r2["low"]), float(r2["close"])

            ok = _is_harami(
                o1=o1, h1=h1, l1=l1, c1=c1,
                o2=o2, h2=h2, l2=l2, c2=c2,
                body_ratio_2_to_1_max=0.6,
                allow_equal_boundary=True,
            )

            if not ok:
                continue

            direction_bias = _get_direction_bias(o1, c1, o2, c2)

            if direction_bias == "bullish":
                score = 1
            elif direction_bias == "bearish":
                score = -1
            else:
                score = 0

            duration_minutes = None
            try:
                duration_minutes = int(
                    (r2["timestamp"] - r1["timestamp"]).total_seconds() / 60
                )
            except Exception:
                duration_minutes = None

            results.append({
                "ticker": ticker,
                "pattern": "harami",
                "pattern_start_time": r1["timestamp"],
                "pattern_end_time": r2["timestamp"],
                "start_index": i - 1,
                "end_index": i,
                "duration_bars": 2,
                "duration_minutes": duration_minutes,
                "direction_bias": direction_bias,
                "score": score,
                "pre_trend_ok": None,
                "post_trend_ok": None,
                "extra": {
                    "candle1_open": o1,
                    "candle1_close": c1,
                    "candle2_open": o2,
                    "candle2_close": c2,
                    "body1": round(abs(c1 - o1), 6),
                    "body2": round(abs(c2 - o2), 6),
                    "body_ratio_2_to_1": round(abs(c2 - o2) / abs(c1 - o1), 6) if abs(c1 - o1) > 0 else None
                }
            })

    return results_to_df(results)


if __name__ == "__main__":
    csv_file = "market_data_financial.csv"
    df = pd.read_csv(csv_file)
    out = detect(df)
    print(out.head())
    print(f"Total detections: {len(out)}")