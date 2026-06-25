

"""Company report summary generator for the Fundamentals module.

This module connects the SEC report metadata layer with the database cache.
It does not use mock data.

Main responsibilities:
- Fetch the latest SEC 10-K / 10-Q metadata using report_fetcher.py
- Download the real SEC filing document
- Extract readable text from the filing HTML/text
- Generate Business Summary, Risk Factors, MD&A Summary and qualitative risk score
- Store the result in company_reports and report_summaries tables through service.py

Environment variables:
- SEC_USER_AGENT: required/recommended by SEC request policy
- GEMINI_API_KEY or GOOGLE_API_KEY: required for AI summary generation
"""

from __future__ import annotations

import json
import os
import re
import time
from html import unescape
from typing import Any

import requests
from dotenv import load_dotenv

from report_fetcher import fetch_latest_company_report
from service import upsert_company_report, upsert_report_summary

load_dotenv()

REPORT_TIMEOUT_SEC = 30
REPORT_REQUEST_DELAY_SEC = 0.2
MAX_REPORT_CHARS_FOR_MODEL = 120_000
DEFAULT_MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
DEFAULT_SEC_USER_AGENT = "Safeguard Capstone Project contact@example.com"


def _normalize_ticker(symbol: str | None) -> str:
    return (symbol or "").strip().upper()


def _get_sec_headers() -> dict[str, str]:
    user_agent = (os.getenv("SEC_USER_AGENT") or DEFAULT_SEC_USER_AGENT).strip()
    return {
        "User-Agent": user_agent,
        "Accept-Encoding": "gzip, deflate",
    }


def _download_report_text(report_url: str) -> str | None:
    """Download a real SEC filing document and return cleaned plain text."""
    if not report_url:
        return None

    try:
        time.sleep(REPORT_REQUEST_DELAY_SEC)
        response = requests.get(report_url, headers=_get_sec_headers(), timeout=REPORT_TIMEOUT_SEC)
        response.raise_for_status()
        raw = response.text or ""
        return _clean_filing_text(raw)
    except Exception as exc:
        print(f"[report-summary] Failed to download report: url={report_url}, error={exc}")
        return None


def _clean_filing_text(raw: str) -> str:
    """Convert SEC HTML/text filing into readable plain text without extra dependencies."""
    if not raw:
        return ""

    text = raw

    # Remove scripts, styles and SEC XML metadata blocks where possible.
    text = re.sub(r"<script[\s\S]*?</script>", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"<style[\s\S]*?</style>", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"<TYPE>[\s\S]*?<TEXT>", " ", text, flags=re.IGNORECASE)

    # Replace common block tags with spaces/newlines before removing all tags.
    text = re.sub(r"</(p|div|tr|table|br|li|h1|h2|h3|h4)>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)

    text = unescape(text)
    text = text.replace("\xa0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text)
    text = text.strip()

    return text


def _truncate_for_model(text: str, max_chars: int = MAX_REPORT_CHARS_FOR_MODEL) -> str:
    """Keep the beginning and important sections when the report is very long."""
    if len(text) <= max_chars:
        return text

    sections = []
    lowered = text.lower()

    for keyword in [
        "item 1. business",
        "item 1a. risk factors",
        "item 7. management's discussion",
        "item 7. management’s discussion",
        "management discussion and analysis",
    ]:
        idx = lowered.find(keyword)
        if idx != -1:
            sections.append(text[idx : idx + 30_000])

    if sections:
        combined = "\n\n".join(sections)
        return combined[:max_chars]

    return text[:max_chars]


def _load_gemini_model(model_name: str = DEFAULT_MODEL_NAME):
    """Load Gemini model if credentials and package are available."""
    model_name = model_name or DEFAULT_MODEL_NAME
    print(f"[report-summary] Using Gemini model: {model_name}")
    api_key = (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "").strip()
    if not api_key:
        print("[report-summary] GEMINI_API_KEY/GOOGLE_API_KEY missing.")
        return None

    try:
        import google.generativeai as genai

        genai.configure(api_key=api_key)
        return genai.GenerativeModel(model_name)
    except Exception as exc:
        print(f"[report-summary] Gemini model loading failed: {exc}")
        return None


def _extract_json_from_model_response(response_text: str) -> dict[str, Any] | None:
    """Parse JSON object from model output."""
    if not response_text:
        return None

    text = response_text.strip()
    text = re.sub(r"^```json\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"^```\s*", "", text)
    text = re.sub(r"\s*```$", "", text)

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    match = re.search(r"\{[\s\S]*\}", text)
    if not match:
        return None

    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError as exc:
        print(f"[report-summary] Failed to parse model JSON: {exc}")
        return None


def _generate_summary_with_gemini(
    report_text: str,
    symbol: str,
    report_type: str,
    model_name: str = DEFAULT_MODEL_NAME,
) -> dict[str, Any] | None:
    """Generate report summary from real filing text using Gemini."""
    model = _load_gemini_model(model_name)
    if model is None:
        return None

    prompt = f"""
You are analysing a real SEC {report_type} company filing for {symbol}.

Return ONLY valid JSON with this exact structure:
{{
  "business_summary": "2-4 concise sentences describing the company's business model and major revenue drivers.",
  "risk_summary": "2-4 concise sentences summarising the most important risk factors.",
  "mda_summary": "2-4 concise sentences summarising management discussion and recent operating/financial trends.",
  "qualitative_risk_score": 0.0
}}

Rules:
- Do not invent facts that are not supported by the filing text.
- Do not include markdown.
- qualitative_risk_score must be between 0 and 10, where 0 means very low qualitative risk and 10 means very high qualitative risk.
- Keep the language suitable for a financial dashboard.

Filing text:
{_truncate_for_model(report_text)}
""".strip()

    try:
        response = model.generate_content(prompt)
        response_text = getattr(response, "text", "") or ""
        parsed = _extract_json_from_model_response(response_text)
        if not parsed:
            return None

        score = parsed.get("qualitative_risk_score")
        try:
            parsed["qualitative_risk_score"] = float(score) if score is not None else None
        except (TypeError, ValueError):
            parsed["qualitative_risk_score"] = None

        return parsed
    except Exception as exc:
        print(f"[report-summary] Gemini summary generation failed: {exc}")
        return None


def generate_and_cache_report_summary(
    symbol: str,
    report_type: str = "10-K",
    model_name: str = DEFAULT_MODEL_NAME,
) -> dict[str, Any] | None:
    """Generate and cache report summary for the latest real SEC filing.

    Returns the saved summary dict, or None if any real-data step fails.
    """
    symbol = _normalize_ticker(symbol)
    report_type = (report_type or "10-K").strip().upper()

    if not symbol:
        return None

    metadata = fetch_latest_company_report(symbol, report_type=report_type)
    if not metadata:
        print(f"[report-summary] No SEC {report_type} metadata found for {symbol}.")
        return None

    report_url = metadata.get("report_url")
    report_text = _download_report_text(report_url)
    if not report_text:
        print(f"[report-summary] No report text downloaded for {symbol}.")
        return None

    generated = _generate_summary_with_gemini(
        report_text=report_text,
        symbol=symbol,
        report_type=report_type,
        model_name=model_name,
    )
    if not generated:
        print(f"[report-summary] No AI summary generated for {symbol}.")
        return None

    report_id = upsert_company_report(
        symbol=symbol,
        report_type=metadata.get("report_type") or report_type,
        fiscal_year=metadata.get("fiscal_year"),
        filing_date=metadata.get("filing_date"),
        report_url=metadata.get("report_url"),
        source=metadata.get("source") or "SEC EDGAR",
    )
    if not report_id:
        print(f"[report-summary] Failed to save company report metadata for {symbol}.")
        return None

    saved_summary = upsert_report_summary(
        report_id=report_id,
        business_summary=generated.get("business_summary"),
        risk_summary=generated.get("risk_summary"),
        mda_summary=generated.get("mda_summary"),
        qualitative_risk_score=generated.get("qualitative_risk_score"),
        model_name=model_name,
    )

    if saved_summary is None:
        return None

    saved_summary.update(
        {
            "symbol": symbol,
            "report_type": metadata.get("report_type") or report_type,
            "fiscal_year": metadata.get("fiscal_year"),
            "filing_date": metadata.get("filing_date"),
            "report_url": metadata.get("report_url"),
            "source": metadata.get("source") or "SEC EDGAR",
        }
    )

    print(f"[report-summary] Generated and cached {report_type} summary for {symbol}.")
    return saved_summary


if __name__ == "__main__":
    test_symbol = os.getenv("TEST_REPORT_SYMBOL", "AAPL")
    result = generate_and_cache_report_summary(test_symbol, report_type="10-K")
    print(json.dumps(result, indent=2, ensure_ascii=False))