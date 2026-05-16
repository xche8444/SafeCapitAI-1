# Stress Test Calculation and Implementation Detail

## Purpose

The Portfolio Neo stress test estimates how the current portfolio would behave under deterministic macro/event shocks. It is not a Monte Carlo engine and it is not a historical replay with exact index returns. It is an explainable scenario engine:

1. map each scenario into factor shocks;
2. map factor shocks into asset-level shocks;
3. multiply asset shocks by current portfolio weights;
4. aggregate portfolio impact;
5. expose damage drivers, protection drivers, factor attribution, and cross-asset context.

The implementation lives mainly in:

- `backend/application/services/portfolio/analytics.py`
- `backend/application/services/portfolio/service.py`
- `frontend/src/pages/PortfolioNeoPage.jsx`

## Data Inputs

### Portfolio holdings

Each holding reaching the stress engine is normalized into:

```text
{
  ticker,
  symbol,
  name,
  category,
  asset_class,
  weight,
  allocation_pct,
  is_cash
}
```

For rebalanced portfolios, `weight` is the stored target allocation.

For static portfolios, `weight` is the current drifted market-value weight after fixed units are valued with latest prices.

This distinction matters: stress test always applies shocks to current economic exposure, not stale initial static weights.

### Scenario definitions

System scenarios are stored in `_SYSTEM_SCENARIO_LIBRARY` in `analytics.py`.

Each scenario contains:

```text
{
  key,
  group,
  name,
  period,
  description,
  sensitive_factor,
  confidence,
  severity,
  factors,
  market_context
}
```

Current system groups:

- `War & Geopolitics`
- `Financial Crisis`
- `Liquidity Crisis`

Current system scenarios:

- `war_russia_ukraine_2022`
- `war_gulf_1990`
- `war_middle_east_escalation`
- `crisis_2008_gfc`
- `crisis_covid_2020`
- `liquidity_crypto_2022`

### Custom scenarios

Custom scenarios are stored per user and normalized by `_normalize_custom_stress_scenario`.

Custom factor keys:

```text
equity_market_return_pct
implied_volatility_shift_pct
risk_free_rate_shift_pct
credit_spread_shift_pct
crypto_liquidity_shock_pct
fx_shock_pct
commodity_price_return_pct
```

All custom factors are entered and displayed in percent units, then converted to decimal returns inside calculation functions.

## Core Formula

For each scenario `s` and holding `i`:

```text
shock_i,s = scenario_shock_for_holding(holding_i, scenario_s)
weighted_impact_i,s = weight_i * shock_i,s
portfolio_impact_s = sum_i(weight_i * shock_i,s)
```

Displayed portfolio impact:

```text
estimated_impact_pct_s = portfolio_impact_s * 100
```

Example:

```text
NVDA weight = 0.40
scenario shock = -0.12
weighted impact = 0.40 * -0.12 = -0.048 = -4.8%
```

## System Scenario Shock Mapping

System scenarios use the same factor engine as custom scenarios.

The flow is:

```text
scenario_shock_for_holding(holding, scenario_key)
  -> lookup scenario in _SYSTEM_SCENARIO_BY_KEY
  -> read scenario["factors"]
  -> custom_scenario_components_for_holding(holding, factors)
  -> sum factor components
```

This means a system scenario is a named, pre-filled factor template. It is not a separate hidden model.

### Stock mapping

For normal stocks:

```text
shock =
  beta_equity * equity_market_return
  + beta_vol * implied_volatility_shift
  + beta_rates * risk_free_rate_shift
  + beta_credit * credit_spread_shift
  + beta_crypto_liquidity * crypto_liquidity_shock
```

Implementation coefficients:

```text
growth stock:
  equity beta = 1.12
  volatility coefficient = -0.30
  rates coefficient = -0.34
  credit coefficient = -0.30
  crypto-linked coefficient = 0.34 if symbol in crypto-linked stocks

non-growth stock:
  equity beta = 0.92
  volatility coefficient = -0.18
  rates coefficient = -0.20
  credit coefficient = -0.18
```

Growth-beta symbols include:

```text
AAPL, AMD, AMZN, AVGO, BTC, COIN, ETH, GOOGL, META, MSFT, MSTR, NVDA, PLTR, QQQ, SOL, TSLA
```

Crypto-linked stocks include:

```text
COIN, MSTR, HOOD
```

### Crypto mapping

Crypto shock components:

```text
equity component = 0.45 * equity_market_return
volatility component = -0.20 * implied_volatility_shift
rates component = -0.10 * risk_free_rate_shift
credit component = -0.06 * credit_spread_shift
crypto liquidity component = 1.00 * crypto_liquidity_shock
```

This makes crypto mostly driven by direct liquidity shock, with secondary risk-asset beta.

### Gold and futures mapping

For gold-like futures:

```text
commodity component = 1.00 * commodity_price_return
equity component = -0.08 * equity_market_return
volatility component = 0.10 * implied_volatility_shift
rates component = -0.20 * risk_free_rate_shift
credit component = 0.06 * credit_spread_shift
```

For other futures:

```text
commodity component = 0.85 * commodity_price_return
equity component = 0.18 * equity_market_return
volatility component = -0.08 * implied_volatility_shift
rates component = -0.05 * risk_free_rate_shift
credit component = -0.08 * credit_spread_shift
```

### Forex mapping

Forex uses pair-aware logic in `_custom_forex_components`.

For a six-letter pair:

```text
base = first 3 letters
quote = last 3 letters
```

Direct FX shock is always included:

```text
fx_shock_pct = direct_fx
```

If USD is quote currency:

```text
rates component = -0.28 * rate_shift

if base is risk-sensitive:
  equity component = 0.12 * equity_market_return
  credit component = -0.08 * credit_spread_shift

if base is safe-haven:
  equity component = -0.06 * equity_market_return
  credit component = 0.05 * credit_spread_shift
```

If USD is base currency:

```text
rates component = 0.28 * rate_shift

if quote is risk-sensitive:
  equity component = -0.10 * equity_market_return
  credit component = 0.07 * credit_spread_shift

if quote is safe-haven:
  equity component = 0.06 * equity_market_return
  credit component = -0.05 * credit_spread_shift
```

Risk-sensitive currencies:

```text
AUD, NZD, CAD, NOK, SEK, GBP, EUR
```

Safe-haven currencies:

```text
JPY, CHF
```

## Shock Cap

Each asset's factor components are capped by `_scale_components_to_cap`.

Formula:

```text
total = sum(components)
clipped = clip(total, -cap, cap)

if clipped != total:
  scale = clipped / total
  component_j = component_j * scale
```

Default cap:

```text
cap = 0.95
```

Purpose:

- prevent impossible deterministic shocks below -100%;
- preserve attribution proportions;
- make custom scenarios robust even when users input extreme parameters.

## Custom Scenario Calculation

Function:

```text
compute_custom_scenario_impact(holdings, scenario)
```

Steps:

```text
factor_inputs = normalize_custom_scenario_factors(scenario.factors)
factor_totals = {factor_key: 0}
estimated_impact = 0
asset_impacts = []

for holding in holdings:
    components = custom_scenario_components_for_holding(holding, factor_inputs)
    total_shock = sum(components.values())
    weighted_impact = holding.weight * total_shock
    estimated_impact += weighted_impact

    for factor_key, factor_value in components:
        factor_totals[factor_key] += holding.weight * factor_value

    asset_impacts.append({
        symbol,
        shock_pct: total_shock * 100,
        weighted_impact_pct: weighted_impact * 100,
        factor_breakdown: components * 100
    })

sort asset_impacts ascending by weighted_impact_pct
top_damage = first asset
top_protection = max asset by weighted_impact_pct
factor_attribution = sorted factor_totals by abs(value)
```

Output shape:

```text
{
  key,
  scenario_id,
  name,
  description,
  sensitive_factor,
  confidence,
  estimated_impact_pct,
  top_damage_driver,
  top_protection_driver,
  asset_impacts,
  factor_attribution,
  caveat,
  scenario_origin,
  is_custom,
  market_context,
  template_factors
}
```

## System Scenario Calculation

Function:

```text
compute_scenario_impacts(holdings, custom_scenarios=None)
```

Pseudo-code:

```text
scenarios = []

for scenario in SYSTEM_SCENARIO_LIBRARY:
    asset_impacts = []
    estimated_impact = 0

    for holding in holdings:
        shock = scenario_shock_for_holding(holding, scenario.key)
        weighted_impact = holding.weight * shock
        estimated_impact += weighted_impact
        asset_impacts.append({
            symbol,
            shock_pct: shock * 100,
            weighted_impact_pct: weighted_impact * 100
        })

    sort asset_impacts by weighted impact
    top_damage = most negative weighted impact
    top_protection = most positive weighted impact

    scenarios.append({
        scenario metadata,
        estimated_impact_pct: estimated_impact * 100,
        asset_impacts,
        top_damage_driver,
        top_protection_driver,
        factor_attribution,
        enriched market_context
    })

for custom_scenario in custom_scenarios:
    scenarios.append(compute_custom_scenario_impact(holdings, custom_scenario))

return summarize_scenario_results(scenarios)
```

## Summary/Killer Output

Function:

```text
_summarize_scenario_results(scenarios)
```

Rules:

```text
worst_scenario = min(scenarios, key=estimated_impact_pct)
best_protection_scenario = max(scenarios, key=estimated_impact_pct)
most_sensitive_factor = factor with largest absolute portfolio_impact_pct
```

Output:

```text
{
  scenarios: [...],
  killer_output: {
    worst_scenario,
    best_protection_scenario,
    most_sensitive_factor
  }
}
```

## Market Context Enrichment

Function:

```text
enrich_market_context(market_context, factors)
```

Purpose:

Make scenario cards readable by showing expected return and volatility shift for broad categories.

For each row:

```text
expected_return_pct, volatility_shift_pct = _scenario_context_metrics(asset_label, factors)
```

Examples:

```text
Technology stocks:
  expected_return = equity * 1.35 - max(0, credit) * 0.9
  volatility_shift = implied_vol * 1.15 + abs(equity) * 0.2

Crypto:
  expected_return = crypto_liquidity_shock if provided else equity * 1.6
  volatility_shift = max(abs(crypto) * 0.9, implied_vol * 0.85)

Commodities:
  expected_return = commodity_price_return
  volatility_shift = max(abs(commodity) * 0.55, implied_vol * 0.35)
```

## Integration in Portfolio Page

In `PortfolioAnalyticsService.build_portfolio_page`:

```text
display_holdings =
  static mode ? current fixed-unit holdings : original target holdings

stress = compute_scenario_impacts(display_holdings, custom_scenarios)
var_95, es_95 = compute_var_es(reference_returns)
stress.historical_var_95_pct = var_95 * 100
stress.historical_es_95_pct = es_95 * 100
stress.custom_factor_definitions = get_custom_scenario_factor_definitions()
stress.custom_scenarios = saved custom scenarios
stress.kpis = build_stress_kpis(stress)
```

Why `display_holdings`:

- In rebalanced mode, target weights are the portfolio exposure.
- In static mode, current market-value weights are the economic exposure because units drift with prices.

## VaR and Expected Shortfall

Function:

```text
compute_var_es(return_series, alpha=0.95)
```

Formula:

```text
VaR_95 = quantile(returns, 1 - 0.95)
ES_95 = mean(returns where returns <= VaR_95)
```

These are historical simulation metrics on the reference portfolio return series, separate from deterministic scenario shocks.

## Important Design Constraints

- Stress scenarios are deterministic, not probabilistic.
- No scenario probability is currently assigned.
- No transaction cost or liquidity cost is included.
- The model is designed for explainability and UI comparison, not exact historical replication.
- Custom scenario inputs are user-controlled and capped per asset to avoid nonsensical values.
- Cash shock is always zero.

## Review Checklist

When changing stress logic, verify:

- `compute_scenario_impacts` still returns scenarios plus killer output.
- `asset_impacts` are sorted by damage.
- `top_damage_driver` and `top_protection_driver` are complete objects.
- custom scenario factors are normalized and missing factors default to zero.
- `market_context` contains expected return and volatility shift values.
- static portfolio stress uses current drift weights, not stale base weights.
- frontend stress cards still have the fields they render:
  - `name`;
  - `period`;
  - `group`;
  - `estimated_impact_pct`;
  - `market_context`;
  - `top_damage_driver`;
  - `top_protection_driver`;
  - `factor_attribution`;
  - `template_factors`.

