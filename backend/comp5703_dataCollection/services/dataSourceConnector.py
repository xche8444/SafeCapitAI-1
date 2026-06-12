"""Data source connector - connects to data sources to fetch market and company information.

V2 changes
-------
To bypass Yahoo Finance screener's ~10,000 hard limit per query, this connector uses
"probe + market-cap partitioning + reverse-ticker fallback" three-phase strategy:

1. Phase 1 (probe-asc):Use legacy query `region=xx` + ticker probe once with ascending ticker pagination.
   - If reported_total < SATURATION_THRESHOLD, the market is not saturated and we return directly;
     small markets (e.g., Singapore, South Africa) keep legacy behavior with zero extra cost.
2. Phase 2 (partition):when saturated, query by log-scaled `intradaymarketcap` buckets,
   if a bucket remains >= threshold, split again via geometric midpoint to adapt across currencies/distributions.
3. Phase 3 (reverse):run one more descending-ticker scan to recover tail symbols and
   a small set of null-market-cap equities filtered out by btwn.

Public API signatures of `fetch_country_symbols` / `fetch_all_countries` remain unchanged.
See `SYMBOL_DISCOVERY_V2.md`.
"""

import math
import time
from typing import Dict, List, Optional, Set, Tuple

import pandas as pd
import yfinance as yf
from yfinance import EquityQuery

from comp5703_dataCollection.entities import Company  # noqa: F401 (kept for import compatibility)


PAGE_SIZE = 250
PAUSE_SECONDS = 0.40
MAX_RETRIES = 5

# Yahoo screener single-query total has a hard cap around 10,000;
# any reported_total >= SATURATION_THRESHOLD is treated as saturation and requires splitting.
SATURATION_THRESHOLD = 9800

# Initial market-cap bucket edges (unit: Yahoo intradaymarketcap, local currency).
# Uses logarithmic spacing (~5x per level) from micro-cap to mega-cap; currency differences are adjusted by adaptive splitting.
DEFAULT_MARKETCAP_EDGES: List[Optional[float]] = [
    0,
    5e7,          # 5 0 million
    2.5e8,        # 2.5  hundred million
    1.25e9,       # 12.5  hundred million
    6.25e9,       # 62.5  hundred million
    3.125e10,     # 312.5  hundred million
    1.5625e11,    # 1562.5  hundred million
    7.8125e11,    # 7812.5  hundred million
    None,         # no upper bound
]

# Minimum adaptive split bucket width to prevent infinite recursion in edge cases.
MIN_BUCKET_WIDTH = 1.0

# Maximum market-cap buckets processed per country (including derived splits) as a safety cap.
MAX_BUCKETS_PER_COUNTRY = 64


class DataSourceConnector:
    """Fetches country symbols from Yahoo Finance (V2: breaks through the 10,000 limit)."""

    def __init__(
        self,
        country_to_region: Optional[Dict[str, str]] = None,
        *,
        use_partitioning: bool = True,
        use_reverse_fallback: bool = True,
        marketcap_edges: Optional[List[Optional[float]]] = None,
        saturation_threshold: int = SATURATION_THRESHOLD,
    ):
        """Initialize connector.

        Args:
            country_to_region: mapping from country names to Yahoo region codes.
            use_partitioning: when True, enables the three-phase strategy: probe + market-cap partitioning + reverse fallback.
                False fully falls back to legacy behavior (single-region ascending pagination, max ~10,000).
            use_reverse_fallback: effective only when use_partitioning=True and partitioning is triggered.
                when enabled, adds one descending-ticker sweep to recover misses.
            marketcap_edges: custom initial market-cap edges; defaults to DEFAULT_MARKETCAP_EDGES.
            saturation_threshold: saturation"saturation"threshold for reported total, default 9800.
        """
        self.country_to_region = country_to_region or self._get_default_mapping()
        self.use_partitioning = use_partitioning
        self.use_reverse_fallback = use_reverse_fallback
        self.marketcap_edges = list(marketcap_edges or DEFAULT_MARKETCAP_EDGES)
        self.saturation_threshold = saturation_threshold

    @staticmethod
    def _get_default_mapping() -> Dict[str, str]:
        """Get default mapping from country to Yahoo region code."""
        return {
            "Australia": "au",
            "Brazil": "br",
            "Canada": "ca",
            "China": "cn",
            "France": "fr",
            "Germany": "de",
            "Hong Kong": "hk",
            "India": "in",
            "Italy": "it",
            "Japan": "jp",
            "Mexico": "mx",
            "Netherlands": "nl",
            "Saudi Arabia": "sa",
            "Singapore": "sg",
            "South Africa": "za",
            "South Korea": "kr",
            "Spain": "es",
            "Switzerland": "ch",
            "Turkey": "tr",
            "United Arab Emirates": "ae",
            "United Kingdom": "gb",
            "United States": "us",
        }

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #

    def fetch_country_symbols(self, country: str) -> Tuple[pd.DataFrame, int]:
        """Get all Yahoo symbols for a country.

        Returns:
            (DataFrame(country, region_code, symbol, short_name, long_name,
                       exchange, quote_type, currency, market, market_cap),
             number of unique symbols collected)
        """
        country = country.replace("_", " ")
        if country not in self.country_to_region:
            raise ValueError(
                f"Country '{country}' not in mapping. "
                f"Available: {list(self.country_to_region.keys())}"
            )

        region_code = self.country_to_region[country]

        # Partitioning disabled: fully fallback to legacy behavior
        if not self.use_partitioning:
            rows, _ = self._simple_region_pass(
                country, region_code, sort_asc=True, tag="legacy",
            )
            df = self._finalize(rows, country, region_code)
            return df, len(df)

        collected_rows: List[dict] = []
        seen_symbols: Set[str] = set()

        # === Phase 1: probe + first batch ===
        asc_rows, asc_total = self._simple_region_pass(
            country, region_code, sort_asc=True, tag="probe-asc",
        )
        self._merge_quotes(collected_rows, seen_symbols, asc_rows)

        if asc_total and asc_total < self.saturation_threshold:
            print(
                f"[probe] {country}: reported_total={asc_total} < "
                f"threshold({self.saturation_threshold}), partitioning skipped"
            )
            df = self._finalize(collected_rows, country, region_code)
            return df, len(df)

        print(
            f"[probe] {country}: reported_total={asc_total} >= "
            f"threshold({self.saturation_threshold}), switching to market-cap partitioning"
        )

        # === Phase 2: market-cap partitioning + adaptive splitting ===
        self._partition_by_marketcap(country, region_code, collected_rows, seen_symbols)
        print(
            f"[partition] {country}: market-cap phase done, "
            f"cumulative unique = {len(seen_symbols)}"
        )

        # === Phase 3: descending-ticker fallback (recover null market-cap + alphabet tail) ===
        if self.use_reverse_fallback:
            desc_rows, desc_total = self._simple_region_pass(
                country, region_code, sort_asc=False, tag="reverse-desc",
            )
            added = self._merge_quotes(collected_rows, seen_symbols, desc_rows)
            print(
                f"[reverse] {country}: desc pass reported_total={desc_total}, "
                f"new_unique={added}, cumulative={len(seen_symbols)}"
            )

        df = self._finalize(collected_rows, country, region_code)
        return df, len(df)

    def fetch_all_countries(self) -> pd.DataFrame:
        """Fetch and concatenate symbols for all countries."""
        all_frames: List[pd.DataFrame] = []

        for country in sorted(self.country_to_region.keys()):
            try:
                df, _ = self.fetch_country_symbols(country)
                all_frames.append(df)
                print(f"✓ {country}: {len(df)} symbols")
            except Exception as e:
                print(f"✗ {country}: {e}")

        if all_frames:
            combined = pd.concat(all_frames, ignore_index=True)
            combined = combined.drop_duplicates(
                subset=["country", "symbol"]
            ).reset_index(drop=True)
        else:
            combined = pd.DataFrame()

        return combined

    # ------------------------------------------------------------------ #
    # Phase 1 & 3 helpers: single-query pagination
    # ------------------------------------------------------------------ #

    def _simple_region_pass(
        self, country: str, region_code: str, *, sort_asc: bool, tag: str,
    ) -> Tuple[List[dict], int]:
        """Single-condition `region=xx` query with offset pagination, returns (quotes, reported_total)."""
        query = EquityQuery("eq", ["region", region_code])
        return self._offset_paginate(
            query, tag=f"{tag}/{country}", sort_asc=sort_asc,
        )

    # ------------------------------------------------------------------ #
    # Phase 2: market-cap partitioning + adaptive splitting
    # ------------------------------------------------------------------ #

    def _partition_by_marketcap(
        self,
        country: str,
        region_code: str,
        rows: List[dict],
        seen: Set[str],
    ) -> None:
        """Fetch by market-cap buckets and merge in-place into rows/seen."""
        pending: List[Tuple[float, Optional[float]]] = list(
            zip(self.marketcap_edges[:-1], self.marketcap_edges[1:])
        )
        processed_buckets = 0

        while pending:
            if processed_buckets >= MAX_BUCKETS_PER_COUNTRY:
                print(
                    f"[partition] {country}: safety cap reached "
                    f"({MAX_BUCKETS_PER_COUNTRY} buckets), stopping"
                )
                break

            low, high = pending.pop(0)
            bucket_label = self._bucket_label(low, high)
            processed_buckets += 1

            query = self._build_marketcap_query(region_code, low, high)
            bucket_rows, reported_total = self._offset_paginate(
                query,
                tag=f"bucket{processed_buckets}/{country}/{bucket_label}",
                sort_asc=True,
            )
            added = self._merge_quotes(rows, seen, bucket_rows)

            saturated = reported_total >= self.saturation_threshold
            print(
                f"[partition] {country} {bucket_label}: "
                f"reported_total={reported_total}, "
                f"fetched={len(bucket_rows)}, new={added}, "
                f"cumulative_unique={len(seen)}"
                + (" [SATURATED]" if saturated else "")
            )

            if saturated and self._can_split(low, high):
                mid = self._split_midpoint(low, high)
                print(
                    f"[partition] {country} splitting {bucket_label} "
                    f"at {mid:.4g}"
                )
                # Push two sub-ranges to queue head for priority processing
                pending.insert(0, (mid, high))
                pending.insert(0, (low, mid))

    # ------------------------------------------------------------------ #
    # Core pagination
    # ------------------------------------------------------------------ #

    def _offset_paginate(
        self, query: EquityQuery, *, tag: str, sort_asc: bool,
    ) -> Tuple[List[dict], int]:
        """Execute offset pagination for a given query. Returns (quotes, reported_total)."""
        rows: List[dict] = []
        offset = 0
        reported_total = 0
        seen_page_signatures: Set[tuple] = set()

        while True:
            response = self._run_screen(
                query, offset=offset, size=PAGE_SIZE, sort_asc=sort_asc,
            )
            quotes = response.get("quotes", []) or []
            reported_total = int(response.get("total", reported_total) or 0)

            page_signature = tuple(
                item.get("symbol") for item in quotes[:25] if item.get("symbol")
            )
            if page_signature and page_signature in seen_page_signatures:
                print(f"[warn] {tag}: repeated page at offset {offset}, stopping")
                break
            if page_signature:
                seen_page_signatures.add(page_signature)

            if not quotes:
                break

            rows.extend(quotes)
            offset += len(quotes)

            if reported_total and offset >= reported_total:
                break
            # Hard safeguard: even with abnormal totals, prevent pagination from far exceeding 10k
            if offset >= self.saturation_threshold + PAGE_SIZE:
                break

            time.sleep(PAUSE_SECONDS)

        return rows, reported_total

    @staticmethod
    def _run_screen(
        query: EquityQuery,
        offset: int,
        size: int = PAGE_SIZE,
        sort_asc: bool = True,
    ) -> dict:
        """Run Yahoo Finance screener query (internal use, with exponential backoff retries)."""
        for attempt in range(1, MAX_RETRIES + 1):
            try:
                return yf.screen(
                    query,
                    offset=offset,
                    size=size,
                    sortField="ticker",
                    sortAsc=sort_asc,
                )
            except Exception as exc:
                if attempt == MAX_RETRIES:
                    raise RuntimeError(
                        f"Failed screener query at offset={offset}"
                    ) from exc

                sleep_for = min(2 ** (attempt - 1), 8)
                print(
                    f"[retry] offset={offset} attempt={attempt}/{MAX_RETRIES} "
                    f"error={exc}"
                )
                time.sleep(sleep_for)

        raise RuntimeError("Unexpected retry exit")

    # ------------------------------------------------------------------ #
    # Query / math helpers (pure functions for unit testing)
    # ------------------------------------------------------------------ #

    @staticmethod
    def _build_marketcap_query(
        region_code: str, low: float, high: Optional[float],
    ) -> EquityQuery:
        """Build `region=xx AND marketcap in [low, high]` query."""
        region_clause = EquityQuery("eq", ["region", region_code])

        if high is None:
            cap_clause = EquityQuery("gte", ["intradaymarketcap", float(low)])
        else:
            # btwn is a closed interval; overlap at adjacent bucket edges is deduplicated via seen_symbols across buckets
            cap_clause = EquityQuery(
                "btwn", ["intradaymarketcap", float(low), float(high)],
            )

        return EquityQuery("and", [region_clause, cap_clause])

    @staticmethod
    def _can_split(low: float, high: Optional[float]) -> bool:
        """Check whether current bucket can be split further."""
        if high is None:
            # Open-ended intervals are always splittable (bounded by MAX_BUCKETS_PER_COUNTRY and reported_total safeguards)
            return True
        return (float(high) - float(low)) >= MIN_BUCKET_WIDTH

    @staticmethod
    def _split_midpoint(low: float, high: Optional[float]) -> float:
        """Take midpoint in log space to match market-cap's log distribution."""
        if high is None:
            # Open interval: exponential expansion
            return float(low) * 10 if low > 0 else 1e9
        if low <= 0:
            # Use 1 instead of log(0) to avoid singularity
            return math.sqrt(1.0 * float(high))
        return math.sqrt(float(low) * float(high))

    @staticmethod
    def _bucket_label(low: float, high: Optional[float]) -> str:
        def _fmt(x):
            if x is None:
                return "+inf"
            if x == 0:
                return "0"
            return f"{x:.3g}"
        return f"[{_fmt(low)}, {_fmt(high)})"

    # ------------------------------------------------------------------ #
    # DataFrame assembly
    # ------------------------------------------------------------------ #

    @staticmethod
    def _merge_quotes(
        rows: List[dict], seen: Set[str], quotes: List[dict],
    ) -> int:
        """Append unseen symbols to rows/seen and return number of additions."""
        added = 0
        for item in quotes:
            symbol = item.get("symbol")
            if not symbol or symbol in seen:
                continue
            seen.add(symbol)
            rows.append(item)
            added += 1
        return added

    @staticmethod
    def _extract_market_cap(item: dict) -> Optional[float]:
        """Extract Yahoo screener market-cap value across observed key variants."""
        for key in ("intradayMarketCap", "intradaymarketcap", "marketCap", "marketcap"):
            value = item.get(key)
            if value is None:
                continue
            try:
                return float(value)
            except (TypeError, ValueError):
                continue
        return None

    @staticmethod
    def _finalize(
        rows: List[dict], country: str, region_code: str,
    ) -> pd.DataFrame:
        """Convert collected quotes into final normalized DataFrame."""
        if not rows:
            return pd.DataFrame()

        records = []
        for item in rows:
            symbol = item.get("symbol")
            if not symbol:
                continue
            records.append({
                "country": country,
                "region_code": region_code,
                "symbol": symbol,
                "short_name": item.get("shortName") or item.get("shortname"),
                "long_name": item.get("longName") or item.get("longname"),
                "exchange": item.get("exchange"),
                "quote_type": item.get("quoteType") or item.get("typeDisp"),
                "currency": item.get("currency"),
                "market": item.get("market"),
                "market_cap": DataSourceConnector._extract_market_cap(item),
            })

        df = pd.DataFrame(records)
        if not df.empty:
            df["market_cap"] = pd.to_numeric(df["market_cap"], errors="coerce")
            df = (
                df.drop_duplicates(subset=["symbol"])
                .sort_values(["market_cap", "symbol"], ascending=[False, True], na_position="last")
                .reset_index(drop=True)
            )
        return df
