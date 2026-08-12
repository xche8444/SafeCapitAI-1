"""Capture candidates from the canonical V2 as-of signal path."""

from __future__ import annotations

from typing import Any

import pandas as pd

import pipeline.v2 as v2_package
from pipeline.v2 import pattern_signal_candidate as candidate_module
from research.pattern_backtest.config import HorizonSpec
from research.pattern_backtest.signals import _v2_signal


def capture_v2_candidates(
    ticker: str,
    frame: pd.DataFrame,
    decision: pd.Timestamp,
    spec: HorizonSpec,
) -> tuple[tuple[Any, ...], dict, dict]:
    """Run canonical V2 and capture candidates without changing its output.

    The canonical signal function imports the candidate builder during its
    call. In an isolated snapshot worker, both public builder references are
    temporarily wrapped and restored in a `finally` block. Snapshot workers
    must remain process-based and must not call this function concurrently in
    multiple threads inside one process.
    """
    original_module_builder = candidate_module.build_pattern_signal_candidate_v2
    original_package_builder = getattr(v2_package, "build_pattern_signal_candidate_v2", None)
    captured: list[Any] = []

    def recording_builder(*args, **kwargs):
        candidate = original_module_builder(*args, **kwargs)
        captured.append(candidate)
        return candidate

    candidate_module.build_pattern_signal_candidate_v2 = recording_builder
    if original_package_builder is not None:
        v2_package.build_pattern_signal_candidate_v2 = recording_builder
    try:
        analytical, actionable = _v2_signal(ticker, frame, decision, spec)
    finally:
        candidate_module.build_pattern_signal_candidate_v2 = original_module_builder
        if original_package_builder is not None:
            v2_package.build_pattern_signal_candidate_v2 = original_package_builder
    return tuple(captured), analytical, actionable
