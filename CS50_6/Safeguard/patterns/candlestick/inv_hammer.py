import pandas as pd
from detect import momentum, slope
from detect.before import lower_low as before_lower_low
from detect.after import higher_high as after_higher_high
from detect.utils import candle_features, make_result, CFG, standardize_ohlc_columns


def is_inverted_hammer(open_, high, low, close):
    """
    Determine whether a single candlestick meets the shape requirements for an Inverted Hammer.
    """
    f = candle_features(open_, high, low, close)

    if f['range'] <= 0:
        return False

    body = f['body']
    total_range = f['range']
    upper_shadow = f['upper_shadow']
    lower_shadow = f['lower_shadow']

    body_bottom = min(open_, close)
    body_mid = (open_ + close) / 2

    small_body = f['body_ratio'] <= CFG.small_body_ratio
    long_upper_shadow = upper_shadow >= CFG.long_shadow_ratio * max(body, 1e-9)
    short_lower_shadow = lower_shadow <= 0.25 * total_range
    body_near_low = (body_bottom - low) <= 0.20 * total_range
    body_in_lower_zone = body_mid <= low + 0.40 * total_range

    return (
        small_body and
        long_upper_shadow and
        short_lower_shadow and
        body_near_low and
        body_in_lower_zone
    )


def has_prior_downtrend(df: pd.DataFrame, i: int):
    """
    Determine whether a downtrend exists before the current candlestick.
    """
    return (
        momentum.bearish(df, i) and
        (
            before_lower_low(df, i) or
            slope.down(df, i)
        )
    )


def has_bullish_confirmation(df: pd.DataFrame, i: int):
    """
    Determine whether bullish confirmation appears after the Inverted Hammer.
    """
    return (
        after_higher_high(df, i) or
        momentum.bullish(df, i) or
        slope.up(df, i)
    )


def detect(df: pd.DataFrame):
    """
    Detect Inverted Hammer patterns in the data.
    """
    results = []

    if df is None or len(df) == 0:
        return results

    df = standardize_ohlc_columns(df)

    required_cols = {'open', 'high', 'low', 'close'}
    if not required_cols.issubset(df.columns):
        return results

    ticker = str(df['ticker'].iloc[0]) if 'ticker' in df.columns else 'UNKNOWN'

    start_i = max(CFG.slope_length, CFG.ma_length)
    end_i = len(df) - CFG.slope_length - 1

    if end_i <= start_i:
        return results

    for i in range(start_i, end_i):
        row = df.iloc[i]

        open_ = row['open']
        high = row['high']
        low = row['low']
        close = row['close']

        if not is_inverted_hammer(open_, high, low, close):
            continue

        pre_ok = has_prior_downtrend(df, i)
        post_ok = has_bullish_confirmation(df, i)

        extra = {
            'candle_index': int(i),
            'open': float(open_),
            'high': float(high),
            'low': float(low),
            'close': float(close)
        }

        results.append(
            make_result(
                df=df,
                ticker=ticker,
                pattern='Inverted Hammer',
                pattern_type='candlestick',
                direction_bias='bullish',
                start_idx=i,
                end_idx=i,
                pre_trend_ok=pre_ok,
                post_trend_ok=post_ok,
                extra=extra
            )
        )

    return results