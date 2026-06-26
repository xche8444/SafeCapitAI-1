# Check how long the trend lasts for

def bearish(df, i):
    if i < 50:
        return False

    ma20 = df["Close"].rolling(20).mean()

    return df["Close"].iloc[i] < ma20.iloc[i]

def bullish(df, i):
    if i + 50 >= len(df):
        return False

    ma20 = df["Close"].rolling(20).mean()

    return df["Close"].iloc[i+1] > ma20.iloc[i+1]