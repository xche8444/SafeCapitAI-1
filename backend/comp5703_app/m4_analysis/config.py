from __future__ import annotations

import copy
import hashlib
import json
import os
from functools import lru_cache
from typing import Any, Mapping

# Docstring tags used in this module:
# PUBLIC API: intended package entrypoint for callers outside config.py.
# INTERNAL HELPER: config parsing/merge helper used by get_rule_config().


DEFAULT_RULE_CONFIG: dict[str, Any] = {
    "version": "2026-04-09-merged",
    "projection_window": 6,
    "category_order": ["liquidity", "debt", "refinancing", "future_looking"],
    "category_labels": {
        "liquidity": "Liquidity",
        "debt": "Debt",
        "refinancing": "Refinancing capability",
        "future_looking": "Future looking trends",
    },
    "rule_store": {
        "rule_1_liquidity": {
            "category": "liquidity",
            "label": "Original liquidity rule",
            "weight": 0.18,
            "required_inputs": [
                "cash",
                "current_assets",
                "current_liabilities",
                "receivables",
                "current_marketable_securities",
                "current_debt",
            ],
        },
        "rule_5_liquidity_working_capital_core": {
            "category": "liquidity",
            "label": "Working-capital core",
            "weight": 0.26,
            "required_inputs": ["current_assets", "current_liabilities"],
        },
        "rule_6_liquidity_inventory_pressure": {
            "category": "liquidity",
            "label": "Inventory pressure",
            "weight": 0.18,
            "required_inputs": ["current_assets", "current_liabilities", "inventory"],
        },
        "rule_7_liquidity_cash_generation": {
            "category": "liquidity",
            "label": "Cash generation",
            "weight": 0.20,
            "required_inputs": ["cash", "operating_cash_flow_runrate", "free_cash_flow_runrate"],
        },
        "rule_8_liquidity_working_capital_drain": {
            "category": "liquidity",
            "label": "Working-capital drain",
            "weight": 0.18,
            "required_inputs": [
                "cash",
                "change_in_working_capital_runrate",
                "change_in_receivables_runrate",
                "change_in_payables_runrate",
            ],
        },
        "rule_2_debt_service": {
            "category": "debt",
            "label": "Original debt service rule",
            "weight": 0.18,
            "required_inputs": [
                "ebit_runrate",
                "interest_expense_runrate",
                "operating_cash_flow_runrate",
                "total_debt",
                "principal_repayments_runrate",
            ],
        },
        "rule_9_debt_balance_sheet_leverage": {
            "category": "debt",
            "label": "Balance-sheet leverage",
            "weight": 0.24,
            "required_inputs": ["total_debt", "total_assets", "stockholders_equity"],
        },
        "rule_10_debt_cashflow_burden": {
            "category": "debt",
            "label": "Cash-flow burden",
            "weight": 0.22,
            "required_inputs": ["operating_cash_flow_runrate", "free_cash_flow_runrate", "principal_repayments_runrate"],
        },
        "rule_11_debt_interest_coverage_light": {
            "category": "debt",
            "label": "Interest coverage",
            "weight": 0.18,
            "required_inputs": ["ebit_runrate", "interest_expense_runrate"],
        },
        "rule_3_refinancing": {
            "category": "refinancing",
            "label": "Original refinancing rule",
            "weight": 0.16,
            "required_inputs": ["cash", "current_marketable_securities", "current_debt", "total_debt"],
        },
        "rule_12_refinancing_maturity_wall": {
            "category": "refinancing",
            "label": "Maturity wall",
            "weight": 0.24,
            "required_inputs": ["current_debt", "total_debt"],
        },
        "rule_13_refinancing_liquid_resources_to_current_debt": {
            "category": "refinancing",
            "label": "Liquid resources to current debt",
            "weight": 0.24,
            "required_inputs": ["liquid_resources_short_term", "current_debt"],
        },
        "rule_14_refinancing_rollover_dependence": {
            "category": "refinancing",
            "label": "Rollover dependence",
            "weight": 0.20,
            "required_inputs": ["principal_repayments_runrate", "net_debt_funding_runrate", "operating_cash_flow_runrate"],
        },
    },
    "composite_rule": {
        "label": "Composite",
        "signal_limit": 6,
    },
    "stress": {
        "step": 0.05,
        "max_shock": 1.0,
        "score_breach": 70.0,
        "cash_to_current_debt_floor": 1.0,
        "interest_coverage_floor": 2.0,
        "dscr_proxy_floor": 1.2,
    },
}


def _deep_merge(base: Mapping[str, Any], override: Mapping[str, Any]) -> dict[str, Any]:
    """INTERNAL HELPER. Recursively merges config overrides for get_rule_config()."""
    merged: dict[str, Any] = dict(copy.deepcopy(base))
    for key, value in override.items():
        if isinstance(value, Mapping) and isinstance(merged.get(key), Mapping):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _load_json_config(value: str) -> Mapping[str, Any] | None:
    """INTERNAL HELPER. Parses M4_RULE_CONFIG_JSON for get_rule_config()."""
    try:
        return json.loads(value)
    except (json.JSONDecodeError, TypeError):
        return None


def _load_file_config(path: str) -> Mapping[str, Any] | None:
    """INTERNAL HELPER. Parses M4_RULE_CONFIG_PATH for get_rule_config()."""
    try:
        with open(path, "r", encoding="utf-8") as fp:
            return json.load(fp)
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return None


@lru_cache(maxsize=1)
def get_rule_config() -> Mapping[str, Any]:
    """PUBLIC API. Loads the active M4 rule configuration used by the evaluation engine."""
    config: Mapping[str, Any] = copy.deepcopy(DEFAULT_RULE_CONFIG)

    file_override = os.getenv("M4_RULE_CONFIG_PATH")
    env_override = os.getenv("M4_RULE_CONFIG_JSON")
    override_mapping: Mapping[str, Any] | None = None

    if file_override:
        override_mapping = _load_file_config(file_override)
    if override_mapping is None and env_override:
        override_mapping = _load_json_config(env_override)

    if isinstance(override_mapping, Mapping):
        config = _deep_merge(config, override_mapping)

    version_override = os.getenv("M4_RULE_CONFIG_VERSION")
    if version_override:
        config = {**config, "version": str(version_override)}

    return config


def get_rule_config_version(config: Mapping[str, Any] | None = None) -> str:
    """PUBLIC API. Returns the version fingerprint used by analysis payloads and artifacts."""
    active_config = config or get_rule_config()
    base_version = str(active_config.get("version", DEFAULT_RULE_CONFIG["version"]))
    digest_source = {key: value for key, value in active_config.items() if key != "version"}
    try:
        serialized = json.dumps(digest_source, sort_keys=True, separators=(",", ":"))
    except TypeError:
        serialized = ""
    fingerprint = hashlib.sha1(serialized.encode("utf-8")).hexdigest()[:8]
    return f"{base_version}+{fingerprint}"


def reset_rule_config_cache() -> None:
    """PUBLIC API. Clears cached config state for tests and override reload workflows."""
    get_rule_config.cache_clear()
