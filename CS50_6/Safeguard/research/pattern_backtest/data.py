"""yfinance snapshot download, normalization, and availability audit."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import time

import pandas as pd

from .config import HORIZONS, UNIVERSE, YAHOO_SYMBOLS


def download_all_snapshots(root: Path, refresh: bool = False) -> dict:
    import yfinance as yf

    root.mkdir(parents=True, exist_ok=True)
    manifest = {
        "downloaded_at_utc": datetime.now(timezone.utc).isoformat(),
        "yfinance_version": getattr(yf, "__version__", "unknown"),
        "settings": {
            "auto_adjust": True,
            "repair": True,
            "prepost": False,
            "actions": True,
        },
        "horizons": {},
    }
    for key, spec in HORIZONS.items():
        horizon_dir = root / key
        horizon_dir.mkdir(parents=True, exist_ok=True)
        rows = []
        pending = [ticker for ticker in UNIVERSE if refresh or not _path(horizon_dir, ticker).exists()]
        for start in range(0, len(pending), 20):
            batch = pending[start:start + 20]
            yahoo = [YAHOO_SYMBOLS.get(ticker, ticker) for ticker in batch]
            try:
                raw = yf.download(
                    yahoo,
                    period=spec.period,
                    interval=spec.interval,
                    group_by="ticker",
                    auto_adjust=True,
                    repair=False,
                    prepost=False,
                    actions=True,
                    threads=True,
                    progress=False,
                    timeout=20,
                )
            except Exception:
                raw = pd.DataFrame()
            for ticker, symbol in zip(batch, yahoo):
                frame = _extract(raw, symbol, len(batch))
                if frame.empty:
                    frame = _download_one(yf, symbol, spec.period, spec.interval)
                clean = _normalize(frame, spec.interval)
                if not clean.empty:
                    clean.to_csv(_path(horizon_dir, ticker), index=False, compression="gzip")
                rows.append(_audit_row(ticker, symbol, clean, spec.minimum_history_bars))
            time.sleep(0.25)
        for ticker in UNIVERSE:
            if ticker in pending:
                continue
            frame = load_ticker(root, key, ticker)
            rows.append(_audit_row(
                ticker, YAHOO_SYMBOLS.get(ticker, ticker), frame,
                spec.minimum_history_bars,
            ))
        rows.sort(key=lambda item: item["ticker"])
        manifest["horizons"][key] = {
            "spec": spec.to_dict(),
            "tickers": rows,
            "available": sum(item["bars"] > 0 for item in rows),
            "warmup_eligible": sum(item["warmup_eligible"] for item in rows),
        }
    (root / "data_manifest.json").write_text(
        json.dumps(manifest, indent=2, allow_nan=False), encoding="utf-8"
    )
    return manifest


def load_ticker(root: Path, horizon: str, ticker: str) -> pd.DataFrame:
    path = _path(root / horizon, ticker)
    if not path.exists():
        return pd.DataFrame()
    frame = pd.read_csv(path, compression="gzip")
    frame["time"] = pd.to_datetime(frame["time"], utc=True)
    return frame.sort_values("time").drop_duplicates("time").reset_index(drop=True)


def load_horizon(root: Path, horizon: str) -> dict[str, pd.DataFrame]:
    horizon_root = root / horizon
    suffix = ".csv.gz"
    tickers = sorted(
        path.name[:-len(suffix)].replace("_", ".")
        for path in horizon_root.glob(f"*{suffix}")
    )
    return {
        ticker: frame
        for ticker in tickers
        if not (frame := load_ticker(root, horizon, ticker)).empty
    }


def build_schedule(frames: dict[str, pd.DataFrame], horizon: str) -> list[pd.Timestamp]:
    if not frames:
        return []
    counts = pd.concat([frame["time"] for frame in frames.values()]).value_counts()
    minimum = max(2, int(len(frames) * 0.50))
    master = pd.DatetimeIndex(sorted(counts[counts >= minimum].index))
    if horizon == "4h":
        return list(master[7::8])
    local = master.tz_convert("America/New_York")
    table = pd.DataFrame({"utc": master, "local": local})
    table["date"] = table["local"].dt.date
    session_close = table.groupby("date", sort=True)["utc"].max()
    if horizon == "1_session":
        return list(pd.DatetimeIndex(session_close.values).tz_localize("UTC"))
    local_dates = pd.to_datetime(session_close.index)
    iso = local_dates.isocalendar()
    weekly = pd.DataFrame({
        "utc": session_close.values,
        "iso_year": iso.year.to_numpy(),
        "iso_week": iso.week.to_numpy(),
    }).groupby(["iso_year", "iso_week"], sort=True)["utc"].max()
    return list(pd.DatetimeIndex(weekly.values).tz_localize("UTC"))


def execution_return(
    frame: pd.DataFrame,
    decision_time: pd.Timestamp,
    next_decision_time: pd.Timestamp,
) -> tuple[pd.Timestamp, float, float] | None:
    current = frame.loc[frame["time"] > decision_time]
    following = frame.loc[frame["time"] > next_decision_time]
    if current.empty or following.empty:
        return None
    entry = current.iloc[0]
    exit_row = following.iloc[0]
    entry_price = float(entry["open"])
    exit_price = float(exit_row["open"])
    if entry_price <= 0 or exit_price <= 0:
        return None
    return pd.Timestamp(entry["time"]), entry_price, exit_price / entry_price - 1.0


def _download_one(yf, symbol: str, period: str, interval: str) -> pd.DataFrame:
    for attempt in range(3):
        try:
            frame = yf.download(
                symbol, period=period, interval=interval,
                auto_adjust=True, repair=False, prepost=False, actions=True,
                threads=False, progress=False, timeout=20,
            )
            if not frame.empty:
                return _extract(frame, symbol, 1)
        except Exception:
            pass
        time.sleep(1.0 + attempt)
    return pd.DataFrame()


def _extract(raw: pd.DataFrame, symbol: str, batch_size: int) -> pd.DataFrame:
    if raw is None or raw.empty:
        return pd.DataFrame()
    if isinstance(raw.columns, pd.MultiIndex):
        level0 = set(map(str, raw.columns.get_level_values(0)))
        level1 = set(map(str, raw.columns.get_level_values(1)))
        if symbol in level0:
            return raw[symbol].copy()
        if symbol in level1:
            return raw.xs(symbol, axis=1, level=1).copy()
        if batch_size == 1:
            return raw.droplevel(0, axis=1) if len(level0) == 1 else raw.copy()
        return pd.DataFrame()
    return raw.copy() if batch_size == 1 else pd.DataFrame()


def _normalize(frame: pd.DataFrame, interval: str) -> pd.DataFrame:
    if frame.empty:
        return frame
    data = frame.copy()
    data.columns = [str(column).lower().replace(" ", "_") for column in data.columns]
    required = ["open", "high", "low", "close"]
    if any(column not in data.columns for column in required):
        return pd.DataFrame()
    index = pd.DatetimeIndex(pd.to_datetime(data.index))
    if interval == "1d":
        if index.tz is not None:
            index = index.tz_convert("America/New_York").tz_localize(None)
        index = (index.normalize() + pd.Timedelta(hours=16)).tz_localize(
            "America/New_York", ambiguous="infer", nonexistent="shift_forward"
        ).tz_convert("UTC")
    elif index.tz is None:
        index = index.tz_localize("UTC")
    else:
        index = index.tz_convert("UTC")
    data.insert(0, "time", index)
    if "volume" not in data.columns:
        data["volume"] = 0.0
    for column in ["open", "high", "low", "close", "volume"]:
        data[column] = pd.to_numeric(data[column], errors="coerce")
    data = data[["time", "open", "high", "low", "close", "volume"]]
    return data.dropna(subset=required).drop_duplicates("time").sort_values("time").reset_index(drop=True)


def _audit_row(ticker: str, symbol: str, frame: pd.DataFrame, minimum: int) -> dict:
    return {
        "ticker": ticker,
        "yahoo_symbol": symbol,
        "bars": int(len(frame)),
        "start": frame["time"].min().isoformat() if not frame.empty else None,
        "end": frame["time"].max().isoformat() if not frame.empty else None,
        "warmup_eligible": bool(len(frame) >= minimum + 2),
    }


def _path(directory: Path, ticker: str) -> Path:
    return directory / f"{ticker.replace('.', '_')}.csv.gz"
