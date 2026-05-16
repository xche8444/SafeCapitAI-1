from __future__ import annotations

from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd
from scipy.optimize import minimize

from .analytics import _safe_float, annualized_volatility, concentration_hhi, diversification_score


def _build_bounds(symbols: List[str], current_weights: Dict[str, float], category_map: Dict[str, str]) -> list[tuple[float, float]]:
    bounds: list[tuple[float, float]] = []
    for symbol in symbols:
        category = category_map.get(symbol, "")
        current_weight = _safe_float(current_weights.get(symbol))
        cap = 0.55
        if category == "cash":
            cap = max(0.55, min(0.75, current_weight + 0.15))
        bounds.append((0.0, cap))
    return bounds


def _minimize_variance(covariance: np.ndarray, bounds: list[tuple[float, float]], target_return: Optional[float], mean_returns: np.ndarray) -> Optional[np.ndarray]:
    asset_count = covariance.shape[0]
    x0 = np.full(asset_count, 1.0 / asset_count)

    constraints = [{"type": "eq", "fun": lambda weights: np.sum(weights) - 1.0}]
    if target_return is not None:
        constraints.append({"type": "eq", "fun": lambda weights: float(weights @ mean_returns) - float(target_return)})

    result = minimize(
        lambda weights: float(weights.T @ covariance @ weights),
        x0=x0,
        method="SLSQP",
        bounds=bounds,
        constraints=constraints,
        options={"maxiter": 500, "ftol": 1e-9},
    )
    if not result.success:
        return None
    weights = np.clip(result.x, 0.0, 1.0)
    total = float(weights.sum())
    if total <= 0:
        return None
    return weights / total


def optimize_gmvp(
    returns_frame: pd.DataFrame,
    current_weights: Dict[str, float],
    category_map: Dict[str, str],
) -> dict[str, Any]:
    if returns_frame.empty or returns_frame.shape[1] == 0:
        return {"available": False, "reason": "No aligned return history available."}

    symbols = list(returns_frame.columns)
    covariance = returns_frame.cov().fillna(0.0).values
    if covariance.size == 0:
        return {"available": False, "reason": "Covariance matrix unavailable."}

    covariance = covariance + np.eye(covariance.shape[0]) * 1e-8
    mean_returns = returns_frame.mean().values * 252.0
    bounds = _build_bounds(symbols, current_weights, category_map)

    gmvp_weights = _minimize_variance(covariance, bounds, None, mean_returns)
    if gmvp_weights is None:
        return {"available": False, "reason": "Unable to solve the long-only GMVP with current constraints."}

    current_vector = np.array([_safe_float(current_weights.get(symbol)) for symbol in symbols], dtype=float)
    current_vector = current_vector / current_vector.sum() if current_vector.sum() > 0 else np.full(len(symbols), 1.0 / len(symbols))

    current_returns = returns_frame.mul(current_vector, axis=1).sum(axis=1)
    optimized_returns = returns_frame.mul(gmvp_weights, axis=1).sum(axis=1)

    gmvp_return = float(gmvp_weights @ mean_returns)
    frontier: list[dict[str, float]] = []
    max_target = float(max(mean_returns.max(), gmvp_return))
    targets = np.linspace(gmvp_return, max_target, 8)
    for target in targets:
        weights = _minimize_variance(covariance, bounds, float(target), mean_returns)
        if weights is None:
            continue
        annualized_return = float(weights @ mean_returns)
        annualized_vol = float(np.sqrt(weights.T @ covariance @ weights) * np.sqrt(252))
        frontier.append(
            {
                "volatility": round(annualized_vol, 4),
                "expected_return_proxy": round(annualized_return, 4),
            }
        )

    current_weights_payload = [{"ticker": symbol, "allocation_pct": round(float(weight), 4)} for symbol, weight in zip(symbols, current_vector)]
    optimized_weights_payload = [{"ticker": symbol, "allocation_pct": round(float(weight), 4)} for symbol, weight in zip(symbols, gmvp_weights)]

    return {
        "available": True,
        "method": "gmvp_long_only",
        "constraints": {
            "long_only": True,
            "fully_invested": True,
            "weight_caps": {symbol: bound[1] for symbol, bound in zip(symbols, bounds)},
        },
        "current": {
            "weights": current_weights_payload,
            "portfolio_volatility_annualized": round(float(annualized_volatility(current_returns) or 0.0), 4),
            "diversification_score": diversification_score(current_vector),
            "concentration_hhi": round(float(concentration_hhi(current_vector)), 4),
        },
        "optimized": {
            "weights": optimized_weights_payload,
            "portfolio_volatility_annualized": round(float(annualized_volatility(optimized_returns) or 0.0), 4),
            "diversification_score": diversification_score(gmvp_weights),
            "concentration_hhi": round(float(concentration_hhi(gmvp_weights)), 4),
        },
        "frontier": frontier,
        "notes": [
            "Long-only, fully invested, allocation-based reference optimization.",
            "No transaction costs, taxes, or execution constraints are modeled.",
        ],
    }
