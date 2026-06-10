from __future__ import annotations

from dataclasses import dataclass

SYSTEM_RULES = """
You are generating a financial risk explanation for a read-only fragility monitoring system.

Rules:
1. Do not provide investment advice.
2. Do not use words like buy, sell, hold, undervalued, overvalued, target price.
3. If confidence is low, it means the reading could be inaccurate.
4. Answer directly.
"""


@dataclass(frozen=True)
class RewriteResult:
    text: str
    provider: str


def display_value(value: object) -> str:
    if value is None:
        return "N/A"
    if isinstance(value, float):
        return f"{value:.1f}"
    return str(value)


def build_rewrite_prompt(payload: dict) -> str:
    draft = payload.get("draft_explanation", "")
    company_name = payload.get("companyName")
    fiscal_year = payload.get("fiscalYear")
    risk_state = payload.get("riskState", "")
    risk_level = payload.get("riskLevel", "")
    confidence = payload.get("confidenceLevel", "")
    previous_fiscal_year = payload.get("previousFiscalYear")
    previous_assets = payload.get("previousYearAssets")
    previous_liabilities = payload.get("previousYearLiabilities")
    previous_equity = payload.get("previousYearEquity")
    summary = payload.get("summary", "")
    drivers = payload.get("topRiskDrivers", [])

    driver_text = "; ".join(
        f"{d.get('label', '')}: {d.get('value', '')}" for d in drivers
    )

    return f"""
Structured Input:
- Stock name: {display_value(company_name)}
- Fiscal year: {display_value(fiscal_year)}
- Risk state: {risk_state}
- Risk level: {risk_level}
- Confidence: {confidence}
- Previous fiscal year: {display_value(previous_fiscal_year)}
- Previous-year assets: {display_value(previous_assets)}
- Previous-year liabilities: {display_value(previous_liabilities)}
- Previous-year equity: {display_value(previous_equity)}
- Summary: {summary}
- Top risk drivers: {driver_text}

Draft explanation:
{draft}

Rewrite the draft explanation into a slightly more natural and polished explanation.
Keep it to 3-5 sentences.
"""
