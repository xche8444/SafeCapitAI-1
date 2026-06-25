import os


def get_language_instruction() -> str:
    """Return a prompt instruction for the configured output language.

    This local vendor copy intentionally avoids TradingAgents' dataflow config
    dependency. Safeguard controls language via the adapter environment for
    each run.
    """
    lang = os.getenv("SAFEGUARD_DEBATE_LANGUAGE", "English")
    if lang.strip().lower() == "english":
        return ""
    return f" Write your entire response in {lang}."


def build_instrument_context(ticker: str) -> str:
    return (
        f"The instrument to analyze is `{ticker}`. "
        "Use this exact ticker in every report and recommendation, preserving "
        "any exchange suffix."
    )
