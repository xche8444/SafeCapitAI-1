"""
test_commentary.py — Standalone test script

Calls the Groq API directly without depending on Flask or the database.
Used to verify: whether the API Key is valid, whether the prompt format is correct,
and whether the returned JSON is parseable.

Usage (run from the Safeguard/ directory):
    python -m Layer3_model.test_commentary
"""

import os
import sys
import json

# Ensure .env can be loaded
_safeguard_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, _safeguard_dir)

from dotenv import load_dotenv
load_dotenv(os.path.join(_safeguard_dir, ".env"))

from openai import OpenAI
from Layer3_model.prompt import SYSTEM_PROMPT, build_user_prompt

# ── Mock data (no database required) ─────────────────────────────────────────────
MOCK_TICKER = "AAPL"

MOCK_TECH = {
    "final": "bearish",
    "interpretation": (
        "Recent pattern analysis for AAPL shows bearish dominance: "
        "Shooting Star and Evening Star patterns detected on 1h timeframe, "
        "with RSI(14) at 38 indicating oversold approach but no reversal confirmed yet."
    ),
    "shortTerm": {
        "trend": "bearish",
        "value": -5,
        "patterns": ["Shooting Star", "Evening Star", "Bearish Engulfing"],
    },
    "midTerm": {"trend": "bearish", "value": -3, "patterns": ["Head and Shoulders"]},
    "longTerm": {"trend": "neutral", "value": 0, "patterns": []},
}

MOCK_NEWS = {
    "verdict": "Negative",
    "score": 0.38,
    "article_count": 12,
    "summary": "",
}


def run_test(lang: str = "zh"):
    api_key = os.getenv("GROQ_API_KEY", "")
    if not api_key or "填写" in api_key:
        print("[ERROR] GROQ_API_KEY is not set. Please fill in the real key in Safeguard/.env first.")
        sys.exit(1)

    client = OpenAI(
        api_key=api_key,
        base_url="https://api.groq.com/openai/v1",
        timeout=20.0,
    )

    user_prompt = build_user_prompt(MOCK_TICKER, MOCK_TECH, MOCK_NEWS)  # always English

    print(f"=== Sending prompt (lang={lang}) ===")
    print(user_prompt)
    print("\n=== Calling Groq API ... ===\n")

    response = client.chat.completions.create(
        model="llama-3.1-8b-instant",
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user",   "content": user_prompt},
        ],
        temperature=0.2,
        max_tokens=300,
        response_format={"type": "json_object"},  # force valid JSON to prevent repeated loops
    )

    raw = response.choices[0].message.content.strip()
    print("=== Raw response ===")
    print(raw)

    print("\n=== Parsed result ===")
    parsed = None
    try:
        parsed = json.loads(raw)
    except (json.JSONDecodeError, ValueError):
        # Fallback: extract the first { ... } from the text (handles markdown code fences, etc.)
        try:
            start = raw.index("{")
            end   = raw.rindex("}") + 1
            parsed = json.loads(raw[start:end])
        except (ValueError, json.JSONDecodeError):
            pass

    if parsed is None:
        print("[WARN] Unable to parse JSON. Raw response printed above — please check prompt format.")
        sys.exit(1)

    analysis_en = parsed.get("analysis", "")
    analysis_display = analysis_en
    if lang == "zh":
        try:
            from deep_translator import GoogleTranslator
            analysis_display = GoogleTranslator(source="en", target="zh-CN").translate(analysis_en)
        except Exception:
            analysis_display = analysis_en  # show English if translation fails

    print(f"  Overall verdict    : {parsed.get('verdict')}")
    print(f"  Confidence         : {parsed.get('confidence')}")
    print(f"  Analysis           :\n    [EN] {analysis_en}")
    if lang == "zh":
        print(f"    [ZH] {analysis_display}")

    usage = response.usage
    print(f"\n=== Token usage ===")
    print(f"  prompt tokens     : {usage.prompt_tokens}")
    print(f"  completion tokens : {usage.completion_tokens}")
    print(f"  total             : {usage.total_tokens}")
    print("\n[OK] Test passed")


if __name__ == "__main__":
    lang = sys.argv[1] if len(sys.argv) > 1 else "zh"
    run_test(lang)
