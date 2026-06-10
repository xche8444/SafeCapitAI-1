"""Statement fetcher - Fetch financial statements concurrently from Yahoo Finance (annual reports, keep most recent N years)"""

import random
import time
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, List, Optional, Tuple, Set

import pandas as pd
import yfinance as yf

from comp5703_dataCollection.entities import Financial, FinancialStatement


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Error classification (option A: expose real errors)
# ---------------------------------------------------------------------------
# Current Yahoo Finance failure modes are mainly three types; previously in `_fetch_yearly`
# `except Exception: pass` errors were swallowed, making it unclear in logs whether it was rate limit or truly no data.
# Here errors are explicitly categorized and returned with category prefixes for upstream handling, enabling
# `grep rate_limited` style grep-based aggregation.

ERROR_RATE_LIMITED = "rate_limited"     # 401 / 429 / Too Many Requests / Unauthorized / Invalid Crumb
ERROR_NETWORK = "network_error"         # transient errors like connection/timeout/5xx
ERROR_EMPTY_RESPONSE = "empty_response" # API succeeded but all three statements are empty (true Yahoo no-data or silent soft rate-limit)
ERROR_OTHER = "other_error"             # parse error / unknown exception


_RATE_LIMIT_KEYWORDS = (
    "429",
    "too many requests",
    "rate limit",
    "rate-limit",
    "ratelimit",
    "401",
    "unauthorized",
    "invalid crumb",
    "invalid cookie",
    "yfratelimit",
)

_NETWORK_KEYWORDS = (
    "connectionerror",
    "connection reset",
    "connection aborted",
    "connection refused",
    "timeout",
    "timed out",
    "max retries",
    "proxy",
    "remotedisconnected",
    "temporarily unavailable",
    "500",
    "502",
    "503",
    "504",
)


def _classify_exception(exc: BaseException) -> str:
    """Coarse classification by exception class + message. Match rate-limit keywords first, then network errors."""
    msg = (str(exc) or "").lower()
    cls = type(exc).__name__.lower()
    haystack = f"{cls} {msg}"
    if any(k in haystack for k in _RATE_LIMIT_KEYWORDS):
        return ERROR_RATE_LIMITED
    if any(k in haystack for k in _NETWORK_KEYWORDS):
        return ERROR_NETWORK
    return ERROR_OTHER


class FetchError(Exception):
    """Categorized fetch error: category + raw message.

    `str(FetchError)` in the form `"rate_limited: balance_sheet fetch failed: 429 ..."`,
    so upstream can log it directly as an error string.
    """

    def __init__(self, category: str, message: str, original: Optional[BaseException] = None):
        super().__init__(f"{category}: {message}")
        self.category = category
        self.message = message
        self.original = original


class _EmptyResponse(Exception):
    """Internal sentinel: all three statements empty while API raises no error. Used to follow the same retry path."""

    pass


def _normalize_date(date_key) -> Optional[str]:
    try:
        dt = pd.to_datetime(date_key, errors="coerce")
        if pd.isna(dt):
            return None
        return dt.strftime("%Y-%m-%d")
    except Exception:
        return None


def _df_to_long(data, stock_code: str, stock_name: str, statement_type: str) -> pd.DataFrame:
    """Convert yfinance DataFrame/dict output into long format."""
    cols = ["stock_code", "stock_name", "report_date", "fiscal_year",
            "item_name", "item_value", "statement_type"]

    if isinstance(data, pd.DataFrame) and not data.empty:
        data = data.to_dict()
    if not data or not isinstance(data, dict):
        return pd.DataFrame(columns=cols)

    rows = []
    for report_date, items in data.items():
        report_date_str = _normalize_date(report_date)
        if report_date_str is None or not isinstance(items, dict):
            continue
        fiscal_year = pd.to_datetime(report_date_str).year
        for item_name, item_value in items.items():
            if item_name is None:
                continue
            value = pd.to_numeric(item_value, errors="coerce")
            if pd.isna(value):
                continue
            rows.append({
                "stock_code": str(stock_code).strip(),
                "stock_name": str(stock_name).strip(),
                "report_date": report_date_str,
                "fiscal_year": fiscal_year,
                "item_name": str(item_name).strip(),
                "item_value": value,
                "statement_type": statement_type,
            })
    return pd.DataFrame(rows, columns=cols) if rows else pd.DataFrame(columns=cols)


def _filter_recent_years(df: pd.DataFrame, years: int) -> pd.DataFrame:
    """Keep the most recent N distinct years for each stock_code (consistent with the original script)."""
    if df.empty or years <= 0:
        return df
    work = df.copy()
    work["_year"] = pd.to_datetime(work["report_date"], errors="coerce").dt.year
    work = work.dropna(subset=["_year"])
    work["_year"] = work["_year"].astype(int)

    def keep_recent(series: pd.Series) -> pd.Series:
        uniq = sorted(series.dropna().unique())
        if len(uniq) <= years:
            return series.isin(uniq)
        return series.isin(uniq[-years:])

    mask = work.groupby("stock_code")["_year"].transform(keep_recent)
    return work[mask].drop(columns=["_year"]).reset_index(drop=True)


def _filter_target_years(df: pd.DataFrame, target_years: List[int]) -> pd.DataFrame:
    """Keep only data from the specified year list (e.g. [2020, 2021, 2022, 2023, 2024, 2025])."""
    if df.empty or not target_years:
        return df
    work = df.copy()
    work["_year"] = pd.to_datetime(work["report_date"], errors="coerce").dt.year
    work = work.dropna(subset=["_year"])
    work["_year"] = work["_year"].astype(int)
    mask = work["_year"].isin(target_years)
    return work[mask].drop(columns=["_year"]).reset_index(drop=True)


def _long_to_statements_by_year(df: pd.DataFrame, statement_type: str) -> Dict[int, FinancialStatement]:
    """Split long-format rows by fiscal_year into FinancialStatement objects, returning {year: stmt}."""
    if df.empty:
        return {}

    result = {}
    for year, grp in df.groupby("fiscal_year"):
        latest_date = grp["report_date"].max()
        items = {
            str(k): float(v) for k, v in zip(grp["item_name"], grp["item_value"])
        }
        if items:
            result[int(year)] = FinancialStatement(
                statement_type=statement_type,
                report_date=str(latest_date),
                fiscal_year=int(year),
                items=items,
            )
    return result


class StatementFetcher:
    """Fetch annual reports concurrently from Yahoo Finance, keeping the most recent N years or a specified year list."""

    def __init__(
        self,
        max_workers: int = 6,
        years: int = 6,
        target_years: Optional[List[int]] = None,
        pause_base: float = 0.1,
        pause_jitter: float = 0.1,
        retries: int = 4,
    ):
        self.max_workers = max_workers
        self.years = years
        self.target_years = target_years  # When explicit years are specified, they take precedence and years is ignored
        self.pause_base = pause_base
        self.pause_jitter = pause_jitter
        self.retries = retries

    def _apply_year_filter(self, df: pd.DataFrame) -> pd.DataFrame:
        """Filter data by target_years or years."""
        if self.target_years:
            return _filter_target_years(df, self.target_years)
        return _filter_recent_years(df, self.years)

    def fetch_for_ticker(
        self, ticker: str, company_name: str,
    ) -> Tuple[Dict[int, FinancialStatement], Dict[int, FinancialStatement], Dict[int, FinancialStatement], Optional[str]]:
        """
        Returns (bs_by_year, inc_by_year, cf_by_year, error_msg)
        Each dict is {fiscal_year: FinancialStatement}

        On failure, error_msg starts with category prefix (see ERROR_* constants at top),
        for easier upstream log aggregation. Typical form:
          - "rate_limited: balance_sheet fetch failed: 429 ..."
          - "network_error: cashflow fetch failed: ReadTimeoutError ..."
          - "empty_response: All statements empty"
          - "other_error: ..."
        """
        sleep_time = self.pause_base + random.random() * self.pause_jitter

        for attempt in range(1, self.retries + 1):
            time.sleep(min(sleep_time, 8.0))
            try:
                t_obj = yf.Ticker(ticker)

                bs_long = self._apply_year_filter(
                    _df_to_long(self._fetch_yearly(t_obj, "balance_sheet"), ticker, company_name, "balance_sheet"),
                )
                inc_long = self._apply_year_filter(
                    _df_to_long(self._fetch_yearly(t_obj, "income_statement"), ticker, company_name, "income_statement"),
                )
                cf_long = self._apply_year_filter(
                    _df_to_long(self._fetch_yearly(t_obj, "cashflow"), ticker, company_name, "cashflow"),
                )

                bs_by_year = _long_to_statements_by_year(bs_long, "balance_sheet")
                inc_by_year = _long_to_statements_by_year(inc_long, "income_statement")
                cf_by_year = _long_to_statements_by_year(cf_long, "cashflow")

                if not any([bs_by_year, inc_by_year, cf_by_year]):
                    raise _EmptyResponse("All statements empty")

                return bs_by_year, inc_by_year, cf_by_year, None

            except FetchError as e:
                sleep_time = min(sleep_time * 2, 8.0)
                if attempt == self.retries:
                    return {}, {}, {}, str(e)
            except _EmptyResponse as e:
                sleep_time = min(sleep_time * 2, 8.0)
                if attempt == self.retries:
                    return {}, {}, {}, f"{ERROR_EMPTY_RESPONSE}: {e}"
            except Exception as e:
                sleep_time = min(sleep_time * 2, 8.0)
                if attempt == self.retries:
                    category = _classify_exception(e)
                    return {}, {}, {}, f"{category}: {e}"

        return {}, {}, {}, f"{ERROR_OTHER}: All retries exhausted"

    @staticmethod
    def _fetch_yearly(ticker_obj, kind: str):
        """Fetch annual report data (using yearly frequency, consistent with the original script).

        On success, returns the raw yfinance structure (dict or DataFrame, which may be empty).
        Any exception is categorized and raised as FetchError instead of being silently swallowed, so upstream
        can distinguish true Yahoo no-data from rate-limit/network errors.
        """
        try:
            if kind == "balance_sheet":
                return ticker_obj.get_balance_sheet(as_dict=True, freq="yearly")
            elif kind == "income_statement":
                return ticker_obj.get_income_stmt(as_dict=True, freq="yearly")
            elif kind == "cashflow":
                return ticker_obj.get_cashflow(as_dict=True, freq="yearly")
            return {}
        except Exception as e:
            category = _classify_exception(e)
            raise FetchError(category, f"{kind} fetch failed: {e}", original=e) from e

    def fetch_batch(
        self, symbols: List[Tuple[str, str]],
    ) -> Dict[str, Tuple[Dict, Dict, Dict, Optional[str]]]:
        """
        Batch concurrent fetch.
        Returns {symbol: (bs_by_year, inc_by_year, cf_by_year, error)}
        """
        results = {}
        total = len(symbols)
        completed = 0
        success_count = 0
        error_count = 0
        empty_count = 0

        if total == 0:
            logger.info("Statement fetch skipped: no symbols to process")
            return results

        logger.info(
            "Statement fetch started: symbols=%d max_workers=%d target_years=%s years=%s",
            total,
            self.max_workers,
            self.target_years,
            self.years,
        )

        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            futures = {
                executor.submit(self.fetch_for_ticker, symbol, name): symbol
                for symbol, name in symbols
            }
            for future in as_completed(futures):
                symbol = futures[future]
                try:
                    result = future.result()
                    results[symbol] = result
                    bs_by_year, inc_by_year, cf_by_year, error = result
                    if any([bs_by_year, inc_by_year, cf_by_year]):
                        success_count += 1
                    elif error:
                        error_count += 1
                    else:
                        empty_count += 1
                except Exception as e:
                    category = _classify_exception(e)
                    results[symbol] = ({}, {}, {}, f"{category}: {e}")
                    error_count += 1

                completed += 1
                if completed <= 5 or completed % 25 == 0 or completed == total:
                    logger.info(
                        "Statement fetch progress: %d/%d completed, success=%d, errors=%d, empty=%d, latest=%s",
                        completed,
                        total,
                        success_count,
                        error_count,
                        empty_count,
                        symbol,
                    )
        return results
