"""Stream a fixed-schema weekly panel from base and incremental candidate stores."""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import os
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from .candidate_store import CandidateSnapshotStore
from .contracts import AggregationFeatureSchema
from .feature_builder import PatternAggregationFeatureBuilder


PROTOCOL_ID = "weekly-frozen-2018-v1.0"


def _atomic_json(payload: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    os.replace(temporary, path)


def _schema(path: Path) -> AggregationFeatureSchema:
    payload = json.loads(path.read_text(encoding="utf-8"))
    return AggregationFeatureSchema(
        pattern_names=tuple(payload["pattern_names"]),
        pattern_families=tuple(payload["pattern_families"]),
        feature_version=payload["feature_version"],
        top_k_confidences=tuple(payload["top_k_confidences"]),
    )


def _rule_row(snapshot, model: str, summary: dict) -> dict:
    return {
        "horizon": snapshot.horizon,
        "ticker": snapshot.ticker,
        "decision_time": pd.Timestamp(snapshot.decision_time).isoformat(),
        "model": model,
        "alpha_score": float(summary.get("alpha_score") or 0.0),
        "direction_score": float(summary.get("direction_score") or 0.0),
        "confidence": float(summary.get("confidence") or 0.0),
        "actionable": bool(summary.get("actionable", False)),
        "abstain": bool(summary.get("abstain", True)),
        "active_candidate_count": int(summary.get("active_candidate_count") or 0),
        "snapshot_identity": snapshot.cache_identity,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-candidate-root", required=True)
    parser.add_argument("--incremental-candidate-root", required=True)
    parser.add_argument("--universe-csv", required=True)
    parser.add_argument("--schema", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    output = Path(args.output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    universe = pd.read_csv(args.universe_csv)
    allowed = set(universe.loc[universe["eligible"].astype(bool), "analysis_ticker"].astype(str))
    schema = _schema(Path(args.schema).resolve())
    builder = PatternAggregationFeatureBuilder(schema)
    feature_names = builder.feature_names()
    feature_columns = [
        "horizon", "ticker", "decision_time", "snapshot_identity", "feature_version",
        "candidate_schema_version", "source_data_version", *feature_names,
    ]
    rule_columns = [
        "horizon", "ticker", "decision_time", "model", "alpha_score", "direction_score",
        "confidence", "actionable", "abstain", "active_candidate_count", "snapshot_identity",
    ]
    feature_target = output / "features.csv.gz"
    rule_target = output / "rule_v2_signals.csv.gz"
    feature_temporary = feature_target.with_name(feature_target.name + ".tmp")
    rule_temporary = rule_target.with_name(rule_target.name + ".tmp")
    seen: set[tuple[str, str, str]] = set()
    seen_tickers: set[str] = set()
    store_counts: dict[str, int] = {}
    candidates_read = 0
    detector_errors = 0
    candidate_errors = 0

    with gzip.open(feature_temporary, "wt", encoding="utf-8", newline="") as feature_stream, gzip.open(
        rule_temporary, "wt", encoding="utf-8", newline=""
    ) as rule_stream:
        feature_writer = csv.DictWriter(feature_stream, fieldnames=feature_columns, extrasaction="ignore")
        rule_writer = csv.DictWriter(rule_stream, fieldnames=rule_columns, extrasaction="ignore")
        feature_writer.writeheader()
        rule_writer.writeheader()
        for label, root in (
            ("base", Path(args.base_candidate_root).resolve()),
            ("incremental", Path(args.incremental_candidate_root).resolve()),
        ):
            store = CandidateSnapshotStore(root)
            count = 0
            for snapshot in store.iter_snapshots(horizons=("5_sessions",)):
                if snapshot.ticker not in allowed:
                    continue
                key = (snapshot.horizon, snapshot.ticker, pd.Timestamp(snapshot.decision_time).isoformat())
                if key in seen:
                    continue
                seen.add(key)
                seen_tickers.add(snapshot.ticker)
                count += 1
                candidates_read += len(snapshot.candidates)
                detector_errors += int(snapshot.analytical_summary.get("detector_errors") or 0)
                candidate_errors += int(snapshot.analytical_summary.get("candidate_errors") or 0)
                features = builder.transform(snapshot.candidates)
                feature_writer.writerow({
                    "horizon": snapshot.horizon,
                    "ticker": snapshot.ticker,
                    "decision_time": pd.Timestamp(snapshot.decision_time).isoformat(),
                    "snapshot_identity": snapshot.cache_identity,
                    "feature_version": schema.feature_version,
                    "candidate_schema_version": snapshot.schema_version,
                    "source_data_version": snapshot.source_data_version,
                    **features,
                })
                rule_writer.writerow(_rule_row(snapshot, "v2_analytical", snapshot.analytical_summary))
                rule_writer.writerow(_rule_row(snapshot, "v2_actionable", snapshot.actionable_summary))
            store_counts[label] = count

    os.replace(feature_temporary, feature_target)
    os.replace(rule_temporary, rule_target)
    missing = sorted(allowed - seen_tickers)
    schema_payload = asdict(schema)
    _atomic_json(schema_payload, output / "feature_schema.json")
    decisions = []
    with gzip.open(feature_target, "rt", encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            decisions.append(row["decision_time"])
    manifest = {
        "protocol_id": PROTOCOL_ID,
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "schema": schema_payload,
        "eligible_universe_tickers": len(allowed),
        "tickers_with_snapshots": len(seen_tickers),
        "missing_snapshot_tickers": missing,
        "snapshots_by_store": store_counts,
        "unique_feature_rows": len(seen),
        "unique_rule_rows": 2 * len(seen),
        "decisions": len(set(decisions)),
        "decision_start": min(decisions) if decisions else None,
        "decision_end": max(decisions) if decisions else None,
        "candidates_read": candidates_read,
        "detector_errors": detector_errors,
        "candidate_errors": candidate_errors,
        "feature_columns": len(feature_names),
    }
    _atomic_json(manifest, output / "panel_manifest.json")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
