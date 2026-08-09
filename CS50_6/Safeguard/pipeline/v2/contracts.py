"""Causal, explainable output contracts for V2 pattern detectors."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from enum import Enum
from math import isfinite
from typing import Any


class PatternStatus(str, Enum):
    FORMING = "forming"
    STRUCTURE_DETECTED = "structure_detected"
    AWAITING_CONFIRMATION = "awaiting_confirmation"
    CONFIRMED = "confirmed"
    FAILED_BREAKOUT = "failed_breakout"
    INVALIDATED = "invalidated"
    EXPIRED = "expired"


class PatternDirection(str, Enum):
    BULLISH = "bullish"
    BEARISH = "bearish"
    NEUTRAL = "neutral"


class PatternFamily(str, Enum):
    CANDLESTICK = "candlestick"
    CHART = "chart"
    HARMONIC = "harmonic"


class PatternType(str, Enum):
    REVERSAL = "reversal"
    CONTINUATION = "continuation"
    CONSOLIDATION = "consolidation"
    MARKET_STATE = "market_state"
    INDECISION = "indecision"


class PivotKind(str, Enum):
    HIGH = "high"
    LOW = "low"


class TrendDirection(str, Enum):
    UP = "uptrend"
    DOWN = "downtrend"
    SIDEWAYS = "sideways"
    UNKNOWN = "unknown"


class BreakoutStrength(str, Enum):
    WEAK = "weak"
    VALID = "valid"
    STRONG = "strong"


class BoundaryInteractionType(str, Enum):
    TOUCH = "touch"
    WICK_TEST = "wick_test"
    WEAK_CLOSE_THROUGH = "weak_close_through"
    CONFIRMED_BREAKTHROUGH = "confirmed_breakthrough"
    FAILED_BREAKTHROUGH = "failed_breakthrough"


_ALLOWED_TRANSITIONS: dict[PatternStatus, frozenset[PatternStatus]] = {
    PatternStatus.FORMING: frozenset(
        {
            PatternStatus.STRUCTURE_DETECTED,
            PatternStatus.INVALIDATED,
            PatternStatus.EXPIRED,
        }
    ),
    PatternStatus.STRUCTURE_DETECTED: frozenset(
        {
            PatternStatus.AWAITING_CONFIRMATION,
            PatternStatus.CONFIRMED,
            PatternStatus.INVALIDATED,
            PatternStatus.EXPIRED,
        }
    ),
    PatternStatus.AWAITING_CONFIRMATION: frozenset(
        {
            PatternStatus.CONFIRMED,
            PatternStatus.FAILED_BREAKOUT,
            PatternStatus.INVALIDATED,
            PatternStatus.EXPIRED,
        }
    ),
    PatternStatus.CONFIRMED: frozenset(
        {
            PatternStatus.FAILED_BREAKOUT,
            PatternStatus.INVALIDATED,
            PatternStatus.EXPIRED,
        }
    ),
    PatternStatus.FAILED_BREAKOUT: frozenset(
        {PatternStatus.INVALIDATED, PatternStatus.EXPIRED}
    ),
    PatternStatus.INVALIDATED: frozenset(),
    PatternStatus.EXPIRED: frozenset(),
}


def can_transition(current: PatternStatus, target: PatternStatus) -> bool:
    """Return whether a lifecycle transition is explicitly permitted."""

    return target in _ALLOWED_TRANSITIONS[current]


def _require_finite(name: str, value: float) -> None:
    if not isfinite(value):
        raise ValueError(f"{name} must be finite")


def _require_unit_interval(name: str, value: float) -> None:
    _require_finite(name, value)
    if not 0.0 <= value <= 1.0:
        raise ValueError(f"{name} must be in [0, 1]")


@dataclass(frozen=True)
class DetectionContext:
    ticker: str
    timeframe: str
    as_of_time: datetime
    last_closed_candle_time: datetime
    detector_version: str = "v2"
    parameter_version: str = "pattern-v2.0.0"

    def __post_init__(self) -> None:
        if not self.ticker.strip():
            raise ValueError("ticker must not be empty")
        if not self.timeframe.strip():
            raise ValueError("timeframe must not be empty")
        if self.last_closed_candle_time > self.as_of_time:
            raise ValueError("last closed candle cannot be after as_of_time")
        if not self.detector_version.strip():
            raise ValueError("detector_version must not be empty")
        if not self.parameter_version.strip():
            raise ValueError("parameter_version must not be empty")


@dataclass(frozen=True)
class PivotEvidence:
    kind: PivotKind
    price: float
    occurrence_index: int
    occurrence_time: datetime
    confirmation_index: int
    confirmation_time: datetime
    strength_atr: float | None = None
    label: str | None = None

    def __post_init__(self) -> None:
        _require_finite("pivot price", self.price)
        if self.occurrence_index < 0:
            raise ValueError("occurrence_index must be non-negative")
        if self.confirmation_index < self.occurrence_index:
            raise ValueError("pivot confirmation cannot precede occurrence")
        if self.confirmation_time < self.occurrence_time:
            raise ValueError("pivot confirmation time cannot precede occurrence")
        if self.strength_atr is not None:
            _require_finite("strength_atr", self.strength_atr)
            if self.strength_atr < 0:
                raise ValueError("strength_atr must be non-negative")


@dataclass(frozen=True)
class BoundaryEvidence:
    name: str
    slope: float
    intercept: float
    start_index: int
    end_index: int
    fit_score: float
    touch_count: int
    tolerance_atr: float = 0.0

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("boundary name must not be empty")
        _require_finite("boundary slope", self.slope)
        _require_finite("boundary intercept", self.intercept)
        if self.start_index < 0 or self.end_index < self.start_index:
            raise ValueError("invalid boundary index range")
        _require_unit_interval("fit_score", self.fit_score)
        if self.touch_count < 1:
            raise ValueError("touch_count must be positive")
        _require_finite("tolerance_atr", self.tolerance_atr)
        if self.tolerance_atr < 0:
            raise ValueError("tolerance_atr must be non-negative")

    def value_at(self, candle_index: int) -> float:
        return self.slope * candle_index + self.intercept


@dataclass(frozen=True)
class BreakoutEvidence:
    direction: PatternDirection
    candle_index: int
    candle_time: datetime
    close_price: float
    boundary_name: str
    boundary_value: float
    margin_atr: float
    strength: BreakoutStrength

    def __post_init__(self) -> None:
        if self.direction is PatternDirection.NEUTRAL:
            raise ValueError("a breakout direction cannot be neutral")
        if self.candle_index < 0:
            raise ValueError("breakout candle_index must be non-negative")
        if not self.boundary_name.strip():
            raise ValueError("boundary_name must not be empty")
        _require_finite("close_price", self.close_price)
        _require_finite("boundary_value", self.boundary_value)
        _require_finite("margin_atr", self.margin_atr)
        if self.margin_atr < 0:
            raise ValueError("margin_atr must be non-negative")


@dataclass(frozen=True)
class PriceZoneEvidence:
    """A bounded price area used as completion or interaction evidence."""

    name: str
    lower_price: float
    upper_price: float
    source_ratios: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("price zone name must not be empty")
        _require_finite("lower_price", self.lower_price)
        _require_finite("upper_price", self.upper_price)
        if self.upper_price < self.lower_price:
            raise ValueError("price zone upper bound cannot be below lower bound")


@dataclass(frozen=True)
class BoundaryInteraction:
    interaction_type: BoundaryInteractionType
    direction: PatternDirection
    candle_index: int
    candle_time: datetime
    boundary_name: str
    boundary_value: float
    close_price: float
    high_price: float
    low_price: float
    distance_atr: float

    def __post_init__(self) -> None:
        if self.direction is PatternDirection.NEUTRAL:
            raise ValueError("boundary interaction direction cannot be neutral")
        if self.candle_index < 0:
            raise ValueError("interaction candle_index must be non-negative")
        if not self.boundary_name.strip():
            raise ValueError("boundary_name must not be empty")
        for name in (
            "boundary_value",
            "close_price",
            "high_price",
            "low_price",
            "distance_atr",
        ):
            _require_finite(name, getattr(self, name))
        if self.high_price < self.low_price:
            raise ValueError("interaction high cannot be below low")
        if self.distance_atr < 0:
            raise ValueError("distance_atr must be non-negative")


@dataclass(frozen=True)
class TrendContext:
    expected: TrendDirection | None
    observed: TrendDirection
    start_index: int | None = None
    end_index: int | None = None
    strength: float = 0.0
    structure_labels: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _require_unit_interval("trend strength", self.strength)
        if self.start_index is not None and self.start_index < 0:
            raise ValueError("trend start_index must be non-negative")
        if self.end_index is not None and self.end_index < 0:
            raise ValueError("trend end_index must be non-negative")
        if (
            self.start_index is not None
            and self.end_index is not None
            and self.end_index < self.start_index
        ):
            raise ValueError("trend end_index cannot precede start_index")


@dataclass(frozen=True)
class ConfidenceBreakdown:
    geometry: float
    pivot_quality: float
    symmetry: float
    trend_alignment: float
    confirmation: float
    total: float
    notes: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for name in (
            "geometry",
            "pivot_quality",
            "symmetry",
            "trend_alignment",
            "confirmation",
            "total",
        ):
            _require_unit_interval(name, getattr(self, name))


@dataclass(frozen=True)
class PatternResultV2:
    context: DetectionContext
    pattern_name: str
    family: PatternFamily
    pattern_type: PatternType
    status: PatternStatus
    direction: PatternDirection
    structure_detected: bool
    confirmed: bool
    start_index: int
    end_index: int
    start_time: datetime
    structure_end_time: datetime
    pivots: tuple[PivotEvidence, ...]
    confidence: ConfidenceBreakdown
    confirmation_index: int | None = None
    confirmation_time: datetime | None = None
    upper_boundary: BoundaryEvidence | None = None
    lower_boundary: BoundaryEvidence | None = None
    breakout: BreakoutEvidence | None = None
    completion_zone: PriceZoneEvidence | None = None
    trend: TrendContext | None = None
    invalidation_level: float | None = None
    invalidation_reason: str | None = None
    measured_target: float | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.pattern_name.strip():
            raise ValueError("pattern_name must not be empty")
        if self.start_index < 0 or self.end_index < self.start_index:
            raise ValueError("invalid pattern index range")
        if self.structure_end_time < self.start_time:
            raise ValueError("structure_end_time cannot precede start_time")
        if self.structure_end_time > self.context.last_closed_candle_time:
            raise ValueError("pattern structure uses an unclosed candle")
        if not self.structure_detected and self.status not in {
            PatternStatus.FORMING,
            PatternStatus.INVALIDATED,
            PatternStatus.EXPIRED,
        }:
            raise ValueError("status requires a detected structure")
        if self.confirmed != (self.status is PatternStatus.CONFIRMED):
            raise ValueError("confirmed must match CONFIRMED lifecycle status")
        if self.confirmed:
            if self.confirmation_index is None or self.confirmation_time is None:
                raise ValueError("confirmed patterns require confirmation evidence")
            if self.confirmation_index < self.end_index:
                raise ValueError("confirmation cannot precede structure completion")
            if self.confirmation_time < self.structure_end_time:
                raise ValueError("confirmation cannot precede structure completion")
            if self.confirmation_time > self.context.last_closed_candle_time:
                raise ValueError("confirmation uses an unclosed candle")
        elif self.confirmation_index is not None or self.confirmation_time is not None:
            raise ValueError("unconfirmed patterns cannot have confirmation fields")
        if self.breakout is not None:
            if self.breakout.candle_time > self.context.last_closed_candle_time:
                raise ValueError("breakout uses an unclosed candle")
            if self.breakout.direction is not self.direction:
                raise ValueError("pattern direction must match breakout direction")
        for pivot in self.pivots:
            if pivot.confirmation_time > self.context.last_closed_candle_time:
                raise ValueError("pivot uses confirmation from an unclosed candle")
        for name in ("invalidation_level", "measured_target"):
            value = getattr(self, name)
            if value is not None:
                _require_finite(name, value)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-ready dictionary without leaking Enum instances."""

        return _jsonable(asdict(self))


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
