"""Causal, reusable Area of Interest evidence for V2 detectors."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any

import numpy as np
import pandas as pd

from .config import AreaOfInterestConfig, MarketStructureConfig
from .contracts import DetectionContext, PatternDirection, PivotEvidence, PivotKind
from .market_structure import extract_causal_pivots, true_range_atr


class AOIType(str, Enum):
    SUPPORT_RESISTANCE = "support_resistance"
    SUPPLY_DEMAND = "supply_demand"
    BREAKOUT_RETEST = "breakout_retest"
    CONFLUENCE = "confluence"


class AOIStatus(str, Enum):
    ACTIVE = "active"
    RETEST_CONFIRMED = "retest_confirmed"
    INVALIDATED = "invalidated"


@dataclass(frozen=True)
class AreaOfInterestEvidence:
    name: str
    aoi_type: AOIType
    status: AOIStatus
    direction: PatternDirection
    lower_price: float
    upper_price: float
    created_index: int
    created_time: datetime
    last_evaluated_index: int
    strength: float
    touch_count: int
    sources: tuple[str, ...]
    pivots: tuple[PivotEvidence, ...] = ()
    breakout_index: int | None = None
    retest_index: int | None = None
    invalidation_index: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("AOI name must not be empty")
        if not np.isfinite(self.lower_price) or not np.isfinite(self.upper_price):
            raise ValueError("AOI bounds must be finite")
        if self.upper_price < self.lower_price:
            raise ValueError("AOI upper bound cannot be below lower bound")
        if self.created_index < 0 or self.last_evaluated_index < self.created_index:
            raise ValueError("invalid AOI evaluation range")
        if not 0.0 <= self.strength <= 1.0:
            raise ValueError("AOI strength must be in [0, 1]")
        if self.touch_count < 1:
            raise ValueError("AOI touch_count must be positive")
        if not self.sources:
            raise ValueError("AOI must retain at least one source")

    def contains(self, price: float, tolerance: float = 0.0) -> bool:
        return self.lower_price - tolerance <= price <= self.upper_price + tolerance

    def to_dict(self) -> dict[str, Any]:
        return _jsonable(asdict(self))


def detect_areas_of_interest_v2(
    df: pd.DataFrame,
    context: DetectionContext,
    config: AreaOfInterestConfig | None = None,
    structure_config: MarketStructureConfig | None = None,
    *,
    time_column: str = "time",
) -> tuple[AreaOfInterestEvidence, ...]:
    """Return independent AOIs plus breakout-retest and confluence evidence."""

    cfg = config or AreaOfInterestConfig()
    structure_cfg = structure_config or MarketStructureConfig()
    candles, pivots = extract_causal_pivots(
        df, context, structure_cfg, time_column=time_column
    )
    if candles.empty:
        return ()
    if "open" not in candles.columns:
        raise KeyError("AOI supply/demand detection requires the open column")
    candles["open"] = pd.to_numeric(candles["open"], errors="coerce")
    if candles["open"].isna().any():
        raise ValueError("open column contains non-numeric or missing values")

    atr = true_range_atr(candles, structure_cfg.atr_period).to_numpy(dtype=float)
    swing_zones = _swing_zones(candles, pivots, atr, cfg, time_column)
    displacement_zones = _displacement_zones(candles, atr, cfg, time_column)
    base_zones = swing_zones + displacement_zones
    retest_zones = _breakout_retests(candles, swing_zones, atr, cfg, time_column)
    confluence_zones = _confluence(candles, base_zones, atr, cfg, time_column)
    return tuple(base_zones + retest_zones + confluence_zones)


def _swing_zones(
    candles: pd.DataFrame,
    pivots: tuple[PivotEvidence, ...],
    atr: np.ndarray,
    cfg: AreaOfInterestConfig,
    time_column: str,
) -> list[AreaOfInterestEvidence]:
    zones: list[AreaOfInterestEvidence] = []
    for kind, name, direction, source in (
        (PivotKind.LOW, "Swing Support", PatternDirection.BULLISH, "swing_support"),
        (PivotKind.HIGH, "Swing Resistance", PatternDirection.BEARISH, "swing_resistance"),
    ):
        clusters: list[list[PivotEvidence]] = []
        for pivot in (item for item in pivots if item.kind is kind):
            match = None
            for cluster in clusters:
                center = float(np.median([item.price for item in cluster]))
                tolerance = cfg.maximum_cluster_distance_atr * max(
                    float(atr[pivot.occurrence_index]), 1e-12
                )
                spaced = pivot.occurrence_index - cluster[-1].occurrence_index >= cfg.minimum_touch_spacing_bars
                if abs(pivot.price - center) <= tolerance and spaced:
                    match = cluster
                    break
            if match is None:
                clusters.append([pivot])
            else:
                match.append(pivot)

        for cluster in clusters:
            if len(cluster) < cfg.minimum_swing_touches:
                continue
            created = cluster[-1].confirmation_index
            local_atr = max(float(atr[created]), 1e-12)
            padding = cfg.zone_padding_atr * local_atr
            low = min(item.price for item in cluster) - padding
            high = max(item.price for item in cluster) + padding
            status, invalidation = _zone_status(
                candles, created, low, high, direction, atr, cfg
            )
            zones.append(AreaOfInterestEvidence(
                name=name,
                aoi_type=AOIType.SUPPORT_RESISTANCE,
                status=status,
                direction=direction,
                lower_price=low,
                upper_price=high,
                created_index=created,
                created_time=_time(candles, created, time_column),
                last_evaluated_index=len(candles) - 1,
                strength=min(1.0, 0.35 + 0.15 * len(cluster)),
                touch_count=len(cluster),
                sources=(source,),
                pivots=tuple(cluster),
                invalidation_index=invalidation,
                metadata={"cluster_tolerance_atr": cfg.maximum_cluster_distance_atr},
            ))
    return zones


def _displacement_zones(
    candles: pd.DataFrame,
    atr: np.ndarray,
    cfg: AreaOfInterestConfig,
    time_column: str,
) -> list[AreaOfInterestEvidence]:
    zones: list[AreaOfInterestEvidence] = []
    for base in range(len(candles) - 1):
        local_atr = max(float(atr[base]), 1e-12)
        base_range = float(candles.iloc[base]["high"] - candles.iloc[base]["low"])
        if base_range > cfg.maximum_base_range_atr * local_atr:
            continue
        end = min(len(candles) - 1, base + cfg.displacement_lookahead_bars)
        base_close = float(candles.iloc[base]["close"])
        for confirmation in range(base + 1, end + 1):
            displacement = float(candles.iloc[confirmation]["close"]) - base_close
            if abs(displacement) < cfg.minimum_displacement_atr * local_atr:
                continue
            bullish = displacement > 0
            direction = PatternDirection.BULLISH if bullish else PatternDirection.BEARISH
            open_price = float(candles.iloc[base]["open"])
            close_price = float(candles.iloc[base]["close"])
            low = float(candles.iloc[base]["low"] if bullish else min(open_price, close_price))
            high = float(max(open_price, close_price) if bullish else candles.iloc[base]["high"])
            status, invalidation = _zone_status(
                candles, confirmation, low, high, direction, atr, cfg
            )
            zones.append(AreaOfInterestEvidence(
                name="Demand Zone" if bullish else "Supply Zone",
                aoi_type=AOIType.SUPPLY_DEMAND,
                status=status,
                direction=direction,
                lower_price=low,
                upper_price=high,
                created_index=confirmation,
                created_time=_time(candles, confirmation, time_column),
                last_evaluated_index=len(candles) - 1,
                strength=min(1.0, abs(displacement) / (3.0 * local_atr)),
                touch_count=1,
                sources=("demand_displacement" if bullish else "supply_displacement",),
                invalidation_index=invalidation,
                metadata={
                    "base_index": base,
                    "displacement_atr": round(abs(displacement) / local_atr, 6),
                },
            ))
            break
    return zones


def _breakout_retests(
    candles: pd.DataFrame,
    swing_zones: list[AreaOfInterestEvidence],
    atr: np.ndarray,
    cfg: AreaOfInterestConfig,
    time_column: str,
) -> list[AreaOfInterestEvidence]:
    results: list[AreaOfInterestEvidence] = []
    for zone in swing_zones:
        breakout_index = None
        breakout_direction = None
        for index in range(zone.created_index + 1, len(candles)):
            close = float(candles.iloc[index]["close"])
            buffer = cfg.breakout_buffer_atr * max(float(atr[index]), 1e-12)
            if close > zone.upper_price + buffer:
                breakout_index, breakout_direction = index, PatternDirection.BULLISH
                break
            if close < zone.lower_price - buffer:
                breakout_index, breakout_direction = index, PatternDirection.BEARISH
                break
        if breakout_index is None or breakout_direction is None:
            continue
        retest_end = min(len(candles) - 1, breakout_index + cfg.maximum_retest_bars)
        for index in range(breakout_index + 1, retest_end + 1):
            tolerance = cfg.retest_tolerance_atr * max(float(atr[index]), 1e-12)
            candle = candles.iloc[index]
            intersects = float(candle["low"]) <= zone.upper_price + tolerance and float(candle["high"]) >= zone.lower_price - tolerance
            holds = (
                float(candle["close"]) > zone.upper_price
                if breakout_direction is PatternDirection.BULLISH
                else float(candle["close"]) < zone.lower_price
            )
            if intersects and holds:
                results.append(AreaOfInterestEvidence(
                    name="Bullish Breakout Retest" if holds and breakout_direction is PatternDirection.BULLISH else "Bearish Breakdown Retest",
                    aoi_type=AOIType.BREAKOUT_RETEST,
                    status=AOIStatus.RETEST_CONFIRMED,
                    direction=breakout_direction,
                    lower_price=zone.lower_price,
                    upper_price=zone.upper_price,
                    created_index=index,
                    created_time=_time(candles, index, time_column),
                    last_evaluated_index=len(candles) - 1,
                    strength=min(1.0, zone.strength + 0.20),
                    touch_count=zone.touch_count + 1,
                    sources=zone.sources + ("breakout_retest",),
                    pivots=zone.pivots,
                    breakout_index=breakout_index,
                    retest_index=index,
                    metadata={"origin_created_index": zone.created_index},
                ))
                break
    return results


def _confluence(
    candles: pd.DataFrame,
    zones: list[AreaOfInterestEvidence],
    atr: np.ndarray,
    cfg: AreaOfInterestConfig,
    time_column: str,
) -> list[AreaOfInterestEvidence]:
    results: list[AreaOfInterestEvidence] = []
    for left_index, left in enumerate(zones):
        if left.status is AOIStatus.INVALIDATED:
            continue
        for right in zones[left_index + 1:]:
            if right.status is AOIStatus.INVALIDATED or left.sources == right.sources:
                continue
            created = max(left.created_index, right.created_index)
            tolerance = cfg.zone_padding_atr * max(float(atr[created]), 1e-12)
            if max(left.lower_price, right.lower_price) > min(left.upper_price, right.upper_price) + tolerance:
                continue
            low = min(left.lower_price, right.lower_price)
            high = max(left.upper_price, right.upper_price)
            direction = left.direction if left.direction is right.direction else PatternDirection.NEUTRAL
            results.append(AreaOfInterestEvidence(
                name="AOI Confluence",
                aoi_type=AOIType.CONFLUENCE,
                status=AOIStatus.ACTIVE,
                direction=direction,
                lower_price=low,
                upper_price=high,
                created_index=created,
                created_time=_time(candles, created, time_column),
                last_evaluated_index=len(candles) - 1,
                strength=min(1.0, max(left.strength, right.strength) + 0.15),
                touch_count=left.touch_count + right.touch_count,
                sources=tuple(dict.fromkeys(left.sources + right.sources)),
                pivots=left.pivots + right.pivots,
                metadata={"component_created_indices": (left.created_index, right.created_index)},
            ))
    return results


def _zone_status(
    candles: pd.DataFrame,
    created: int,
    low: float,
    high: float,
    direction: PatternDirection,
    atr: np.ndarray,
    cfg: AreaOfInterestConfig,
) -> tuple[AOIStatus, int | None]:
    for index in range(created + 1, len(candles)):
        buffer = cfg.invalidation_buffer_atr * max(float(atr[index]), 1e-12)
        close = float(candles.iloc[index]["close"])
        invalidated = close < low - buffer if direction is PatternDirection.BULLISH else close > high + buffer
        if invalidated:
            return AOIStatus.INVALIDATED, index
    return AOIStatus.ACTIVE, None


def _time(candles: pd.DataFrame, index: int, time_column: str) -> datetime:
    return candles.iloc[index][time_column].to_pydatetime()


def _jsonable(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    return value
