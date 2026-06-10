from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Optional, Sequence

from .config import get_rule_config, get_rule_config_version

# Docstring tags used in this module:
# PUBLIC API: intended package entrypoint for notebooks, services, or tests.
# RULE EVALUATOR: scoring function selected through RULE_EVALUATORS.
# COMPAT WRAPPER: public single-result wrapper around evaluate_snapshot().
# INTERNAL HELPER: normalization, math, aggregation, or orchestration helper.

CORE_M4_FIELDS = (
    "cash",
    "receivables",
    "current_assets",
    "current_liabilities",
    "current_debt",
    "total_debt",
    "current_marketable_securities",
    "inventory",
    "ebit_runrate",
    "interest_expense_runrate",
    "operating_cash_flow_runrate",
    "free_cash_flow_runrate",
    "principal_repayments_runrate",
    "change_in_working_capital_runrate",
    "change_in_receivables_runrate",
    "change_in_payables_runrate",
    "total_assets",
    "stockholders_equity",
    "liquid_resources_short_term",
    "net_debt_funding_runrate",
)

FORECAST_FIELDS = (
    "assets",
    "total_assets",
    "equity",
    "stockholders_equity",
    "cash",
    "current_assets",
    "current_liabilities",
    "current_marketable_securities",
    "receivables",
    "inventory",
    "prepaid_assets",
    "working_capital_used",
    "current_debt",
    "total_debt",
    "net_debt",
    "ebit_runrate",
    "interest_expense_runrate",
    "operating_cash_flow_runrate",
    "free_cash_flow_runrate",
    "principal_repayments_runrate",
    "liquid_resources_short_term",
    "net_debt_funding_runrate",
    "change_in_working_capital_runrate",
    "change_in_receivables_runrate",
    "change_in_payables_runrate",
)

STRESS_DOWN_FIELDS = (
    "assets",
    "cash",
    "current_assets",
    "current_marketable_securities",
    "receivables",
    "inventory",
    "ebit_runrate",
    "operating_cash_flow_runrate",
    "free_cash_flow_runrate",
)

STRESS_UP_FIELDS = (
    "current_liabilities",
    "current_debt",
    "total_debt",
    "interest_expense_runrate",
    "principal_repayments_runrate",
)

DEFAULT_CATEGORY_SPECS = {
    "liquidity": {"label": "Liquidity", "result_key": "rule_1_liquidity"},
    "debt": {"label": "Debt", "result_key": "rule_2_debt"},
    "refinancing": {"label": "Refinancing capability", "result_key": "rule_3_refinancing"},
    "future_looking": {"label": "Future looking trends", "result_key": "rule_4_future_looking"},
}
SAFE_HIGH_RATIO = 999.0

RuleEvaluator = Callable[[Mapping[str, Any], Optional[Mapping[str, Any]], Mapping[str, Any], Mapping[str, Any]], dict[str, Any]]
MetricFn = Callable[[Mapping[str, Any], Optional[Mapping[str, Any]], Mapping[str, Any]], Optional[float]]

METRIC_BUILDERS: dict[str, MetricFn] = {}
SINGLE_METRIC_EVALUATOR_DEFAULTS: dict[str, Mapping[str, Any]] = {
    "liquidity_cash_coverage": {
        "evaluator": "single_metric",
        "metric": "cash_coverage",
        "direction": "higher",
        "thresholds": {"good": 0.35, "bad": 0.10},
        "signals": {"kind": "lt", "threshold": 0.20, "message": "weak cash coverage"},
    },
    "liquidity_liquid_coverage": {
        "evaluator": "single_metric",
        "metric": "liquid_coverage",
        "direction": "higher",
        "thresholds": {"good": 0.80, "bad": 0.35},
        "signals": {
            "kind": "lt",
            "threshold": 0.60,
            "message": "liquid assets barely cover current liabilities",
        },
    },
    "liquidity_current_ratio": {
        "evaluator": "single_metric",
        "metric": "current_ratio",
        "direction": "higher",
        "thresholds": {"good": 1.25, "bad": 0.90},
        "signals": {"kind": "lt", "threshold": 1.0, "message": "current ratio is thin"},
    },
    "liquidity_working_capital_ratio": {
        "evaluator": "single_metric",
        "metric": "working_capital_ratio",
        "direction": "higher",
        "thresholds": {"good": 0.15, "bad": -0.10},
        "signals": {"kind": "lt", "threshold": 0.0, "message": "negative working-capital protection"},
    },
    "liquidity_short_term_funding_dependence": {
        "evaluator": "single_metric",
        "metric": "short_term_funding_dependence",
        "direction": "lower",
        "thresholds": {"good": 0.08, "bad": 0.25},
        "signals": {"kind": "gt", "threshold": 0.15, "message": "high short-term funding dependence"},
    },
    "debt_interest_coverage": {
        "evaluator": "single_metric",
        "metric": "interest_coverage",
        "direction": "higher",
        "thresholds": {"good": 8.0, "bad": 2.0},
        "signals": {"kind": "lt", "threshold": 3.0, "message": "thin interest coverage"},
    },
    "debt_ocf_to_total_debt": {
        "evaluator": "single_metric",
        "metric": "ocf_to_total_debt",
        "direction": "higher",
        "thresholds": {"good": 0.60, "bad": 0.15},
        "signals": {
            "kind": "lt",
            "threshold": 0.25,
            "message": "operating cash flow is light versus debt load",
        },
    },
    "debt_dscr_proxy": {
        "evaluator": "single_metric",
        "metric": "dscr_proxy",
        "direction": "higher",
        "thresholds": {"good": 3.0, "bad": 1.2},
        "signals": {"kind": "lt", "threshold": 1.5, "message": "debt service buffer is weak"},
    },
    "debt_service_burden": {
        "evaluator": "single_metric",
        "metric": "debt_service_burden",
        "direction": "lower",
        "thresholds": {"good": 0.20, "bad": 0.80},
        "signals": {
            "kind": "gt",
            "threshold": 0.60,
            "message": "debt service consumes too much operating cash flow",
        },
    },
    "debt_principal_burden": {
        "evaluator": "single_metric",
        "metric": "principal_burden",
        "direction": "lower",
        "thresholds": {"good": 0.05, "bad": 0.20},
        "signals": {
            "kind": "gt",
            "threshold": 0.15,
            "message": "principal repayments are elevated against debt load",
        },
    },
    "refinancing_current_debt_concentration": {
        "evaluator": "single_metric",
        "metric": "current_debt_concentration",
        "direction": "lower",
        "thresholds": {"good": 0.15, "bad": 0.45},
        "signals": {"kind": "gt", "threshold": 0.30, "message": "high current-debt concentration"},
    },
    "refinancing_cash_to_current_debt": {
        "evaluator": "single_metric",
        "metric": "cash_to_current_debt",
        "direction": "higher",
        "thresholds": {"good": 1.50, "bad": 0.50},
        "signals": {"kind": "lt", "threshold": 1.0, "message": "cash does not fully cover current debt"},
    },
    "refinancing_liquid_to_current_debt": {
        "evaluator": "single_metric",
        "metric": "liquid_to_current_debt",
        "direction": "higher",
        "thresholds": {"good": 2.00, "bad": 0.75},
        "signals": {
            "kind": "lt",
            "threshold": 1.25,
            "message": "liquid assets do not comfortably cover current debt",
        },
    },
    "future_projected_current_ratio": {
        "evaluator": "single_metric",
        "metric": "projected_current_ratio",
        "direction": "higher",
        "thresholds": {"good": 1.15, "bad": 0.90},
        "signals": {"kind": "lt", "threshold": 1.0, "message": "projected current ratio remains tight"},
    },
    "future_projected_cash_to_current_debt": {
        "evaluator": "single_metric",
        "metric": "projected_cash_to_current_debt",
        "direction": "higher",
        "thresholds": {"good": 1.25, "bad": 0.60},
        "signals": {
            "kind": "lt",
            "threshold": 1.0,
            "message": "projected cash coverage of current debt is weak",
        },
    },
    "future_projected_ocf_to_total_debt": {
        "evaluator": "single_metric",
        "metric": "projected_ocf_to_total_debt",
        "direction": "higher",
        "thresholds": {"good": 0.45, "bad": 0.15},
        "signals": {
            "kind": "lt",
            "threshold": 0.25,
            "message": "projected operating cash flow does not de-lever the balance sheet fast enough",
        },
    },
}

DEFAULT_CANONICAL_ALIAS_MAP: dict[str, tuple[str, ...]] = {
    "cash": ("cash", "CashAndCashEquivalents", "CashEquivalents", "CashFinancial", "EndCashPosition"),
    "current_assets": ("current_assets", "CurrentAssets"),
    "current_liabilities": ("current_liabilities", "CurrentLiabilities"),
    "working_capital_used": ("working_capital_used", "WorkingCapital"),
    "inventory": ("inventory", "Inventory"),
    "prepaid_assets": ("prepaid_assets", "PrepaidAssets"),
    "current_debt": ("current_debt", "CurrentDebt", "CurrentDebtAndCapitalLeaseObligation", "CurrentNotesPayable", "short_term_debt"),
    "current_marketable_securities": (
        "current_marketable_securities",
        "AvailableForSaleSecurities",
        "TradingSecurities",
        "HeldToMaturitySecurities",
        "OtherShortTermInvestments",
    ),
    "liquid_resources_short_term": (
        "liquid_resources_short_term",
        "cash_and_short_term_investments",
        "CashCashEquivalentsAndShortTermInvestments",
    ),
    "receivables": ("receivables", "Receivables", "AccountsReceivable", "GrossAccountsReceivable", "OtherReceivables"),
    "payables": ("payables", "AccountsPayable", "PayablesAndAccruedExpenses", "OtherPayable"),
    "total_debt": ("total_debt", "TotalDebt"),
    "long_term_debt": ("long_term_debt", "LongTermDebt", "LongTermDebtAndCapitalLeaseObligation"),
    "net_debt": ("net_debt", "NetDebt"),
    "total_assets": ("total_assets", "assets", "TotalAssets"),
    "stockholders_equity": ("stockholders_equity", "equity", "StockholdersEquity", "CommonStockEquity", "TotalEquityGrossMinorityInterest"),
    "ebit_runrate": ("ebit_runrate", "EBIT", "OperatingIncome"),
    "interest_expense_runrate": ("interest_expense_runrate", "InterestExpense", "InterestExpenseNonOperating"),
    "operating_cash_flow_runrate": (
        "operating_cash_flow_runrate",
        "OperatingCashFlow",
        "CashFlowFromContinuingOperatingActivities",
    ),
    "free_cash_flow_runrate": ("free_cash_flow_runrate", "free_cash_flow", "FreeCashFlow"),
    "principal_repayments_runrate": (
        "principal_repayments_runrate",
        "RepaymentOfDebt",
        "LongTermDebtPayments",
        "ShortTermDebtPayments",
    ),
    "net_debt_funding_runrate": (
        "net_debt_funding_runrate",
        "NetLongTermDebtIssuance",
        "NetIssuancePaymentsOfDebt",
        "NetShortTermDebtIssuance",
    ),
    "change_in_working_capital_runrate": ("change_in_working_capital_runrate", "ChangeInWorkingCapital"),
    "change_in_receivables_runrate": (
        "change_in_receivables_runrate",
        "ChangeInReceivables",
        "ChangesInAccountReceivables",
    ),
    "change_in_payables_runrate": (
        "change_in_payables_runrate",
        "ChangeInPayable",
        "ChangeInPayablesAndAccruedExpense",
        "ChangeInAccountPayable",
    ),
}


@lru_cache(maxsize=1)
def get_canonical_alias_map() -> dict[str, tuple[str, ...]]:
    """INTERNAL HELPER. Canonical field alias map used by enrich_snapshot() before any rule or payload work."""
    mapping = dict(DEFAULT_CANONICAL_ALIAS_MAP)
    mapping_notes_path = Path(__file__).resolve().parent / "complete_rule_mapping_notes.json"
    try:
        raw = json.loads(mapping_notes_path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        raw = {}

    alias_map = raw.get("canonical_alias_map", {}) if isinstance(raw, Mapping) else {}
    if isinstance(alias_map, Mapping):
        for canonical_field, aliases in alias_map.items():
            if not isinstance(aliases, Sequence) or isinstance(aliases, (str, bytes)):
                continue
            merged_aliases = [str(canonical_field)]
            merged_aliases.extend(str(alias) for alias in aliases if isinstance(alias, str) and not alias.startswith("derived:"))
            if canonical_field == "current_debt":
                merged_aliases.append("short_term_debt")
            if canonical_field == "total_assets":
                merged_aliases.append("assets")
            if canonical_field == "stockholders_equity":
                merged_aliases.append("equity")
            if canonical_field == "liquid_resources_short_term":
                merged_aliases.append("cash_and_short_term_investments")
            if canonical_field == "free_cash_flow_runrate":
                merged_aliases.append("free_cash_flow")
            deduped = tuple(dict.fromkeys(merged_aliases))
            mapping[str(canonical_field)] = deduped

    return mapping



def to_float(value: Any) -> Optional[float]:
    """INTERNAL HELPER. Safe numeric coercion used throughout rule evaluators and payload builders."""
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        candidate = value.strip().replace(",", "")
        if not candidate:
            return None
        try:
            return float(candidate)
        except ValueError:
            return None
    return None



def num_or(value: Any, default: float) -> float:
    """INTERNAL HELPER. Returns a numeric config value while preserving explicit zeroes."""
    parsed = to_float(value)
    return default if parsed is None else parsed



def first_known(values: Iterable[Any]) -> Any:
    """INTERNAL HELPER. Returns the first non-null candidate for rule evaluators and snapshot normalization."""
    for value in values:
        if to_float(value) is not None:
            return value
    return None



def round_optional(value: Optional[float], digits: int = 4) -> Optional[float]:
    """INTERNAL HELPER. Rounds numeric outputs for rule metrics and public payloads."""
    if value is None:
        return None
    return round(float(value), digits)



def sum_known(values: Sequence[Any], *, min_count: int = 1) -> Optional[float]:
    """INTERNAL HELPER. Sums available numeric inputs for derived fields inside rules and normalization."""
    numbers = [to_float(value) for value in values]
    known = [value for value in numbers if value is not None]
    if len(known) < min_count:
        return None
    return float(sum(known))



def positive_part(value: Any) -> Optional[float]:
    """INTERNAL HELPER. Extracts positive-only amounts for ratio and burden calculations."""
    amount = to_float(value)
    if amount is None:
        return None
    return amount if amount > 0 else 0.0



def negative_part_abs(value: Any) -> Optional[float]:
    """INTERNAL HELPER. Converts negative movements into absolute drain values for liquidity rules."""
    amount = to_float(value)
    if amount is None:
        return None
    return abs(amount) if amount < 0 else 0.0



def safe_div(num: Any, den: Any) -> Optional[float]:
    """INTERNAL HELPER. Null-safe division used across rule scoring and derived metrics."""
    numerator = to_float(num)
    denominator = to_float(den)
    if numerator is None or denominator in (None, 0):
        return None
    return numerator / denominator



def pct_change(curr: Any, prev: Any) -> Optional[float]:
    """INTERNAL HELPER. Percentage-change helper used by trend-sensitive rules and comparative outputs."""
    current = to_float(curr)
    previous = to_float(prev)
    if current is None or previous in (None, 0):
        return None
    return (current - previous) / abs(previous)



def weighted_mean(values: Sequence[Optional[float]], weights: Sequence[float]) -> Optional[float]:
    """INTERNAL HELPER. Weighted scoring helper used by rule and composite score builders."""
    weighted_pairs = [
        (float(value), float(weight))
        for value, weight in zip(values, weights)
        if value is not None and weight is not None
    ]
    if not weighted_pairs:
        return None
    total_weight = sum(weight for _, weight in weighted_pairs)
    if total_weight == 0:
        return None
    return sum(value * weight for value, weight in weighted_pairs) / total_weight



def risk_higher_better(value: Any, good: float, bad: float) -> Optional[float]:
    """INTERNAL HELPER. Converts a higher-is-better metric into a 0-100 risk score."""
    amount = to_float(value)
    if amount is None:
        return None
    if amount >= good:
        return 0.0
    if amount <= bad:
        return 100.0
    return 100.0 * (good - amount) / (good - bad)



def risk_lower_better(value: Any, good: float, bad: float) -> Optional[float]:
    """INTERNAL HELPER. Converts a lower-is-better metric into a 0-100 risk score."""
    amount = to_float(value)
    if amount is None:
        return None
    if amount <= good:
        return 0.0
    if amount >= bad:
        return 100.0
    return 100.0 * (amount - good) / (bad - good)



def ensure_positive(value: Any) -> Optional[float]:
    """INTERNAL HELPER. Normalizes debt-style fields to positive magnitudes for public payloads."""
    amount = to_float(value)
    if amount is None:
        return None
    return abs(amount)



def first_present(mapping: Mapping[str, Any], *keys: str) -> Any:
    """INTERNAL HELPER. Picks the first populated mapping key during snapshot normalization."""
    return first_known(mapping.get(key) for key in keys)



def enrich_snapshot(snapshot: Optional[Mapping[str, Any]]) -> dict[str, Any]:
    """INTERNAL HELPER. Canonicalizes raw company-year inputs before evaluation, projections, or artifact building."""
    if snapshot is None:
        return {}

    enriched = dict(snapshot)
    for canonical_field, aliases in get_canonical_alias_map().items():
        if to_float(enriched.get(canonical_field)) is not None:
            continue
        value = first_present(enriched, *aliases)
        if value is not None:
            enriched[canonical_field] = value

    if to_float(enriched.get("inventory")) is None:
        enriched["inventory"] = sum_known(
            [
                enriched.get("RawMaterials"),
                enriched.get("WorkInProcess"),
                enriched.get("FinishedGoods"),
                enriched.get("OtherInventories"),
            ],
            min_count=1,
        )

    if to_float(enriched.get("current_marketable_securities")) is None:
        enriched["current_marketable_securities"] = first_present(
            enriched,
            "current_marketable_securities",
            "AvailableForSaleSecurities",
            "TradingSecurities",
            "HeldToMaturitySecurities",
            "OtherShortTermInvestments",
        )

    if to_float(enriched.get("current_debt")) is None:
        enriched["current_debt"] = first_present(enriched, "current_debt", "short_term_debt")

    if to_float(enriched.get("total_assets")) is None:
        enriched["total_assets"] = first_present(enriched, "total_assets", "assets")
    if to_float(enriched.get("assets")) is None:
        enriched["assets"] = enriched.get("total_assets")

    if to_float(enriched.get("stockholders_equity")) is None:
        enriched["stockholders_equity"] = first_present(enriched, "stockholders_equity", "equity")
    if to_float(enriched.get("equity")) is None:
        enriched["equity"] = enriched.get("stockholders_equity")

    if to_float(enriched.get("total_debt")) is None:
        enriched["total_debt"] = sum_known([enriched.get("current_debt"), enriched.get("long_term_debt")], min_count=1)

    if to_float(enriched.get("long_term_debt")) is None:
        total_debt = to_float(enriched.get("total_debt"))
        current_debt = to_float(enriched.get("current_debt"))
        if total_debt is not None and current_debt is not None:
            enriched["long_term_debt"] = total_debt - current_debt

    if to_float(enriched.get("working_capital_used")) is None:
        current_assets = to_float(enriched.get("current_assets"))
        current_liabilities = to_float(enriched.get("current_liabilities"))
        if current_assets is not None and current_liabilities is not None:
            enriched["working_capital_used"] = current_assets - current_liabilities

    if to_float(enriched.get("liquid_resources_short_term")) is None:
        enriched["liquid_resources_short_term"] = sum_known(
            [enriched.get("cash"), enriched.get("current_marketable_securities")],
            min_count=1,
        )

    if to_float(enriched.get("net_debt")) is None:
        total_debt = to_float(enriched.get("total_debt"))
        liquid_resources = to_float(enriched.get("liquid_resources_short_term"))
        if total_debt is not None:
            enriched["net_debt"] = total_debt - (liquid_resources or 0.0)

    return enriched



def linear_project(values: Sequence[Any], steps_ahead: int = 1) -> Optional[float]:
    """INTERNAL HELPER. Simple linear projection used by future-looking stress workflows."""
    clean_values = [value for value in (to_float(item) for item in values) if value is not None]
    if not clean_values:
        return None
    if len(clean_values) == 1:
        return clean_values[0]
    xs = list(range(len(clean_values)))
    mean_x = sum(xs) / len(xs)
    mean_y = sum(clean_values) / len(clean_values)
    denominator = sum((x - mean_x) ** 2 for x in xs)
    if denominator == 0:  # pragma: no cover - len(clean_values) > 1 makes range variance positive.
        return clean_values[-1]
    slope = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, clean_values)) / denominator
    intercept = mean_y - slope * mean_x
    return intercept + slope * (len(clean_values) - 1 + steps_ahead)



def fragility_label(score: Any) -> str:
    """PUBLIC API. Maps numeric fragility scores to display labels used by analysis summaries."""
    value = to_float(score)
    if value is None:
        return "unknown"
    if value < 25:
        return "low"
    if value < 50:
        return "guarded"
    if value < 70:
        return "elevated"
    return "high"



def risk_level(score: Any) -> str:
    """PUBLIC API. Maps fragility scores to risk-level buckets used in insight rows and adapters."""
    value = to_float(score)
    if value is None:
        return "unknown"
    if value >= 80:
        return "high"
    if value >= 60:
        return "elevated"
    if value >= 40:
        return "watch"
    return "stable"



def risk_state(score: Any) -> str:
    """PUBLIC API. Maps fragility scores to the main state labels used in insight rows and dashboards."""
    value = to_float(score)
    if value is None:
        return "Unknown"
    if value >= 80:
        return "Fragile"
    if value >= 60:
        return "Under Pressure"
    return "Resilient"



def confidence_level(score: Any) -> str:
    """PUBLIC API. Maps confidence scores to display labels used in insight rows and explanations."""
    value = to_float(score)
    if value is None:
        return "Low"
    if value >= 85:
        return "High"
    if value >= 70:
        return "Solid"
    if value >= 50:
        return "Moderate"
    return "Low"



def classify_asset_bucket(assets: Any) -> str:
    """PUBLIC API. Buckets asset size for comparative and dashboard-facing outputs."""
    value = to_float(assets)
    if value is None:
        return "All Sizes"
    if value < 75:
        return "Under $75B"
    if value <= 150:
        return "$75B-$150B"
    return "Over $150B"



def default_category_result_key(category: str) -> str:
    """INTERNAL HELPER. Generates a fallback outward-facing result key for dynamic categories."""
    return f"category_{category}"



def normalize_category_spec(category: str, raw_spec: Mapping[str, Any]) -> dict[str, str]:
    """INTERNAL HELPER. Normalizes one category label/result-key spec."""
    default_spec = DEFAULT_CATEGORY_SPECS.get(category, {})
    return {
        "label": str(raw_spec.get("label") or default_spec.get("label") or category.replace("_", " ").title()),
        "result_key": str(raw_spec.get("result_key") or default_spec.get("result_key") or default_category_result_key(category)),
    }



def get_category_specs(config: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    """INTERNAL HELPER. Returns category metadata from config or the default outward contract."""
    raw = config.get("categories")
    if isinstance(raw, Mapping):
        return {
            str(category): normalize_category_spec(str(category), spec)
            for category, spec in raw.items()
            if isinstance(spec, Mapping)
        }

    category_labels = config.get("category_labels", {})
    specs: dict[str, Mapping[str, Any]] = {}
    for category, default_spec in DEFAULT_CATEGORY_SPECS.items():
        label_override = category_labels.get(category) if isinstance(category_labels, Mapping) else None
        raw_spec = dict(default_spec)
        if label_override is not None:
            raw_spec["label"] = label_override
        specs[category] = normalize_category_spec(category, raw_spec)
    return specs



def category_result_key(category: str, config: Mapping[str, Any]) -> str:
    """INTERNAL HELPER. Resolves category names to outward-facing result keys."""
    return str(get_category_specs(config).get(category, normalize_category_spec(category, {})).get("result_key"))



def category_label(category: str, config: Mapping[str, Any]) -> str:
    """INTERNAL HELPER. Resolves category names to display labels."""
    return str(get_category_specs(config).get(category, normalize_category_spec(category, {})).get("label"))



def dedupe_preserve_order(values: Sequence[str]) -> list[str]:
    """INTERNAL HELPER. Deduplicates ordered signal and invalid-rule lists for payload assembly."""
    seen: set[str] = set()
    ordered: list[str] = []
    for value in values:
        if value in seen:
            continue
        seen.add(value)
        ordered.append(value)
    return ordered



def merge_mapping(base: Mapping[str, Any], override: Mapping[str, Any]) -> dict[str, Any]:
    """INTERNAL HELPER. Deep-merges nested rule config fragments inside analysis.py."""
    merged: dict[str, Any] = {
        key: merge_mapping(value, {}) if isinstance(value, Mapping) else value
        for key, value in base.items()
    }
    for key, value in override.items():
        if isinstance(value, Mapping) and isinstance(merged.get(key), Mapping):
            merged[key] = merge_mapping(merged[key], value)
        else:
            merged[key] = value
    return merged



def is_rule_enabled(rule_cfg: Mapping[str, Any]) -> bool:
    """INTERNAL HELPER. Returns whether a configured rule is active."""
    raw_enabled = rule_cfg.get("enabled", True)
    if isinstance(raw_enabled, str):
        return raw_enabled.strip().lower() not in {"", "0", "false", "no", "off"}
    return bool(raw_enabled)



def list_required_inputs(rule_cfg: Mapping[str, Any]) -> list[str]:
    """INTERNAL HELPER. Reads current-period required inputs from a rule config entry."""
    return [str(field) for field in rule_cfg.get("required_inputs", [])]



def list_required_previous_inputs(rule_cfg: Mapping[str, Any]) -> list[str]:
    """INTERNAL HELPER. Reads previous-period required inputs from a rule config entry."""
    return [str(field) for field in rule_cfg.get("required_previous_inputs", [])]



def build_missing_inputs(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    *,
    required_inputs: Sequence[str],
    required_previous_inputs: Sequence[str] = (),
) -> list[str]:
    """INTERNAL HELPER. Computes missing inputs before evaluate_named_rule() runs a rule."""
    missing = [field for field in required_inputs if snapshot.get(field) is None]
    for field in required_previous_inputs:
        if prev is None or prev.get(field) is None:
            missing.append(f"prev.{field}")
    return sorted(missing)



def resolve_evaluator_name(rule_id: str, rule_cfg: Mapping[str, Any]) -> str:
    """INTERNAL HELPER. Resolves dispatch name independently from the outward rule id."""
    return str(rule_cfg.get("evaluator") or rule_cfg.get("definition") or rule_id)



def resolve_rule_definition(rule_id: str, rule_cfg: Mapping[str, Any]) -> Mapping[str, Any]:
    """INTERNAL HELPER. Applies legacy evaluator defaults before rule execution."""
    evaluator_name = resolve_evaluator_name(rule_id, rule_cfg)
    defaults = SINGLE_METRIC_EVALUATOR_DEFAULTS.get(evaluator_name)
    if defaults is None:
        return rule_cfg
    return merge_mapping(defaults, rule_cfg)



def ratio_higher_better(num: Any, den: Any) -> Optional[float]:
    """INTERNAL HELPER. Ratio helper for higher-is-better metrics inside rule evaluators."""
    numerator = to_float(num)
    denominator = to_float(den)
    if numerator is None or denominator is None:
        return None
    if denominator == 0:
        return SAFE_HIGH_RATIO if numerator >= 0 else None
    return numerator / denominator



def ratio_lower_better(num: Any, den: Any) -> Optional[float]:
    """INTERNAL HELPER. Ratio helper for lower-is-better metrics inside rule evaluators."""
    numerator = to_float(num)
    denominator = to_float(den)
    if numerator is None or denominator is None:
        return None
    if denominator == 0:
        return 0.0 if numerator == 0 else None
    return numerator / denominator



def current_debt_concentration_ratio(current_debt: Any, total_debt: Any) -> Optional[float]:
    """INTERNAL HELPER. Specialized ratio helper used by refinancing calculations."""
    current = to_float(current_debt)
    total = to_float(total_debt)
    if current is None or total is None:
        return None
    if total == 0:
        return 0.0 if current == 0 else None
    return current / total



def compute_dscr_proxy(snapshot: Mapping[str, Any]) -> Optional[float]:
    """INTERNAL HELPER. Builds the DSCR-style proxy used by debt-service rules."""
    operating_cash_flow = to_float(snapshot.get("operating_cash_flow_runrate"))
    interest_expense = to_float(snapshot.get("interest_expense_runrate"))
    principal_repayments = to_float(snapshot.get("principal_repayments_runrate"))
    if operating_cash_flow is None:
        return None
    debt_service = (interest_expense or 0.0) + (principal_repayments or 0.0)
    if debt_service == 0:
        return SAFE_HIGH_RATIO if operating_cash_flow >= 0 else None
    return operating_cash_flow / debt_service



def compute_debt_service_burden(snapshot: Mapping[str, Any]) -> Optional[float]:
    """INTERNAL HELPER. Builds the debt-service burden metric used by debt rules."""
    operating_cash_flow = to_float(snapshot.get("operating_cash_flow_runrate"))
    interest_expense = to_float(snapshot.get("interest_expense_runrate"))
    principal_repayments = to_float(snapshot.get("principal_repayments_runrate"))
    if operating_cash_flow is None:
        return None
    debt_service = (interest_expense or 0.0) + (principal_repayments or 0.0)
    if operating_cash_flow == 0:
        return 0.0 if debt_service == 0 else None
    return debt_service / operating_cash_flow



def register_metric(name: str) -> Callable[[MetricFn], MetricFn]:
    """INTERNAL HELPER. Registers a reusable scalar metric for single-metric rules."""
    def decorator(fn: MetricFn) -> MetricFn:
        METRIC_BUILDERS[name] = fn
        return fn

    return decorator



def get_metric(
    name: str,
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    context: Mapping[str, Any],
) -> Optional[float]:
    """INTERNAL HELPER. Computes and memoizes registered scalar metrics per evaluation."""
    metric_builder = METRIC_BUILDERS.get(name)
    if metric_builder is None:
        return None
    if not isinstance(context, dict):
        return metric_builder(snapshot, prev, context)

    cache = context.setdefault("_metric_cache", {})
    if not isinstance(cache, dict):
        cache = {}
        context["_metric_cache"] = cache
    if name not in cache:
        cache[name] = metric_builder(snapshot, prev, context)
    return cache[name]



@register_metric("cash_coverage")
def metric_cash_coverage(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    context: Mapping[str, Any],
) -> Optional[float]:
    del prev, context
    return ratio_higher_better(snapshot.get("cash"), snapshot.get("current_liabilities"))



@register_metric("liquid_coverage")
def metric_liquid_coverage(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    context: Mapping[str, Any],
) -> Optional[float]:
    del prev, context
    receivables = to_float(snapshot.get("receivables"))
    liquid_assets = sum_known(
        [
            snapshot.get("cash"),
            snapshot.get("current_marketable_securities"),
            receivables * 0.75 if receivables is not None else None,
        ],
        min_count=1,
    )
    return ratio_higher_better(liquid_assets, snapshot.get("current_liabilities"))



@register_metric("current_ratio")
def metric_current_ratio(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    context: Mapping[str, Any],
) -> Optional[float]:
    del prev, context
    return ratio_higher_better(snapshot.get("current_assets"), snapshot.get("current_liabilities"))



@register_metric("working_capital_ratio")
def metric_working_capital_ratio(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    context: Mapping[str, Any],
) -> Optional[float]:
    del prev, context
    return safe_div(snapshot.get("working_capital_used"), snapshot.get("current_liabilities"))



@register_metric("short_term_funding_dependence")
def metric_short_term_funding_dependence(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    context: Mapping[str, Any],
) -> Optional[float]:
    del prev, context
    return ratio_lower_better(snapshot.get("current_debt"), snapshot.get("current_liabilities"))



@register_metric("interest_coverage")
def metric_interest_coverage(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    context: Mapping[str, Any],
) -> Optional[float]:
    del prev, context
    return ratio_higher_better(snapshot.get("ebit_runrate"), snapshot.get("interest_expense_runrate"))



@register_metric("ocf_to_total_debt")
def metric_ocf_to_total_debt(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    context: Mapping[str, Any],
) -> Optional[float]:
    del prev, context
    return ratio_higher_better(snapshot.get("operating_cash_flow_runrate"), snapshot.get("total_debt"))



@register_metric("dscr_proxy")
def metric_dscr_proxy(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    context: Mapping[str, Any],
) -> Optional[float]:
    del prev, context
    return compute_dscr_proxy(snapshot)



@register_metric("debt_service_burden")
def metric_debt_service_burden(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    context: Mapping[str, Any],
) -> Optional[float]:
    del prev, context
    return compute_debt_service_burden(snapshot)



@register_metric("principal_burden")
def metric_principal_burden(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    context: Mapping[str, Any],
) -> Optional[float]:
    del prev, context
    return ratio_lower_better(snapshot.get("principal_repayments_runrate"), snapshot.get("total_debt"))



@register_metric("current_debt_concentration")
def metric_current_debt_concentration(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    context: Mapping[str, Any],
) -> Optional[float]:
    del prev, context
    return current_debt_concentration_ratio(snapshot.get("current_debt"), snapshot.get("total_debt"))



@register_metric("cash_to_current_debt")
def metric_cash_to_current_debt(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    context: Mapping[str, Any],
) -> Optional[float]:
    del prev, context
    return ratio_higher_better(snapshot.get("cash"), snapshot.get("current_debt"))



@register_metric("liquid_to_current_debt")
def metric_liquid_to_current_debt(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    context: Mapping[str, Any],
) -> Optional[float]:
    del prev, context
    liquid_assets = sum_known([snapshot.get("cash"), snapshot.get("current_marketable_securities")], min_count=1)
    return ratio_higher_better(liquid_assets, snapshot.get("current_debt"))



@register_metric("projected_current_ratio")
def metric_projected_current_ratio(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    context: Mapping[str, Any],
) -> Optional[float]:
    del snapshot, prev
    projected = context.get("projected_snapshot") or {}
    return ratio_higher_better(projected.get("current_assets"), projected.get("current_liabilities"))



@register_metric("projected_cash_to_current_debt")
def metric_projected_cash_to_current_debt(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    context: Mapping[str, Any],
) -> Optional[float]:
    del snapshot, prev
    projected = context.get("projected_snapshot") or {}
    return ratio_higher_better(projected.get("cash"), projected.get("current_debt"))



@register_metric("projected_ocf_to_total_debt")
def metric_projected_ocf_to_total_debt(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    context: Mapping[str, Any],
) -> Optional[float]:
    del snapshot, prev
    projected = context.get("projected_snapshot") or {}
    return ratio_higher_better(projected.get("operating_cash_flow_runrate"), projected.get("total_debt"))



def build_rule_output(
    *,
    rule_id: str,
    rule_cfg: Mapping[str, Any],
    score: Optional[float],
    metrics: Mapping[str, Any],
    signals: Sequence[str],
    missing_inputs: Sequence[str],
) -> dict[str, Any]:
    """INTERNAL HELPER. Normalizes one rule result for evaluate_named_rule() and category assembly."""
    weight = num_or(rule_cfg.get("weight"), 0.0)
    status = "valid" if not missing_inputs and score is not None else "missing_inputs" if missing_inputs else "unscored"
    return {
        "rule_id": rule_id,
        "label": str(rule_cfg.get("label", rule_id)),
        "category": str(rule_cfg.get("category", "")),
        "weight": weight,
        "required_inputs": list_required_inputs(rule_cfg),
        "required_previous_inputs": list_required_previous_inputs(rule_cfg),
        "missing_inputs": list(missing_inputs),
        "status": status,
        "valid": status == "valid",
        "score": round_optional(score, 2),
        "risk_label": fragility_label(score),
        "metrics": dict(metrics),
        "signals": dedupe_preserve_order([signal for signal in signals if signal]),
    }



def merge_rule_metrics(rule_results: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """INTERNAL HELPER. Aggregates rule metrics into a merged category-level metrics block."""
    merged: dict[str, Any] = {}
    for rule in rule_results:
        for key, value in (rule.get("metrics") or {}).items():
            if key not in merged:
                merged[key] = value
    return merged



def build_category_result(category: str, rule_results: Sequence[Mapping[str, Any]], config: Mapping[str, Any]) -> dict[str, Any]:
    """INTERNAL HELPER. Builds one category result block used by evaluate_snapshot()."""
    valid_rules = [rule for rule in rule_results if rule.get("valid")]
    score = weighted_mean(
        [to_float(rule.get("score")) for rule in valid_rules],
        [num_or(rule.get("weight"), 0.0) for rule in valid_rules],
    )
    total_weight = sum(num_or(rule.get("weight"), 0.0) for rule in rule_results)
    valid_weight = sum(num_or(rule.get("weight"), 0.0) for rule in valid_rules)
    coverage_score: Optional[float]
    if not rule_results:
        coverage_score = None
    else:
        coverage_score = 100.0 if total_weight == 0 else (valid_weight * 100.0 / total_weight)
    signals: list[str] = []
    missing_inputs: list[str] = []
    required_inputs: list[str] = []
    for rule in rule_results:
        signals.extend(rule.get("signals") or [])
        missing_inputs.extend(rule.get("missing_inputs") or [])
        required_inputs.extend(rule.get("required_inputs") or [])
        required_inputs.extend(f"prev.{field}" for field in rule.get("required_previous_inputs") or [])
    return {
        "category": category,
        "category_label": category_label(category, config),
        "score": round_optional(score, 2),
        "label": fragility_label(score),
        "coverage_score": round_optional(coverage_score, 2),
        "valid_rule_count": len(valid_rules),
        "total_rule_count": len(rule_results),
        "required_inputs": dedupe_preserve_order(required_inputs),
        "missing_inputs": dedupe_preserve_order(missing_inputs),
        "signals": dedupe_preserve_order(signals)[:6],
        "metrics": merge_rule_metrics(rule_results),
        "rules": list(rule_results),
    }



def build_composite_from_rules(
    rule_results: Sequence[Mapping[str, Any]],
    category_results: Mapping[str, Mapping[str, Any]],
    config: Mapping[str, Any],
) -> dict[str, Any]:
    """INTERNAL HELPER. Builds the composite result from category and rule outputs."""
    valid_rules = [rule for rule in rule_results if rule.get("valid")]
    score = weighted_mean(
        [to_float(rule.get("score")) for rule in valid_rules],
        [num_or(rule.get("weight"), 0.0) for rule in valid_rules],
    )
    total_weight = sum(num_or(rule.get("weight"), 0.0) for rule in rule_results)
    valid_weight = sum(num_or(rule.get("weight"), 0.0) for rule in valid_rules)
    coverage_score = 100.0 if total_weight == 0 else (valid_weight * 100.0 / total_weight)
    sorted_signals: list[tuple[float, str]] = []
    for rule in valid_rules:
        score_value = num_or(rule.get("score"), 0.0)
        for signal in rule.get("signals") or []:
            sorted_signals.append((score_value, signal))
    sorted_signals.sort(key=lambda item: item[0], reverse=True)
    signal_limit = int(num_or(config.get("composite_rule", {}).get("signal_limit"), 6.0))
    composite_signals = dedupe_preserve_order([signal for _, signal in sorted_signals])[:signal_limit]
    return {
        "score": round_optional(score, 2),
        "label": fragility_label(score),
        "coverage_score": round_optional(coverage_score, 2),
        "valid_rule_count": len(valid_rules),
        "total_rule_count": len(rule_results),
        "signals": composite_signals,
        "valid_rule_ids": [str(rule.get("rule_id")) for rule in valid_rules],
        "invalid_rule_ids": [str(rule.get("rule_id")) for rule in rule_results if not rule.get("valid")],
        "weights": {str(rule.get("rule_id")): num_or(rule.get("weight"), 0.0) for rule in rule_results},
        "category_scores": {category: result.get("score") for category, result in category_results.items()},
    }



def evaluate_single_metric_rule(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    rule_cfg: Mapping[str, Any],
    context: Mapping[str, Any],
) -> dict[str, Any]:
    """RULE EVALUATOR. Generic evaluator for config-defined scalar metrics."""
    metric_name = str(rule_cfg.get("metric", ""))
    if not metric_name:
        return {"score": None, "metrics": {}, "signals": ["missing metric name"]}
    if metric_name not in METRIC_BUILDERS:
        return {"score": None, "metrics": {}, "signals": [f"missing metric builder for {metric_name}"]}

    metric_value = get_metric(metric_name, snapshot, prev, context)
    thresholds = rule_cfg.get("thresholds", {})
    direction = str(rule_cfg.get("direction", "higher")).strip().lower()
    good = num_or(thresholds.get("good"), 0.0)
    bad = num_or(thresholds.get("bad"), 0.0)
    score = (
        risk_lower_better(metric_value, good, bad)
        if direction.startswith("lower")
        else risk_higher_better(metric_value, good, bad)
    )

    signal_cfg = rule_cfg.get("signals", {})
    kind = signal_cfg.get("kind") if isinstance(signal_cfg, Mapping) else None
    threshold = to_float(signal_cfg.get("threshold")) if isinstance(signal_cfg, Mapping) else None
    message = str(signal_cfg.get("message", "")) if isinstance(signal_cfg, Mapping) else ""

    signals: list[str] = []
    if kind == "lt" and metric_value is not None and threshold is not None and metric_value < threshold and message:
        signals.append(message)
    elif kind == "gt" and metric_value is not None and threshold is not None and metric_value > threshold and message:
        signals.append(message)
    elif kind == "score_lt" and score is not None and threshold is not None and score < threshold and message:
        signals.append(message)
    elif kind == "score_gt" and score is not None and threshold is not None and score > threshold and message:
        signals.append(message)

    return {
        "score": score,
        "metrics": {metric_name: round_optional(metric_value)},
        "signals": signals,
    }



def evaluate_liquidity_original_rule(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    rule_cfg: Mapping[str, Any],
    context: Mapping[str, Any],
) -> dict[str, Any]:
    """RULE EVALUATOR. Registered in RULE_EVALUATORS and executed indirectly via evaluate_snapshot()."""
    del context
    thresholds = rule_cfg.get("thresholds", {})
    weights = rule_cfg.get("weights", {})
    signal_cfg = rule_cfg.get("signals", {})

    cash = snapshot.get("cash")
    current_assets = snapshot.get("current_assets")
    current_liabilities = snapshot.get("current_liabilities")
    receivables = snapshot.get("receivables")
    current_marketable_securities = snapshot.get("current_marketable_securities")
    current_debt = snapshot.get("current_debt")
    working_capital = snapshot.get("working_capital_used")

    cash_coverage = safe_div(cash, current_liabilities)
    liquid_coverage = safe_div(
        sum_known(
            [
                cash,
                current_marketable_securities,
                to_float(receivables) * 0.75 if to_float(receivables) is not None else None,
            ],
            min_count=1,
        ),
        current_liabilities,
    )
    current_ratio = safe_div(current_assets, current_liabilities)
    working_capital_ratio = safe_div(working_capital, current_liabilities)
    short_term_funding_dependence = safe_div(current_debt, current_liabilities)

    trend_cash = None
    trend_current_ratio = None
    trend_working_capital_ratio = None
    if prev is not None:
        prev_cash_coverage = safe_div(prev.get("cash"), prev.get("current_liabilities"))
        prev_current_ratio = safe_div(prev.get("current_assets"), prev.get("current_liabilities"))
        prev_working_capital_ratio = safe_div(prev.get("working_capital_used"), prev.get("current_liabilities"))
        trend_cash = pct_change(cash_coverage, prev_cash_coverage)
        trend_current_ratio = pct_change(current_ratio, prev_current_ratio)
        trend_working_capital_ratio = pct_change(working_capital_ratio, prev_working_capital_ratio)

    trend_score = weighted_mean(
        [
            risk_higher_better(trend_cash, thresholds.get("trend_cash_good", 0.00), thresholds.get("trend_cash_bad", -0.15)),
            risk_higher_better(
                trend_current_ratio,
                thresholds.get("trend_current_ratio_good", 0.00),
                thresholds.get("trend_current_ratio_bad", -0.15),
            ),
            risk_higher_better(
                trend_working_capital_ratio,
                thresholds.get("trend_working_capital_ratio_good", 0.00),
                thresholds.get("trend_working_capital_ratio_bad", -0.20),
            ),
        ],
        [
            num_or(weights.get("trend_cash"), 0.40),
            num_or(weights.get("trend_current_ratio"), 0.30),
            num_or(weights.get("trend_working_capital_ratio"), 0.30),
        ],
    )

    score = weighted_mean(
        [
            risk_higher_better(cash_coverage, thresholds.get("cash_coverage_good", 0.35), thresholds.get("cash_coverage_bad", 0.10)),
            risk_higher_better(liquid_coverage, thresholds.get("liquid_coverage_good", 0.80), thresholds.get("liquid_coverage_bad", 0.35)),
            risk_higher_better(current_ratio, thresholds.get("current_ratio_good", 1.25), thresholds.get("current_ratio_bad", 0.90)),
            risk_higher_better(
                working_capital_ratio,
                thresholds.get("working_capital_ratio_good", 0.15),
                thresholds.get("working_capital_ratio_bad", -0.10),
            ),
            risk_lower_better(
                short_term_funding_dependence,
                thresholds.get("short_term_funding_dependence_good", 0.08),
                thresholds.get("short_term_funding_dependence_bad", 0.25),
            ),
            trend_score,
        ],
        [
            num_or(weights.get("cash_coverage"), 0.20),
            num_or(weights.get("liquid_coverage"), 0.20),
            num_or(weights.get("current_ratio"), 0.20),
            num_or(weights.get("working_capital_ratio"), 0.15),
            num_or(weights.get("short_term_funding_dependence"), 0.15),
            num_or(weights.get("trend"), 0.10),
        ],
    )

    signals: list[str] = []
    if cash_coverage is not None and cash_coverage < num_or(signal_cfg.get("cash_coverage_floor"), 0.20):
        signals.append("weak cash coverage")
    if working_capital_ratio is not None and working_capital_ratio < num_or(signal_cfg.get("working_capital_negative"), 0.0):
        signals.append("negative working-capital protection")
    if short_term_funding_dependence is not None and short_term_funding_dependence > num_or(signal_cfg.get("short_term_funding_dependence_high"), 0.15):
        signals.append("high short-term funding dependence")
    if trend_score is not None and trend_score > num_or(signal_cfg.get("trend_score_deteriorating"), 60.0):
        signals.append("liquidity trend is deteriorating")

    return {
        "score": score,
        "metrics": {
            "cash_coverage": round_optional(cash_coverage),
            "liquid_coverage": round_optional(liquid_coverage),
            "current_ratio": round_optional(current_ratio),
            "working_capital_ratio": round_optional(working_capital_ratio),
            "short_term_funding_dependence": round_optional(short_term_funding_dependence),
            "trend_cash_change": round_optional(trend_cash),
            "trend_current_ratio_change": round_optional(trend_current_ratio),
            "trend_working_capital_ratio_change": round_optional(trend_working_capital_ratio),
        },
        "signals": signals,
    }


def evaluate_liquidity_cash_coverage(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    rule_cfg: Mapping[str, Any],
    context: Mapping[str, Any],
) -> dict[str, Any]:
    """RULE EVALUATOR. Registered in RULE_EVALUATORS and executed indirectly via evaluate_snapshot()."""
    del prev, context
    thresholds = rule_cfg.get("thresholds", {})
    signal_cfg = rule_cfg.get("signals", {})
    cash_coverage = ratio_higher_better(snapshot.get("cash"), snapshot.get("current_liabilities"))
    score = risk_higher_better(cash_coverage, thresholds.get("good", 0.35), thresholds.get("bad", 0.10))
    signals: list[str] = []
    if cash_coverage is not None and cash_coverage < num_or(signal_cfg.get("floor"), 0.20):
        signals.append(str(signal_cfg.get("message", "weak cash coverage")))
    return {"score": score, "metrics": {"cash_coverage": round_optional(cash_coverage)}, "signals": signals}



def evaluate_liquidity_liquid_coverage(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    rule_cfg: Mapping[str, Any],
    context: Mapping[str, Any],
) -> dict[str, Any]:
    """RULE EVALUATOR. Registered in RULE_EVALUATORS and executed indirectly via evaluate_snapshot()."""
    del prev, context
    thresholds = rule_cfg.get("thresholds", {})
    signal_cfg = rule_cfg.get("signals", {})
    receivables = to_float(snapshot.get("receivables"))
    liquid_assets = sum_known(
        [
            snapshot.get("cash"),
            snapshot.get("current_marketable_securities"),
            receivables * 0.75 if receivables is not None else None,
        ],
        min_count=1,
    )
    liquid_coverage = ratio_higher_better(liquid_assets, snapshot.get("current_liabilities"))
    score = risk_higher_better(liquid_coverage, thresholds.get("good", 0.80), thresholds.get("bad", 0.35))
    signals: list[str] = []
    if liquid_coverage is not None and liquid_coverage < num_or(signal_cfg.get("floor"), 0.60):
        signals.append(str(signal_cfg.get("message", "liquid assets barely cover current liabilities")))
    return {
        "score": score,
        "metrics": {"liquid_coverage": round_optional(liquid_coverage)},
        "signals": signals,
    }



def evaluate_liquidity_current_ratio(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    rule_cfg: Mapping[str, Any],
    context: Mapping[str, Any],
) -> dict[str, Any]:
    """RULE EVALUATOR. Registered in RULE_EVALUATORS and executed indirectly via evaluate_snapshot()."""
    del prev, context
    thresholds = rule_cfg.get("thresholds", {})
    signal_cfg = rule_cfg.get("signals", {})
    current_ratio = ratio_higher_better(snapshot.get("current_assets"), snapshot.get("current_liabilities"))
    score = risk_higher_better(current_ratio, thresholds.get("good", 1.25), thresholds.get("bad", 0.90))
    signals: list[str] = []
    if current_ratio is not None and current_ratio < num_or(signal_cfg.get("floor"), 1.0):
        signals.append(str(signal_cfg.get("message", "current ratio is thin")))
    return {"score": score, "metrics": {"current_ratio": round_optional(current_ratio)}, "signals": signals}



def evaluate_liquidity_working_capital_ratio(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    rule_cfg: Mapping[str, Any],
    context: Mapping[str, Any],
) -> dict[str, Any]:
    """RULE EVALUATOR. Registered in RULE_EVALUATORS and executed indirectly via evaluate_snapshot()."""
    del prev, context
    thresholds = rule_cfg.get("thresholds", {})
    signal_cfg = rule_cfg.get("signals", {})
    working_capital_ratio = safe_div(snapshot.get("working_capital_used"), snapshot.get("current_liabilities"))
    score = risk_higher_better(working_capital_ratio, thresholds.get("good", 0.15), thresholds.get("bad", -0.10))
    signals: list[str] = []
    if working_capital_ratio is not None and working_capital_ratio < num_or(signal_cfg.get("floor"), 0.0):
        signals.append(str(signal_cfg.get("message", "negative working-capital protection")))
    return {
        "score": score,
        "metrics": {"working_capital_ratio": round_optional(working_capital_ratio)},
        "signals": signals,
    }



def evaluate_liquidity_short_term_funding_dependence(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    rule_cfg: Mapping[str, Any],
    context: Mapping[str, Any],
) -> dict[str, Any]:
    """RULE EVALUATOR. Registered in RULE_EVALUATORS and executed indirectly via evaluate_snapshot()."""
    del prev, context
    thresholds = rule_cfg.get("thresholds", {})
    signal_cfg = rule_cfg.get("signals", {})
    dependence = ratio_lower_better(snapshot.get("current_debt"), snapshot.get("current_liabilities"))
    score = risk_lower_better(dependence, thresholds.get("good", 0.08), thresholds.get("bad", 0.25))
    signals: list[str] = []
    if dependence is not None and dependence > num_or(signal_cfg.get("ceiling"), 0.15):
        signals.append(str(signal_cfg.get("message", "high short-term funding dependence")))
    return {
        "score": score,
        "metrics": {"short_term_funding_dependence": round_optional(dependence)},
        "signals": signals,
    }



def evaluate_liquidity_trend(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    rule_cfg: Mapping[str, Any],
    context: Mapping[str, Any],
) -> dict[str, Any]:
    """RULE EVALUATOR. Registered in RULE_EVALUATORS and executed indirectly via evaluate_snapshot()."""
    del context
    thresholds = rule_cfg.get("thresholds", {})
    signal_cfg = rule_cfg.get("signals", {})
    trend_weights = rule_cfg.get("trend_weights", {})

    cash_coverage = ratio_higher_better(snapshot.get("cash"), snapshot.get("current_liabilities"))
    prev_cash_coverage = ratio_higher_better(prev.get("cash"), prev.get("current_liabilities")) if prev else None
    current_ratio = ratio_higher_better(snapshot.get("current_assets"), snapshot.get("current_liabilities"))
    prev_current_ratio = ratio_higher_better(prev.get("current_assets"), prev.get("current_liabilities")) if prev else None
    working_capital_ratio = safe_div(snapshot.get("working_capital_used"), snapshot.get("current_liabilities"))
    prev_working_capital_ratio = safe_div(prev.get("working_capital_used"), prev.get("current_liabilities")) if prev else None

    trend_cash = pct_change(cash_coverage, prev_cash_coverage)
    trend_current_ratio = pct_change(current_ratio, prev_current_ratio)
    trend_wc_ratio = pct_change(working_capital_ratio, prev_working_capital_ratio)

    score = weighted_mean(
        [
            risk_higher_better(trend_cash, thresholds.get("good", 0.0), thresholds.get("bad", -0.15)),
            risk_higher_better(trend_current_ratio, thresholds.get("good", 0.0), thresholds.get("bad", -0.15)),
            risk_higher_better(trend_wc_ratio, thresholds.get("good", 0.0), thresholds.get("working_capital_bad", -0.20)),
        ],
        [
            num_or(trend_weights.get("cash_coverage"), 0.40),
            num_or(trend_weights.get("current_ratio"), 0.30),
            num_or(trend_weights.get("working_capital_ratio"), 0.30),
        ],
    )
    signals: list[str] = []
    if score is not None and score > num_or(signal_cfg.get("score_ceiling"), 60.0):
        signals.append(str(signal_cfg.get("message", "liquidity trend is deteriorating")))
    return {
        "score": score,
        "metrics": {
            "trend_cash_change": round_optional(trend_cash),
            "trend_current_ratio_change": round_optional(trend_current_ratio),
            "trend_working_capital_ratio_change": round_optional(trend_wc_ratio),
        },
        "signals": signals,
    }



def evaluate_debt_original_rule(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    rule_cfg: Mapping[str, Any],
    context: Mapping[str, Any],
) -> dict[str, Any]:
    """RULE EVALUATOR. Registered in RULE_EVALUATORS and executed indirectly via evaluate_snapshot()."""
    del context
    thresholds = rule_cfg.get("thresholds", {})
    weights = rule_cfg.get("weights", {})
    signal_cfg = rule_cfg.get("signals", {})

    ebit = snapshot.get("ebit_runrate")
    interest_expense = snapshot.get("interest_expense_runrate")
    operating_cash_flow = snapshot.get("operating_cash_flow_runrate")
    total_debt = snapshot.get("total_debt")
    principal_repayments = snapshot.get("principal_repayments_runrate")

    interest_coverage = safe_div(ebit, interest_expense) if to_float(interest_expense) not in (None, 0) else None
    ocf_to_total_debt = safe_div(operating_cash_flow, total_debt)
    dscr_proxy = compute_dscr_proxy(snapshot)
    debt_service_burden = compute_debt_service_burden(snapshot)
    principal_burden = safe_div(principal_repayments, total_debt)

    trend_ocf_to_debt = None
    if prev is not None:
        prev_ratio = safe_div(prev.get("operating_cash_flow_runrate"), prev.get("total_debt"))
        trend_ocf_to_debt = pct_change(ocf_to_total_debt, prev_ratio)

    score = weighted_mean(
        [
            risk_higher_better(interest_coverage, thresholds.get("interest_coverage_good", 8.0), thresholds.get("interest_coverage_bad", 2.0)),
            risk_higher_better(ocf_to_total_debt, thresholds.get("ocf_to_total_debt_good", 0.60), thresholds.get("ocf_to_total_debt_bad", 0.15)),
            risk_higher_better(dscr_proxy, thresholds.get("dscr_proxy_good", 3.00), thresholds.get("dscr_proxy_bad", 1.20)),
            risk_lower_better(
                debt_service_burden,
                thresholds.get("debt_service_burden_good", 0.20),
                thresholds.get("debt_service_burden_bad", 0.80),
            ),
            risk_lower_better(principal_burden, thresholds.get("principal_burden_good", 0.05), thresholds.get("principal_burden_bad", 0.20)),
            risk_higher_better(
                trend_ocf_to_debt,
                thresholds.get("trend_ocf_to_debt_good", 0.00),
                thresholds.get("trend_ocf_to_debt_bad", -0.15),
            ),
        ],
        [
            num_or(weights.get("interest_coverage"), 0.25),
            num_or(weights.get("ocf_to_total_debt"), 0.25),
            num_or(weights.get("dscr_proxy"), 0.20),
            num_or(weights.get("debt_service_burden"), 0.10),
            num_or(weights.get("principal_burden"), 0.10),
            num_or(weights.get("trend_ocf_to_debt"), 0.10),
        ],
    )

    signals: list[str] = []
    if interest_coverage is not None and interest_coverage < num_or(signal_cfg.get("interest_coverage_floor"), 3.0):
        signals.append("thin interest coverage")
    if dscr_proxy is not None and dscr_proxy < num_or(signal_cfg.get("dscr_proxy_floor"), 1.5):
        signals.append("debt service buffer is weak")
    if ocf_to_total_debt is not None and ocf_to_total_debt < num_or(signal_cfg.get("ocf_to_total_debt_floor"), 0.25):
        signals.append("operating cash flow is light versus debt load")
    if trend_ocf_to_debt is not None and trend_ocf_to_debt < num_or(signal_cfg.get("trend_ocf_to_debt_drop"), -0.10):
        signals.append("debt-carrying capacity is deteriorating")

    return {
        "score": score,
        "metrics": {
            "interest_coverage": round_optional(interest_coverage),
            "ocf_to_total_debt": round_optional(ocf_to_total_debt),
            "dscr_proxy": round_optional(dscr_proxy),
            "debt_service_burden": round_optional(debt_service_burden),
            "principal_burden": round_optional(principal_burden),
            "trend_ocf_to_debt_change": round_optional(trend_ocf_to_debt),
        },
        "signals": signals,
    }


def evaluate_debt_interest_coverage(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    rule_cfg: Mapping[str, Any],
    context: Mapping[str, Any],
) -> dict[str, Any]:
    """RULE EVALUATOR. Registered in RULE_EVALUATORS and executed indirectly via evaluate_snapshot()."""
    del prev, context
    thresholds = rule_cfg.get("thresholds", {})
    signal_cfg = rule_cfg.get("signals", {})
    interest_coverage = ratio_higher_better(snapshot.get("ebit_runrate"), snapshot.get("interest_expense_runrate"))
    score = risk_higher_better(interest_coverage, thresholds.get("good", 8.0), thresholds.get("bad", 2.0))
    signals: list[str] = []
    if interest_coverage is not None and interest_coverage < num_or(signal_cfg.get("floor"), 3.0):
        signals.append(str(signal_cfg.get("message", "thin interest coverage")))
    return {
        "score": score,
        "metrics": {"interest_coverage": round_optional(interest_coverage)},
        "signals": signals,
    }



def evaluate_debt_ocf_to_total_debt(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    rule_cfg: Mapping[str, Any],
    context: Mapping[str, Any],
) -> dict[str, Any]:
    """RULE EVALUATOR. Registered in RULE_EVALUATORS and executed indirectly via evaluate_snapshot()."""
    del prev, context
    thresholds = rule_cfg.get("thresholds", {})
    signal_cfg = rule_cfg.get("signals", {})
    ocf_to_total_debt = ratio_higher_better(snapshot.get("operating_cash_flow_runrate"), snapshot.get("total_debt"))
    score = risk_higher_better(ocf_to_total_debt, thresholds.get("good", 0.60), thresholds.get("bad", 0.15))
    signals: list[str] = []
    if ocf_to_total_debt is not None and ocf_to_total_debt < num_or(signal_cfg.get("floor"), 0.25):
        signals.append(str(signal_cfg.get("message", "operating cash flow is light versus debt load")))
    return {
        "score": score,
        "metrics": {"ocf_to_total_debt": round_optional(ocf_to_total_debt)},
        "signals": signals,
    }



def evaluate_debt_dscr_proxy(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    rule_cfg: Mapping[str, Any],
    context: Mapping[str, Any],
) -> dict[str, Any]:
    """RULE EVALUATOR. Registered in RULE_EVALUATORS and executed indirectly via evaluate_snapshot()."""
    del prev, context
    thresholds = rule_cfg.get("thresholds", {})
    signal_cfg = rule_cfg.get("signals", {})
    dscr_proxy = compute_dscr_proxy(snapshot)
    score = risk_higher_better(dscr_proxy, thresholds.get("good", 3.0), thresholds.get("bad", 1.2))
    signals: list[str] = []
    if dscr_proxy is not None and dscr_proxy < num_or(signal_cfg.get("floor"), 1.5):
        signals.append(str(signal_cfg.get("message", "debt service buffer is weak")))
    return {"score": score, "metrics": {"dscr_proxy": round_optional(dscr_proxy)}, "signals": signals}



def evaluate_debt_service_burden(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    rule_cfg: Mapping[str, Any],
    context: Mapping[str, Any],
) -> dict[str, Any]:
    """RULE EVALUATOR. Registered in RULE_EVALUATORS and executed indirectly via evaluate_snapshot()."""
    del prev, context
    thresholds = rule_cfg.get("thresholds", {})
    signal_cfg = rule_cfg.get("signals", {})
    burden = compute_debt_service_burden(snapshot)
    score = risk_lower_better(burden, thresholds.get("good", 0.20), thresholds.get("bad", 0.80))
    signals: list[str] = []
    if burden is not None and burden > num_or(signal_cfg.get("ceiling"), 0.60):
        signals.append(str(signal_cfg.get("message", "debt service consumes too much operating cash flow")))
    return {
        "score": score,
        "metrics": {"debt_service_burden": round_optional(burden)},
        "signals": signals,
    }



def evaluate_debt_principal_burden(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    rule_cfg: Mapping[str, Any],
    context: Mapping[str, Any],
) -> dict[str, Any]:
    """RULE EVALUATOR. Registered in RULE_EVALUATORS and executed indirectly via evaluate_snapshot()."""
    del prev, context
    thresholds = rule_cfg.get("thresholds", {})
    signal_cfg = rule_cfg.get("signals", {})
    burden = ratio_lower_better(snapshot.get("principal_repayments_runrate"), snapshot.get("total_debt"))
    score = risk_lower_better(burden, thresholds.get("good", 0.05), thresholds.get("bad", 0.20))
    signals: list[str] = []
    if burden is not None and burden > num_or(signal_cfg.get("ceiling"), 0.15):
        signals.append(str(signal_cfg.get("message", "principal repayments are elevated against debt load")))
    return {
        "score": score,
        "metrics": {"principal_burden": round_optional(burden)},
        "signals": signals,
    }



def evaluate_debt_trend_ocf_to_debt(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    rule_cfg: Mapping[str, Any],
    context: Mapping[str, Any],
) -> dict[str, Any]:
    """RULE EVALUATOR. Registered in RULE_EVALUATORS and executed indirectly via evaluate_snapshot()."""
    del context
    thresholds = rule_cfg.get("thresholds", {})
    signal_cfg = rule_cfg.get("signals", {})
    current_ratio = ratio_higher_better(snapshot.get("operating_cash_flow_runrate"), snapshot.get("total_debt"))
    prev_ratio = ratio_higher_better(prev.get("operating_cash_flow_runrate"), prev.get("total_debt")) if prev else None
    trend = pct_change(current_ratio, prev_ratio)
    score = risk_higher_better(trend, thresholds.get("good", 0.0), thresholds.get("bad", -0.15))
    signals: list[str] = []
    if trend is not None and trend < num_or(signal_cfg.get("floor"), -0.10):
        signals.append(str(signal_cfg.get("message", "debt-carrying capacity is deteriorating")))
    return {
        "score": score,
        "metrics": {"trend_ocf_to_debt_change": round_optional(trend)},
        "signals": signals,
    }



def evaluate_refinancing_current_debt_concentration(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    rule_cfg: Mapping[str, Any],
    context: Mapping[str, Any],
) -> dict[str, Any]:
    """RULE EVALUATOR. Registered in RULE_EVALUATORS and executed indirectly via evaluate_snapshot()."""
    del prev, context
    thresholds = rule_cfg.get("thresholds", {})
    signal_cfg = rule_cfg.get("signals", {})
    concentration = current_debt_concentration_ratio(snapshot.get("current_debt"), snapshot.get("total_debt"))
    score = risk_lower_better(concentration, thresholds.get("good", 0.15), thresholds.get("bad", 0.45))
    signals: list[str] = []
    if concentration is not None and concentration > num_or(signal_cfg.get("ceiling"), 0.30):
        signals.append(str(signal_cfg.get("message", "high current-debt concentration")))
    return {
        "score": score,
        "metrics": {"current_debt_concentration": round_optional(concentration)},
        "signals": signals,
    }



def evaluate_refinancing_cash_to_current_debt(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    rule_cfg: Mapping[str, Any],
    context: Mapping[str, Any],
) -> dict[str, Any]:
    """RULE EVALUATOR. Registered in RULE_EVALUATORS and executed indirectly via evaluate_snapshot()."""
    del prev, context
    thresholds = rule_cfg.get("thresholds", {})
    signal_cfg = rule_cfg.get("signals", {})
    cash_to_current_debt = ratio_higher_better(snapshot.get("cash"), snapshot.get("current_debt"))
    score = risk_higher_better(cash_to_current_debt, thresholds.get("good", 1.50), thresholds.get("bad", 0.50))
    signals: list[str] = []
    if cash_to_current_debt is not None and cash_to_current_debt < num_or(signal_cfg.get("floor"), 1.0):
        signals.append(str(signal_cfg.get("message", "cash does not fully cover current debt")))
    return {
        "score": score,
        "metrics": {"cash_to_current_debt": round_optional(cash_to_current_debt)},
        "signals": signals,
    }



def evaluate_refinancing_liquid_to_current_debt(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    rule_cfg: Mapping[str, Any],
    context: Mapping[str, Any],
) -> dict[str, Any]:
    """RULE EVALUATOR. Registered in RULE_EVALUATORS and executed indirectly via evaluate_snapshot()."""
    del prev, context
    thresholds = rule_cfg.get("thresholds", {})
    signal_cfg = rule_cfg.get("signals", {})
    liquid_assets = sum_known([snapshot.get("cash"), snapshot.get("current_marketable_securities")], min_count=1)
    liquid_to_current_debt = ratio_higher_better(liquid_assets, snapshot.get("current_debt"))
    score = risk_higher_better(liquid_to_current_debt, thresholds.get("good", 2.00), thresholds.get("bad", 0.75))
    signals: list[str] = []
    if liquid_to_current_debt is not None and liquid_to_current_debt < num_or(signal_cfg.get("floor"), 1.25):
        signals.append(str(signal_cfg.get("message", "liquid assets do not comfortably cover current debt")))
    return {
        "score": score,
        "metrics": {"liquid_to_current_debt": round_optional(liquid_to_current_debt)},
        "signals": signals,
    }



def evaluate_refinancing_trend(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    rule_cfg: Mapping[str, Any],
    context: Mapping[str, Any],
) -> dict[str, Any]:
    """RULE EVALUATOR. Registered in RULE_EVALUATORS and executed indirectly via evaluate_snapshot()."""
    del context
    thresholds = rule_cfg.get("thresholds", {})
    signal_cfg = rule_cfg.get("signals", {})
    trend_weights = rule_cfg.get("trend_weights", {})

    concentration = current_debt_concentration_ratio(snapshot.get("current_debt"), snapshot.get("total_debt"))
    prev_concentration = current_debt_concentration_ratio(prev.get("current_debt"), prev.get("total_debt")) if prev else None
    cash_to_current_debt = ratio_higher_better(snapshot.get("cash"), snapshot.get("current_debt"))
    prev_cash_to_current_debt = ratio_higher_better(prev.get("cash"), prev.get("current_debt")) if prev else None

    trend_concentration = pct_change(concentration, prev_concentration)
    trend_cash_to_current_debt = pct_change(cash_to_current_debt, prev_cash_to_current_debt)
    score = weighted_mean(
        [
            risk_lower_better(trend_concentration, thresholds.get("good", 0.0), thresholds.get("concentration_bad", 0.25)),
            risk_higher_better(trend_cash_to_current_debt, thresholds.get("good", 0.0), thresholds.get("bad", -0.25)),
        ],
        [
            num_or(trend_weights.get("current_debt_concentration"), 0.60),
            num_or(trend_weights.get("cash_to_current_debt"), 0.40),
        ],
    )
    signals: list[str] = []
    if score is not None and score > num_or(signal_cfg.get("score_ceiling"), 60.0):
        signals.append(str(signal_cfg.get("message", "refinancing position is deteriorating")))
    return {
        "score": score,
        "metrics": {
            "trend_concentration_change": round_optional(trend_concentration),
            "trend_cash_to_current_debt_change": round_optional(trend_cash_to_current_debt),
        },
        "signals": signals,
    }



def evaluate_refinancing_original_rule(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    rule_cfg: Mapping[str, Any],
    context: Mapping[str, Any],
) -> dict[str, Any]:
    """RULE EVALUATOR. Registered in RULE_EVALUATORS and executed indirectly via evaluate_snapshot()."""
    del context
    thresholds = rule_cfg.get("thresholds", {})
    weights = rule_cfg.get("weights", {})
    signal_cfg = rule_cfg.get("signals", {})

    cash = snapshot.get("cash")
    current_marketable_securities = snapshot.get("current_marketable_securities")
    current_debt = snapshot.get("current_debt")
    total_debt = snapshot.get("total_debt")

    current_debt_concentration = safe_div(current_debt, total_debt)
    cash_to_current_debt = safe_div(cash, current_debt)
    liquid_to_current_debt = safe_div(sum_known([cash, current_marketable_securities], min_count=1), current_debt)

    trend_concentration = None
    trend_cash_to_current_debt = None
    if prev is not None:
        prev_concentration = safe_div(prev.get("current_debt"), prev.get("total_debt"))
        prev_cash_to_current_debt = safe_div(prev.get("cash"), prev.get("current_debt"))
        trend_concentration = pct_change(current_debt_concentration, prev_concentration)
        trend_cash_to_current_debt = pct_change(cash_to_current_debt, prev_cash_to_current_debt)

    trend_score = weighted_mean(
        [
            risk_lower_better(
                trend_concentration,
                thresholds.get("trend_concentration_good", 0.00),
                thresholds.get("trend_concentration_bad", 0.25),
            ),
            risk_higher_better(
                trend_cash_to_current_debt,
                thresholds.get("trend_cash_to_current_debt_good", 0.00),
                thresholds.get("trend_cash_to_current_debt_bad", -0.25),
            ),
        ],
        [
            num_or(weights.get("trend_concentration"), 0.60),
            num_or(weights.get("trend_cash_to_current_debt"), 0.40),
        ],
    )

    score = weighted_mean(
        [
            risk_lower_better(
                current_debt_concentration,
                thresholds.get("current_debt_concentration_good", 0.15),
                thresholds.get("current_debt_concentration_bad", 0.45),
            ),
            risk_higher_better(
                cash_to_current_debt,
                thresholds.get("cash_to_current_debt_good", 1.50),
                thresholds.get("cash_to_current_debt_bad", 0.50),
            ),
            risk_higher_better(
                liquid_to_current_debt,
                thresholds.get("liquid_to_current_debt_good", 2.00),
                thresholds.get("liquid_to_current_debt_bad", 0.75),
            ),
            trend_score,
        ],
        [
            num_or(weights.get("current_debt_concentration"), 0.35),
            num_or(weights.get("cash_to_current_debt"), 0.30),
            num_or(weights.get("liquid_to_current_debt"), 0.20),
            num_or(weights.get("trend"), 0.15),
        ],
    )

    signals: list[str] = []
    if current_debt_concentration is not None and current_debt_concentration > num_or(signal_cfg.get("current_debt_concentration_high"), 0.30):
        signals.append("high current-debt concentration")
    if cash_to_current_debt is not None and cash_to_current_debt < num_or(signal_cfg.get("cash_to_current_debt_floor"), 1.0):
        signals.append("cash does not fully cover current debt")
    if trend_score is not None and trend_score > num_or(signal_cfg.get("trend_score_high"), 60.0):
        signals.append("refinancing position is deteriorating")

    return {
        "score": score,
        "metrics": {
            "current_debt_concentration": round_optional(current_debt_concentration),
            "cash_to_current_debt": round_optional(cash_to_current_debt),
            "liquid_to_current_debt": round_optional(liquid_to_current_debt),
            "trend_concentration_change": round_optional(trend_concentration),
            "trend_cash_to_current_debt_change": round_optional(trend_cash_to_current_debt),
        },
        "signals": signals,
    }


def evaluate_liquidity_working_capital_core(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    rule_cfg: Mapping[str, Any],
    context: Mapping[str, Any],
) -> dict[str, Any]:
    """RULE EVALUATOR. Registered in RULE_EVALUATORS and executed indirectly via evaluate_snapshot()."""
    del rule_cfg, context
    current_assets = snapshot.get("current_assets")
    current_liabilities = snapshot.get("current_liabilities")
    working_capital = first_known(
        [
            snapshot.get("working_capital_used"),
            (to_float(current_assets) - to_float(current_liabilities))
            if to_float(current_assets) is not None and to_float(current_liabilities) is not None
            else None,
        ]
    )

    current_ratio = safe_div(current_assets, current_liabilities)
    working_capital_ratio = safe_div(working_capital, current_liabilities)
    current_asset_buffer = safe_div(working_capital, current_assets)

    trend_current_ratio = None
    trend_wc_ratio = None
    if prev is not None:
        prev_current_assets = prev.get("current_assets")
        prev_current_liabilities = prev.get("current_liabilities")
        prev_working_capital = first_known(
            [
                prev.get("working_capital_used"),
                (to_float(prev_current_assets) - to_float(prev_current_liabilities))
                if to_float(prev_current_assets) is not None and to_float(prev_current_liabilities) is not None
                else None,
            ]
        )
        prev_current_ratio = safe_div(prev_current_assets, prev_current_liabilities)
        prev_wc_ratio = safe_div(prev_working_capital, prev_current_liabilities)
        trend_current_ratio = pct_change(current_ratio, prev_current_ratio)
        trend_wc_ratio = pct_change(working_capital_ratio, prev_wc_ratio)

    score = weighted_mean(
        [
            risk_higher_better(current_ratio, 1.40, 1.00),
            risk_higher_better(working_capital_ratio, 0.20, 0.00),
            risk_higher_better(current_asset_buffer, 0.12, 0.00),
            risk_higher_better(trend_current_ratio, 0.00, -0.10),
            risk_higher_better(trend_wc_ratio, 0.00, -0.10),
        ],
        [0.35, 0.30, 0.15, 0.10, 0.10],
    )

    signals: list[str] = []
    if current_ratio is not None and current_ratio < 1.0:
        signals.append("current liabilities exceed current assets")
    if working_capital_ratio is not None and working_capital_ratio < 0.0:
        signals.append("working capital is negative")
    if current_asset_buffer is not None and current_asset_buffer < 0.05:
        signals.append("current-asset buffer is thin")
    if trend_current_ratio is not None and trend_current_ratio < -0.10:
        signals.append("current ratio is deteriorating")

    return {
        "score": score,
        "metrics": {
            "current_ratio": round_optional(current_ratio),
            "working_capital_ratio": round_optional(working_capital_ratio),
            "current_asset_buffer": round_optional(current_asset_buffer),
            "trend_current_ratio_change": round_optional(trend_current_ratio),
            "trend_working_capital_ratio_change": round_optional(trend_wc_ratio),
        },
        "signals": signals,
    }


def evaluate_liquidity_inventory_pressure(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    rule_cfg: Mapping[str, Any],
    context: Mapping[str, Any],
) -> dict[str, Any]:
    """RULE EVALUATOR. Registered in RULE_EVALUATORS and executed indirectly via evaluate_snapshot()."""
    del rule_cfg, context
    current_assets = snapshot.get("current_assets")
    current_liabilities = snapshot.get("current_liabilities")
    inventory = snapshot.get("inventory")
    prepaid_assets = snapshot.get("prepaid_assets")
    working_capital = first_known(
        [
            snapshot.get("working_capital_used"),
            (to_float(current_assets) - to_float(current_liabilities))
            if to_float(current_assets) is not None and to_float(current_liabilities) is not None
            else None,
        ]
    )

    quick_assets_proxy = None
    if to_float(current_assets) is not None and to_float(inventory) is not None:
        quick_assets_proxy = (to_float(current_assets) or 0.0) - (to_float(inventory) or 0.0) - (to_float(prepaid_assets) or 0.0)

    quick_ratio_proxy = safe_div(quick_assets_proxy, current_liabilities)
    inventory_share_of_current_assets = safe_div(inventory, current_assets)
    inventory_to_working_capital = safe_div(inventory, working_capital) if (to_float(working_capital) or 0.0) > 0 else None

    trend_quick_ratio = None
    if prev is not None:
        prev_current_assets = prev.get("current_assets")
        prev_current_liabilities = prev.get("current_liabilities")
        prev_inventory = prev.get("inventory")
        prev_prepaid_assets = prev.get("prepaid_assets")
        prev_quick_assets_proxy = None
        if to_float(prev_current_assets) is not None and to_float(prev_inventory) is not None:
            prev_quick_assets_proxy = (to_float(prev_current_assets) or 0.0) - (to_float(prev_inventory) or 0.0) - (to_float(prev_prepaid_assets) or 0.0)
        prev_quick_ratio = safe_div(prev_quick_assets_proxy, prev_current_liabilities)
        trend_quick_ratio = pct_change(quick_ratio_proxy, prev_quick_ratio)

    score = weighted_mean(
        [
            risk_higher_better(quick_ratio_proxy, 1.00, 0.60),
            risk_lower_better(inventory_share_of_current_assets, 0.25, 0.45),
            risk_lower_better(inventory_to_working_capital, 1.00, 2.00),
            risk_higher_better(trend_quick_ratio, 0.00, -0.10),
        ],
        [0.45, 0.30, 0.15, 0.10],
    )

    signals: list[str] = []
    if quick_ratio_proxy is not None and quick_ratio_proxy < 0.80:
        signals.append("quick-asset coverage is weak")
    if inventory_share_of_current_assets is not None and inventory_share_of_current_assets > 0.40:
        signals.append("inventory makes up a large share of current assets")
    if inventory_to_working_capital is not None and inventory_to_working_capital > 1.50:
        signals.append("inventory absorbs most of the working-capital cushion")
    if trend_quick_ratio is not None and trend_quick_ratio < -0.10:
        signals.append("quick-asset protection is deteriorating")

    return {
        "score": score,
        "metrics": {
            "quick_assets_proxy": round_optional(quick_assets_proxy),
            "quick_ratio_proxy": round_optional(quick_ratio_proxy),
            "inventory_share_of_current_assets": round_optional(inventory_share_of_current_assets),
            "inventory_to_working_capital": round_optional(inventory_to_working_capital),
            "trend_quick_ratio_change": round_optional(trend_quick_ratio),
        },
        "signals": signals,
    }


def evaluate_liquidity_cash_generation(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    rule_cfg: Mapping[str, Any],
    context: Mapping[str, Any],
) -> dict[str, Any]:
    """RULE EVALUATOR. Registered in RULE_EVALUATORS and executed indirectly via evaluate_snapshot()."""
    del rule_cfg, context
    cash = snapshot.get("cash")
    operating_cash_flow = snapshot.get("operating_cash_flow_runrate")
    free_cash_flow = snapshot.get("free_cash_flow_runrate")

    ocf_positive_flag = None if to_float(operating_cash_flow) is None else (1.0 if (to_float(operating_cash_flow) or 0.0) > 0 else 0.0)
    fcf_positive_flag = None if to_float(free_cash_flow) is None else (1.0 if (to_float(free_cash_flow) or 0.0) > 0 else 0.0)
    fcf_conversion = safe_div(free_cash_flow, operating_cash_flow) if (to_float(operating_cash_flow) or 0.0) > 0 else None
    cash_runway_periods = safe_div(cash, abs(to_float(free_cash_flow))) if (to_float(free_cash_flow) or 0.0) < 0 else None

    trend_fcf = None
    if prev is not None:
        trend_fcf = pct_change(free_cash_flow, prev.get("free_cash_flow_runrate"))

    score = weighted_mean(
        [
            risk_higher_better(ocf_positive_flag, 1.0, 0.0),
            risk_higher_better(fcf_positive_flag, 1.0, 0.0),
            risk_higher_better(fcf_conversion, 0.60, 0.10),
            risk_higher_better(cash_runway_periods, 2.00, 0.75),
            risk_higher_better(trend_fcf, 0.00, -0.15),
        ],
        [0.25, 0.20, 0.25, 0.20, 0.10],
    )

    signals: list[str] = []
    if ocf_positive_flag == 0.0:
        signals.append("operating cash generation is negative")
    if fcf_positive_flag == 0.0:
        signals.append("free cash flow is negative")
    if cash_runway_periods is not None and cash_runway_periods < 2.0:
        signals.append("cash runway is short at the current free-cash-flow burn")
    if fcf_conversion is not None and fcf_conversion < 0.20:
        signals.append("operating cash flow converts poorly into free cash flow")
    if trend_fcf is not None and trend_fcf < -0.15:
        signals.append("free-cash-flow trend is deteriorating")

    return {
        "score": score,
        "metrics": {
            "ocf_positive_flag": round_optional(ocf_positive_flag),
            "fcf_positive_flag": round_optional(fcf_positive_flag),
            "fcf_conversion": round_optional(fcf_conversion),
            "cash_runway_periods": round_optional(cash_runway_periods),
            "trend_free_cash_flow_change": round_optional(trend_fcf),
        },
        "signals": signals,
    }


def evaluate_liquidity_working_capital_drain(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    rule_cfg: Mapping[str, Any],
    context: Mapping[str, Any],
) -> dict[str, Any]:
    """RULE EVALUATOR. Registered in RULE_EVALUATORS and executed indirectly via evaluate_snapshot()."""
    del rule_cfg, context
    cash = snapshot.get("cash")
    change_in_working_capital = snapshot.get("change_in_working_capital_runrate")
    change_in_receivables = snapshot.get("change_in_receivables_runrate")
    change_in_payables = snapshot.get("change_in_payables_runrate")

    wc_drain_ratio = safe_div(negative_part_abs(change_in_working_capital), cash)
    receivables_drain_ratio = safe_div(negative_part_abs(change_in_receivables), cash)
    payables_release_ratio = safe_div(negative_part_abs(change_in_payables), cash)
    combined_drain_ratio = safe_div(
        sum_known(
            [
                negative_part_abs(change_in_working_capital),
                negative_part_abs(change_in_receivables),
                negative_part_abs(change_in_payables),
            ],
            min_count=1,
        ),
        cash,
    )

    trend_wc_drain = None
    if prev is not None:
        prev_wc_drain_ratio = safe_div(negative_part_abs(prev.get("change_in_working_capital_runrate")), prev.get("cash"))
        trend_wc_drain = pct_change(wc_drain_ratio, prev_wc_drain_ratio)

    score = weighted_mean(
        [
            risk_lower_better(wc_drain_ratio, 0.10, 0.35),
            risk_lower_better(receivables_drain_ratio, 0.05, 0.20),
            risk_lower_better(payables_release_ratio, 0.03, 0.12),
            risk_lower_better(combined_drain_ratio, 0.15, 0.45),
            risk_lower_better(trend_wc_drain, 0.00, 0.20),
        ],
        [0.30, 0.20, 0.15, 0.25, 0.10],
    )

    signals: list[str] = []
    if wc_drain_ratio is not None and wc_drain_ratio > 0.25:
        signals.append("working-capital movements are draining cash")
    if receivables_drain_ratio is not None and receivables_drain_ratio > 0.10:
        signals.append("receivable build-up is absorbing cash")
    if payables_release_ratio is not None and payables_release_ratio > 0.08:
        signals.append("payables are unwinding and consuming liquidity")
    if trend_wc_drain is not None and trend_wc_drain > 0.20:
        signals.append("working-capital cash drain is worsening")

    return {
        "score": score,
        "metrics": {
            "working_capital_drain_ratio": round_optional(wc_drain_ratio),
            "receivables_drain_ratio": round_optional(receivables_drain_ratio),
            "payables_release_ratio": round_optional(payables_release_ratio),
            "combined_drain_ratio": round_optional(combined_drain_ratio),
            "trend_working_capital_drain_change": round_optional(trend_wc_drain),
        },
        "signals": signals,
    }


def evaluate_debt_balance_sheet_leverage(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    rule_cfg: Mapping[str, Any],
    context: Mapping[str, Any],
) -> dict[str, Any]:
    """RULE EVALUATOR. Registered in RULE_EVALUATORS and executed indirectly via evaluate_snapshot()."""
    del rule_cfg, context
    total_debt = snapshot.get("total_debt")
    total_assets = snapshot.get("total_assets")
    stockholders_equity = snapshot.get("stockholders_equity")
    net_debt = snapshot.get("net_debt")

    debt_to_assets = safe_div(total_debt, total_assets)
    debt_to_equity = safe_div(total_debt, stockholders_equity)
    equity_buffer = safe_div(stockholders_equity, total_assets)
    net_debt_to_equity = safe_div(net_debt, stockholders_equity)

    trend_debt_to_assets = None
    if prev is not None:
        prev_ratio = safe_div(prev.get("total_debt"), prev.get("total_assets"))
        trend_debt_to_assets = pct_change(debt_to_assets, prev_ratio)

    score = weighted_mean(
        [
            risk_lower_better(debt_to_assets, 0.35, 0.60),
            risk_lower_better(debt_to_equity, 0.80, 1.80),
            risk_higher_better(equity_buffer, 0.35, 0.20),
            risk_lower_better(net_debt_to_equity, 0.60, 1.50),
            risk_lower_better(trend_debt_to_assets, 0.00, 0.10),
        ],
        [0.30, 0.30, 0.20, 0.10, 0.10],
    )

    signals: list[str] = []
    if debt_to_assets is not None and debt_to_assets > 0.55:
        signals.append("debt load is high relative to assets")
    if debt_to_equity is not None and debt_to_equity > 1.50:
        signals.append("equity buffer against debt is thin")
    if equity_buffer is not None and equity_buffer < 0.25:
        signals.append("balance-sheet equity cushion is weak")
    if trend_debt_to_assets is not None and trend_debt_to_assets > 0.10:
        signals.append("leverage is increasing")

    return {
        "score": score,
        "metrics": {
            "debt_to_assets": round_optional(debt_to_assets),
            "debt_to_equity": round_optional(debt_to_equity),
            "equity_buffer": round_optional(equity_buffer),
            "net_debt_to_equity": round_optional(net_debt_to_equity),
            "trend_debt_to_assets_change": round_optional(trend_debt_to_assets),
        },
        "signals": signals,
    }


def evaluate_debt_cashflow_burden(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    rule_cfg: Mapping[str, Any],
    context: Mapping[str, Any],
) -> dict[str, Any]:
    """RULE EVALUATOR. Registered in RULE_EVALUATORS and executed indirectly via evaluate_snapshot()."""
    del rule_cfg, context
    operating_cash_flow = snapshot.get("operating_cash_flow_runrate")
    free_cash_flow = snapshot.get("free_cash_flow_runrate")
    principal_repayments = snapshot.get("principal_repayments_runrate")

    principal_coverage = safe_div(operating_cash_flow, principal_repayments) if (to_float(principal_repayments) or 0.0) > 0 else None
    fcf_after_principal_ratio = safe_div(free_cash_flow, principal_repayments) if (to_float(principal_repayments) or 0.0) > 0 else None
    principal_share_of_ocf = safe_div(principal_repayments, operating_cash_flow) if (to_float(operating_cash_flow) or 0.0) > 0 else None
    fcf_positive_flag = None if to_float(free_cash_flow) is None else (1.0 if (to_float(free_cash_flow) or 0.0) > 0 else 0.0)

    trend_principal_coverage = None
    if prev is not None:
        prev_coverage = safe_div(prev.get("operating_cash_flow_runrate"), prev.get("principal_repayments_runrate")) if (to_float(prev.get("principal_repayments_runrate")) or 0.0) > 0 else None
        trend_principal_coverage = pct_change(principal_coverage, prev_coverage)

    score = weighted_mean(
        [
            risk_higher_better(principal_coverage, 2.00, 1.00),
            risk_higher_better(fcf_after_principal_ratio, 0.75, 0.00),
            risk_lower_better(principal_share_of_ocf, 0.40, 1.00),
            risk_higher_better(fcf_positive_flag, 1.0, 0.0),
            risk_higher_better(trend_principal_coverage, 0.00, -0.10),
        ],
        [0.35, 0.25, 0.20, 0.10, 0.10],
    )

    signals: list[str] = []
    if principal_coverage is not None and principal_coverage < 1.0:
        signals.append("operating cash flow does not cover scheduled principal")
    if fcf_after_principal_ratio is not None and fcf_after_principal_ratio < 0.0:
        signals.append("free cash flow turns negative after principal demands")
    if principal_share_of_ocf is not None and principal_share_of_ocf > 1.0:
        signals.append("principal repayments consume more than operating cash flow")
    if trend_principal_coverage is not None and trend_principal_coverage < -0.10:
        signals.append("debt-carrying capacity is weakening")

    return {
        "score": score,
        "metrics": {
            "principal_coverage": round_optional(principal_coverage),
            "fcf_after_principal_ratio": round_optional(fcf_after_principal_ratio),
            "principal_share_of_ocf": round_optional(principal_share_of_ocf),
            "free_cash_flow_positive_flag": round_optional(fcf_positive_flag),
            "trend_principal_coverage_change": round_optional(trend_principal_coverage),
        },
        "signals": signals,
    }


def evaluate_debt_interest_coverage_light(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    rule_cfg: Mapping[str, Any],
    context: Mapping[str, Any],
) -> dict[str, Any]:
    """RULE EVALUATOR. Registered in RULE_EVALUATORS and executed indirectly via evaluate_snapshot()."""
    del rule_cfg, context
    ebit = snapshot.get("ebit_runrate")
    interest_expense = snapshot.get("interest_expense_runrate")

    interest_coverage = safe_div(ebit, interest_expense) if (to_float(interest_expense) or 0.0) > 0 else None
    interest_burden = safe_div(interest_expense, ebit) if (to_float(ebit) or 0.0) > 0 else None

    trend_interest_coverage = None
    if prev is not None:
        prev_coverage = safe_div(prev.get("ebit_runrate"), prev.get("interest_expense_runrate")) if (to_float(prev.get("interest_expense_runrate")) or 0.0) > 0 else None
        trend_interest_coverage = pct_change(interest_coverage, prev_coverage)

    score = weighted_mean(
        [
            risk_higher_better(interest_coverage, 5.00, 2.00),
            risk_lower_better(interest_burden, 0.20, 0.50),
            risk_higher_better(trend_interest_coverage, 0.00, -0.10),
        ],
        [0.65, 0.20, 0.15],
    )

    signals: list[str] = []
    if interest_coverage is not None and interest_coverage < 2.5:
        signals.append("interest coverage is thin")
    if interest_burden is not None and interest_burden > 0.40:
        signals.append("interest consumes a large share of operating earnings")
    if trend_interest_coverage is not None and trend_interest_coverage < -0.10:
        signals.append("interest coverage is deteriorating")

    return {
        "score": score,
        "metrics": {
            "interest_coverage": round_optional(interest_coverage),
            "interest_burden": round_optional(interest_burden),
            "trend_interest_coverage_change": round_optional(trend_interest_coverage),
        },
        "signals": signals,
    }


def evaluate_refinancing_maturity_wall(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    rule_cfg: Mapping[str, Any],
    context: Mapping[str, Any],
) -> dict[str, Any]:
    """RULE EVALUATOR. Registered in RULE_EVALUATORS and executed indirectly via evaluate_snapshot()."""
    del rule_cfg, context
    current_debt = snapshot.get("current_debt")
    total_debt = snapshot.get("total_debt")

    current_debt_concentration = safe_div(current_debt, total_debt)
    long_term_funding_share = None if current_debt_concentration is None else 1.0 - current_debt_concentration

    trend_concentration = None
    if prev is not None:
        prev_ratio = safe_div(prev.get("current_debt"), prev.get("total_debt"))
        trend_concentration = pct_change(current_debt_concentration, prev_ratio)

    score = weighted_mean(
        [
            risk_lower_better(current_debt_concentration, 0.20, 0.45),
            risk_higher_better(long_term_funding_share, 0.80, 0.55),
            risk_lower_better(trend_concentration, 0.00, 0.20),
        ],
        [0.55, 0.25, 0.20],
    )

    signals: list[str] = []
    if current_debt_concentration is not None and current_debt_concentration > 0.35:
        signals.append("a large share of debt falls due within the short term")
    if trend_concentration is not None and trend_concentration > 0.15:
        signals.append("the near-term maturity wall is rising")

    return {
        "score": score,
        "metrics": {
            "current_debt_concentration": round_optional(current_debt_concentration),
            "long_term_funding_share": round_optional(long_term_funding_share),
            "trend_concentration_change": round_optional(trend_concentration),
        },
        "signals": signals,
    }


def evaluate_refinancing_liquid_resources_to_current_debt(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    rule_cfg: Mapping[str, Any],
    context: Mapping[str, Any],
) -> dict[str, Any]:
    """RULE EVALUATOR. Registered in RULE_EVALUATORS and executed indirectly via evaluate_snapshot()."""
    del rule_cfg, context
    current_debt = snapshot.get("current_debt")
    liquid_resources = first_known(
        [
            snapshot.get("liquid_resources_short_term"),
            snapshot.get("cash_and_short_term_investments"),
            sum_known([snapshot.get("cash"), snapshot.get("current_marketable_securities")], min_count=1),
        ]
    )
    restricted_cash = snapshot.get("restricted_cash")

    liquid_resources_to_current_debt = safe_div(liquid_resources, current_debt)
    unrestricted_liquid_resources = None
    if to_float(liquid_resources) is not None:
        unrestricted_liquid_resources = (to_float(liquid_resources) or 0.0) - (to_float(restricted_cash) or 0.0)
    unrestricted_liquid_resources_to_current_debt = safe_div(unrestricted_liquid_resources, current_debt)
    restricted_cash_share = safe_div(restricted_cash, liquid_resources)

    trend_liquid_resources = None
    if prev is not None:
        prev_liquid_resources = first_known(
            [
                prev.get("liquid_resources_short_term"),
                prev.get("cash_and_short_term_investments"),
                sum_known([prev.get("cash"), prev.get("current_marketable_securities")], min_count=1),
            ]
        )
        prev_ratio = safe_div(prev_liquid_resources, prev.get("current_debt"))
        trend_liquid_resources = pct_change(liquid_resources_to_current_debt, prev_ratio)

    score = weighted_mean(
        [
            risk_higher_better(liquid_resources_to_current_debt, 1.25, 0.75),
            risk_higher_better(unrestricted_liquid_resources_to_current_debt, 1.10, 0.60),
            risk_lower_better(restricted_cash_share, 0.10, 0.35),
            risk_higher_better(trend_liquid_resources, 0.00, -0.15),
        ],
        [0.40, 0.30, 0.10, 0.20],
    )

    signals: list[str] = []
    if liquid_resources_to_current_debt is not None and liquid_resources_to_current_debt < 1.0:
        signals.append("liquid resources do not fully cover current debt")
    if unrestricted_liquid_resources_to_current_debt is not None and unrestricted_liquid_resources_to_current_debt < 0.75:
        signals.append("usable liquidity is light relative to near-term debt")
    if restricted_cash_share is not None and restricted_cash_share > 0.20:
        signals.append("part of the liquidity buffer may not be freely deployable")
    if trend_liquid_resources is not None and trend_liquid_resources < -0.15:
        signals.append("liquidity support for refinancing is deteriorating")

    return {
        "score": score,
        "metrics": {
            "liquid_resources_to_current_debt": round_optional(liquid_resources_to_current_debt),
            "unrestricted_liquid_resources_to_current_debt": round_optional(unrestricted_liquid_resources_to_current_debt),
            "restricted_cash_share": round_optional(restricted_cash_share),
            "trend_liquid_resources_to_current_debt_change": round_optional(trend_liquid_resources),
        },
        "signals": signals,
    }


def evaluate_refinancing_rollover_dependence(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    rule_cfg: Mapping[str, Any],
    context: Mapping[str, Any],
) -> dict[str, Any]:
    """RULE EVALUATOR. Registered in RULE_EVALUATORS and executed indirectly via evaluate_snapshot()."""
    del rule_cfg, context
    principal_repayments = snapshot.get("principal_repayments_runrate")
    operating_cash_flow = snapshot.get("operating_cash_flow_runrate")
    net_debt_funding = snapshot.get("net_debt_funding_runrate")

    ocf_to_repayments = safe_div(operating_cash_flow, principal_repayments) if (to_float(principal_repayments) or 0.0) > 0 else None
    refinancing_gap_ratio = None
    if (to_float(principal_repayments) or 0.0) > 0:
        refinancing_gap_ratio = safe_div((to_float(principal_repayments) or 0.0) - (to_float(operating_cash_flow) or 0.0), principal_repayments)
    net_debt_funding_to_repayments = safe_div(net_debt_funding, principal_repayments) if (to_float(principal_repayments) or 0.0) > 0 else None

    trend_gap = None
    if prev is not None and (to_float(prev.get("principal_repayments_runrate")) or 0.0) > 0:
        prev_gap = safe_div(
            (to_float(prev.get("principal_repayments_runrate")) or 0.0) - (to_float(prev.get("operating_cash_flow_runrate")) or 0.0),
            prev.get("principal_repayments_runrate"),
        )
        trend_gap = pct_change(refinancing_gap_ratio, prev_gap)

    score = weighted_mean(
        [
            risk_higher_better(ocf_to_repayments, 1.50, 1.00),
            risk_lower_better(refinancing_gap_ratio, 0.00, 0.40),
            risk_lower_better(net_debt_funding_to_repayments, 0.10, 0.60),
            risk_lower_better(trend_gap, 0.00, 0.20),
        ],
        [0.35, 0.30, 0.20, 0.15],
    )

    signals: list[str] = []
    if ocf_to_repayments is not None and ocf_to_repayments < 1.0:
        signals.append("operating cash flow does not cover upcoming repayments")
    if refinancing_gap_ratio is not None and refinancing_gap_ratio > 0.25:
        signals.append("a meaningful share of repayments appears to require refinancing")
    if net_debt_funding_to_repayments is not None and net_debt_funding_to_repayments > 0.50:
        signals.append("debt rollover dependence is high")
    if trend_gap is not None and trend_gap > 0.15:
        signals.append("refinancing gap is widening")

    return {
        "score": score,
        "metrics": {
            "ocf_to_repayments": round_optional(ocf_to_repayments),
            "refinancing_gap_ratio": round_optional(refinancing_gap_ratio),
            "net_debt_funding_to_repayments": round_optional(net_debt_funding_to_repayments),
            "trend_refinancing_gap_change": round_optional(trend_gap),
        },
        "signals": signals,
    }


def evaluate_future_projected_current_ratio(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    rule_cfg: Mapping[str, Any],
    context: Mapping[str, Any],
) -> dict[str, Any]:
    """RULE EVALUATOR. Registered in RULE_EVALUATORS and executed indirectly via evaluate_snapshot()."""
    del snapshot, prev
    thresholds = rule_cfg.get("thresholds", {})
    signal_cfg = rule_cfg.get("signals", {})
    projected = context.get("projected_snapshot") or {}
    projected_current_ratio = ratio_higher_better(projected.get("current_assets"), projected.get("current_liabilities"))
    score = risk_higher_better(projected_current_ratio, thresholds.get("good", 1.15), thresholds.get("bad", 0.90))
    signals: list[str] = []
    if projected_current_ratio is not None and projected_current_ratio < num_or(signal_cfg.get("floor"), 1.0):
        signals.append(str(signal_cfg.get("message", "projected current ratio remains tight")))
    return {
        "score": score,
        "metrics": {"projected_current_ratio": round_optional(projected_current_ratio)},
        "signals": signals,
    }



def evaluate_future_projected_cash_to_current_debt(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    rule_cfg: Mapping[str, Any],
    context: Mapping[str, Any],
) -> dict[str, Any]:
    """RULE EVALUATOR. Registered in RULE_EVALUATORS and executed indirectly via evaluate_snapshot()."""
    del snapshot, prev
    thresholds = rule_cfg.get("thresholds", {})
    signal_cfg = rule_cfg.get("signals", {})
    projected = context.get("projected_snapshot") or {}
    projected_cash_to_current_debt = ratio_higher_better(projected.get("cash"), projected.get("current_debt"))
    score = risk_higher_better(projected_cash_to_current_debt, thresholds.get("good", 1.25), thresholds.get("bad", 0.60))
    signals: list[str] = []
    if projected_cash_to_current_debt is not None and projected_cash_to_current_debt < num_or(signal_cfg.get("floor"), 1.0):
        signals.append(str(signal_cfg.get("message", "projected cash coverage of current debt is weak")))
    return {
        "score": score,
        "metrics": {"projected_cash_to_current_debt": round_optional(projected_cash_to_current_debt)},
        "signals": signals,
    }



def evaluate_future_projected_ocf_to_total_debt(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    rule_cfg: Mapping[str, Any],
    context: Mapping[str, Any],
) -> dict[str, Any]:
    """RULE EVALUATOR. Registered in RULE_EVALUATORS and executed indirectly via evaluate_snapshot()."""
    del snapshot, prev
    thresholds = rule_cfg.get("thresholds", {})
    signal_cfg = rule_cfg.get("signals", {})
    projected = context.get("projected_snapshot") or {}
    projected_ocf_to_debt = ratio_higher_better(projected.get("operating_cash_flow_runrate"), projected.get("total_debt"))
    score = risk_higher_better(projected_ocf_to_debt, thresholds.get("good", 0.45), thresholds.get("bad", 0.15))
    signals: list[str] = []
    if projected_ocf_to_debt is not None and projected_ocf_to_debt < num_or(signal_cfg.get("floor"), 0.25):
        signals.append(str(signal_cfg.get("message", "projected operating cash flow does not de-lever the balance sheet fast enough")))
    return {
        "score": score,
        "metrics": {"projected_ocf_to_total_debt": round_optional(projected_ocf_to_debt)},
        "signals": signals,
    }



def evaluate_future_original_rule(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    rule_cfg: Mapping[str, Any],
    context: Mapping[str, Any],
) -> dict[str, Any]:
    """RULE EVALUATOR. Registered in RULE_EVALUATORS and executed indirectly via evaluate_snapshot()."""
    del snapshot, prev
    thresholds = rule_cfg.get("thresholds", {})
    weights = rule_cfg.get("weights", {})
    signal_cfg = rule_cfg.get("signals", {})

    projected = context.get("projected_snapshot") or {}
    stress_cfg = context.get("stress_config") or {}
    forward_breakpoint = context.get("forward_breakpoint") or {}

    projected_current_ratio = ratio_higher_better(projected.get("current_assets"), projected.get("current_liabilities"))
    projected_cash_to_current_debt = ratio_higher_better(projected.get("cash"), projected.get("current_debt"))
    projected_ocf_to_total_debt = ratio_higher_better(projected.get("operating_cash_flow_runrate"), projected.get("total_debt"))

    breakpoint_shock = to_float(forward_breakpoint.get("breakpoint_shock"))
    breakpoint_resilience = breakpoint_shock
    if breakpoint_resilience is None and forward_breakpoint.get("scenario_table"):
        breakpoint_resilience = num_or(stress_cfg.get("max_shock"), 1.0)

    score = weighted_mean(
        [
            risk_higher_better(
                projected_current_ratio,
                thresholds.get("projected_current_ratio_good", 1.15),
                thresholds.get("projected_current_ratio_bad", 0.90),
            ),
            risk_higher_better(
                projected_cash_to_current_debt,
                thresholds.get("projected_cash_to_current_debt_good", 1.25),
                thresholds.get("projected_cash_to_current_debt_bad", 0.60),
            ),
            risk_higher_better(
                projected_ocf_to_total_debt,
                thresholds.get("projected_ocf_to_total_debt_good", 0.45),
                thresholds.get("projected_ocf_to_total_debt_bad", 0.15),
            ),
            risk_higher_better(
                breakpoint_resilience,
                thresholds.get("breakpoint_resilience_good", 0.35),
                thresholds.get("breakpoint_resilience_bad", 0.10),
            ),
        ],
        [
            num_or(weights.get("projected_current_ratio"), 0.30),
            num_or(weights.get("projected_cash_to_current_debt"), 0.25),
            num_or(weights.get("projected_ocf_to_total_debt"), 0.20),
            num_or(weights.get("breakpoint_resilience"), 0.25),
        ],
    )

    signals: list[str] = []
    if projected_current_ratio is not None and projected_current_ratio < num_or(signal_cfg.get("projected_current_ratio_floor"), 1.0):
        signals.append("projected current ratio remains tight")
    if projected_cash_to_current_debt is not None and projected_cash_to_current_debt < num_or(signal_cfg.get("projected_cash_to_current_debt_floor"), 1.0):
        signals.append("projected cash coverage of current debt is weak")
    if projected_ocf_to_total_debt is not None and projected_ocf_to_total_debt < num_or(signal_cfg.get("projected_ocf_to_total_debt_floor"), 0.25):
        signals.append("projected operating cash flow does not de-lever the balance sheet fast enough")
    if breakpoint_resilience is not None and breakpoint_resilience < num_or(signal_cfg.get("breakpoint_resilience_floor"), 0.15):
        signals.append("stress breakpoint arrives quickly")
    breaches = forward_breakpoint.get("breaches") or []
    if breaches and breakpoint_shock is not None:
        signals.append(f"first stress breach appears at {round_optional(breakpoint_shock * 100.0, 1)}% shock")

    return {
        "score": score,
        "metrics": {
            "projected_current_ratio": round_optional(projected_current_ratio),
            "projected_cash_to_current_debt": round_optional(projected_cash_to_current_debt),
            "projected_ocf_to_total_debt": round_optional(projected_ocf_to_total_debt),
            "breakpoint_shock": round_optional(breakpoint_shock),
        },
        "signals": signals,
    }


def evaluate_future_breakpoint_resilience(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    rule_cfg: Mapping[str, Any],
    context: Mapping[str, Any],
) -> dict[str, Any]:
    """RULE EVALUATOR. Registered in RULE_EVALUATORS and executed indirectly via evaluate_snapshot()."""
    del snapshot, prev
    thresholds = rule_cfg.get("thresholds", {})
    signal_cfg = rule_cfg.get("signals", {})
    stress_cfg = context.get("stress_config") or {}
    forward_breakpoint = context.get("forward_breakpoint") or {}
    breakpoint_shock = to_float(forward_breakpoint.get("breakpoint_shock"))
    resilience = breakpoint_shock
    if resilience is None and forward_breakpoint.get("scenario_table"):
        resilience = num_or(stress_cfg.get("max_shock"), 1.0)
    score = risk_higher_better(resilience, thresholds.get("good", 0.35), thresholds.get("bad", 0.10))
    signals: list[str] = []
    if resilience is not None and resilience < num_or(signal_cfg.get("floor"), 0.15):
        signals.append(str(signal_cfg.get("message", "stress breakpoint arrives quickly")))
    breaches = forward_breakpoint.get("breaches") or []
    if breaches and breakpoint_shock is not None:
        signals.append(f"first stress breach appears at {round_optional(breakpoint_shock * 100.0, 1)}% shock")
    return {
        "score": score,
        "metrics": {"breakpoint_shock": round_optional(breakpoint_shock)},
        "signals": signals,
    }


RULE_EVALUATORS: dict[str, RuleEvaluator] = {
    "single_metric": evaluate_single_metric_rule,
    "rule_1_liquidity": evaluate_liquidity_original_rule,
    "liquidity_original_rule": evaluate_liquidity_original_rule,
    "liquidity_cash_coverage": evaluate_single_metric_rule,
    "liquidity_liquid_coverage": evaluate_single_metric_rule,
    "liquidity_current_ratio": evaluate_single_metric_rule,
    "liquidity_working_capital_ratio": evaluate_single_metric_rule,
    "liquidity_short_term_funding_dependence": evaluate_single_metric_rule,
    "liquidity_trend": evaluate_liquidity_trend,
    "rule_5_liquidity_working_capital_core": evaluate_liquidity_working_capital_core,
    "rule_6_liquidity_inventory_pressure": evaluate_liquidity_inventory_pressure,
    "rule_7_liquidity_cash_generation": evaluate_liquidity_cash_generation,
    "rule_8_liquidity_working_capital_drain": evaluate_liquidity_working_capital_drain,
    "rule_2_debt_service": evaluate_debt_original_rule,
    "debt_original_rule": evaluate_debt_original_rule,
    "debt_interest_coverage": evaluate_single_metric_rule,
    "debt_ocf_to_total_debt": evaluate_single_metric_rule,
    "debt_dscr_proxy": evaluate_single_metric_rule,
    "debt_service_burden": evaluate_single_metric_rule,
    "debt_principal_burden": evaluate_single_metric_rule,
    "debt_trend_ocf_to_debt": evaluate_debt_trend_ocf_to_debt,
    "rule_9_debt_balance_sheet_leverage": evaluate_debt_balance_sheet_leverage,
    "rule_10_debt_cashflow_burden": evaluate_debt_cashflow_burden,
    "rule_11_debt_interest_coverage_light": evaluate_debt_interest_coverage_light,
    "rule_3_refinancing": evaluate_refinancing_original_rule,
    "refinancing_original_rule": evaluate_refinancing_original_rule,
    "refinancing_current_debt_concentration": evaluate_single_metric_rule,
    "refinancing_cash_to_current_debt": evaluate_single_metric_rule,
    "refinancing_liquid_to_current_debt": evaluate_single_metric_rule,
    "refinancing_trend": evaluate_refinancing_trend,
    "rule_12_refinancing_maturity_wall": evaluate_refinancing_maturity_wall,
    "rule_13_refinancing_liquid_resources_to_current_debt": evaluate_refinancing_liquid_resources_to_current_debt,
    "rule_14_refinancing_rollover_dependence": evaluate_refinancing_rollover_dependence,
    "future_original_rule": evaluate_future_original_rule,
    "future_projected_current_ratio": evaluate_single_metric_rule,
    "future_projected_cash_to_current_debt": evaluate_single_metric_rule,
    "future_projected_ocf_to_total_debt": evaluate_single_metric_rule,
    "future_breakpoint_resilience": evaluate_future_breakpoint_resilience,
}



def get_rule_store(config: Optional[Mapping[str, Any]] = None) -> dict[str, Mapping[str, Any]]:
    """PUBLIC API. Returns the active configured rule definitions used by evaluate_snapshot(), tooling, and tests."""
    cfg = config or get_rule_config()
    raw_store = cfg.get("rule_store", {})
    if not isinstance(raw_store, Mapping):
        return {}
    return {str(rule_id): rule_cfg for rule_id, rule_cfg in raw_store.items() if isinstance(rule_cfg, Mapping)}



def get_active_categories(config: Mapping[str, Any]) -> list[str]:
    """INTERNAL HELPER. Derives ordered active categories from enabled rules instead of a fixed tuple."""
    rule_store = get_rule_store(config)
    present = {
        str(rule_cfg.get("category"))
        for rule_cfg in rule_store.values()
        if is_rule_enabled(rule_cfg) and rule_cfg.get("category")
    }
    raw_order = config.get("category_order", [])
    ordered = [str(category) for category in raw_order if str(category) in present]
    extras = sorted(present - set(ordered))
    return ordered + extras



def iter_rule_definitions_for_category(category: str, config: Mapping[str, Any]) -> list[tuple[str, Mapping[str, Any]]]:
    """INTERNAL HELPER. Filters the active rule store down to one category for evaluate_snapshot()."""
    rule_store = get_rule_store(config)
    return [
        (rule_id, rule_cfg)
        for rule_id, rule_cfg in rule_store.items()
        if is_rule_enabled(rule_cfg) and rule_cfg.get("category") == category
    ]



def build_projection_basis(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]] = None,
    history: Optional[Sequence[Mapping[str, Any]]] = None,
) -> list[Mapping[str, Any]]:
    """INTERNAL HELPER. Collects ordered history for projection and stress calculations."""
    basis = [enrich_snapshot(item) for item in (history or [])]
    if not basis and prev is not None:
        basis.append(enrich_snapshot(prev))
    basis.append(enrich_snapshot(snapshot))
    return sorted(
        basis,
        key=lambda item: (
            item.get("report_date") is None,
            item.get("report_date"),
            item.get("year") or 0,
        ),
    )



def project_next_period(history: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """PUBLIC API. Projects the next period snapshot from recent history for future-looking analysis."""
    if not history:
        return {}
    ordered = sorted(history, key=lambda item: (item.get("report_date") is None, item.get("report_date"), item.get("year") or 0))
    projected = {field: linear_project([item.get(field) for item in ordered], steps_ahead=1) for field in FORECAST_FIELDS}

    if projected.get("current_assets") is not None and projected.get("cash") is not None:
        projected["current_assets"] = max(projected["current_assets"], projected["cash"])
    if projected.get("total_debt") is not None and projected.get("current_debt") is not None:
        projected["total_debt"] = max(projected["total_debt"], projected["current_debt"])
    if projected.get("current_assets") is not None and projected.get("current_liabilities") is not None:
        projected["working_capital_used"] = to_float(projected["current_assets"]) - to_float(projected["current_liabilities"])

    last = ordered[-1]
    next_year = (last.get("year") or 0) + 1 if last.get("year") is not None else None
    projected["year"] = next_year
    projected["report_date"] = next_year
    projected["form"] = "projected"
    return enrich_snapshot(projected)



def apply_stress(snapshot: Mapping[str, Any], shock: float) -> dict[str, Any]:
    """PUBLIC API. Applies a proportional stress shock to a snapshot for breakpoint analysis and notebooks."""
    stressed = enrich_snapshot(snapshot)
    for field in STRESS_DOWN_FIELDS:
        value = to_float(stressed.get(field))
        if value is not None:
            stressed[field] = value * (1.0 - shock)
    for field in STRESS_UP_FIELDS:
        value = to_float(stressed.get(field))
        if value is not None:
            stressed[field] = value * (1.0 + shock)
    if to_float(stressed.get("current_assets")) is not None and to_float(stressed.get("current_liabilities")) is not None:
        stressed["working_capital_used"] = to_float(stressed["current_assets"]) - to_float(stressed["current_liabilities"])
    return enrich_snapshot(stressed)



def build_evaluation_context(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    history: Optional[Sequence[Mapping[str, Any]]],
    config: Mapping[str, Any],
    *,
    include_future: bool,
) -> dict[str, Any]:
    """INTERNAL HELPER. Builds projection and stress context consumed by rule evaluation."""
    projection_window = int(num_or(config.get("projection_window"), 6.0))
    basis = build_projection_basis(snapshot, prev=prev, history=history)
    projection_basis = basis[-projection_window:]
    history_depth = len(projection_basis)
    projected = project_next_period(projection_basis) if projection_basis else {}

    projection_status_code = "ok"
    projection_status_label = "OK"
    if history_depth < 2:
        projection_status_code = "insufficient_history"
        projection_status_label = "Insufficient history"
    if not projected:
        projection_status_code = "projection_unavailable"
        projection_status_label = "Projection unavailable"

    forward_breakpoint: dict[str, Any] = {"breakpoint_shock": None, "breaches": [], "scenario_table": []}
    if include_future and projected:
        forward_breakpoint = find_stress_breakpoint(projected, rule_config=config, include_future=False)

    forward_payload = {
        "projection_basis": "linear regression on recent history with proportional stress shocks in 5% steps",
        "projection_basis_years": [item.get("year") for item in projection_basis],
        "projected_snapshot": projected,
        "breakpoint_shock": forward_breakpoint.get("breakpoint_shock"),
        "breaches": forward_breakpoint.get("breaches"),
        "scenario_table": forward_breakpoint.get("scenario_table"),
        "status_code": projection_status_code,
        "status_label": projection_status_label,
        "history_depth": history_depth,
    }
    return {
        "projection_basis": projection_basis,
        "history_depth": history_depth,
        "projected_snapshot": projected,
        "projection_status_code": projection_status_code,
        "projection_status_label": projection_status_label,
        "forward_breakpoint": forward_breakpoint,
        "forward_payload": forward_payload,
        "stress_config": config.get("stress", {}),
    }



def evaluate_named_rule(
    rule_id: str,
    rule_cfg: Mapping[str, Any],
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]],
    context: Mapping[str, Any],
) -> dict[str, Any]:
    """INTERNAL HELPER. Dispatches one configured rule with missing-input handling during evaluate_snapshot()."""
    resolved_rule_cfg = resolve_rule_definition(rule_id, rule_cfg)
    evaluator_name = resolve_evaluator_name(rule_id, resolved_rule_cfg)
    evaluator = RULE_EVALUATORS.get(evaluator_name)
    missing_inputs = build_missing_inputs(
        snapshot,
        prev,
        required_inputs=list_required_inputs(resolved_rule_cfg),
        required_previous_inputs=list_required_previous_inputs(resolved_rule_cfg),
    )
    if evaluator is None:
        return build_rule_output(
            rule_id=rule_id,
            rule_cfg=resolved_rule_cfg,
            score=None,
            metrics={},
            signals=[f"missing evaluator for {evaluator_name}"],
            missing_inputs=missing_inputs,
        )
    if missing_inputs:
        return build_rule_output(
            rule_id=rule_id,
            rule_cfg=resolved_rule_cfg,
            score=None,
            metrics={},
            signals=[],
            missing_inputs=missing_inputs,
        )
    raw_result = evaluator(snapshot, prev, resolved_rule_cfg, context)
    return build_rule_output(
        rule_id=rule_id,
        rule_cfg=resolved_rule_cfg,
        score=to_float(raw_result.get("score")),
        metrics=raw_result.get("metrics") or {},
        signals=raw_result.get("signals") or [],
        missing_inputs=missing_inputs,
    )



def evaluate_snapshot(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]] = None,
    *,
    history: Optional[Sequence[Mapping[str, Any]]] = None,
    rule_config: Optional[Mapping[str, Any]] = None,
    include_future: bool = True,
) -> dict[str, Any]:
    """PUBLIC API. Main M4 rule-engine entrypoint used by notebooks, tests, and build_m4_company_year_analysis()."""
    config = rule_config or get_rule_config()
    normalized_snapshot = enrich_snapshot(snapshot)
    normalized_prev = enrich_snapshot(prev) if prev is not None else None
    normalized_history = [enrich_snapshot(item) for item in history] if history else None
    categories = get_active_categories(config)
    if not include_future:
        categories = [category for category in categories if category != "future_looking"]

    context = build_evaluation_context(normalized_snapshot, normalized_prev, normalized_history, config, include_future=include_future)
    category_results: dict[str, dict[str, Any]] = {}
    all_rule_results: list[dict[str, Any]] = []

    for category in categories:
        rule_results = [
            evaluate_named_rule(rule_id, rule_cfg, normalized_snapshot, normalized_prev, context)
            for rule_id, rule_cfg in iter_rule_definitions_for_category(category, config)
        ]
        category_results[category] = build_category_result(category, rule_results, config)
        all_rule_results.extend(rule_results)

    composite = build_composite_from_rules(all_rule_results, category_results, config)
    config_version = get_rule_config_version(config)
    result = {
        "report_date": normalized_snapshot.get("report_date"),
        "form": normalized_snapshot.get("form"),
        **{category_result_key(category, config): category_results[category] for category in categories},
        "rule_5_composite": composite,
        "rule_config_version": config_version,
    }
    if include_future:
        result["rule_5_forward_stress_projection"] = context["forward_payload"]
    result["rule_2_debt_service"] = result.get("rule_2_debt")
    result["rule_4_composite"] = composite
    return result



def get_category_result(
    evaluation: Mapping[str, Any],
    category: str,
    config: Mapping[str, Any],
) -> Mapping[str, Any]:
    """INTERNAL HELPER. Reads a category block or synthesizes an empty one for compat wrappers."""
    result_key = category_result_key(category, config)
    result = evaluation.get(result_key)
    if isinstance(result, Mapping):
        return result
    return build_category_result(category, [], config)



def rule1_liquidity(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]] = None,
    *,
    history: Optional[Sequence[Mapping[str, Any]]] = None,
    config: Optional[Mapping[str, Any]] = None,
) -> dict[str, Any]:
    """COMPAT WRAPPER. Public single-category helper that returns the liquidity block from evaluate_snapshot()."""
    active_config = config or get_rule_config()
    evaluation = evaluate_snapshot(snapshot, prev=prev, history=history, rule_config=active_config)
    return dict(get_category_result(evaluation, "liquidity", active_config))



def rule2_debt(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]] = None,
    *,
    history: Optional[Sequence[Mapping[str, Any]]] = None,
    config: Optional[Mapping[str, Any]] = None,
) -> dict[str, Any]:
    """COMPAT WRAPPER. Public single-category helper that returns the debt block from evaluate_snapshot()."""
    active_config = config or get_rule_config()
    evaluation = evaluate_snapshot(snapshot, prev=prev, history=history, rule_config=active_config)
    return dict(get_category_result(evaluation, "debt", active_config))



def rule2_debt_service(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]] = None,
    *,
    history: Optional[Sequence[Mapping[str, Any]]] = None,
    config: Optional[Mapping[str, Any]] = None,
) -> dict[str, Any]:
    """COMPAT WRAPPER. Public alias that returns the debt block from evaluate_snapshot()."""
    return rule2_debt(snapshot, prev=prev, history=history, config=config)



def rule3_refinancing(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]] = None,
    *,
    history: Optional[Sequence[Mapping[str, Any]]] = None,
    config: Optional[Mapping[str, Any]] = None,
) -> dict[str, Any]:
    """COMPAT WRAPPER. Public single-category helper that returns the refinancing block from evaluate_snapshot()."""
    active_config = config or get_rule_config()
    evaluation = evaluate_snapshot(snapshot, prev=prev, history=history, rule_config=active_config)
    return dict(get_category_result(evaluation, "refinancing", active_config))



def rule4_future_looking(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]] = None,
    *,
    history: Optional[Sequence[Mapping[str, Any]]] = None,
    config: Optional[Mapping[str, Any]] = None,
) -> dict[str, Any]:
    """COMPAT WRAPPER. Public single-category helper that returns the future-looking block from evaluate_snapshot()."""
    active_config = config or get_rule_config()
    evaluation = evaluate_snapshot(snapshot, prev=prev, history=history, rule_config=active_config)
    return dict(get_category_result(evaluation, "future_looking", active_config))



def rule5_composite(
    snapshot: Mapping[str, Any],
    prev: Optional[Mapping[str, Any]] = None,
    *,
    history: Optional[Sequence[Mapping[str, Any]]] = None,
    config: Optional[Mapping[str, Any]] = None,
) -> dict[str, Any]:
    """COMPAT WRAPPER. Public helper that returns the active composite result from evaluate_snapshot()."""
    return evaluate_snapshot(snapshot, prev=prev, history=history, rule_config=config)["rule_5_composite"]



def rule4_composite(
    rule1_or_snapshot: Mapping[str, Any],
    rule2: Optional[Mapping[str, Any]] = None,
    rule3: Optional[Mapping[str, Any]] = None,
    rule4: Optional[Mapping[str, Any]] = None,
    *,
    config: Optional[Mapping[str, Any]] = None,
) -> dict[str, Any]:
    """COMPAT WRAPPER. Public compatibility alias for the composite result from evaluate_snapshot()."""
    if rule2 is None and rule3 is None and rule4 is None:
        return rule5_composite(rule1_or_snapshot, config=config)

    category_results = [item for item in (rule1_or_snapshot, rule2, rule3, rule4) if isinstance(item, Mapping)]
    rule_results: list[Mapping[str, Any]] = []
    for item in category_results:
        rules = item.get("rules")
        if isinstance(rules, Sequence):
            rule_results.extend(rule for rule in rules if isinstance(rule, Mapping))
        else:
            rule_results.append(item)
    category_scores = {
        str(item.get("category") or item.get("category_label") or f"category_{index}"): item
        for index, item in enumerate(category_results)
    }
    return build_composite_from_rules(rule_results, category_scores, config or get_rule_config())



def find_stress_breakpoint(
    projected: Mapping[str, Any],
    *,
    step: Optional[float] = None,
    max_shock: Optional[float] = None,
    rule_config: Optional[Mapping[str, Any]] = None,
    include_future: bool = False,
) -> dict[str, Any]:
    """PUBLIC API. Searches stress scenarios for the first breach point used by tests and future-looking workflows."""
    config = rule_config or get_rule_config()
    normalized_projected = enrich_snapshot(projected)
    stress_cfg = config.get("stress", {})
    shock_step = step if step is not None else num_or(stress_cfg.get("step"), 0.05)
    shock_limit = max_shock if max_shock is not None else num_or(stress_cfg.get("max_shock"), 1.0)
    score_breach = num_or(stress_cfg.get("score_breach"), 70.0)
    cash_to_current_debt_floor = num_or(stress_cfg.get("cash_to_current_debt_floor"), 1.0)
    interest_coverage_floor = num_or(stress_cfg.get("interest_coverage_floor"), 2.0)
    dscr_proxy_floor = num_or(stress_cfg.get("dscr_proxy_floor"), 1.2)

    scenario_rows: list[dict[str, Any]] = []
    last_evaluation: Optional[dict[str, Any]] = None
    shock = 0.0
    while shock <= shock_limit + 1e-9:
        stressed = apply_stress(normalized_projected, shock)
        last_evaluation = evaluate_snapshot(stressed, prev=None, history=[normalized_projected], rule_config=config, include_future=include_future)
        liquidity = get_category_result(last_evaluation, "liquidity", config)
        debt = get_category_result(last_evaluation, "debt", config)
        refinancing = get_category_result(last_evaluation, "refinancing", config)
        composite = last_evaluation["rule_5_composite"]

        current_ratio = liquidity["metrics"].get("current_ratio")
        cash_to_current_debt = refinancing["metrics"].get("cash_to_current_debt")
        interest_coverage = debt["metrics"].get("interest_coverage")
        dscr_proxy = debt["metrics"].get("dscr_proxy")

        breached: list[str] = []
        if to_float(liquidity.get("score")) is not None and to_float(liquidity.get("score")) >= score_breach:
            breached.append("liquidity_score>=70")
        if to_float(debt.get("score")) is not None and to_float(debt.get("score")) >= score_breach:
            breached.append("debt_score>=70")
        if to_float(refinancing.get("score")) is not None and to_float(refinancing.get("score")) >= score_breach:
            breached.append("refinancing_score>=70")
        if to_float(composite.get("score")) is not None and to_float(composite.get("score")) >= score_breach:
            breached.append("composite_score>=70")
        if to_float(cash_to_current_debt) is not None and to_float(cash_to_current_debt) < cash_to_current_debt_floor:
            breached.append("cash_to_current_debt<1.0")
        if to_float(interest_coverage) is not None and to_float(interest_coverage) < interest_coverage_floor:
            breached.append("interest_coverage<2.0")
        if to_float(dscr_proxy) is not None and to_float(dscr_proxy) < dscr_proxy_floor:
            breached.append("dscr_proxy<1.2")

        scenario_rows.append(
            {
                "shock": round(shock, 4),
                "liquidity_score": liquidity.get("score"),
                "debt_score": debt.get("score"),
                "refinancing_score": refinancing.get("score"),
                "composite_score": composite.get("score"),
                "rule1_score": liquidity.get("score"),
                "rule2_score": debt.get("score"),
                "rule3_score": refinancing.get("score"),
                "current_ratio": current_ratio,
                "cash_to_current_debt": cash_to_current_debt,
                "interest_coverage": interest_coverage,
                "dscr_proxy": dscr_proxy,
                "breached": breached,
            }
        )
        if breached:
            return {
                "breakpoint_shock": round(shock, 4),
                "breaches": breached,
                "scenario_table": scenario_rows,
            }
        shock = round(shock + shock_step, 10)
    return {
        "breakpoint_shock": None,
        "breaches": [],
        "scenario_table": scenario_rows,
        "last_evaluation": last_evaluation,
    }



def build_confidence_score(
    snapshot: Mapping[str, Any],
    evaluation: Mapping[str, Any],
    *,
    history_depth: int,
    normalized_coverage: Optional[float] = None,
) -> int:
    """PUBLIC API. Builds the confidence score used by build_m4_company_year_analysis()."""
    normalized_snapshot = enrich_snapshot(snapshot)
    feature_completeness = normalized_coverage
    if feature_completeness is None:
        feature_completeness = round(sum(1 for field in CORE_M4_FIELDS if normalized_snapshot.get(field) is not None) * 100.0 / len(CORE_M4_FIELDS), 2)

    category_results = iter_category_results(evaluation)
    rule_coverage_values = [to_float(result.get("coverage_score")) for _, result in category_results]
    rule_coverage_values.append(to_float(evaluation.get("rule_5_composite", {}).get("coverage_score")))
    rule_coverage_values.append(100.0 if history_depth >= 2 else 35.0)
    rule_coverage = weighted_mean(rule_coverage_values, [1.0] * len(rule_coverage_values))
    history_score = min(100.0, 20.0 * max(history_depth, 1))
    confidence = weighted_mean([feature_completeness, rule_coverage, history_score], [0.55, 0.30, 0.15])
    return int(round(confidence or 0.0))



def iter_category_results(evaluation: Mapping[str, Any]) -> list[tuple[str, Mapping[str, Any]]]:
    """INTERNAL HELPER. Scans category result blocks from an evaluation payload."""
    category_results: list[tuple[str, Mapping[str, Any]]] = []
    for result_key, result in evaluation.items():
        if not isinstance(result, Mapping):
            continue
        rules = result.get("rules")
        category = result.get("category")
        if not isinstance(category, str):
            continue
        if not isinstance(rules, Sequence) or isinstance(rules, (str, bytes)):
            continue
        category_results.append((str(result_key), result))
    return category_results



def build_top_risk_drivers(analysis_payload: Mapping[str, Any]) -> list[dict[str, str]]:
    """PUBLIC API. Derives top driver labels and messages from the analysis payload."""
    candidates: list[dict[str, Any]] = []

    def add_candidate(*, label: str, value: str, score: float, priority: int) -> None:
        if not value:
            return
        candidates.append({"label": label, "value": value, "score": score, "priority": priority})

    for _, category_result in iter_category_results(analysis_payload):
        score = to_float(category_result.get("score"))
        if score is None:
            continue
        category_label = str(category_result.get("category_label") or category_result.get("category") or "Category")
        category_signals = [
            str(signal)
            for signal in dedupe_preserve_order([str(signal) for signal in category_result.get("signals") or [] if signal not in (None, "")])
        ]
        if category_signals:
            for signal in category_signals:
                add_candidate(label=category_label, value=signal, score=score, priority=0)
        else:
            add_candidate(label=category_label, value=f"score {round(score)}", score=score, priority=1)

        for rule in category_result.get("rules") or []:
            rule_score = to_float(rule.get("score"))
            if rule_score is None:
                continue
            rule_label = str(rule.get("label") or category_label)
            rule_signals = [
                str(signal)
                for signal in dedupe_preserve_order([str(signal) for signal in rule.get("signals") or [] if signal not in (None, "")])
            ]
            if rule_signals:
                for signal in rule_signals:
                    add_candidate(label=rule_label, value=signal, score=rule_score, priority=2)
            else:
                add_candidate(label=rule_label, value=f"score {round(rule_score)}", score=rule_score, priority=3)

    candidates.sort(key=lambda item: (-item["score"], item["priority"]))

    drivers: list[dict[str, str]] = []
    seen_values: set[str] = set()
    for candidate in candidates:
        value = str(candidate["value"])
        if value in seen_values:
            continue
        seen_values.add(value)
        drivers.append({"label": str(candidate["label"]), "value": value})
        if len(drivers) == 6:
            break
    return drivers



def build_reason_tags(metric_row: Mapping[str, Any]) -> list[dict[str, str]]:
    """PUBLIC API. Builds compact label-value tags for insight and UI payloads."""
    tags: list[dict[str, str]] = []

    def append_tag(label: str, value: Optional[str]) -> None:
        if value in (None, ""):
            return
        tags.append({"label": label, "value": value})

    if metric_row.get("current_ratio") is not None:
        append_tag("Current ratio", f'{round_optional(metric_row["current_ratio"], 2)}')
    if metric_row.get("leverage") is not None:
        append_tag("Leverage", f'{round_optional(metric_row["leverage"], 2)}')
    if metric_row.get("intangible_ratio") is not None:
        append_tag("Intangibles", f'{round(metric_row["intangible_ratio"] * 100)}%')
    if metric_row.get("data_coverage") is not None:
        append_tag("Data coverage", f'{round_optional(metric_row["data_coverage"], 2)}%')
    if metric_row.get("confidence_score") is not None:
        append_tag("Confidence", f'{metric_row["confidence_score"]}%')
    if metric_row.get("projection_status_label") is not None:
        append_tag("Projection", str(metric_row["projection_status_label"]))
    if metric_row.get("fragility_score") is not None:
        append_tag("Fragility", str(metric_row["fragility_score"]))
    if metric_row.get("total_debt") is not None:
        append_tag("Total debt", f'{round_optional(metric_row["total_debt"], 2)}')
    return tags[:6]



def build_data_quality_summary(metric_row: Mapping[str, Any]) -> dict[str, Any]:
    """PUBLIC API. Builds the data-quality summary attached to analysis and insight rows."""
    coverage_pct = to_float(metric_row.get("data_coverage"))
    missing_fields = metric_row.get("missing_fields") or []

    summary: Optional[str]
    if coverage_pct is None:
        summary = None
    elif missing_fields:
        preview = ", ".join(missing_fields[:6])
        remainder = len(missing_fields) - 6
        suffix = f", +{remainder} more" if remainder > 0 else ""
        summary = f"Data coverage {round_optional(coverage_pct, 2)}%; missing: {preview}{suffix}"
    else:
        summary = f"Data coverage {round_optional(coverage_pct, 2)}%; no missing fields"

    return {
        "summary": summary,
        "data_coverage": round_optional(coverage_pct, 2),
        "missing_fields": missing_fields,
    }



def build_m4_company_year_analysis(
    *,
    company_id: str,
    year: int,
    normalized_snapshot: Mapping[str, Any],
    history: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """PUBLIC API. Builds metric_row, insight_row, and analysis_payload for notebooks, services, and artifact persistence."""
    rule_config = get_rule_config()
    rule_config_version = get_rule_config_version(rule_config)
    ordered_history = sorted((enrich_snapshot(item) for item in history), key=lambda item: item.get("year") or 0)
    current_snapshot = enrich_snapshot(normalized_snapshot)
    current_snapshot.setdefault("year", year)
    current_snapshot.setdefault("report_date", year)
    current_snapshot.setdefault("form", "annual")

    previous = ordered_history[-1] if ordered_history else None
    evaluation = evaluate_snapshot(current_snapshot, prev=previous, history=ordered_history, rule_config=rule_config)
    forward_projection = evaluation.get("rule_5_forward_stress_projection", {})

    total_debt = to_float(current_snapshot.get("total_debt"))
    if total_debt is None:
        total_debt = sum_known([current_snapshot.get("short_term_debt"), current_snapshot.get("long_term_debt")], min_count=1)

    current_ratio = safe_div(current_snapshot.get("current_assets"), current_snapshot.get("current_liabilities"))
    leverage = safe_div(current_snapshot.get("liabilities"), current_snapshot.get("assets"))
    intangible_ratio = safe_div(current_snapshot.get("intangibles"), current_snapshot.get("assets"))

    previous_current_ratio = safe_div(previous.get("current_assets"), previous.get("current_liabilities")) if previous else None
    comparative_metrics = {
        "asset_bucket": classify_asset_bucket(current_snapshot.get("assets")),
        "short_term_debt_change": round_optional(pct_change(current_snapshot.get("short_term_debt"), previous.get("short_term_debt")) if previous else None),
        "liquidity_compression": round_optional(pct_change(current_ratio, previous_current_ratio) if previous else None),
        "intangible_share": round_optional(intangible_ratio),
        "leverage_share": round_optional(leverage),
        "selected_market_filtered_count": None,
    }

    normalized_coverage = to_float(current_snapshot.get("coverage_score"))
    if normalized_coverage is None:
        normalized_coverage = round(sum(1 for field in CORE_M4_FIELDS if current_snapshot.get(field) is not None) * 100.0 / len(CORE_M4_FIELDS), 2)
    confidence_score_value = build_confidence_score(
        current_snapshot,
        evaluation,
        history_depth=int(to_float(forward_projection.get("history_depth")) or 1),
        normalized_coverage=normalized_coverage,
    )
    fragility_score_value = int(round(to_float(evaluation["rule_5_composite"].get("score")) or 0.0))

    analysis_payload = {
        **evaluation,
        "rule_config_version": rule_config_version,
    }

    metric_row = {
        "company_id": company_id,
        "year": year,
        "assets": to_float(current_snapshot.get("assets")) or 0.0,
        "liabilities": to_float(current_snapshot.get("liabilities")),
        "equity": to_float(current_snapshot.get("equity")),
        "fragility_score": fragility_score_value,
        "confidence_score": confidence_score_value,
        "leverage": round_optional(leverage),
        "current_ratio": round_optional(current_ratio),
        "intangible_ratio": round_optional(intangible_ratio),
        "short_term_debt": ensure_positive(current_snapshot.get("short_term_debt")),
        "long_term_debt": ensure_positive(current_snapshot.get("long_term_debt")),
        "total_debt": total_debt,
        "payables": to_float(current_snapshot.get("payables")),
        "deferred_items": to_float(current_snapshot.get("deferred_items")),
        "other_liabilities": to_float(current_snapshot.get("other_liabilities")),
        "data_coverage": normalized_coverage,
        "missing_fields": sorted(field for field in CORE_M4_FIELDS if current_snapshot.get(field) is None),
        "comparative_metrics": comparative_metrics,
        "rule_config_version": rule_config_version,
        "projection_status_code": forward_projection.get("status_code"),
        "projection_status_label": forward_projection.get("status_label"),
        "analysis_payload": analysis_payload,
    }

    data_quality = build_data_quality_summary(metric_row)
    analysis_payload["data_quality"] = data_quality

    summary_bits = build_top_risk_drivers(analysis_payload)
    summary_drivers = summary_bits[:3]
    summary = " | ".join(driver["value"] for driver in summary_drivers) if summary_drivers else "Partial data available; monitoring balance-sheet fragility with missing-field tolerance."

    return {
        "metric_row": metric_row,
        "insight_row": {
            "company_id": company_id,
            "year": year,
            "summary": summary,
            "ai_explanation": summary,
            "risk_level": risk_level(fragility_score_value),
            "risk_state": risk_state(fragility_score_value),
            "confidence_level": confidence_level(confidence_score_value),
            "reason_tags": build_reason_tags(metric_row),
            "top_risk_drivers": summary_bits,
            "data_quality": data_quality,
        },
        "analysis_payload": analysis_payload,
    }



def build_snapshot_payload(metric_row: Mapping[str, Any]) -> dict[str, Any]:
    """PUBLIC API. Converts metric rows into the snapshot shape expected by downstream adapters."""
    return {
        "year": metric_row["year"],
        "assets": metric_row["assets"],
        "liabilities": metric_row.get("liabilities"),
        "equity": metric_row.get("equity"),
        "fragility": metric_row["fragility_score"],
        "fragilityScore": metric_row["fragility_score"],
        "confidence": metric_row["confidence_score"],
        "confidenceScore": metric_row["confidence_score"],
        "leverage": metric_row.get("leverage"),
        "currentRatio": metric_row.get("current_ratio"),
        "intangibleRatio": metric_row.get("intangible_ratio"),
        "shortTermDebt": metric_row.get("short_term_debt"),
        "longTermDebt": metric_row.get("long_term_debt"),
        "totalDebt": metric_row.get("total_debt"),
        "payables": metric_row.get("payables"),
        "deferredItems": metric_row.get("deferred_items"),
        "otherLiabilities": metric_row.get("other_liabilities"),
    }



def build_history_point(metric_row: Mapping[str, Any]) -> dict[str, Any]:
    """PUBLIC API. Converts metric rows into lightweight history points for company trend views."""
    return {
        "year": metric_row["year"],
        "fragility": metric_row["fragility_score"],
        "confidence": metric_row["confidence_score"],
        "assets": metric_row["assets"],
        "totalDebt": metric_row.get("total_debt") or 0.0,
        "currentRatio": metric_row.get("current_ratio") or 0.0,
        "leverage": metric_row.get("leverage") or 0.0,
    }



def filter_company_analysis_rows(
    rows: Sequence[Mapping[str, Any]],
    *,
    search: str = "",
    sector: str = "All Industries",
    asset: str = "All Sizes",
    fragility_min: int = 0,
    country_id: Optional[str] = None,
    sort: str = "fragility_desc",
) -> list[dict[str, Any]]:
    """PUBLIC API. Filters analyzed company rows for dashboard and service query flows."""
    search_term = search.strip().lower()
    filtered: list[dict[str, Any]] = []
    for row in rows:
        company = row["company"]
        metric = row["metric_row"]
        if country_id and company.get("countryId") != country_id and company.get("market_id") != country_id:
            continue
        if sector != "All Industries" and company.get("sector") != sector:
            continue
        if asset != "All Sizes" and classify_asset_bucket(metric.get("assets")) != asset:
            continue
        if metric.get("fragility_score", 0) < fragility_min:
            continue
        if search_term:
            haystack = f'{company.get("name", "")} {company.get("country", "")} {company.get("sector", "")}'.lower()
            if search_term not in haystack:
                continue
        filtered.append(dict(row))

    sorters: dict[str, tuple[Any, bool]] = {
        "fragility_desc": (lambda item: (item["metric_row"]["fragility_score"], item["metric_row"]["assets"]), True),
        "fragility_asc": (lambda item: (item["metric_row"]["fragility_score"], item["metric_row"]["assets"]), False),
        "assets_desc": (lambda item: (item["metric_row"]["assets"], item["metric_row"]["fragility_score"]), True),
        "assets_asc": (lambda item: (item["metric_row"]["assets"], item["metric_row"]["fragility_score"]), False),
        "confidence_desc": (lambda item: (item["metric_row"]["confidence_score"], item["metric_row"]["fragility_score"]), True),
        "confidence_asc": (lambda item: (item["metric_row"]["confidence_score"], item["metric_row"]["fragility_score"]), False),
    }
    sort_key, reverse = sorters.get(sort, sorters["fragility_desc"])
    filtered.sort(key=sort_key, reverse=reverse)
    return filtered



def build_company_list_item(
    company: Mapping[str, Any],
    metric_row: Mapping[str, Any],
    history_rows: Sequence[Mapping[str, Any]],
    *,
    sparkline_window: int = 5,
) -> dict[str, Any]:
    """PUBLIC API. Builds the company list item shape consumed by dashboard services."""
    ordered_history = sorted(history_rows, key=lambda item: item["year"])
    spark_history = ordered_history[-sparkline_window:]
    return {
        "id": company["id"],
        "name": company["name"],
        "countryId": company.get("countryId") or company.get("market_id"),
        "country": company.get("country") or company.get("market_name") or "",
        "sector": company["sector"],
        "snapshot": build_snapshot_payload(metric_row),
        "sparklineYears": [item["year"] for item in spark_history],
        "sparklineFragility": [item["fragility_score"] for item in spark_history],
    }



def build_kpi_summary(rows: Sequence[Mapping[str, Any]], *, year: int) -> dict[str, Any]:
    """PUBLIC API. Aggregates analyzed rows into dashboard KPI summaries."""
    if not rows:
        return {
            "year": year,
            "companyCount": 0,
            "highFragilityCount": 0,
            "highFragilityThreshold": 80,
            "averageConfidence": 0,
        }
    average_confidence = round(sum(item["metric_row"]["confidence_score"] for item in rows) / len(rows))
    return {
        "year": year,
        "companyCount": len(rows),
        "highFragilityCount": sum(1 for item in rows if item["metric_row"]["fragility_score"] >= 80),
        "highFragilityThreshold": 80,
        "averageConfidence": average_confidence,
    }



def build_market_summary(market: Mapping[str, Any], rows: Sequence[Mapping[str, Any]], *, year: int) -> dict[str, Any]:
    """PUBLIC API. Aggregates analyzed rows into market-level summary payloads."""
    if not rows:
        return {
            "id": market["id"],
            "name": market["name"],
            "companyCount": 0,
            "averageFragility": 0,
            "averageConfidence": 0,
            "highFragilityCount": 0,
            "summary": f'No companies are currently available for {market["name"]} in {year}.',
        }
    average_fragility = round(sum(item["metric_row"]["fragility_score"] for item in rows) / len(rows))
    average_confidence = round(sum(item["metric_row"]["confidence_score"] for item in rows) / len(rows))
    return {
        "id": market["id"],
        "name": market["name"],
        "companyCount": len(rows),
        "averageFragility": average_fragility,
        "averageConfidence": average_confidence,
        "highFragilityCount": sum(1 for item in rows if item["metric_row"]["fragility_score"] >= 80),
        "summary": f'{market["name"]} has {len(rows)} tracked companies in {year}, with average fragility {average_fragility} and average confidence {average_confidence}%.',
    }
