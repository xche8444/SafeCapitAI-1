import pandas as pd
from detect import momentum, slope
from detect.before import higher_high as before_higher_high, lower_low as before_lower_low
from detect.after import higher_high as after_higher_high, lower_low as after_lower_low
from detect.pivots import extract_pivots, fit_line
from detect.utils import make_result, CFG, standardize_ohlc_columns


def _get_cfg(name, default):
    return getattr(CFG, name, default)


def _safe_div(a, b):
    return a / b if b not in (0, None) else None


def _line_y(m, b, x):
    return m * x + b


def _is_monotonic_desc(values, tolerance=0.0):
    """
    Determine whether a sequence is monotonically decreasing overall.
    """
    if len(values) < 2:
        return False
    for prev, curr in zip(values[:-1], values[1:]):
        if curr > prev * (1 + tolerance):
            return False
    return True


def _is_monotonic_asc(values, tolerance=0.0):
    """
    Determine whether a sequence is monotonically increasing overall.
    """
    if len(values) < 2:
        return False
    for prev, curr in zip(values[:-1], values[1:]):
        if curr < prev * (1 - tolerance):
            return False
    return True


def _compute_apex(m_high, b_high, m_low, b_low):
    """
    Compute the x-coordinate of the intersection of two trend lines.
    """
    denom = m_high - m_low
    if abs(denom) < 1e-12:
        return None
    return (b_low - b_high) / denom


def detect_basic(df: pd.DataFrame, i: int):
    """
    Detect only the structural body of the Symmetrical Triangle; final breakout confirmation is not handled here.
    """
    start = max(0, i - CFG.triangle_window)
    pivots = extract_pivots(df, start, i, CFG.pivot_window)

    if len(pivots) < 6:
        return None

    recent = pivots[-6:]
    seq = ''.join(p['type'] for p in recent)

    if seq not in ('HLHLHL', 'LHLHLH'):
        return None

    highs = [(p['idx'], p['price']) for p in recent if p['type'] == 'H']
    lows = [(p['idx'], p['price']) for p in recent if p['type'] == 'L']

    if len(highs) < 3 or len(lows) < 3:
        return None

    high_idxs = [x for x, _ in highs]
    low_idxs = [x for x, _ in lows]
    high_prices = [y for _, y in highs]
    low_prices = [y for _, y in lows]

    monotonic_tolerance = _get_cfg('triangle_monotonic_tolerance', 0.015)
    cond_highs = _is_monotonic_desc(high_prices, monotonic_tolerance)
    cond_lows = _is_monotonic_asc(low_prices, monotonic_tolerance)

    if not (cond_highs and cond_lows):
        return None

    m_high, b_high = fit_line(highs)
    m_low, b_low = fit_line(lows)

    if not (m_high < 0 and m_low > 0):
        return None

    x_start = recent[0]['idx']
    x_end = recent[-1]['idx']

    upper_start = _line_y(m_high, b_high, x_start)
    lower_start = _line_y(m_low, b_low, x_start)
    upper_end = _line_y(m_high, b_high, x_end)
    lower_end = _line_y(m_low, b_low, x_end)

    width_start = upper_start - lower_start
    width_end = upper_end - lower_end

    if width_start <= 0 or width_end <= 0:
        return None

    if width_end >= width_start:
        return None

    min_contraction_ratio = _get_cfg('triangle_min_contraction_ratio', 0.15)
    contraction = _safe_div(width_start - width_end, width_start)
    if contraction is None or contraction < min_contraction_ratio:
        return None

    apex_x = _compute_apex(m_high, b_high, m_low, b_low)
    if apex_x is None:
        return None

    if apex_x <= x_end:
        return None

    triangle_span = x_end - x_start
    if triangle_span <= 0:
        return None

    max_apex_multiple = _get_cfg('triangle_max_apex_multiple', 4.0)
    if apex_x > x_start + triangle_span * max_apex_multiple:
        return None

    progress = _safe_div(i - x_start, apex_x - x_start)
    min_progress = _get_cfg('triangle_min_progress', 0.30)
    max_progress = _get_cfg('triangle_max_progress', 0.99)

    if progress is None or not (min_progress <= progress <= max_progress):
        return None

    min_touch_gap = _get_cfg('triangle_min_touch_gap', 2)
    all_touch_idxs = sorted([p['idx'] for p in recent])
    for prev_idx, curr_idx in zip(all_touch_idxs[:-1], all_touch_idxs[1:]):
        if curr_idx - prev_idx < min_touch_gap:
            return None


    max_fit_error = _get_cfg('triangle_max_fit_error', 0.03)

    for x, y in highs:
        y_hat = _line_y(m_high, b_high, x)
        err = abs(y - y_hat) / abs(y) if y != 0 else 0
        if err > max_fit_error:
            return None

    for x, y in lows:
        y_hat = _line_y(m_low, b_low, x)
        err = abs(y - y_hat) / abs(y) if y != 0 else 0
        if err > max_fit_error:
            return None

    upper_now = _line_y(m_high, b_high, i)
    lower_now = _line_y(m_low, b_low, i)
    if upper_now <= lower_now:
        return None

    return {
        'pattern_start_idx': x_start,
        'pattern_end_idx': x_end,
        'scan_idx': i,
        'pivot_sequence': seq,
        'pivots': recent,
        'highs': high_prices,
        'lows': low_prices,
        'high_indices': high_idxs,
        'low_indices': low_idxs,
        'upper_line': (m_high, b_high),
        'lower_line': (m_low, b_low),
        'width_start': width_start,
        'width_end': width_end,
        'contraction_ratio': contraction,
        'apex_idx': apex_x,
        'progress_ratio': progress,
    }


def confirm_breakout(df: pd.DataFrame, basic: dict):
    """
    Check whether a valid breakout occurs within a window after the triangle ends.
    """
    end_idx = basic['pattern_end_idx']
    breakout_window = _get_cfg('triangle_breakout_window', 6)
    use_close_only = _get_cfg('triangle_breakout_use_close_only', True)

    future_start = end_idx + 1
    future_end = min(len(df), end_idx + 1 + breakout_window)

    if future_start >= len(df):
        return {
            'breakout': 'neutral',
            'breakout_idx': None,
            'breakout_price': None,
            'breakout_line_value': None,
        }

    m_high, b_high = basic['upper_line']
    m_low, b_low = basic['lower_line']

    for j in range(future_start, future_end):
        upper_j = _line_y(m_high, b_high, j)
        lower_j = _line_y(m_low, b_low, j)

        close_j = df['close'].iloc[j]
        high_j = df['high'].iloc[j] if 'high' in df.columns else close_j
        low_j = df['low'].iloc[j] if 'low' in df.columns else close_j

        if use_close_only:
            bullish_break = close_j > upper_j * (1 + CFG.breakout_tolerance)
            bearish_break = close_j < lower_j * (1 - CFG.breakout_tolerance)
        else:
            bullish_break = high_j > upper_j * (1 + CFG.breakout_tolerance)
            bearish_break = low_j < lower_j * (1 - CFG.breakout_tolerance)

        if bullish_break:
            return {
                'breakout': 'bullish_breakout',
                'breakout_idx': j,
                'breakout_close': float(close_j),
                'breakout_line_value': float(upper_j),
            }

        if bearish_break:
            return {
                'breakout': 'bearish_breakout',
                'breakout_idx': j,
                'breakout_close': float(close_j),
                'breakout_line_value': float(lower_j),
            }

    return {
        'breakout': 'neutral',
        'breakout_idx': None,
        'breakout_close': None,
        'breakout_line_value': None,
    }


def detect(df: pd.DataFrame):
    """
    Main detection function for Symmetrical Triangle.
    """
    df = standardize_ohlc_columns(df)
    results = []
    seen = set()

    ticker = str(df['ticker'].iloc[0]) if 'ticker' in df.columns and len(df) > 0 else 'UNKNOWN'
    start_i = max(CFG.triangle_window, CFG.slope_length, CFG.ma_length)

    for i in range(start_i, len(df) - 1):
        basic = detect_basic(df, i)
        if basic is None:
            continue

        start_idx = basic['pattern_start_idx']
        end_idx = basic['pattern_end_idx']

        key = (start_idx, end_idx, basic['pivot_sequence'])
        if key in seen:
            continue

        pre_anchor = max(0, start_idx - 1)

        bullish_context = momentum.bullish(df, pre_anchor) and (
            before_higher_high(df, pre_anchor) or slope.up(df, pre_anchor)
        )
        bearish_context = momentum.bearish(df, pre_anchor) and (
            before_lower_low(df, pre_anchor) or slope.down(df, pre_anchor)
        )

        pre_ok = bullish_context or bearish_context
        require_pre_context = _get_cfg('triangle_require_pre_context', False)
        if require_pre_context and not pre_ok:
            continue

        breakout_info = confirm_breakout(df, basic)
        breakout_type = breakout_info['breakout']

        if breakout_type == 'neutral':
            continue

        breakout_idx = breakout_info['breakout_idx']

        if breakout_type == 'bullish_breakout':
            direction = 'bullish'
            post_ok = momentum.bullish(df, breakout_idx) and (
                after_higher_high(df, breakout_idx) or slope.up(df, breakout_idx)
            )
            require_post_context = _get_cfg('triangle_require_post_context', False)
            if require_post_context and not post_ok:
                continue

        elif breakout_type == 'bearish_breakout':
            direction = 'bearish'
            post_ok = momentum.bearish(df, breakout_idx) and (
                after_lower_low(df, breakout_idx) or slope.down(df, breakout_idx)
            )
            require_post_context = _get_cfg('triangle_require_post_context', False)
            if require_post_context and not post_ok:
                continue

        else:
            continue

        extra = dict(basic)
        extra.update(breakout_info)
        extra['pre_context'] = (
            'bullish' if bullish_context and not bearish_context
            else 'bearish' if bearish_context and not bullish_context
            else 'mixed'
        )

        results.append(
            make_result(
                df=df,
                ticker=ticker,
                pattern='Symmetrical Triangle',
                pattern_type='chart',
                direction_bias=direction,
                start_idx=start_idx,
                end_idx=end_idx,
                pre_trend_ok=pre_ok,
                post_trend_ok=post_ok,
                extra=extra
            )
        )

        seen.add(key)

    return results