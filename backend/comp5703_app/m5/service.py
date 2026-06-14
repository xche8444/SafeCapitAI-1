from .schemas import CompanyInsightInput, CompanyInsightOutput
from .generator import build_short_explanation, build_long_explanation
from .guardrails import contains_forbidden_language, enforce_non_advisory
from .rewrite_optional import rewrite_with_available_model


def build_rewrite_payload(
    insight: CompanyInsightInput,
    draft_explanation: str,
) -> dict:
    return {
        "companyName": insight.companyName,
        "fiscalYear": insight.year,
        "riskState": insight.riskState,
        "riskLevel": insight.riskLevel,
        "confidenceLevel": insight.confidenceLevel,
        "previousFiscalYear": insight.previousFiscalYear,
        "previousYearAssets": insight.previousYearAssets,
        "previousYearLiabilities": insight.previousYearLiabilities,
        "previousYearEquity": insight.previousYearEquity,
        "summary": insight.summary,
        "topRiskDrivers": [d.model_dump() for d in insight.topRiskDrivers],
        "draft_explanation": draft_explanation,
    }


def enrich_company_insight(
    insight: CompanyInsightInput,
    enable_rewrite: bool = False
) -> CompanyInsightOutput:
    short_text = build_short_explanation(insight)
    long_text = build_long_explanation(insight)
    rewrite_payload = build_rewrite_payload(insight, long_text)

    rewrite_result = rewrite_with_available_model(
        rewrite_payload,
        enabled=enable_rewrite
    )
    rewritten_long = rewrite_result.text

    forbidden = (
        contains_forbidden_language(short_text) or
        contains_forbidden_language(rewritten_long)
    )

    if forbidden:
        rewritten_long = enforce_non_advisory(rewritten_long)

    output = insight.model_dump()
    output["explanationShort"] = short_text
    output["aiExplanation"] = rewritten_long
    output["policyFlags"] = {
        "forbiddenLanguageDetected": forbidden,
        "rewriteEnabled": enable_rewrite,
        "groundedFromStructuredInputs": True,
        "provider": rewrite_result.provider,
    }

    return CompanyInsightOutput(**output)
