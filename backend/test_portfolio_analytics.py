import math

import pandas as pd

from application.services.portfolio.analytics import (
    assign_risk_badges,
    build_efficient_frontier,
    build_price_frame,
    build_reference_portfolio,
    build_return_frame,
    compute_max_drawdown,
    compute_risk_contributions,
    compute_scenario_impacts,
    compute_var_es,
    get_custom_scenario_factor_definitions,
    normalize_portfolio_definition,
    optimize_black_litterman,
    optimize_gmvp,
)


def _history(prices):
    rows = []
    for index, close in enumerate(prices):
        rows.append(
            {
                "timestamp": pd.Timestamp("2025-01-01", tz="UTC") + pd.Timedelta(days=index),
                "close": close,
            }
        )
    return [
        {"timestamp": int(row["timestamp"].timestamp() * 1000), "close": row["close"]}
        for row in rows
    ]


def test_normalize_portfolio_definition_rebalances_non_unit_weights():
    holdings, warnings = normalize_portfolio_definition(
        [
            {"ticker": "NVDA", "category": "stock", "weight": 60},
            {"ticker": "BTC", "category": "crypto", "weight": 30},
            {"ticker": "CASH", "category": "cash", "weight": 10},
        ]
    )

    assert math.isclose(sum(item["weight"] for item in holdings), 1.0, rel_tol=1e-6)
    assert holdings[0]["symbol"] == "NVDA"
    assert holdings[-1]["symbol"] == "CASH"
    assert warnings


def test_build_reference_portfolio_and_drawdown_from_current_allocation():
    prices = build_price_frame(
        {
            "NVDA": _history([100, 105, 103, 108]),
            "BTC": _history([50, 48, 49, 47]),
        }
    )
    returns = build_return_frame(prices)
    reference = build_reference_portfolio(returns[["NVDA", "BTC"]], {"NVDA": 0.6, "BTC": 0.4})

    assert list(reference.columns) == ["nav", "daily_return", "drawdown"]
    assert len(reference) == 4
    assert compute_max_drawdown(reference["nav"]) <= 0


def test_covariance_and_risk_contributions_sum_to_one():
    prices = build_price_frame(
        {
            "A": _history([100, 102, 101, 103, 104, 106]),
            "B": _history([50, 51, 52, 53, 52, 54]),
            "C": _history([70, 69, 68, 69, 70, 71]),
        }
    )
    returns = build_return_frame(prices)
    risk = compute_risk_contributions(returns, {"A": 0.4, "B": 0.35, "C": 0.25})

    assert set(risk["correlation"].columns) == {"A", "B", "C"}
    assert math.isclose(sum(risk["risk_contributions"].values()), 1.0, rel_tol=1e-5)


def test_var_and_expected_shortfall_use_historical_simulation():
    returns = pd.Series([0.01, -0.02, 0.015, -0.03, 0.005, -0.01])
    var_95, es_95 = compute_var_es(returns, alpha=0.95)

    assert var_95 <= 0
    assert es_95 <= var_95


def test_scenarios_cover_required_market_shocks():
    holdings, _ = normalize_portfolio_definition(
        [
            {"ticker": "NVDA", "category": "stock", "weight": 0.4},
            {"ticker": "BTC", "category": "crypto", "weight": 0.3},
            {"ticker": "AUD/USD", "category": "forex", "weight": 0.2},
            {"ticker": "CASH", "category": "cash", "weight": 0.1},
        ]
    )
    scenarios = compute_scenario_impacts(holdings)
    scenario_names = [item["name"] for item in scenarios["scenarios"]]

    assert scenario_names == [
        "Russia-Ukraine Invasion",
        "Gulf War Oil Shock",
        "Middle East Escalation",
        "2008 Global Financial Crisis",
        "COVID Liquidity Crash",
        "Crypto Credit Unwind",
    ]
    assert scenarios["killer_output"]["worst_scenario"]["estimated_impact_pct"] <= 0


def test_custom_scenarios_are_merged_into_stress_results():
    holdings, _ = normalize_portfolio_definition(
        [
            {"ticker": "NVDA", "category": "stock", "weight": 0.45},
            {"ticker": "BTC", "category": "crypto", "weight": 0.35},
            {"ticker": "EUR/USD", "category": "forex", "weight": 0.10},
            {"ticker": "GOLD", "category": "futures", "weight": 0.10},
        ]
    )
    custom = {
        "scenario_id": "geo-war",
        "name": "Geopolitical War Shock",
        "description": "User-defined global conflict scenario.",
        "factors": {
            "equity_market_return_pct": -6,
            "implied_volatility_shift_pct": 32,
            "risk_free_rate_shift_pct": 1.2,
            "credit_spread_shift_pct": 2.4,
            "crypto_liquidity_shock_pct": -14,
            "fx_shock_pct": 1.8,
            "commodity_price_return_pct": 5.5,
        },
    }

    scenarios = compute_scenario_impacts(holdings, custom_scenarios=[custom])
    scenario_names = [item["name"] for item in scenarios["scenarios"]]
    custom_result = next(item for item in scenarios["scenarios"] if item["name"] == "Geopolitical War Shock")

    assert "Geopolitical War Shock" in scenario_names
    assert custom_result["is_custom"] is True
    assert custom_result["factor_attribution"]
    assert scenarios["killer_output"]["worst_scenario"]["name"] in scenario_names


def test_custom_scenario_factor_definitions_are_exposed():
    factor_keys = [item["key"] for item in get_custom_scenario_factor_definitions()]

    assert factor_keys == [
        "equity_market_return_pct",
        "implied_volatility_shift_pct",
        "risk_free_rate_shift_pct",
        "credit_spread_shift_pct",
        "crypto_liquidity_shock_pct",
        "fx_shock_pct",
        "commodity_price_return_pct",
    ]


def test_gmvp_respects_long_only_constraints():
    prices = build_price_frame(
        {
            "A": _history([100, 101, 102, 104, 103, 105, 106, 107]),
            "B": _history([80, 81, 80, 82, 83, 84, 85, 86]),
            "C": _history([60, 59, 61, 60, 62, 63, 64, 65]),
        }
    )
    returns = build_return_frame(prices)
    gmvp = optimize_gmvp(returns, max_weight=0.7)

    assert gmvp["success"] is True
    assert math.isclose(sum(gmvp["weights"].values()), 1.0, rel_tol=1e-5)
    assert all(0.0 <= weight <= 0.7 + 1e-6 for weight in gmvp["weights"].values())


def test_black_litterman_uses_stress_views_for_rebalance_weights():
    prices = build_price_frame(
        {
            "A": _history([100, 101, 99, 98, 97, 96, 95, 94]),
            "B": _history([80, 81, 82, 83, 84, 85, 86, 87]),
            "C": _history([60, 60.5, 60.2, 60.8, 61, 61.3, 61.4, 61.6]),
        }
    )
    returns = build_return_frame(prices)
    bl = optimize_black_litterman(
        returns,
        {"A": 0.45, "B": 0.35, "C": 0.20},
        {"A": -0.18, "B": 0.04, "C": -0.02},
        max_weight=0.7,
    )

    assert bl["success"] is True
    assert bl["model"] == "black_litterman"
    assert math.isclose(sum(bl["weights"].values()), 1.0, rel_tol=1e-5)
    assert all(0.0 <= weight <= 0.7 + 1e-6 for weight in bl["weights"].values())
    assert bl["weights"]["A"] < 0.45
    assert bl["weights"]["B"] > 0.35
    assert bl["views"][0]["symbol"] == "A"


def test_efficient_frontier_returns_multiple_points_when_assets_are_diverse():
    prices = build_price_frame(
        {
            "A": _history([100, 101, 102, 103, 102, 104, 105, 106, 107]),
            "B": _history([50, 49, 51, 50, 52, 53, 54, 55, 56]),
            "C": _history([70, 71, 70, 72, 73, 74, 73, 75, 76]),
        }
    )
    returns = build_return_frame(prices)
    frontier = build_efficient_frontier(returns, max_weight=0.8, points=8)

    assert len(frontier) >= 3


def test_all_cash_portfolio_is_trivially_low_risk():
    holdings, _ = normalize_portfolio_definition([{"ticker": "CASH", "category": "cash", "weight": 1.0}])
    badges = assign_risk_badges(holdings, asset_volatility={}, risk_contributions={}, correlation=pd.DataFrame())

    assert holdings[0]["symbol"] == "CASH"
    assert badges["CASH"] == "LOW"


def test_single_asset_correlation_is_stable():
    prices = build_price_frame({"NVDA": _history([100, 101, 102, 103, 104])})
    returns = build_return_frame(prices)
    risk = compute_risk_contributions(returns, {"NVDA": 1.0})

    assert list(risk["correlation"].columns) == ["NVDA"]
    assert risk["average_abs_correlation"] == 0.0
