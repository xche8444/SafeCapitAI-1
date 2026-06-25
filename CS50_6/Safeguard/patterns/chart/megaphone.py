import pandas as pd
import numpy as np

from detect.utils import standardize_ohlc_columns, results_to_df


PATTERN_NAME = "megaphone"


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


def _finalize_results(results: list) -> pd.DataFrame:
    if not results:
        return pd.DataFrame()

    try:
        return results_to_df(results)
    except Exception:
        return pd.DataFrame(results)


def _get_ticker_value(df: pd.DataFrame):
    if "ticker" in df.columns and len(df) > 0:
        return df["ticker"].iloc[0]
    return "UNKNOWN"


def _is_pivot_high(highs, i, left=3, right=3):
    center = highs[i]
    for j in range(i - left, i + right + 1):
        if j == i:
            continue
        if highs[j] >= center:
            return False
    return True


def _is_pivot_low(lows, i, left=3, right=3):
    center = lows[i]
    for j in range(i - left, i + right + 1):
        if j == i:
            continue
        if lows[j] <= center:
            return False
    return True


def _extract_pivots(df: pd.DataFrame, left=3, right=3):
    highs = df["high"].values
    lows = df["low"].values
    pivots = []

    for i in range(left, len(df) - right):
        if _is_pivot_high(highs, i, left, right):
            pivots.append({"idx": i, "price": highs[i], "type": "H"})
        elif _is_pivot_low(lows, i, left, right):
            pivots.append({"idx": i, "price": lows[i], "type": "L"})

    pivots = sorted(pivots, key=lambda x: x["idx"])

    cleaned = []
    for p in pivots:
        if not cleaned:
            cleaned.append(p)
            continue

        if cleaned[-1]["type"] != p["type"]:
            cleaned.append(p)
        else:
            if p["type"] == "H":
                if p["price"] > cleaned[-1]["price"]:
                    cleaned[-1] = p
            else:
                if p["price"] < cleaned[-1]["price"]:
                    cleaned[-1] = p

    return cleaned


def _linear_value(idx, x1, y1, x2, y2):
    if x2 == x1:
        return y1
    slope = (y2 - y1) / (x2 - x1)
    return y1 + slope * (idx - x1)


def _confirm_breakout(df: pd.DataFrame, last_idx: int, upper_line, lower_line, max_lookahead=10):
    end = min(len(df), last_idx + 1 + max_lookahead)

    for i in range(last_idx + 1, end):
        upper_val = _linear_value(i, upper_line[0], upper_line[1], upper_line[2], upper_line[3])
        lower_val = _linear_value(i, lower_line[0], lower_line[1], lower_line[2], lower_line[3])

        close_i = df["close"].iloc[i]

        
        buffer = 0.002  # 0.2%

        if close_i > upper_val * (1 - buffer):
            return i, "bullish"
        if close_i < lower_val * (1 + buffer):
            return i, "bearish"




    return None, None


def _build_result(df, time_col, p1, p2, p3, p4, p5, p6, breakout_idx, direction):
    ticker = _get_ticker_value(df)

    high_band = max(p1["price"], p3["price"], p5["price"])
    low_band = min(p2["price"], p4["price"], p6["price"])
    width = high_band - low_band

    if direction == "bullish":
        stop_loss = low_band
        target_price = df["close"].iloc[breakout_idx] + width
    else:
        stop_loss = high_band
        target_price = df["close"].iloc[breakout_idx] - width

    return {
        "ticker": ticker,
        "pattern": PATTERN_NAME,
        "direction": direction,
        "pattern_start_time": df[time_col].iloc[p1["idx"]],
        "pattern_end_time": df[time_col].iloc[p6["idx"]],
        "signal_time": df[time_col].iloc[breakout_idx],
        "entry_price": float(df["close"].iloc[breakout_idx]),
        "stop_loss": float(stop_loss),
        "target_price": float(target_price),
        "p1_idx": int(p1["idx"]),
        "p2_idx": int(p2["idx"]),
        "p3_idx": int(p3["idx"]),
        "p4_idx": int(p4["idx"]),
        "p5_idx": int(p5["idx"]),
        "p6_idx": int(p6["idx"]),
    }


def _detect_one_ticker(df: pd.DataFrame, time_col: str) -> list:
    df = df.reset_index(drop=True).copy()
    pivots = _extract_pivots(df, left=2, right=2)
    results = []
    used_breakouts = set()

    if len(pivots) < 6:
        return results

    for i in range(len(pivots) - 5):
        p1, p2, p3, p4, p5, p6 = pivots[i:i + 6]
        types = [p["type"] for p in [p1, p2, p3, p4, p5, p6]]

        valid_seq_1 = ["H", "L", "H", "L", "H", "L"]
        valid_seq_2 = ["L", "H", "L", "H", "L", "H"]

        if types not in [valid_seq_1, valid_seq_2]:
            continue

        if types == valid_seq_1:
            highs = [p1["price"], p3["price"], p5["price"]]
            lows = [p2["price"], p4["price"], p6["price"]]

            if not (highs[1] > highs[0] and highs[2] > highs[1]):
                continue
            if not (lows[1] < lows[0] and lows[2] < lows[1]):
                continue

            upper_line = (p1["idx"], p1["price"], p5["idx"], p5["price"])
            lower_line = (p2["idx"], p2["price"], p6["idx"], p6["price"])
            last_idx = p6["idx"]

        else:
            lows = [p1["price"], p3["price"], p5["price"]]
            highs = [p2["price"], p4["price"], p6["price"]]

            if not (lows[1] < lows[0] and lows[2] < lows[1]):
                continue
            if not (highs[1] > highs[0] and highs[2] > highs[1]):
                continue

            upper_line = (p2["idx"], p2["price"], p6["idx"], p6["price"])
            lower_line = (p1["idx"], p1["price"], p5["idx"], p5["price"])
            last_idx = p6["idx"]

        leg_lengths = np.diff([p1["idx"], p2["idx"], p3["idx"], p4["idx"], p5["idx"], p6["idx"]])
        if np.min(leg_lengths) < 2:
            continue
        if np.max(leg_lengths) > 40:
            continue

        first_width = abs(p1["price"] - p2["price"])
        last_width = abs(p5["price"] - p6["price"])
        if first_width <= 0:
            continue
        if last_width <= first_width * 1.02:
            continue

        breakout_idx, direction = _confirm_breakout(
            df,
            last_idx=last_idx,
            upper_line=upper_line,
            lower_line=lower_line,
            max_lookahead=10,
        )

        if breakout_idx is None:
            continue

        if breakout_idx in used_breakouts:
            continue
        used_breakouts.add(breakout_idx)

        results.append(_build_result(df, time_col, p1, p2, p3, p4, p5, p6, breakout_idx, direction))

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

    return _finalize_results(results)


if __name__ == "__main__":
    df = pd.read_csv("market_data_financial.csv")
    out = detect(df)
    print(out.tail(20))