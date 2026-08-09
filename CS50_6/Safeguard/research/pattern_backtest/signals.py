"""Rolling as-of V1 and V2 signal generation."""

from __future__ import annotations

from contextlib import redirect_stdout
from datetime import timezone
import io
from pathlib import Path
from typing import Callable

import pandas as pd

from .config import MAX_ACTIVE_AOIS, V2_MAX_RELEVANT_AGE_BARS, HorizonSpec
from .data import execution_return, load_ticker


def run_ticker_signals(
    data_root: str,
    horizon_key: str,
    ticker: str,
    schedule_iso: list[str],
    spec_payload: dict,
) -> list[dict]:
    spec = HorizonSpec(**spec_payload)
    frame = load_ticker(Path(data_root), horizon_key, ticker)
    schedule = [pd.Timestamp(value) for value in schedule_iso]
    rows: list[dict] = []
    if len(frame) < spec.minimum_history_bars + 2:
        return rows
    for decision, next_decision in zip(schedule, schedule[1:]):
        available = frame.loc[frame["time"] <= decision]
        if len(available) < spec.minimum_history_bars:
            continue
        realised = execution_return(frame, decision, next_decision)
        if realised is None:
            continue
        execution_time, execution_price, future_return = realised
        window = available.tail(spec.rolling_window_bars).reset_index(drop=True)
        base = {
            "horizon": horizon_key,
            "ticker": ticker,
            "decision_time": decision.isoformat(),
            "execution_time": execution_time.isoformat(),
            "execution_price": execution_price,
            "future_return": future_return,
            "bars_available": len(available),
        }
        v1 = _v1_signal(ticker, window, spec)
        rows.append({**base, "model": "v1", **v1})
        v2 = _v2_signal(ticker, window, decision, spec)
        rows.append({**base, "model": "v2_analytical", **v2[0]})
        rows.append({**base, "model": "v2_actionable", **v2[1]})
    return rows


def _v1_signal(ticker: str, frame: pd.DataFrame, spec: HorizonSpec) -> dict:
    try:
        from pipeline.aggregator import aggregate_results
        from pipeline.runner import run_all_patterns
        from pipeline.scorer import score_and_filter

        v1 = frame.rename(columns={
            "open": "Open", "high": "High", "low": "Low",
            "close": "Close", "volume": "Volume", "time": "timestamp",
        })
        interval = "1d" if spec.interval == "1d" else "1h"
        with redirect_stdout(io.StringIO()):
            raw = run_all_patterns(ticker, v1)
            scored = score_and_filter(raw, v1, interval=interval)
            result = aggregate_results(scored)
        score = (float(result["score"]) - 50.0) / 50.0
        return {
            "alpha_score": score,
            "direction_score": score,
            "confidence": min(1.0, abs(score)),
            "actionable": score != 0.0,
            "abstain": score == 0.0,
            "pattern_count": len(scored),
            "error": None,
        }
    except Exception as exc:
        return _failed_signal(exc)


def _v2_signal(
    ticker: str,
    frame: pd.DataFrame,
    decision: pd.Timestamp,
    spec: HorizonSpec,
) -> tuple[dict, dict]:
    try:
        from pipeline.v2 import (
            AOIStatus,
            AreaOfInterestEvidence,
            DetectionContext,
            PatternDirection,
            aggregate_candidates_v2,
            build_pattern_signal_candidate_v2,
            detect_areas_of_interest_v2,
            match_pattern_to_aois_v2,
        )
        from pipeline.v2.detectors import (
            InteractionZone,
            detect_all_core_candlesticks_v2,
            detect_ascending_channel_v2,
            detect_ascending_triangle_v2,
            detect_bat_v2,
            detect_butterfly_v2,
            detect_crab_v2,
            detect_cup_and_handle_v2,
            detect_cypher_v2,
            detect_descending_channel_v2,
            detect_descending_triangle_v2,
            detect_diamond_bottom_v2,
            detect_diamond_top_v2,
            detect_double_bottom_v2,
            detect_double_top_v2,
            detect_falling_wedge_v2,
            detect_flag_v2,
            detect_gartley_v2,
            detect_head_and_shoulders_v2,
            detect_inverse_head_and_shoulders_v2,
            detect_megaphone_v2,
            detect_pennant_v2,
            detect_rectangle_v2,
            detect_rejection_candles_v2,
            detect_rising_wedge_v2,
            detect_shark_v2,
            detect_symmetrical_triangle_v2,
            detect_triple_bottom_v2,
            detect_triple_top_v2,
        )

        timestamp = decision.to_pydatetime()
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)
        context = DetectionContext(
            ticker=ticker,
            timeframe=spec.interval,
            as_of_time=timestamp,
            last_closed_candle_time=timestamp,
        )
        aois = detect_areas_of_interest_v2(frame, context)
        usable_aois = sorted(
            (aoi for aoi in aois if aoi.status is not AOIStatus.INVALIDATED),
            key=lambda item: (item.strength, item.created_index),
            reverse=True,
        )[:MAX_ACTIVE_AOIS]
        zones = _interaction_zones(usable_aois, spec.interval, InteractionZone, PatternDirection)
        detectors: tuple[Callable, ...] = (
            detect_all_core_candlesticks_v2,
            detect_head_and_shoulders_v2,
            detect_inverse_head_and_shoulders_v2,
            detect_double_top_v2,
            detect_double_bottom_v2,
            detect_triple_top_v2,
            detect_triple_bottom_v2,
            detect_ascending_triangle_v2,
            detect_descending_triangle_v2,
            detect_symmetrical_triangle_v2,
            detect_rectangle_v2,
            detect_flag_v2,
            detect_pennant_v2,
            detect_cup_and_handle_v2,
            detect_rising_wedge_v2,
            detect_falling_wedge_v2,
            detect_diamond_top_v2,
            detect_diamond_bottom_v2,
            detect_megaphone_v2,
            detect_ascending_channel_v2,
            detect_descending_channel_v2,
            detect_gartley_v2,
            detect_bat_v2,
            detect_butterfly_v2,
            detect_crab_v2,
            detect_cypher_v2,
            detect_shark_v2,
        )
        patterns = []
        detector_errors = 0
        for detector in detectors:
            try:
                patterns.extend(detector(frame, context))
            except Exception:
                detector_errors += 1
        if zones:
            try:
                patterns.extend(detect_rejection_candles_v2(frame, context, zones))
            except Exception:
                detector_errors += 1
        minimum_end = max(0, len(frame) - 1 - V2_MAX_RELEVANT_AGE_BARS)
        patterns = [pattern for pattern in patterns if pattern.end_index >= minimum_end]
        candidates = []
        candidate_errors = 0
        for pattern in patterns:
            try:
                matched = match_pattern_to_aois_v2(pattern, tuple(usable_aois), frame)
                candidate = build_pattern_signal_candidate_v2(
                    pattern, matched, frame, evaluation_index=len(frame) - 1
                )
                candidates.append(candidate)
            except Exception:
                candidate_errors += 1
        result = aggregate_candidates_v2(
            candidates,
            horizon=spec.key,
            as_of_time=timestamp,
            horizon_source_bars=spec.target_bars,
        )
        analytical_alpha = result.direction_score * result.final_confidence
        common = {
            "direction_score": result.direction_score,
            "confidence": result.final_confidence,
            "pattern_count": len(patterns),
            "candidate_count": len(candidates),
            "active_candidate_count": len(result.active_candidate_ids),
            "aoi_count": len(usable_aois),
            "detector_errors": detector_errors,
            "candidate_errors": candidate_errors,
            "error": None,
        }
        analytical = {
            **common,
            "alpha_score": analytical_alpha,
            "actionable": result.actionable,
            "abstain": result.abstain,
        }
        actionable = {
            **common,
            "alpha_score": analytical_alpha if result.actionable else 0.0,
            "actionable": result.actionable,
            "abstain": result.abstain,
        }
        return analytical, actionable
    except Exception as exc:
        failed = _failed_signal(exc)
        return failed, failed.copy()


def _interaction_zones(aois, timeframe, zone_type, direction_type):
    zones = []
    for aoi in aois:
        if aoi.upper_price <= aoi.lower_price:
            continue
        side = "support" if aoi.direction is direction_type.BULLISH else "resistance"
        if aoi.direction is direction_type.NEUTRAL:
            continue
        zones.append(zone_type(
            name=aoi.name,
            lower=aoi.lower_price,
            upper=aoi.upper_price,
            side=side,
            timeframe=timeframe,
            touch_count=aoi.touch_count,
        ))
    return zones


def _failed_signal(exc: Exception) -> dict:
    return {
        "alpha_score": 0.0,
        "direction_score": 0.0,
        "confidence": 0.0,
        "actionable": False,
        "abstain": True,
        "pattern_count": 0,
        "error": f"{type(exc).__name__}: {exc}",
    }
