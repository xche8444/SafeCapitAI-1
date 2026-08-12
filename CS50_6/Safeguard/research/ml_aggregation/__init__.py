"""Point-in-time machine-learning aggregation research contracts."""

from .contracts import (
    AggregationFeatureSchema,
    ModelVariantSpec,
    RollingTrainingSpec,
    TargetSpec,
)
from .feature_builder import PatternAggregationFeatureBuilder
from .candidate_store import CandidateSnapshot, CandidateSnapshotStore
from .capture import capture_v2_candidates
from .dataset_builder import (
    attach_target,
    build_feature_panel,
    label_availability_by_decision,
    write_dataset_bundle,
)
from .model_variants import fixed_model_variants
from .rolling_plan import RollingFit, build_rolling_fits

__all__ = [
    "AggregationFeatureSchema",
    "CandidateSnapshot",
    "CandidateSnapshotStore",
    "ModelVariantSpec",
    "PatternAggregationFeatureBuilder",
    "RollingFit",
    "RollingTrainingSpec",
    "TargetSpec",
    "attach_target",
    "build_feature_panel",
    "capture_v2_candidates",
    "build_rolling_fits",
    "fixed_model_variants",
    "label_availability_by_decision",
    "write_dataset_bundle",
]
