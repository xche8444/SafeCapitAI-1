"""Routes for financial fundamentals and events."""
import csv
from datetime import date, timedelta
import io
import os
import time
from concurrent.futures import ThreadPoolExecutor

import requests
from flask import Blueprint, jsonify, request

try:
    from service import (
        get_cached_fundamentals_metrics,
        upsert_fundamentals_metrics,
        get_latest_report_summary,
        upsert_fundamentals_score,
        get_latest_fundamentals_score,
    )
except Exception as e:
    print(f"[fundamentals-metrics] Cache service import failed: {e}")
    get_cached_fundamentals_metrics = None
    upsert_fundamentals_metrics = None
    get_latest_report_summary = None
    upsert_fundamentals_score = None
    get_latest_fundamentals_score = None

try:
    from report_summary_generator import generate_and_cache_report_summary
except Exception as e:
    print(f"[report-summary] Generator import failed: {e}")
    generate_and_cache_report_summary = None

fundamentals_bp = Blueprint("fundamentals", __name__)

FINNHUB_BASE_URL = "https://finnhub.io/api/v1"
FINNHUB_TIMEOUT_SEC = 12
ALPHA_VANTAGE_URL = "https://www.alphavantage.co/query"
ALPHA_VANTAGE_TIMEOUT_SEC = 15

FRED_BASE_URL = "https://api.stlouisfed.org/fred"
FRED_TIMEOUT_SEC = 15

LOW_VALUE_ECONOMIC_KEYWORDS = [
    "holiday",
    "bank holiday",
    "observance",
    "festival",
    "liberation",
    "buddha",
    "victory in europe",
    "national day",
    "constitution day",
    "independence day",
    "republic day",
    "memorial day",
]

def _is_low_value_economic_event(title: str, importance: str = "") -> bool:
    """Return True for holiday-style events that are less useful for financial analysis.

    This does not create mock data. It only filters real API results so that the dashboard
    focuses on market-relevant macro events.
    """
    normalized_title = (title or "").strip().lower()
    normalized_importance = (importance or "").strip().lower()

    if not normalized_title:
        return True

    if any(keyword in normalized_title for keyword in LOW_VALUE_ECONOMIC_KEYWORDS):
        return True

    # Very short low-impact events are often holidays or local observances from calendar APIs.
    if normalized_importance == "low" and len(normalized_title.split()) <= 3:
        return True

    return False


def _safe_float(value):
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None



# Helper: safe int conversion (after _safe_float)
def _safe_int(value):
    try:
        if value is None or value == "":
            return None
        return int(float(value))
    except (TypeError, ValueError):
        return None


# --- Alpha Vantage OVERVIEW validation helpers ---
def _is_blank_alpha_vantage_value(value) -> bool:
    return value is None or str(value).strip() in {"", "None", "null", "-"}


def _has_valid_alpha_vantage_overview_data(data: dict) -> bool:
    """Return True only when Alpha Vantage OVERVIEW contains usable company data.

    Alpha Vantage free-tier/rate-limit responses may return empty JSON, notes,
    information messages, or an object where all important fields are blank.
    Those responses must not be cached as valid fundamentals metrics.
    """
    if not isinstance(data, dict) or not data:
        return False

    if data.get("Note") or data.get("Error Message") or data.get("Information"):
        return False

    required_identity_fields = ["Symbol", "Name"]
    useful_metric_fields = [
        "MarketCapitalization",
        "PERatio",
        "EPS",
        "ReturnOnEquityTTM",
        "ProfitMargin",
        "OperatingMarginTTM",
        "QuarterlyRevenueGrowthYOY",
        "AnalystTargetPrice",
    ]

    has_identity = any(not _is_blank_alpha_vantage_value(data.get(field)) for field in required_identity_fields)
    has_metric = any(not _is_blank_alpha_vantage_value(data.get(field)) for field in useful_metric_fields)

    return has_identity and has_metric


# --- Helper: first valid float/int from multiple options ---
def _first_valid_float(*values):
    for value in values:
        parsed = _safe_float(value)
        if parsed is not None:
            return parsed
    return None



def _first_valid_int(*values):
    for value in values:
        parsed = _safe_int(value)
        if parsed is not None:
            return parsed
    return None


# --- Helper: Normalize percent-style metrics to decimal format for frontend ---
def _normalize_percent_metric(value):
    """Normalize percentage-like API values to decimal format for the frontend.

    Frontend percent formatter multiplies values by 100. Alpha Vantage often returns
    decimals such as 0.166, while Finnhub often returns percentages such as 16.6.
    This helper converts Finnhub-style percentage values into decimals.
    """
    parsed = _safe_float(value)
    if parsed is None:
        return None
    if abs(parsed) > 1:
        return parsed / 100
    return parsed


# --- Fundamentals-only score helpers ---
def _clamp_score(value, minimum=0, maximum=100):
    parsed = _safe_float(value)
    if parsed is None:
        return None
    return max(minimum, min(maximum, parsed))


def _score_fundamentals_metrics(metrics: dict):
    """Calculate a simple fundamentals-only score from cached/live real metrics.

    This score intentionally excludes news and social sentiment because those are
    short-lived signals and should only affect lower-timeframe scores such as 1H.
    The output is a 0-100 score plus the components used for explainability.
    """
    if not isinstance(metrics, dict):
        return None

    components = {}

    pe_ratio = _safe_float(metrics.get("pe_ratio"))
    eps = _safe_float(metrics.get("eps"))
    roe = _safe_float(metrics.get("roe"))
    profit_margin = _safe_float(metrics.get("profit_margin"))
    revenue_growth = _safe_float(metrics.get("revenue_growth"))
    debt_to_equity = _safe_float(metrics.get("debt_to_equity"))
    current_ratio = _safe_float(metrics.get("current_ratio"))
    free_cash_flow = _safe_float(metrics.get("free_cash_flow"))

    if pe_ratio is not None and pe_ratio > 0:
        if pe_ratio <= 15:
            components["pe_ratio"] = 85
        elif pe_ratio <= 25:
            components["pe_ratio"] = 70
        elif pe_ratio <= 40:
            components["pe_ratio"] = 50
        else:
            components["pe_ratio"] = 30

    if eps is not None:
        components["eps"] = 75 if eps > 0 else 30

    if roe is not None:
        components["roe"] = _clamp_score(50 + roe * 200)

    if profit_margin is not None:
        components["profit_margin"] = _clamp_score(50 + profit_margin * 150)

    if revenue_growth is not None:
        components["revenue_growth"] = _clamp_score(50 + revenue_growth * 150)

    if debt_to_equity is not None:
        if debt_to_equity <= 0.5:
            components["debt_to_equity"] = 85
        elif debt_to_equity <= 1.5:
            components["debt_to_equity"] = 65
        elif debt_to_equity <= 3:
            components["debt_to_equity"] = 45
        else:
            components["debt_to_equity"] = 25

    if current_ratio is not None:
        if 1.5 <= current_ratio <= 3:
            components["current_ratio"] = 80
        elif current_ratio >= 1:
            components["current_ratio"] = 60
        else:
            components["current_ratio"] = 35

    if free_cash_flow is not None:
        components["free_cash_flow"] = 75 if free_cash_flow > 0 else 35

    if not components:
        return None

    score = round(sum(components.values()) / len(components), 2)
    return {
        "score": score,
        "components": components,
        "source": metrics.get("source") or "fundamentals metrics",
    }


# Helper to calculate and store fundamentals-only score if possible
def _save_fundamentals_score_if_possible(symbol: str, metrics: dict):
    """Calculate and store fundamentals-only score whenever metrics are available."""
    if upsert_fundamentals_score is None:
        return None

    score_payload = _score_fundamentals_metrics(metrics)
    if score_payload is None:
        print(f"[fundamentals-score] Unable to calculate score for {symbol}.")
        return None

    saved_score = upsert_fundamentals_score(
        symbol=symbol,
        score=score_payload["score"],
        components=score_payload["components"],
        source=score_payload["source"],
    )

    if saved_score is not None:
        print(f"[fundamentals-score] Saved fundamentals score for {symbol}: {score_payload['score']}.")
    else:
        print(f"[fundamentals-score] Failed to save fundamentals score for {symbol}.")

    return saved_score


def _calculate_free_cash_flow_from_finnhub(metric: dict, profile: dict):
    """Calculate total free cash flow from real Finnhub per-share data when possible.

    Finnhub's basic metrics often expose free cash flow per share, while profile2
    exposes shares outstanding in millions. If either value is missing, return None.
    """
    fcf_per_share = _first_valid_float(
        metric.get("freeCashFlowPerShareTTM"),
        metric.get("freeCashFlowPerShareAnnual"),
        metric.get("fcfPerShareTTM"),
        metric.get("fcfPerShareAnnual"),
    )
    shares_outstanding_million = _safe_float(profile.get("shareOutstanding"))

    if fcf_per_share is None or shares_outstanding_million is None:
        return None

    return int(fcf_per_share * shares_outstanding_million * 1_000_000)


def _to_ymd(value):
    if not value:
        return None
    as_str = str(value)
    return as_str[:10] if len(as_str) >= 10 else as_str


def _fetch_finnhub_calendar(path: str, from_ymd: str, to_ymd: str, api_key: str):
    url = f"{FINNHUB_BASE_URL}{path}"
    response = requests.get(
        url,
        params={"from": from_ymd, "to": to_ymd, "token": api_key},
        timeout=FINNHUB_TIMEOUT_SEC,
    )
    response.raise_for_status()
    data = response.json()
    return data.get("economicCalendar") or data.get("earningsCalendar") or data.get("calendar") or []


#def _fetch_finnhub_earnings(symbol: str):
def _fetch_finnhub_earnings(symbol: str, from_ymd: str = None, to_ymd: str = None):
    api_key = (os.getenv("FINNHUB_API_KEY") or "").strip()
    if not api_key:
        print("[financial-events] FINNHUB_API_KEY missing.")
        return []

    today = date.today()
    from_ymd = from_ymd or today.isoformat()
    to_ymd = to_ymd or (today + timedelta(days=90)).isoformat()

    

    print(f"[financial-events] selected symbol: {symbol or '(none)'}")
    print(
        "[financial-events] Finnhub earnings request params: "
        f"from={from_ymd}, to={to_ymd}, token={'set' if api_key else 'missing'}"
    )

    earnings = []
    try:
        earnings_raw = _fetch_finnhub_calendar("/calendar/earnings", from_ymd, to_ymd, api_key)
        print(f"[financial-events] raw earnings returned: {len(earnings_raw)}")

        for item in earnings_raw:
            item_symbol = (item.get("symbol") or "").strip().upper()
            if symbol and item_symbol != symbol:
                continue

            earnings.append(
                {
                    "symbol": item_symbol,
                    "company_name": item.get("company") or item_symbol,
                    "report_date": _to_ymd(item.get("date")),
                    "eps_estimate": _safe_float(item.get("epsEstimate")),
                    "eps_actual": _safe_float(item.get("epsActual")),
                    "currency": item.get("currency"),
                }
            )
        print(f"[financial-events] filtered earnings returned: {len(earnings)}")
        return earnings
    except Exception as e:
        print(f"[financial-events] Finnhub earnings request failed: {e}")
        return []


def _fetch_finnhub_economic(from_ymd: str = None, to_ymd: str = None):
    api_key = (os.getenv("FINNHUB_API_KEY") or "").strip()
    if not api_key:
        print("[financial-events] FINNHUB_API_KEY missing.")
        return []

    today = date.today()
    from_ymd = from_ymd or today.isoformat()
    to_ymd = to_ymd or (today + timedelta(days=365)).isoformat()

    economic = []
    try:
        economic_raw = _fetch_finnhub_calendar("/calendar/economic", from_ymd, to_ymd, api_key)
        skipped = 0
        for item in economic_raw:
            title = item.get("event") or item.get("country") or "Economic event"
            importance = str(item.get("impact") or "")
            event_date = _to_ymd(item.get("date") or item.get("time"))

            if _is_low_value_economic_event(title, importance):
                skipped += 1
                continue

            economic.append(
                {
                    "title": title,
                    "country": item.get("country"),
                    "event_date": event_date,
                    "importance": importance,
                    "previous_value": _safe_float(item.get("prev")),
                    "forecast_value": _safe_float(item.get("estimate")),
                    "actual_value": _safe_float(item.get("actual")),
                }
            )
        print(
            "[financial-events] Finnhub economic returned: "
            f"raw={len(economic_raw)}, kept={len(economic)}, skipped={skipped}"
        )
        return economic
    except Exception as e:
        print(f"[financial-events] Finnhub economic request failed: {e}")
        return []


def _fetch_fred_economic(from_ymd: str = None, to_ymd: str = None):
    """Fallback economic calendar using FRED release dates.

    FRED does not provide company earnings, but it can provide economic release dates.
    This is used only when Finnhub returns no economic events.
    """
    api_key = (os.getenv("FRED_API_KEY") or "").strip()
    if not api_key:
        print("[financial-events] FRED_API_KEY missing.")
        return []

    today = date.today()
    from_ymd = from_ymd or today.isoformat()
    to_ymd = to_ymd or (today + timedelta(days=365)).isoformat()

    try:
        response = requests.get(
            f"{FRED_BASE_URL}/releases/dates",
            params={
                "api_key": api_key,
                "file_type": "json",
                "realtime_start": from_ymd,
                "realtime_end": to_ymd,
            },
            timeout=FRED_TIMEOUT_SEC,
        )
        response.raise_for_status()
        data = response.json()
        release_dates = data.get("release_dates") or []

        economic = []
        skipped = 0
        for item in release_dates:
            event_date = _to_ymd(item.get("date"))
            if not event_date:
                continue

            title = item.get("release_name") or "Economic release"
            importance = "medium"

            if _is_low_value_economic_event(title, importance):
                skipped += 1
                continue

            economic.append(
                {
                    "title": title,
                    "country": "US",
                    "event_date": event_date,
                    "importance": importance,
                    "previous_value": None,
                    "forecast_value": None,
                    "actual_value": None,
                }
            )

        print(
            "[financial-events] FRED fallback economic returned: "
            f"raw={len(release_dates)}, kept={len(economic)}, skipped={skipped}"
        )
        return economic
    except Exception as e:
        print(f"[financial-events] FRED economic fallback failed: {e}")
        return []

def _fetch_alpha_vantage_earnings(symbol: str):
    api_key = (os.getenv("ALPHA_VANTAGE_API_KEY") or "").strip()
    if not api_key:
        print("[financial-events] ALPHA_VANTAGE_API_KEY missing.")
        return []
    if not symbol:
        return []

    try:
        response = requests.get(
            ALPHA_VANTAGE_URL,
            params={
                "function": "EARNINGS_CALENDAR",
                "symbol": symbol,
                "horizon": "12month",
                "apikey": api_key,
            },
            timeout=ALPHA_VANTAGE_TIMEOUT_SEC,
        )
        response.raise_for_status()
        text = response.text.strip()
        if not text:
            return []

        reader = csv.DictReader(io.StringIO(text))
        rows = []
        selected_symbol = symbol.upper()
        for row in reader:
            row_symbol = (row.get("symbol") or "").strip().upper()
            if row_symbol != selected_symbol:
                continue

            rows.append(
                {
                    "symbol": row_symbol,
                    "company_name": row.get("name") or row_symbol,
                    "report_date": _to_ymd(row.get("reportDate")),
                    "eps_estimate": _safe_float(row.get("estimate")),
                    "eps_actual": _safe_float(row.get("eps")),
                    "currency": row.get("currency"),
                }
            )

        print(f"[financial-events] Alpha Vantage fallback earnings returned: {len(rows)}")
        return rows
    except Exception as e:
        print(f"[financial-events] Alpha Vantage earnings request failed: {e}")
        return []


# Fetch company fundamentals from Alpha Vantage OVERVIEW (after _fetch_alpha_vantage_earnings, before _fetch_finnhub_financial_events)

def _fetch_alpha_vantage_overview(symbol: str):
    """Fetch company fundamentals from Alpha Vantage OVERVIEW.

    Returns only real API data. Missing values are returned as None instead of mock values.
    """
    api_key = (os.getenv("ALPHA_VANTAGE_API_KEY") or "").strip()
    if not api_key:
        print("[fundamentals-metrics] ALPHA_VANTAGE_API_KEY missing.")
        return None
    if not symbol:
        return None

    try:
        response = requests.get(
            ALPHA_VANTAGE_URL,
            params={
                "function": "OVERVIEW",
                "symbol": symbol,
                "apikey": api_key,
            },
            timeout=ALPHA_VANTAGE_TIMEOUT_SEC,
        )
        response.raise_for_status()
        data = response.json()

        # Alpha Vantage returns an empty object, Note/Error/Information messages,
        # or sometimes a blank object when rate-limited or unsupported.
        if not _has_valid_alpha_vantage_overview_data(data):
            print(f"[fundamentals-metrics] Invalid Alpha Vantage overview data for {symbol}: {data}")
            return None

        metrics = {
            "symbol": data.get("Symbol") or symbol,
            "company_name": data.get("Name"),
            "sector": data.get("Sector"),
            "industry": data.get("Industry"),
            "description": data.get("Description"),
            "market_cap": _safe_int(data.get("MarketCapitalization")),
            "pe_ratio": _safe_float(data.get("PERatio")),
            "eps": _safe_float(data.get("EPS")),
            "roe": _safe_float(data.get("ReturnOnEquityTTM")),
            "profit_margin": _safe_float(data.get("ProfitMargin")),
            "operating_margin": _safe_float(data.get("OperatingMarginTTM")),
            "revenue_growth": _safe_float(data.get("QuarterlyRevenueGrowthYOY")),
            "analyst_target_price": _safe_float(data.get("AnalystTargetPrice")),
            "debt_to_equity": None,
            "current_ratio": None,
            "free_cash_flow": None,
            "source": "Alpha Vantage OVERVIEW",
        }

        parsed_values = [
            metrics.get("market_cap"),
            metrics.get("pe_ratio"),
            metrics.get("eps"),
            metrics.get("roe"),
            metrics.get("profit_margin"),
            metrics.get("operating_margin"),
            metrics.get("revenue_growth"),
            metrics.get("analyst_target_price"),
        ]
        if all(value is None for value in parsed_values):
            print(f"[fundamentals-metrics] Parsed Alpha Vantage overview has no usable numeric metrics for {symbol}.")
            return None

        return metrics
    except Exception as e:
        print(f"[fundamentals-metrics] Alpha Vantage overview request failed: {e}")
        return None


# --- Finnhub fallback for fundamentals metrics if Alpha Vantage is missing/unusable ---
def _fetch_finnhub_fundamentals_metrics(symbol: str):
    """Fetch company fundamentals from Finnhub as a real-data fallback.

    This is used when Alpha Vantage returns no usable OVERVIEW data or hits free-tier limits.
    Missing values are returned as None. No mock data is generated.
    """
    api_key = (os.getenv("FINNHUB_API_KEY") or "").strip()
    if not api_key:
        print("[fundamentals-metrics] FINNHUB_API_KEY missing for metrics fallback.")
        return None
    if not symbol:
        return None

    try:
        profile_resp = requests.get(
            f"{FINNHUB_BASE_URL}/stock/profile2",
            params={"symbol": symbol, "token": api_key},
            timeout=FINNHUB_TIMEOUT_SEC,
        )
        profile_resp.raise_for_status()
        profile = profile_resp.json() or {}

        metric_resp = requests.get(
            f"{FINNHUB_BASE_URL}/stock/metric",
            params={"symbol": symbol, "metric": "all", "token": api_key},
            timeout=FINNHUB_TIMEOUT_SEC,
        )
        metric_resp.raise_for_status()
        metric_payload = metric_resp.json() or {}
        metric = metric_payload.get("metric") or {}

        if not profile and not metric:
            print(f"[fundamentals-metrics] Finnhub returned no profile/metric data for {symbol}.")
            return None

        # Finnhub marketCapitalization is usually in millions of USD.
        market_cap_million = _safe_float(profile.get("marketCapitalization"))
        market_cap = int(market_cap_million * 1_000_000) if market_cap_million is not None else None
        free_cash_flow = _calculate_free_cash_flow_from_finnhub(metric, profile)

        metrics = {
            "symbol": symbol,
            "company_name": profile.get("name"),
            "sector": None,
            "industry": profile.get("finnhubIndustry"),
            "description": None,
            "market_cap": market_cap,
            "pe_ratio": _first_valid_float(
                metric.get("peNormalizedAnnual"),
                metric.get("peTTM"),
                metric.get("peBasicExclExtraTTM"),
                metric.get("peInclExtraTTM"),
            ),
            "eps": _first_valid_float(
                metric.get("epsAnnual"),
                metric.get("epsBasicExclExtraItemsTTM"),
                metric.get("epsInclExtraItemsTTM"),
            ),
            "roe": _normalize_percent_metric(
                _first_valid_float(
                    metric.get("roeTTM"),
                    metric.get("roeAnnual"),
                )
            ),
            "profit_margin": _normalize_percent_metric(
                _first_valid_float(
                    metric.get("netProfitMarginTTM"),
                    metric.get("netProfitMarginAnnual"),
                )
            ),
            "operating_margin": _normalize_percent_metric(
                _first_valid_float(
                    metric.get("operatingMarginTTM"),
                    metric.get("operatingMarginAnnual"),
                )
            ),
            "revenue_growth": _normalize_percent_metric(
                _first_valid_float(
                    metric.get("revenueGrowthTTMYoy"),
                    metric.get("revenueGrowthQuarterlyYoy"),
                    metric.get("revenueGrowthAnnualYoy"),
                )
            ),
            "analyst_target_price": None,
            "debt_to_equity": _first_valid_float(
                metric.get("totalDebt/totalEquityAnnual"),
                metric.get("totalDebt/totalEquityQuarterly"),
            ),
            "current_ratio": _first_valid_float(
                metric.get("currentRatioAnnual"),
                metric.get("currentRatioQuarterly"),
            ),
            "free_cash_flow": free_cash_flow,
            "source": "Finnhub profile2/stock metric fallback",
        }

        parsed_values = [
            metrics.get("market_cap"),
            metrics.get("pe_ratio"),
            metrics.get("eps"),
            metrics.get("roe"),
            metrics.get("profit_margin"),
            metrics.get("operating_margin"),
            metrics.get("revenue_growth"),
            metrics.get("debt_to_equity"),
            metrics.get("current_ratio"),
            metrics.get("free_cash_flow"),
        ]
        if all(value is None for value in parsed_values):
            print(f"[fundamentals-metrics] Finnhub metrics fallback has no usable numeric metrics for {symbol}.")
            return None

        print(f"[fundamentals-metrics] Finnhub fallback metrics returned usable data for {symbol}.")
        return metrics
    except Exception as e:
        print(f"[fundamentals-metrics] Finnhub metrics fallback failed for {symbol}: {e}")
        return None


# In-memory cache for the calendar events fetch. These external calls are slow
# (Finnhub/AlphaVantage/FRED, 12-15s each with serial fallback chains) and the
# data only changes day-to-day, so a 30-min cache is safe.
_events_cache: dict = {}
_EVENTS_CACHE_TTL = 1800  # 30 minutes


def _earnings_chain(symbol: str, from_ymd: str, to_ymd: str):
    earnings = _fetch_finnhub_earnings(symbol, from_ymd, to_ymd)
    if symbol and len(earnings) == 0:
        print(f"[financial-events] No Finnhub earnings for {symbol}; trying Alpha Vantage fallback.")
        earnings = _fetch_alpha_vantage_earnings(symbol)
    return earnings


def _economic_chain(from_ymd: str, to_ymd: str):
    economic = _fetch_finnhub_economic(from_ymd, to_ymd)
    if len(economic) == 0:
        print("[financial-events] No Finnhub economic events; trying FRED fallback.")
        economic = _fetch_fred_economic(from_ymd, to_ymd)
    return economic


def _fetch_finnhub_financial_events(symbol: str, from_ymd: str = None, to_ymd: str = None):
    cache_key = f"{symbol or ''}|{from_ymd or ''}|{to_ymd or ''}"
    hit = _events_cache.get(cache_key)
    if hit and (time.time() - hit["ts"]) < _EVENTS_CACHE_TTL:
        return hit["earnings"], hit["economic"]

    # earnings and economic chains are independent → fetch concurrently so the
    # worst case is max(chain) instead of sum(chain).
    with ThreadPoolExecutor(max_workers=2) as ex:
        f_earnings = ex.submit(_earnings_chain, symbol, from_ymd, to_ymd)
        f_economic = ex.submit(_economic_chain, from_ymd, to_ymd)
        earnings = f_earnings.result()
        economic = f_economic.result()

    print(
        "[financial-events] financial-events request: "
        f"symbol={symbol or '(none)'}, from={from_ymd}, to={to_ymd}, "
        f"earnings={len(earnings)}, economic={len(economic)}"
    )
    _events_cache[cache_key] = {"earnings": earnings, "economic": economic, "ts": time.time()}
    return earnings, economic

@fundamentals_bp.route("/events")
def get_financial_events():
    """Get financial events including earnings and economic events."""
    event_type = request.args.get("type", "all")  # all, earnings, economic




    #symbol = (request.args.get("symbol") or "").strip().upper()
    #earnings, economic = _fetch_finnhub_financial_events(symbol)
    symbol = (request.args.get("symbol") or "").strip().upper()
    from_ymd = request.args.get("from")
    to_ymd = request.args.get("to")
    earnings, economic = _fetch_finnhub_financial_events(symbol, from_ymd, to_ymd)



    events = []

    if event_type in ["all", "earnings"]:
        events.extend([{"type": "earnings", **event} for event in earnings])

    if event_type in ["all", "economic"]:
        events.extend([{"type": "economic", **event} for event in economic])

    # Sort by date
    events.sort(key=lambda x: x.get("report_date") or x.get("event_date"))

    return jsonify(events)


@fundamentals_bp.route("/financial-events")
def get_financial_events_structured():
    """
    Get financial events organized by type for calendar view.

    Query params:
      - symbol: optional ticker symbol (filters earnings only)
      - from: optional start date in YYYY-MM-DD
      - to: optional end date in YYYY-MM-DD

    Response:
      { "earnings": [...], "economic": [...] }
    """
    symbol = (request.args.get("symbol") or "").strip().upper()
    from_ymd = request.args.get("from")
    to_ymd = request.args.get("to")

    earnings, economic = _fetch_finnhub_financial_events(symbol, from_ymd, to_ymd)
    return jsonify({"earnings": earnings, "economic": economic})


# Route: /metrics - Get company fundamentals metrics for the selected symbol (real Alpha Vantage data)

@fundamentals_bp.route("/metrics")
def get_fundamentals_metrics():
    """
    Get company fundamentals metrics for the selected symbol.

    Query params:
      - symbol: required ticker symbol

    Response:
      {
        "symbol": "AAPL",
        "company_name": "Apple Inc",
        "pe_ratio": ...,
        "eps": ...,
        "roe": ...,
        ...
      }
    """
    symbol = (request.args.get("symbol") or "").strip().upper()
    force_refresh = (request.args.get("refresh") or "").strip().lower() in {"1", "true", "yes"}

    if not symbol:
        return jsonify({"error": "symbol is required"}), 400

    # Step 1: Prefer cached database data if it is still fresh.
    if not force_refresh and get_cached_fundamentals_metrics is not None:
        cached_metrics = get_cached_fundamentals_metrics(symbol, max_age_hours=24)
        if cached_metrics is not None:
            _save_fundamentals_score_if_possible(symbol, cached_metrics)
            print(f"[fundamentals-metrics] Returning cached metrics for {symbol}.")
            return jsonify(cached_metrics)

    # Step 2: If cache is missing/expired, request real data from Alpha Vantage.
    metrics = _fetch_alpha_vantage_overview(symbol)

    # Step 2b: Alpha Vantage can return incomplete data or hit free-tier limits.
    # Try Finnhub as a real-data fallback before giving up.
    if metrics is None:
        print(f"[fundamentals-metrics] No usable Alpha Vantage data for {symbol}; trying Finnhub fallback.")
        metrics = _fetch_finnhub_fundamentals_metrics(symbol)

    if metrics is None:
        # If external API fails but old cache exists, return stale cache with a warning.
        if get_cached_fundamentals_metrics is not None:
            stale_metrics = get_cached_fundamentals_metrics(symbol, max_age_hours=24 * 365 * 10)
            if stale_metrics is not None:
                usable_stale_values = [
                    stale_metrics.get("market_cap"),
                    stale_metrics.get("pe_ratio"),
                    stale_metrics.get("eps"),
                    stale_metrics.get("roe"),
                    stale_metrics.get("profit_margin"),
                    stale_metrics.get("operating_margin"),
                    stale_metrics.get("revenue_growth"),
                    stale_metrics.get("analyst_target_price"),
                ]
                if any(value is not None for value in usable_stale_values):
                    stale_metrics["stale"] = True
                    stale_metrics["message"] = "Returning stale cached metrics because live API data is unavailable."
                    _save_fundamentals_score_if_possible(symbol, stale_metrics)
                    print(f"[fundamentals-metrics] Returning stale cached metrics for {symbol}.")
                    return jsonify(stale_metrics)
                print(f"[fundamentals-metrics] Ignoring stale cache for {symbol} because it has no usable metrics.")

        return jsonify(
            {
                "symbol": symbol,
                "metrics": None,
                "message": "No fundamentals metrics available from configured data sources.",
            }
        ), 404

    # Step 3: Save real API result into database cache, then return it.
    if upsert_fundamentals_metrics is not None:
        saved_metrics = upsert_fundamentals_metrics(symbol, metrics)
        if saved_metrics is not None:
            _save_fundamentals_score_if_possible(symbol, saved_metrics)
            print(f"[fundamentals-metrics] Saved and returned fresh metrics for {symbol}.")
            return jsonify(saved_metrics)

    _save_fundamentals_score_if_possible(symbol, metrics)
    print(f"[fundamentals-metrics] Returning fresh metrics without cache save for {symbol}.")
    metrics["cached"] = False
    return jsonify(metrics)


# Route: /report-summary - Get latest cached company report/white paper summary for the selected symbol

@fundamentals_bp.route("/report-summary")
def get_report_summary():
    """
    Get the latest cached company report / white paper summary for the selected symbol.

    Query params:
      - symbol: required ticker symbol
      - report_type: optional report type, default 10-K

    This endpoint only returns cached real/processed report summaries.
    It does not generate mock summaries.
    """
    symbol = (request.args.get("symbol") or "").strip().upper()
    report_type = (request.args.get("report_type") or "10-K").strip().upper()

    if not symbol:
        return jsonify({"error": "symbol is required"}), 400

    if get_latest_report_summary is None:
        return jsonify(
            {
                "symbol": symbol,
                "report_type": report_type,
                "summary": None,
                "message": "Report summary service is not available.",
            }
        ), 503

    summary = get_latest_report_summary(symbol, report_type=report_type)
    if summary is None:
        return jsonify(
            {
                "symbol": symbol,
                "report_type": report_type,
                "summary": None,
                "message": "No cached report summary available for this symbol.",
            }
        ), 404

    return jsonify(summary)


# Route: /report-summary/generate - Generate and cache a real SEC company report summary for the selected symbol.
@fundamentals_bp.route("/report-summary/generate", methods=["POST"])
def generate_report_summary():
    """
    Generate and cache a real SEC company report summary for the selected symbol.

    Query params:
      - symbol: required ticker symbol
      - report_type: optional report type, default 10-K

    This endpoint uses real SEC filing data and Gemini summary generation.
    It does not return mock summaries.
    """
    symbol = (request.args.get("symbol") or "").strip().upper()
    report_type = (request.args.get("report_type") or "10-K").strip().upper()

    if not symbol:
        return jsonify({"error": "symbol is required"}), 400

    if generate_and_cache_report_summary is None:
        return jsonify(
            {
                "symbol": symbol,
                "report_type": report_type,
                "summary": None,
                "message": "Report summary generator is not available.",
            }
        ), 503

    summary = generate_and_cache_report_summary(symbol=symbol, report_type=report_type)
    if summary is None:
        return jsonify(
            {
                "symbol": symbol,
                "report_type": report_type,
                "summary": None,
                "message": "Unable to generate report summary from configured real data sources.",
            }
        ), 502

    return jsonify(summary)

# Route: /report-summary - Get latest cached company report/white paper summary for the selected symbol


@fundamentals_bp.route("/score")
def get_fundamentals_score():
    """Get the latest stored fundamentals-only score for one symbol."""
    symbol = (request.args.get("symbol") or "").strip().upper()

    if not symbol:
        return jsonify({"error": "symbol is required"}), 400

    if get_latest_fundamentals_score is None:
        return jsonify(
            {
                "symbol": symbol,
                "score": None,
                "message": "Fundamentals score service is not available.",
            }
        ), 503

    score = get_latest_fundamentals_score(symbol)
    if score is None:
        return jsonify(
            {
                "symbol": symbol,
                "score": None,
                "message": "No stored fundamentals score available for this symbol.",
            }
        ), 404

    return jsonify(score)


@fundamentals_bp.route("/score/update", methods=["POST"])
def update_fundamentals_score():
    """Calculate and store a fundamentals-only score for one symbol."""
    symbol = (request.args.get("symbol") or "").strip().upper()

    if not symbol:
        return jsonify({"error": "symbol is required"}), 400

    if upsert_fundamentals_score is None:
        return jsonify(
            {
                "symbol": symbol,
                "score": None,
                "message": "Fundamentals score service is not available.",
            }
        ), 503

    metrics = None
    if get_cached_fundamentals_metrics is not None:
        metrics = get_cached_fundamentals_metrics(symbol, max_age_hours=24 * 365 * 10)

    if metrics is None:
        metrics = _fetch_alpha_vantage_overview(symbol)
        if metrics is None:
            metrics = _fetch_finnhub_fundamentals_metrics(symbol)
        if metrics is not None and upsert_fundamentals_metrics is not None:
            saved_metrics = upsert_fundamentals_metrics(symbol, metrics)
            if saved_metrics is not None:
                metrics = saved_metrics

    score_payload = _score_fundamentals_metrics(metrics)
    if score_payload is None:
        return jsonify(
            {
                "symbol": symbol,
                "score": None,
                "message": "Unable to calculate fundamentals score because no usable metrics are available.",
            }
        ), 404

    saved_score = upsert_fundamentals_score(
        symbol=symbol,
        score=score_payload["score"],
        components=score_payload["components"],
        source=score_payload["source"],
    )

    if saved_score is None:
        return jsonify(
            {
                "symbol": symbol,
                "score": score_payload,
                "message": "Score was calculated but could not be saved to database.",
            }
        ), 500

    return jsonify(saved_score)