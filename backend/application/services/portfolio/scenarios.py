from __future__ import annotations

from typing import Any, Dict, Iterable, List


DEFAULT_SCENARIOS = {
    "market_shake": {
        "label": "Market Shake",
        "description": "Broad risk-off shock across equities and digital assets with modest support from defensive exposures.",
        "confidence_note": "Deterministic allocation-based shock map using daily-data exposures.",
    },
    "rate_surprise": {
        "label": "Rate Surprise",
        "description": "Hawkish rates shock that pressures duration-sensitive growth risk and stronger-USD FX pairs.",
        "confidence_note": "Deterministic shock map emphasizing rate-sensitive equities, crypto, and FX.",
    },
    "crypto_liquidity_shock": {
        "label": "Crypto Liquidity Shock",
        "description": "Digital-asset funding and liquidity shock with moderate spillover to correlated risk assets.",
        "confidence_note": "Deterministic crypto-led tail scenario with limited spillover assumptions.",
    },
}


def _compact_symbol(ticker: str) -> str:
    return "".join(ch for ch in str(ticker or "").upper() if ch.isalnum())


def _forex_shock_for_pair(symbol: str, scenario_id: str) -> float:
    compact = _compact_symbol(symbol)
    if len(compact) < 6:
        return 0.0
    base = compact[:3]
    quote = compact[3:6]

    if scenario_id == "market_shake":
        if quote == "USD":
            return -0.035
        if base == "USD":
            return 0.025
        return -0.01

    if scenario_id == "rate_surprise":
        if quote == "USD":
            return -0.022
        if base == "USD":
            return 0.018
        return -0.008

    if scenario_id == "crypto_liquidity_shock":
        if quote == "USD":
            return -0.008
        if base == "USD":
            return 0.006
        return 0.0

    return 0.0


def scenario_asset_shock(holding: Dict[str, Any], scenario_id: str) -> float:
    category = str(holding.get("category") or "").lower()
    symbol = str(holding.get("ticker") or "")
    compact = _compact_symbol(symbol)

    if category == "cash":
        return 0.0

    if scenario_id == "market_shake":
        if category == "stock":
            return -0.12
        if category == "crypto":
            return -0.18
        if category == "futures":
            if compact in {"XAUUSD", "GOLD"}:
                return 0.04
            return -0.06
        if category == "forex":
            return _forex_shock_for_pair(symbol, scenario_id)

    if scenario_id == "rate_surprise":
        if category == "stock":
            return -0.07
        if category == "crypto":
            return -0.09
        if category == "futures":
            if compact in {"XAUUSD", "GOLD"}:
                return -0.03
            return -0.04
        if category == "forex":
            return _forex_shock_for_pair(symbol, scenario_id)

    if scenario_id == "crypto_liquidity_shock":
        if category == "crypto":
            return -0.28
        if category == "stock":
            return -0.04
        if category == "futures":
            if compact in {"XAUUSD", "GOLD"}:
                return 0.02
            return -0.01
        if category == "forex":
            return _forex_shock_for_pair(symbol, scenario_id)

    return 0.0


def compute_scenarios(holdings: Iterable[Dict[str, Any]]) -> dict[str, Any]:
    scenario_results: list[dict[str, Any]] = []
    for scenario_id, meta in DEFAULT_SCENARIOS.items():
        contributions = []
        for holding in holdings or []:
            shock = scenario_asset_shock(holding, scenario_id)
            contribution = float(holding.get("allocation_pct") or 0.0) * shock
            contributions.append(
                {
                    "ticker": holding.get("ticker"),
                    "category": holding.get("category"),
                    "shock": round(shock, 4),
                    "impact_contribution": round(contribution, 6),
                }
            )
        contributions.sort(key=lambda item: item["impact_contribution"])
        estimated_impact = round(sum(item["impact_contribution"] for item in contributions), 6)
        top_damage_driver = contributions[0]["ticker"] if contributions else None
        protection = sorted(contributions, key=lambda item: item["impact_contribution"], reverse=True)
        top_protection_driver = protection[0]["ticker"] if protection and protection[0]["impact_contribution"] > 0 else "Cash"
        scenario_results.append(
            {
                "scenario_id": scenario_id,
                "label": meta["label"],
                "description": meta["description"],
                "estimated_portfolio_impact": estimated_impact,
                "top_damage_driver": top_damage_driver,
                "top_protection_driver": top_protection_driver,
                "confidence_note": meta["confidence_note"],
                "contributions": contributions[:5],
            }
        )

    worst = min(scenario_results, key=lambda item: item["estimated_portfolio_impact"], default=None)
    least_bad = max(scenario_results, key=lambda item: item["estimated_portfolio_impact"], default=None)

    sensitivity_map: dict[str, float] = {}
    for scenario in scenario_results:
        for contribution in scenario["contributions"]:
            ticker = str(contribution.get("ticker") or "")
            sensitivity_map[ticker] = sensitivity_map.get(ticker, 0.0) + abs(float(contribution.get("impact_contribution") or 0.0))

    most_sensitive_factor = max(sensitivity_map.items(), key=lambda pair: pair[1])[0] if sensitivity_map else None
    return {
        "scenarios": scenario_results,
        "killer_output": {
            "worst_scenario": worst["label"] if worst else None,
            "best_protection_scenario": least_bad["label"] if least_bad else None,
            "most_sensitive_factor": most_sensitive_factor,
        },
    }
