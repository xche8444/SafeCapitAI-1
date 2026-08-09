"""Resource-bounded, resumable point-in-time V1/V2 pattern backtest runner."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from .config import CONFIG_VERSION, HORIZONS
from .data import build_schedule, load_horizon
from .evaluation import evaluate_all
from .signals import run_ticker_signals


MODELS = ("v1", "v2_analytical", "v2_actionable")
MAX_SAFE_WORKERS = 8


def _json_default(value):
    if isinstance(value, (pd.Timestamp, datetime)):
        return value.isoformat()
    if hasattr(value, "item"):
        return value.item()
    if pd.isna(value):
        return None
    raise TypeError(f"Cannot serialize {type(value).__name__}")


def _atomic_csv(rows: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp.gz")
    pd.DataFrame(rows).to_csv(temporary, index=False, compression="gzip")
    os.replace(temporary, path)


def _atomic_json(payload: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, indent=2, default=_json_default), encoding="utf-8"
    )
    os.replace(temporary, path)


def _cache_path(
    checkpoint_root: Path,
    cache_version: str,
    horizon: str,
    ticker: str,
    schedule_iso: list[str],
) -> Path:
    digest = hashlib.sha256(
        json.dumps(
            {
                "cache_version": cache_version,
                "horizon": horizon,
                "ticker": ticker,
                "schedule": schedule_iso,
            },
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()[:16]
    safe_ticker = ticker.replace(".", "_")
    return checkpoint_root / cache_version / horizon / safe_ticker / f"{digest}.csv.gz"


def _load_seed_rows(paths: list[str]) -> tuple[list[dict], set[tuple[str, str, str, str]]]:
    rows: list[dict] = []
    keys: set[tuple[str, str, str, str]] = set()
    for raw_path in paths:
        path = Path(raw_path).resolve()
        if not path.exists():
            continue
        frame = pd.read_csv(path)
        required = {"horizon", "ticker", "decision_time", "model"}
        if not required.issubset(frame.columns):
            continue
        valid = frame[frame["model"].isin(MODELS)].copy()
        for row in valid.to_dict("records"):
            key = (
                str(row["horizon"]), str(row["ticker"]),
                str(row["decision_time"]), str(row["model"]),
            )
            if key not in keys:
                keys.add(key)
                rows.append(row)
    return rows, keys


def _decision_is_seeded(
    seed_keys: set[tuple[str, str, str, str]],
    horizon: str,
    ticker: str,
    decision_iso: str,
) -> bool:
    return all((horizon, ticker, decision_iso, model) in seed_keys for model in MODELS)


def _missing_chunks(
    schedule_iso: list[str],
    horizon: str,
    ticker: str,
    seed_keys: set[tuple[str, str, str, str]],
    chunk_decisions: int,
) -> list[list[str]]:
    missing = [
        index for index in range(len(schedule_iso) - 1)
        if not _decision_is_seeded(seed_keys, horizon, ticker, schedule_iso[index])
    ]
    chunks: list[list[str]] = []
    position = 0
    while position < len(missing):
        start = missing[position]
        end = start
        position += 1
        while (
            position < len(missing)
            and missing[position] == end + 1
            and end - start + 1 < chunk_decisions
        ):
            end = missing[position]
            position += 1
        chunks.append(schedule_iso[start:end + 2])
    return chunks


def _run_chunk(
    data_root: str,
    horizon: str,
    ticker: str,
    schedule_iso: list[str],
    spec_payload: dict,
) -> list[dict]:
    return run_ticker_signals(data_root, horizon, ticker, schedule_iso, spec_payload)


def _write_report(manifest: dict, output: Path) -> None:
    lines = [
        "# Resumable Pattern Backtest Report", "",
        f"- Config version: `{manifest['config_version']}`",
        f"- Cache version: `{manifest['cache_version']}`",
        f"- Requested max decisions: `{manifest['max_decisions']}`",
        f"- Workers used: `{manifest['workers']}` (hard cap `{MAX_SAFE_WORKERS}`)",
        f"- Reused seeded rows: `{manifest['seed_rows_reused']}`", "",
    ]
    for horizon, payload in manifest["horizons"].items():
        lines.extend([
            f"## {horizon}", "",
            f"- Source tickers: {payload['source_tickers']}",
            f"- Completed periods: {payload['completed_periods']}",
            f"- Decision range: {payload['decision_start']} to {payload['decision_end']}",
            f"- Checkpoint chunks reused: {payload['checkpoint_chunks_reused']}",
            f"- Checkpoint chunks computed: {payload['checkpoint_chunks_computed']}",
            f"- Signal errors: {payload['signal_errors']}", "",
        ])
        for model, metrics in payload["metrics"].items():
            lines.extend([
                f"### {model}", "",
                f"- Mean Spearman IC: {metrics['ic_all']['mean_spearman_ic']}",
                f"- Active-only IC: {metrics['ic_active']['mean_spearman_ic']}",
                f"- Long-only net return: {metrics['long_only']['net_total_return']}",
                f"- Long-short net return: {metrics['long_short']['net_total_return']}",
                f"- Long-only average turnover: {metrics['long_only']['average_turnover']}", "",
            ])
    (output / "REPORT.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-root", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--max-decisions", type=int, default=None)
    parser.add_argument("--chunk-decisions", type=int, default=5)
    parser.add_argument("--horizons", nargs="*", choices=tuple(HORIZONS), default=list(HORIZONS))
    parser.add_argument("--seed-signals", nargs="*", default=[])
    parser.add_argument("--cache-version", default=CONFIG_VERSION + "-resumable-1")
    args = parser.parse_args()

    data_root = Path(args.data_root).resolve()
    output = Path(args.output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    checkpoint_root = output / "checkpoints"
    workers = min(MAX_SAFE_WORKERS, max(1, args.workers))
    chunk_decisions = max(1, args.chunk_decisions)
    seed_rows, seed_keys = _load_seed_rows(args.seed_signals)
    manifest = {
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "config_version": CONFIG_VERSION,
        "cache_version": args.cache_version,
        "max_decisions": args.max_decisions,
        "workers": workers,
        "chunk_decisions": chunk_decisions,
        "seed_rows_reused": 0,
        "horizons": {},
    }
    _atomic_json(manifest, output / "run_status.json")

    for horizon in args.horizons:
        spec = HORIZONS[horizon]
        frames = load_horizon(data_root, horizon)
        schedule = build_schedule(frames, horizon)
        if args.max_decisions is not None:
            schedule = schedule[-max(2, args.max_decisions + 1):]
        schedule_iso = [timestamp.isoformat() for timestamp in schedule]
        decisions = set(schedule_iso[:-1])
        horizon_rows = [
            row for row in seed_rows
            if str(row["horizon"]) == horizon
            and str(row["ticker"]) in frames
            and str(row["decision_time"]) in decisions
        ]
        manifest["seed_rows_reused"] += len(horizon_rows)

        tasks = []
        checkpoint_reused = 0
        checkpoint_computed = 0
        for ticker in sorted(frames):
            for chunk in _missing_chunks(
                schedule_iso, horizon, ticker, seed_keys, chunk_decisions
            ):
                cache_path = _cache_path(
                    checkpoint_root, args.cache_version, horizon, ticker, chunk
                )
                if cache_path.exists():
                    horizon_rows.extend(pd.read_csv(cache_path).to_dict("records"))
                    checkpoint_reused += 1
                else:
                    tasks.append((ticker, chunk, cache_path))

        failures = []
        completed = 0
        with ProcessPoolExecutor(max_workers=workers) as pool:
            futures = {
                pool.submit(
                    _run_chunk, str(data_root), horizon, ticker, chunk, asdict(spec)
                ): (ticker, chunk, cache_path)
                for ticker, chunk, cache_path in tasks
            }
            for future in as_completed(futures):
                ticker, chunk, cache_path = futures[future]
                try:
                    rows = future.result()
                    _atomic_csv(rows, cache_path)
                    horizon_rows.extend(rows)
                    checkpoint_computed += 1
                except Exception as exc:
                    failures.append({
                        "ticker": ticker,
                        "schedule_start": chunk[0],
                        "schedule_end": chunk[-1],
                        "error": f"{type(exc).__name__}: {exc}",
                    })
                completed += 1
                if completed % 10 == 0 or completed == len(tasks):
                    _atomic_json({
                        **manifest,
                        "active_horizon": horizon,
                        "tasks_completed": completed,
                        "tasks_total": len(tasks),
                        "failures": failures,
                        "updated_at_utc": datetime.now(timezone.utc).isoformat(),
                    }, output / "run_status.json")

        if failures:
            _atomic_json({"failures": failures}, output / f"{horizon}_failures.json")
            raise RuntimeError(f"{len(failures)} chunks failed for {horizon}; rerun resumes completed chunks")

        signals = pd.DataFrame(horizon_rows)
        if signals.empty:
            raise RuntimeError(f"No signal rows produced for {horizon}")
        signals = signals[signals["model"].isin(MODELS)].copy()
        signals = signals.drop_duplicates(
            subset=["horizon", "ticker", "decision_time", "model"], keep="last"
        )
        signals = signals.sort_values(["decision_time", "ticker", "model"])
        horizon_output = output / horizon
        horizon_output.mkdir(parents=True, exist_ok=True)
        signals.to_csv(horizon_output / "signals.csv.gz", index=False, compression="gzip")
        metrics = evaluate_all(signals, spec.annual_periods, horizon_output)
        manifest["horizons"][horizon] = {
            "source_tickers": len(frames),
            "schedule_points": len(schedule),
            "completed_periods": int(signals["decision_time"].nunique()),
            "signal_rows": len(signals),
            "decision_start": signals["decision_time"].min(),
            "decision_end": signals["decision_time"].max(),
            "checkpoint_chunks_reused": checkpoint_reused,
            "checkpoint_chunks_computed": checkpoint_computed,
            "signal_errors": int(signals["error"].notna().sum()),
            "metrics": metrics,
        }
        _atomic_json(manifest, output / "run_status.json")

    manifest["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
    _atomic_json(manifest, output / "run_manifest.json")
    _write_report(manifest, output)
    _atomic_json(manifest, output / "run_status.json")


if __name__ == "__main__":
    main()
