"""Temporary production adapter for the uncalibrated multi-horizon signal.

This module deliberately exposes a raw single-asset score.  It does not claim
to provide a probability or a cross-sectional percentile.  Exact percentile
calibration remains blocked on a versioned production universe and batch
snapshot service.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, is_dataclass
from functools import lru_cache
import json
import math
from pathlib import Path
import threading
from typing import Any

import numpy as np
import pandas as pd

import pipeline.v2 as v2_package
from pipeline.fetcher import fetch_ohlcv
from pipeline.v2 import pattern_signal_candidate as candidate_module
from research.pattern_backtest.config import HORIZONS
from research.pattern_backtest.signals import _v2_signal


SIGNAL_CONTRACT_VERSION = "pattern-product-signal-v2-raw"
DEFAULT_SIGNAL_ENGINE = "lightgbm"

COMPONENTS: dict[str, dict[str, Any]] = {
    "4h": {"source_horizon": "4h", "weight": 1.0 / 6.0},
    "1d": {"source_horizon": "1_session", "weight": 1.0 / 6.0},
    "5d": {"source_horizon": "5_sessions", "weight": 1.0 / 3.0},
    "10d": {"source_horizon": "5_sessions", "weight": 1.0 / 3.0},
}

SOURCE_COMPONENTS = {
    "4h": ("4h",),
    "1_session": ("1d",),
    "5_sessions": ("5d", "10d"),
}

SOURCE_FETCH_CONFIG = {
    "4h": {"period": "60d", "interval": "30m"},
    "1_session": {"period": "2y", "interval": "1h"},
    "5_sessions": {"period": "10y", "interval": "1d"},
}

PRIMARY_INTERVAL_SOURCE = {
    "30m": "4h",
    "1h": "1_session",
    "1d": "5_sessions",
}

_CAPTURE_LOCK = threading.Lock()


def _finite(value: Any, default: float = 0.0) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return default
    return result if math.isfinite(result) else default


def _clip(value: Any, lower: float = -1.0, upper: float = 1.0) -> float:
    return float(np.clip(_finite(value), lower, upper))


def _text(value: Any, default: str = "") -> str:
    if value is None:
        return default
    if hasattr(value, "value"):
        value = value.value
    text = str(value).strip()
    return text or default


def _value(candidate: Any, name: str, default: Any = None) -> Any:
    if isinstance(candidate, dict):
        return candidate.get(name, default)
    return getattr(candidate, name, default)


def _frame_is_available(frame: Any) -> bool:
    return isinstance(frame, pd.DataFrame) and not frame.empty


def _time_column(frame: pd.DataFrame) -> str:
    if "timestamp" in frame.columns:
        return "timestamp"
    if "time" in frame.columns:
        return "time"
    raise ValueError("OHLCV frame must contain timestamp or time")


def _latest_timestamp(frame: pd.DataFrame) -> pd.Timestamp:
    decision = pd.to_datetime(
        frame[_time_column(frame)].iloc[-1], utc=True, errors="coerce"
    )
    if pd.isna(decision):
        raise ValueError("OHLCV frame has no valid decision timestamp")
    return decision


def _timestamp_at(
    frame: pd.DataFrame,
    index: Any,
    fallback: pd.Timestamp,
) -> str:
    try:
        position = int(index)
    except (TypeError, ValueError):
        return fallback.isoformat()
    if position < 0 or position >= len(frame):
        return fallback.isoformat()
    timestamp = pd.to_datetime(
        frame[_time_column(frame)].iloc[position], utc=True, errors="coerce"
    )
    return fallback.isoformat() if pd.isna(timestamp) else timestamp.isoformat()


def _fetch_source_frames(
    ticker: str,
    primary_frame: pd.DataFrame,
    interval: str,
) -> dict[str, pd.DataFrame]:
    frames: dict[str, pd.DataFrame] = {}
    primary_source = PRIMARY_INTERVAL_SOURCE.get(str(interval).strip().lower())
    if primary_source and _frame_is_available(primary_frame):
        frames[primary_source] = primary_frame

    missing = {
        source: config
        for source, config in SOURCE_FETCH_CONFIG.items()
        if source not in frames
    }
    if not missing:
        return frames

    with ThreadPoolExecutor(max_workers=len(missing)) as executor:
        futures = {
            executor.submit(
                fetch_ohlcv,
                ticker,
                period=config["period"],
                interval=config["interval"],
            ): source
            for source, config in missing.items()
        }
        for future in as_completed(futures):
            source = futures[future]
            try:
                frame = future.result()
            except Exception:
                frame = pd.DataFrame()
            if _frame_is_available(frame):
                frames[source] = frame
    return frames


def _capture_source(
    ticker: str,
    frame: pd.DataFrame,
    source_horizon: str,
) -> dict[str, Any]:
    decision = _latest_timestamp(frame)
    original_module_builder = candidate_module.build_pattern_signal_candidate_v2
    original_package_builder = getattr(
        v2_package, "build_pattern_signal_candidate_v2", None
    )
    captured: list[Any] = []

    def recording_builder(*args, **kwargs):
        candidate = original_module_builder(*args, **kwargs)
        captured.append(candidate)
        return candidate

    # The canonical research wrapper temporarily replaces public builder
    # references.  Serialize this operation across concurrent web jobs.
    with _CAPTURE_LOCK:
        candidate_module.build_pattern_signal_candidate_v2 = recording_builder
        if original_package_builder is not None:
            v2_package.build_pattern_signal_candidate_v2 = recording_builder
        try:
            analytical, actionable = _v2_signal(
                ticker,
                frame,
                decision,
                HORIZONS[source_horizon],
            )
        finally:
            candidate_module.build_pattern_signal_candidate_v2 = (
                original_module_builder
            )
            if original_package_builder is not None:
                v2_package.build_pattern_signal_candidate_v2 = (
                    original_package_builder
                )

    return {
        "frame": frame,
        "decision": decision,
        "candidates": tuple(captured),
        "analytical": analytical,
        "actionable": actionable,
    }


def _collect_sources(
    ticker: str,
    frames: dict[str, pd.DataFrame],
) -> dict[str, dict[str, Any]]:
    sources: dict[str, dict[str, Any]] = {}
    for source_horizon in SOURCE_FETCH_CONFIG:
        frame = frames.get(source_horizon)
        if not _frame_is_available(frame):
            continue
        sources[source_horizon] = _capture_source(
            ticker,
            frame,
            source_horizon,
        )
    return sources


def _eligible_count(candidates: tuple[Any, ...]) -> int:
    return sum(
        bool(_value(candidate, "eligible_for_aggregation", False))
        for candidate in candidates
    )


def _component_direction(evidence: float) -> str:
    if evidence >= 0.10:
        return "Bullish"
    if evidence <= -0.10:
        return "Bearish"
    return "Neutral"


def _final_direction(score: float) -> str:
    if score >= 55.0:
        return "Bullish"
    if score <= 45.0:
        return "Bearish"
    return "Neutral"


def _unavailable_component(name: str, config: dict[str, Any]) -> dict[str, Any]:
    return {
        "name": name,
        "source_horizon": config["source_horizon"],
        "weight": config["weight"],
        "status": "unavailable",
        "as_of": None,
        "direction": "Neutral",
        "score": 50.0,
        "evidence": 0.0,
        "confidence": 0.0,
        "pattern_count": 0,
        "eligible_pattern_count": 0,
        "actionable": False,
    }


def _rule_components(sources: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    output: dict[str, dict[str, Any]] = {}
    for name, config in COMPONENTS.items():
        source = sources.get(config["source_horizon"])
        if source is None:
            output[name] = _unavailable_component(name, config)
            continue
        analytical = source["analytical"] or {}
        actionable = source["actionable"] or {}
        candidates = source["candidates"]
        evidence = _clip(analytical.get("alpha_score", 0.0))
        confidence = _finite(analytical.get("confidence", abs(evidence)))
        if confidence <= 1.0:
            confidence *= 100.0
        output[name] = {
            "name": name,
            "source_horizon": config["source_horizon"],
            "weight": config["weight"],
            "status": "available",
            "as_of": source["decision"].isoformat(),
            "direction": _component_direction(evidence),
            "score": round(50.0 + 50.0 * evidence, 4),
            "evidence": round(evidence, 8),
            "confidence": round(float(np.clip(confidence, 0.0, 100.0)), 4),
            "pattern_count": len(candidates),
            "eligible_pattern_count": _eligible_count(candidates),
            "actionable": bool(
                actionable.get("is_actionable", actionable.get("actionable", False))
            ),
            "aggregation": "canonical_v2_analytical",
        }
    return output


def _model_bundle_path() -> Path:
    return Path(__file__).resolve().parent / "models" / "multi_horizon_lightgbm_v1"


@lru_cache(maxsize=1)
def _load_model_bundle():
    try:
        from lightgbm import Booster
        from research.ml_aggregation.contracts import AggregationFeatureSchema
        from research.ml_aggregation.feature_builder import (
            PatternAggregationFeatureBuilder,
        )
    except ImportError as exc:
        raise RuntimeError(
            "The LightGBM product signal requires the lightgbm and "
            "research.ml_aggregation packages"
        ) from exc

    bundle_path = _model_bundle_path()
    manifest_path = bundle_path / "manifest.json"
    if not manifest_path.exists():
        raise RuntimeError(f"LightGBM model bundle is missing: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    schema_payload = manifest["feature_schema"]
    schema = AggregationFeatureSchema(
        pattern_names=tuple(schema_payload["pattern_names"]),
        pattern_families=tuple(schema_payload["pattern_families"]),
        feature_version=schema_payload["feature_version"],
        top_k_confidences=tuple(schema_payload["top_k_confidences"]),
    )
    builder = PatternAggregationFeatureBuilder(schema)
    models = {
        name: Booster(
            model_str=(bundle_path / config["model_file"]).read_text(
                encoding="utf-8"
            )
        )
        for name, config in manifest["components"].items()
    }
    return manifest, builder, models


def _lightgbm_components(
    sources: dict[str, dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    manifest, builder, models = _load_model_bundle()
    source_features = {
        source_horizon: builder.transform(source["candidates"])
        for source_horizon, source in sources.items()
    }
    output: dict[str, dict[str, Any]] = {}
    for name, config in COMPONENTS.items():
        source_horizon = config["source_horizon"]
        source = sources.get(source_horizon)
        if source is None:
            output[name] = _unavailable_component(name, config)
            continue
        model_config = manifest["components"][name]
        selected_features = model_config["selected_features"]
        features = source_features[source_horizon]
        vector = np.asarray(
            [[_finite(features.get(feature, 0.0)) for feature in selected_features]],
            dtype=np.float32,
        )
        prediction_z = _finite(models[name].predict(vector)[0])
        evidence = math.tanh(prediction_z)
        candidates = source["candidates"]
        actionable = source["actionable"] or {}
        output[name] = {
            "name": name,
            "source_horizon": source_horizon,
            "weight": config["weight"],
            "status": "available",
            "as_of": source["decision"].isoformat(),
            "direction": _component_direction(evidence),
            "score": round(50.0 + 50.0 * evidence, 4),
            "evidence": round(evidence, 8),
            "prediction_z": round(prediction_z, 8),
            "confidence": round(min(100.0, abs(evidence) * 100.0), 4),
            "pattern_count": len(candidates),
            "eligible_pattern_count": _eligible_count(candidates),
            "actionable": bool(
                actionable.get("is_actionable", actionable.get("actionable", False))
            ),
            "selected_feature_count": len(selected_features),
            "aggregation": "frozen_latest_rolling_lightgbm",
        }
    return output


def _public_patterns(
    ticker: str,
    sources: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    patterns: list[dict[str, Any]] = []
    for source_horizon, source in sources.items():
        frame = source["frame"]
        decision = source["decision"]
        for candidate in source["candidates"]:
            confidence = _finite(_value(candidate, "confidence", 0.0))
            display_score = confidence * 100.0 if confidence <= 1.0 else confidence
            formation_start = _value(candidate, "formation_start_index")
            formation_end = _value(candidate, "formation_end_index")
            pattern_name = _text(
                _value(candidate, "pattern_name"), "Unknown Pattern"
            )
            direction = _text(_value(candidate, "direction"), "Neutral").title()
            family = _text(_value(candidate, "pattern_family"), "other").lower()
            patterns.append(
                {
                    "ticker": str(ticker).upper(),
                    "pattern": pattern_name,
                    "name": pattern_name,
                    "family": family,
                    "pattern_family": family,
                    "signal": direction,
                    "direction": direction,
                    "score": round(float(np.clip(display_score, 0.0, 100.0)), 4),
                    "confidence": round(confidence, 8),
                    "eligible_for_aggregation": bool(
                        _value(candidate, "eligible_for_aggregation", False)
                    ),
                    "is_confirmed": bool(_value(candidate, "is_confirmed", False)),
                    "source_horizon": source_horizon,
                    "input_components": list(SOURCE_COMPONENTS[source_horizon]),
                    "time_interval": source_horizon,
                    "time": _timestamp_at(frame, formation_start, decision),
                    "end_time": _timestamp_at(frame, formation_end, decision),
                }
            )
    patterns.sort(
        key=lambda item: (item["end_time"], item["score"]),
        reverse=True,
    )
    return patterns


def _aggregate(
    ticker: str,
    engine: str,
    components: dict[str, dict[str, Any]],
    patterns: list[dict[str, Any]],
) -> dict[str, Any]:
    available = [item for item in components.values() if item["status"] == "available"]
    available_weight = sum(_finite(item["weight"]) for item in available)
    raw_strength = 0.0
    if available_weight > 0.0:
        raw_strength = sum(
            _finite(item["weight"]) * _finite(item["evidence"])
            for item in available
        ) / available_weight
    raw_strength = _clip(raw_strength)
    raw_score = 50.0 + 50.0 * raw_strength
    complete = len(available) == len(COMPONENTS)
    final = _final_direction(raw_score)
    as_of_values = [item["as_of"] for item in available if item.get("as_of")]
    as_of = max(as_of_values) if as_of_values else None
    engine_version = (
        "multi-horizon-lightgbm-raw-v1"
        if engine == "lightgbm"
        else "multi-horizon-rulebase-raw-v1"
    )
    details = [
        f"{name}: {item['direction']} ({item['score']:.1f}/100 raw)"
        for name, item in components.items()
    ]
    interpretation = (
        f"{final} raw multi-horizon pattern evidence ({raw_score:.1f}/100). "
        "A value of 50 is neutral. This score is not a probability and is not "
        "a cross-sectional percentile; values may cluster near 50."
    )
    signal = {
        "contract_version": SIGNAL_CONTRACT_VERSION,
        "engine": engine,
        "engine_version": engine_version,
        "status": "complete" if complete else "partial",
        "ticker": str(ticker).upper(),
        "as_of": as_of,
        "final": final,
        "score": round(raw_score, 4),
        "raw_score": round(raw_score, 4),
        "raw_signal_strength": round(raw_strength, 8),
        "score_scale": "uncalibrated_raw_composite_0_100",
        "score_meaning": "50 is neutral; distance from 50 is signed model evidence",
        "is_probability": False,
        "is_cross_sectional_percentile": False,
        "all_components_valid": complete,
        "available_weight": round(available_weight, 8),
        "weights": {name: config["weight"] for name, config in COMPONENTS.items()},
        "components": components,
        "details": details,
        "interpretation": interpretation,
        "limitations": [
            "Uncalibrated single-asset score",
            "Expected to cluster near 50",
            "Not directly comparable across model engines",
        ],
    }
    return {
        "signal": signal,
        "patterns": patterns,
        "signal_engine": engine,
        "final": final,
        "score": signal["score"],
        "details": details,
        "interpretation": interpretation,
    }


def compute_v2_aggregation(
    ticker: str,
    df: pd.DataFrame,
    interval: str = "1h",
    engine: str | None = None,
) -> dict[str, Any]:
    """Compute one ticker's temporary uncalibrated all-horizon signal."""
    resolved_engine = (engine or DEFAULT_SIGNAL_ENGINE).strip().lower()
    aliases = {"rule": "rulebase", "rule_v2": "rulebase", "lgbm": "lightgbm"}
    resolved_engine = aliases.get(resolved_engine, resolved_engine)
    if resolved_engine not in {"rulebase", "lightgbm"}:
        raise ValueError(f"Unsupported pattern signal engine: {resolved_engine}")

    frames = _fetch_source_frames(ticker, df, interval)
    sources = _collect_sources(ticker, frames)
    if resolved_engine == "lightgbm":
        components = _lightgbm_components(sources)
    else:
        components = _rule_components(sources)
    patterns = _public_patterns(ticker, sources)
    return _aggregate(ticker, resolved_engine, components, patterns)
