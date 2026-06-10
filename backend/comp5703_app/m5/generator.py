from typing import Any, List
from .schemas import CompanyInsightInput

STATE_TEXT = {
    "Resilient": "relatively resilient",
    "Under Pressure": "under pressure",
    "Fragile": "financially fragile",
}

CONFIDENCE_TEXT = {
    "High": "high",
    "Medium": "medium",
    "Low": "low",
    "Solid": "solid",
    "Moderate": "moderate",
    "Weak": "weak",
}

REASON_TAG_MAP = {
    "low_liquidity": "liquidity weakness",
    "high_debt_pressure": "debt-service pressure",
    "refinancing_risk": "refinancing pressure",
    "cash_flow_weakness": "weak cash-flow coverage",
    "earnings_quality_risk": "earnings-quality concerns",
}


def _normalise_state(state: str | None) -> str:
    if not state:
        return "Under Pressure"
    return state if state in STATE_TEXT else state


def _normalise_confidence(conf: str | None) -> str:
    if not conf:
        return "Medium"
    return conf


def _item_label(item: Any) -> str:
    if isinstance(item, dict):
        return item.get("label", "")
    return getattr(item, "label", "")


def _item_value(item: Any) -> str:
    if isinstance(item, dict):
        return item.get("value", "")
    return getattr(item, "value", "")


def _format_driver_labels(drivers: List[Any]) -> str:
    if not drivers:
        return ""

    labels = []
    for d in drivers[:3]:
        label = _item_label(d)
        value = _item_value(d)
        if value:
            labels.append(f"{label} ({value})")
        else:
            labels.append(label)

    if len(labels) == 1:
        return labels[0]
    if len(labels) == 2:
        return f"{labels[0]} and {labels[1]}"
    return f"{', '.join(labels[:-1])}, and {labels[-1]}"


def _format_reason_tags(tags: List[Any]) -> str:
    if not tags:
        return ""

    mapped = []
    for tag in tags[:3]:
        label = _item_label(tag)
        mapped.append(REASON_TAG_MAP.get(label, label.replace("_", " ")))

    if len(mapped) == 1:
        return mapped[0]
    if len(mapped) == 2:
        return f"{mapped[0]} and {mapped[1]}"
    return f"{', '.join(mapped[:-1])}, and {mapped[-1]}"


def build_short_explanation(insight: CompanyInsightInput) -> str:
    state = _normalise_state(insight.riskState)
    state_text = STATE_TEXT.get(state, state.lower())

    driver_text = _format_driver_labels(insight.topRiskDrivers)
    tag_text = _format_reason_tags(insight.reasonTags)

    if driver_text:
        return f"The entity is currently {state_text}, mainly due to {driver_text}."
    if tag_text:
        return f"The entity is currently {state_text}, mainly due to {tag_text}."
    return f"The entity is currently assessed as {state_text}."


def build_long_explanation(insight: CompanyInsightInput) -> str:
    state = _normalise_state(insight.riskState)
    conf = _normalise_confidence(insight.confidenceLevel)

    confidence_text = CONFIDENCE_TEXT.get(conf, conf.lower())
    driver_text = _format_driver_labels(insight.topRiskDrivers)
    tag_text = _format_reason_tags(insight.reasonTags)

    parts = [
        f"This entity is currently assessed as {state}."
    ]

    if insight.riskLevel:
        parts.append(f"The current fragility profile is {insight.riskLevel}.")

    if driver_text:
        parts.append(f"The main supporting drivers are {driver_text}.")
    elif tag_text:
        parts.append(f"The main supporting factors are {tag_text}.")
    elif insight.summary:
        parts.append(f"Summary signal: {insight.summary.strip()}")

    parts.append(
        f"Confidence in this explanation is {confidence_text}, based on the structured financial indicators available to the system."
    )

    if getattr(insight, "evidenceLinks", None):
        parts.append(
            f"Supporting evidence references are available for {len(insight.evidenceLinks)} linked item(s)."
        )

    # parts.append(
    #     "This explanation is descriptive only and does not constitute investment, valuation, or trading advice."
    # )

    return " ".join(parts)
