from __future__ import annotations

import argparse
import csv
import os
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, Optional

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from database.db_pool import get_cursor, init_pool, close_pool  # noqa: E402


_ALLOWED_INTERVALS = {"1h", "1d", "1wk"}


def _clean(value: Any) -> Optional[str]:
    if value is None:
        return None
    text = str(value).strip()
    if not text or text.lower() in {"nan", "none", "null"}:
        return None
    return text


def _to_int(value: Any) -> Optional[int]:
    text = _clean(value)
    if text is None:
        return None
    try:
        return int(float(text))
    except ValueError:
        return None


def _to_float(value: Any) -> Optional[float]:
    text = _clean(value)
    if text is None:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _iter_rows(csv_path: Path, *, ticker: Optional[str], interval: str) -> Iterable[Dict[str, Any]]:
    ticker_filter = ticker.upper() if ticker else None

    with csv_path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            row_ticker = (_clean(row.get("ticker")) or "").upper()
            if not row_ticker:
                continue
            if ticker_filter and row_ticker != ticker_filter:
                continue

            yield {
                "ticker": row_ticker,
                "pattern_name": _clean(row.get("pattern_name")),
                "pattern_family": _clean(row.get("pattern_family")),
                "direction": _clean(row.get("direction")),
                "pattern_start_time": _clean(row.get("pattern_start_time")),
                "pattern_end_time": _clean(row.get("pattern_end_time")),
                "duration_bars": _to_int(row.get("duration_bars")),
                "duration_hours": _to_float(row.get("duration_hours")),
                "reference_time": _clean(row.get("reference_time")),
                "trend_before": _clean(row.get("trend_before")),
                "trend_after": _clean(row.get("trend_after")),
                "context_label": _clean(row.get("context_label")),
                "quality_note": _clean(row.get("quality_note")),
                "score": _to_float(row.get("score")),
                "time_interval": interval,
            }


def import_chart_patterns_csv(
    csv_path: Path,
    *,
    ticker: Optional[str] = None,
    interval: str = "1h",
    dry_run: bool = False,
) -> Dict[str, int]:
    if interval not in _ALLOWED_INTERVALS:
        raise ValueError(f"interval must be one of {sorted(_ALLOWED_INTERVALS)}")
    if not csv_path.exists():
        raise FileNotFoundError(csv_path)

    rows = list(_iter_rows(csv_path, ticker=ticker, interval=interval))
    if dry_run:
        return {"total": len(rows), "inserted": 0}

    inserted = 0
    with get_cursor() as cur:
        for row in rows:
            cur.execute(
                """
                INSERT INTO detected_patterns (
                    ticker,
                    pattern_name,
                    pattern_family,
                    direction,
                    pattern_start_time,
                    pattern_end_time,
                    duration_bars,
                    duration_hours,
                    reference_time,
                    trend_before,
                    trend_after,
                    context_label,
                    quality_note,
                    score,
                    time_interval
                )
                VALUES (
                    %(ticker)s,
                    %(pattern_name)s,
                    %(pattern_family)s,
                    %(direction)s,
                    %(pattern_start_time)s,
                    %(pattern_end_time)s,
                    %(duration_bars)s,
                    %(duration_hours)s,
                    %(reference_time)s,
                    %(trend_before)s,
                    %(trend_after)s,
                    %(context_label)s,
                    %(quality_note)s,
                    %(score)s,
                    %(time_interval)s
                )
                ON CONFLICT (
                    ticker,
                    pattern_name,
                    pattern_start_time,
                    pattern_end_time,
                    reference_time,
                    time_interval
                )
                DO NOTHING
                """,
                row,
            )
            inserted += cur.rowcount or 0

    return {"total": len(rows), "inserted": inserted}


def main() -> None:
    parser = argparse.ArgumentParser(description="Import chart pattern CSV rows into detected_patterns.")
    parser.add_argument("--csv", required=True, help="Path to detected_patterns.csv")
    parser.add_argument("--ticker", default=None, help="Optional ticker filter, e.g. AAPL")
    parser.add_argument("--interval", default="1h", choices=sorted(_ALLOWED_INTERVALS))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    init_pool()
    try:
        result = import_chart_patterns_csv(
            Path(args.csv),
            ticker=args.ticker,
            interval=args.interval,
            dry_run=args.dry_run,
        )
    finally:
        close_pool()

    print(result)


if __name__ == "__main__":
    main()
