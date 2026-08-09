"""CLI for the complete yfinance V1/V2 comparison backtest."""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
import json
from pathlib import Path

import pandas as pd

from .config import CONFIG_VERSION, HORIZONS
from .data import build_schedule, download_all_snapshots, load_horizon
from .evaluation import evaluate_all
from .signals import run_ticker_signals


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=("all", "download", "backtest"), default="all")
    parser.add_argument("--output", default="artifacts/pattern_backtest/latest")
    parser.add_argument(
        "--data-root", default=None,
        help="Optional immutable snapshot directory; defaults to <output>/data.",
    )
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument(
        "--max-decisions", type=int, default=None,
        help="Optional research/pilot cap; keeps the most recent consecutive decision points.",
    )
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--horizons", nargs="*", choices=tuple(HORIZONS), default=list(HORIZONS))
    args = parser.parse_args()
    output = Path(args.output).resolve()
    data_root = Path(args.data_root).resolve() if args.data_root else output / "data"
    output.mkdir(parents=True, exist_ok=True)
    if args.phase in {"all", "download"}:
        download_all_snapshots(data_root, refresh=args.refresh)
    if args.phase == "download":
        return
    run_manifest = {
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "config_version": CONFIG_VERSION,
        "max_decisions": args.max_decisions,
        "horizons": {},
    }
    for key in args.horizons:
        spec = HORIZONS[key]
        frames = load_horizon(data_root, key)
        schedule = build_schedule(frames, key)
        if args.max_decisions is not None:
            schedule = schedule[-max(2, args.max_decisions + 1):]
        schedule_iso = [timestamp.isoformat() for timestamp in schedule]
        signal_rows = []
        with ProcessPoolExecutor(max_workers=max(1, args.workers)) as pool:
            futures = {
                pool.submit(
                    run_ticker_signals,
                    str(data_root), key, ticker, schedule_iso, spec.to_dict(),
                ): ticker
                for ticker in frames
            }
            for future in as_completed(futures):
                ticker = futures[future]
                try:
                    signal_rows.extend(future.result())
                except Exception as exc:
                    signal_rows.append({
                        "horizon": key, "ticker": ticker, "model": "worker_error",
                        "error": f"{type(exc).__name__}: {exc}",
                    })
        signals = pd.DataFrame(signal_rows)
        horizon_output = output / key
        horizon_output.mkdir(parents=True, exist_ok=True)
        signals.to_csv(horizon_output / "signals.csv.gz", index=False, compression="gzip")
        if signals.empty or "model" not in signals.columns:
            raise RuntimeError(
                f"No signal rows were produced for {key}; inspect cached data coverage and worker errors."
            )
        valid = signals[signals["model"].isin(("v1", "v2_analytical", "v2_actionable"))].copy()
        metrics = evaluate_all(valid, spec.annual_periods, horizon_output)
        run_manifest["horizons"][key] = {
            "source_tickers": len(frames),
            "schedule_points": len(schedule),
            "signal_rows": len(valid),
            "decision_start": valid["decision_time"].min() if not valid.empty else None,
            "decision_end": valid["decision_time"].max() if not valid.empty else None,
            "errors": int(valid["error"].notna().sum()) if not valid.empty else 0,
            "metrics": metrics,
        }
        (output / "run_manifest.json").write_text(
            json.dumps(_safe(run_manifest), indent=2, allow_nan=False), encoding="utf-8"
        )
    run_manifest["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
    (output / "run_manifest.json").write_text(
        json.dumps(_safe(run_manifest), indent=2, allow_nan=False), encoding="utf-8"
    )
    _write_report(output, run_manifest)


def _write_report(output: Path, manifest: dict) -> None:
    lines = [
        "# V1 vs V2 Pattern Signal Backtest", "",
        "This is a fixed-horizon pattern-signal efficacy study, not a complete risk-managed strategy.", "",
    ]
    for horizon, payload in manifest["horizons"].items():
        lines.extend([
            f"## {horizon}", "",
            f"- Tickers with source data: {payload['source_tickers']}",
            f"- Schedule points: {payload['schedule_points']}",
            f"- Decision range: {payload['decision_start']} to {payload['decision_end']}",
            f"- Signal errors: {payload['errors']}", "",
        ])
        for model, metrics in payload["metrics"].items():
            ic = metrics["ic_all"]
            long_only = metrics["long_only"]
            long_short = metrics["long_short"]
            lines.extend([
                f"### {model}", "",
                f"- Mean Spearman IC: {_fmt(ic['mean_spearman_ic'])}",
                f"- IC positive ratio: {_fmt(ic['spearman_positive_ratio'])}",
                f"- Long-only net return: {_fmt(long_only['net_total_return'])}",
                f"- Long-only Sharpe: {_fmt(long_only['sharpe'])}",
                f"- Long-short net return: {_fmt(long_short['net_total_return'])}",
                f"- Long-short Sharpe: {_fmt(long_short['sharpe'])}", "",
            ])
    (output / "REPORT.md").write_text("\n".join(lines), encoding="utf-8")


def _fmt(value) -> str:
    return "n/a" if value is None else f"{value:.4f}"


def _safe(value):
    if isinstance(value, dict):
        return {key: _safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_safe(item) for item in value]
    if isinstance(value, float) and pd.isna(value):
        return None
    return value


if __name__ == "__main__":
    main()
