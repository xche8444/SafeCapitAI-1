import pandas as pd
import numpy as np

from detect.utils import standardize_ohlc_columns, results_to_df


PATTERN_NAME = "pennant"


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


def _normalize_standardize_output(data):
    """
    Make this file robust whether detect.utils.standardize_ohlc_columns returns:
    - DataFrame
    - (DataFrame, time_col)
    """
    out = standardize_ohlc_columns(data)

    if isinstance(out, tuple):
        data, time_col = out
    else:
        data = out.copy()
        time_col = "time" if "time" in data.columns else "timestamp"

    if time_col not in data.columns:
        raise ValueError("Missing required time column: time/timestamp")

    return data, time_col


def _get_ticker_value(df: pd.DataFrame):
    if "ticker" in df.columns and len(df) > 0:
        return df["ticker"].iloc[0]
    return "UNKNOWN"


def _fit_line_from_points(x, y):
    coef = np.polyfit(x, y, 1)
    slope = coef[0]
    intercept = coef[1]
    return slope, intercept


def _line_val(slope, intercept, x):
    return slope * x + intercept


def _build_result(df, time_col, pole_start_idx, pole_end_idx, pennant_end_idx, breakout_idx, direction, pole_height):
    ticker = _get_ticker_value(df)

    if direction == "bullish":
        stop_loss = df["low"].iloc[pennant_end_idx]
        target_price = df["close"].iloc[breakout_idx] + pole_height
    else:
        stop_loss = df["high"].iloc[pennant_end_idx]
        target_price = df["close"].iloc[breakout_idx] - pole_height

    return {
        "ticker": ticker,
        "pattern": PATTERN_NAME,
        "direction": direction,
        "pattern_start_time": df[time_col].iloc[pole_start_idx],
        "pattern_end_time": df[time_col].iloc[pennant_end_idx],
        "signal_time": df[time_col].iloc[breakout_idx],
        "entry_price": float(df["close"].iloc[breakout_idx]),
        "stop_loss": float(stop_loss),
        "target_price": float(target_price),
        "pole_start_idx": int(pole_start_idx),
        "pole_end_idx": int(pole_end_idx),
        "pennant_end_idx": int(pennant_end_idx),
    }


def _detect_direction(df: pd.DataFrame, time_col: str, direction: str) -> list:
    """
    Conservative pennant detector:
    - Short strong pole
    - Short converging consolidation
    - Breakout near the end of the sample
    """
    results = []
    used_breakouts = set()
    n = len(df)

    if n < 18:
        return results

    for pole_len in range(6, 13):
        for i in range(pole_len, n - 5):
            pole_start = i - pole_len
            pole_end = i

            start_close = float(df["close"].iloc[pole_start])
            end_close = float(df["close"].iloc[pole_end])

            if start_close <= 0:
                continue

            move = (end_close - start_close) / start_close

            if direction == "bullish":
                if move < 0.07:
                    continue
                pole_height = df["high"].iloc[pole_end] - df["low"].iloc[pole_start]
            else:
                if -move < 0.07:
                    continue
                pole_height = df["high"].iloc[pole_start] - df["low"].iloc[pole_end]

            if pole_height <= 0:
                continue

            # pole should finish with enough room for consolidation + breakout
            if pole_end > int(n * 0.72):
                continue

            for win in range(4, 9):
                end_idx = pole_end + win
                if end_idx + 1 >= n:
                    continue

                window = df.iloc[pole_end + 1:end_idx + 1].copy()
                if len(window) < 4:
                    continue

                x = np.arange(len(window))
                highs = window["high"].to_numpy(dtype=float)
                lows = window["low"].to_numpy(dtype=float)
                closes = window["close"].to_numpy(dtype=float)

                try:
                    up_slope, up_intercept = _fit_line_from_points(x, highs)
                    low_slope, low_intercept = _fit_line_from_points(x, lows)
                except Exception:
                    continue

                width_start = highs[0] - lows[0]
                width_end = highs[-1] - lows[-1]
                if width_start <= 0 or width_end <= 0:
                    continue

                # lines must meaningfully converge
                if (low_slope - up_slope) < 0.008:
                    continue

                # must narrow by at least 22%
                if width_end >= width_start * 0.78:
                    continue

                # consolidation width must be small relative to pole
                if width_start > pole_height * 0.40:
                    continue

                # consolidation should stay near the pole end area, not drift too far
                if abs((np.mean(closes) - df["close"].iloc[pole_end])) / max(abs(df["close"].iloc[pole_end]), 1e-9) > 0.03:
                    continue

                # prices should mostly stay inside the converging lines
                inside_count = 0
                for j in range(len(window)):
                    upper_now = _line_val(up_slope, up_intercept, j)
                    lower_now = _line_val(low_slope, low_intercept, j)
                    c = closes[j]
                    if lower_now * 0.998 <= c <= upper_now * 1.002:
                        inside_count += 1

                if inside_count / len(window) < 0.83:
                    continue

                # breakout must happen shortly after pennant end
                for future_gap in range(1, 4):
                    breakout_idx = end_idx + future_gap
                    if breakout_idx >= n:
                        continue
                    if breakout_idx in used_breakouts:
                        continue

                    upper_break_level = _line_val(up_slope, up_intercept, len(window) + future_gap - 1)
                    lower_break_level = _line_val(low_slope, low_intercept, len(window) + future_gap - 1)
                    close_now = float(df["close"].iloc[breakout_idx])

                    if direction == "bullish":
                        if close_now <= upper_break_level * 1.002:
                            continue
                        if close_now <= df["high"].iloc[pole_end] * 1.0005:
                            continue
                    else:
                        if close_now >= lower_break_level * 0.998:
                            continue
                        if close_now >= df["low"].iloc[pole_end] * 0.9995:
                            continue

                    used_breakouts.add(breakout_idx)

                    results.append(
                        _build_result(
                            df,
                            time_col,
                            pole_start,
                            pole_end,
                            end_idx,
                            breakout_idx,
                            direction,
                            pole_height,
                        )
                    )
                    break

    return results


def _deduplicate_results(results: list) -> list:
    seen = set()
    deduped = []

    for r in results:
        key = (r["ticker"], r["signal_time"], r["direction"])
        if key in seen:
            continue
        seen.add(key)
        deduped.append(r)

    return deduped


def _detect_one_ticker(df: pd.DataFrame, time_col: str) -> list:
    bullish = _detect_direction(df, time_col, "bullish")
    bearish = _detect_direction(df, time_col, "bearish")
    return _deduplicate_results(bullish + bearish)


def detect(df: pd.DataFrame) -> pd.DataFrame:
    data = _fix_columns(df)
    data, time_col = _normalize_standardize_output(data)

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
