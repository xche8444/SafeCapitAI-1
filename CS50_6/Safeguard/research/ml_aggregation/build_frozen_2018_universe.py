"""Build and audit the 2018-08-17 frozen NDX plus OEX research universe."""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import shutil
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
import requests
from bs4 import BeautifulSoup


SNAPSHOT_DATE = "2018-08-17"
SNAPSHOT_CLOSE = pd.Timestamp("2018-08-17 16:00", tz="America/New_York").tz_convert("UTC")
PRICE_START = pd.Timestamp("2016-08-01", tz="UTC")
SOURCE_VERSION = "frozen-2018-ndx-oex-yahoo-v1"
NDX_REVID = 852699124
OEX_REVID = 852593046
NDX_SOURCE = f"https://en.wikipedia.org/w/index.php?title=Nasdaq-100&oldid={NDX_REVID}"
OEX_SOURCE = f"https://en.wikipedia.org/w/index.php?title=S%26P_100&oldid={OEX_REVID}"
SP100_JUNE_CHANGE = (
    "https://www.prnewswire.com/news-releases/"
    "nvidia-set-to-join-sp-100-fleetcor-technologies-to-join-sp-500-"
    "penn-virginia-to-join-sp-smallcap-600-300667280.html"
)
NDX_CHANGE_HISTORY = "https://en.wikipedia.org/wiki/Nasdaq-100#Changes_in_2018"


# Only mappings with a defensible security lineage are allowed. Complex cash
# acquisitions, duplicate merger legs, and multi-company separations remain
# explicit exclusions when their original Yahoo history is unavailable.
TICKER_MAPPINGS: dict[str, tuple[str, str]] = {
    "FB": ("META", "ticker_rename"),
    "CTRP": ("TCOM", "ticker_rename"),
    "FISV": ("FI", "ticker_rename"),
    "MYL": ("VTRS", "merger_successor"),
    "SYMC": ("GEN", "ticker_rename"),
    "UTX": ("RTX", "merger_successor"),
}

COMPLEX_EXCLUSIONS = {
    "AGN": "acquired_by_abbvie_original_series_unavailable",
    "ALXN": "acquired_by_astrazeneca_original_series_unavailable",
    "ATVI": "acquired_by_microsoft_original_series_unavailable",
    "CA": "acquired_by_broadcom_original_series_unavailable",
    "CELG": "acquired_by_bristol_myers_original_series_unavailable",
    "CERN": "acquired_by_oracle_original_series_unavailable",
    "CTXS": "taken_private_original_series_unavailable",
    "DWDP": "multi_company_separation_no_single_successor_series",
    "ESRX": "acquired_by_cigna_original_series_unavailable",
    "FOX": "disney_transaction_and_fox_spinoff_no_continuous_series",
    "FOXA": "disney_transaction_and_fox_spinoff_no_continuous_series",
    "MXIM": "acquired_by_analog_devices_original_series_unavailable",
    "QRTEA": "delisting_reorganization_original_series_unavailable",
    "RTN": "raytheon_utx_merger_duplicate_successor_leg",
    "SHPG": "acquired_by_takeda_original_series_unavailable",
    "WBA": "taken_private_original_series_unavailable",
    "XLNX": "acquired_by_amd_original_series_unavailable",
}


def _safe_ticker(ticker: str) -> str:
    return ticker.replace(".", "_")


def _yahoo_ticker(ticker: str) -> str:
    return ticker.replace(".", "-")


def _atomic_json(payload: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    os.replace(temporary, path)


def _atomic_csv(frame: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    frame.to_csv(temporary, index=False)
    os.replace(temporary, path)


def _atomic_price(frame: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    frame.to_csv(temporary, index=False, compression="gzip")
    os.replace(temporary, path)


def _clean_wikitext(value: str) -> str:
    value = re.sub(r"\[\[(?:[^\]|]+\|)?([^\]]+)\]\]", r"\1", value)
    value = re.sub(r"\{\{[^{}]*\}\}", "", value)
    value = value.replace("''", "")
    return " ".join(html.unescape(value).split()).strip()


def _fetch_ndx() -> list[dict[str, str]]:
    api = (
        "https://en.wikipedia.org/w/api.php?action=query&format=json&formatversion=2"
        f"&prop=revisions&revids={NDX_REVID}&rvprop=content&rvslots=main"
    )
    response = requests.get(
        api,
        headers={"User-Agent": "SafeCapitAI point-in-time universe research"},
        timeout=30,
    )
    response.raise_for_status()
    content = response.json()["query"]["pages"][0]["revisions"][0]["slots"]["main"]["content"]
    section = content.split("==Components==", 1)[1].split("===Historical components===", 1)[0]
    rows = []
    for line in section.splitlines():
        if not line.startswith("#"):
            continue
        match = re.search(r"\(([A-Z.]+)\)\s*$", line)
        if not match:
            continue
        rows.append({
            "historical_ticker": match.group(1),
            "company_name": _clean_wikitext(line[1:match.start()].strip()),
        })
    if len(rows) != 103 or len({row["historical_ticker"] for row in rows}) != 103:
        raise ValueError(f"Expected 103 unique NDX securities, received {len(rows)}")
    return rows


def _fetch_oex() -> list[dict[str, str]]:
    response = requests.get(
        OEX_SOURCE,
        headers={"User-Agent": "SafeCapitAI point-in-time universe research"},
        timeout=30,
    )
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")
    rows: list[dict[str, str]] = []
    for table in soup.find_all("table"):
        html_rows = table.find_all("tr")
        if not html_rows:
            continue
        headers = [cell.get_text(" ", strip=True) for cell in html_rows[0].find_all(["th", "td"])]
        if headers[:2] != ["Symbol", "Name"]:
            continue
        for row in html_rows[1:]:
            cells = row.find_all(["th", "td"])
            if len(cells) < 2:
                continue
            rows.append({
                "historical_ticker": cells[0].get_text(" ", strip=True),
                "company_name": cells[1].get_text(" ", strip=True),
            })
        break
    if len(rows) != 102 or len({row["historical_ticker"] for row in rows}) != 102:
        raise ValueError(f"Expected 102 unique OEX securities, received {len(rows)}")
    return rows


def _source_universe() -> pd.DataFrame:
    ndx = _fetch_ndx()
    oex = _fetch_oex()
    combined: dict[str, dict[str, Any]] = {}
    for index_name, source_rows, source_url in (
        ("nasdaq_100", ndx, NDX_SOURCE),
        ("sp_100", oex, OEX_SOURCE),
    ):
        for row in source_rows:
            ticker = row["historical_ticker"]
            record = combined.setdefault(ticker, {
                "historical_ticker": ticker,
                "company_name": row["company_name"],
                "in_nasdaq_100": False,
                "in_sp_100": False,
                "membership_sources": [],
            })
            record[f"in_{index_name}"] = True
            record["membership_sources"].append(source_url)
            if len(row["company_name"]) > len(record["company_name"]):
                record["company_name"] = row["company_name"]

    rows = []
    for ticker, record in combined.items():
        analysis_ticker, mapping_type = TICKER_MAPPINGS.get(ticker, (ticker, "same_ticker"))
        rows.append({
            "snapshot_date": SNAPSHOT_DATE,
            "historical_ticker": ticker,
            "analysis_ticker": analysis_ticker,
            "yahoo_symbol": _yahoo_ticker(analysis_ticker),
            "company_name": record["company_name"],
            "in_nasdaq_100": record["in_nasdaq_100"],
            "in_sp_100": record["in_sp_100"],
            "mapping_type": mapping_type,
            "membership_sources": ";".join(record["membership_sources"]),
        })
    frame = pd.DataFrame(rows).sort_values(["analysis_ticker", "historical_ticker"]).reset_index(drop=True)
    if len(frame) != 177 or frame["analysis_ticker"].duplicated().any():
        raise ValueError("Frozen source universe must contain 177 unique analysis securities")
    return frame


def _normalize_cached_price(path: Path) -> pd.DataFrame:
    frame = pd.read_csv(path, compression="gzip")
    frame = frame[["time", "open", "high", "low", "close", "volume"]].copy()
    frame["time"] = pd.to_datetime(frame["time"], utc=True)
    for column in ("open", "high", "low", "close", "volume"):
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    return frame.dropna(subset=["time", "open", "high", "low", "close"]).sort_values("time").reset_index(drop=True)


def _chart_frame(item: dict[str, Any]) -> pd.DataFrame:
    timestamps = item.get("timestamp") or []
    indicators = item.get("indicators") or {}
    quotes = (indicators.get("quote") or [{}])[0]
    adjusted = (indicators.get("adjclose") or [{}])[0].get("adjclose") or quotes.get("close") or []
    opens = quotes.get("open") or []
    highs = quotes.get("high") or []
    lows = quotes.get("low") or []
    closes = quotes.get("close") or []
    volumes = quotes.get("volume") or []
    rows = []
    for timestamp, open_price, high, low, close, adj_close, volume in zip(
        timestamps, opens, highs, lows, closes, adjusted, volumes
    ):
        values = (open_price, high, low, close, adj_close)
        if any(value is None for value in values) or float(close) <= 0:
            continue
        factor = float(adj_close) / float(close)
        local_date = pd.Timestamp(timestamp, unit="s", tz="UTC").tz_convert("America/New_York").date()
        close_time = (pd.Timestamp(local_date).tz_localize("America/New_York") + pd.Timedelta(hours=16)).tz_convert("UTC")
        rows.append({
            "time": close_time,
            "open": float(open_price) * factor,
            "high": float(high) * factor,
            "low": float(low) * factor,
            "close": float(adj_close),
            "volume": int(volume or 0),
        })
    if not rows:
        return pd.DataFrame(columns=["time", "open", "high", "low", "close", "volume"])
    return pd.DataFrame(rows).drop_duplicates("time", keep="last").sort_values("time").reset_index(drop=True)


def _fetch_yahoo(record: dict[str, Any], end_date: str) -> tuple[pd.DataFrame, dict[str, Any]]:
    historical_yahoo = _yahoo_ticker(record["historical_ticker"])
    candidates = list(dict.fromkeys([record["yahoo_symbol"], historical_yahoo]))
    start_epoch = int(PRICE_START.timestamp())
    end_epoch = int((pd.Timestamp(end_date, tz="UTC") + pd.Timedelta(days=1)).timestamp())
    errors = []
    for candidate in candidates:
        for attempt in range(3):
            for host in ("query1.finance.yahoo.com", "query2.finance.yahoo.com"):
                try:
                    response = requests.get(
                        f"https://{host}/v8/finance/chart/{candidate}",
                        params={
                            "period1": start_epoch,
                            "period2": end_epoch,
                            "interval": "1d",
                            "events": "div,splits",
                            "includeAdjustedClose": "true",
                        },
                        headers={"User-Agent": "Mozilla/5.0"},
                        timeout=(5, 20),
                    )
                    if response.status_code != 200:
                        errors.append(f"{candidate}:{host}:http_{response.status_code}")
                        continue
                    chart = response.json().get("chart") or {}
                    item = (chart.get("result") or [None])[0]
                    if item is None:
                        errors.append(f"{candidate}:{host}:chart_error")
                        continue
                    frame = _chart_frame(item)
                    if frame.empty:
                        errors.append(f"{candidate}:{host}:empty")
                        continue
                    meta = item.get("meta") or {}
                    return frame, {
                        "query_symbol": candidate,
                        "resolved_symbol": meta.get("symbol"),
                        "exchange": meta.get("exchangeName"),
                        "instrument_type": meta.get("instrumentType"),
                        "error": None,
                    }
                except Exception as exc:  # network providers raise heterogeneous errors
                    errors.append(f"{candidate}:{host}:{type(exc).__name__}")
            time.sleep(0.75 * (attempt + 1))
    return pd.DataFrame(), {
        "query_symbol": None,
        "resolved_symbol": None,
        "exchange": None,
        "instrument_type": None,
        "error": ";".join(errors[-12:]),
    }


def _coverage(record: dict[str, Any], frame: pd.DataFrame, source: str, metadata: dict[str, Any]) -> dict[str, Any]:
    if frame.empty:
        return {
            **record,
            "eligible": False,
            "coverage_status": "FAIL_NO_HISTORY",
            "price_source": source,
            "bars": 0,
            "bars_before_snapshot": 0,
            "price_start": None,
            "price_end": None,
            "terminal_before_test_end": False,
            **metadata,
        }
    data = frame.copy()
    data["time"] = pd.to_datetime(data["time"], utc=True)
    before = data[data["time"] <= SNAPSHOT_CLOSE]
    last_before = before["time"].max() if not before.empty else pd.NaT
    recently_traded = bool(pd.notna(last_before) and last_before >= SNAPSHOT_CLOSE - pd.Timedelta(days=7))
    enough_warmup = len(before) >= 252
    eligible = enough_warmup and recently_traded
    if not enough_warmup:
        status = "FAIL_INSUFFICIENT_WARMUP"
    elif not recently_traded:
        status = "FAIL_NOT_TRADING_AT_SNAPSHOT"
    elif data["time"].max() < pd.Timestamp("2026-07-24", tz="UTC"):
        status = "PASS_TERMINATED_AFTER_SNAPSHOT"
    else:
        status = "PASS_CONTINUOUS"
    return {
        **record,
        "eligible": eligible,
        "coverage_status": status,
        "price_source": source,
        "bars": len(data),
        "bars_before_snapshot": len(before),
        "price_start": data["time"].min().isoformat(),
        "price_end": data["time"].max().isoformat(),
        "terminal_before_test_end": bool(data["time"].max() < pd.Timestamp("2026-07-24", tz="UTC")),
        **metadata,
    }


def _inventory_markdown(audit: pd.DataFrame, manifest: dict[str, Any]) -> str:
    eligible = audit[audit["eligible"]].sort_values("analysis_ticker")
    excluded = audit[~audit["eligible"]].sort_values("historical_ticker")
    lines = [
        "# Frozen-2018 Weekly Backtest Participant Inventory",
        "",
        "## Scope",
        "",
        f"- Point-in-time snapshot date: `{SNAPSHOT_DATE}`.",
        f"- Nasdaq-100 securities: `{manifest['nasdaq_100_count']}`.",
        f"- S&P 100/OEX securities: `{manifest['sp_100_count']}`.",
        f"- Deduplicated source securities: `{manifest['source_universe_count']}`.",
        f"- Price-qualified participants: `{manifest['eligible_count']}`.",
        f"- Explicit data exclusions: `{manifest['excluded_count']}`.",
        f"- Reusable candidate tickers: `{manifest['reusable_candidate_count']}`.",
        f"- Incremental detector tickers: `{manifest['incremental_candidate_count']}`.",
        "",
        "This is a frozen starting cohort, not a weekly reconstituted index universe. Every exclusion is retained below so Yahoo/data-availability failures cannot disappear silently.",
        "",
        "## Participating securities",
        "",
        "| Analysis ticker | 2018 ticker | Company at snapshot | NDX | OEX | Mapping | Price source | Price start | Price end | Candidate work |",
        "|---|---|---|---:|---:|---|---|---|---|---|",
    ]
    for row in eligible.itertuples(index=False):
        lines.append(
            f"| {row.analysis_ticker} | {row.historical_ticker} | {str(row.company_name).replace('|', '/')} | "
            f"{int(bool(row.in_nasdaq_100))} | {int(bool(row.in_sp_100))} | {row.mapping_type} | "
            f"{row.price_source} | {str(row.price_start)[:10]} | {str(row.price_end)[:10]} | {row.candidate_source} |"
        )
    lines.extend([
        "",
        "## Excluded source securities",
        "",
        "| 2018 ticker | Company at snapshot | NDX | OEX | Status | Reason/error |",
        "|---|---|---:|---:|---|---|",
    ])
    for row in excluded.itertuples(index=False):
        reason = getattr(row, "exclusion_reason", None) or getattr(row, "error", None) or "unavailable"
        lines.append(
            f"| {row.historical_ticker} | {str(row.company_name).replace('|', '/')} | "
            f"{int(bool(row.in_nasdaq_100))} | {int(bool(row.in_sp_100))} | {row.coverage_status} | "
            f"{str(reason).replace('|', '/')} |"
        )
    lines.extend([
        "",
        "## Source anchors",
        "",
        f"- Nasdaq-100 immutable article revision: {NDX_SOURCE}",
        f"- S&P 100 immutable article revision: {OEX_SOURCE}",
        f"- Official June 2018 S&P 100 NVDA/TWX change: {SP100_JUNE_CHANGE}",
        f"- Nasdaq change-history cross-check: {NDX_CHANGE_HISTORY}",
        "",
        "## Interpretation boundary",
        "",
        "The participant pool materially reduces the original current-constituent survivorship problem, but it is not fully survivorship-bias-free because free providers do not preserve every delisted or reorganized security. Results must always be reported together with the explicit exclusion table above.",
        "",
    ])
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-data-root", required=True)
    parser.add_argument("--base-candidate-root", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--inventory-md", required=True)
    parser.add_argument("--end-date", default=pd.Timestamp.now(tz="UTC").date().isoformat())
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()

    output = Path(args.output).resolve()
    data_root = output / "data"
    horizon_root = data_root / "5_sessions"
    base_data = Path(args.base_data_root).resolve() / "5_sessions"
    base_candidates = Path(args.base_candidate_root).resolve() / "candidate-snapshot-v1" / "5_sessions"
    output.mkdir(parents=True, exist_ok=True)
    horizon_root.mkdir(parents=True, exist_ok=True)

    source = _source_universe()
    _atomic_csv(source, output / "source_universe.csv")
    records = source.to_dict("records")
    audit_rows: list[dict[str, Any]] = []
    downloads: list[dict[str, Any]] = []

    for record in records:
        record["exclusion_reason"] = COMPLEX_EXCLUSIONS.get(record["historical_ticker"])
        if record["historical_ticker"] in COMPLEX_EXCLUSIONS:
            audit_rows.append({
                **record,
                "eligible": False,
                "coverage_status": "EXCLUDED_COMPLEX_CORPORATE_ACTION_DATA_UNAVAILABLE",
                "price_source": "none",
                "bars": 0,
                "bars_before_snapshot": 0,
                "price_start": None,
                "price_end": None,
                "terminal_before_test_end": True,
                "query_symbol": None,
                "resolved_symbol": None,
                "exchange": None,
                "instrument_type": None,
                "error": None,
            })
            continue
        cached = base_data / f"{_safe_ticker(record['analysis_ticker'])}.csv.gz"
        destination = horizon_root / f"{_safe_ticker(record['analysis_ticker'])}.csv.gz"
        if cached.exists():
            frame = _normalize_cached_price(cached)
            shutil.copy2(cached, destination)
            audit_rows.append(_coverage(record, frame, "reused_yfinance_cache", {
                "query_symbol": record["yahoo_symbol"],
                "resolved_symbol": record["analysis_ticker"],
                "exchange": None,
                "instrument_type": "EQUITY",
                "error": None,
            }))
        else:
            downloads.append(record)

    def download(record: dict[str, Any]):
        frame, metadata = _fetch_yahoo(record, args.end_date)
        return record, frame, metadata

    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as executor:
        futures = [executor.submit(download, record) for record in downloads]
        for position, future in enumerate(as_completed(futures), start=1):
            record, frame, metadata = future.result()
            destination = horizon_root / f"{_safe_ticker(record['analysis_ticker'])}.csv.gz"
            if not frame.empty:
                _atomic_price(frame, destination)
            source_name = "yahoo_chart_alias" if record["mapping_type"] != "same_ticker" else "yahoo_chart"
            audit_rows.append(_coverage(record, frame, source_name, metadata))
            print(f"price audit {position}/{len(downloads)}: {record['historical_ticker']} -> {record['analysis_ticker']}")

    audit = pd.DataFrame(audit_rows).sort_values(["eligible", "analysis_ticker"], ascending=[False, True]).reset_index(drop=True)
    existing_candidate_tickers = {
        path.name.replace("_", ".") for path in base_candidates.iterdir() if path.is_dir()
    } if base_candidates.exists() else set()
    audit["candidate_source"] = audit["analysis_ticker"].map(
        lambda ticker: "reused_base_store" if ticker in existing_candidate_tickers else "incremental_detector"
    )
    audit.loc[~audit["eligible"], "candidate_source"] = "not_computed"
    eligible = audit[audit["eligible"]].copy()
    excluded = audit[~audit["eligible"]].copy()
    incremental = sorted(eligible.loc[eligible["candidate_source"] == "incremental_detector", "analysis_ticker"].unique())

    _atomic_csv(audit, output / "price_coverage_audit.csv")
    _atomic_csv(eligible, output / "eligible_universe.csv")
    _atomic_csv(excluded, output / "excluded_universe.csv")
    (output / "incremental_tickers.txt").write_text("\n".join(incremental) + "\n", encoding="utf-8")
    source_hash = hashlib.sha256((output / "source_universe.csv").read_bytes()).hexdigest()
    manifest = {
        "protocol_id": "weekly-frozen-2018-v1.0",
        "built_at_utc": datetime.now(timezone.utc).isoformat(),
        "snapshot_date": SNAPSHOT_DATE,
        "source_version": SOURCE_VERSION,
        "source_hash_sha256": source_hash,
        "nasdaq_100_count": int(source["in_nasdaq_100"].sum()),
        "sp_100_count": int(source["in_sp_100"].sum()),
        "source_overlap_count": int((source["in_nasdaq_100"] & source["in_sp_100"]).sum()),
        "source_universe_count": len(source),
        "eligible_count": len(eligible),
        "excluded_count": len(excluded),
        "reusable_candidate_count": int((eligible["candidate_source"] == "reused_base_store").sum()),
        "incremental_candidate_count": len(incremental),
        "incremental_tickers": incremental,
        "coverage_status_counts": audit["coverage_status"].value_counts().sort_index().to_dict(),
        "price_source_counts": eligible["price_source"].value_counts().sort_index().to_dict(),
        "sources": {
            "ndx_revision": NDX_SOURCE,
            "oex_revision": OEX_SOURCE,
            "sp100_official_june_change": SP100_JUNE_CHANGE,
            "ndx_change_history": NDX_CHANGE_HISTORY,
        },
    }
    _atomic_json(manifest, output / "universe_manifest.json")
    weekly_tickers = [
        {
            "ticker": str(row.analysis_ticker),
            "yahoo_symbol": str(row.analysis_ticker).replace(".", "-"),
            "bars": int(row.bars),
            "start": str(row.price_start),
            "end": str(row.price_end),
            "warmup_eligible": bool(int(row.bars) >= MINIMUM_PRE_SNAPSHOT_BARS),
        }
        for row in eligible.itertuples(index=False)
    ]
    _atomic_json({
        "downloaded_at_utc": manifest["built_at_utc"],
        "source_data_version": SOURCE_VERSION,
        "settings": {"auto_adjust": True, "interval": "1d", "start": str(PRICE_START.date()), "end": args.end_date},
        "horizons": {
            "5_sessions": {
                "spec": {
                    "key": "5_sessions",
                    "interval": "1d",
                    "period": "10y",
                    "schedule": "weekly_friday_close",
                    "target_bars": 5,
                    "minimum_history_bars": MINIMUM_PRE_SNAPSHOT_BARS,
                    "rolling_window_bars": 325,
                    "annual_periods": 52.0,
                },
                "tickers": weekly_tickers,
                "available": len(weekly_tickers),
                "warmup_eligible": sum(item["warmup_eligible"] for item in weekly_tickers),
            }
        },
    }, data_root / "data_manifest.json")
    inventory_path = Path(args.inventory_md).resolve()
    inventory_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_inventory = inventory_path.with_suffix(inventory_path.suffix + ".tmp")
    temporary_inventory.write_text(_inventory_markdown(audit, manifest), encoding="utf-8")
    os.replace(temporary_inventory, inventory_path)
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
