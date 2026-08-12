"""Build the frozen-schema weekly feature panel and paired V2 rule signals."""

from __future__ import annotations

import argparse
import json
import os
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from .candidate_store import CandidateSnapshotStore
from .contracts import AggregationFeatureSchema
from .feature_builder import PatternAggregationFeatureBuilder


PROTOCOL_ID = "weekly-lgbm-reliability-v1.0"


def _write_csv(frame: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    frame.to_csv(temporary, index=False, compression="gzip")
    os.replace(temporary, path)


def _write_json(payload: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    os.replace(temporary, path)


def _load_schema(path: Path) -> AggregationFeatureSchema:
    payload = json.loads(path.read_text(encoding="utf-8"))
    return AggregationFeatureSchema(
        pattern_names=tuple(payload["pattern_names"]),
        pattern_families=tuple(payload["pattern_families"]),
        feature_version=payload.get("feature_version", "ml-aggregation-features-v1"),
        top_k_confidences=tuple(payload.get("top_k_confidences", (1, 3, 5))),
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot-root", required=True)
    parser.add_argument("--schema", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    output = Path(args.output).resolve()
    schema = _load_schema(Path(args.schema).resolve())
    builder = PatternAggregationFeatureBuilder(schema)
    store = CandidateSnapshotStore(Path(args.snapshot_root).resolve())
    feature_rows = []
    rule_rows = []
    snapshots_read = 0
    candidate_count = 0
    detector_errors = 0
    candidate_errors = 0

    status = {
        "protocol_id": PROTOCOL_ID,
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "horizon": "5_sessions",
        "schema": asdict(schema),
    }
    _write_json(status, output / "panel_status.json")

    for snapshot in store.iter_snapshots(horizons=["5_sessions"]):
        snapshots_read += 1
        candidate_count += len(snapshot.candidates)
        detector_errors += int(snapshot.analytical_summary.get("detector_errors") or 0)
        candidate_errors += int(snapshot.analytical_summary.get("candidate_errors") or 0)
        feature_rows.append({
            "horizon": snapshot.horizon,
            "ticker": snapshot.ticker,
            "decision_time": pd.Timestamp(snapshot.decision_time),
            "snapshot_identity": snapshot.cache_identity,
            "feature_version": schema.feature_version,
            "candidate_schema_version": snapshot.schema_version,
            "source_data_version": snapshot.source_data_version,
            **builder.transform(snapshot.candidates),
        })
        for model, summary in (
            ("v2_analytical", snapshot.analytical_summary),
            ("v2_actionable", snapshot.actionable_summary),
        ):
            rule_rows.append({
                "horizon": snapshot.horizon,
                "ticker": snapshot.ticker,
                "decision_time": pd.Timestamp(snapshot.decision_time),
                "model": model,
                "alpha_score": float(summary.get("alpha_score") or 0.0),
                "direction_score": float(summary.get("direction_score") or 0.0),
                "confidence": float(summary.get("confidence") or 0.0),
                "actionable": bool(summary.get("actionable", False)),
                "abstain": bool(summary.get("abstain", False)),
                "active_candidate_count": int(summary.get("active_candidate_count") or 0),
                "snapshot_identity": snapshot.cache_identity,
            })
        if snapshots_read % 5000 == 0:
            _write_json({
                **status,
                "snapshots_read": snapshots_read,
                "candidates_read": candidate_count,
                "updated_at_utc": datetime.now(timezone.utc).isoformat(),
            }, output / "panel_status.json")

    features = pd.DataFrame(feature_rows)
    rules = pd.DataFrame(rule_rows)
    key = ["horizon", "ticker", "decision_time"]
    features = features.drop_duplicates(key, keep="last").sort_values(key).reset_index(drop=True)
    rules = rules.drop_duplicates([*key, "model"], keep="last").sort_values([*key, "model"]).reset_index(drop=True)
    _write_csv(features, output / "features.csv.gz")
    _write_csv(rules, output / "rule_v2_signals.csv.gz")
    _write_json(asdict(schema), output / "feature_schema.json")
    manifest = {
        **status,
        "snapshots_read": snapshots_read,
        "unique_feature_rows": len(features),
        "unique_rule_rows": len(rules),
        "tickers": int(features["ticker"].nunique()),
        "decisions": int(features["decision_time"].nunique()),
        "decision_start": features["decision_time"].min().isoformat(),
        "decision_end": features["decision_time"].max().isoformat(),
        "candidates_read": candidate_count,
        "detector_errors": detector_errors,
        "candidate_errors": candidate_errors,
        "feature_columns": len(builder.feature_names()),
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    _write_json(manifest, output / "panel_manifest.json")
    _write_json(manifest, output / "panel_status.json")


if __name__ == "__main__":
    main()
