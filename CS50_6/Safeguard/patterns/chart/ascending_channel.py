import numpy as np
import pandas as pd


PATTERN_NAME = "ascending_channel"


def standardize_ohlc_columns(df: pd.DataFrame) -> pd.DataFrame:
    """
    Standardize common OHLC column names to:
    ['time', 'open', 'high', 'low', 'close', 'ticker']
    """
    data = df.copy()

    rename_map = {}
    for col in data.columns:
        c = str(col).strip().lower()
        if c in ["time", "datetime", "date", "timestamp"]:
            rename_map[col] = "time"
        elif c in ["open", "o"]:
            rename_map[col] = "open"
        elif c in ["high", "h"]:
            rename_map[col] = "high"
        elif c in ["low", "l"]:
            rename_map[col] = "low"
        elif c in ["close", "c", "adj close", "adj_close"]:
            rename_map[col] = "close"
        elif c in ["ticker", "symbol", "stock", "code"]:
            rename_map[col] = "ticker"
        elif c in ["volume", "vol"]:
            rename_map[col] = "volume"

    data = data.rename(columns=rename_map)

    required = {"open", "high", "low", "close"}
    missing = required - set(data.columns)
    if missing:
        raise ValueError(f"Missing required columns: {missing}")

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
            "upper_slope",
            "lower_slope",
            "channel_width_ratio"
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
    """
    Extract local pivot highs and lows.
    """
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


def deduplicate_overlaps(results, min_separation=8):
    """
    Remove heavily overlapping detections for the same ticker.
    Keep the higher score one when two windows end too close.
    """
    if not results:
        return results

    results = sorted(results, key=lambda x: (x["ticker"], x["pattern_end_time"], -x["score"]))
    deduped = []

    for row in results:
        if not deduped:
            deduped.append(row)
            continue

        prev = deduped[-1]
        same_ticker = row["ticker"] == prev["ticker"]
        if same_ticker:
            prev_end = pd.to_datetime(prev["pattern_end_time"])
            curr_end = pd.to_datetime(row["pattern_end_time"])
            if abs((curr_end - prev_end).total_seconds()) == 0:
                if row["score"] > prev["score"]:
                    deduped[-1] = row
                continue

        deduped.append(row)

    return deduped


def _score_channel(
    upper_slope,
    lower_slope,
    upper_points,
    lower_points,
    upper_b,
    lower_b,
    close_series,
    start_idx,
    end_idx
):
    """
    Build a score from how well the window matches ascending channel rules.
    """

    slope_similarity = 1.0 - min(abs(upper_slope - lower_slope) / max(abs(upper_slope), abs(lower_slope), 1e-9), 1.0)
    slope_positivity = 1.0 if (upper_slope > 0 and lower_slope > 0) else 0.0

    # Pivot fit quality
    upper_fit_errors = []
    for x, y in upper_points:
        pred = line_value(upper_slope, upper_b, x)
        upper_fit_errors.append(relative_distance(y, pred))

    lower_fit_errors = []
    for x, y in lower_points:
        pred = line_value(lower_slope, lower_b, x)
        lower_fit_errors.append(relative_distance(y, pred))

    fit_error = np.mean(upper_fit_errors + lower_fit_errors) if (upper_fit_errors or lower_fit_errors) else 1.0
    fit_score = max(0.0, 1.0 - fit_error / 0.03)

    # Channel width stability
    mid_x = (start_idx + end_idx) / 2
    upper_mid = line_value(upper_slope, upper_b, mid_x)
    lower_mid = line_value(lower_slope, lower_b, mid_x)
    width = upper_mid - lower_mid
    width_ratio = width / max(abs(close_series.iloc[end_idx]), 1e-9)

    if width_ratio <= 0:
        width_score = 0.0
    elif 0.015 <= width_ratio <= 0.25:
        width_score = 1.0
    else:
        width_score = max(0.0, 1.0 - abs(width_ratio - 0.08) / 0.20)

    # Containment score
    inside_count = 0
    total_count = end_idx - start_idx + 1
    tolerance = 0.012

    for i in range(start_idx, end_idx + 1):
        upper_now = line_value(upper_slope, upper_b, i)
        lower_now = line_value(lower_slope, lower_b, i)
        price = close_series.iloc[i]

        if lower_now * (1 - tolerance) <= price <= upper_now * (1 + tolerance):
            inside_count += 1

    contain_score = inside_count / max(total_count, 1)

    score = (
        0.25 * slope_similarity +
        0.20 * slope_positivity +
        0.25 * fit_score +
        0.15 * width_score +
        0.15 * contain_score
    )

    return float(max(0.0, min(score, 1.0))), float(width_ratio)


def _detect_one_ticker(
    df: pd.DataFrame,
    pivot_left=2,
    pivot_right=2,
    min_bars=20,
    max_bars=80,
    min_high_points=4,
    min_low_points=4,
    slope_tolerance_ratio=0.15,
    touch_tolerance=0.01,
    inside_ratio_threshold=0.95
):
    """
    Detect ascending channels within one ticker DataFrame.
    Rules:
    1. Upper trendline slopes upward
    2. Lower trendline slopes upward
    3. Two trendlines are roughly parallel
    4. At least 3 pivot highs and 3 pivot lows support the channel
    5. Pivot highs are increasing, pivot lows are increasing
    6. Most prices stay inside the channel
    """
    results = []
    if len(df) < min_bars:
        return results

    df = df.sort_values("time").reset_index(drop=True)

    pivot_highs, pivot_lows = extract_pivots(df, left=pivot_left, right=pivot_right)

    if len(pivot_highs) < min_high_points or len(pivot_lows) < min_low_points:
        return results

    close_series = df["close"]

    for start_idx in range(0, len(df) - min_bars + 1):
        max_end = min(len(df) - 1, start_idx + max_bars - 1)
        min_end = start_idx + min_bars - 1

        for end_idx in range(min_end, max_end + 1):
            ups = [(i, p) for i, p in pivot_highs if start_idx <= i <= end_idx]
            lows = [(i, p) for i, p in pivot_lows if start_idx <= i <= end_idx]

            if len(ups) < min_high_points or len(lows) < min_low_points:
                continue

            # Enforce rising highs and rising lows
            up_prices = [p for _, p in ups]
            low_prices = [p for _, p in lows]

            if not all(up_prices[k] > up_prices[k - 1] for k in range(1, len(up_prices))):
                continue
            if not all(low_prices[k] > low_prices[k - 1] for k in range(1, len(low_prices))):
                continue

            upper_slope, upper_b = fit_line(ups)
            lower_slope, lower_b = fit_line(lows)

            if upper_slope is None or lower_slope is None:
                continue

            # Both lines must slope upward
            if upper_slope <= 0 or lower_slope <= 0:
                continue

            # Parallel condition
            slope_base = max(abs(upper_slope), abs(lower_slope), 1e-9)
            slope_gap_ratio = abs(upper_slope - lower_slope) / slope_base
            if slope_gap_ratio > slope_tolerance_ratio:
                continue

            # Channel upper must stay above lower
            valid_order = True
            for x in [start_idx, (start_idx + end_idx) // 2, end_idx]:
                upper_val = line_value(upper_slope, upper_b, x)
                lower_val = line_value(lower_slope, lower_b, x)
                if upper_val <= lower_val:
                    valid_order = False
                    break
            if not valid_order:
                continue

            # Pivot touch quality
            touch_ok = True
            for x, y in ups:
                pred = line_value(upper_slope, upper_b, x)
                if relative_distance(y, pred) > touch_tolerance:
                    touch_ok = False
                    break
            if not touch_ok:
                continue

            for x, y in lows:
                pred = line_value(lower_slope, lower_b, x)
                if relative_distance(y, pred) > touch_tolerance:
                    touch_ok = False
                    break
            if not touch_ok:
                continue

            # Most closes should stay inside the channel
            inside_count = 0
            total_count = end_idx - start_idx + 1
            for i in range(start_idx, end_idx + 1):
                upper_now = line_value(upper_slope, upper_b, i)
                lower_now = line_value(lower_slope, lower_b, i)
                c = close_series.iloc[i]

                if lower_now * (1 - 0.01) <= c <= upper_now * (1 + 0.01):
                    inside_count += 1

            inside_ratio = inside_count / max(total_count, 1)
            if inside_ratio < inside_ratio_threshold:
                continue

            score, width_ratio = _score_channel(
                upper_slope=upper_slope,
                lower_slope=lower_slope,
                upper_points=ups,
                lower_points=lows,
                upper_b=upper_b,
                lower_b=lower_b,
                close_series=close_series,
                start_idx=start_idx,
                end_idx=end_idx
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
                "upper_slope": round(float(upper_slope), 8),
                "lower_slope": round(float(lower_slope), 8),
                "channel_width_ratio": round(float(width_ratio), 6),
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


def detect_ascending_channel(csv_file="market_data_financial.csv") -> pd.DataFrame:
    """
    Standalone runner for local testing.
    """
    df = pd.read_csv(csv_file)
    results = detect(df)
    return results


if __name__ == "__main__":
    results_df = detect_ascending_channel("market_data_financial.csv")
    print(results_df)

    if not results_df.empty:
        out_file = "ascending_channel_results.csv"
        results_df.to_csv(out_file, index=False)
        print(f"\nSaved results to: {out_file}")
    else:
        print("\nNo ascending channel detected.")