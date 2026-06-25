# Using linear regression to see how strong the trend is

from sklearn.linear_model import LinearRegression
import numpy as np

def down(df, i, length=20):
    if i < length:
        return False

    y = df["Close"].iloc[i-length:i].values.reshape(-1, 1)
    x = np.arange(length).reshape(-1, 1)

    model = LinearRegression().fit(x, y)
    return model.coef_[0][0] < 0

def up(df, i, length=20):
    if i + length >= len(df):
        return False

    y = df["Close"].iloc[i+1:i+length+1].values.reshape(-1, 1)
    x = np.arange(length).reshape(-1, 1)

    model = LinearRegression().fit(x, y)
    return model.coef_[0][0] > 0