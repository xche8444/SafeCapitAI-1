FORBIDDEN_TERMS = [
    "buy",
    "sell",
    "hold",
    "undervalued",
    "overvalued",
    "target price",
    "cheap stock",
    "expensive stock",
    "strong investment",
    "weak investment",
    "recommend buying",
    "recommend selling",
]


def contains_forbidden_language(text: str) -> bool:
    lowered = text.lower()
    return any(term in lowered for term in FORBIDDEN_TERMS)


def enforce_non_advisory(text: str) -> str:
    if contains_forbidden_language(text):
        return (
            "This explanation is descriptive only and summarises "
            "financial fragility signals. It does not constitute "
            "investment, valuation, or trading advice."
        )
    return text
