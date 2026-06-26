import pandas as pd
import numpy as np

from detect.utils import standardize_ohlc_columns, results_to_df

# ── Inverse Head & Shoulders detection parameters ────────────
_PIVOT_LEFT          = 3
_PIVOT_RIGHT         = 3
_PRIOR_LOOKBACK      = 12
_MIN_DROP            = 0.015
_SHOULDER_SIMILARITY = 0.08
_HEAD_DEPTH          = 0.015
_PEAK_SIMILARITY     = 0.06
_LEG_MIN             = 2
_LEG_MAX             = 50
_RS_MIN_RATIO        = 0.94
_BREAKOUT_LOOKAHEAD  = 10


PATTERN_NAME = "inv_head_shoulders"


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


def _neckline_value(idx, h1_idx, h1_price, h2_idx, h2_price):
    if h2_idx == h1_idx:
        return h1_price
    slope = (h2_price - h1_price) / (h2_idx - h1_idx)
    return h1_price + slope * (idx - h1_idx)


def _prior_downtrend(df: pd.DataFrame, idx: int, lookback=12, min_drop=0.03):
    start = max(0, idx - lookback)
    if idx - start < 5:
        return False

    start_close = df["close"].iloc[start]
    end_close = df["close"].iloc[idx]

    if pd.isna(start_close) or pd.isna(end_close) or start_close <= 0:
        return False

    drop = (start_close - end_close) / start_close
    return drop >= min_drop


def _confirm_breakout(
    df: pd.DataFrame,
    rs_idx: int,
    h1_idx: int,
    h1_price: float,
    h2_idx: int,
    h2_price: float,
    max_lookahead=10,
):
    end = min(len(df), rs_idx + 1 + max_lookahead)
    for i in range(rs_idx + 1, end):
        neckline = _neckline_value(i, h1_idx, h1_price, h2_idx, h2_price)
        if df["close"].iloc[i] > neckline:
            return i
    return None


def _build_result(df, time_col, ls, h1, head, h2, rs, breakout_idx):
    ticker = _get_ticker_value(df)

    ls_idx, ls_price = ls["idx"], ls["price"]
    h1_idx, h1_price = h1["idx"], h1["price"]
    head_idx, head_price = head["idx"], head["price"]
    h2_idx, h2_price = h2["idx"], h2["price"]
    rs_idx, rs_price = rs["idx"], rs["price"]

    neckline_at_break = _neckline_value(breakout_idx, h1_idx, h1_price, h2_idx, h2_price)
    pattern_height = ((h1_price + h2_price) / 2.0) - head_price
    target_price = neckline_at_break + pattern_height

    return {
        "ticker": ticker,
        "pattern": PATTERN_NAME,
        "direction": "bullish",
        "pattern_start_time": df[time_col].iloc[ls_idx],
        "pattern_end_time": df[time_col].iloc[rs_idx],
        "signal_time": df[time_col].iloc[breakout_idx],
        "entry_price": float(df["close"].iloc[breakout_idx]),
        "stop_loss": float(rs_price),
        "target_price": float(target_price),
        "left_shoulder_idx": int(ls_idx),
        "head_idx": int(head_idx),
        "right_shoulder_idx": int(rs_idx),
        "neckline_left_idx": int(h1_idx),
        "neckline_right_idx": int(h2_idx),
    }


def _detect_one_ticker(df: pd.DataFrame, time_col: str) -> list:
    df = df.reset_index(drop=True).copy()
    pivots = _extract_pivots(df, left=_PIVOT_LEFT, right=_PIVOT_RIGHT)
    results = []

    if len(pivots) < 5:
        return results

    used_breakouts = set()

    for i in range(len(pivots) - 4):
        p1, p2, p3, p4, p5 = pivots[i:i + 5]

        if [p1["type"], p2["type"], p3["type"], p4["type"], p5["type"]] != ["L", "H", "L", "H", "L"]:
            continue

        ls, h1, head, h2, rs = p1, p2, p3, p4, p5

        ls_price = ls["price"]
        head_price = head["price"]
        rs_price = rs["price"]
        h1_price = h1["price"]
        h2_price = h2["price"]

        if not _prior_downtrend(df, ls["idx"], lookback=_PRIOR_LOOKBACK, min_drop=_MIN_DROP):
            continue

        if not (head_price < ls_price and head_price < rs_price):
            continue

        shoulder_avg = (ls_price + rs_price) / 2.0
        if shoulder_avg <= 0:
            continue
        if abs(ls_price - rs_price) / shoulder_avg > _SHOULDER_SIMILARITY:
            continue

        if (shoulder_avg - head_price) / shoulder_avg < _HEAD_DEPTH:
            continue

        peak_avg = (h1_price + h2_price) / 2.0
        if peak_avg <= 0:
            continue
        if abs(h1_price - h2_price) / peak_avg > _PEAK_SIMILARITY:
            continue

        leg1 = h1["idx"] - ls["idx"]
        leg2 = head["idx"] - h1["idx"]
        leg3 = h2["idx"] - head["idx"]
        leg4 = rs["idx"] - h2["idx"]

        if min(leg1, leg2, leg3, leg4) < _LEG_MIN:
            continue
        if max(leg1, leg2, leg3, leg4) > _LEG_MAX:
            continue

        if rs_price <= head_price:
            continue
        if rs_price < ls_price * _RS_MIN_RATIO:
            continue

        breakout_idx = _confirm_breakout(
            df,
            rs_idx=rs["idx"],
            h1_idx=h1["idx"],
            h1_price=h1_price,
            h2_idx=h2["idx"],
            h2_price=h2_price,
            max_lookahead=_BREAKOUT_LOOKAHEAD,
        )
        if breakout_idx is None:
            continue

        if breakout_idx in used_breakouts:
            continue
        used_breakouts.add(breakout_idx)

        results.append(_build_result(df, time_col, ls, h1, head, h2, rs, breakout_idx))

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