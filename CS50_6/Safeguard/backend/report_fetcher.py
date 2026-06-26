

"""SEC company report fetcher for Fundamentals report summaries.

This module fetches real company filing metadata from the SEC EDGAR APIs.
It does not return mock report data.

Main responsibility:
- Convert ticker symbol to CIK
- Fetch recent company filings from SEC
- Find the latest 10-K or 10-Q filing
- Return report metadata that can later be stored in `company_reports`
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, asdict
from typing import Any

import requests
from dotenv import load_dotenv

load_dotenv()

SEC_COMPANY_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SEC_SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik}.json"
SEC_ARCHIVES_BASE_URL = "https://www.sec.gov/Archives/edgar/data"
SEC_TIMEOUT_SEC = 20
SEC_REQUEST_DELAY_SEC = 0.2

# SEC requires a clear User-Agent. Put SEC_USER_AGENT in .env if possible.
# Example: SEC_USER_AGENT="Safeguard Capstone Project yyil0178@uni.sydney.edu.au"
DEFAULT_SEC_USER_AGENT = "Safeguard Capstone Project contact@example.com"

_ticker_cik_cache: dict[str, str] = {}


@dataclass
class CompanyReportMetadata:
    symbol: str
    cik: str
    report_type: str
    fiscal_year: int | None
    filing_date: str | None
    accession_number: str
    primary_document: str
    report_url: str
    source: str = "SEC EDGAR"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _normalize_ticker(symbol: str | None) -> str:
    return (symbol or "").strip().upper().replace("-", ".")


def _get_sec_headers() -> dict[str, str]:
    user_agent = (os.getenv("SEC_USER_AGENT") or DEFAULT_SEC_USER_AGENT).strip()
    return {
        "User-Agent": user_agent,
        "Accept-Encoding": "gzip, deflate",
        "Host": "www.sec.gov",
    }


def _get_sec_data_headers() -> dict[str, str]:
    user_agent = (os.getenv("SEC_USER_AGENT") or DEFAULT_SEC_USER_AGENT).strip()
    return {
        "User-Agent": user_agent,
        "Accept-Encoding": "gzip, deflate",
        "Host": "data.sec.gov",
    }


def _request_json(url: str, headers: dict[str, str], params: dict[str, Any] | None = None) -> dict[str, Any] | list[Any] | None:
    """Request JSON from SEC with basic error handling and small delay."""
    try:
        time.sleep(SEC_REQUEST_DELAY_SEC)
        response = requests.get(url, headers=headers, params=params, timeout=SEC_TIMEOUT_SEC)
        response.raise_for_status()
        return response.json()
    except Exception as exc:
        print(f"[report-fetcher] SEC request failed: url={url}, error={exc}")
        return None


def get_cik_for_symbol(symbol: str) -> str | None:
    """Return zero-padded 10-digit CIK for a ticker symbol.

    Uses SEC company_tickers.json. Results are cached in memory for the current backend process.
    """
    symbol = _normalize_ticker(symbol)
    if not symbol:
        return None

    if symbol in _ticker_cik_cache:
        return _ticker_cik_cache[symbol]

    data = _request_json(SEC_COMPANY_TICKERS_URL, headers=_get_sec_headers())
    if not isinstance(data, dict):
        return None

    for item in data.values():
        ticker = _normalize_ticker(str(item.get("ticker", "")))
        if ticker == symbol:
            cik_str = str(item.get("cik_str", "")).strip()
            if not cik_str:
                return None
            cik = cik_str.zfill(10)
            _ticker_cik_cache[symbol] = cik
            return cik

    print(f"[report-fetcher] No CIK found for symbol={symbol}")
    return None


def _extract_fiscal_year(filing_date: str | None) -> int | None:
    if not filing_date or len(filing_date) < 4:
        return None
    try:
        return int(filing_date[:4])
    except ValueError:
        return None


def _build_filing_url(cik: str, accession_number: str, primary_document: str) -> str:
    cik_no_leading_zero = str(int(cik))
    accession_no_dashes = accession_number.replace("-", "")
    return f"{SEC_ARCHIVES_BASE_URL}/{cik_no_leading_zero}/{accession_no_dashes}/{primary_document}"


def fetch_latest_company_report(
    symbol: str,
    report_type: str = "10-K",
) -> dict[str, Any] | None:
    """Fetch latest SEC filing metadata for a ticker.

    Args:
        symbol: Stock ticker, e.g. AAPL, MSFT, TSLA.
        report_type: SEC form type, usually "10-K" or "10-Q".

    Returns:
        Dict containing filing metadata and report URL, or None if unavailable.
    """
    symbol = _normalize_ticker(symbol)
    report_type = (report_type or "10-K").strip().upper()

    if not symbol:
        return None

    cik = get_cik_for_symbol(symbol)
    if not cik:
        return None

    submissions_url = SEC_SUBMISSIONS_URL.format(cik=cik)
    submissions = _request_json(submissions_url, headers=_get_sec_data_headers())
    if not isinstance(submissions, dict):
        return None

    recent = submissions.get("filings", {}).get("recent", {})
    forms = recent.get("form", [])
    filing_dates = recent.get("filingDate", [])
    accession_numbers = recent.get("accessionNumber", [])
    primary_documents = recent.get("primaryDocument", [])

    for idx, form in enumerate(forms):
        if str(form).upper() != report_type:
            continue

        filing_date = filing_dates[idx] if idx < len(filing_dates) else None
        accession_number = accession_numbers[idx] if idx < len(accession_numbers) else None
        primary_document = primary_documents[idx] if idx < len(primary_documents) else None

        if not accession_number or not primary_document:
            continue

        report_url = _build_filing_url(cik, accession_number, primary_document)
        metadata = CompanyReportMetadata(
            symbol=symbol,
            cik=cik,
            report_type=report_type,
            fiscal_year=_extract_fiscal_year(filing_date),
            filing_date=filing_date,
            accession_number=accession_number,
            primary_document=primary_document,
            report_url=report_url,
        )
        print(f"[report-fetcher] Found latest {report_type} for {symbol}: {report_url}")
        return metadata.to_dict()

    print(f"[report-fetcher] No {report_type} filing found for symbol={symbol}")
    return None


def fetch_latest_annual_report(symbol: str) -> dict[str, Any] | None:
    """Convenience wrapper for latest 10-K annual report."""
    return fetch_latest_company_report(symbol, report_type="10-K")


def fetch_latest_quarterly_report(symbol: str) -> dict[str, Any] | None:
    """Convenience wrapper for latest 10-Q quarterly report."""
    return fetch_latest_company_report(symbol, report_type="10-Q")


if __name__ == "__main__":
    # Manual local test only. This does not run during backend startup.
    test_symbol = os.getenv("TEST_REPORT_SYMBOL", "AAPL")
    result = fetch_latest_annual_report(test_symbol)
    print(result)