"""
Fetch earnings and economic calendar data from AlphaVantage and upsert it into
the local reference schema.
"""

import asyncio
import logging
from datetime import date, datetime

from dotenv import load_dotenv

from application.clients.events_calendar import AlphaVantageEventsClient  # type: ignore
from database.db_pool import get_conn, release_conn  # type: ignore

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

ECONOMIC_INDICATORS = [
    ("REAL_GDP", "quarterly", "Gross Domestic Product", "US", "high"),
    ("CPI", "monthly", "Consumer Price Index", "US", "high"),
    ("FEDERAL_FUNDS_RATE", "monthly", "Federal Funds Rate", "US", "high"),
    ("UNEMPLOYMENT", "monthly", "Unemployment Rate", "US", "medium"),
]


def _parse_date(value):
    if not value:
        return None
    return datetime.strptime(value, "%Y-%m-%d").date()


def _parse_float(value):
    if value in (None, "", "."):
        return None
    return float(value)


def _get_or_create_source_id(conn, source_name):
    with conn.cursor() as cur:
        cur.execute(
            "SELECT source_id FROM metadata.data_sources WHERE name = %s LIMIT 1",
            (source_name,),
        )
        row = cur.fetchone()
        if row:
            return row[0]

        cur.execute(
            """
            INSERT INTO metadata.data_sources (name, type)
            VALUES (%s, 'api')
            ON CONFLICT DO NOTHING
            RETURNING source_id
            """,
            (source_name,),
        )
        inserted = cur.fetchone()
        if inserted:
            conn.commit()
            return inserted[0]

        cur.execute(
            "SELECT source_id FROM metadata.data_sources WHERE name = %s LIMIT 1",
            (source_name,),
        )
        return cur.fetchone()[0]


async def ingest_earnings():
    logger.info("Starting earnings calendar ingestion")
    try:
        client = AlphaVantageEventsClient()
        result = await client.get_earnings_calendar(horizon="3month")
    except Exception as exc:
        logger.warning("Skipping earnings calendar ingestion: %s", exc)
        return

    if not result.get("success"):
        logger.warning("AlphaVantage earnings fetch failed: %s", result.get("error"))
        return

    events = result.get("events") or []
    if not events:
        logger.info("No earnings events returned")
        return

    conn = None
    inserted = skipped = 0
    try:
        conn = get_conn()
        source_id = _get_or_create_source_id(conn, "AlphaVantage")

        with conn.cursor() as cur:
            for event in events:
                symbol = event.get("symbol")
                report_date = _parse_date(event.get("report_date"))
                if not symbol or not report_date:
                    skipped += 1
                    continue

                cur.execute(
                    """
                    INSERT INTO reference.earnings_calendar
                        (symbol, company_name, report_date, fiscal_date_ending,
                         eps_estimate, currency, source_id)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (symbol, report_date, fiscal_date_ending)
                    DO UPDATE SET
                        company_name = COALESCE(EXCLUDED.company_name, reference.earnings_calendar.company_name),
                        eps_estimate = EXCLUDED.eps_estimate,
                        currency = COALESCE(EXCLUDED.currency, reference.earnings_calendar.currency),
                        source_id = EXCLUDED.source_id,
                        last_updated_at = NOW()
                    """,
                    (
                        symbol.upper(),
                        event.get("name"),
                        report_date,
                        _parse_date(event.get("fiscal_date_ending")),
                        _parse_float(event.get("estimate")),
                        event.get("currency") or "USD",
                        source_id,
                    ),
                )
                inserted += 1

        conn.commit()
        logger.info("Earnings calendar upsert complete: %d rows, %d skipped", inserted, skipped)
    except Exception as exc:
        if conn:
            conn.rollback()
        logger.error("Earnings calendar ingestion failed: %s", exc)
    finally:
        if conn:
            release_conn(conn)


async def ingest_economic_events():
    logger.info("Starting economic calendar ingestion")
    try:
        client = AlphaVantageEventsClient()
    except Exception as exc:
        logger.warning("Skipping economic calendar ingestion: %s", exc)
        return

    conn = None
    inserted = skipped = 0
    try:
        conn = get_conn()
        source_id = _get_or_create_source_id(conn, "AlphaVantage")

        for function_name, interval, title, country, importance in ECONOMIC_INDICATORS:
            result = await client.get_economic_indicators(function=function_name, interval=interval)
            if not result.get("success"):
                logger.warning("Failed to fetch %s: %s", function_name, result.get("error"))
                continue

            points = (result.get("data") or {}).get("data") or []
            latest = points[0] if points else None
            if not latest:
                continue

            event_date = _parse_date(latest.get("date"))
            if not event_date or event_date > date.today():
                skipped += 1
                continue

            event_id = f"{function_name}-{country}-{event_date.isoformat()}"
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO reference.economic_events
                        (event_id, title, country, currency, category, event_date,
                         importance, actual_value, is_high_impact, source_id)
                    VALUES (%s, %s, %s, 'USD', %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (event_id)
                    DO UPDATE SET
                        actual_value = EXCLUDED.actual_value,
                        importance = EXCLUDED.importance,
                        source_id = EXCLUDED.source_id,
                        last_updated_at = NOW()
                    """,
                    (
                        event_id,
                        title,
                        country,
                        function_name,
                        datetime.combine(event_date, datetime.min.time()),
                        importance,
                        _parse_float(latest.get("value")),
                        importance == "high",
                        source_id,
                    ),
                )
                inserted += 1

        conn.commit()
        logger.info("Economic calendar upsert complete: %d rows, %d skipped", inserted, skipped)
    except Exception as exc:
        if conn:
            conn.rollback()
        logger.error("Economic calendar ingestion failed: %s", exc)
    finally:
        if conn:
            release_conn(conn)


async def main():
    await ingest_earnings()
    await ingest_economic_events()


if __name__ == "__main__":
    asyncio.run(main())
