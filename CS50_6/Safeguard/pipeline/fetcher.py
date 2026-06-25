"""
pipeline/fetcher.py — Data fetching layer
Responsibility: Simply fetch data from Yahoo Finance and return a standardized DataFrame.
For future changes to other data sources, only this one file needs modification.
"""
import yfinance as yf
import pandas as pd
from pipeline.observability import elapsed_ms, log_event, now_ms


def fetch_ohlcv(
    ticker: str,
    period: str = "7d",
    interval: str = "1h",
    run_id: str | None = None,
) -> pd.DataFrame:
    """
    Fetch OHLCV data from Yahoo Finance.

    Returns:
        DataFrame, column names: timestamp, Open, High, Low, Close, Volume
        Empty DataFrame indicates fetch failure or no data available
    """
    start_ms = now_ms()
    try:
        raw = yf.download(
            ticker,
            period=period,
            interval=interval,
            auto_adjust=True,
            progress=False,
            multi_level_index=False,  
        )
    except Exception as e:
        if run_id:
            log_event(
                event="fetch_failed",
                run_id=run_id,
                ticker=ticker,
                level="error",
                period=period,
                interval=interval,
                error=str(e),
                duration_ms=elapsed_ms(start_ms),
            )
        else:
            print(f"[fetcher] {ticker} download failed: {e}")
        return pd.DataFrame()

    if raw.empty:
        if run_id:
            log_event(
                event="fetch_empty",
                run_id=run_id,
                ticker=ticker,
                period=period,
                interval=interval,
                duration_ms=elapsed_ms(start_ms),
            )
        else:
            print(f"[fetcher] {ticker} returned empty data")
        return pd.DataFrame()

    df = raw.reset_index()

    # The time column name for the yfinance 1h data is Datetime.
    if "Datetime" in df.columns:
        df.rename(columns={"Datetime": "timestamp"}, inplace=True)
    elif "Date" in df.columns:
        df.rename(columns={"Date": "timestamp"}, inplace=True)

    df = df[["timestamp", "Open", "High", "Low", "Close", "Volume"]].copy()
    df.dropna(subset=["Open", "High", "Low", "Close"], inplace=True)

    # Ensure timestamp has timezone (UTC)
    if df["timestamp"].dt.tz is None:
        df["timestamp"] = df["timestamp"].dt.tz_localize("UTC")

    if run_id:
        log_event(
            event="fetch_ok",
            run_id=run_id,
            ticker=ticker,
            period=period,
            interval=interval,
            rows=int(len(df)),
            duration_ms=elapsed_ms(start_ms),
        )

    return df
