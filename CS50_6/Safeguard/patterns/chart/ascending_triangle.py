import numpy as np
import pandas as pd


PATTERN_NAME = "ascending_triangle"


def standardize_ohlc_columns(df: pd.DataFrame) -> pd.DataFrame:
    """
    Standardize common OHLC column names to:
    ['time', 'open', 'high', 'low', 'close', 'ticker']
    """
    data = df.copy()
    data.columns = data.columns.str.strip()

    rename_map = {}

    for col in data.columns:
        c = str(col).strip().lower()

        # time
        if c in ["time", "datetime", "date", "timestamp"]:
            rename_map[col] = "time"

        # open
        elif c in ["open", "o", "open price", "open_price"]:
            rename_map[col] = "open"

        # high
        elif c in ["high", "h", "high price", "high_price"]:
            rename_map[col] = "high"

        # low
        elif c in ["low", "l", "low price", "low_price"]:
            rename_map[col] = "low"

        # close
        elif c in ["close", "c", "close price", "close_price", "adj close", "adj_close"]:
            rename_map[col] = "close"

        # ticker
        elif c in ["ticker", "symbol", "stock", "code"]:
            rename_map[col] = "ticker"

        # volume
        elif c in ["volume", "vol"]:
            rename_map[col] = "volume"

    data = data.rename(columns=rename_map)

    required = {"open", "high", "low", "close"}
    missing = required - set(data.columns)
    if missing:
        raise ValueError(f"Missing required columns: {missing}. Current columns: {list(data.columns)}")

    if "time" not in data.columns:
        data["time"] = pd.RangeIndex(start=0, stop=len(data), step=1)

    if "ticker" not in data.columns:
        data["ticker"] = "UNKNOWN"

    data["time"] = pd.to_datetime(data["time"], errors="coerce")

    return data


def results_to_df(results):
    """
    Convert list of dict results to DataFrame with consistent columns.
    """
    if not results:
        return pd.DataFrame(columns=[
            "ticker",
            "pattern",
            "pattern_start_time",
            "pattern_end_time",
            "pattern_start_price",
            "pattern_end_price",
            "direction",
            "score",
            "confidence",
            "resistance_level",
            "support_slope",
            "support_intercept",
            "breakout_ready"
        ])
    return pd.DataFrame(results)


def is_pivot_high(highs, i, left=2, right=2):
    center = highs[i]
    for j in range(i - left, i + right + 1):
        if j == i:
            continue
        if highs[j] >= center:
            return False
    return True


def is_pivot_low(lows, i, left=2, right=2):
    center = lows[i]
    for j in range(i - left, i + right + 1):
        if j == i:
            continue
        if lows[j] <= center:
            return False
    return True


def extract_pivots(df: pd.DataFrame, left=2, right=2):
    highs = df["high"].values
    lows = df["low"].values

    pivot_highs = []
    pivot_lows = []

    for i in range(left, len(df) - right):
        if is_pivot_high(highs, i, left, right):
            pivot_highs.append((i, highs[i]))
        if is_pivot_low(lows, i, left, right):
            pivot_lows.append((i, lows[i]))

    return pivot_highs, pivot_lows


def fit_line(points):
    """
    Fit y = m*x + b
    points: list of (x, y)
    """
    if len(points) < 2:
        return None, None
    xs = np.array([p[0] for p in points], dtype=float)
    ys = np.array([p[1] for p in points], dtype=float)
    m, b = np.polyfit(xs, ys, 1)
    return m, b


def line_value(m, b, x):
    return m * x + b


def relative_distance(actual, expected):
    if expected == 0:
        return np.inf
    return abs(actual - expected) / abs(expected)


def deduplicate_overlaps(results, min_gap_bars=8):
    """
    Remove heavily overlapping detections for the same ticker.
    Keep the higher score detection when overlap is too close.
    """
    if not results:
        return results

    temp = sorted(
        results,
        key=lambda x: (x["ticker"], pd.to_datetime(x["pattern_end_time"]), -x["score"])
    )

    deduped = []

    for row in temp:
        if not deduped:
            deduped.append(row)
            continue

        prev = deduped[-1]

        if row["ticker"] != prev["ticker"]:
            deduped.append(row)
            continue

        prev_start = pd.to_datetime(prev["pattern_start_time"])
        prev_end = pd.to_datetime(prev["pattern_end_time"])
        curr_start = pd.to_datetime(row["pattern_start_time"])
        curr_end = pd.to_datetime(row["pattern_end_time"])

        same_end = prev_end == curr_end
        overlap_close = curr_start <= prev_end and curr_end >= prev_start

        if same_end or overlap_close:
            if row["score"] > prev["score"]:
                deduped[-1] = row
        else:
            deduped.append(row)

    return deduped


def _score_triangle(
    resistance_cv,
    support_slope,
    support_fit_error,
    inside_ratio,
    touches_high,
    touches_low,
    close_near_resistance
):
    """
    Build a score for ascending triangle quality.
    """
    # Flat resistance score
    resistance_score = max(0.0, 1.0 - resistance_cv / 0.02)

    # Rising support score
    if support_slope <= 0:
        support_score = 0.0
    else:
        support_score = 1.0

    # Fit quality score
    fit_score = max(0.0, 1.0 - support_fit_error / 0.03)

    # Touch score
    high_touch_score = min(touches_high / 4.0, 1.0)
    low_touch_score = min(touches_low / 4.0, 1.0)
    touch_score = 0.5 * high_touch_score + 0.5 * low_touch_score

    # Near breakout score
    breakout_score = 1.0 if close_near_resistance else 0.6

    score = (
        0.22 * resistance_score +
        0.20 * support_score +
        0.18 * fit_score +
        0.15 * inside_ratio +
        0.15 * touch_score +
        0.10 * breakout_score
    )

    return float(max(0.0, min(score, 1.0)))


def _detect_one_ticker(
    df: pd.DataFrame,
    pivot_left=2,
    pivot_right=2,
    min_bars=24,
    max_bars=80,
    min_high_points=5,
    min_low_points=5,
    resistance_flat_threshold=0.009,
    low_touch_tolerance=0.01,
    high_touch_tolerance=0.01,
    inside_ratio_threshold=0.90,
    breakout_ready_threshold=0.02
):
    """
    Detect ascending triangle within one ticker DataFrame.

    Core rules:
    1. Resistance line is approximately horizontal
    2. Support line slopes upward
    3. Multiple highs touch similar resistance level
    4. Multiple lows are rising
    5. Most prices stay between rising support and flat resistance
    6. Price often compresses toward resistance
    """
    results = []

    if len(df) < min_bars:
        return results

    df = df.sort_values("time").reset_index(drop=True)

    pivot_highs, pivot_lows = extract_pivots(df, left=pivot_left, right=pivot_right)

    if len(pivot_highs) < min_high_points or len(pivot_lows) < min_low_points:
        return results

    closes = df["close"].reset_index(drop=True)

    for start_idx in range(0, len(df) - min_bars + 1):
        max_end = min(len(df) - 1, start_idx + max_bars - 1)
        min_end = start_idx + min_bars - 1

        for end_idx in range(min_end, max_end + 1):
            highs_in_window = [(i, p) for i, p in pivot_highs if start_idx <= i <= end_idx]
            lows_in_window = [(i, p) for i, p in pivot_lows if start_idx <= i <= end_idx]

            if len(highs_in_window) < min_high_points or len(lows_in_window) < min_low_points:
                continue

            high_prices = np.array([p for _, p in highs_in_window], dtype=float)
            low_prices = np.array([p for _, p in lows_in_window], dtype=float)

            # Rule 1: resistance should be flat
            resistance_level = float(np.mean(high_prices))
            if resistance_level <= 0:
                continue

            resistance_cv = float(np.std(high_prices) / resistance_level)
            if resistance_cv > resistance_flat_threshold:
                continue

            # Rule 2: support should rise
            if not all(low_prices[k] > low_prices[k - 1] for k in range(1, len(low_prices))):
                continue

            support_slope, support_b = fit_line(lows_in_window)
            if support_slope is None:
                continue

            if support_slope <= 0:
                continue

            # Rule 3: highs should touch resistance
            high_touch_ok = True
            for _, y in highs_in_window:
                if relative_distance(y, resistance_level) > high_touch_tolerance:
                    high_touch_ok = False
                    break
            if not high_touch_ok:
                continue

            # Rule 4: lows should touch rising support
            low_fit_errors = []
            low_touch_ok = True
            for x, y in lows_in_window:
                pred = line_value(support_slope, support_b, x)
                err = relative_distance(y, pred)
                low_fit_errors.append(err)
                if err > low_touch_tolerance:
                    low_touch_ok = False
                    break
            if not low_touch_ok:
                continue

            support_fit_error = float(np.mean(low_fit_errors)) if low_fit_errors else 1.0

            # Rule 5: resistance should stay above support
            valid_geometry = True
            for x in [start_idx, (start_idx + end_idx) // 2, end_idx]:
                support_now = line_value(support_slope, support_b, x)
                if resistance_level <= support_now:
                    valid_geometry = False
                    break
            if not valid_geometry:
                continue

            # Rule 6: most closes stay inside the triangle
            inside_count = 0
            total_count = end_idx - start_idx + 1

            for i in range(start_idx, end_idx + 1):
                support_now = line_value(support_slope, support_b, i)
                c = closes.iloc[i]

                if support_now * (1 - 0.01) <= c <= resistance_level * (1 + 0.01):
                    inside_count += 1

            inside_ratio = inside_count / max(total_count, 1)
            if inside_ratio < inside_ratio_threshold:
                continue

            # Optional strengthening: last close near resistance means breakout readiness
            last_close = float(closes.iloc[end_idx])
            close_near_resistance = relative_distance(last_close, resistance_level) <= breakout_ready_threshold

            score = _score_triangle(
                resistance_cv=resistance_cv,
                support_slope=support_slope,
                support_fit_error=support_fit_error,
                inside_ratio=inside_ratio,
                touches_high=len(highs_in_window),
                touches_low=len(lows_in_window),
                close_near_resistance=close_near_resistance
            )

            confidence = (
                "high" if score >= 0.85 else
                "medium" if score >= 0.70 else
                "low"
            )

            results.append({
                "ticker": df["ticker"].iloc[0],
                "pattern": PATTERN_NAME,
                "pattern_start_time": df["time"].iloc[start_idx],
                "pattern_end_time": df["time"].iloc[end_idx],
                "pattern_start_price": float(df["close"].iloc[start_idx]),
                "pattern_end_price": float(df["close"].iloc[end_idx]),
                "direction": "bullish",
                "score": round(float(score), 4),
                "confidence": confidence,
                "resistance_level": round(float(resistance_level), 6),
                "support_slope": round(float(support_slope), 8),
                "support_intercept": round(float(support_b), 8),
                "breakout_ready": bool(close_near_resistance)
            })

    return deduplicate_overlaps(results)


def detect(df: pd.DataFrame) -> pd.DataFrame:
    """
    Main detector interface for pattern engine.
    Input:
        df: DataFrame
    Output:
        DataFrame of detections
    """
    data = standardize_ohlc_columns(df)

    needed = ["time", "open", "high", "low", "close", "ticker"]
    data = data[needed].copy()
    data = data.dropna(subset=["open", "high", "low", "close"])

    all_results = []

    for ticker, g in data.groupby("ticker", dropna=False):
        g = g.sort_values("time").reset_index(drop=True)
        ticker_results = _detect_one_ticker(g)
        all_results.extend(ticker_results)

    return results_to_df(all_results)


def detect_ascending_triangle(csv_file="market_data_financial.csv") -> pd.DataFrame:
    """
    Standalone runner for local testing.
    """
    df = pd.read_csv(csv_file)
    results = detect(df)
    return results


if __name__ == "__main__":
    results_df = detect_ascending_triangle("market_data_financial.csv")
    print(results_df)

    if not results_df.empty:
        out_file = "ascending_triangle_results.csv"
        results_df.to_csv(out_file, index=False)
        print(f"\nSaved results to: {out_file}")
    else:
        print("\nNo ascending triangle detected.")