"""Versioned configuration shared by V2 pattern detectors."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PatternV2Config:
    """Cross-pattern defaults whose values must remain version controlled.

    Pattern-specific thresholds belong in pattern-specific configuration objects.
    This object contains only rules that must be consistent across the V2 pipeline.
    """

    parameter_version: str = "pattern-v2.0.0"
    closed_candles_only: bool = True
    atr_period: int = 14
    weak_breakout_atr: float = 0.05
    strong_breakout_atr: float = 0.25
    minimum_confidence: float = 0.50

    def __post_init__(self) -> None:
        if not self.parameter_version.strip():
            raise ValueError("parameter_version must not be empty")
        if not self.closed_candles_only:
            raise ValueError("V2 detectors must use closed candles only")
        if self.atr_period < 2:
            raise ValueError("atr_period must be at least 2")
        if self.weak_breakout_atr < 0:
            raise ValueError("weak_breakout_atr must be non-negative")
        if self.strong_breakout_atr <= self.weak_breakout_atr:
            raise ValueError(
                "strong_breakout_atr must exceed weak_breakout_atr"
            )
        if not 0.0 <= self.minimum_confidence <= 1.0:
            raise ValueError("minimum_confidence must be in [0, 1]")


@dataclass(frozen=True)
class HarmonicConfig:
    """Versioned pivot, ratio, PRZ, and confirmation rules for harmonics."""

    parameter_version: str = "harmonic-v2.0.0"
    minimum_pattern_span_bars: int = 20
    maximum_pattern_span_bars: int = 600
    maximum_confirmation_bars: int = 10
    confirmation_buffer_atr: float = 0.05
    invalidation_buffer_atr: float = 0.10
    prz_padding_atr: float = 0.05

    def __post_init__(self) -> None:
        if not self.parameter_version.strip():
            raise ValueError("parameter_version must not be empty")
        if self.minimum_pattern_span_bars < 4:
            raise ValueError("minimum_pattern_span_bars must be at least 4")
        if self.maximum_pattern_span_bars <= self.minimum_pattern_span_bars:
            raise ValueError("maximum pattern span must exceed minimum span")
        if self.maximum_confirmation_bars < 1:
            raise ValueError("maximum_confirmation_bars must be positive")
        for name in (
            "confirmation_buffer_atr",
            "invalidation_buffer_atr",
            "prz_padding_atr",
        ):
            if getattr(self, name) < 0:
                raise ValueError(f"{name} must be non-negative")


@dataclass(frozen=True)
class AreaOfInterestConfig:
    """Versioned rules for reusable support, supply/demand, and retest AOIs."""

    parameter_version: str = "area-of-interest-v2.0.0"
    minimum_swing_touches: int = 2
    minimum_touch_spacing_bars: int = 3
    maximum_cluster_distance_atr: float = 0.50
    zone_padding_atr: float = 0.10
    maximum_base_range_atr: float = 0.80
    minimum_displacement_atr: float = 1.50
    displacement_lookahead_bars: int = 3
    breakout_buffer_atr: float = 0.05
    retest_tolerance_atr: float = 0.15
    maximum_retest_bars: int = 10
    invalidation_buffer_atr: float = 0.10

    def __post_init__(self) -> None:
        if not self.parameter_version.strip():
            raise ValueError("parameter_version must not be empty")
        if self.minimum_swing_touches < 2:
            raise ValueError("minimum_swing_touches must be at least 2")
        if self.minimum_touch_spacing_bars < 1:
            raise ValueError("minimum_touch_spacing_bars must be positive")
        if self.displacement_lookahead_bars < 1:
            raise ValueError("displacement_lookahead_bars must be positive")
        if self.maximum_retest_bars < 1:
            raise ValueError("maximum_retest_bars must be positive")
        for name in (
            "maximum_cluster_distance_atr",
            "zone_padding_atr",
            "maximum_base_range_atr",
            "minimum_displacement_atr",
            "breakout_buffer_atr",
            "retest_tolerance_atr",
            "invalidation_buffer_atr",
        ):
            if getattr(self, name) < 0:
                raise ValueError(f"{name} must be non-negative")


@dataclass(frozen=True)
class PatternAOIMatcherConfig:
    """Versioned spatial and causality rules for Pattern-to-AOI matching."""

    parameter_version: str = "pattern-aoi-matcher-v2.0.0"
    strong_proximity_atr: float = 0.25
    maximum_match_distance_atr: float = 0.50
    minimum_overlap_ratio: float = 0.10
    interaction_padding_atr: float = 0.05
    maximum_matches_per_role: int = 3
    include_awaiting_confirmation: bool = True

    def __post_init__(self) -> None:
        if not self.parameter_version.strip():
            raise ValueError("parameter_version must not be empty")
        if self.strong_proximity_atr < 0:
            raise ValueError("strong_proximity_atr must be non-negative")
        if self.maximum_match_distance_atr < self.strong_proximity_atr:
            raise ValueError(
                "maximum_match_distance_atr must not be below strong proximity"
            )
        if not 0.0 <= self.minimum_overlap_ratio <= 1.0:
            raise ValueError("minimum_overlap_ratio must be in [0, 1]")
        if self.interaction_padding_atr < 0:
            raise ValueError("interaction_padding_atr must be non-negative")
        if self.maximum_matches_per_role < 1:
            raise ValueError("maximum_matches_per_role must be positive")


@dataclass(frozen=True)
class MarketStructureConfig:
    """Versioned defaults for causal swing and market-structure extraction."""

    parameter_version: str = "market-structure-v2.0.0"
    pivot_left_bars: int = 3
    pivot_right_bars: int = 3
    atr_period: int = 14
    minimum_swing_atr: float = 0.75
    equal_level_tolerance_atr: float = 0.10

    def __post_init__(self) -> None:
        if not self.parameter_version.strip():
            raise ValueError("parameter_version must not be empty")
        if self.pivot_left_bars < 1 or self.pivot_right_bars < 1:
            raise ValueError("pivot windows must be positive")
        if self.atr_period < 2:
            raise ValueError("atr_period must be at least 2")
        if self.minimum_swing_atr <= 0:
            raise ValueError("minimum_swing_atr must be positive")
        if self.equal_level_tolerance_atr < 0:
            raise ValueError("equal_level_tolerance_atr must be non-negative")


@dataclass(frozen=True)
class BoundaryConfig:
    """Shared defaults for boundary fitting and closed-candle breakthrough."""

    parameter_version: str = "boundary-v2.0.0"
    minimum_line_touches: int = 2
    minimum_zone_touches: int = 3
    maximum_zone_deviation_atr: float = 0.35
    weak_breakthrough_atr: float = 0.05
    strong_breakthrough_atr: float = 0.25
    failed_breakthrough_lookahead: int = 3
    failure_reentry_buffer_atr: float = 0.05

    def __post_init__(self) -> None:
        if not self.parameter_version.strip():
            raise ValueError("parameter_version must not be empty")
        if self.minimum_line_touches < 2:
            raise ValueError("minimum_line_touches must be at least 2")
        if self.minimum_zone_touches < 2:
            raise ValueError("minimum_zone_touches must be at least 2")
        if self.maximum_zone_deviation_atr <= 0:
            raise ValueError("maximum_zone_deviation_atr must be positive")
        if self.weak_breakthrough_atr < 0:
            raise ValueError("weak_breakthrough_atr must be non-negative")
        if self.strong_breakthrough_atr <= self.weak_breakthrough_atr:
            raise ValueError(
                "strong_breakthrough_atr must exceed weak_breakthrough_atr"
            )
        if self.failed_breakthrough_lookahead < 1:
            raise ValueError("failed_breakthrough_lookahead must be positive")
        if self.failure_reentry_buffer_atr < 0:
            raise ValueError("failure_reentry_buffer_atr must be non-negative")


@dataclass(frozen=True)
class HeadShouldersConfig:
    """Versioned geometry and confirmation defaults for the H&S family."""

    parameter_version: str = "head-shoulders-v2.0.0"
    minimum_pattern_span_bars: int = 8
    maximum_pattern_span_bars: int = 120
    minimum_leg_bars: int = 2
    minimum_head_prominence_atr: float = 0.50
    maximum_shoulder_difference_atr: float = 0.60
    maximum_neckline_slope_atr_per_bar: float = 0.15
    minimum_time_symmetry: float = 0.35
    minimum_pretrend_points: int = 4
    maximum_confirmation_bars: int = 20
    invalidation_buffer_atr: float = 0.05

    def __post_init__(self) -> None:
        if not self.parameter_version.strip():
            raise ValueError("parameter_version must not be empty")
        if self.minimum_pattern_span_bars < 4:
            raise ValueError("minimum_pattern_span_bars must be at least 4")
        if self.maximum_pattern_span_bars <= self.minimum_pattern_span_bars:
            raise ValueError("maximum pattern span must exceed minimum span")
        if self.minimum_leg_bars < 1:
            raise ValueError("minimum_leg_bars must be positive")
        for name in (
            "minimum_head_prominence_atr",
            "maximum_shoulder_difference_atr",
            "maximum_neckline_slope_atr_per_bar",
            "minimum_time_symmetry",
            "invalidation_buffer_atr",
        ):
            if getattr(self, name) < 0:
                raise ValueError(f"{name} must be non-negative")
        if not 0.0 <= self.minimum_time_symmetry <= 1.0:
            raise ValueError("minimum_time_symmetry must be in [0, 1]")
        if self.minimum_pretrend_points < 2:
            raise ValueError("minimum_pretrend_points must be at least 2")
        if self.maximum_confirmation_bars < 1:
            raise ValueError("maximum_confirmation_bars must be positive")


@dataclass(frozen=True)
class MultipleExtremaConfig:
    """Versioned defaults for Double and Triple Top/Bottom detectors."""

    parameter_version: str = "multiple-extrema-v2.0.0"
    minimum_pretrend_points: int = 4
    minimum_leg_bars: int = 2
    minimum_double_span_bars: int = 6
    minimum_triple_span_bars: int = 12
    maximum_pattern_span_bars: int = 160
    maximum_extrema_deviation_atr: float = 0.50
    minimum_retracement_atr: float = 0.75
    maximum_neckline_slope_atr_per_bar: float = 0.15
    minimum_time_symmetry: float = 0.30
    maximum_confirmation_bars: int = 20
    invalidation_buffer_atr: float = 0.05

    def __post_init__(self) -> None:
        if not self.parameter_version.strip():
            raise ValueError("parameter_version must not be empty")
        if self.minimum_pretrend_points < 2:
            raise ValueError("minimum_pretrend_points must be at least 2")
        if self.minimum_leg_bars < 1:
            raise ValueError("minimum_leg_bars must be positive")
        if self.minimum_double_span_bars < 2:
            raise ValueError("minimum_double_span_bars must be at least 2")
        if self.minimum_triple_span_bars <= self.minimum_double_span_bars:
            raise ValueError("triple span must exceed double span")
        if self.maximum_pattern_span_bars <= self.minimum_triple_span_bars:
            raise ValueError("maximum span must exceed minimum triple span")
        for name in (
            "maximum_extrema_deviation_atr",
            "minimum_retracement_atr",
            "maximum_neckline_slope_atr_per_bar",
            "minimum_time_symmetry",
            "invalidation_buffer_atr",
        ):
            if getattr(self, name) < 0:
                raise ValueError(f"{name} must be non-negative")
        if not 0.0 <= self.minimum_time_symmetry <= 1.0:
            raise ValueError("minimum_time_symmetry must be in [0, 1]")
        if self.maximum_confirmation_bars < 1:
            raise ValueError("maximum_confirmation_bars must be positive")


@dataclass(frozen=True)
class CandlestickConfig:
    """Versioned defaults for V2 closed-candle pattern geometry."""

    parameter_version: str = "candlestick-v2.0.0"
    minimum_range_atr: float = 0.10
    minimum_directional_body_atr: float = 0.20
    strong_body_ratio: float = 0.55
    small_body_ratio: float = 0.35
    doji_body_ratio: float = 0.10
    engulfing_minimum_body_multiple: float = 1.00
    harami_maximum_body_multiple: float = 0.60
    long_shadow_body_multiple: float = 2.00
    opposite_shadow_maximum_range_ratio: float = 0.15
    spinning_shadow_minimum_range_ratio: float = 0.20
    star_minimum_penetration: float = 0.50
    minimum_pretrend_points: int = 4

    def __post_init__(self) -> None:
        if not self.parameter_version.strip():
            raise ValueError("parameter_version must not be empty")
        positive = (
            "minimum_range_atr",
            "minimum_directional_body_atr",
            "engulfing_minimum_body_multiple",
            "harami_maximum_body_multiple",
            "long_shadow_body_multiple",
        )
        for name in positive:
            if getattr(self, name) <= 0:
                raise ValueError(f"{name} must be positive")
        unit_interval = (
            "strong_body_ratio",
            "small_body_ratio",
            "doji_body_ratio",
            "opposite_shadow_maximum_range_ratio",
            "spinning_shadow_minimum_range_ratio",
            "star_minimum_penetration",
        )
        for name in unit_interval:
            if not 0.0 <= getattr(self, name) <= 1.0:
                raise ValueError(f"{name} must be in [0, 1]")
        if self.doji_body_ratio >= self.small_body_ratio:
            raise ValueError("doji body ratio must be below small body ratio")
        if self.minimum_pretrend_points < 2:
            raise ValueError("minimum_pretrend_points must be at least 2")


@dataclass(frozen=True)
class ConsolidationConfig:
    """Versioned defaults for Triangle and Rectangle structures."""

    parameter_version: str = "consolidation-v2.0.0"
    minimum_pretrend_points: int = 4
    minimum_pivots: int = 6
    maximum_pivots: int = 10
    minimum_touches_per_side: int = 3
    minimum_pattern_span_bars: int = 12
    maximum_pattern_span_bars: int = 160
    minimum_leg_bars: int = 2
    flat_slope_atr_per_bar: float = 0.03
    minimum_trending_slope_atr_per_bar: float = 0.02
    maximum_boundary_error_atr: float = 0.50
    minimum_contraction: float = 0.20
    minimum_containment_ratio: float = 0.80
    containment_buffer_atr: float = 0.10
    minimum_rectangle_height_atr: float = 0.75
    maximum_rectangle_height_atr: float = 8.00
    maximum_confirmation_bars: int = 20

    def __post_init__(self) -> None:
        if not self.parameter_version.strip():
            raise ValueError("parameter_version must not be empty")
        if self.minimum_pretrend_points < 2:
            raise ValueError("minimum_pretrend_points must be at least 2")
        if self.minimum_pivots < 6:
            raise ValueError("minimum_pivots must be at least 6")
        if self.maximum_pivots < self.minimum_pivots:
            raise ValueError("maximum_pivots cannot be below minimum_pivots")
        if self.minimum_touches_per_side < 3:
            raise ValueError("minimum_touches_per_side must be at least 3")
        if self.minimum_pattern_span_bars < 4:
            raise ValueError("minimum_pattern_span_bars must be at least 4")
        if self.maximum_pattern_span_bars <= self.minimum_pattern_span_bars:
            raise ValueError("maximum pattern span must exceed minimum span")
        if self.minimum_leg_bars < 1:
            raise ValueError("minimum_leg_bars must be positive")
        for name in (
            "flat_slope_atr_per_bar",
            "minimum_trending_slope_atr_per_bar",
            "maximum_boundary_error_atr",
            "minimum_contraction",
            "minimum_containment_ratio",
            "containment_buffer_atr",
            "minimum_rectangle_height_atr",
            "maximum_rectangle_height_atr",
        ):
            if getattr(self, name) < 0:
                raise ValueError(f"{name} must be non-negative")
        if not 0.0 <= self.minimum_contraction <= 1.0:
            raise ValueError("minimum_contraction must be in [0, 1]")
        if not 0.0 <= self.minimum_containment_ratio <= 1.0:
            raise ValueError("minimum_containment_ratio must be in [0, 1]")
        if self.maximum_rectangle_height_atr <= self.minimum_rectangle_height_atr:
            raise ValueError("maximum rectangle height must exceed minimum height")
        if self.maximum_confirmation_bars < 1:
            raise ValueError("maximum_confirmation_bars must be positive")


@dataclass(frozen=True)
class PoleContinuationConfig:
    parameter_version: str = "pole-continuation-v2.0.0"
    minimum_pretrend_points: int = 4
    minimum_pole_atr: float = 2.00
    minimum_consolidation_pivots: int = 4
    maximum_consolidation_pivots: int = 8
    minimum_consolidation_bars: int = 5
    maximum_consolidation_bars: int = 30
    maximum_consolidation_to_pole: float = 0.50
    maximum_boundary_error_atr: float = 0.50
    maximum_parallel_slope_gap_atr: float = 0.03
    maximum_with_pole_slope_atr: float = 0.02
    minimum_pennant_slope_atr: float = 0.02
    minimum_pennant_contraction: float = 0.25
    minimum_containment_ratio: float = 0.80
    maximum_confirmation_bars: int = 12

    def __post_init__(self) -> None:
        if not self.parameter_version.strip():
            raise ValueError("parameter_version must not be empty")
        if self.minimum_pretrend_points < 2:
            raise ValueError("minimum_pretrend_points must be at least 2")
        if self.minimum_pole_atr <= 0:
            raise ValueError("minimum_pole_atr must be positive")
        if self.minimum_consolidation_pivots < 4:
            raise ValueError("minimum_consolidation_pivots must be at least 4")
        if self.maximum_consolidation_pivots < self.minimum_consolidation_pivots:
            raise ValueError("invalid consolidation pivot range")
        if self.minimum_consolidation_bars < 2:
            raise ValueError("minimum_consolidation_bars must be at least 2")
        if self.maximum_consolidation_bars <= self.minimum_consolidation_bars:
            raise ValueError("invalid consolidation bar range")
        for name in (
            "maximum_consolidation_to_pole",
            "maximum_boundary_error_atr",
            "maximum_parallel_slope_gap_atr",
            "maximum_with_pole_slope_atr",
            "minimum_pennant_slope_atr",
            "minimum_pennant_contraction",
            "minimum_containment_ratio",
        ):
            if getattr(self, name) < 0:
                raise ValueError(f"{name} must be non-negative")
        if self.maximum_confirmation_bars < 1:
            raise ValueError("maximum_confirmation_bars must be positive")


@dataclass(frozen=True)
class CupHandleConfig:
    parameter_version: str = "cup-handle-v2.0.0"
    minimum_pretrend_points: int = 4
    minimum_cup_span_bars: int = 8
    maximum_cup_span_bars: int = 120
    minimum_cup_depth_atr: float = 1.50
    maximum_cup_depth_atr: float = 8.00
    maximum_rim_difference_atr: float = 0.50
    maximum_handle_depth_ratio: float = 0.40
    minimum_time_symmetry: float = 0.30
    maximum_confirmation_bars: int = 20
    invalidation_buffer_atr: float = 0.05

    def __post_init__(self) -> None:
        if not self.parameter_version.strip():
            raise ValueError("parameter_version must not be empty")
        if self.minimum_pretrend_points < 2:
            raise ValueError("minimum_pretrend_points must be at least 2")
        if self.minimum_cup_span_bars < 4:
            raise ValueError("minimum_cup_span_bars must be at least 4")
        if self.maximum_cup_span_bars <= self.minimum_cup_span_bars:
            raise ValueError("invalid cup span range")
        if self.minimum_cup_depth_atr <= 0:
            raise ValueError("minimum_cup_depth_atr must be positive")
        if self.maximum_cup_depth_atr <= self.minimum_cup_depth_atr:
            raise ValueError("invalid cup depth range")
        if self.maximum_rim_difference_atr < 0:
            raise ValueError("maximum_rim_difference_atr must be non-negative")
        if not 0.0 < self.maximum_handle_depth_ratio < 1.0:
            raise ValueError("maximum_handle_depth_ratio must be in (0, 1)")
        if not 0.0 <= self.minimum_time_symmetry <= 1.0:
            raise ValueError("minimum_time_symmetry must be in [0, 1]")
        if self.maximum_confirmation_bars < 1:
            raise ValueError("maximum_confirmation_bars must be positive")
        if self.invalidation_buffer_atr < 0:
            raise ValueError("invalidation_buffer_atr must be non-negative")


@dataclass(frozen=True)
class ComplexShapeConfig:
    parameter_version: str = "complex-shapes-v2.0.0"
    minimum_pretrend_points: int = 4
    minimum_pivots: int = 6
    maximum_pivots: int = 10
    minimum_touches_per_side: int = 3
    minimum_pattern_span_bars: int = 15
    maximum_pattern_span_bars: int = 180
    minimum_leg_bars: int = 2
    minimum_slope_atr_per_bar: float = 0.02
    maximum_boundary_error_atr: float = 0.50
    minimum_contraction: float = 0.25
    minimum_expansion: float = 0.25
    minimum_diamond_expansion: float = 0.20
    minimum_time_symmetry: float = 0.30
    minimum_containment_ratio: float = 0.75
    maximum_confirmation_bars: int = 20

    def __post_init__(self) -> None:
        if not self.parameter_version.strip():
            raise ValueError("parameter_version must not be empty")
        if self.minimum_pretrend_points < 2:
            raise ValueError("minimum_pretrend_points must be at least 2")
        if self.minimum_pivots < 6 or self.maximum_pivots < self.minimum_pivots:
            raise ValueError("invalid pivot range")
        if self.minimum_touches_per_side < 3:
            raise ValueError("minimum_touches_per_side must be at least 3")
        if self.minimum_pattern_span_bars < 4:
            raise ValueError("minimum_pattern_span_bars must be at least 4")
        if self.maximum_pattern_span_bars <= self.minimum_pattern_span_bars:
            raise ValueError("invalid pattern span range")
        if self.minimum_leg_bars < 1:
            raise ValueError("minimum_leg_bars must be positive")
        for name in (
            "minimum_slope_atr_per_bar",
            "maximum_boundary_error_atr",
            "minimum_contraction",
            "minimum_expansion",
            "minimum_diamond_expansion",
            "minimum_time_symmetry",
            "minimum_containment_ratio",
        ):
            value = getattr(self, name)
            if not 0.0 <= value <= 1.0:
                raise ValueError(f"{name} must be in [0, 1]")
        if self.maximum_confirmation_bars < 1:
            raise ValueError("maximum_confirmation_bars must be positive")


@dataclass(frozen=True)
class ChannelConfig:
    parameter_version: str = "channel-v2.0.0"
    minimum_pretrend_points: int = 4
    minimum_pivots: int = 6
    maximum_pivots: int = 12
    minimum_touches_per_side: int = 3
    minimum_pattern_span_bars: int = 15
    maximum_pattern_span_bars: int = 200
    minimum_leg_bars: int = 2
    minimum_slope_atr_per_bar: float = 0.02
    maximum_parallel_slope_gap_atr: float = 0.03
    maximum_boundary_error_atr: float = 0.50
    maximum_width_change_ratio: float = 0.30
    minimum_containment_ratio: float = 0.80
    containment_buffer_atr: float = 0.10
    maximum_event_lookahead_bars: int = 20

    def __post_init__(self) -> None:
        if not self.parameter_version.strip():
            raise ValueError("parameter_version must not be empty")
        if self.minimum_pretrend_points < 2:
            raise ValueError("minimum_pretrend_points must be at least 2")
        if self.minimum_pivots < 6 or self.maximum_pivots < self.minimum_pivots:
            raise ValueError("invalid channel pivot range")
        if self.minimum_touches_per_side < 3:
            raise ValueError("minimum_touches_per_side must be at least 3")
        if self.minimum_pattern_span_bars < 4:
            raise ValueError("minimum_pattern_span_bars must be at least 4")
        if self.maximum_pattern_span_bars <= self.minimum_pattern_span_bars:
            raise ValueError("invalid channel span range")
        if self.minimum_leg_bars < 1:
            raise ValueError("minimum_leg_bars must be positive")
        for name in (
            "minimum_slope_atr_per_bar",
            "maximum_parallel_slope_gap_atr",
            "maximum_boundary_error_atr",
            "maximum_width_change_ratio",
            "minimum_containment_ratio",
            "containment_buffer_atr",
        ):
            value = getattr(self, name)
            if not 0.0 <= value <= 1.0:
                raise ValueError(f"{name} must be in [0, 1]")
        if self.maximum_event_lookahead_bars < 1:
            raise ValueError("maximum_event_lookahead_bars must be positive")
