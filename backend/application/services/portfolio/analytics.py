from __future__ import annotations

from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
from scipy.optimize import minimize


BUSINESS_DAYS_PER_YEAR = 252
DEFAULT_NAV_BASE = 100.0

_CATEGORY_ALIASES = {
    "stock": "stock",
    "stocks": "stock",
    "equity": "stock",
    "equities": "stock",
    "crypto": "crypto",
    "cryptocurrency": "crypto",
    "forex": "forex",
    "fx": "forex",
    "futures": "futures",
    "future": "futures",
    "commodity": "futures",
    "commodities": "futures",
    "cash": "cash",
}

_ASSET_CLASS_LABELS = {
    "stock": "Stocks",
    "crypto": "Crypto",
    "forex": "Forex",
    "futures": "Futures",
    "cash": "Cash",
}

_DEFENSIVE_SYMBOLS = {"GOLD", "XAUUSD", "XAU/USD", "SHY", "IEF", "TLT"}
_GROWTH_BETA_SYMBOLS = {"AAPL", "AMD", "AMZN", "AVGO", "BTC", "COIN", "ETH", "GOOGL", "META", "MSFT", "MSTR", "NVDA", "PLTR", "QQQ", "SOL", "TSLA"}
_CRYPTO_LINKED_STOCKS = {"COIN", "MSTR", "HOOD"}
_SAFE_HAVEN_QUOTES = {"JPY", "CHF"}
_RISK_SENSITIVE_CURRENCIES = {"AUD", "NZD", "CAD", "NOK", "SEK", "GBP", "EUR"}
_CUSTOM_SCENARIO_FACTOR_DEFINITIONS = (
    {
        "key": "equity_market_return_pct",
        "label": "Equity Market Move",
        "group": "Core Market",
        "helper": "Broad equity and risk-asset return shock. Negative values model selloffs.",
        "default": -5.0,
    },
    {
        "key": "implied_volatility_shift_pct",
        "label": "Implied Volatility Shift",
        "group": "Core Market",
        "helper": "Positive values mean volatility rises. Higher volatility usually drags risky assets lower.",
        "default": 30.0,
    },
    {
        "key": "risk_free_rate_shift_pct",
        "label": "Risk-Free Rate Shift",
        "group": "Rates & Credit",
        "helper": "Positive values mean higher discount rates and tighter financial conditions.",
        "default": 1.0,
    },
    {
        "key": "credit_spread_shift_pct",
        "label": "Credit Spread Shift",
        "group": "Rates & Credit",
        "helper": "Positive values mean wider spreads and tighter credit availability.",
        "default": 2.0,
    },
    {
        "key": "crypto_liquidity_shock_pct",
        "label": "Crypto Liquidity Shock",
        "group": "Funding & Liquidity",
        "helper": "Direct crypto funding/liquidity move. Negative values model tighter market depth.",
        "default": -12.0,
    },
    {
        "key": "fx_shock_pct",
        "label": "FX Pair Move",
        "group": "Cross-Asset",
        "helper": "Direct move of the held FX pair. Positive values mean the pair price rises.",
        "default": 0.0,
    },
    {
        "key": "commodity_price_return_pct",
        "label": "Commodity Price Move",
        "group": "Cross-Asset",
        "helper": "Direct move for commodity-linked futures and metals exposures.",
        "default": 0.0,
    },
)
_CUSTOM_SCENARIO_FACTOR_META = {
    item["key"]: item
    for item in _CUSTOM_SCENARIO_FACTOR_DEFINITIONS
}
_SYSTEM_SCENARIO_LIBRARY = (
    {
        "key": "war_russia_ukraine_2022",
        "group": "War & Geopolitics",
        "name": "Russia-Ukraine Invasion",
        "period": "Feb-Mar 2022",
        "description": "European land-war shock with energy supply risk, sanctions, safe-haven demand and technology-stock volatility.",
        "sensitive_factor": "Energy shock + equity beta",
        "confidence": "High",
        "severity": "High",
        "factors": {
            "equity_market_return_pct": -4.5,
            "implied_volatility_shift_pct": 32.0,
            "risk_free_rate_shift_pct": -0.2,
            "credit_spread_shift_pct": 1.1,
            "crypto_liquidity_shock_pct": -8.0,
            "fx_shock_pct": 0.0,
            "commodity_price_return_pct": 12.0,
        },
        "market_context": [
            {"asset": "Broad stocks", "move": "initial selloff then whipsaw", "note": "S&P 500 and Nasdaq saw sharp intraday drawdowns and rebounds."},
            {"asset": "Technology stocks", "move": "higher beta downside", "note": "Nasdaq sensitivity rose as geopolitical risk hit growth duration."},
            {"asset": "Commodities", "move": "energy and metals bid", "note": "Oil moved above $100 during the invasion window; gold benefited as a haven."},
            {"asset": "Crypto", "move": "risk-asset drawdown", "note": "Crypto traded more like high-beta liquidity risk than a reliable haven."},
        ],
    },
    {
        "key": "war_gulf_1990",
        "group": "War & Geopolitics",
        "name": "Gulf War Oil Shock",
        "period": "Aug 1990-Jan 1991",
        "description": "Oil-supply shock after Iraq invaded Kuwait, with recession fear, energy inflation and a later relief rally as military risk cleared.",
        "sensitive_factor": "Oil shock",
        "confidence": "Medium",
        "severity": "Medium",
        "factors": {
            "equity_market_return_pct": -7.0,
            "implied_volatility_shift_pct": 28.0,
            "risk_free_rate_shift_pct": -0.1,
            "credit_spread_shift_pct": 0.8,
            "crypto_liquidity_shock_pct": 0.0,
            "fx_shock_pct": 0.0,
            "commodity_price_return_pct": 18.0,
        },
        "market_context": [
            {"asset": "Broad stocks", "move": "risk-off drawdown", "note": "Equities repriced recession and oil-inflation risk."},
            {"asset": "Technology stocks", "move": "cyclical beta pressure", "note": "Growth proxies are modeled with higher downside beta."},
            {"asset": "Commodities", "move": "oil-led spike", "note": "The 1990 oil price shock was directly linked to Kuwait supply risk."},
            {"asset": "Crypto", "move": "not applicable historically", "note": "Crypto did not exist; model applies modern liquidity beta only if held."},
        ],
    },
    {
        "key": "war_middle_east_escalation",
        "group": "War & Geopolitics",
        "name": "Middle East Escalation",
        "period": "Modern proxy",
        "description": "Regional escalation template for Iran/Gulf conflict risk, combining oil upside, haven demand and risk-asset de-grossing.",
        "sensitive_factor": "Oil + volatility",
        "confidence": "Medium",
        "severity": "High",
        "factors": {
            "equity_market_return_pct": -5.5,
            "implied_volatility_shift_pct": 35.0,
            "risk_free_rate_shift_pct": -0.15,
            "credit_spread_shift_pct": 1.4,
            "crypto_liquidity_shock_pct": -7.0,
            "fx_shock_pct": 0.0,
            "commodity_price_return_pct": 15.0,
        },
        "market_context": [
            {"asset": "Broad stocks", "move": "risk-off", "note": "Equity impact depends on energy intensity and policy response."},
            {"asset": "Technology stocks", "move": "duration and risk-budget pressure", "note": "Higher volatility can force de-risking in growth assets."},
            {"asset": "Commodities", "move": "oil and gold supported", "note": "Energy supply risk and haven demand are the main channels."},
            {"asset": "Crypto", "move": "liquidity-sensitive", "note": "Modeled as vulnerable when dollar liquidity tightens."},
        ],
    },
    {
        "key": "crisis_2008_gfc",
        "group": "Financial Crisis",
        "name": "2008 Global Financial Crisis",
        "period": "Sep 2008-Mar 2009",
        "description": "Banking-system and credit crisis template with equity collapse, credit-spread widening, forced liquidation and policy-rate cuts.",
        "sensitive_factor": "Credit spread shock",
        "confidence": "High",
        "severity": "Extreme",
        "factors": {
            "equity_market_return_pct": -18.0,
            "implied_volatility_shift_pct": 75.0,
            "risk_free_rate_shift_pct": -1.2,
            "credit_spread_shift_pct": 4.5,
            "crypto_liquidity_shock_pct": -20.0,
            "fx_shock_pct": 0.0,
            "commodity_price_return_pct": -12.0,
        },
        "market_context": [
            {"asset": "Broad stocks", "move": "large drawdown", "note": "Systemic deleveraging hit equity beta and cyclicals."},
            {"asset": "Technology stocks", "move": "high beta downside", "note": "Growth and cyclicals suffer in recessionary credit stress."},
            {"asset": "Commodities", "move": "demand destruction", "note": "Industrial demand shock can overwhelm inflation hedges."},
            {"asset": "Crypto", "move": "not applicable historically", "note": "Crypto did not trade in 2008; model applies modern liquidity risk."},
        ],
    },
    {
        "key": "crisis_covid_2020",
        "group": "Financial Crisis",
        "name": "COVID Liquidity Crash",
        "period": "Feb-Mar 2020",
        "description": "Fastest modern bear-market shock with simultaneous equity, credit, commodity and crypto liquidation before policy backstop.",
        "sensitive_factor": "Liquidity + volatility",
        "confidence": "High",
        "severity": "Extreme",
        "factors": {
            "equity_market_return_pct": -15.0,
            "implied_volatility_shift_pct": 85.0,
            "risk_free_rate_shift_pct": -0.9,
            "credit_spread_shift_pct": 3.0,
            "crypto_liquidity_shock_pct": -25.0,
            "fx_shock_pct": 0.0,
            "commodity_price_return_pct": -18.0,
        },
        "market_context": [
            {"asset": "Broad stocks", "move": "fast bear market", "note": "S&P 500 fell roughly one-third from Feb 19 to Mar 23, 2020."},
            {"asset": "Technology stocks", "move": "initial liquidation then leadership", "note": "Tech sold off first, then benefited from stay-at-home and policy liquidity."},
            {"asset": "Commodities", "move": "oil-led collapse", "note": "Energy demand destruction dominated early 2020."},
            {"asset": "Crypto", "move": "sharp drawdown", "note": "BTC fell heavily during the March liquidity dash-for-cash."},
        ],
    },
    {
        "key": "liquidity_crypto_2022",
        "group": "Liquidity Crisis",
        "name": "Crypto Credit Unwind",
        "period": "2022",
        "description": "Digital-asset deleveraging template spanning exchange/credit stress, market-maker withdrawal and high-beta equity spillover.",
        "sensitive_factor": "Crypto liquidity",
        "confidence": "High",
        "severity": "High",
        "factors": {
            "equity_market_return_pct": -3.0,
            "implied_volatility_shift_pct": 24.0,
            "risk_free_rate_shift_pct": 0.2,
            "credit_spread_shift_pct": 1.0,
            "crypto_liquidity_shock_pct": -30.0,
            "fx_shock_pct": 0.0,
            "commodity_price_return_pct": -2.0,
        },
        "market_context": [
            {"asset": "Broad stocks", "move": "limited direct spillover", "note": "Traditional indices are affected mainly through risk appetite."},
            {"asset": "Technology stocks", "move": "crypto-linked names hit", "note": "COIN, MSTR-like exposures are modeled with larger shock transmission."},
            {"asset": "Commodities", "move": "minor direct effect", "note": "Commodity impact is secondary unless global liquidity also tightens."},
            {"asset": "Crypto", "move": "large drawdown", "note": "Primary shock is market depth, leverage and counterparty confidence."},
        ],
    },
)
_SYSTEM_SCENARIO_BY_KEY = {item["key"]: item for item in _SYSTEM_SCENARIO_LIBRARY}


def normalize_category(value: Optional[str]) -> str:
    normalized = str(value or "").strip().lower()
    return _CATEGORY_ALIASES.get(normalized, normalized or "stock")


def get_custom_scenario_factor_definitions() -> List[Dict[str, Any]]:
    return [dict(item) for item in _CUSTOM_SCENARIO_FACTOR_DEFINITIONS]


def normalize_custom_scenario_factors(factors: Optional[Mapping[str, Any]]) -> Dict[str, float]:
    clean: Dict[str, float] = {}
    for definition in _CUSTOM_SCENARIO_FACTOR_DEFINITIONS:
        raw_value = (factors or {}).get(definition["key"], 0.0)
        try:
            clean[definition["key"]] = float(raw_value)
        except (TypeError, ValueError):
            clean[definition["key"]] = 0.0
    return clean


def _scenario_context_metrics(asset_label: str, factors: Mapping[str, Any]) -> Dict[str, float]:
    def factor(key: str) -> float:
        try:
            return float((factors or {}).get(key) or 0.0)
        except (TypeError, ValueError):
            return 0.0

    asset = str(asset_label or "").lower()
    equity = factor("equity_market_return_pct")
    implied_vol = factor("implied_volatility_shift_pct")
    crypto = factor("crypto_liquidity_shock_pct")
    commodity = factor("commodity_price_return_pct")
    fx = factor("fx_shock_pct")
    credit = factor("credit_spread_shift_pct")

    if "tech" in asset or "technology" in asset:
        expected_return = equity * 1.35 - max(0.0, credit) * 0.9
        volatility_shift = implied_vol * 1.15 + abs(equity) * 0.2
    elif "crypto" in asset:
        expected_return = crypto if abs(crypto) > 1e-9 else equity * 1.6
        volatility_shift = max(abs(crypto) * 0.9, implied_vol * 0.85)
    elif "commod" in asset or "gold" in asset or "energy" in asset:
        expected_return = commodity
        volatility_shift = max(abs(commodity) * 0.55, implied_vol * 0.35)
    elif "fx" in asset or "forex" in asset or "dollar" in asset:
        expected_return = fx
        volatility_shift = max(abs(fx) * 0.8, implied_vol * 0.25)
    else:
        expected_return = equity - max(0.0, credit) * 0.55
        volatility_shift = implied_vol + abs(equity) * 0.12

    return {
        "expected_return_pct": round(float(expected_return), 2),
        "volatility_shift_pct": round(float(volatility_shift), 2),
    }


def enrich_market_context(
    market_context: Optional[Sequence[Mapping[str, Any]]],
    factors: Optional[Mapping[str, Any]],
) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for row in market_context or []:
        enriched = dict(row)
        enriched.update(_scenario_context_metrics(str(row.get("asset") or ""), factors or {}))
        rows.append(enriched)
    return rows


def build_custom_market_context(factors: Mapping[str, Any]) -> List[Dict[str, Any]]:
    return enrich_market_context(
        [
            {
                "asset": "Broad stocks",
                "move": "equity beta shock",
                "note": "Broad equity impact uses the scenario equity and credit-spread inputs.",
            },
            {
                "asset": "Technology stocks",
                "move": "growth beta amplifier",
                "note": "Technology proxies amplify equity beta and volatility shocks.",
            },
            {
                "asset": "Commodities",
                "move": "direct commodity leg",
                "note": "Commodity-linked holdings follow the commodity-price input.",
            },
            {
                "asset": "Crypto",
                "move": "liquidity beta leg",
                "note": "Digital assets use the crypto-liquidity input when provided.",
            },
        ],
        factors,
    )


def canonicalize_symbol(ticker: Optional[str], category: Optional[str], name: Optional[str] = None) -> Tuple[str, str]:
    normalized_category = normalize_category(category)
    raw_ticker = str(ticker or "").strip().upper()
    compact = "".join(ch for ch in raw_ticker if ch.isalnum())
    raw_name = str(name or "").strip().upper()

    if normalized_category == "cash" or raw_ticker in {"CASH", "USD CASH"} or raw_name == "CASH":
        return "CASH", "CASH"

    if normalized_category == "forex":
        symbol = compact[:6] if len(compact) >= 6 else compact
        if len(symbol) == 6:
            return f"{symbol[:3]}/{symbol[3:]}", symbol
        return raw_ticker or symbol, symbol or raw_ticker

    if normalized_category == "crypto":
        symbol = compact
        for suffix in ("USDT", "USDC", "USD"):
            if symbol.endswith(suffix) and len(symbol) > len(suffix):
                symbol = symbol[: -len(suffix)]
                break
        return symbol or raw_ticker, symbol or raw_ticker

    if normalized_category == "futures":
        if any(token in {compact, raw_name} for token in {"XAUUSD", "XAU", "GOLD"}):
            return "XAU/USD", "GOLD"
        return raw_ticker or compact, compact or raw_ticker

    return raw_ticker or compact, compact or raw_ticker


def normalize_portfolio_definition(
    holdings: Sequence[Mapping[str, Any]],
    *,
    default_to_cash: bool = True,
) -> Tuple[List[Dict[str, Any]], List[str]]:
    normalized: List[Dict[str, Any]] = []
    warnings: List[str] = []

    for item in holdings or []:
        weight = float(item.get("weight") or item.get("allocation") or item.get("allocation_pct") or 0.0)
        if weight < 0:
            warnings.append(f"Ignored negative allocation for {item.get('ticker') or item.get('name') or 'unknown asset'}.")
            continue
        category = normalize_category(item.get("category"))
        ticker, symbol = canonicalize_symbol(item.get("ticker") or item.get("symbol"), category, item.get("name"))
        normalized.append(
            {
                "ticker": ticker,
                "symbol": symbol,
                "name": str(item.get("name") or ticker or symbol or "Unknown Asset").strip(),
                "category": "cash" if symbol == "CASH" else category,
                "asset_class": _ASSET_CLASS_LABELS.get("cash" if symbol == "CASH" else category, "Stocks"),
                "weight": weight,
                "is_cash": symbol == "CASH",
            }
        )

    total_weight = float(sum(item["weight"] for item in normalized))
    if total_weight <= 0:
        if not default_to_cash:
            return [], ["Portfolio allocations were empty."]
        return (
            [
                {
                    "ticker": "CASH",
                    "symbol": "CASH",
                    "name": "Cash",
                    "category": "cash",
                    "asset_class": "Cash",
                    "weight": 1.0,
                    "is_cash": True,
                }
            ],
            ["No positive allocations were provided. The portfolio was set to cash."],
        )

    if total_weight < 0.999:
        missing_weight = max(0.0, 1.0 - total_weight)
        cash_item = next((item for item in normalized if item["is_cash"]), None)
        if cash_item:
            cash_item["weight"] += missing_weight
        else:
            normalized.append(
                {
                    "ticker": "CASH",
                    "symbol": "CASH",
                    "name": "Cash",
                    "category": "cash",
                    "asset_class": "Cash",
                    "weight": missing_weight,
                    "is_cash": True,
                }
            )
        warnings.append(f"Allocations summed to {total_weight:.2f}; the remaining {missing_weight:.2f} was assigned to cash.")
    elif total_weight > 1.001:
        warnings.append(f"Allocations summed to {total_weight:.2f}; weights were normalized for analytics.")
        for item in normalized:
            item["weight"] = float(item["weight"]) / total_weight

    for item in normalized:
        item["allocation_pct"] = item["weight"] * 100.0

    normalized.sort(key=lambda row: row["weight"], reverse=True)
    return normalized, warnings


def rows_to_price_series(rows: Sequence[Mapping[str, Any]]) -> pd.Series:
    points: List[tuple[pd.Timestamp, float]] = []
    for row in rows or []:
        close_value = row.get("close")
        if close_value is None:
            continue
        if row.get("timestamp") is not None:
            ts = pd.to_datetime(int(row["timestamp"]), unit="ms", utc=True)
        elif row.get("date") is not None:
            ts = pd.to_datetime(str(row["date"]), utc=True)
        else:
            continue
        points.append((ts.normalize(), float(close_value)))
    if not points:
        return pd.Series(dtype=float)
    series = pd.Series(dict(points), dtype=float)
    series = series[~series.index.duplicated(keep="last")]
    return series.sort_index()


def build_price_frame(price_map: Mapping[str, Sequence[Mapping[str, Any]]]) -> pd.DataFrame:
    frames: Dict[str, pd.Series] = {}
    for symbol, rows in (price_map or {}).items():
        series = rows_to_price_series(rows)
        if not series.empty:
            frames[symbol] = series
    if not frames:
        return pd.DataFrame()
    frame = pd.DataFrame(frames).sort_index()
    frame = frame.ffill()
    return frame.dropna(how="all")


def build_return_frame(price_frame: pd.DataFrame) -> pd.DataFrame:
    if price_frame.empty:
        return pd.DataFrame()
    returns = price_frame.pct_change().replace([np.inf, -np.inf], np.nan).fillna(0.0)
    return returns.dropna(how="all")


def build_reference_portfolio(returns_frame: pd.DataFrame, weights: Mapping[str, float], base_nav: float = DEFAULT_NAV_BASE) -> pd.DataFrame:
    if returns_frame.empty:
        return pd.DataFrame(columns=["nav", "daily_return", "drawdown"])
    weight_series = pd.Series(weights, dtype=float)
    weighted_returns = returns_frame.mul(weight_series, axis=1).sum(axis=1)
    nav = (1.0 + weighted_returns).cumprod() * float(base_nav)
    drawdown = nav / nav.cummax() - 1.0
    return pd.DataFrame({"nav": nav, "daily_return": weighted_returns, "drawdown": drawdown})


def compute_max_drawdown(nav_series: pd.Series) -> float:
    if nav_series.empty:
        return 0.0
    drawdown = nav_series / nav_series.cummax() - 1.0
    return float(drawdown.min())


def annualized_volatility(return_series: pd.Series) -> float:
    if return_series.empty or len(return_series) < 2:
        return 0.0
    return float(return_series.std(ddof=0) * np.sqrt(BUSINESS_DAYS_PER_YEAR))


def sharpe_ratio(return_series: pd.Series) -> float:
    if return_series.empty or len(return_series) < 2:
        return 0.0
    std = float(return_series.std(ddof=0))
    if std <= 0:
        return 0.0
    return float((return_series.mean() / std) * np.sqrt(BUSINESS_DAYS_PER_YEAR))


def compute_var_es(return_series: pd.Series, alpha: float = 0.95) -> Tuple[float, float]:
    if return_series.empty:
        return 0.0, 0.0
    quantile = float(np.quantile(return_series.values, 1.0 - alpha))
    tail = return_series[return_series <= quantile]
    expected_shortfall = float(tail.mean()) if not tail.empty else quantile
    return quantile, expected_shortfall


def compute_risk_contributions(returns_frame: pd.DataFrame, weights: Mapping[str, float]) -> Dict[str, Any]:
    if returns_frame.empty:
        return {
            "covariance": pd.DataFrame(),
            "correlation": pd.DataFrame(),
            "portfolio_volatility": 0.0,
            "risk_contributions": {},
            "marginal_contributions": {},
            "asset_volatility": {},
            "average_abs_correlation": 0.0,
        }

    columns = [column for column in returns_frame.columns if column in weights]
    if not columns:
        return {
            "covariance": pd.DataFrame(),
            "correlation": pd.DataFrame(),
            "portfolio_volatility": 0.0,
            "risk_contributions": {},
            "marginal_contributions": {},
            "asset_volatility": {},
            "average_abs_correlation": 0.0,
        }

    aligned_returns = returns_frame[columns]
    covariance = aligned_returns.cov().fillna(0.0) * BUSINESS_DAYS_PER_YEAR
    covariance += np.eye(len(columns)) * 1e-9
    correlation = aligned_returns.corr().fillna(0.0)

    weight_vector = np.array([float(weights[column]) for column in columns], dtype=float)
    covariance_matrix = covariance.to_numpy(dtype=float)
    portfolio_variance = float(weight_vector @ covariance_matrix @ weight_vector)
    portfolio_vol = float(np.sqrt(max(portfolio_variance, 0.0)))

    marginal: Dict[str, float] = {}
    contributions: Dict[str, float] = {}
    if portfolio_variance > 0:
        marginal_vector = covariance_matrix @ weight_vector
        component_variance = weight_vector * marginal_vector
        for idx, column in enumerate(columns):
            marginal[column] = float(marginal_vector[idx] / portfolio_vol) if portfolio_vol > 0 else 0.0
            contributions[column] = float(component_variance[idx] / portfolio_variance)
    else:
        marginal = {column: 0.0 for column in columns}
        contributions = {column: 0.0 for column in columns}

    asset_volatility = {
        column: float(np.sqrt(max(covariance.loc[column, column], 0.0)))
        for column in columns
    }

    off_diag_mask = ~np.eye(len(columns), dtype=bool)
    average_abs_correlation = (
        float(np.abs(correlation.to_numpy(dtype=float)[off_diag_mask]).mean())
        if len(columns) > 1
        else 0.0
    )

    return {
        "covariance": covariance,
        "correlation": correlation,
        "portfolio_volatility": portfolio_vol,
        "risk_contributions": contributions,
        "marginal_contributions": marginal,
        "asset_volatility": asset_volatility,
        "average_abs_correlation": average_abs_correlation,
    }


def diversification_score(weights: Sequence[float], average_abs_correlation: float) -> Tuple[float, float, float]:
    if not weights:
        return 100.0, 1.0, 0.0
    hhi = float(sum(float(weight) ** 2 for weight in weights))
    effective_n = float(1.0 / hhi) if hhi > 0 else 1.0
    if len(weights) <= 1:
        concentration_component = 0.0 if weights else 100.0
    else:
        concentration_component = ((effective_n - 1.0) / max(len(weights) - 1, 1)) * 100.0
    corr_component = (1.0 - min(max(average_abs_correlation, 0.0), 1.0)) * 100.0
    score = float(np.clip((0.58 * concentration_component) + (0.42 * corr_component), 0.0, 100.0))
    return score, effective_n, hhi


def compute_portfolio_health(
    weights: Mapping[str, float],
    portfolio_returns: pd.Series,
    *,
    average_abs_correlation: float,
    defensive_share: float,
) -> Dict[str, Any]:
    ordered_weights = list(weights.values())
    diversification, effective_n, hhi = diversification_score(ordered_weights, average_abs_correlation)
    volatility = annualized_volatility(portfolio_returns)
    _, expected_shortfall = compute_var_es(portfolio_returns, alpha=0.95)

    penalty_components = {
        "Concentration risk": min(max((hhi - 0.18) / 0.22, 0.0), 1.0) * 34.0,
        "Correlation clustering": min(max(average_abs_correlation, 0.0), 1.0) * 24.0,
        "Volatility regime": min(max(volatility / 0.35, 0.0), 1.0) * 22.0,
        "Tail risk": min(max(abs(expected_shortfall) / 0.08, 0.0), 1.0) * 16.0,
    }
    protection_credit = min(max(defensive_share / 0.35, 0.0), 1.0) * 10.0
    score = float(np.clip(100.0 - sum(penalty_components.values()) + protection_credit, 0.0, 100.0))

    if score >= 70.0:
        label = "HEALTHY"
    elif score >= 45.0:
        label = "STRESSED"
    else:
        label = "FRAGILE"

    ordered_penalties = sorted(penalty_components.items(), key=lambda item: item[1], reverse=True)
    reasons = []
    for name, value in ordered_penalties[:3]:
        if name == "Concentration risk":
            reasons.append(f"Top positions dominate allocation and reduce room to diversify downside.")
        elif name == "Correlation clustering":
            reasons.append(f"Major holdings are moving together, which weakens diversification when stress rises.")
        elif name == "Volatility regime":
            reasons.append(f"Reference portfolio volatility is running at {volatility * 100:.1f}% annualized.")
        elif name == "Tail risk":
            reasons.append(f"Worst reference days imply a 95% expected shortfall near {expected_shortfall * 100:.1f}%.")

    return {
        "score": score,
        "label": label,
        "reasons": reasons,
        "penalties": penalty_components,
        "diversification_score": diversification,
        "effective_number_of_assets": effective_n,
        "concentration_index": hhi,
        "portfolio_volatility": volatility,
        "expected_shortfall_95": expected_shortfall,
    }


def assign_risk_badges(
    holdings: Sequence[Mapping[str, Any]],
    *,
    asset_volatility: Mapping[str, float],
    risk_contributions: Mapping[str, float],
    correlation: pd.DataFrame,
) -> Dict[str, str]:
    non_cash = [holding for holding in holdings if not holding.get("is_cash")]
    if not non_cash:
        return {"CASH": "LOW"}

    max_weight = max((float(item["weight"]) for item in non_cash), default=1.0) or 1.0
    max_vol = max((float(asset_volatility.get(item["symbol"], 0.0)) for item in non_cash), default=1.0) or 1.0
    max_rc = max((abs(float(risk_contributions.get(item["symbol"], 0.0))) for item in non_cash), default=1.0) or 1.0
    badges: Dict[str, str] = {}

    for holding in holdings:
        symbol = str(holding["symbol"])
        if holding.get("is_cash"):
            badges[symbol] = "LOW"
            continue
        avg_corr = 0.0
        if symbol in correlation.index and len(correlation.columns) > 1:
            peers = [peer for peer in correlation.columns if peer != symbol]
            avg_corr = float(np.mean([abs(float(correlation.loc[symbol, peer])) for peer in peers])) if peers else 0.0

        risk_score = (
            0.38 * (float(holding["weight"]) / max_weight)
            + 0.37 * (float(asset_volatility.get(symbol, 0.0)) / max_vol)
            + 0.17 * (abs(float(risk_contributions.get(symbol, 0.0))) / max_rc)
            + 0.08 * avg_corr
        )
        if risk_score >= 0.68:
            badges[symbol] = "HIGH"
        elif risk_score >= 0.36:
            badges[symbol] = "MEDIUM"
        else:
            badges[symbol] = "LOW"

    return badges


def asset_risk_group(holding: Mapping[str, Any]) -> str:
    symbol = str(holding.get("symbol") or "").upper()
    category = normalize_category(holding.get("category"))
    if category == "cash":
        return "Defensive ballast"
    if category == "crypto":
        return "Crypto beta"
    if category == "forex":
        return "Macro FX"
    if category == "futures":
        return "Commodity hedge" if symbol == "GOLD" else "Commodity risk"
    if symbol in _GROWTH_BETA_SYMBOLS:
        return "Growth beta"
    return "Cyclical equity"


def top_correlation_pairs(correlation: pd.DataFrame, symbol: str, limit: int = 3) -> List[Dict[str, Any]]:
    if correlation.empty or symbol not in correlation.index:
        return []
    pairs = []
    for peer in correlation.columns:
        if peer == symbol:
            continue
        pairs.append({"symbol": peer, "correlation": float(correlation.loc[symbol, peer])})
    pairs.sort(key=lambda row: abs(row["correlation"]), reverse=True)
    return pairs[:limit]


def portfolio_snapshot_metrics(holdings: Sequence[Mapping[str, Any]], risk_by_symbol: Mapping[str, float]) -> Dict[str, Any]:
    cash_share = float(sum(float(item["weight"]) for item in holdings if item.get("is_cash")))
    defensive_share = float(
        sum(
            float(item["weight"])
            for item in holdings
            if item.get("is_cash") or str(item.get("symbol") or "").upper() in _DEFENSIVE_SYMBOLS
        )
    )
    return {
        "cash_share": cash_share,
        "defensive_share": defensive_share,
        "reference_nav": DEFAULT_NAV_BASE,
        "asset_count": len([item for item in holdings if not item.get("is_cash")]),
        "total_risk_share": float(sum(abs(float(value)) for value in risk_by_symbol.values())),
    }


def scenario_shock_for_holding(holding: Mapping[str, Any], scenario_key: str) -> float:
    symbol = str(holding.get("symbol") or "").upper()
    category = normalize_category(holding.get("category"))
    if category == "cash":
        return 0.0

    event_scenario = _SYSTEM_SCENARIO_BY_KEY.get(str(scenario_key or ""))
    if event_scenario:
        return float(sum(custom_scenario_components_for_holding(holding, event_scenario.get("factors") or {}).values()))

    if scenario_key == "market_shake":
        if category == "stock":
            return -0.10 if symbol in _GROWTH_BETA_SYMBOLS else -0.075
        if category == "crypto":
            return -0.14
        if category == "futures":
            return 0.035 if symbol == "GOLD" else -0.03
        if category == "forex":
            return _forex_shock(symbol, mode="risk_off")

    if scenario_key == "rate_surprise":
        if category == "stock":
            return -0.07 if symbol in _GROWTH_BETA_SYMBOLS else -0.045
        if category == "crypto":
            return -0.075
        if category == "futures":
            return -0.02 if symbol == "GOLD" else -0.01
        if category == "forex":
            return _forex_shock(symbol, mode="usd_hawkish")

    if scenario_key == "crypto_liquidity_shock":
        if category == "stock":
            return -0.06 if symbol in _CRYPTO_LINKED_STOCKS else -0.015
        if category == "crypto":
            return -0.18
        if category == "futures":
            return 0.018 if symbol == "GOLD" else -0.005
        if category == "forex":
            return _forex_shock(symbol, mode="crypto_stress")

    return 0.0


def _compact_fx_symbol(symbol: str) -> str:
    return "".join(ch for ch in str(symbol or "").upper() if ch.isalpha())


def _factor_label(factor_key: str) -> str:
    meta = _CUSTOM_SCENARIO_FACTOR_META.get(factor_key)
    return str(meta.get("label")) if meta else str(factor_key).replace("_", " ").title()


def _scale_components_to_cap(components: Mapping[str, float], *, cap: float = 0.95) -> Dict[str, float]:
    total = float(sum(components.values()))
    if total == 0:
        return {key: 0.0 for key in components}
    clipped = float(np.clip(total, -cap, cap))
    if abs(clipped - total) < 1e-9:
        return {key: float(value) for key, value in components.items()}
    scale = clipped / total
    return {key: float(value) * scale for key, value in components.items()}


def _custom_forex_components(symbol: str, factors: Mapping[str, float]) -> Dict[str, float]:
    compact = _compact_fx_symbol(symbol)
    if len(compact) != 6:
        return {
            "fx_shock_pct": float(factors.get("fx_shock_pct", 0.0)) / 100.0,
        }

    base, quote = compact[:3], compact[3:]
    equity = float(factors.get("equity_market_return_pct", 0.0)) / 100.0
    rates = float(factors.get("risk_free_rate_shift_pct", 0.0)) / 100.0
    credit = float(factors.get("credit_spread_shift_pct", 0.0)) / 100.0
    direct_fx = float(factors.get("fx_shock_pct", 0.0)) / 100.0

    components: Dict[str, float] = {
        "fx_shock_pct": direct_fx,
        "equity_market_return_pct": 0.0,
        "risk_free_rate_shift_pct": 0.0,
        "credit_spread_shift_pct": 0.0,
    }

    if quote == "USD":
        components["risk_free_rate_shift_pct"] = -0.28 * rates
        if base in _RISK_SENSITIVE_CURRENCIES:
            components["equity_market_return_pct"] = 0.12 * equity
            components["credit_spread_shift_pct"] = -0.08 * credit
        elif base in _SAFE_HAVEN_QUOTES:
            components["equity_market_return_pct"] = -0.06 * equity
            components["credit_spread_shift_pct"] = 0.05 * credit
    elif base == "USD":
        components["risk_free_rate_shift_pct"] = 0.28 * rates
        if quote in _RISK_SENSITIVE_CURRENCIES:
            components["equity_market_return_pct"] = -0.10 * equity
            components["credit_spread_shift_pct"] = 0.07 * credit
        elif quote in _SAFE_HAVEN_QUOTES:
            components["equity_market_return_pct"] = 0.06 * equity
            components["credit_spread_shift_pct"] = -0.05 * credit

    return components


def custom_scenario_components_for_holding(
    holding: Mapping[str, Any],
    factors: Mapping[str, float],
) -> Dict[str, float]:
    symbol = str(holding.get("symbol") or "").upper()
    category = normalize_category(holding.get("category"))
    growth_like = symbol in _GROWTH_BETA_SYMBOLS
    crypto_linked = symbol in _CRYPTO_LINKED_STOCKS
    defensive_duration = symbol in {"SHY", "IEF", "TLT"}

    equity = float(factors.get("equity_market_return_pct", 0.0)) / 100.0
    vol = float(factors.get("implied_volatility_shift_pct", 0.0)) / 100.0
    rates = float(factors.get("risk_free_rate_shift_pct", 0.0)) / 100.0
    credit = float(factors.get("credit_spread_shift_pct", 0.0)) / 100.0
    crypto_liq = float(factors.get("crypto_liquidity_shock_pct", 0.0)) / 100.0
    commodity = float(factors.get("commodity_price_return_pct", 0.0)) / 100.0

    if category == "cash":
        return {}

    if category == "stock":
        if defensive_duration:
            return _scale_components_to_cap(
                {
                    "equity_market_return_pct": 0.14 * equity,
                    "implied_volatility_shift_pct": -0.06 * vol,
                    "risk_free_rate_shift_pct": -0.72 * rates,
                    "credit_spread_shift_pct": -0.12 * credit,
                }
            )
        return _scale_components_to_cap(
            {
                "equity_market_return_pct": (1.12 if growth_like else 0.92) * equity,
                "implied_volatility_shift_pct": (-0.30 if growth_like else -0.18) * vol,
                "risk_free_rate_shift_pct": (-0.34 if growth_like else -0.20) * rates,
                "credit_spread_shift_pct": (-0.30 if growth_like else -0.18) * credit,
                "crypto_liquidity_shock_pct": (0.34 if crypto_linked else 0.0) * crypto_liq,
            }
        )

    if category == "crypto":
        return _scale_components_to_cap(
            {
                "equity_market_return_pct": 0.45 * equity,
                "implied_volatility_shift_pct": -0.20 * vol,
                "risk_free_rate_shift_pct": -0.10 * rates,
                "credit_spread_shift_pct": -0.06 * credit,
                "crypto_liquidity_shock_pct": 1.0 * crypto_liq,
            }
        )

    if category == "futures":
        if symbol in {"GOLD", "XAUUSD", "XAU/USD"}:
            return _scale_components_to_cap(
                {
                    "commodity_price_return_pct": 1.0 * commodity,
                    "equity_market_return_pct": -0.08 * equity,
                    "implied_volatility_shift_pct": 0.10 * vol,
                    "risk_free_rate_shift_pct": -0.20 * rates,
                    "credit_spread_shift_pct": 0.06 * credit,
                }
            )
        return _scale_components_to_cap(
            {
                "commodity_price_return_pct": 0.85 * commodity,
                "equity_market_return_pct": 0.18 * equity,
                "implied_volatility_shift_pct": -0.08 * vol,
                "risk_free_rate_shift_pct": -0.05 * rates,
                "credit_spread_shift_pct": -0.08 * credit,
            }
        )

    if category == "forex":
        return _scale_components_to_cap(_custom_forex_components(symbol, factors))

    return {}


def _forex_shock(symbol: str, *, mode: str) -> float:
    compact = "".join(ch for ch in str(symbol or "").upper() if ch.isalpha())
    if len(compact) != 6:
        return 0.0
    base, quote = compact[:3], compact[3:]

    if mode == "risk_off":
        if quote == "USD" and base in _RISK_SENSITIVE_CURRENCIES:
            return -0.022
        if base == "USD" and quote in _SAFE_HAVEN_QUOTES:
            return -0.018
        if base == "USD" and quote in _RISK_SENSITIVE_CURRENCIES:
            return 0.015
        return -0.008 if quote == "USD" else 0.0

    if mode == "usd_hawkish":
        if quote == "USD":
            return -0.018 if base in {"AUD", "NZD"} else -0.012
        if base == "USD":
            return 0.012 if quote not in _SAFE_HAVEN_QUOTES else 0.004
        return 0.0

    if mode == "crypto_stress":
        if quote == "USD" and base in {"AUD", "NZD", "CAD"}:
            return -0.008
        if base == "USD" and quote in _SAFE_HAVEN_QUOTES:
            return -0.004
        return 0.0

    return 0.0


def _summarize_scenario_results(scenarios: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    scenario_list = [dict(item) for item in scenarios]
    worst = min(scenario_list, key=lambda item: item["estimated_impact_pct"], default=None)
    best = max(scenario_list, key=lambda item: item["estimated_impact_pct"], default=None)

    factor_scores: Dict[str, float] = {}
    for scenario in scenario_list:
        for factor in scenario.get("factor_attribution") or []:
            label = str(factor.get("label") or factor.get("factor_key") or "Scenario sensitivity")
            factor_scores[label] = max(
                factor_scores.get(label, 0.0),
                abs(float(factor.get("portfolio_impact_pct") or 0.0)),
            )

    factor_name, factor_value = max(
        factor_scores.items(),
        key=lambda item: item[1],
        default=("Diversification", 0.0),
    )

    return {
        "scenarios": scenario_list,
        "killer_output": {
            "worst_scenario": worst,
            "best_protection_scenario": best,
            "most_sensitive_factor": {
                "factor": factor_name,
                "estimated_portfolio_hit_pct": factor_value,
            },
        },
    }


def compute_custom_scenario_impact(
    holdings: Sequence[Mapping[str, Any]],
    scenario: Mapping[str, Any],
) -> Dict[str, Any]:
    factor_inputs = normalize_custom_scenario_factors((scenario or {}).get("factors"))
    factor_totals: Dict[str, float] = {key: 0.0 for key in factor_inputs}
    asset_impacts = []
    estimated_impact = 0.0

    for holding in holdings:
        components = custom_scenario_components_for_holding(holding, factor_inputs)
        total_shock = float(sum(components.values()))
        weighted_impact = float(holding["weight"]) * total_shock
        estimated_impact += weighted_impact

        for factor_key, factor_value in components.items():
            factor_totals[factor_key] = factor_totals.get(factor_key, 0.0) + (float(holding["weight"]) * float(factor_value))

        asset_impacts.append(
            {
                "symbol": holding["symbol"],
                "name": holding["name"],
                "asset_class": holding["asset_class"],
                "shock_pct": total_shock * 100.0,
                "weighted_impact_pct": weighted_impact * 100.0,
                "factor_breakdown": {
                    factor_key: component * 100.0
                    for factor_key, component in components.items()
                    if abs(component) > 1e-9
                },
            }
        )

    asset_impacts.sort(key=lambda row: row["weighted_impact_pct"])
    top_damage = asset_impacts[0] if asset_impacts else None
    protection = max(asset_impacts, key=lambda row: row["weighted_impact_pct"], default=None)
    factor_attribution = [
        {
            "factor_key": factor_key,
            "label": _factor_label(factor_key),
            "portfolio_impact_pct": factor_value * 100.0,
        }
        for factor_key, factor_value in sorted(
            factor_totals.items(),
            key=lambda item: abs(item[1]),
            reverse=True,
        )
        if abs(factor_value) > 1e-9
    ]
    top_factor = factor_attribution[0]["label"] if factor_attribution else "Custom factor mix"

    return {
        "key": str((scenario or {}).get("scenario_id") or (scenario or {}).get("key") or "custom_scenario"),
        "scenario_id": (scenario or {}).get("scenario_id"),
        "name": str((scenario or {}).get("name") or "Custom Scenario"),
        "description": str((scenario or {}).get("description") or "User-defined extreme market scenario."),
        "sensitive_factor": top_factor,
        "confidence": "User-defined",
        "estimated_impact_pct": estimated_impact * 100.0,
        "top_damage_driver": top_damage,
        "top_protection_driver": protection,
        "asset_impacts": asset_impacts,
        "factor_attribution": factor_attribution,
        "caveat": "User-defined deterministic shock map applied to the current allocation across macro and cross-asset factors.",
        "scenario_origin": "custom",
        "is_custom": True,
        "market_context": build_custom_market_context(factor_inputs),
        "template_factors": factor_inputs,
        "created_at": (scenario or {}).get("created_at"),
        "updated_at": (scenario or {}).get("updated_at"),
    }


def compute_scenario_impacts(
    holdings: Sequence[Mapping[str, Any]],
    *,
    custom_scenarios: Optional[Sequence[Mapping[str, Any]]] = None,
) -> Dict[str, Any]:
    scenario_defs = [dict(item) for item in _SYSTEM_SCENARIO_LIBRARY]

    scenarios = []

    for scenario in scenario_defs:
        asset_impacts = []
        estimated_impact = 0.0
        for holding in holdings:
            shock = scenario_shock_for_holding(holding, scenario["key"])
            weighted_impact = float(holding["weight"]) * shock
            estimated_impact += weighted_impact
            asset_impacts.append(
                {
                    "symbol": holding["symbol"],
                    "name": holding["name"],
                    "asset_class": holding["asset_class"],
                    "shock_pct": shock * 100.0,
                    "weighted_impact_pct": weighted_impact * 100.0,
                }
            )
        asset_impacts.sort(key=lambda row: row["weighted_impact_pct"])
        top_damage = asset_impacts[0] if asset_impacts else None
        protection = max(asset_impacts, key=lambda row: row["weighted_impact_pct"], default=None)
        scenarios.append(
            {
                **scenario,
                "estimated_impact_pct": estimated_impact * 100.0,
                "top_damage_driver": top_damage,
                "top_protection_driver": protection,
                "asset_impacts": asset_impacts,
                "factor_attribution": [
                    {
                        "factor_key": scenario["key"],
                        "label": scenario["sensitive_factor"],
                        "portfolio_impact_pct": estimated_impact * 100.0,
                    }
                ],
                "caveat": "Deterministic scenario shocks are mapped by asset class and a small set of transparent overrides.",
                "scenario_origin": "system",
                "is_custom": False,
                "group": scenario.get("group"),
                "period": scenario.get("period"),
                "severity": scenario.get("severity"),
                "market_context": enrich_market_context(scenario.get("market_context") or [], scenario.get("factors") or {}),
                "template_factors": scenario.get("factors") or {},
            }
        )

    for custom_scenario in custom_scenarios or []:
        scenarios.append(compute_custom_scenario_impact(holdings, custom_scenario))

    return _summarize_scenario_results(scenarios)


def optimize_gmvp(
    returns_frame: pd.DataFrame,
    *,
    max_weight: float = 0.55,
) -> Dict[str, Any]:
    if returns_frame.empty or returns_frame.shape[1] < 2:
        return {"success": False, "message": "At least two risky assets with sufficient history are needed."}

    columns = list(returns_frame.columns)
    covariance = returns_frame.cov().fillna(0.0).to_numpy(dtype=float) * BUSINESS_DAYS_PER_YEAR
    covariance += np.eye(len(columns)) * 1e-8

    max_weight = max(max_weight, 1.0 / len(columns))
    bounds = tuple((0.0, max_weight) for _ in columns)
    x0 = np.full(len(columns), 1.0 / len(columns), dtype=float)

    def objective(weights: np.ndarray) -> float:
        return float(weights @ covariance @ weights)

    constraints = ({"type": "eq", "fun": lambda weights: np.sum(weights) - 1.0},)
    result = minimize(objective, x0=x0, method="SLSQP", bounds=bounds, constraints=constraints)
    if not result.success:
        inverse_diag = 1.0 / np.clip(np.diag(covariance), 1e-8, None)
        fallback = inverse_diag / inverse_diag.sum()
        return {
            "success": True,
            "weights": {column: float(value) for column, value in zip(columns, fallback)},
            "message": "GMVP used an inverse-variance fallback after the constrained solver failed.",
            "used_fallback": True,
        }

    return {
        "success": True,
        "weights": {column: float(value) for column, value in zip(columns, result.x)},
        "message": "GMVP solved successfully.",
        "used_fallback": False,
    }


def optimize_max_sharpe(
    returns_frame: pd.DataFrame,
    *,
    max_weight: float = 0.55,
    risk_free_rate: float = 0.0,
) -> Dict[str, Any]:
    if returns_frame.empty or returns_frame.shape[1] < 2:
        return {"success": False, "message": "At least two risky assets with sufficient history are needed."}

    columns = list(returns_frame.columns)
    covariance = returns_frame.cov().fillna(0.0).to_numpy(dtype=float) * BUSINESS_DAYS_PER_YEAR
    covariance += np.eye(len(columns)) * 1e-8
    expected_returns = returns_frame.mean().to_numpy(dtype=float) * BUSINESS_DAYS_PER_YEAR

    max_weight = max(max_weight, 1.0 / len(columns))
    bounds = tuple((0.0, max_weight) for _ in columns)
    x0 = np.full(len(columns), 1.0 / len(columns), dtype=float)

    def objective(weights: np.ndarray) -> float:
        variance = float(weights @ covariance @ weights)
        volatility = float(np.sqrt(max(variance, 1e-12)))
        expected_return = float(expected_returns @ weights)
        return -((expected_return - risk_free_rate) / volatility)

    constraints = ({"type": "eq", "fun": lambda weights: np.sum(weights) - 1.0},)
    result = minimize(objective, x0=x0, method="SLSQP", bounds=bounds, constraints=constraints)
    if not result.success:
        gmvp = optimize_gmvp(returns_frame, max_weight=max_weight)
        if not gmvp.get("success"):
            return {"success": False, "message": "Max Sharpe optimization failed and GMVP fallback was unavailable."}
        return {
            **gmvp,
            "model": "gmvp_fallback",
            "objective": "max_sharpe",
            "method": "Long-only GMVP fallback after Max Sharpe solver failure",
            "message": "Max Sharpe solver failed; GMVP fallback was used.",
        }

    return {
        "success": True,
        "model": "max_sharpe",
        "objective": "max_sharpe",
        "method": "Long-only Max Sharpe with preserved cash sleeve",
        "weights": {column: float(value) for column, value in zip(columns, result.x)},
        "message": "Max Sharpe solved successfully.",
        "used_fallback": False,
    }


def optimize_black_litterman(
    returns_frame: pd.DataFrame,
    market_weights: Mapping[str, float],
    absolute_views: Mapping[str, float],
    *,
    max_weight: float = 0.55,
    risk_aversion: float = 2.5,
    tau: float = 0.05,
    view_confidence: float = 0.65,
    objective_mode: str = "mean_variance",
) -> Dict[str, Any]:
    if returns_frame.empty or returns_frame.shape[1] < 2:
        return {"success": False, "message": "At least two risky assets with sufficient history are needed."}

    columns = list(returns_frame.columns)
    view_symbols = [symbol for symbol in columns if symbol in absolute_views]
    if not view_symbols:
        return {
            "success": False,
            "message": "Black-Litterman needs at least one stress view for an analyzable risky asset.",
        }

    covariance = returns_frame.cov().fillna(0.0).to_numpy(dtype=float) * BUSINESS_DAYS_PER_YEAR
    covariance += np.eye(len(columns)) * 1e-8

    raw_market = np.array([float(market_weights.get(column, 0.0)) for column in columns], dtype=float)
    if raw_market.sum() <= 0:
        raw_market = np.full(len(columns), 1.0 / len(columns), dtype=float)
    market_vector = raw_market / raw_market.sum()

    risk_aversion = max(float(risk_aversion), 1e-6)
    tau = max(float(tau), 1e-6)
    confidence = float(np.clip(view_confidence, 0.01, 0.99))

    prior_returns = risk_aversion * covariance @ market_vector
    tau_covariance = tau * covariance

    symbol_index = {symbol: index for index, symbol in enumerate(columns)}
    picking_matrix = np.zeros((len(view_symbols), len(columns)), dtype=float)
    view_vector = np.zeros(len(view_symbols), dtype=float)
    for row_index, symbol in enumerate(view_symbols):
        picking_matrix[row_index, symbol_index[symbol]] = 1.0
        view_vector[row_index] = float(absolute_views[symbol])

    view_variance = picking_matrix @ tau_covariance @ picking_matrix.T
    omega = np.diag(np.clip(np.diag(view_variance), 1e-8, None)) * ((1.0 - confidence) / confidence)

    try:
        inverse_tau_covariance = np.linalg.pinv(tau_covariance)
        inverse_omega = np.linalg.pinv(omega)
        posterior_covariance = np.linalg.pinv(
            inverse_tau_covariance + picking_matrix.T @ inverse_omega @ picking_matrix
        )
        posterior_returns = posterior_covariance @ (
            inverse_tau_covariance @ prior_returns + picking_matrix.T @ inverse_omega @ view_vector
        )
    except np.linalg.LinAlgError:
        posterior_returns = prior_returns.copy()

    max_weight = max(max_weight, 1.0 / len(columns))
    bounds = tuple((0.0, max_weight) for _ in columns)
    x0 = np.full(len(columns), 1.0 / len(columns), dtype=float)

    normalized_objective = str(objective_mode or "mean_variance").lower()

    def objective(weights: np.ndarray) -> float:
        variance = float(weights @ covariance @ weights)
        if normalized_objective == "max_sharpe":
            volatility = float(np.sqrt(max(variance, 1e-12)))
            return -(float(posterior_returns @ weights) / volatility)
        if normalized_objective == "min_risk":
            return variance
        variance_penalty = 0.5 * risk_aversion * variance
        expected_return_reward = float(posterior_returns @ weights)
        return variance_penalty - expected_return_reward

    constraints = [{"type": "eq", "fun": lambda weights: np.sum(weights) - 1.0}]
    if normalized_objective == "min_risk":
        market_posterior_return = float(posterior_returns @ market_vector)
        constraints.append(
            {
                "type": "ineq",
                "fun": lambda weights, target=market_posterior_return: float(posterior_returns @ weights) - target,
            }
        )
    constraints = tuple(constraints)
    result = minimize(objective, x0=x0, method="SLSQP", bounds=bounds, constraints=constraints)
    if not result.success:
        gmvp = optimize_gmvp(returns_frame, max_weight=max_weight)
        if not gmvp.get("success"):
            return {
                "success": False,
                "message": "Black-Litterman optimization failed and GMVP fallback was unavailable.",
            }
        return {
            **gmvp,
            "model": "gmvp_fallback",
            "method": "Long-only GMVP fallback with preserved cash sleeve",
            "message": "Black-Litterman solver failed; GMVP fallback was used.",
            "objective": normalized_objective,
            "views": [
                {
                    "symbol": symbol,
                    "view_return_pct": float(absolute_views[symbol]) * 100.0,
                    "posterior_return_pct": float(posterior_returns[symbol_index[symbol]]) * 100.0,
                    "confidence_pct": confidence * 100.0,
                }
                for symbol in view_symbols
            ],
        }

    return {
        "success": True,
        "model": "black_litterman",
        "objective": normalized_objective,
        "method": (
            "Long-only Black-Litterman Max Sharpe with stress views and preserved cash sleeve"
            if normalized_objective == "max_sharpe"
            else "Long-only Black-Litterman minimum-risk with stress views and preserved cash sleeve"
            if normalized_objective == "min_risk"
            else "Long-only Black-Litterman with stress views and preserved cash sleeve"
        ),
        "weights": {column: float(value) for column, value in zip(columns, result.x)},
        "message": "Black-Litterman solved successfully using stress scenario expected-change views.",
        "used_fallback": False,
        "risk_aversion": risk_aversion,
        "tau": tau,
        "view_confidence_pct": confidence * 100.0,
        "posterior_returns": {
            column: float(value)
            for column, value in zip(columns, posterior_returns)
        },
        "views": [
            {
                "symbol": symbol,
                "view_return_pct": float(absolute_views[symbol]) * 100.0,
                "posterior_return_pct": float(posterior_returns[symbol_index[symbol]]) * 100.0,
                "confidence_pct": confidence * 100.0,
            }
            for symbol in view_symbols
        ],
    }


def build_efficient_frontier(
    returns_frame: pd.DataFrame,
    *,
    max_weight: float = 0.55,
    points: int = 16,
    expected_returns_override: Optional[Mapping[str, float]] = None,
) -> List[Dict[str, float]]:
    if returns_frame.empty or returns_frame.shape[1] < 2:
        return []

    columns = list(returns_frame.columns)
    covariance = returns_frame.cov().fillna(0.0).to_numpy(dtype=float) * BUSINESS_DAYS_PER_YEAR
    covariance += np.eye(len(columns)) * 1e-8
    if expected_returns_override:
        expected_returns = np.array(
            [
                float(expected_returns_override.get(column, returns_frame[column].mean() * BUSINESS_DAYS_PER_YEAR))
                for column in columns
            ],
            dtype=float,
        )
    else:
        expected_returns = returns_frame.mean().to_numpy(dtype=float) * BUSINESS_DAYS_PER_YEAR
    max_weight = max(max_weight, 1.0 / len(columns))
    bounds = tuple((0.0, max_weight) for _ in columns)

    min_target = float(np.min(expected_returns))
    max_target = float(np.max(expected_returns))
    if abs(max_target - min_target) < 1e-9:
        return []

    frontier: List[Dict[str, float]] = []
    x0 = np.full(len(columns), 1.0 / len(columns), dtype=float)

    def objective(weights: np.ndarray) -> float:
        return float(weights @ covariance @ weights)

    for target_return in np.linspace(min_target, max_target, points):
        constraints = (
            {"type": "eq", "fun": lambda weights: np.sum(weights) - 1.0},
            {"type": "eq", "fun": lambda weights, target=target_return: float(expected_returns @ weights) - target},
        )
        result = minimize(objective, x0=x0, method="SLSQP", bounds=bounds, constraints=constraints)
        if not result.success:
            continue
        variance = float(result.x @ covariance @ result.x)
        frontier.append(
            {
                "risk": float(np.sqrt(max(variance, 0.0))) * 100.0,
                "return": float(expected_returns @ result.x) * 100.0,
            }
        )

    deduped: List[Dict[str, float]] = []
    seen = set()
    for point in frontier:
        key = (round(point["risk"], 4), round(point["return"], 4))
        if key in seen:
            continue
        seen.add(key)
        deduped.append(point)
    return deduped
