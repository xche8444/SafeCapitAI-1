"""Freeze adjusted SPY and QQQ daily benchmark snapshots."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from research.pattern_backtest.data import _extract, _normalize


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    import yfinance as yf

    output = Path(args.output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    cache_root = output / "yf_cache"
    cache_root.mkdir(parents=True, exist_ok=True)
    yf.set_tz_cache_location(str(cache_root))
    manifest = {
        "protocol_id": "weekly-lgbm-reliability-v1.0",
        "downloaded_at_utc": datetime.now(timezone.utc).isoformat(),
        "yfinance_version": getattr(yf, "__version__", "unknown"),
        "auto_adjust": True,
        "benchmarks": {},
    }
    for symbol in ("SPY", "QQQ"):
        raw = yf.download(
            symbol,
            period="max",
            interval="1d",
            auto_adjust=True,
            repair=False,
            prepost=False,
            actions=True,
            threads=False,
            progress=False,
            timeout=30,
        )
        clean = _normalize(_extract(raw, symbol, 1), "1d")
        if clean.empty:
            raise RuntimeError(f"No benchmark data returned for {symbol}")
        clean.to_csv(output / f"{symbol}.csv.gz", index=False, compression="gzip")
        manifest["benchmarks"][symbol] = {
            "rows": len(clean),
            "start": clean["time"].min().isoformat(),
            "end": clean["time"].max().isoformat(),
        }
    (output / "benchmark_manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
