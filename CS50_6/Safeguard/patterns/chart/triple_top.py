import pandas as pd
from detect import momentum, slope
from detect.before import higher_high as before_higher_high
from detect.after import lower_low as after_lower_low
from detect.pivots import extract_pivots
from detect.utils import make_result, CFG, standardize_ohlc_columns

# ── Triple Top detection parameters ─────────────────────────
_TT_PIVOT_LEFT              = 3
_TT_TOP_TOLERANCE           = 0.04
_TT_SUPPORT_TOLERANCE       = 0.03
_TT_MIN_RETRACEMENT         = 0.02
_TT_MIN_PEAK_BARS           = 3
_TT_MAX_PEAK_BARS           = 60
_TT_PEAK_SYMMETRY_TOLERANCE = 0.6
_TT_BREAKOUT_TOLERANCE      = 0.005
_TT_BREAKOUT_WINDOW         = 10


def _safe_div(a, b):
    return a / b if b not in (0, None) else None


def _get_cfg(name, default):
    return getattr(CFG, name, default)


def detect_basic(df: pd.DataFrame, i: int):
    """
    Detect the basic structure of a Triple Top without final confirmation of prior trend or subsequent breakout.
    Returns the basic pattern information, or None if criteria are not met.
    """
    start = max(0, i - CFG.chart_window)
    pivots = extract_pivots(df, start, i, _TT_PIVOT_LEFT)

    # Triple Top requires at least 5 key pivot points: H L H L H
    if len(pivots) < 5:
        return None

    recent = pivots[-5:]
    seq = ''.join(p['type'] for p in recent)
    if seq != 'HLHLH':
        return None

    # recent stores full pivot information to allow subsequent use of idx and price
    P1, T1, P2, T2, P3 = recent

    p1, t1, p2, t2, p3 = P1['price'], T1['price'], P2['price'], T2['price'], P3['price']
    top_mean = (p1 + p2 + p3) / 3.0
    support = (t1 + t2) / 2.0

    if top_mean == 0 or support == 0:
        return None

    # 1. The three tops must be close to each other
    cond_top = (
        abs(p1 - p2) / top_mean <= _TT_TOP_TOLERANCE and
        abs(p2 - p3) / top_mean <= _TT_TOP_TOLERANCE and
        abs(p1 - p3) / top_mean <= _TT_TOP_TOLERANCE
    )

    # 2. The two troughs must be close to each other, forming a support zone
    cond_support = abs(t1 - t2) / abs(support) <= _TT_SUPPORT_TOLERANCE

    if not (cond_top and cond_support):
        return None

    # 3. Retracement depth must be sufficient to avoid misidentifying high-level consolidation as Triple Top
    min_retracement = _TT_MIN_RETRACEMENT
    retr1 = _safe_div(p1 - t1, p1)
    retr2 = _safe_div(p2 - t2, p2)
    retr3 = _safe_div(p3 - support, p3)

    if retr1 is None or retr2 is None or retr3 is None:
        return None

    cond_retracement = (
        retr1 >= min_retracement and
        retr2 >= min_retracement and
        retr3 >= min_retracement
    )

    if not cond_retracement:
        return None

    # 4. The three tops must have reasonable time spacing between them
    min_peak_bars = _TT_MIN_PEAK_BARS
    max_peak_bars = _TT_MAX_PEAK_BARS

    d12 = P2['idx'] - P1['idx']
    d23 = P3['idx'] - P2['idx']

    cond_spacing = (
        d12 >= min_peak_bars and
        d23 >= min_peak_bars and
        d12 <= max_peak_bars and
        d23 <= max_peak_bars
    )

    if not cond_spacing:
        return None

    # 5. Left and right structure should not be too asymmetric
    symmetry_tolerance = _TT_PEAK_SYMMETRY_TOLERANCE
    larger = max(d12, d23)
    smaller = min(d12, d23)

    cond_symmetry = smaller > 0 and (larger - smaller) / larger <= symmetry_tolerance
    if not cond_symmetry:
        return None

    return {
        'pattern_start_idx': P1['idx'],
        'pattern_end_idx': P3['idx'],
        'support': support,
        'tops': [p1, p2, p3],
        'troughs': [t1, t2],
        'top_mean': top_mean,
        'retracements': [retr1, retr2, retr3],
        'peak_distances': [d12, d23],
        'pivot_points': recent,
    }


def confirm_breakdown(df: pd.DataFrame, basic: dict):
    """
    Check whether the price effectively breaks below the support level within a future window after the 3rd top.
    Returns confirmation information.
    """
    end_idx = basic['pattern_end_idx']
    breakout_window = _TT_BREAKOUT_WINDOW

    future_start = end_idx + 1
    future_end = min(end_idx + 1 + breakout_window, len(df))

    if future_start >= len(df):
        return {
            'support_break': False,
            'breakout_idx': None,
            'breakout_close': None
        }

    closes = df['close'].iloc[future_start:future_end]
    threshold = basic['support'] * (1 - _TT_BREAKOUT_TOLERANCE)

    broken = closes < threshold
    if not broken.any():
        return {
            'support_break': False,
            'breakout_idx': None,
            'breakout_close': None
        }

    breakout_rel_idx = broken.idxmax()
    breakout_close = df.loc[breakout_rel_idx, 'close']

    return {
        'support_break': True,
        'breakout_idx': breakout_rel_idx,
        'breakout_close': breakout_close
    }


def detect(df: pd.DataFrame):
    """
    Detect Triple Top.
    Rules:
    1. There is an uptrend before the pattern
    2. Pattern structure is H L H L H
    3. Three tops are close; two troughs are close
    4. Retracement is sufficiently pronounced
    5. Spacing between tops is reasonable
    6. Price breaks below support within several candlesticks after the 3rd top
    7. Ideally continues to weaken after the breakout
    """
    df = standardize_ohlc_columns(df)   # Ensure 'close' / 'Close' column names are normalized
    results = []
    seen = set()

    ticker = str(df['ticker'].iloc[0]) if 'ticker' in df.columns and len(df) > 0 else 'UNKNOWN'
    start_i = max(CFG.chart_window, CFG.slope_length, CFG.ma_length)

    for i in range(start_i, len(df) - 1):
        basic = detect_basic(df, i)
        if basic is None:
            continue

        start_idx = basic['pattern_start_idx']
        end_idx = basic['pattern_end_idx']

        # Deduplication to avoid outputting the same pattern more than once
        key = (start_idx, end_idx)
        if key in seen:
            continue

        # Prior trend should be checked before the pattern starts, not at the 3rd top's position
        pre_anchor = max(0, start_idx - 1)
        pre_ok = (
            before_higher_high(df, pre_anchor) or
            momentum.bullish(df, pre_anchor)
        )

        if not pre_ok:
            continue

        # Breakout confirmation
        breakout_info = confirm_breakdown(df, basic)
        if not breakout_info['support_break']:
            continue

        breakout_idx = breakout_info['breakout_idx']

        # Post-breakout weakness confirmation
        post_ok = (
            after_lower_low(df, breakout_idx) or
            momentum.bearish(df, breakout_idx)
        )

        if not post_ok:
            continue

        basic.update(breakout_info)

        results.append(
            make_result(
                df=df,
                ticker=ticker,
                pattern_name='Triple Top',
                pattern_type='chart',
                direction='bearish',
                start_idx=start_idx,
                end_idx=end_idx,
                pre_ok=pre_ok,
                post_ok=post_ok,
                extra=basic
            )
        )

        seen.add(key)

    return results