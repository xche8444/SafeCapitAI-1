# Checks for trends BEFORE the detected pattern

def lower_low(df, i, swing_window=3):
    if i < swing_window * 2:
        return False

    prev_low = df["Low"].iloc[i-swing_window:i].min()
    prev_prev_low = df["Low"].iloc[i-swing_window*2 : i-swing_window].min()

    return prev_low < prev_prev_low

def higher_high(df, i, swing_window=3):
    if i < swing_window * 2:
        return False

    prev_high = df["High"].iloc[i-swing_window:i].max()
    prev_prev_high = df["High"].iloc[i-swing_window*2 : i-swing_window].max()

    return prev_high > prev_prev_high