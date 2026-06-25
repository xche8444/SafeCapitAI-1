import numpy as np
import pandas as pd

from detect.utils import standardize_ohlc_columns


def _safe_div(a, b):
    if b is None or pd.isna(b) or b == 0:
        return None
    return a / b


def _fit_line(xs, ys):
    """
    Fit a simple line y = m*x + c.
    Returns (m, c). If not enough points, returns (None, None).
    """
    if len(xs) < 2 or len(ys) < 2:
        return None, None
    try:
        m, c = np.polyfit(xs, ys, 1)
        return float(m), float(c)
    except Exception:
        return None, None


def _line_value(m, c, x):
    if m is None or c is None:
        return None
    return m * x + c


def _is_pivot_high(highs, i, left=2, right=2):
    center = highs[i]
    if pd.isna(center):
        return False
    for j in range(i - left, i + right + 1):
        if j == i:
            continue
        if j < 0 or j >= len(highs):
            return False
        if highs[j] >= center:
            return False
    return True


def _is_pivot_low(lows, i, left=2, right=2):
    center = lows[i]
    if pd.isna(center):
        return False
    for j in range(i - left, i + right + 1):
        if j == i:
            continue
        if j < 0 or j >= len(lows):
            return False
        if lows[j] <= center:
            return False
    return True


def _extract_pivots(window_df, left=2, right=2):
    """
    Extract local pivot highs and lows inside the window.
    Returns a list of dicts:
    {
        "idx": int,
        "type": "H" or "L",
        "price": float
    }
    """
    highs = window_df["high"].values
    lows = window_df["low"].values

    pivots = []
    for i in range(left, len(window_df) - right):
        if _is_pivot_high(highs, i, left=left, right=right):
            pivots.append({"idx": i, "type": "H", "price": float(highs[i])})
        elif _is_pivot_low(lows, i, left=left, right=right):
            pivots.append({"idx": i, "type": "L", "price": float(lows[i])})

    pivots.sort(key=lambda x: x["idx"])
    return pivots


def _get_pretrend(df, start_idx, lookback=10, min_drop_pct=0.03):
    """
    Check whether price was in a downtrend before the candidate window.
    """
    if start_idx <= lookback:
        return False, None

    prev = df.iloc[start_idx - lookback:start_idx]
    if len(prev) < lookback:
        return False, None

    start_close = float(prev["close"].iloc[0])
    end_close = float(prev["close"].iloc[-1])

    if start_close <= 0:
        return False, None

    drop_pct = (start_close - end_close) / start_close
    return drop_pct >= min_drop_pct, drop_pct


def _split_pivots_around_middle(pivots, mid_idx):
    left_half = [p for p in pivots if p["idx"] <= mid_idx]
    right_half = [p for p in pivots if p["idx"] >= mid_idx]
    return left_half, right_half


def _collect_by_type(pivots, pivot_type):
    return [p for p in pivots if p["type"] == pivot_type]


def _diamond_bottom_in_window(
    window_df,
    min_pivots=6,
    pivot_left=2,
    pivot_right=2,
    min_width=12,
    min_height_ratio=0.03,
    breakout_margin=0.002,
):
    """
    Strict diamond bottom check on a local window.

    Returns:
        (matched: bool, details: dict)
    """
    n = len(window_df)
    if n < min_width:
        return False, {}

    pivots = _extract_pivots(window_df, left=pivot_left, right=pivot_right)
    if len(pivots) < min_pivots:
        return False, {}

    highs_all = _collect_by_type(pivots, "H")
    lows_all = _collect_by_type(pivots, "L")
    if len(highs_all) < 3 or len(lows_all) < 3:
        return False, {}

    # Window scale checks
    highest = float(window_df["high"].max())
    lowest = float(window_df["low"].min())
    if lowest <= 0:
        return False, {}

    total_height = highest - lowest
    height_ratio = total_height / lowest
    if height_ratio < min_height_ratio:
        return False, {}

    mid_idx = n // 2
    left_half, right_half = _split_pivots_around_middle(pivots, mid_idx)

    left_highs = _collect_by_type(left_half, "H")
    left_lows = _collect_by_type(left_half, "L")
    right_highs = _collect_by_type(right_half, "H")
    right_lows = _collect_by_type(right_half, "L")

    if len(left_highs) < 2 or len(left_lows) < 2 or len(right_highs) < 2 or len(right_lows) < 2:
        return False, {}

    # -----------------------------
    # 1. Expansion in first half
    #    highs rising, lows falling
    # -----------------------------
    left_highs_sorted = sorted(left_highs, key=lambda x: x["idx"])
    left_lows_sorted = sorted(left_lows, key=lambda x: x["idx"])

    left_high_expand = left_highs_sorted[-1]["price"] > left_highs_sorted[0]["price"]
    left_low_expand = left_lows_sorted[-1]["price"] < left_lows_sorted[0]["price"]

    if not (left_high_expand and left_low_expand):
        return False, {}

    # -----------------------------
    # 2. Contraction in second half
    #    highs falling, lows rising
    # -----------------------------
    right_highs_sorted = sorted(right_highs, key=lambda x: x["idx"])
    right_lows_sorted = sorted(right_lows, key=lambda x: x["idx"])

    right_high_contract = right_highs_sorted[-1]["price"] < right_highs_sorted[0]["price"]
    right_low_contract = right_lows_sorted[-1]["price"] > right_lows_sorted[0]["price"]

    if not (right_high_contract and right_low_contract):
        return False, {}

    # -----------------------------
    # 3. Lowest low should be around middle
    # -----------------------------
    min_low_idx = int(window_df["low"].idxmin() - window_df.index[0])
    if not (n * 0.25 <= min_low_idx <= n * 0.75):
        return False, {}

    # -----------------------------
    # 4. Fit contracting upper/lower lines on right half
    # -----------------------------
    rh_x = [p["idx"] for p in right_highs_sorted]
    rh_y = [p["price"] for p in right_highs_sorted]
    rl_x = [p["idx"] for p in right_lows_sorted]
    rl_y = [p["price"] for p in right_lows_sorted]

    upper_m, upper_c = _fit_line(rh_x, rh_y)
    lower_m, lower_c = _fit_line(rl_x, rl_y)

    if upper_m is None or lower_m is None:
        return False, {}

    # For diamond bottom contraction on right side:
    # upper line should slope down, lower line should slope up
    if not (upper_m < 0 and lower_m > 0):
        return False, {}

    # -----------------------------
    # 5. Breakout above upper line near the end
    # -----------------------------
    last_local_idx = n - 1
    upper_at_last = _line_value(upper_m, upper_c, last_local_idx)
    if upper_at_last is None:
        return False, {}

    last_close = float(window_df["close"].iloc[-1])
    breakout_ok = last_close > upper_at_last * (1 + breakout_margin)
    if not breakout_ok:
        return False, {}

    # -----------------------------
    # 6. Ensure shape is not too skewed
    # -----------------------------
    left_span = max(p["idx"] for p in left_half) - min(p["idx"] for p in left_half)
    right_span = max(p["idx"] for p in right_half) - min(p["idx"] for p in right_half)
    if left_span < 3 or right_span < 3:
        return False, {}

    span_balance = _safe_div(min(left_span, right_span), max(left_span, right_span))
    if span_balance is None or span_balance < 0.4:
        return False, {}

    # -----------------------------
    # 7. Width expansion then contraction check
    # -----------------------------
    # Approximate width by top-bottom distance in left and right sections
    left_width_start = abs(left_highs_sorted[0]["price"] - left_lows_sorted[0]["price"])
    left_width_end = abs(left_highs_sorted[-1]["price"] - left_lows_sorted[-1]["price"])
    right_width_start = abs(right_highs_sorted[0]["price"] - right_lows_sorted[0]["price"])
    right_width_end = abs(right_highs_sorted[-1]["price"] - right_lows_sorted[-1]["price"])

    left_widening = left_width_end > left_width_start
    right_narrowing = right_width_end < right_width_start

    if not (left_widening and right_narrowing):
        return False, {}

    # Confidence
    breakout_strength = _safe_div(last_close - upper_at_last, upper_at_last)
    if breakout_strength is None:
        breakout_strength = 0.0

    confidence = 0.5
    confidence += min(0.2, max(0.0, height_ratio))
    confidence += min(0.2, max(0.0, breakout_strength * 10))
    confidence += 0.1 if span_balance >= 0.7 else 0.0
    confidence = max(0.0, min(1.0, confidence))

    details = {
        "pivots_count": len(pivots),
        "high_pivots_count": len(highs_all),
        "low_pivots_count": len(lows_all),
        "min_low_local_idx": min_low_idx,
        "height_ratio": round(height_ratio, 6),
        "upper_slope": round(upper_m, 6),
        "lower_slope": round(lower_m, 6),
        "upper_line_last": round(upper_at_last, 6),
        "last_close": round(last_close, 6),
        "breakout_strength": round(breakout_strength, 6),
        "span_balance": round(span_balance, 6),
        "confidence": round(confidence, 4),
        "pivot_sequence": "".join([p["type"] for p in pivots]),
    }
    return True, details


def detect(
    df: pd.DataFrame,
    window_size: int = 24,
    step: int = 1,
    pretrend_lookback: int = 10,
    min_pretrend_drop_pct: float = 0.03,
    pivot_left: int = 2,
    pivot_right: int = 2,
    min_pivots: int = 6,
    min_height_ratio: float = 0.03,
    breakout_margin: float = 0.002,
    dedup_overlap: int = 8,
):
    """
    Strict Diamond Bottom detector.

    Parameters
    ----------
    df : pd.DataFrame
        One ticker OHLC dataframe.

    Returns
    -------
    list[dict]
        Compatible with your engine.
    """
    if df is None or df.empty:
        return []

    df = standardize_ohlc_columns(df).copy()

    required_cols = {"open", "high", "low", "close"}
    missing_cols = required_cols - set(df.columns)
    if missing_cols:
        raise ValueError(f"diamond_bottom detect() missing required columns: {missing_cols}")

    if "timestamp" not in df.columns:
        raise ValueError("diamond_bottom detect() requires a 'timestamp' column.")

    if "ticker" not in df.columns:
        df["ticker"] = "UNKNOWN"

    df = df.sort_values("timestamp").reset_index(drop=True)
    df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")

    results = []
    last_kept_end = -999999

    n = len(df)
    if n < window_size:
        return results

    for start in range(0, n - window_size + 1, step):
        end = start + window_size - 1

        # simple de duplication by overlap
        if end - last_kept_end <= dedup_overlap:
            continue

        pretrend_ok, pretrend_drop_pct = _get_pretrend(
            df,
            start_idx=start,
            lookback=pretrend_lookback,
            min_drop_pct=min_pretrend_drop_pct,
        )
        if not pretrend_ok:
            continue

        window_df = df.iloc[start:end + 1].copy()
        matched, details = _diamond_bottom_in_window(
            window_df=window_df,
            min_pivots=min_pivots,
            pivot_left=pivot_left,
            pivot_right=pivot_right,
            min_width=12,
            min_height_ratio=min_height_ratio,
            breakout_margin=breakout_margin,
        )

        if not matched:
            continue

        start_time = window_df["timestamp"].iloc[0]
        end_time = window_df["timestamp"].iloc[-1]

        # semantic score:
        # Diamond Bottom is usually bullish reversal after a decline
        score = 1

        results.append({
            "ticker": window_df["ticker"].iloc[0],
            "pattern": "diamond_bottom",
            "direction": "bullish",
            "pattern_start_time": start_time,
            "pattern_end_time": end_time,
            "start_index": int(start),
            "end_index": int(end),
            "score": score,
            "confidence": details.get("confidence"),
            "pretrend_drop_pct": round(pretrend_drop_pct, 6) if pretrend_drop_pct is not None else None,
            "pivots_count": details.get("pivots_count"),
            "high_pivots_count": details.get("high_pivots_count"),
            "low_pivots_count": details.get("low_pivots_count"),
            "height_ratio": details.get("height_ratio"),
            "upper_slope": details.get("upper_slope"),
            "lower_slope": details.get("lower_slope"),
            "breakout_strength": details.get("breakout_strength"),
            "span_balance": details.get("span_balance"),
            "pivot_sequence": details.get("pivot_sequence"),
        })

        last_kept_end = end

    return results


if __name__ == "__main__":
    test_file = "market_data_financial.csv"
    raw = pd.read_csv(test_file)
    raw = standardize_ohlc_columns(raw)

    for ticker, g in raw.groupby("ticker"):
        g = g.sort_values("timestamp").reset_index(drop=True)
        out = detect(g)
        print(f"{ticker}: {len(out)} diamond_bottom detections")
        if out:
            print(pd.DataFrame(out).head())