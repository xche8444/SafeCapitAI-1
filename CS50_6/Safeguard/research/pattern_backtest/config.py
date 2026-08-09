"""Frozen first-pass research configuration."""

from __future__ import annotations

from dataclasses import asdict, dataclass


UNIVERSE = (
    "AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "BRK.B", "LLY",
    "AVGO", "JPM", "V", "XOM", "UNH", "MA", "COST", "WMT", "HD", "PG",
    "JNJ", "ORCL", "ADBE", "AMD", "ABNB", "ALNY", "GOOG", "AEP", "AMGN",
    "ADI", "AMAT", "APP", "ARM", "ASML", "ADSK", "ADP", "AXON", "BKR",
    "BKNG", "CDNS", "CHTR", "CTAS", "CSCO", "CCEP", "CTSH", "CMCSA",
    "CEG", "CPRT", "CSGP", "CRWD", "CSX", "DDOG", "DXCM", "FANG",
    "DASH", "EA", "EXC", "FAST", "FER", "FTNT", "GEHC", "GILD", "HON",
    "IDXX", "INSM", "INTC", "INTU", "ISRG", "KDP", "KLAC", "KHC",
    "LRCX", "LIN", "MAR", "MRVL", "MELI", "MCHP", "MU", "MDLZ", "MPWR",
    "MNST", "NFLX", "NXPI", "ORLY", "ODFL", "PCAR", "PLTR", "PANW",
    "PAYX", "PYPL", "PDD", "PEP", "QCOM", "REGN", "ROP", "ROST", "SNDK",
    "STX", "SHOP", "SBUX", "MSTR", "SNPS", "TMUS", "TTWO", "TSLA", "TXN",
    "TRI", "VRSK", "VRTX", "WDC", "WDAY", "WBD", "XEL", "ZS",
)

YAHOO_SYMBOLS = {"BRK.B": "BRK-B"}


@dataclass(frozen=True)
class HorizonSpec:
    key: str
    interval: str
    period: str
    schedule: str
    target_bars: int
    minimum_history_bars: int
    rolling_window_bars: int
    annual_periods: float

    def to_dict(self) -> dict:
        return asdict(self)


HORIZONS = {
    "4h": HorizonSpec(
        key="4h", interval="30m", period="60d", schedule="every_8_bars",
        target_bars=8, minimum_history_bars=260, rolling_window_bars=325,
        annual_periods=252.0 * 6.5 / 4.0,
    ),
    "1_session": HorizonSpec(
        key="1_session", interval="1h", period="730d", schedule="session_close",
        target_bars=7, minimum_history_bars=390, rolling_window_bars=455,
        annual_periods=252.0,
    ),
    "5_sessions": HorizonSpec(
        key="5_sessions", interval="1d", period="10y", schedule="week_close",
        target_bars=5, minimum_history_bars=252, rolling_window_bars=282,
        annual_periods=252.0 / 5.0,
    ),
}

COST_BPS = 10.0
LONG_COUNT = 10
SHORT_COUNT = 10
MIN_IC_ASSETS = 10
MAX_ACTIVE_AOIS = 25
V2_MAX_RELEVANT_AGE_BARS = 220
CONFIG_VERSION = "pattern-backtest-v2.0.0"
