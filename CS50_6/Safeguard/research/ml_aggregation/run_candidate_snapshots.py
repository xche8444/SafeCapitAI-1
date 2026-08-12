"""Resource-bounded, resumable V2-only candidate snapshot runner."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

import pandas as pd

from research.pattern_backtest.config import HORIZONS
from research.pattern_backtest.data import build_schedule, load_horizon, load_ticker

from .candidate_store import CandidateSnapshot, CandidateSnapshotStore, SNAPSHOT_SCHEMA_VERSION
from .capture import capture_v2_candidates
from .contracts import AggregationFeatureSchema
from .dataset_builder import build_feature_panel


MAX_SAFE_WORKERS = 8


def _atomic_json(payload: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    os.replace(temporary, path)


@lru_cache(maxsize=512)
def _source_version(path_text: str) -> str:
    digest = hashlib.sha256()
    with Path(path_text).open("rb") as stream:
        while True:
            block = stream.read(1024 * 1024)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()[:20]


def _source_path(data_root: Path, horizon: str, ticker: str) -> Path:
    return data_root / horizon / f"{ticker.replace('.', '_')}.csv.gz"


def _snapshot_chunk(
    data_root_text: str,
    snapshot_root_text: str,
    horizon: str,
    ticker: str,
    decision_iso: list[str],
    spec_payload: dict,
) -> dict:
    from research.pattern_backtest.config import HorizonSpec

    data_root = Path(data_root_text)
    snapshot_store = CandidateSnapshotStore(snapshot_root_text)
    source_path = _source_path(data_root, horizon, ticker)
    source_version = _source_version(str(source_path.resolve()))
    frame = load_ticker(data_root, horizon, ticker)
    spec = HorizonSpec(**spec_payload)
    written = 0
    candidate_count = 0
    detector_errors = 0
    candidate_errors = 0

    for decision_text in decision_iso:
        decision = pd.Timestamp(decision_text)
        available = frame.loc[frame["time"] <= decision]
        if len(available) < spec.minimum_history_bars:
            continue
        window = available.tail(spec.rolling_window_bars).reset_index(drop=True)
        candidates, analytical, actionable = capture_v2_candidates(
            ticker, window, decision, spec
        )
        snapshot = CandidateSnapshot.from_candidates(
            ticker=ticker,
            horizon=horizon,
            decision_time=decision,
            candidates=candidates,
            source_data_version=source_version,
            analytical_summary=analytical,
            actionable_summary=actionable,
        )
        snapshot_store.write(snapshot)
        written += 1
        candidate_count += len(candidates)
        detector_errors += int(analytical.get("detector_errors") or 0)
        candidate_errors += int(analytical.get("candidate_errors") or 0)
    return {
        "ticker": ticker,
        "horizon": horizon,
        "written": written,
        "candidate_count": candidate_count,
        "detector_errors": detector_errors,
        "candidate_errors": candidate_errors,
    }


def _existing_snapshots(
    store: CandidateSnapshotStore,
    horizons: list[str],
) -> dict[tuple[str, str, str, str], CandidateSnapshot]:
    return {
        (snapshot.horizon, snapshot.ticker, snapshot.decision_time, snapshot.source_data_version): snapshot
        for snapshot in store.iter_snapshots(horizons=horizons)
    }


def _missing_decisions(
    *,
    horizon: str,
    ticker: str,
    schedule_iso: list[str],
    source_version: str,
    existing: dict[tuple[str, str, str, str], CandidateSnapshot],
) -> list[str]:
    return [
        decision for decision in schedule_iso
        if (horizon, ticker, pd.Timestamp(decision).isoformat(), source_version) not in existing
    ]


def _chunks(values: list[str], size: int) -> list[list[str]]:
    return [values[index:index + size] for index in range(0, len(values), size)]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-root", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--chunk-decisions", type=int, default=5)
    parser.add_argument("--max-decisions", type=int, default=None)
    parser.add_argument("--horizons", nargs="*", choices=tuple(HORIZONS), default=list(HORIZONS))
    parser.add_argument(
        "--tickers",
        nargs="*",
        default=None,
        help="Optional ticker whitelist for smoke tests or scoped rebuilds.",
    )
    parser.add_argument("--build-feature-panel", action="store_true")
    args = parser.parse_args()

    data_root = Path(args.data_root).resolve()
    output = Path(args.output).resolve()
    snapshot_root = output / "candidate_snapshots"
    store = CandidateSnapshotStore(snapshot_root)
    workers = min(MAX_SAFE_WORKERS, max(1, args.workers))
    chunk_size = max(1, args.chunk_decisions)
    requested_tickers = (
        {ticker.strip().upper() for ticker in args.tickers if ticker.strip()}
        if args.tickers
        else None
    )
    existing = _existing_snapshots(store, args.horizons)
    manifest = {
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "snapshot_schema_version": SNAPSHOT_SCHEMA_VERSION,
        "workers": workers,
        "chunk_decisions": chunk_size,
        "max_decisions": args.max_decisions,
        "requested_tickers": sorted(requested_tickers) if requested_tickers else None,
        "horizons": {},
    }
    _atomic_json(manifest, output / "snapshot_status.json")

    for horizon in args.horizons:
        if requested_tickers is not None:
            frames = {
                ticker: frame
                for ticker in sorted(requested_tickers)
                if not (frame := load_ticker(data_root, horizon, ticker)).empty
            }
            missing_tickers = sorted(requested_tickers.difference(frames))
            if missing_tickers:
                raise ValueError(
                    f"Tickers unavailable for {horizon}: {', '.join(missing_tickers)}"
                )
        else:
            frames = load_horizon(data_root, horizon)
        schedule = build_schedule(frames, horizon)
        if args.max_decisions is not None:
            schedule = schedule[-max(1, args.max_decisions):]
        schedule_iso = [pd.Timestamp(value).isoformat() for value in schedule]
        tasks = []
        reused = 0
        reused_candidates = 0
        reused_detector_errors = 0
        reused_candidate_errors = 0
        for ticker in sorted(frames):
            source_path = _source_path(data_root, horizon, ticker)
            source_version = _source_version(str(source_path.resolve()))
            missing = _missing_decisions(
                horizon=horizon,
                ticker=ticker,
                schedule_iso=schedule_iso,
                source_version=source_version,
                existing=existing,
            )
            reused_snapshots = [
                existing[(horizon, ticker, pd.Timestamp(decision).isoformat(), source_version)]
                for decision in schedule_iso
                if (horizon, ticker, pd.Timestamp(decision).isoformat(), source_version) in existing
            ]
            reused += len(reused_snapshots)
            reused_candidates += sum(len(snapshot.candidates) for snapshot in reused_snapshots)
            reused_detector_errors += sum(
                int(snapshot.analytical_summary.get("detector_errors") or 0)
                for snapshot in reused_snapshots
            )
            reused_candidate_errors += sum(
                int(snapshot.analytical_summary.get("candidate_errors") or 0)
                for snapshot in reused_snapshots
            )
            for chunk in _chunks(missing, chunk_size):
                tasks.append((ticker, chunk))

        totals = {
            "source_tickers": len(frames),
            "schedule_points": len(schedule_iso),
            "snapshots_reused": reused,
            "candidates_reused": reused_candidates,
            "snapshots_written": 0,
            "candidates_written": 0,
            "detector_errors": reused_detector_errors,
            "candidate_errors": reused_candidate_errors,
            "chunk_failures": [],
        }
        with ProcessPoolExecutor(max_workers=workers) as pool:
            futures = {
                pool.submit(
                    _snapshot_chunk,
                    str(data_root),
                    str(snapshot_root),
                    horizon,
                    ticker,
                    chunk,
                    asdict(HORIZONS[horizon]),
                ): (ticker, chunk)
                for ticker, chunk in tasks
            }
            for completed, future in enumerate(as_completed(futures), start=1):
                ticker, chunk = futures[future]
                try:
                    result = future.result()
                    totals["snapshots_written"] += result["written"]
                    totals["candidates_written"] += result["candidate_count"]
                    totals["detector_errors"] += result["detector_errors"]
                    totals["candidate_errors"] += result["candidate_errors"]
                except Exception as exc:
                    totals["chunk_failures"].append({
                        "ticker": ticker,
                        "decision_start": chunk[0],
                        "decision_end": chunk[-1],
                        "error": f"{type(exc).__name__}: {exc}",
                    })
                if completed % 10 == 0 or completed == len(tasks):
                    _atomic_json({
                        **manifest,
                        "active_horizon": horizon,
                        "tasks_completed": completed,
                        "tasks_total": len(tasks),
                        "active_totals": totals,
                        "updated_at_utc": datetime.now(timezone.utc).isoformat(),
                    }, output / "snapshot_status.json")
        if totals["chunk_failures"]:
            _atomic_json(totals, output / f"{horizon}_snapshot_failures.json")
            raise RuntimeError(
                f"{len(totals['chunk_failures'])} snapshot chunks failed for {horizon}; rerun resumes completed work"
            )
        manifest["horizons"][horizon] = totals
        _atomic_json(manifest, output / "snapshot_status.json")

    if args.build_feature_panel:
        features, schema = build_feature_panel(store, horizons=args.horizons)
        feature_root = output / "feature_panel"
        feature_root.mkdir(parents=True, exist_ok=True)
        panel_format = "parquet"
        panel_path = feature_root / "features.parquet"
        temporary = feature_root / "features.tmp.parquet"
        try:
            features.to_parquet(temporary, index=False)
            os.replace(temporary, panel_path)
        except ImportError:
            temporary.unlink(missing_ok=True)
            panel_format = "csv.gz"
            panel_path = feature_root / "features.csv.gz"
            temporary = feature_root / "features.tmp.csv.gz"
            features.to_csv(temporary, index=False, compression="gzip")
            os.replace(temporary, panel_path)
        _atomic_json(asdict(schema), feature_root / "feature_schema.json")
        manifest["feature_panel"] = {
            "rows": len(features),
            "features": len(schema.pattern_names) + len(schema.pattern_families),
            "feature_version": schema.feature_version,
            "format": panel_format,
            "path": str(panel_path),
        }

    manifest["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
    _atomic_json(manifest, output / "snapshot_manifest.json")
    _atomic_json(manifest, output / "snapshot_status.json")


if __name__ == "__main__":
    main()
