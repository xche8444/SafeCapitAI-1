"""Versioned, customer-editable knowledge profiles for V2 signal candidates."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any

from .contracts import PatternDirection, PatternFamily, PatternResultV2, PatternType


@dataclass(frozen=True)
class PatternKnowledgeProfile:
    profile_name: str
    candidate_mode: str
    primary_interaction_role: str
    confirmation_required: bool
    standalone_directional: bool
    duration_model: str
    duration_min: float
    duration_max: float
    minimum_duration_bars: int
    maximum_duration_bars: int
    confidence_weights: dict[str, float]
    adjustments: dict[str, float]
    priority: str
    source: str

    def __post_init__(self) -> None:
        if not self.profile_name.strip():
            raise ValueError("profile_name must not be empty")
        if self.duration_min < 0 or self.duration_max < self.duration_min:
            raise ValueError("invalid duration range")
        if self.minimum_duration_bars < 1:
            raise ValueError("minimum_duration_bars must be positive")
        if self.maximum_duration_bars < self.minimum_duration_bars:
            raise ValueError("maximum duration must not be below minimum")
        required = {"structure", "confirmation", "aoi", "trend"}
        if set(self.confidence_weights) != required:
            raise ValueError("confidence_weights must contain four standard components")
        if abs(sum(self.confidence_weights.values()) - 1.0) > 1e-9:
            raise ValueError("confidence_weights must sum to 1")


@dataclass(frozen=True)
class PatternKnowledgeRegistry:
    version: str
    client_rules: dict[str, Any]
    profiles: dict[str, dict[str, Any]]
    patterns: dict[str, dict[str, Any]]

    def resolve(self, pattern: PatternResultV2) -> PatternKnowledgeProfile:
        override = self.patterns.get(pattern.pattern_name, {})
        profile_name = override.get("profile") or self._fallback_profile(pattern)
        if profile_name not in self.profiles:
            raise KeyError(f"unknown pattern knowledge profile: {profile_name}")
        values = _deep_merge(self.profiles[profile_name], override)
        values.pop("profile", None)
        return PatternKnowledgeProfile(profile_name=profile_name, **values)

    @staticmethod
    def _fallback_profile(pattern: PatternResultV2) -> str:
        if pattern.family is PatternFamily.HARMONIC:
            return "harmonic"
        if pattern.family is PatternFamily.CANDLESTICK:
            return (
                "candlestick_neutral"
                if pattern.direction is PatternDirection.NEUTRAL
                else "candlestick_directional"
            )
        if pattern.pattern_type is PatternType.MARKET_STATE:
            return "market_state"
        if pattern.pattern_type is PatternType.CONTINUATION:
            return "continuation"
        if pattern.pattern_type is PatternType.CONSOLIDATION:
            return "consolidation_breakout"
        return "chart_reversal"


def load_pattern_knowledge_registry(
    path: str | Path | None = None,
) -> PatternKnowledgeRegistry:
    registry_path = Path(path) if path is not None else Path(__file__).with_name(
        "pattern_knowledge_v2.json"
    )
    payload = json.loads(registry_path.read_text(encoding="utf-8"))
    return PatternKnowledgeRegistry(
        version=payload["version"],
        client_rules=payload["client_rules"],
        profiles=payload["profiles"],
        patterns=payload["patterns"],
    )


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    result = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result
