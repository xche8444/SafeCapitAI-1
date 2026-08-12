"""Atomic, versioned storage for point-in-time V2 candidate snapshots."""

from __future__ import annotations

import gzip
import hashlib
import json
import os
from dataclasses import asdict, dataclass, is_dataclass
from datetime import date, datetime
from enum import Enum
from pathlib import Path
from typing import Any, Iterable, Iterator

import numpy as np
import pandas as pd


SNAPSHOT_SCHEMA_VERSION = "candidate-snapshot-v1"


def _json_value(value: Any) -> Any:
    if is_dataclass(value):
        return _json_value(asdict(value))
    if isinstance(value, dict):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_json_value(item) for item in value]
    if isinstance(value, Enum):
        return _json_value(value.value)
    if isinstance(value, (pd.Timestamp, datetime, date)):
        return pd.Timestamp(value).isoformat()
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.floating):
        return None if np.isnan(value) else float(value)
    if isinstance(value, np.bool_):
        return bool(value)
    return value


@dataclass(frozen=True)
class CandidateSnapshot:
    ticker: str
    horizon: str
    decision_time: str
    candidates: tuple[dict[str, Any], ...]
    detector_version: str
    detector_parameter_version: str
    matcher_parameter_version: str
    knowledge_version: str
    projection_version: str
    source_data_version: str
    analytical_summary: dict[str, Any]
    actionable_summary: dict[str, Any]
    schema_version: str = SNAPSHOT_SCHEMA_VERSION

    @classmethod
    def from_candidates(
        cls,
        *,
        ticker: str,
        horizon: str,
        decision_time: pd.Timestamp | str,
        candidates: Iterable[Any],
        source_data_version: str,
        analytical_summary: dict[str, Any] | None = None,
        actionable_summary: dict[str, Any] | None = None,
    ) -> "CandidateSnapshot":
        payloads = tuple(_json_value(candidate) for candidate in candidates)

        def common_version(field: str) -> str:
            values = sorted({str(item.get(field) or "unknown") for item in payloads})
            return "+".join(values) if values else "none"

        return cls(
            ticker=ticker,
            horizon=horizon,
            decision_time=pd.Timestamp(decision_time).isoformat(),
            candidates=payloads,
            detector_version=common_version("detector_version"),
            detector_parameter_version=common_version("detector_parameter_version"),
            matcher_parameter_version=common_version("matcher_parameter_version"),
            knowledge_version=common_version("knowledge_version"),
            projection_version=common_version("projection_version"),
            source_data_version=source_data_version,
            analytical_summary=_json_value(analytical_summary or {}),
            actionable_summary=_json_value(actionable_summary or {}),
        )

    @property
    def cache_identity(self) -> str:
        payload = {
            "schema_version": self.schema_version,
            "ticker": self.ticker,
            "horizon": self.horizon,
            "decision_time": self.decision_time,
            "detector_version": self.detector_version,
            "detector_parameter_version": self.detector_parameter_version,
            "matcher_parameter_version": self.matcher_parameter_version,
            "knowledge_version": self.knowledge_version,
            "projection_version": self.projection_version,
            "source_data_version": self.source_data_version,
        }
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()[:20]

    def to_dict(self) -> dict[str, Any]:
        return _json_value(asdict(self))


class CandidateSnapshotStore:
    def __init__(self, root: str | Path):
        self.root = Path(root).resolve()

    def path_for(self, snapshot: CandidateSnapshot) -> Path:
        ticker = snapshot.ticker.replace(".", "_")
        decision = pd.Timestamp(snapshot.decision_time).strftime("%Y%m%dT%H%M%S%z")
        return (
            self.root
            / snapshot.schema_version
            / snapshot.horizon
            / ticker
            / f"{decision}__{snapshot.cache_identity}.json.gz"
        )

    def write(self, snapshot: CandidateSnapshot) -> Path:
        path = self.path_for(snapshot)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(path.suffix + ".tmp")
        with gzip.open(temporary, "wt", encoding="utf-8") as stream:
            json.dump(snapshot.to_dict(), stream, separators=(",", ":"), sort_keys=True)
        os.replace(temporary, path)
        return path

    def read(self, path: str | Path) -> CandidateSnapshot:
        with gzip.open(Path(path), "rt", encoding="utf-8") as stream:
            payload = json.load(stream)
        payload["candidates"] = tuple(payload.get("candidates", ()))
        return CandidateSnapshot(**payload)

    def iter_snapshots(self, horizons: Iterable[str] | None = None) -> Iterator[CandidateSnapshot]:
        allowed = set(horizons) if horizons is not None else None
        base = self.root / SNAPSHOT_SCHEMA_VERSION
        if not base.exists():
            return
        for path in sorted(base.glob("*/*/*.json.gz")):
            if allowed is not None and path.parent.parent.name not in allowed:
                continue
            yield self.read(path)

    def contains(self, snapshot: CandidateSnapshot) -> bool:
        return self.path_for(snapshot).exists()
