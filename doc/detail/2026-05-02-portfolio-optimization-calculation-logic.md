# Portfolio Optimization Calculation and Implementation Detail

## Purpose

The Portfolio Neo optimization module compares the current allocation with constrained optimized alternatives. It is designed to be explainable and visually connected to the efficient frontier and stress-test module.

Implemented modes:

- GMVP: global minimum variance portfolio.
- Max Sharpe: long-only maximum Sharpe portfolio.
- Black-Litterman Min Risk: stress-view posterior returns with minimum-risk objective.
- Black-Litterman Max Sharpe: stress-view posterior returns with max-Sharpe objective.

Primary implementation files:

- `backend/application/services/portfolio/analytics.py`
- `backend/application/services/portfolio/service.py`
- `frontend/src/pages/PortfolioNeoPage.jsx`

## Data Inputs

### Returns frame

`returns_frame` is built from aligned daily close prices:

```text
price_frame = build_price_frame(history_by_symbol)
returns_frame = build_return_frame(price_frame)
```

Return formula:

```text
r_i,t = price_i,t / price_i,t-1 - 1
```

Missing closes are forward-filled in price alignment. Assets without enough history are excluded from optimization.

### Holdings

The optimizer receives normalized analyzed holdings:

```text
{
  symbol,
  ticker,
  name,
  category,
  asset_class,
  weight,
  is_cash,
  amount_usd,
  current_value_usd,
  units
}
```

Cash is preserved as a sleeve. The risky optimizer solves only on non-cash assets.

```text
cash_weight = sum(weight_i for cash holdings)
risky_weight_i = weight_i / (1 - cash_weight)
```

After solving risky weights, output full portfolio weights are:

```text
optimized_full_weight_i = optimized_risky_weight_i * (1 - cash_weight)
cash_weight remains unchanged
```

## Common Constraints

All optimizer variants use:

```text
long_only: weight_i >= 0
fully_invested risky sleeve: sum_i weight_i = 1
max single risky asset weight: weight_i <= 0.55
cash preserved outside risky solve
```

Bounds:

```text
0 <= w_i <= max_weight
max_weight = max(0.55, 1 / number_of_assets)
```

The `max(0.55, 1/n)` rule prevents infeasible optimization when the number of assets is small.

## Annualization

Business-day constant:

```text
BUSINESS_DAYS_PER_YEAR = 252
```

Mean expected return:

```text
mu_i = mean(daily_returns_i) * 252
```

Covariance:

```text
Sigma = cov(daily_returns) * 252
```

Portfolio variance:

```text
sigma_p^2 = w^T Sigma w
```

Portfolio volatility:

```text
sigma_p = sqrt(w^T Sigma w)
```

A small diagonal ridge is added:

```text
Sigma = Sigma + I * 1e-8
```

Why:

- avoid singular covariance matrices;
- make SLSQP numerically stable;
- keep small/short-history portfolios solvable.

## GMVP

Function:

```text
optimize_gmvp(returns_frame, max_weight=0.55)
```

Objective:

```text
minimize w^T Sigma w
```

Subject to:

```text
sum(w) = 1
0 <= w_i <= max_weight
```

Pseudo-code:

```text
columns = returns_frame.columns
Sigma = cov(returns_frame) * 252 + ridge
x0 = equal weights
bounds = [(0, max_weight)] for each asset
constraints = [sum(w) - 1 = 0]

result = scipy.optimize.minimize(
    objective = w.T @ Sigma @ w,
    x0,
    method = "SLSQP",
    bounds,
    constraints
)

if result succeeds:
    return weights
else:
    fallback = inverse_variance_weights
```

Fallback:

```text
inverse_var_i = 1 / max(Sigma_ii, 1e-8)
w_i = inverse_var_i / sum(inverse_var)
```

Why:

GMVP is the most stable baseline. If the constrained solver fails, inverse variance gives a conservative long-only approximation rather than returning an empty optimizer.

## Max Sharpe

Function:

```text
optimize_max_sharpe(returns_frame, max_weight=0.55, risk_free_rate=0.0)
```

Objective:

```text
maximize (mu^T w - rf) / sqrt(w^T Sigma w)
```

Implemented as minimization:

```text
minimize -((mu^T w - rf) / sqrt(w^T Sigma w))
```

Subject to:

```text
sum(w) = 1
0 <= w_i <= max_weight
```

Pseudo-code:

```text
mu = mean(returns) * 252
Sigma = cov(returns) * 252 + ridge

def objective(w):
    variance = w.T @ Sigma @ w
    volatility = sqrt(max(variance, 1e-12))
    expected_return = mu.T @ w
    return -((expected_return - rf) / volatility)

solve with SLSQP

if solver fails:
    use GMVP fallback
```

Why:

Max Sharpe uses historical average returns as expected-return proxy. It is useful but less stable than GMVP because mean returns are noisy, so fallback is necessary.

## Efficient Frontier

Function:

```text
build_efficient_frontier(returns_frame, max_weight=0.55, points=16, expected_returns_override=None)
```

For a grid of target returns:

```text
target_return_j in linspace(min(mu), max(mu), points)
```

Solve:

```text
minimize w^T Sigma w
subject to:
  sum(w) = 1
  mu^T w = target_return_j
  0 <= w_i <= max_weight
```

Output point:

```text
risk = sqrt(w^T Sigma w) * 100
return = mu^T w * 100
```

The frontier deduplicates identical rounded risk/return points.

Black-Litterman frontier uses `expected_returns_override=posterior_returns`.

## Black-Litterman

Function:

```text
optimize_black_litterman(
    returns_frame,
    market_weights,
    absolute_views,
    max_weight=0.55,
    risk_aversion=2.5,
    tau=0.05,
    view_confidence=0.65,
    objective_mode="min_risk" or "max_sharpe"
)
```

### Inputs

`market_weights`:

```text
current risky-sleeve weights
```

`absolute_views`:

```text
{
  symbol: scenario_asset_shock_decimal
}
```

These views come from stress-test `asset_impacts`.

### Prior returns

The model uses reverse optimization:

```text
pi = lambda * Sigma * w_market
```

Where:

```text
pi = implied equilibrium returns
lambda = risk_aversion
Sigma = annualized covariance
w_market = current risky weights
```

### Picking matrix

For each view symbol:

```text
P[row, symbol_index] = 1
Q[row] = absolute_view_return
```

Example:

```text
views = { NVDA: -0.12, BTC: -0.25 }

P = [
  [1, 0, 0],
  [0, 1, 0]
]
Q = [-0.12, -0.25]
```

### View uncertainty

```text
tauSigma = tau * Sigma
view_variance = P * tauSigma * P^T
Omega = diag(diag(view_variance)) * ((1 - confidence) / confidence)
```

Higher confidence lowers `Omega`, making the posterior move closer to the stress views.

### Posterior returns

Formula:

```text
posterior_cov =
  inverse(inverse(tauSigma) + P^T inverse(Omega) P)

posterior_returns =
  posterior_cov * (inverse(tauSigma) * pi + P^T inverse(Omega) * Q)
```

Implementation uses pseudo-inverse:

```text
np.linalg.pinv(...)
```

Why:

Stress views can be sparse or covariance can be near-singular. Pseudo-inverse keeps the model robust.

## Black-Litterman Objectives

### Min Risk objective

Objective:

```text
minimize w^T Sigma w
```

Subject to:

```text
sum(w) = 1
0 <= w_i <= max_weight
posterior_returns^T w >= posterior_returns^T market_weights
```

Why:

This asks: "Reduce risk, but do not accept a posterior expected return below the current portfolio under the stress-aware return model."

### Max Sharpe objective

Objective:

```text
maximize posterior_returns^T w / sqrt(w^T Sigma w)
```

Implemented as:

```text
minimize -(posterior_returns^T w / sqrt(w^T Sigma w))
```

Subject to:

```text
sum(w) = 1
0 <= w_i <= max_weight
```

Why:

This asks: "Given stress-adjusted posterior returns, find the best risk-adjusted allocation."

### Generic mean-variance objective

The function also supports a mean-variance form:

```text
minimize 0.5 * risk_aversion * w^T Sigma w - posterior_returns^T w
```

The current UI primarily exposes `min_risk` and `max_sharpe`.

## How Stress Test Connects to Optimization

The connection is implemented in `PortfolioAnalyticsService._stress_views_from_scenario`.

Input:

```text
stress_view_scenario.asset_impacts
```

Each asset impact contains:

```text
{
  symbol,
  shock_pct,
  weighted_impact_pct
}
```

Mapping:

```text
for impact in scenario.asset_impacts:
    if impact.symbol in risky_holdings:
        views[impact.symbol] = impact.shock_pct / 100
```

Then:

```text
optimizer = optimize_black_litterman(
    risky_returns,
    risky_current_weights,
    stress_views,
    objective_mode = "min_risk" or "max_sharpe"
)
```

Interpretation:

- Stress test estimates one-scenario expected return shocks for each asset.
- Black-Litterman treats those shocks as absolute return views.
- Posterior returns blend current implied returns and stress views.
- Optimization solves against posterior returns.

This is intentionally explainable: the same scenario card users inspect also drives the stress-aware optimizer.

## Portfolio-Level Payload Builder

Function:

```text
PortfolioAnalyticsService._build_optimization_payload(...)
```

Steps:

```text
risky_holdings = holdings excluding cash and missing return history
cash_weight = sum(cash weights)

if fewer than 2 risky holdings:
    return unavailable payload

risky_returns = returns_frame[risky_symbols]
risky_current_weights = holding.weight / (1 - cash_weight)
base_frontier = build_efficient_frontier(risky_returns)

variants = []
variants.append(GMVP variant)
variants.append(Max Sharpe variant)

scenario_candidates = [worst_scenario] + all stress scenarios
for scenario in scenario_candidates:
    views = stress_views_from_scenario(scenario)
    for objective in ["min_risk", "max_sharpe"]:
        optimizer = optimize_black_litterman(... views, objective ...)
        posterior_frontier = build_efficient_frontier(... posterior returns ...)
        variants.append(Black-Litterman variant)

primary = preferred Black-Litterman min-risk for worst scenario
          or GMVP
          or Max Sharpe
          or first valid variant

return primary plus alternatives and base frontier
```

## Variant Payload Details

Function:

```text
_build_optimization_variant_payload(...)
```

It converts raw optimizer output into frontend-ready analytics:

### Full weights

```text
optimized_full_weight_i = optimized_risky_weight_i * (1 - cash_weight)
cash weight is preserved
```

### Current and optimized references

```text
current_reference = build_reference_portfolio(risky_returns, current_full_weights)
optimized_reference = build_reference_portfolio(risky_returns, optimized_weights)
```

### Before/after metrics

```text
current_volatility_pct = annualized_volatility(current_reference.daily_return) * 100
optimized_volatility_pct = annualized_volatility(optimized_reference.daily_return) * 100
current_max_drawdown_pct = compute_max_drawdown(current_reference.nav) * 100
optimized_max_drawdown_pct = compute_max_drawdown(optimized_reference.nav) * 100
current_diversification_score = compute_portfolio_health(...).diversification_score
optimized_diversification_score = compute_portfolio_health(...).diversification_score
```

### Efficient frontier markers

Current point:

```text
risk = annualized_volatility(current_reference.daily_return) * 100
return = portfolio_expected_return_pct(current weights)
label = "Current allocation"
```

Optimized point:

```text
risk = annualized_volatility(optimized_reference.daily_return) * 100
return = portfolio_expected_return_pct(optimized weights)
label = "Optimized allocation"
```

### Holding deltas

For each current holding:

```text
delta_pct = optimized_weight_pct - current_weight_pct
```

For static/current-market-value portfolios, dollar deltas are added:

```text
current_total_value_usd = sum(current_value_usd)
optimized_value_usd = current_total_value_usd * optimized_weight_pct / 100
trade_value_usd = optimized_value_usd - current_value_usd
```

This is why static optimization can show dollar buy/sell instructions even though static weights drift.

## Static Portfolio Optimization Semantics

Static portfolios are valued as fixed units:

```text
current_value_i = units_i * latest_price_i
current_weight_i = current_value_i / total_current_value
```

Optimization uses `current_weight_i` as the current allocation because that is the real exposure today.

Output is not "make static weights permanent." Output means:

```text
if user wants to rebalance now:
  target optimized weights are the rebalance target
  trade_value_usd tells how much to buy/sell from current market value
```

This solves the issue that static proportions naturally change through time.

## Current Constraints and Non-Goals

Current constraints:

- long-only;
- no leverage;
- no shorting;
- preserve cash sleeve;
- max single risky asset weight 55%;
- uses daily close returns;
- uses historical mean returns for Max Sharpe;
- uses stress shocks as absolute Black-Litterman views.

Not modeled:

- transaction costs;
- tax lots;
- minimum trade sizes;
- bid/ask spread;
- margin and borrow constraints;
- scenario probabilities;
- multi-period rebalancing path;
- currency conversion beyond current base currency display.

## Review Checklist

When changing optimization logic, verify:

- all variants preserve the cash sleeve;
- weights sum to 1 inside risky sleeve;
- full portfolio weights include cash and sum near 100%;
- `alternatives` includes GMVP, Max Sharpe, and Black-Litterman variants when enough data exists;
- Black-Litterman receives stress scenario views from `asset_impacts`;
- efficient frontier uses posterior returns for Black-Litterman;
- static portfolios use current market-value weights and show dollar deltas;
- solver fallback paths return valid payloads;
- frontend can render:
  - `frontier`;
  - `base_frontier`;
  - `current_point`;
  - `optimized_point`;
  - `allocation_changes`;
  - `basis`;
  - `views`;
  - `posterior_returns`.

