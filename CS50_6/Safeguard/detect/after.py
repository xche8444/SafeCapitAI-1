# Checks for trends AFTER the detected pattern

def lower_low(df, i, swing_window=3):
    if i + swing_window * 2 >= len(df):
        return False

    next_low = df["Low"].iloc[i+1:i+swing_window+1].min()
    next_next_low = df["Low"].iloc[i+swing_window+1 : i+swing_window*2+1].min()

    return next_low < next_next_low

def higher_high(df, i, swing_window=3):
    if i + swing_window * 2 >= len(df):
        return False

    next_high = df["High"].iloc[i+1:i+swing_window+1].max()
    next_next_high = df["High"].iloc[i+swing_window+1 : i+swing_window*2+1].max()

    return next_high > next_next_high

def detect(df):
    print("RUNNING AFTER DETECT")

    for i in range(len(df) - 10):
        if lower_low(df, i) or higher_high(df, i):
            return True

    return False