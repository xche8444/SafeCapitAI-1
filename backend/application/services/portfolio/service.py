from __future__ import annotations

import asyncio
import hashlib
import json
import math
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Mapping, Optional, Sequence
from uuid import uuid4

import pandas as pd
import numpy as np

from application.services.market_data_provider import get_market_data_service
from application.services.messages.cache import SCORING_VERSION
from application.services.portfolio.analytics import (
    BUSINESS_DAYS_PER_YEAR,
    annualized_volatility,
    asset_risk_group,
    assign_risk_badges,
    build_efficient_frontier,
    build_price_frame,
    build_reference_portfolio,
    build_return_frame,
    canonicalize_symbol,
    compute_max_drawdown,
    compute_portfolio_health,
    compute_risk_contributions,
    compute_custom_scenario_impact,
    compute_scenario_impacts,
    compute_var_es,
    get_custom_scenario_factor_definitions,
    normalize_portfolio_definition,
    normalize_custom_scenario_factors,
    optimize_black_litterman,
    optimize_gmvp,
    optimize_max_sharpe,
    portfolio_snapshot_metrics,
    rows_to_price_series,
    sharpe_ratio,
    top_correlation_pairs,
)
from database.scripts import user_preference  # type: ignore

try:
    from application.cache.cache_service import _read_snapshot as _read_cache_snapshot
    from application.cache.cache_service import _upsert_snapshot as _upsert_cache_snapshot
except Exception:  # pragma: no cover
    _read_cache_snapshot = None  # type: ignore
    _upsert_cache_snapshot = None  # type: ignore

try:
    from database.db_pool import get_cursor
    from psycopg2.extras import RealDictCursor
except Exception:  # pragma: no cover
    get_cursor = None  # type: ignore
    RealDictCursor = None  # type: ignore


DEFAULT_BASE_CURRENCY = "USD"
DEFAULT_REFERENCE_METHOD = "daily_rebalanced"
STATIC_REFERENCE_METHOD = "static_dollar"
DEFAULT_LOOKBACK_DAYS = 400
MIN_HISTORY_POINTS = 40
STALENESS_WARNING_DAYS = 5
MOVE_DAY_MESSAGE_WINDOW_DAYS = 1
MOVE_DAY_COUNT = 5
MAX_CUSTOM_STRESS_SCENARIOS = 12


def _as_dataframe(value: Any) -> pd.DataFrame:
    return value if isinstance(value, pd.DataFrame) else pd.DataFrame()


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return default
    if pd.isna(numeric):
        return default
    return numeric


class PortfolioAnalyticsService:
    def __init__(self, market_data_service=None):
        self.market_data_service = market_data_service or get_market_data_service()

    async def get_portfolio(self, access_token: str) -> Dict[str, Any]:
        watchlist_assets = self._load_watchlist_assets(access_token)
        stored_payload = user_preference.get_portfolio_definition(access_token)
        stored = stored_payload.get("portfolio") or {}
        portfolio = self._build_effective_portfolio(stored, watchlist_assets)
        return {
            "success": True,
            "portfolio": portfolio,
            "portfolios": self._summarize_portfolios(stored_payload.get("portfolios") or [], portfolio.get("portfolio_id")),
            "active_portfolio_id": portfolio.get("portfolio_id"),
        }

    async def save_portfolio(self, access_token: str, payload: Mapping[str, Any]) -> Dict[str, Any]:
        if (payload or {}).get("switch_only"):
            result = user_preference.set_portfolio_definition(
                access_token,
                {
                    "portfolio_id": (payload or {}).get("portfolio_id") or (payload or {}).get("active_portfolio_id"),
                    "switch_only": True,
                },
            )
            if not result.get("success"):
                return {"success": False, "message": result.get("message", "Failed to switch portfolio.")}
            return await self.get_portfolio(access_token)

        if (payload or {}).get("delete_only"):
            result = user_preference.set_portfolio_definition(
                access_token,
                {
                    "portfolio_id": (payload or {}).get("portfolio_id"),
                    "delete_only": True,
                },
            )
            if not result.get("success"):
                return {"success": False, "message": result.get("message", "Failed to delete portfolio.")}
            return await self.get_portfolio(access_token)

        watchlist_assets = self._load_watchlist_assets(access_token)
        portfolio_id = str((payload or {}).get("portfolio_id") or uuid4())
        raw_payload = dict(payload or {})
        if not raw_payload.get("holdings"):
            raw_payload["holdings"] = [{"ticker": "CASH", "name": "Cash", "category": "cash", "weight": 1.0}]
        portfolio = self._build_effective_portfolio(raw_payload, watchlist_assets, allow_fallback=False)
        save_payload = {
            "portfolio_id": portfolio_id,
            "name": portfolio["name"],
            "base_currency": portfolio["base_currency"],
            "reference_method": portfolio["reference_method"],
            "static_as_of_date": portfolio.get("static_as_of_date"),
            "holdings": [
                {
                    "ticker": item["ticker"],
                    "symbol": item["symbol"],
                    "name": item["name"],
                    "category": item["category"],
                    "weight": item["weight"],
                    "amount_usd": item.get("amount_usd"),
                    "units": item.get("units"),
                    "static_input_mode": item.get("static_input_mode"),
                }
                for item in portfolio["holdings"]
            ],
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        result = user_preference.set_portfolio_definition(access_token, save_payload)
        if not result.get("success"):
            return {"success": False, "message": result.get("message", "Failed to save portfolio definition.")}
        stored = {**portfolio, "portfolio_id": portfolio_id, "updated_at": save_payload["updated_at"]}
        return {"success": True, "portfolio": stored, "message": "Portfolio definition saved."}

    async def get_custom_stress_scenarios(self, access_token: str) -> Dict[str, Any]:
        scenarios = self._load_custom_stress_scenarios(access_token)
        return {
            "success": True,
            "scenarios": scenarios,
            "factor_definitions": get_custom_scenario_factor_definitions(),
            "scenario_limit": MAX_CUSTOM_STRESS_SCENARIOS,
        }

    async def save_custom_stress_scenario(self, access_token: str, payload: Mapping[str, Any]) -> Dict[str, Any]:
        current = self._load_custom_stress_scenarios(access_token)
        existing_by_id = {item["scenario_id"]: item for item in current if item.get("scenario_id")}
        existing = existing_by_id.get(str((payload or {}).get("scenario_id") or "")) if (payload or {}).get("scenario_id") else None

        normalized = self._normalize_custom_stress_scenario(payload, existing=existing)
        if not normalized["name"]:
            return {"success": False, "message": "Scenario name is required."}

        updated = []
        replaced = False
        for item in current:
            if item.get("scenario_id") == normalized["scenario_id"]:
                updated.append(normalized)
                replaced = True
            else:
                updated.append(item)
        if not replaced:
            updated.insert(0, normalized)

        updated = sorted(updated, key=lambda row: row.get("updated_at") or "", reverse=True)[:MAX_CUSTOM_STRESS_SCENARIOS]
        result = user_preference.set_portfolio_custom_stress_scenarios(access_token, updated)
        if not result.get("success"):
            return {"success": False, "message": result.get("message", "Failed to save custom stress scenario.")}

        return {
            "success": True,
            "scenario": normalized,
            "scenarios": updated,
            "message": "Custom stress scenario saved.",
        }

    async def delete_custom_stress_scenario(self, access_token: str, scenario_id: str) -> Dict[str, Any]:
        target_id = str(scenario_id or "").strip()
        if not target_id:
            return {"success": False, "message": "Scenario id is required."}

        current = self._load_custom_stress_scenarios(access_token)
        updated = [item for item in current if item.get("scenario_id") != target_id]
        if len(updated) == len(current):
            return {"success": False, "message": "Custom stress scenario not found."}

        result = user_preference.set_portfolio_custom_stress_scenarios(access_token, updated)
        if not result.get("success"):
            return {"success": False, "message": result.get("message", "Failed to delete custom stress scenario.")}

        return {
            "success": True,
            "scenarios": updated,
            "message": "Custom stress scenario deleted.",
        }

    async def preview_custom_stress_scenario(self, access_token: str, payload: Mapping[str, Any]) -> Dict[str, Any]:
        base_payload = await self.get_portfolio(access_token)
        portfolio = base_payload.get("portfolio") or {}
        holdings = portfolio.get("holdings") or []
        scenario = self._normalize_custom_stress_scenario(payload, existing=None, preview=True)
        if not scenario["name"]:
            return {"success": False, "message": "Scenario name is required."}

        scenario_result = compute_custom_scenario_impact(holdings, scenario)
        optimization = await self._build_preview_optimization_payload(holdings, scenario_result)

        return {
            "success": True,
            "definition": scenario,
            "scenario": scenario_result,
            "optimization": optimization,
        }

    async def build_portfolio_page(self, access_token: str, *, lookback_days: int = DEFAULT_LOOKBACK_DAYS, force_refresh: bool = False) -> Dict[str, Any]:
        base_payload = await self.get_portfolio(access_token)
        portfolio = base_payload["portfolio"]
        original_holdings = portfolio["holdings"]
        custom_stress_scenarios = self._load_custom_stress_scenarios(access_token)
        cache_key = self._portfolio_page_cache_key(access_token, lookback_days, portfolio, custom_stress_scenarios)
        if not force_refresh:
            cached = await self._read_portfolio_page_cache(cache_key)
            if cached:
                cached["portfolio"] = portfolio
                cached["portfolios"] = base_payload.get("portfolios") or []
                cached["active_portfolio_id"] = portfolio.get("portfolio_id")
                cached.setdefault("meta", {})
                cached["meta"]["reference_method"] = portfolio.get("reference_method") or DEFAULT_REFERENCE_METHOD
                cached_snapshot = ((cached.get("overview") or {}).get("snapshot") or {})
                if isinstance(cached_snapshot, dict):
                    cached_curve = (cached.get("performance") or {}).get("curve") or []
                    if cached_curve and not cached_snapshot.get("reference_base_date"):
                        cached_snapshot["reference_base_date"] = cached_curve[0].get("date")
                    if cached_curve and not cached_snapshot.get("reference_date"):
                        cached_snapshot["reference_date"] = cached_curve[-1].get("date")
                return cached
        non_cash_holdings = [item for item in original_holdings if not item.get("is_cash")]

        history_start = (datetime.now(timezone.utc) - timedelta(days=max(int(lookback_days), 120))).strftime("%Y-%m-%d")
        history_end = datetime.now(timezone.utc).strftime("%Y-%m-%d")

        fetched_histories = await asyncio.gather(
            *[
                self._fetch_historical_data(holding, history_start, history_end)
                for holding in non_cash_holdings
            ]
        ) if non_cash_holdings else []
        history_by_symbol = {item["symbol"]: item for item in fetched_histories}

        warnings = list(portfolio.get("warnings") or [])
        valid_symbols = []
        excluded_symbols = []
        series_by_symbol: Dict[str, pd.Series] = {}

        for holding in non_cash_holdings:
            fetched = history_by_symbol.get(holding["symbol"]) or {}
            series = rows_to_price_series((fetched.get("data") or []))
            if len(series) >= MIN_HISTORY_POINTS:
                valid_symbols.append(holding["symbol"])
                series_by_symbol[holding["symbol"]] = series
            else:
                excluded_symbols.append(holding["symbol"])

        if excluded_symbols:
            excluded_weight = sum(float(item["weight"]) for item in original_holdings if item["symbol"] in excluded_symbols)
            pretty_symbols = ", ".join(excluded_symbols)
            warnings.append(
                f"{excluded_weight * 100:.1f}% of allocation was excluded from reference analytics because daily history was unavailable or too short for {pretty_symbols}."
            )

        analyzed_holdings = [item for item in original_holdings if item.get("is_cash") or item["symbol"] in valid_symbols]
        analyzed_holdings_before_normalize = analyzed_holdings
        analyzed_holdings, normalized_warnings = normalize_portfolio_definition(analyzed_holdings, default_to_cash=True)
        analyzed_holdings = self._restore_position_basis_fields(analyzed_holdings, analyzed_holdings_before_normalize)
        warnings.extend(normalized_warnings)

        price_frame = build_price_frame({symbol: history_by_symbol[symbol]["data"] for symbol in valid_symbols})
        returns_frame = build_return_frame(price_frame)
        reference_method = portfolio.get("reference_method") or DEFAULT_REFERENCE_METHOD

        rebalanced_reference_frame = pd.DataFrame(columns=["nav", "daily_return", "drawdown"])
        if not returns_frame.empty:
            rebalanced_weights = {
                item["symbol"]: float(item["weight"])
                for item in analyzed_holdings
                if not item.get("is_cash") and item["symbol"] in returns_frame.columns
            }
            if rebalanced_weights:
                rebalanced_reference_frame = build_reference_portfolio(returns_frame[list(rebalanced_weights.keys())], rebalanced_weights)

        if reference_method == STATIC_REFERENCE_METHOD:
            analyzed_holdings, reference_frame = self._build_static_reference(
                analyzed_holdings,
                price_frame,
                fallback_reference=rebalanced_reference_frame,
                anchor_date=portfolio.get("static_as_of_date"),
            )
            returns_frame = build_return_frame(price_frame)
        else:
            reference_frame = rebalanced_reference_frame

        analyzed_risky_holdings = [item for item in analyzed_holdings if not item.get("is_cash") and item["symbol"] in returns_frame.columns]
        display_holdings = analyzed_holdings if reference_method == STATIC_REFERENCE_METHOD else original_holdings
        weight_map = {item["symbol"]: float(item["weight"]) for item in analyzed_risky_holdings}
        return_series = reference_frame["daily_return"] if "daily_return" in reference_frame else pd.Series(dtype=float)

        risk = compute_risk_contributions(returns_frame[list(weight_map.keys())], weight_map) if weight_map else compute_risk_contributions(pd.DataFrame(), {})
        snapshot = portfolio_snapshot_metrics(analyzed_holdings, risk.get("risk_contributions") or {})

        if weight_map:
            health = compute_portfolio_health(
                weight_map,
                return_series,
                average_abs_correlation=float(risk.get("average_abs_correlation") or 0.0),
                defensive_share=float(snapshot["defensive_share"]),
            )
        else:
            health = {
                "score": 92.0,
                "label": "HEALTHY",
                "reasons": ["No risky allocation is active in the current reference portfolio."],
                "diversification_score": 100.0,
                "effective_number_of_assets": 1.0,
                "concentration_index": 1.0,
                "portfolio_volatility": 0.0,
                "expected_shortfall_95": 0.0,
            }

        risk_badges = assign_risk_badges(
            analyzed_holdings,
            asset_volatility=risk.get("asset_volatility") or {},
            risk_contributions=risk.get("risk_contributions") or {},
            correlation=_as_dataframe(risk.get("correlation")),
        )

        recent_signal_counts = self._load_recent_signal_counts([item["symbol"] for item in original_holdings if not item.get("is_cash")])
        latest_asset_messages = self._load_latest_asset_messages([item["symbol"] for item in original_holdings if not item.get("is_cash")])

        holdings_rows = self._build_holdings_rows(
            original_holdings=display_holdings,
            analyzed_holdings=analyzed_holdings,
            history_by_symbol=history_by_symbol,
            risk=risk,
            risk_badges=risk_badges,
            recent_signal_counts=recent_signal_counts,
            latest_asset_messages=latest_asset_messages,
        )

        asset_class_breakdown = self._build_asset_class_breakdown(display_holdings, risk.get("risk_contributions") or {})
        curve = self._serialize_curve(reference_frame)
        major_move_days = self._build_major_move_days(reference_frame, returns_frame, analyzed_holdings)
        stress = compute_scenario_impacts(display_holdings, custom_scenarios=custom_stress_scenarios)
        var_95, es_95 = compute_var_es(return_series, alpha=0.95)
        stress["historical_var_95_pct"] = var_95 * 100.0
        stress["historical_es_95_pct"] = es_95 * 100.0
        stress["custom_scenarios"] = custom_stress_scenarios
        stress["custom_factor_definitions"] = get_custom_scenario_factor_definitions()
        stress["custom_scenario_limit"] = MAX_CUSTOM_STRESS_SCENARIOS

        optimization = self._build_optimization_payload(
            analyzed_holdings,
            returns_frame,
            stress_view_scenario=(stress.get("killer_output") or {}).get("worst_scenario"),
            stress_view_scenarios=stress.get("scenarios") or [],
        )
        commentary = self._build_commentary(health, stress, optimization, display_holdings)
        as_of = self._resolve_as_of_date(history_by_symbol)
        static_base_invested_usd = sum(float(item.get("amount_usd") or 0.0) for item in original_holdings)
        static_current_value_usd = None
        static_unrealized_pnl_usd = None
        static_unrealized_pnl_pct = None
        static_reference_base_date = None
        if reference_method == STATIC_REFERENCE_METHOD:
            static_reference_base_date = reference_frame.attrs.get("reference_base_date") if hasattr(reference_frame, "attrs") else None
            if not reference_frame.empty and "base_invested" in reference_frame:
                static_base_invested_usd = float(reference_frame["base_invested"].iloc[-1])
            if not reference_frame.empty and "portfolio_value" in reference_frame:
                static_current_value_usd = float(reference_frame["portfolio_value"].iloc[-1])
            else:
                static_current_value_usd = static_base_invested_usd
            static_unrealized_pnl_usd = static_current_value_usd - static_base_invested_usd
            static_unrealized_pnl_pct = (
                (static_current_value_usd / static_base_invested_usd - 1.0) * 100.0
                if static_base_invested_usd > 0
                else 0.0
            )

        payload = {
            "success": True,
            "portfolio": portfolio,
            "portfolios": base_payload.get("portfolios") or [],
            "active_portfolio_id": portfolio.get("portfolio_id"),
            "meta": {
                "as_of": as_of,
                "cache": {
                    "hit": False,
                    "layer": "computed",
                    "market_cache_date": self._market_cache_date(),
                },
                "valuation_convention": "Latest valid daily close up to the portfolio as-of date.",
                "alignment_method": "Static dollar holdings are valued as fixed units: base invested stays fixed, current market value and weights drift with daily closes. Rebalanced mode keeps target weights fixed daily.",
                "reference_method": reference_method,
                "lookback_days": lookback_days,
                "coverage_weight_pct": sum(float(item["weight"]) for item in analyzed_holdings) * 100.0,
                "warnings": warnings,
                "caveats": [
                    "Allocation-based analytics",
                    "Daily data",
                    "Reference portfolio",
                    "No trade history",
                ],
            },
            "overview": {
                "portfolio_health": {
                    "score": float(health["score"]),
                    "label": health["label"],
                    "reasons": health["reasons"],
                    "summary": self._health_summary(health, original_holdings),
                },
                "snapshot": {
                    "base_currency": portfolio["base_currency"],
                    "reference_nav": float(reference_frame["nav"].iloc[-1]) if not reference_frame.empty else 100.0,
                    "reference_date": as_of,
                    "reference_base_date": (
                        static_reference_base_date
                        or (reference_frame.index[0].strftime("%Y-%m-%d") if not reference_frame.empty else as_of)
                    ),
                    "reference_method": reference_method,
                    "static_as_of_date": portfolio.get("static_as_of_date"),
                    "static_total_amount_usd": static_base_invested_usd if reference_method == STATIC_REFERENCE_METHOD else None,
                    "static_base_invested_usd": static_base_invested_usd if reference_method == STATIC_REFERENCE_METHOD else None,
                    "static_current_value_usd": static_current_value_usd if reference_method == STATIC_REFERENCE_METHOD else None,
                    "static_unrealized_pnl_usd": static_unrealized_pnl_usd if reference_method == STATIC_REFERENCE_METHOD else None,
                    "static_unrealized_pnl_pct": static_unrealized_pnl_pct if reference_method == STATIC_REFERENCE_METHOD else None,
                    "asset_count": snapshot["asset_count"],
                    "cash_share_pct": snapshot["cash_share"] * 100.0,
                    "defensive_share_pct": snapshot["defensive_share"] * 100.0,
                    "diversification_score": float(health.get("diversification_score") or 100.0),
                    "effective_number_of_assets": float(health.get("effective_number_of_assets") or 1.0),
                    "concentration_index": float(health.get("concentration_index") or 1.0),
                },
                "kpis": [
                    self._metric_card("Portfolio volatility", risk.get("portfolio_volatility", 0.0) * 100.0, "%", "Reference portfolio annualized volatility."),
                    self._metric_card("Max drawdown", compute_max_drawdown(reference_frame["nav"]) * 100.0 if not reference_frame.empty else 0.0, "%", "Worst peak-to-trough decline on the reference portfolio."),
                    self._metric_card("Sharpe", sharpe_ratio(return_series), "", "Zero-rate Sharpe on the reference portfolio."),
                    self._metric_card("VaR (95%)", var_95 * 100.0, "%", "Historical simulation 95% daily VaR."),
                    self._metric_card("Expected shortfall", es_95 * 100.0, "%", "Historical simulation 95% tail average."),
                ],
            },
            "left_rail": {
                "asset_class_breakdown": asset_class_breakdown,
                "holdings": holdings_rows,
            },
            "performance": {
                "method_label": "Static net value: fixed-unit portfolio" if reference_method == STATIC_REFERENCE_METHOD else "Fixed-weight daily-rebalanced reference portfolio",
                "caveat_label": "Static mode plots portfolio market value against the base invested amount; weights drift with prices." if reference_method == STATIC_REFERENCE_METHOD else "Approximate performance based on current allocation and daily closes.",
                "value_axis_label": "Portfolio Value" if reference_method == STATIC_REFERENCE_METHOD else "Reference NAV",
                "curve": curve,
                "reference_curves": [
                    {
                        "key": "active",
                        "label": "Static net value" if reference_method == STATIC_REFERENCE_METHOD else "Daily rebalanced",
                        "reference_method": reference_method,
                        "curve": curve,
                    },
                    *(
                        [
                            {
                                "key": "rebalanced_compare",
                                "label": "Rebalanced comparison",
                                "reference_method": DEFAULT_REFERENCE_METHOD,
                                "curve": self._serialize_curve(rebalanced_reference_frame),
                            }
                        ]
                        if reference_method == STATIC_REFERENCE_METHOD and not rebalanced_reference_frame.empty
                        else []
                    ),
                ],
                "major_move_days": major_move_days,
            },
            "risk_structure": {
                "correlation_matrix": self._serialize_correlation_matrix(_as_dataframe(risk.get("correlation"))),
                "risk_contributors": self._serialize_risk_contributors(analyzed_holdings, risk),
                "asset_class_risk": self._aggregate_asset_class_risk(analyzed_holdings, risk.get("risk_contributions") or {}),
                "concentration": [
                    {
                        "symbol": item["symbol"],
                        "name": item["name"],
                        "weight_pct": float(item["weight"]) * 100.0,
                        "asset_class": item["asset_class"],
                    }
                    for item in sorted(display_holdings, key=lambda row: row["weight"], reverse=True)
                ],
                "explainability": {
                    "title": "Why this portfolio looks the way it does",
                    "summary": self._risk_structure_summary(health, display_holdings, risk),
                },
            },
            "stress": stress,
            "optimization": optimization,
            "commentary": commentary,
            "loss_reducers": self._build_loss_reducers(stress, optimization, display_holdings),
        }
        await self._write_portfolio_page_cache(cache_key, payload)
        return payload

    async def build_stress_scenario_detail(
        self,
        access_token: str,
        scenario_key: str,
        *,
        lookback_days: int = DEFAULT_LOOKBACK_DAYS,
        force_refresh: bool = False,
    ) -> Dict[str, Any]:
        base_payload = await self.get_portfolio(access_token)
        portfolio = base_payload["portfolio"]
        custom_stress_scenarios = self._load_custom_stress_scenarios(access_token)
        normalized_key = str(scenario_key or "").strip()
        cache_key = self._portfolio_stress_detail_cache_key(
            access_token,
            lookback_days,
            portfolio,
            custom_stress_scenarios,
            normalized_key,
        )

        if not force_refresh:
            cached = await self._read_portfolio_stress_detail_cache(cache_key)
            if cached:
                return cached

        page_payload = await self.build_portfolio_page(
            access_token,
            lookback_days=lookback_days,
            force_refresh=False,
        )
        scenario = self._find_stress_scenario(page_payload.get("stress", {}).get("scenarios") or [], normalized_key)
        if not scenario:
            return {
                "success": False,
                "message": "Stress scenario was not found for the active portfolio.",
                "scenario_key": normalized_key,
            }

        payload = self._build_stress_scenario_detail_payload(
            page_payload=page_payload,
            scenario=scenario,
            cache_key=cache_key,
            cache_hit=False,
        )
        await self._write_portfolio_stress_detail_cache(cache_key, payload)
        return payload

    def _market_cache_date(self) -> str:
        market_date = datetime.now(timezone.utc).date()
        while market_date.weekday() >= 5:
            market_date -= timedelta(days=1)
        return market_date.isoformat()

    def _portfolio_page_cache_key(
        self,
        access_token: str,
        lookback_days: int,
        portfolio: Mapping[str, Any],
        custom_stress_scenarios: Sequence[Mapping[str, Any]],
    ) -> str:
        holdings = [
            {
                "symbol": item.get("symbol"),
                "ticker": item.get("ticker"),
                "category": item.get("category"),
                "weight": round(float(item.get("weight") or 0.0), 8),
                "amount_usd": round(float(item.get("amount_usd") or 0.0), 4),
                "units": round(float(item.get("units") or 0.0), 10),
                "static_input_mode": item.get("static_input_mode"),
            }
            for item in portfolio.get("holdings", [])
        ]
        signature = {
            "schema_version": 5,
            "token": hashlib.sha256(str(access_token or "").encode("utf-8")).hexdigest()[:16],
            "lookback_days": int(lookback_days),
            "market_cache_date": self._market_cache_date(),
            "base_currency": portfolio.get("base_currency"),
            "portfolio_id": portfolio.get("portfolio_id"),
            "reference_method": portfolio.get("reference_method"),
            "static_as_of_date": portfolio.get("static_as_of_date"),
            "holdings": sorted(holdings, key=lambda row: str(row.get("symbol") or row.get("ticker") or "")),
            "custom_stress_scenarios": custom_stress_scenarios,
        }
        digest = hashlib.sha256(json.dumps(signature, sort_keys=True, default=str).encode("utf-8")).hexdigest()
        return f"portfolio_page:{digest}"

    def _portfolio_stress_detail_cache_key(
        self,
        access_token: str,
        lookback_days: int,
        portfolio: Mapping[str, Any],
        custom_stress_scenarios: Sequence[Mapping[str, Any]],
        scenario_key: str,
    ) -> str:
        page_key = self._portfolio_page_cache_key(access_token, lookback_days, portfolio, custom_stress_scenarios)
        signature = {
            "schema_version": 2,
            "page_cache_key": page_key,
            "scenario_key": str(scenario_key or ""),
            "simulation": {
                "steps": 60,
                "paths": 800,
                "intervals": [5, 25, 50, 75, 95],
            },
        }
        digest = hashlib.sha256(json.dumps(signature, sort_keys=True, default=str).encode("utf-8")).hexdigest()
        return f"portfolio_stress_detail:{digest}"

    async def _read_portfolio_page_cache(self, cache_key: str) -> Optional[Dict[str, Any]]:
        if _read_cache_snapshot is None:
            return None
        row = await asyncio.to_thread(_read_cache_snapshot, cache_key)
        if not row:
            return None
        data = row[0] if isinstance(row, (list, tuple)) else row.get("data")
        if not isinstance(data, dict) or not data.get("success"):
            return None
        payload = json.loads(json.dumps(data, default=str))
        payload.setdefault("meta", {})
        payload["meta"]["cache"] = {
            "hit": True,
            "layer": "db",
            "market_cache_date": self._market_cache_date(),
        }
        return payload

    async def _write_portfolio_page_cache(self, cache_key: str, payload: Mapping[str, Any]) -> None:
        if _upsert_cache_snapshot is None:
            return
        await asyncio.to_thread(_upsert_cache_snapshot, cache_key, "portfolio_page", payload)

    async def _read_portfolio_stress_detail_cache(self, cache_key: str) -> Optional[Dict[str, Any]]:
        if _read_cache_snapshot is None:
            return None
        row = await asyncio.to_thread(_read_cache_snapshot, cache_key)
        if not row:
            return None
        data = row[0] if isinstance(row, (list, tuple)) else row.get("data")
        last_updated_at = row[1] if isinstance(row, (list, tuple)) and len(row) > 1 else row.get("last_updated_at")
        if not isinstance(data, dict) or not data.get("success"):
            return None
        payload = json.loads(json.dumps(data, default=str))
        payload.setdefault("meta", {})
        payload["meta"]["cache"] = {
            "hit": True,
            "layer": "db",
            "key": cache_key,
            "last_updated_at": last_updated_at.isoformat() if hasattr(last_updated_at, "isoformat") else None,
            "market_cache_date": self._market_cache_date(),
        }
        return payload

    async def _write_portfolio_stress_detail_cache(self, cache_key: str, payload: Mapping[str, Any]) -> None:
        if _upsert_cache_snapshot is None:
            return
        await asyncio.to_thread(_upsert_cache_snapshot, cache_key, "portfolio_stress", payload)

    def _find_stress_scenario(
        self,
        scenarios: Sequence[Mapping[str, Any]],
        scenario_key: str,
    ) -> Optional[Dict[str, Any]]:
        wanted = str(scenario_key or "").strip()
        if not wanted:
            return None
        for scenario in scenarios or []:
            candidates = {
                str(scenario.get("key") or "").strip(),
                str(scenario.get("scenario_id") or "").strip(),
                str(scenario.get("name") or "").strip(),
            }
            if wanted in candidates:
                return dict(scenario)
        return None

    def _build_stress_scenario_detail_payload(
        self,
        *,
        page_payload: Mapping[str, Any],
        scenario: Mapping[str, Any],
        cache_key: str,
        cache_hit: bool,
    ) -> Dict[str, Any]:
        snapshot = ((page_payload.get("overview") or {}).get("snapshot") or {})
        performance = page_payload.get("performance") or {}
        curve = performance.get("curve") or []
        portfolio = page_payload.get("portfolio") or {}
        meta = page_payload.get("meta") or {}
        base_currency = str(portfolio.get("base_currency") or snapshot.get("base_currency") or DEFAULT_BASE_CURRENCY)
        impact_pct = _safe_float(scenario.get("estimated_impact_pct"))
        current_nav = _safe_float(snapshot.get("reference_nav"), 100.0)
        if curve:
            current_nav = _safe_float((curve[-1] or {}).get("nav"), current_nav)
        stressed_nav = max(0.01, current_nav * (1.0 + impact_pct / 100.0))
        total_value = _safe_float(
            snapshot.get("static_current_value_usd")
            or snapshot.get("static_total_amount_usd")
            or snapshot.get("static_base_invested_usd")
        )

        asset_rows, allocation_shift = self._build_stress_allocation_shift(page_payload, scenario)
        monte_carlo = self._build_stress_monte_carlo(curve, scenario, current_nav=current_nav)
        damage_rows = sorted(asset_rows, key=lambda row: row.get("weighted_impact_pct", 0.0))[:6]
        protection_rows = sorted(asset_rows, key=lambda row: row.get("weighted_impact_pct", 0.0), reverse=True)[:3]
        factor_attribution = [
            {
                "label": item.get("label") or item.get("factor_key") or "Scenario factor",
                "factor_key": item.get("factor_key"),
                "portfolio_impact_pct": _safe_float(item.get("portfolio_impact_pct")),
            }
            for item in scenario.get("factor_attribution") or []
        ]
        factor_attribution.sort(key=lambda row: abs(row["portfolio_impact_pct"]), reverse=True)

        return {
            "success": True,
            "scenario_key": scenario.get("key") or scenario.get("scenario_id") or scenario.get("name"),
            "scenario": {
                "key": scenario.get("key"),
                "scenario_id": scenario.get("scenario_id"),
                "name": scenario.get("name"),
                "group": scenario.get("group"),
                "period": scenario.get("period") or scenario.get("confidence"),
                "severity": scenario.get("severity") or scenario.get("confidence"),
                "description": scenario.get("description"),
                "estimated_impact_pct": impact_pct,
                "caveat": scenario.get("caveat"),
            },
            "loss": {
                "current_nav": current_nav,
                "stressed_nav": stressed_nav,
                "portfolio_hit_pct": impact_pct,
                "loss_per_100k_usd": 100000.0 * impact_pct / 100.0,
                "estimated_loss_usd": (total_value * impact_pct / 100.0) if total_value > 0 else None,
                "total_value_usd": total_value if total_value > 0 else None,
                "base_currency": base_currency,
            },
            "allocation_shift": allocation_shift,
            "damage_drivers": damage_rows,
            "protection_drivers": protection_rows,
            "factor_attribution": factor_attribution[:6],
            "market_context": list(scenario.get("market_context") or [])[:4],
            "reference_curve": [
                {
                    "date": item.get("date"),
                    "nav": _safe_float(item.get("nav"), 100.0),
                    "drawdown_pct": _safe_float(item.get("drawdown_pct")),
                }
                for item in curve[-90:]
            ],
            "monte_carlo": monte_carlo,
            "narrative": self._build_stress_detail_narrative(
                scenario=scenario,
                impact_pct=impact_pct,
                damage_rows=damage_rows,
                protection_rows=protection_rows,
                monte_carlo=monte_carlo,
            ),
            "meta": {
                "as_of": meta.get("as_of"),
                "lookback_days": meta.get("lookback_days"),
                "reference_method": meta.get("reference_method"),
                "cache": {
                    "hit": cache_hit,
                    "layer": "computed" if not cache_hit else "db",
                    "key": cache_key,
                    "market_cache_date": self._market_cache_date(),
                },
                "assumptions": [
                    "The event shock is applied once to current portfolio weights using the same deterministic shock map as the stress list.",
                    "Monte Carlo paths start from the shocked NAV and use the recent reference curve volatility with a scenario volatility uplift.",
                    "The simulation is an interval view for risk intuition, not a forecast or investment recommendation.",
                ],
            },
        }

    def _build_stress_allocation_shift(
        self,
        page_payload: Mapping[str, Any],
        scenario: Mapping[str, Any],
    ) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        holdings = (((page_payload.get("left_rail") or {}).get("holdings")) or [])
        holding_by_symbol = {str(item.get("symbol") or "").upper(): item for item in holdings}
        impacts_by_symbol = {
            str(item.get("symbol") or "").upper(): item
            for item in scenario.get("asset_impacts") or []
        }
        symbols = sorted(
            set(holding_by_symbol.keys()) | set(impacts_by_symbol.keys()),
            key=lambda symbol: -_safe_float((holding_by_symbol.get(symbol) or {}).get("allocation_pct")),
        )

        asset_rows: List[Dict[str, Any]] = []
        stressed_value_units_total = 0.0
        for symbol in symbols:
            holding = holding_by_symbol.get(symbol) or {}
            impact = impacts_by_symbol.get(symbol) or {}
            shock_pct = _safe_float(impact.get("shock_pct"))
            weighted_impact_pct = _safe_float(impact.get("weighted_impact_pct"))
            current_weight_pct = _safe_float(holding.get("allocation_pct"))
            if current_weight_pct <= 0 and abs(shock_pct) > 1e-9:
                current_weight_pct = weighted_impact_pct / shock_pct * 100.0
            current_weight_pct = max(0.0, current_weight_pct)
            stressed_value_units = current_weight_pct * max(0.0, 1.0 + shock_pct / 100.0)
            stressed_value_units_total += stressed_value_units
            asset_rows.append(
                {
                    "symbol": symbol,
                    "name": holding.get("asset") or impact.get("name") or symbol,
                    "asset_class": holding.get("asset_class") or impact.get("asset_class") or "Other",
                    "current_weight_pct": current_weight_pct,
                    "shock_pct": shock_pct,
                    "weighted_impact_pct": weighted_impact_pct,
                    "stressed_value_units": stressed_value_units,
                }
            )

        if stressed_value_units_total <= 0:
            stressed_value_units_total = sum(row["current_weight_pct"] for row in asset_rows) or 1.0

        grouped: Dict[str, Dict[str, Any]] = {}
        for row in asset_rows:
            stressed_weight_pct = row["stressed_value_units"] / stressed_value_units_total * 100.0
            row["stressed_weight_pct"] = stressed_weight_pct
            row["weight_delta_pct"] = stressed_weight_pct - row["current_weight_pct"]
            bucket = grouped.setdefault(
                row["asset_class"],
                {
                    "asset_class": row["asset_class"],
                    "current_weight_pct": 0.0,
                    "stressed_weight_pct": 0.0,
                    "loss_contribution_pct": 0.0,
                    "asset_count": 0,
                },
            )
            bucket["current_weight_pct"] += row["current_weight_pct"]
            bucket["stressed_weight_pct"] += stressed_weight_pct
            bucket["loss_contribution_pct"] += row["weighted_impact_pct"]
            bucket["asset_count"] += 1

        allocation_shift = list(grouped.values())
        for row in allocation_shift:
            row["weight_delta_pct"] = row["stressed_weight_pct"] - row["current_weight_pct"]
        allocation_shift.sort(key=lambda row: row["current_weight_pct"], reverse=True)
        asset_rows.sort(key=lambda row: row["weighted_impact_pct"])
        return asset_rows, allocation_shift

    def _build_stress_monte_carlo(
        self,
        curve: Sequence[Mapping[str, Any]],
        scenario: Mapping[str, Any],
        *,
        current_nav: float,
        steps: int = 60,
        paths: int = 800,
    ) -> Dict[str, Any]:
        returns = np.array(
            [
                _safe_float(point.get("daily_return_pct")) / 100.0
                for point in curve or []
                if point.get("daily_return_pct") is not None
            ],
            dtype=float,
        )
        returns = returns[np.isfinite(returns)]
        if returns.size >= 20:
            daily_mean = float(np.mean(returns))
            daily_volatility = float(np.std(returns, ddof=1))
        else:
            daily_mean = 0.0
            daily_volatility = 0.012

        daily_volatility = max(daily_volatility, 0.002)
        impact = _safe_float(scenario.get("estimated_impact_pct")) / 100.0
        factors = scenario.get("template_factors") or {}
        vol_shift = max(0.0, _safe_float(factors.get("implied_volatility_shift_pct"))) / 100.0
        stress_multiplier = 1.0 + min(1.6, abs(impact) * 3.8 + vol_shift * 0.35)
        stressed_volatility = daily_volatility * stress_multiplier
        stressed_mean = daily_mean - (min(0.0008, abs(impact) / max(steps, 1) * 0.25) if impact < 0 else 0.0)
        start_nav = max(0.01, current_nav * (1.0 + impact))

        seed_source = f"{scenario.get('key') or scenario.get('scenario_id') or scenario.get('name')}:{steps}:{paths}"
        seed = int(hashlib.sha256(seed_source.encode("utf-8")).hexdigest()[:8], 16)
        rng = np.random.default_rng(seed)
        draws = rng.normal(stressed_mean, stressed_volatility, size=(paths, steps))
        draws = np.clip(draws, -0.95, 0.95)
        nav_paths = start_nav * np.cumprod(1.0 + draws, axis=1)
        terminal = nav_paths[:, -1]
        tail_alpha = 0.05
        tail_z = -1.6448536269514722
        tail_density = math.exp(-0.5 * tail_z * tail_z) / math.sqrt(2.0 * math.pi)
        baseline_var_return = daily_mean + tail_z * daily_volatility
        stressed_var_return = stressed_mean + tail_z * stressed_volatility
        baseline_es_return = daily_mean - daily_volatility * tail_density / tail_alpha
        stressed_es_return = stressed_mean - stressed_volatility * tail_density / tail_alpha

        intervals = [
            {
                "step": 0,
                "label": "Now",
                "p05": current_nav,
                "p25": current_nav,
                "p50": current_nav,
                "p75": current_nav,
                "p95": current_nav,
                "mean": current_nav,
            },
            {
                "step": 1,
                "label": "Shock",
                "p05": start_nav,
                "p25": start_nav,
                "p50": start_nav,
                "p75": start_nav,
                "p95": start_nav,
                "mean": start_nav,
            },
        ]
        for idx in range(steps):
            column = nav_paths[:, idx]
            intervals.append(
                {
                    "step": idx + 2,
                    "label": f"+{idx + 1}d",
                    "p05": float(np.percentile(column, 5)),
                    "p25": float(np.percentile(column, 25)),
                    "p50": float(np.percentile(column, 50)),
                    "p75": float(np.percentile(column, 75)),
                    "p95": float(np.percentile(column, 95)),
                    "mean": float(np.mean(column)),
                }
            )

        return {
            "steps": steps,
            "paths": paths,
            "daily_mean_pct": daily_mean * 100.0,
            "daily_volatility_pct": daily_volatility * 100.0,
            "stressed_daily_volatility_pct": stressed_volatility * 100.0,
            "volatility_multiplier": stress_multiplier,
            "intervals": intervals,
            "tail": {
                "confidence_pct": 95.0,
                "baseline_var_95_pct": baseline_var_return * 100.0,
                "stress_var_95_pct": stressed_var_return * 100.0,
                "baseline_expected_shortfall_95_pct": baseline_es_return * 100.0,
                "stress_expected_shortfall_95_pct": stressed_es_return * 100.0,
                "var_widening_pct": (stressed_var_return - baseline_var_return) * 100.0,
                "expected_shortfall_widening_pct": (stressed_es_return - baseline_es_return) * 100.0,
            },
            "terminal": {
                "p05_nav": float(np.percentile(terminal, 5)),
                "p50_nav": float(np.percentile(terminal, 50)),
                "p95_nav": float(np.percentile(terminal, 95)),
                "expected_move_pct": (float(np.mean(terminal)) / current_nav - 1.0) * 100.0 if current_nav > 0 else 0.0,
                "probability_below_current_pct": float(np.mean(terminal < current_nav) * 100.0),
                "probability_recovered_pct": float(np.mean(terminal >= current_nav) * 100.0),
            },
        }

    def _build_stress_detail_narrative(
        self,
        *,
        scenario: Mapping[str, Any],
        impact_pct: float,
        damage_rows: Sequence[Mapping[str, Any]],
        protection_rows: Sequence[Mapping[str, Any]],
        monte_carlo: Mapping[str, Any],
    ) -> Dict[str, Any]:
        damage = damage_rows[0] if damage_rows else {}
        protection = protection_rows[0] if protection_rows else {}
        terminal = monte_carlo.get("terminal") or {}
        bullets = [
            (
                f"{damage.get('symbol') or 'The largest exposure'} contributes the largest modeled loss "
                f"at {float(damage.get('weighted_impact_pct') or 0.0):.1f} percentage points."
            ),
            (
                f"{protection.get('symbol') or 'The best offset'} is the strongest current offset "
                f"at {float(protection.get('weighted_impact_pct') or 0.0):.1f} percentage points."
            ),
            (
                f"After the event shock, the 60-day interval shows a {float(terminal.get('probability_recovered_pct') or 0.0):.0f}% "
                "simulated chance of recovering to or above the current NAV."
            ),
        ]
        headline = (
            f"{scenario.get('name') or 'This scenario'} is modeled as a {abs(impact_pct):.1f}% portfolio drawdown."
            if impact_pct < 0
            else f"{scenario.get('name') or 'This scenario'} is modeled as a {impact_pct:.1f}% portfolio offset."
        )
        return {
            "headline": headline,
            "bullets": bullets,
        }

    def _load_watchlist_assets(self, access_token: str) -> List[Dict[str, Any]]:
        result = user_preference.get_user_preference_assets(access_token)
        assets = result.get("assets") or []
        deduped = {}
        for asset in assets:
            key = f"{asset.get('category')}::{asset.get('ticker')}".lower()
            deduped[key] = asset
        return list(deduped.values())

    def _restore_position_basis_fields(
        self,
        normalized_holdings: Sequence[Mapping[str, Any]],
        source_holdings: Sequence[Mapping[str, Any]],
    ) -> List[Dict[str, Any]]:
        source_by_symbol: Dict[str, Mapping[str, Any]] = {}
        for item in source_holdings:
            ticker = item.get("ticker") or item.get("symbol")
            category = item.get("category")
            name = item.get("name")
            keys = {
                str(item.get("symbol") or "").upper(),
                str(ticker or "").upper(),
            }
            try:
                _, canonical_symbol = canonicalize_symbol(ticker, category, name)
                keys.add(str(canonical_symbol or "").upper())
            except Exception:
                pass
            for key in keys:
                if key:
                    source_by_symbol[key] = item
        restored: List[Dict[str, Any]] = []
        for item in normalized_holdings:
            next_item = dict(item)
            source = source_by_symbol.get(str(item.get("symbol") or item.get("ticker") or "").upper()) or {}
            next_item["amount_usd"] = _safe_float(source.get("amount_usd"))
            next_item["units"] = _safe_float(source.get("units"))
            if source.get("static_input_mode"):
                next_item["static_input_mode"] = source.get("static_input_mode")
            restored.append(next_item)
        return restored

    def _summarize_portfolios(self, portfolios: Sequence[Mapping[str, Any]], active_id: Optional[str]) -> List[Dict[str, Any]]:
        summaries = []
        for index, item in enumerate(portfolios or []):
            portfolio_id = str(item.get("portfolio_id") or f"portfolio-{index + 1}")
            holdings = item.get("holdings") or []
            summaries.append(
                {
                    "portfolio_id": portfolio_id,
                    "name": item.get("name") or "Default Portfolio",
                    "base_currency": str(item.get("base_currency") or DEFAULT_BASE_CURRENCY).upper(),
                    "reference_method": item.get("reference_method") or DEFAULT_REFERENCE_METHOD,
                    "asset_count": len([holding for holding in holdings if str((holding or {}).get("category") or "").lower() != "cash"]),
                    "updated_at": item.get("updated_at"),
                    "is_active": portfolio_id == active_id,
                }
            )
        return summaries

    def _build_effective_portfolio(
        self,
        stored: Mapping[str, Any],
        watchlist_assets: Sequence[Mapping[str, Any]],
        *,
        allow_fallback: bool = True,
    ) -> Dict[str, Any]:
        lookup: Dict[str, Dict[str, Any]] = {}
        for asset in watchlist_assets:
            category = str(asset.get("category") or "stock").lower()
            ticker = str(asset.get("ticker") or "").upper()
            key = f"{category}::{ticker}"
            lookup[key] = {
                "ticker": asset.get("ticker"),
                "name": asset.get("name"),
                "category": category,
            }

        raw_holdings = list((stored or {}).get("holdings") or [])
        warnings: List[str] = []
        is_equal_weight_fallback = False
        reference_method = str((stored or {}).get("reference_method") or DEFAULT_REFERENCE_METHOD)
        if reference_method in {"static", "static_dollar", "buy_and_hold"}:
            reference_method = STATIC_REFERENCE_METHOD
        if not raw_holdings and allow_fallback and watchlist_assets:
            fallback_weight = 1.0 / len(watchlist_assets)
            raw_holdings = [
                {
                    "ticker": asset.get("ticker"),
                    "name": asset.get("name"),
                    "category": asset.get("category"),
                    "weight": fallback_weight,
                }
                for asset in watchlist_assets
            ]
            warnings.append("No saved portfolio allocation was found. SafeCapitAI is using an equal-weight reference basket built from the current watchlist.")
            is_equal_weight_fallback = True
        elif not raw_holdings and allow_fallback:
            raw_holdings = [{"ticker": "CASH", "name": "Cash", "category": "cash", "weight": 1.0}]
            warnings.append("No saved portfolio or watchlist assets were found. SafeCapitAI is showing a cash-only reference portfolio.")

        enriched_holdings = []
        total_amount = sum(
            _safe_float(item.get("amount_usd") or item.get("amount") or item.get("market_value"))
            for item in raw_holdings
        )
        total_units = sum(
            _safe_float(item.get("units") or item.get("quantity") or item.get("shares"))
            for item in raw_holdings
            if str(item.get("category") or "").lower() != "cash"
        )
        for item in raw_holdings:
            category = str(item.get("category") or "stock").lower()
            ticker = str(item.get("ticker") or item.get("symbol") or "").upper()
            match = lookup.get(f"{category}::{ticker}")
            amount_usd = _safe_float(item.get("amount_usd") or item.get("amount") or item.get("market_value"))
            units = _safe_float(item.get("units") or item.get("quantity") or item.get("shares"))
            weight = item.get("weight")
            if reference_method == STATIC_REFERENCE_METHOD and (weight is None or _safe_float(weight) <= 0):
                if total_amount > 0 and amount_usd > 0:
                    weight = amount_usd / total_amount
                elif total_units > 0 and category != "cash" and units > 0:
                    weight = units / total_units
            enriched_holdings.append(
                {
                    "ticker": match.get("ticker") if match else item.get("ticker") or item.get("symbol"),
                    "name": match.get("name") if match else item.get("name") or item.get("ticker") or item.get("symbol"),
                    "category": match.get("category") if match else category,
                    "weight": weight,
                    "amount_usd": amount_usd,
                    "units": units,
                    "static_input_mode": item.get("static_input_mode"),
                }
            )

        normalized_holdings, normalization_warnings = normalize_portfolio_definition(enriched_holdings, default_to_cash=allow_fallback)
        normalized_holdings = self._restore_position_basis_fields(normalized_holdings, enriched_holdings)
        warnings.extend(normalization_warnings)

        available_assets = {}
        for asset in watchlist_assets:
            key = f"{asset.get('category')}::{asset.get('ticker')}".lower()
            available_assets[key] = {
                "ticker": asset.get("ticker"),
                "name": asset.get("name"),
                "category": asset.get("category"),
            }
        for asset in normalized_holdings:
            key = f"{asset.get('category')}::{asset.get('ticker')}".lower()
            available_assets[key] = {
                "ticker": asset.get("ticker"),
                "name": asset.get("name"),
                "category": asset.get("category"),
            }
        available_assets["cash::cash"] = {"ticker": "CASH", "name": "Cash", "category": "cash"}

        return {
            "portfolio_id": (stored or {}).get("portfolio_id") or "default",
            "name": (stored or {}).get("name") or "Default Portfolio",
            "base_currency": str((stored or {}).get("base_currency") or DEFAULT_BASE_CURRENCY).upper(),
            "reference_method": reference_method,
            "static_as_of_date": (stored or {}).get("static_as_of_date"),
            "holdings": normalized_holdings,
            "warnings": warnings,
            "available_assets": list(available_assets.values()),
            "is_equal_weight_fallback": is_equal_weight_fallback,
            "updated_at": (stored or {}).get("updated_at"),
        }

    def _build_static_reference(
        self,
        holdings: Sequence[Mapping[str, Any]],
        price_frame: pd.DataFrame,
        *,
        fallback_reference: pd.DataFrame,
        anchor_date: Optional[str] = None,
    ) -> tuple[List[Dict[str, Any]], pd.DataFrame]:
        if price_frame.empty:
            return [dict(item) for item in holdings], fallback_reference

        risky = [item for item in holdings if not item.get("is_cash") and item.get("symbol") in price_frame.columns]
        cash_amount = sum(_safe_float(item.get("amount_usd")) for item in holdings if item.get("is_cash"))
        risky_amount = sum(_safe_float(item.get("amount_usd")) for item in risky)
        risky_units = sum(_safe_float(item.get("units")) for item in risky)
        has_explicit_static_basis = any(
            _safe_float(item.get("amount_usd")) > 0 or _safe_float(item.get("units")) > 0
            for item in holdings
        )
        if not has_explicit_static_basis and risky_amount <= 0:
            # Legacy static portfolios created before dollar/quantity storage used only weights.
            # Keep those portfolios usable, but do not override explicit user-entered notionals.
            risky_amount = 100000.0 * sum(float(item.get("weight") or 0.0) for item in risky)
            cash_amount = cash_amount or 100000.0 * sum(float(item.get("weight") or 0.0) for item in holdings if item.get("is_cash"))

        units = {}
        base_amounts = {}
        anchor_prices = {}
        anchor_index = price_frame.index[-1]
        if anchor_date:
            try:
                parsed_anchor = pd.Timestamp(anchor_date)
                eligible = price_frame.index[price_frame.index <= parsed_anchor]
                if len(eligible):
                    anchor_index = eligible[-1]
            except Exception:
                anchor_index = price_frame.index[-1]
        for item in risky:
            symbol = item["symbol"]
            series = price_frame[symbol].dropna()
            if series.empty:
                continue
            anchor_series = series[series.index <= anchor_index]
            anchor_price = float(anchor_series.iloc[-1]) if not anchor_series.empty else float(series.iloc[-1])
            explicit_units = _safe_float(item.get("units"))
            amount = _safe_float(item.get("amount_usd"))
            if explicit_units > 0:
                units[symbol] = explicit_units
                base_amounts[symbol] = explicit_units * anchor_price
                anchor_prices[symbol] = anchor_price
                continue
            if amount <= 0 and risky_amount > 0 and risky_units <= 0:
                amount = float(item.get("weight") or 0.0) * (risky_amount + cash_amount)
            if anchor_price > 0 and amount > 0:
                units[symbol] = amount / anchor_price
                base_amounts[symbol] = amount
                anchor_prices[symbol] = anchor_price

        if not units:
            return [dict(item) for item in holdings], fallback_reference

        base_invested = float(sum(base_amounts.values()) + cash_amount)
        if base_invested <= 0:
            return [dict(item) for item in holdings], fallback_reference

        value_frame = price_frame[list(units.keys())].mul(pd.Series(units), axis=1)
        gross_value = value_frame.sum(axis=1) + float(cash_amount)
        gross_value = gross_value[gross_value > 0]
        if gross_value.empty:
            return [dict(item) for item in holdings], fallback_reference

        daily_return = gross_value.pct_change().replace([float("inf"), float("-inf")], 0.0).fillna(0.0)
        nav = gross_value / base_invested * 100.0
        drawdown = nav / nav.cummax() - 1.0
        reference_frame = pd.DataFrame(
            {
                "nav": nav,
                "daily_return": daily_return,
                "drawdown": drawdown,
                "portfolio_value": gross_value,
                "base_invested": base_invested,
                "net_pnl": gross_value - base_invested,
                "net_pnl_pct": gross_value / base_invested - 1.0,
            }
        )
        reference_frame.attrs["reference_base_date"] = anchor_index.date().isoformat()
        reference_frame.attrs["base_invested"] = base_invested

        latest_values = value_frame.loc[gross_value.index[-1]].to_dict()
        latest_total = float(sum(float(value) for value in latest_values.values()) + cash_amount)
        updated_holdings = []
        for item in holdings:
            next_item = dict(item)
            if item.get("is_cash"):
                next_item["weight"] = float(cash_amount) / latest_total if latest_total > 0 else 0.0
                next_item["base_amount_usd"] = float(cash_amount)
                next_item["current_value_usd"] = float(cash_amount)
                next_item["amount_usd"] = float(cash_amount)
                next_item["units"] = None
                next_item["static_anchor_price"] = 1.0
            elif item.get("symbol") in latest_values:
                symbol = item["symbol"]
                current_value = float(latest_values[symbol])
                next_item["weight"] = current_value / latest_total if latest_total > 0 else 0.0
                next_item["base_amount_usd"] = float(base_amounts.get(symbol) or 0.0)
                next_item["current_value_usd"] = current_value
                next_item["amount_usd"] = float(base_amounts.get(symbol) or 0.0)
                next_item["units"] = float(units.get(symbol) or 0.0)
                next_item["static_anchor_price"] = float(anchor_prices.get(symbol) or 0.0)
            next_item["allocation_pct"] = float(next_item.get("weight") or 0.0) * 100.0
            updated_holdings.append(next_item)
        updated_holdings.sort(key=lambda row: row.get("weight", 0.0), reverse=True)
        return updated_holdings, reference_frame

    async def _fetch_historical_data(self, holding: Mapping[str, Any], start_date: str, end_date: str) -> Dict[str, Any]:
        market = str(holding.get("category") or "stock")
        ticker = str(holding.get("symbol") or holding.get("ticker"))
        try:
            result = await self.market_data_service.get_unified_historical_data(
                ticker=ticker,
                start_date=start_date,
                end_date=end_date,
                market=market,
                timespan="day",
            )
        except Exception as exc:
            return {
                "symbol": holding["symbol"],
                "ticker": holding["ticker"],
                "market": market,
                "provider": None,
                "success": False,
                "data": [],
                "error": str(exc),
            }
        return {
            "symbol": holding["symbol"],
            "ticker": holding["ticker"],
            "market": market,
            "provider": result.get("provider"),
            "success": bool(result.get("success")),
            "data": result.get("data") or [],
            "error": result.get("error"),
        }

    def _load_recent_signal_counts(self, symbols: Sequence[str]) -> Dict[str, Dict[str, Any]]:
        result: Dict[str, Dict[str, Any]] = defaultdict(lambda: {"total": 0, "by_module": {"news": 0, "government": 0, "social": 0}})
        if not symbols or not get_cursor or not RealDictCursor:
            return result

        try:
            with get_cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute(
                    """
                    SELECT
                        scores.canonical_asset,
                        scores.message_module,
                        COUNT(*) AS article_count,
                        MAX(articles.published_at) AS latest_at
                    FROM analytics.message_asset_scores scores
                    JOIN analytics.message_news_articles articles
                      ON articles.article_id = scores.article_id
                     AND articles.message_module = scores.message_module
                    WHERE scores.canonical_asset = ANY(%s)
                      AND scores.scoring_version = %s
                      AND articles.published_at >= NOW() - INTERVAL '14 days'
                    GROUP BY scores.canonical_asset, scores.message_module
                    """,
                    (list(symbols), SCORING_VERSION),
                )
                rows = cursor.fetchall() or []
        except Exception:
            return result

        for row in rows:
            symbol = str(row["canonical_asset"])
            module = str(row["message_module"])
            count = int(row["article_count"] or 0)
            result[symbol]["total"] += count
            result[symbol]["by_module"][module] = count
            latest_at = row.get("latest_at")
            if latest_at:
                current = result[symbol].get("latest_at")
                if not current or latest_at > current:
                    result[symbol]["latest_at"] = latest_at
        return result

    def _load_latest_asset_messages(self, symbols: Sequence[str]) -> Dict[str, List[Dict[str, Any]]]:
        payload: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        if not symbols or not get_cursor or not RealDictCursor:
            return payload

        try:
            with get_cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute(
                    """
                    SELECT
                        scores.canonical_asset,
                        scores.message_module,
                        articles.title,
                        articles.source,
                        articles.published_at
                    FROM analytics.message_asset_scores scores
                    JOIN analytics.message_news_articles articles
                      ON articles.article_id = scores.article_id
                     AND articles.message_module = scores.message_module
                    WHERE scores.canonical_asset = ANY(%s)
                      AND scores.scoring_version = %s
                      AND articles.published_at >= NOW() - INTERVAL '14 days'
                    ORDER BY scores.canonical_asset, articles.published_at DESC
                    """,
                    (list(symbols), SCORING_VERSION),
                )
                rows = cursor.fetchall() or []
        except Exception:
            return payload

        for row in rows:
            symbol = str(row["canonical_asset"])
            if len(payload[symbol]) >= 3:
                continue
            payload[symbol].append(
                {
                    "module": row.get("message_module"),
                    "title": row.get("title"),
                    "source": row.get("source"),
                    "published_at": row.get("published_at").isoformat() if row.get("published_at") else None,
                }
            )
        return payload

    def _build_holdings_rows(
        self,
        *,
        original_holdings: Sequence[Mapping[str, Any]],
        analyzed_holdings: Sequence[Mapping[str, Any]],
        history_by_symbol: Mapping[str, Mapping[str, Any]],
        risk: Mapping[str, Any],
        risk_badges: Mapping[str, str],
        recent_signal_counts: Mapping[str, Mapping[str, Any]],
        latest_asset_messages: Mapping[str, Sequence[Mapping[str, Any]]],
    ) -> List[Dict[str, Any]]:
        analyzed_map = {item["symbol"]: item for item in analyzed_holdings}
        correlation = _as_dataframe(risk.get("correlation"))
        rows = []
        for holding in original_holdings:
            symbol = str(holding["symbol"])
            fetched = history_by_symbol.get(symbol) or {}
            series = rows_to_price_series((fetched.get("data") or []))
            last_date = series.index[-1] if not series.empty else None
            stale_days = int((datetime.now(timezone.utc).date() - last_date.date()).days) if last_date is not None else None
            vol = float(risk.get("asset_volatility", {}).get(symbol, annualized_volatility(series.pct_change().fillna(0.0)))) if not series.empty else 0.0
            one_month_return = float((series.iloc[-1] / series.iloc[-22]) - 1.0) if len(series) >= 22 else None
            fallback_badge = {
                "cash": "LOW",
                "crypto": "HIGH",
                "stock": "MEDIUM",
                "forex": "MEDIUM",
                "futures": "MEDIUM",
            }.get(str(holding["category"]), "MEDIUM")
            badge = risk_badges.get(symbol, fallback_badge)
            top_corr = top_correlation_pairs(correlation, symbol)
            counts = recent_signal_counts.get(symbol) or {"total": 0, "by_module": {"news": 0, "government": 0, "social": 0}}
            note_parts = []
            if symbol not in analyzed_map and not holding.get("is_cash"):
                note_parts.append("No sufficient daily history")
            if stale_days is not None and stale_days > STALENESS_WARNING_DAYS:
                note_parts.append(f"Stale price ({stale_days}d)")
            if holding.get("is_cash"):
                note_parts.append("No market volatility")

            rows.append(
                {
                    "asset": holding["name"],
                    "symbol": holding["symbol"],
                    "display_ticker": holding["ticker"],
                    "asset_class": holding["asset_class"],
                    "allocation_pct": float(holding["weight"]) * 100.0,
                    "risk_badge": badge,
                    "one_month_return_pct": None if one_month_return is None else one_month_return * 100.0,
                    "volatility_pct": vol * 100.0,
                    "risk_group": asset_risk_group(holding),
                    "correlation_cluster": top_corr[0]["symbol"] if top_corr else None,
                    "message_indicator": {
                        "total": counts.get("total", 0),
                        "news": counts.get("by_module", {}).get("news", 0),
                        "government": counts.get("by_module", {}).get("government", 0),
                        "social": counts.get("by_module", {}).get("social", 0),
                    },
                    "notes": "; ".join(note_parts) or "Active coverage",
                    "details": {
                        "why_risky": self._holding_risk_explanation(holding, badge, vol, risk.get("risk_contributions", {}).get(symbol, 0.0)),
                        "top_correlations": top_corr,
                        "recent_messages": list(latest_asset_messages.get(symbol) or []),
                    },
                }
            )

        return rows

    def _build_asset_class_breakdown(self, holdings: Sequence[Mapping[str, Any]], risk_contributions: Mapping[str, float]) -> List[Dict[str, Any]]:
        grouped: Dict[str, Dict[str, Any]] = {}
        for holding in holdings:
            asset_class = holding["asset_class"]
            bucket = grouped.setdefault(asset_class, {"asset_class": asset_class, "weight": 0.0, "count": 0, "risk_contribution": 0.0})
            bucket["weight"] += float(holding["weight"])
            bucket["count"] += 1
            bucket["risk_contribution"] += float(risk_contributions.get(holding["symbol"], 0.0))
        ordered = list(grouped.values())
        ordered.sort(key=lambda row: row["weight"], reverse=True)
        for row in ordered:
            row["weight_pct"] = row["weight"] * 100.0
            row["risk_contribution_pct"] = row["risk_contribution"] * 100.0
        return ordered

    def _serialize_curve(self, reference_frame: pd.DataFrame) -> List[Dict[str, Any]]:
        if reference_frame.empty:
            return []
        return [
            {
                "date": index.date().isoformat(),
                "nav": float(row["nav"]),
                "drawdown_pct": float(row["drawdown"]) * 100.0,
                "daily_return_pct": float(row["daily_return"]) * 100.0,
                **(
                    {
                        "portfolio_value": float(row["portfolio_value"]),
                        "base_invested": float(row["base_invested"]),
                        "net_pnl": float(row.get("net_pnl", 0.0)),
                        "net_pnl_pct": float(row.get("net_pnl_pct", 0.0)) * 100.0,
                    }
                    if "portfolio_value" in reference_frame.columns
                    else {}
                ),
            }
            for index, row in reference_frame.tail(BUSINESS_DAYS_PER_YEAR).iterrows()
        ]

    def _build_major_move_days(
        self,
        reference_frame: pd.DataFrame,
        returns_frame: pd.DataFrame,
        analyzed_holdings: Sequence[Mapping[str, Any]],
    ) -> List[Dict[str, Any]]:
        if reference_frame.empty or returns_frame.empty:
            return []
        sorted_moves = reference_frame.iloc[1:].copy()
        sorted_moves["abs_move"] = sorted_moves["daily_return"].abs()
        top_days = sorted_moves.nlargest(MOVE_DAY_COUNT, "abs_move")
        weights = {item["symbol"]: float(item["weight"]) for item in analyzed_holdings if not item.get("is_cash") and item["symbol"] in returns_frame.columns}

        move_days = []
        for index, row in top_days.iterrows():
            if index not in returns_frame.index:
                continue
            daily_returns = returns_frame.loc[index]
            contributions = [
                {
                    "symbol": symbol,
                    "weighted_contribution_pct": float(weights[symbol] * float(daily_returns.get(symbol, 0.0))) * 100.0,
                    "asset_return_pct": float(daily_returns.get(symbol, 0.0)) * 100.0,
                }
                for symbol in weights
            ]
            contributions.sort(key=lambda item: abs(item["weighted_contribution_pct"]), reverse=True)
            top_symbols = [item["symbol"] for item in contributions[:2]]
            nearby_messages = self._load_move_day_context(top_symbols, index.to_pydatetime())
            move_days.append(
                {
                    "date": index.date().isoformat(),
                    "portfolio_return_pct": float(row["daily_return"]) * 100.0,
                    "drawdown_pct": float(row["drawdown"]) * 100.0,
                    "top_contributors": contributions[:3],
                    "nearby_messages": nearby_messages,
                    "explanation": "Approximate contribution based on current weights and daily returns around the move date.",
                }
            )
        move_days.sort(key=lambda item: item["date"], reverse=True)
        return move_days

    def _load_move_day_context(self, symbols: Sequence[str], event_dt: datetime) -> List[Dict[str, Any]]:
        if not symbols or not get_cursor or not RealDictCursor:
            return []
        window_start = event_dt - timedelta(days=MOVE_DAY_MESSAGE_WINDOW_DAYS)
        window_end = event_dt + timedelta(days=MOVE_DAY_MESSAGE_WINDOW_DAYS)
        try:
            with get_cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute(
                    """
                    SELECT
                        scores.canonical_asset,
                        scores.message_module,
                        articles.title,
                        articles.source,
                        articles.published_at,
                        scores.relevance_score,
                        COALESCE(scores.signed_impact_calibrated, scores.signed_impact_raw) AS signed_impact
                    FROM analytics.message_asset_scores scores
                    JOIN analytics.message_news_articles articles
                      ON articles.article_id = scores.article_id
                     AND articles.message_module = scores.message_module
                    WHERE scores.canonical_asset = ANY(%s)
                      AND scores.scoring_version = %s
                      AND articles.published_at BETWEEN %s AND %s
                    ORDER BY
                        COALESCE(scores.relevance_score, 0) DESC,
                        ABS(COALESCE(scores.signed_impact_calibrated, scores.signed_impact_raw, 0)) DESC,
                        articles.published_at DESC
                    LIMIT 4
                    """,
                    (list(symbols), SCORING_VERSION, window_start, window_end),
                )
                rows = cursor.fetchall() or []
        except Exception:
            return []

        return [
            {
                "symbol": row.get("canonical_asset"),
                "module": row.get("message_module"),
                "title": row.get("title"),
                "source": row.get("source"),
                "published_at": row.get("published_at").isoformat() if row.get("published_at") else None,
                "impact": float(row.get("signed_impact") or 0.0),
            }
            for row in rows
        ]

    def _serialize_correlation_matrix(self, correlation: pd.DataFrame) -> Dict[str, Any]:
        if correlation.empty:
            return {"symbols": [], "rows": []}
        symbols = list(correlation.columns)
        rows = []
        for symbol in symbols:
            rows.append(
                {
                    "symbol": symbol,
                    "values": [float(correlation.loc[symbol, peer]) for peer in symbols],
                }
            )
        return {"symbols": symbols, "rows": rows}

    def _serialize_risk_contributors(self, analyzed_holdings: Sequence[Mapping[str, Any]], risk: Mapping[str, Any]) -> List[Dict[str, Any]]:
        contributions = risk.get("risk_contributions") or {}
        rows = []
        for holding in analyzed_holdings:
            if holding.get("is_cash"):
                continue
            symbol = holding["symbol"]
            rows.append(
                {
                    "symbol": symbol,
                    "name": holding["name"],
                    "asset_class": holding["asset_class"],
                    "weight_pct": float(holding["weight"]) * 100.0,
                    "risk_contribution_pct": float(contributions.get(symbol, 0.0)) * 100.0,
                    "asset_volatility_pct": float((risk.get("asset_volatility") or {}).get(symbol, 0.0)) * 100.0,
                }
            )
        rows.sort(key=lambda item: abs(item["risk_contribution_pct"]), reverse=True)
        return rows

    def _aggregate_asset_class_risk(self, analyzed_holdings: Sequence[Mapping[str, Any]], contributions: Mapping[str, float]) -> List[Dict[str, Any]]:
        grouped: Dict[str, float] = defaultdict(float)
        for holding in analyzed_holdings:
            grouped[holding["asset_class"]] += float(contributions.get(holding["symbol"], 0.0))
        rows = [{"asset_class": key, "risk_contribution_pct": value * 100.0} for key, value in grouped.items()]
        rows.sort(key=lambda item: abs(item["risk_contribution_pct"]), reverse=True)
        return rows

    async def _build_preview_optimization_payload(
        self,
        original_holdings: Sequence[Mapping[str, Any]],
        stress_view_scenario: Mapping[str, Any],
    ) -> Dict[str, Any]:
        non_cash_holdings = [item for item in original_holdings if not item.get("is_cash")]
        history_start = (datetime.now(timezone.utc) - timedelta(days=DEFAULT_LOOKBACK_DAYS)).strftime("%Y-%m-%d")
        history_end = datetime.now(timezone.utc).strftime("%Y-%m-%d")

        fetched_histories = await asyncio.gather(
            *[
                self._fetch_historical_data(holding, history_start, history_end)
                for holding in non_cash_holdings
            ]
        ) if non_cash_holdings else []
        history_by_symbol = {item["symbol"]: item for item in fetched_histories}

        valid_symbols = []
        for holding in non_cash_holdings:
            fetched = history_by_symbol.get(holding["symbol"]) or {}
            series = rows_to_price_series((fetched.get("data") or []))
            if len(series) >= MIN_HISTORY_POINTS:
                valid_symbols.append(holding["symbol"])

        analyzed_holdings = [
            item
            for item in original_holdings
            if item.get("is_cash") or item["symbol"] in valid_symbols
        ]
        analyzed_holdings, _ = normalize_portfolio_definition(analyzed_holdings, default_to_cash=True)
        price_frame = build_price_frame({symbol: history_by_symbol[symbol]["data"] for symbol in valid_symbols})
        returns_frame = build_return_frame(price_frame)

        return self._build_optimization_payload(
            analyzed_holdings,
            returns_frame,
            stress_view_scenario=stress_view_scenario,
        )

    def _stress_views_from_scenario(
        self,
        stress_view_scenario: Optional[Mapping[str, Any]],
        risky_holdings: Sequence[Mapping[str, Any]],
    ) -> Dict[str, float]:
        if not stress_view_scenario:
            return {}
        symbols = {str(item["symbol"]) for item in risky_holdings}
        views: Dict[str, float] = {}
        for impact in stress_view_scenario.get("asset_impacts") or []:
            symbol = str((impact or {}).get("symbol") or "")
            if symbol not in symbols:
                continue
            try:
                views[symbol] = float((impact or {}).get("shock_pct") or 0.0) / 100.0
            except (TypeError, ValueError):
                continue
        return views

    def _portfolio_expected_return_pct(
        self,
        returns_frame: pd.DataFrame,
        weights: Mapping[str, float],
        expected_returns: Optional[Mapping[str, float]] = None,
    ) -> float:
        if not weights:
            return 0.0
        if expected_returns:
            return (
                sum(
                    float(weights.get(symbol, 0.0))
                    * float(expected_returns.get(symbol, returns_frame[symbol].mean() * BUSINESS_DAYS_PER_YEAR))
                    for symbol in returns_frame.columns
                )
                * 100.0
            )
        aligned_symbols = [symbol for symbol in weights if symbol in returns_frame.columns]
        if not aligned_symbols:
            return 0.0
        weighted_returns = returns_frame[aligned_symbols].mul(
            [float(weights.get(symbol, 0.0)) for symbol in aligned_symbols],
            axis=1,
        ).sum(axis=1)
        return float(weighted_returns.mean()) * BUSINESS_DAYS_PER_YEAR * 100.0

    def _build_optimization_variant_payload(
        self,
        *,
        analyzed_holdings: Sequence[Mapping[str, Any]],
        risky_holdings: Sequence[Mapping[str, Any]],
        risky_returns: pd.DataFrame,
        cash_weight: float,
        optimizer: Mapping[str, Any],
        frontier: Sequence[Mapping[str, Any]],
        key: str,
        label: str,
        model: str,
        objective: str,
        stress_view_scenario: Optional[Mapping[str, Any]] = None,
    ) -> Optional[Dict[str, Any]]:
        if not optimizer.get("success") or not optimizer.get("weights"):
            return None

        optimized_weights = {
            symbol: float(weight) * (1.0 - cash_weight)
            for symbol, weight in (optimizer.get("weights") or {}).items()
        }
        current_full_weights = {item["symbol"]: float(item["weight"]) for item in risky_holdings}
        expected_returns = optimizer.get("posterior_returns") or None

        current_reference = build_reference_portfolio(risky_returns, current_full_weights)
        optimized_reference = build_reference_portfolio(risky_returns, optimized_weights)
        average_abs_correlation = float(risky_returns.corr().abs().replace(1.0, pd.NA).stack().mean() or 0.0)
        current_health = compute_portfolio_health(
            current_full_weights,
            current_reference["daily_return"],
            average_abs_correlation=average_abs_correlation,
            defensive_share=cash_weight,
        )
        optimized_health = compute_portfolio_health(
            optimized_weights,
            optimized_reference["daily_return"],
            average_abs_correlation=average_abs_correlation,
            defensive_share=cash_weight,
        )

        optimized_allocation = []
        for holding in analyzed_holdings:
            if holding.get("is_cash"):
                optimized_weight_pct = cash_weight * 100.0
            else:
                optimized_weight_pct = optimized_weights.get(holding["symbol"], 0.0) * 100.0
            optimized_allocation.append(
                {
                    "symbol": holding["symbol"],
                    "name": holding["name"],
                    "asset_class": holding["asset_class"],
                    "weight_pct": float(optimized_weight_pct),
                }
            )

        current_allocation = self._serialize_allocations(analyzed_holdings)
        optimized_by_symbol = {item["symbol"]: item for item in optimized_allocation}
        current_total_value_usd = sum(float(item.get("current_value_usd") or 0.0) for item in current_allocation)
        allocation_changes = []
        for current in current_allocation:
            optimized = optimized_by_symbol.get(current["symbol"], current)
            current_weight = float(current.get("weight_pct") or 0.0)
            optimized_weight = float(optimized.get("weight_pct") or 0.0)
            current_value_usd = float(current.get("current_value_usd") or 0.0)
            optimized_value_usd = (
                current_total_value_usd * optimized_weight / 100.0
                if current_total_value_usd > 0
                else None
            )
            allocation_changes.append(
                {
                    "symbol": current["symbol"],
                    "name": current["name"],
                    "asset_class": current["asset_class"],
                    "current_weight_pct": current_weight,
                    "optimized_weight_pct": optimized_weight,
                    "delta_pct": optimized_weight - current_weight,
                    **(
                        {
                            "current_value_usd": current_value_usd,
                            "optimized_value_usd": optimized_value_usd,
                            "trade_value_usd": optimized_value_usd - current_value_usd,
                        }
                        if optimized_value_usd is not None
                        else {}
                    ),
                }
            )
        allocation_changes.sort(key=lambda item: abs(item["delta_pct"]), reverse=True)

        current_point = {
            "risk": annualized_volatility(current_reference["daily_return"]) * 100.0,
            "return": self._portfolio_expected_return_pct(risky_returns, current_full_weights, expected_returns),
            "label": "Current allocation",
        }
        optimized_point = {
            "risk": annualized_volatility(optimized_reference["daily_return"]) * 100.0,
            "return": self._portfolio_expected_return_pct(risky_returns, optimized_weights, expected_returns),
            "label": "Optimized allocation",
        }

        view_scenario_payload = None
        if stress_view_scenario:
            view_scenario_payload = {
                "key": stress_view_scenario.get("key"),
                "scenario_id": stress_view_scenario.get("scenario_id"),
                "name": stress_view_scenario.get("name"),
                "estimated_impact_pct": stress_view_scenario.get("estimated_impact_pct"),
            }

        return {
            "status": "ok",
            "key": key,
            "label": label,
            "model": model,
            "objective": objective,
            "method": optimizer.get("method"),
            "message": optimizer.get("message"),
            "constraints": {
                "preserve_cash_weight": True,
                "max_single_asset_weight_pct": 55.0,
            },
            "basis": {
                "weight_basis": "current_market_value" if current_total_value_usd > 0 else "target_allocation",
                "total_value_usd": current_total_value_usd if current_total_value_usd > 0 else None,
                "cash_weight_pct": cash_weight * 100.0,
                "note": (
                    "Static portfolios optimize from current market-value drift weights. Optimized weights are target rebalance weights; dollar deltas use current total market value."
                    if current_total_value_usd > 0
                    else "Optimization uses the current allocation weights as the reference portfolio."
                ),
            },
            "view_scenario": view_scenario_payload,
            "views": optimizer.get("views") or [],
            "posterior_returns": {
                symbol: float(value) * 100.0
                for symbol, value in (optimizer.get("posterior_returns") or {}).items()
            },
            "frontier": list(frontier or []),
            "current_point": current_point,
            "optimized_point": optimized_point,
            "current_allocation": current_allocation,
            "optimized_allocation": optimized_allocation,
            "allocation_changes": allocation_changes,
            "before_after": {
                "current_volatility_pct": current_point["risk"],
                "optimized_volatility_pct": optimized_point["risk"],
                "current_max_drawdown_pct": compute_max_drawdown(current_reference["nav"]) * 100.0,
                "optimized_max_drawdown_pct": compute_max_drawdown(optimized_reference["nav"]) * 100.0,
                "current_diversification_score": float(current_health["diversification_score"]),
                "optimized_diversification_score": float(optimized_health["diversification_score"]),
            },
        }

    def _build_optimization_payload(
        self,
        analyzed_holdings: Sequence[Mapping[str, Any]],
        returns_frame: pd.DataFrame,
        *,
        stress_view_scenario: Optional[Mapping[str, Any]] = None,
        stress_view_scenarios: Optional[Sequence[Mapping[str, Any]]] = None,
    ) -> Dict[str, Any]:
        risky_holdings = [item for item in analyzed_holdings if not item.get("is_cash") and item["symbol"] in returns_frame.columns]
        cash_weight = float(sum(float(item["weight"]) for item in analyzed_holdings if item.get("is_cash")))
        if len(risky_holdings) < 2:
            return {
                "status": "unavailable",
                "message": "Optimization needs at least two risky assets with sufficient daily history.",
                "current_allocation": self._serialize_allocations(analyzed_holdings),
                "optimized_allocation": self._serialize_allocations(analyzed_holdings),
                "allocation_changes": [],
                "frontier": [],
                "alternatives": [],
            }

        risky_returns = returns_frame[[item["symbol"] for item in risky_holdings]]
        risky_current_weights = {
            item["symbol"]: float(item["weight"]) / max(1.0 - cash_weight, 1e-9)
            for item in risky_holdings
        }
        base_frontier = build_efficient_frontier(risky_returns)
        variants: List[Dict[str, Any]] = []

        gmvp_variant = self._build_optimization_variant_payload(
            analyzed_holdings=analyzed_holdings,
            risky_holdings=risky_holdings,
            risky_returns=risky_returns,
            cash_weight=cash_weight,
            optimizer=optimize_gmvp(risky_returns),
            frontier=base_frontier,
            key="gmvp:min_risk",
            label="GMVP",
            model="gmvp",
            objective="min_risk",
        )
        if gmvp_variant:
            variants.append(gmvp_variant)

        max_sharpe_variant = self._build_optimization_variant_payload(
            analyzed_holdings=analyzed_holdings,
            risky_holdings=risky_holdings,
            risky_returns=risky_returns,
            cash_weight=cash_weight,
            optimizer=optimize_max_sharpe(risky_returns),
            frontier=base_frontier,
            key="max_sharpe:max_sharpe",
            label="Max Sharpe",
            model="max_sharpe",
            objective="max_sharpe",
        )
        if max_sharpe_variant:
            variants.append(max_sharpe_variant)

        scenario_candidates: List[Mapping[str, Any]] = []
        if stress_view_scenario:
            scenario_candidates.append(stress_view_scenario)
        scenario_candidates.extend(stress_view_scenarios or [])
        seen_scenarios = set()
        for scenario in scenario_candidates:
            scenario_key = str(scenario.get("scenario_id") or scenario.get("key") or scenario.get("name") or "")
            if not scenario_key or scenario_key in seen_scenarios:
                continue
            seen_scenarios.add(scenario_key)
            stress_views = self._stress_views_from_scenario(scenario, risky_holdings)
            if not stress_views:
                continue

            for objective, label_suffix in (("min_risk", "Min Risk"), ("max_sharpe", "Max Sharpe")):
                optimizer = optimize_black_litterman(
                    risky_returns,
                    risky_current_weights,
                    stress_views,
                    objective_mode=objective,
                )
                posterior_frontier = build_efficient_frontier(
                    risky_returns,
                    expected_returns_override=optimizer.get("posterior_returns") if optimizer.get("success") else None,
                )
                variant = self._build_optimization_variant_payload(
                    analyzed_holdings=analyzed_holdings,
                    risky_holdings=risky_holdings,
                    risky_returns=risky_returns,
                    cash_weight=cash_weight,
                    optimizer=optimizer,
                    frontier=posterior_frontier or base_frontier,
                    key=f"black_litterman:{objective}:{scenario_key}",
                    label=f"Black-Litterman {label_suffix}",
                    model="black_litterman",
                    objective=objective,
                    stress_view_scenario=scenario,
                )
                if variant:
                    variants.append(variant)

        primary = None
        if stress_view_scenario:
            primary_key = str(stress_view_scenario.get("scenario_id") or stress_view_scenario.get("key") or stress_view_scenario.get("name") or "")
            primary = next(
                (
                    item
                    for item in variants
                    if item.get("model") == "black_litterman"
                    and item.get("objective") == "min_risk"
                    and str((item.get("view_scenario") or {}).get("scenario_id") or (item.get("view_scenario") or {}).get("key") or "") == primary_key
                ),
                None,
            )
        primary = primary or gmvp_variant or max_sharpe_variant or (variants[0] if variants else None)
        if not primary:
            return {
                "status": "unavailable",
                "message": "Optimization solver did not produce a valid allocation.",
                "current_allocation": self._serialize_allocations(analyzed_holdings),
                "optimized_allocation": self._serialize_allocations(analyzed_holdings),
                "allocation_changes": [],
                "frontier": [],
                "alternatives": [],
            }

        return {
            **primary,
            "base_frontier": base_frontier,
            "alternatives": variants,
        }

    def _build_commentary(
        self,
        health: Mapping[str, Any],
        stress: Mapping[str, Any],
        optimization: Mapping[str, Any],
        holdings: Sequence[Mapping[str, Any]],
    ) -> Dict[str, Any]:
        top_positions = ", ".join(item["symbol"] for item in sorted(holdings, key=lambda row: row["weight"], reverse=True)[:2])
        worst = (stress.get("killer_output") or {}).get("worst_scenario") or {}
        best = (stress.get("killer_output") or {}).get("best_protection_scenario") or {}
        optimizer = optimization.get("before_after") or {}
        risk_drop = float(optimizer.get("current_volatility_pct", 0.0)) - float(
            optimizer.get("optimized_volatility_pct", 0.0)
        )
        method_label = "Black-Litterman" if optimization.get("model") == "black_litterman" else "GMVP"

        text = (
            f"The portfolio screens as {str(health.get('label') or 'STRESSED').lower()} on an allocation-based reference basis. "
            f"{top_positions or 'Current positions'} are the main fragility nodes, while {worst.get('name') or 'the broad risk-off scenario'} is the hardest stress in the current set."
        )
        bullets = []
        if risk_drop > 0.1:
            bullets.append(
                f"A constrained {method_label} sleeve lowers reference volatility by {risk_drop:.1f} percentage "
                "points without assuming shorting."
            )
        if best.get("top_protection_driver"):
            bullets.append(
                f"The strongest current loss reducer is {best['top_protection_driver'].get('name') or best['top_protection_driver'].get('symbol')} under {best.get('name')}."
            )
        if health.get("reasons"):
            bullets.append(str(health["reasons"][0]))

        return {
            "text": text,
            "bullets": bullets[:3],
        }

    def _build_loss_reducers(
        self,
        stress: Mapping[str, Any],
        optimization: Mapping[str, Any],
        holdings: Sequence[Mapping[str, Any]],
    ) -> Dict[str, Any]:
        best = (stress.get("killer_output") or {}).get("best_protection_scenario") or {}
        protection_driver = best.get("top_protection_driver") or {}
        optimizer = optimization.get("before_after") or {}
        actions = []
        if protection_driver:
            actions.append(
                {
                    "label": "Best current protection",
                    "value": protection_driver.get("name") or protection_driver.get("symbol"),
                    "detail": f"Shows up as the strongest offset inside {best.get('name') or 'the current scenario set'}.",
                }
            )
        if optimizer:
            model_detail = (
                "Comes from the constrained Black-Litterman comparison using the active stress scenario views."
                if optimization.get("model") == "black_litterman"
                else "Comes from the constrained minimum-variance comparison, not from trade history."
            )
            risk_drop_value = float(optimizer.get("current_volatility_pct", 0.0)) - float(
                optimizer.get("optimized_volatility_pct", 0.0)
            )
            actions.append(
                {
                    "label": "Risk reduction path",
                    "value": f"{risk_drop_value:.1f} pts lower vol",
                    "detail": model_detail,
                }
            )
        defensive_share = sum(float(item["weight"]) for item in holdings if item.get("is_cash") or item["symbol"] == "GOLD")
        actions.append(
            {
                "label": "Defensive sleeve",
                "value": f"{defensive_share * 100.0:.1f}%",
                "detail": "Cash and defensive metals are treated as the first line of downside dampening.",
            }
        )
        return {
            "title": "What reduces your losses?",
            "items": actions[:3],
        }

    def _load_custom_stress_scenarios(self, access_token: str) -> List[Dict[str, Any]]:
        payload = user_preference.get_portfolio_custom_stress_scenarios(access_token)
        raw_items = payload.get("scenarios") if payload.get("success") else []
        if not isinstance(raw_items, list):
            return []

        normalized: List[Dict[str, Any]] = []
        for item in raw_items:
            if not isinstance(item, Mapping):
                continue
            try:
                scenario = self._normalize_custom_stress_scenario(item, existing=item)
            except Exception:
                continue
            if scenario["name"]:
                normalized.append(scenario)

        return sorted(normalized, key=lambda row: row.get("updated_at") or "", reverse=True)[:MAX_CUSTOM_STRESS_SCENARIOS]

    def _normalize_custom_stress_scenario(
        self,
        payload: Optional[Mapping[str, Any]],
        *,
        existing: Optional[Mapping[str, Any]] = None,
        preview: bool = False,
    ) -> Dict[str, Any]:
        current_time = datetime.now(timezone.utc).isoformat()
        scenario_id = str((payload or {}).get("scenario_id") or (existing or {}).get("scenario_id") or uuid4().hex[:12]).strip()
        name = str((payload or {}).get("name") or (existing or {}).get("name") or "").strip()
        description = str((payload or {}).get("description") or (existing or {}).get("description") or "").strip()
        factors = normalize_custom_scenario_factors((payload or {}).get("factors") or (existing or {}).get("factors"))

        return {
            "scenario_id": scenario_id,
            "name": name,
            "description": description,
            "factors": factors,
            "created_at": (existing or {}).get("created_at") or current_time,
            "updated_at": current_time if (payload or {}) else ((existing or {}).get("updated_at") or current_time),
            "is_preview": preview,
        }

    def _metric_card(self, label: str, value: float, suffix: str, help_text: str) -> Dict[str, Any]:
        if suffix == "%":
            display_value = f"{value:.2f}{suffix}" if value >= 0 else f"{value:.2f}{suffix}"
        else:
            display_value = f"{value:.2f}{suffix}"
        return {
            "label": label,
            "value": value,
            "display_value": display_value,
            "help_text": help_text,
        }

    def _resolve_as_of_date(self, history_by_symbol: Mapping[str, Mapping[str, Any]]) -> Optional[str]:
        latest_dates = []
        for item in history_by_symbol.values():
            series = rows_to_price_series(item.get("data") or [])
            if not series.empty:
                latest_dates.append(series.index[-1])
        if not latest_dates:
            return datetime.now(timezone.utc).date().isoformat()
        return max(latest_dates).date().isoformat()

    def _health_summary(self, health: Mapping[str, Any], holdings: Sequence[Mapping[str, Any]]) -> str:
        top_weight = max((float(item["weight"]) for item in holdings), default=0.0) * 100.0
        if health.get("label") == "FRAGILE":
            return f"Fragility is being driven by concentrated positions and stress-sensitive exposures; the largest single allocation is {top_weight:.1f}%."
        if health.get("label") == "STRESSED":
            return f"The portfolio is investable but correlation and concentration are elevated; the largest single allocation is {top_weight:.1f}%."
        return f"Risk is relatively buffered for now, helped by diversification and defensive weight; the largest single allocation is {top_weight:.1f}%."

    def _risk_structure_summary(self, health: Mapping[str, Any], holdings: Sequence[Mapping[str, Any]], risk: Mapping[str, Any]) -> str:
        top_weight = max((float(item["weight"]) for item in holdings if not item.get("is_cash")), default=0.0) * 100.0
        avg_corr = float(risk.get("average_abs_correlation") or 0.0) * 100.0
        return (
            f"Diversification scores {float(health.get('diversification_score') or 0.0):.0f}/100. "
            f"The largest risky sleeve is {top_weight:.1f}% and average absolute cross-asset correlation is about {avg_corr:.0f}%."
        )

    def _holding_risk_explanation(self, holding: Mapping[str, Any], badge: str, volatility: float, risk_contribution: float) -> str:
        if holding.get("is_cash"):
            return "Cash acts as a zero-volatility anchor in the reference portfolio."
        return (
            f"{holding['name']} is tagged {badge.lower()} risk because its annualized daily volatility proxy is {volatility * 100.0:.1f}% "
            f"and its share of reference portfolio risk is about {risk_contribution * 100.0:.1f}%."
        )

    def _serialize_allocations(self, holdings: Sequence[Mapping[str, Any]]) -> List[Dict[str, Any]]:
        return [
            {
                "symbol": item["symbol"],
                "name": item["name"],
                "asset_class": item["asset_class"],
                "weight_pct": float(item["weight"]) * 100.0,
                **(
                    {
                        "base_amount_usd": float(item.get("base_amount_usd") or item.get("amount_usd") or 0.0),
                        "current_value_usd": float(item.get("current_value_usd") or 0.0),
                        "units": None if item.get("units") is None else float(item.get("units") or 0.0),
                    }
                    if item.get("base_amount_usd") is not None or item.get("current_value_usd") is not None
                    else {}
                ),
            }
            for item in holdings
        ]


_PORTFOLIO_SERVICE_SINGLETON: Optional[PortfolioAnalyticsService] = None


def get_portfolio_service() -> PortfolioAnalyticsService:
    global _PORTFOLIO_SERVICE_SINGLETON
    if _PORTFOLIO_SERVICE_SINGLETON is None:
        _PORTFOLIO_SERVICE_SINGLETON = PortfolioAnalyticsService()
    return _PORTFOLIO_SERVICE_SINGLETON
