from __future__ import annotations

import math
import pickle
import re
from pathlib import Path
from typing import Any, Iterable, Mapping, Optional, Sequence

from .analysis import (
    build_confidence_score,
    enrich_snapshot,
    evaluate_snapshot,
    get_canonical_alias_map,
    get_rule_config,
    iter_category_results,
    safe_div,
    to_float,
)

# Docstring tags used in this module:
# PUBLIC API: intended notebook and validation entrypoint.
# INTERNAL HELPER: deterministic stress-testing data shaping or metric math.

DEFAULT_ALL_COUNTRIES_CACHE = Path(__file__).resolve().with_name("all_countries_dic.pkl")
DEFAULT_BASELINE_TARGET_KEY = "broad_fragility_event_next_year"
DEFAULT_BASELINE_TARGET_LABEL = "Broad next-year fragility event"

TESTING_EXTRA_ALIAS_MAP: dict[str, tuple[str, ...]] = {
    "liabilities": ("liabilities", "TotalLiabilitiesNetMinorityInterest", "TotalLiabilities"),
}

NOTEBOOK_FEATURE_METRICS: tuple[Mapping[str, str], ...] = (
    {
        "metric": "next.current_assets / current.current_liabilities",
        "transform": "asinh(value / 2)",
    },
    {
        "metric": "next.working_capital_used / current.current_liabilities",
        "transform": "log1p(max(value, 0))",
    },
    {
        "metric": "next.current_assets / average.current_liabilities",
        "transform": "asinh(value / 2)",
    },
    {
        "metric": "next.working_capital_used / average.current_liabilities",
        "transform": "log1p(max(value, 0) / 2)",
    },
    {
        "metric": "next.working_capital_used / next.current_liabilities",
        "transform": "asinh(value / 2)",
    },
    {
        "metric": "next.current_assets / next.current_liabilities",
        "transform": "asinh(value / 2)",
    },
    {
        "metric": "next.liquid_resources_short_term / current.current_liabilities",
        "transform": "sign(value) * log1p(abs(value))",
    },
)

NOTEBOOK_SCORE_BAND_TARGETS: tuple[Mapping[str, Any], ...] = (
    {
        "target": "RetainedEarnings pct_decrease_ge_5",
        "field": "RetainedEarnings",
        "movement": "pct_decrease",
        "movement_threshold": 0.05,
        "score_band": 90.0,
        "low_score_band": 5.0,
    },
    {
        "target": "BasicAverageShares pct_increase_ge_20",
        "field": "BasicAverageShares",
        "movement": "pct_increase",
        "movement_threshold": 0.20,
        "score_band": 90.0,
        "low_score_band": 10.0,
    },
    {
        "target": "CommonStockEquity pct_decrease_ge_35",
        "field": "CommonStockEquity",
        "movement": "pct_decrease",
        "movement_threshold": 0.35,
        "score_band": 85.0,
        "low_score_band": 20.0,
    },
    {
        "target": "DilutedAverageShares pct_increase_ge_20",
        "field": "DilutedAverageShares",
        "movement": "pct_increase",
        "movement_threshold": 0.20,
        "score_band": 90.0,
        "low_score_band": 20.0,
    },
    {
        "target": "RetainedEarnings pct_decrease_ge_10",
        "field": "RetainedEarnings",
        "movement": "pct_decrease",
        "movement_threshold": 0.10,
        "score_band": 85.0,
        "low_score_band": 10.0,
    },
)


def load_all_countries_cache(path: str | Path = DEFAULT_ALL_COUNTRIES_CACHE) -> dict[str, list[Mapping[str, Any]]]:
    """PUBLIC API. Loads the merged country/company fiscal-year snapshot cache used by M4 notebooks."""
    cache_path = Path(path)
    with cache_path.open("rb") as fp:
        raw = pickle.load(fp)
    if not isinstance(raw, Mapping):
        raise TypeError(f"Expected all_countries cache to contain a mapping, got {type(raw)!r}.")

    normalized: dict[str, list[Mapping[str, Any]]] = {}
    for entity, snapshots in raw.items():
        if not isinstance(snapshots, Sequence) or isinstance(snapshots, (str, bytes)):
            continue
        normalized[str(entity)] = sorted(
            [snapshot for snapshot in snapshots if isinstance(snapshot, Mapping)],
            key=lambda item: (item.get("year") is None, item.get("year")),
        )
    return normalized


def normalize_testing_snapshot(snapshot: Mapping[str, Any]) -> dict[str, Any]:
    """PUBLIC API. Canonicalizes real cached test snapshots without changing production M4 normalization."""
    prepared = dict(snapshot)
    alias_map = {**get_canonical_alias_map(), **TESTING_EXTRA_ALIAS_MAP}
    for canonical_field, aliases in alias_map.items():
        if to_float(prepared.get(canonical_field)) is not None:
            continue
        for alias in aliases:
            value = _first_numeric_alias_value(prepared, str(alias))
            if value is not None:
                prepared[str(canonical_field)] = value
                break

    enriched = enrich_snapshot(prepared)
    if to_float(enriched.get("liabilities")) is None:
        total_assets = to_float(enriched.get("total_assets"))
        equity = to_float(enriched.get("stockholders_equity"))
        if total_assets is not None and equity is not None:
            enriched["liabilities"] = total_assets - equity
    return enriched


def iter_company_year_pairs(
    all_country_snapshots: Mapping[str, Sequence[Mapping[str, Any]]],
    *,
    countries: Optional[Iterable[str]] = None,
    require_consecutive_years: bool = True,
) -> Iterable[dict[str, Any]]:
    """PUBLIC API. Yields current/next company-year pairs for stress-testing backtests."""
    country_filter = {country.strip().lower() for country in countries} if countries is not None else None
    for entity, snapshots in sorted(all_country_snapshots.items()):
        country = str(entity).split(":", 1)[0].lower()
        if country_filter is not None and country not in country_filter:
            continue
        ordered = sorted(
            [dict(snapshot) for snapshot in snapshots if isinstance(snapshot, Mapping)],
            key=lambda item: (item.get("year") is None, item.get("year")),
        )
        for index in range(len(ordered) - 1):
            current = ordered[index]
            next_snapshot = ordered[index + 1]
            current_year = _int_year(current.get("year"))
            next_year = _int_year(next_snapshot.get("year"))
            if current_year is None or next_year is None:
                continue
            if require_consecutive_years and next_year != current_year + 1:
                continue
            yield {
                "entity": str(entity),
                "country": country,
                "year": current_year,
                "next_year": next_year,
                "current": current,
                "next": next_snapshot,
                "history": ordered[:index],
            }


def build_stress_testing_cases(
    all_country_snapshots: Mapping[str, Sequence[Mapping[str, Any]]],
    *,
    countries: Optional[Iterable[str]] = None,
    require_consecutive_years: bool = True,
    max_cases: Optional[int] = None,
) -> list[dict[str, Any]]:
    """PUBLIC API. Scores real company-year pairs through the production M4 risk engine."""
    rule_config = get_rule_config()
    projection_window = int(to_float(rule_config.get("projection_window")) or 6)
    cases: list[dict[str, Any]] = []
    for pair in iter_company_year_pairs(
        all_country_snapshots,
        countries=countries,
        require_consecutive_years=require_consecutive_years,
    ):
        current = normalize_testing_snapshot(pair["current"])
        next_snapshot = normalize_testing_snapshot(pair["next"])
        history = [normalize_testing_snapshot(item) for item in pair["history"]]
        previous = history[-1] if history else None

        evaluation = evaluate_snapshot(
            current,
            prev=previous,
            history=history,
            rule_config=rule_config,
            include_future=False,
        )
        composite = evaluation.get("rule_5_composite", {})
        score = to_float(composite.get("score"))
        confidence = build_confidence_score(
            current,
            evaluation,
            history_depth=min(len(history) + 1, projection_window),
        )

        cases.append(
            {
                "entity": pair["entity"],
                "country": pair["country"],
                "year": pair["year"],
                "next_year": pair["next_year"],
                "score": score,
                "baseline_weighted": score,
                "confidence": confidence,
                "current": current,
                "next": next_snapshot,
                "rule_scores": _rule_scores(evaluation),
                "valid_rule_pattern": _valid_rule_pattern(evaluation),
                "assets_decreased_next_year": _decreased(current.get("assets"), next_snapshot.get("assets")),
                DEFAULT_BASELINE_TARGET_KEY: broad_fragility_event_next_year(current, next_snapshot),
            }
        )
        if max_cases is not None and len(cases) >= max_cases:
            break
    return cases


def build_stress_testing_report(
    all_country_snapshots: Mapping[str, Sequence[Mapping[str, Any]]],
    *,
    countries: Optional[Iterable[str]] = None,
    require_consecutive_years: bool = True,
    confidence_threshold: float = 80.0,
    high_score_threshold: float = 45.0,
    low_score_threshold: float = 5.0,
    baseline_target_key: str = DEFAULT_BASELINE_TARGET_KEY,
    max_cases: Optional[int] = None,
    include_cases: bool = False,
) -> dict[str, Any]:
    """PUBLIC API. Builds the real-data stress-testing report tables used by the notebook."""
    cases = build_stress_testing_cases(
        all_country_snapshots,
        countries=countries,
        require_consecutive_years=require_consecutive_years,
        max_cases=max_cases,
    )
    high_confidence_cases = [
        case
        for case in cases
        if to_float(case.get("confidence")) is not None and to_float(case.get("confidence")) > confidence_threshold
    ]

    baseline_backtest = score_band_confusion(
        high_confidence_cases,
        target_key=baseline_target_key,
        high_score_threshold=high_score_threshold,
        low_score_threshold=low_score_threshold,
    )
    feature_metrics = compute_feature_metric_correlations(cases)
    score_band_targets = compute_score_band_targets(cases)
    report = {
        "metadata": {
            "case_count": len(cases),
            "high_confidence_case_count": len(high_confidence_cases),
            "confidence_threshold": confidence_threshold,
            "high_score_threshold": high_score_threshold,
            "low_score_threshold": low_score_threshold,
            "baseline_target_key": baseline_target_key,
            "baseline_target_label": (
                DEFAULT_BASELINE_TARGET_LABEL
                if baseline_target_key == DEFAULT_BASELINE_TARGET_KEY
                else baseline_target_key
            ),
            "require_consecutive_years": require_consecutive_years,
            "countries": sorted({case["country"] for case in cases}),
        },
        "baseline_backtest": baseline_backtest,
        "feature_metrics": feature_metrics,
        "score_band_targets": score_band_targets,
    }
    if include_cases:
        report["cases"] = cases
        report["high_confidence_cases"] = high_confidence_cases
    return report


def score_band_confusion(
    cases: Sequence[Mapping[str, Any]],
    *,
    target_key: str,
    score_key: str = "score",
    high_score_threshold: float = 80.0,
    low_score_threshold: float = 20.0,
) -> dict[str, Any]:
    """PUBLIC API. Counts decisive high/low score predictions against a boolean target."""
    tp = tn = fp = fn = skipped = 0
    for case in cases:
        score = to_float(case.get(score_key))
        target = case.get(target_key)
        if score is None or target is None:
            skipped += 1
            continue
        if score >= high_score_threshold:
            if bool(target):
                tp += 1
            else:
                fp += 1
        elif score < low_score_threshold:
            if bool(target):
                fn += 1
            else:
                tn += 1
        else:
            skipped += 1
    metrics = metric_values(tp=tp, tn=tn, fp=fp, fn=fn)
    return {
        "tp": tp,
        "tn": tn,
        "fp": fp,
        "fn": fn,
        "skipped": skipped,
        "high_score_threshold": high_score_threshold,
        "low_score_threshold": low_score_threshold,
        **metrics,
    }


def metric_values(*, tp: int, tn: int, fp: int, fn: int) -> dict[str, Any]:
    """PUBLIC API. Computes confusion-derived validation metrics."""
    cases = tp + tn + fp + fn
    precision = tp / (tp + fp) if tp + fp else math.nan
    recall = tp / (tp + fn) if tp + fn else math.nan
    f2_denominator = (
        (4.0 * precision) + recall
        if precision == precision and recall == recall
        else math.nan
    )
    return {
        "accuracy": (tp + tn) / cases if cases else math.nan,
        "precision": precision,
        "recall": recall,
        "f2": (
            5.0 * precision * recall / f2_denominator
            if f2_denominator == f2_denominator and f2_denominator
            else math.nan
        ),
        "specificity": tn / (tn + fp) if tn + fp else math.nan,
        "correct": tp + tn,
        "cases": cases,
    }


def compute_feature_metric_correlations(cases: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """PUBLIC API. Recomputes the notebook's selected next-year feature-level correlation table."""
    rows: list[dict[str, Any]] = []
    for spec in NOTEBOOK_FEATURE_METRICS:
        xs: list[float] = []
        ys: list[float] = []
        for case in cases:
            current = case.get("current") or {}
            next_snapshot = case.get("next") or {}
            target_ratio = safe_div(current.get("current_assets"), current.get("current_liabilities"))
            if target_ratio is None:
                continue
            value = _feature_metric_value(spec["metric"], current, next_snapshot)
            if value is None:
                continue
            transformed_value = _transform_value(value, spec["transform"])
            transformed_target = math.asinh(target_ratio / 2.0)
            if math.isfinite(transformed_value) and math.isfinite(transformed_target):
                xs.append(transformed_value)
                ys.append(transformed_target)
        corr = abs(_pearson(xs, ys)) if len(xs) >= 2 else math.nan
        rows.append(
            {
                "metric": spec["metric"],
                "transform": spec["transform"],
                "abs_corr": corr,
                "observations": len(xs),
                "inside_0_75_to_0_90_band": bool(math.isfinite(corr) and 0.75 <= corr <= 0.90),
            }
        )
    return rows


def compute_score_band_targets(cases: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """PUBLIC API. Recomputes the notebook's score-band movement target table from real snapshots."""
    rows: list[dict[str, Any]] = [
        _baseline_score_band_target_row(cases),
    ]
    for spec in NOTEBOOK_SCORE_BAND_TARGETS:
        target_key = f"_target_{spec['target']}"
        target_cases: list[dict[str, Any]] = []
        for case in cases:
            target = _movement_target(case.get("current") or {}, case.get("next") or {}, spec)
            if target is None:
                continue
            target_cases.append({**case, target_key: target})
        confusion = score_band_confusion(
            target_cases,
            target_key=target_key,
            high_score_threshold=float(spec["score_band"]),
            low_score_threshold=float(spec["low_score_band"]),
        )
        rows.append(
            {
                "target": spec["target"],
                "score_source": "baseline_weighted",
                "score_band": spec["score_band"],
                "low_score_band": spec["low_score_band"],
                **confusion,
            }
        )
    return rows


def _baseline_score_band_target_row(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    target_cases = [case for case in cases if case.get(DEFAULT_BASELINE_TARGET_KEY) is not None]
    confusion = score_band_confusion(
        target_cases,
        target_key=DEFAULT_BASELINE_TARGET_KEY,
        high_score_threshold=45.0,
        low_score_threshold=5.0,
    )
    return {
        "target": DEFAULT_BASELINE_TARGET_LABEL,
        "score_source": "baseline_weighted",
        "score_band": 45.0,
        "low_score_band": 5.0,
        **confusion,
    }


def report_to_frames(report: Mapping[str, Any]) -> dict[str, Any]:
    """PUBLIC API. Converts a stress-testing report dict into pandas DataFrames for notebook display."""
    import pandas as pd

    baseline = pd.DataFrame([report["baseline_backtest"]])
    feature_metrics = pd.DataFrame(report["feature_metrics"])
    score_band_targets = pd.DataFrame(report["score_band_targets"])
    metadata = pd.DataFrame([report["metadata"]])
    return {
        "metadata": metadata,
        "baseline_backtest": baseline,
        "feature_metrics": feature_metrics,
        "score_band_targets": score_band_targets,
    }


def _int_year(value: Any) -> Optional[int]:
    parsed = to_float(value)
    if parsed is None:
        return None
    return int(parsed)


def _snake_case_alias(value: str) -> str:
    candidate = value.strip().replace("-", "_").replace(" ", "_")
    candidate = re.sub(r"(.)([A-Z][a-z]+)", r"\1_\2", candidate)
    candidate = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", candidate)
    candidate = re.sub(r"_+", "_", candidate).strip("_")
    return candidate.lower()


def _alias_variants(value: str) -> tuple[str, ...]:
    return tuple(dict.fromkeys([value, _snake_case_alias(value), value.lower()]))


def _first_numeric_alias_value(snapshot: Mapping[str, Any], alias: str) -> Any:
    for variant in _alias_variants(alias):
        if to_float(snapshot.get(variant)) is not None:
            return snapshot.get(variant)
    return None


def _rule_scores(evaluation: Mapping[str, Any]) -> dict[str, Optional[float]]:
    scores: dict[str, Optional[float]] = {}
    for _, category_result in iter_category_results(evaluation):
        for rule in category_result.get("rules") or []:
            if isinstance(rule, Mapping) and rule.get("rule_id") not in (None, ""):
                scores[str(rule["rule_id"])] = to_float(rule.get("score"))
    return scores


def _valid_rule_pattern(evaluation: Mapping[str, Any]) -> tuple[str, ...]:
    return tuple(sorted(rule_id for rule_id, score in _rule_scores(evaluation).items() if score is not None))


def _decreased(current_value: Any, next_value: Any) -> Optional[bool]:
    current = to_float(current_value)
    next_amount = to_float(next_value)
    if current is None or next_amount is None:
        return None
    return next_amount < current


def broad_fragility_event_next_year(current: Mapping[str, Any], next_snapshot: Mapping[str, Any]) -> Optional[bool]:
    """PUBLIC API. Flags broad next-year financial deterioration used by the stress-testing baseline."""
    target_components = [
        _field_pct_decreased(current, next_snapshot, "assets", 0.05),
        _field_pct_decreased(current, next_snapshot, "common_stock_equity", 0.10),
        _field_pct_decreased(current, next_snapshot, "retained_earnings", 0.10),
        _field_pct_increased(current, next_snapshot, "current_liabilities", 0.10),
        _field_pct_increased(current, next_snapshot, "current_debt", 0.10),
        _ratio_pct_decreased(current, next_snapshot, "current_assets", "current_liabilities", 0.10),
        _ratio_pct_decreased(current, next_snapshot, "liquid_resources_short_term", "current_debt", 0.10),
    ]
    known_components = [component for component in target_components if component is not None]
    if not known_components:
        return None
    return any(known_components)


def _feature_value(snapshot: Mapping[str, Any], field: str) -> Optional[float]:
    for alias in _alias_variants(field):
        value = to_float(snapshot.get(alias))
        if value is not None:
            return value
    return None


def _pct_change_from_values(current_value: Any, next_value: Any) -> Optional[float]:
    current = to_float(current_value)
    next_amount = to_float(next_value)
    if current is None or next_amount is None or current == 0:
        return None
    return (next_amount - current) / abs(current)


def _field_pct_decreased(
    current: Mapping[str, Any],
    next_snapshot: Mapping[str, Any],
    field: str,
    threshold: float,
) -> Optional[bool]:
    change = _pct_change_from_values(_feature_value(current, field), _feature_value(next_snapshot, field))
    if change is None:
        return None
    return change <= -threshold


def _field_pct_increased(
    current: Mapping[str, Any],
    next_snapshot: Mapping[str, Any],
    field: str,
    threshold: float,
) -> Optional[bool]:
    change = _pct_change_from_values(_feature_value(current, field), _feature_value(next_snapshot, field))
    if change is None:
        return None
    return change >= threshold


def _ratio_pct_decreased(
    current: Mapping[str, Any],
    next_snapshot: Mapping[str, Any],
    numerator_field: str,
    denominator_field: str,
    threshold: float,
) -> Optional[bool]:
    current_ratio = safe_div(_feature_value(current, numerator_field), _feature_value(current, denominator_field))
    next_ratio = safe_div(_feature_value(next_snapshot, numerator_field), _feature_value(next_snapshot, denominator_field))
    change = _pct_change_from_values(current_ratio, next_ratio)
    if change is None:
        return None
    return change <= -threshold


def _movement_target(current: Mapping[str, Any], next_snapshot: Mapping[str, Any], spec: Mapping[str, Any]) -> Optional[bool]:
    current_value = _feature_value(current, str(spec["field"]))
    next_value = _feature_value(next_snapshot, str(spec["field"]))
    if current_value is None or next_value is None or current_value == 0:
        return None
    change = (next_value - current_value) / abs(current_value)
    threshold = float(spec["movement_threshold"])
    movement = str(spec["movement"])
    if movement == "pct_decrease":
        return change <= -threshold
    if movement == "pct_increase":
        return change >= threshold
    raise ValueError(f"Unsupported movement target: {movement}")


def _feature_metric_value(metric_name: str, current: Mapping[str, Any], next_snapshot: Mapping[str, Any]) -> Optional[float]:
    if metric_name == "next.current_assets / current.current_liabilities":
        return safe_div(next_snapshot.get("current_assets"), current.get("current_liabilities"))
    if metric_name == "next.working_capital_used / current.current_liabilities":
        return safe_div(next_snapshot.get("working_capital_used"), current.get("current_liabilities"))
    if metric_name == "next.current_assets / average.current_liabilities":
        denominator = _mean_known(current.get("current_liabilities"), next_snapshot.get("current_liabilities"))
        return safe_div(next_snapshot.get("current_assets"), denominator)
    if metric_name == "next.working_capital_used / average.current_liabilities":
        denominator = _mean_known(current.get("current_liabilities"), next_snapshot.get("current_liabilities"))
        return safe_div(next_snapshot.get("working_capital_used"), denominator)
    if metric_name == "next.working_capital_used / next.current_liabilities":
        return safe_div(next_snapshot.get("working_capital_used"), next_snapshot.get("current_liabilities"))
    if metric_name == "next.current_assets / next.current_liabilities":
        return safe_div(next_snapshot.get("current_assets"), next_snapshot.get("current_liabilities"))
    if metric_name == "next.liquid_resources_short_term / current.current_liabilities":
        return safe_div(next_snapshot.get("liquid_resources_short_term"), current.get("current_liabilities"))
    raise ValueError(f"Unsupported feature metric: {metric_name}")


def _mean_known(*values: Any) -> Optional[float]:
    parsed = [to_float(value) for value in values]
    known = [value for value in parsed if value is not None]
    if not known:
        return None
    return sum(known) / len(known)


def _transform_value(value: float, transform: str) -> float:
    if transform == "asinh(value / 2)":
        return math.asinh(value / 2.0)
    if transform == "log1p(max(value, 0))":
        return math.log1p(max(value, 0.0))
    if transform == "log1p(max(value, 0) / 2)":
        return math.log1p(max(value, 0.0) / 2.0)
    if transform == "sign(value) * log1p(abs(value))":
        return math.copysign(math.log1p(abs(value)), value)
    raise ValueError(f"Unsupported transform: {transform}")


def _pearson(xs: Sequence[float], ys: Sequence[float]) -> float:
    if len(xs) != len(ys) or len(xs) < 2:
        return math.nan
    mean_x = sum(xs) / len(xs)
    mean_y = sum(ys) / len(ys)
    centered_x = [value - mean_x for value in xs]
    centered_y = [value - mean_y for value in ys]
    numerator = sum(x * y for x, y in zip(centered_x, centered_y))
    denominator = math.sqrt(sum(x * x for x in centered_x) * sum(y * y for y in centered_y))
    if denominator == 0:
        return math.nan
    return numerator / denominator
