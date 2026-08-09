"""
backend/detection_tasks.py — Asynchronous detection task queue
"""
import glob
import os
import threading
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import pandas as pd
from psycopg2.extras import Json

from pipeline.fetcher import fetch_ohlcv
from pipeline.observability import log_event, new_run_id
from pipeline.runner import run_all_patterns
from pipeline.scorer import score_and_filter
from pipeline.aggregator import aggregate_results
from pipeline.v2.production_signal import compute_v2_aggregation
from pipeline.boost_runner import boost_all
from pipeline.context_builder import build_context_for_ticker
from pipeline.visualization import plot_pattern, DEFAULT_OUT_ROOT, FAMILY_SUBDIR
from db.writer import upsert_market_data
from db.connection import get_connection
from service import save_patterns_batch, get_cached_detection_result

_executor = ThreadPoolExecutor(max_workers=2)
_job_lock = threading.Lock()
_jobs = {}

try:
    from redis import Redis
    from rq import Queue, Retry, Worker
except Exception:  # optional dependency in local dev
    Redis = None
    Queue = None
    Retry = None
    Worker = None

_redis_client = None


def _get_redis_client():
    global _redis_client
    if _redis_client is None and Redis is not None:
        redis_url = os.getenv("REDIS_URL", "").strip()
        if redis_url:
            _redis_client = Redis.from_url(redis_url)
    return _redis_client


class QueueUnavailableError(RuntimeError):
    """Raised when distributed queue is required but unavailable."""


def cleanup_old_charts(max_age_days: int = 30) -> int:
    """Delete chart PNGs older than ``max_age_days`` (by mtime) across family subdirs.

    Charts are created only on user-triggered detection (and the offline
    `python -m pipeline.visualization` CLI); the periodic scheduler does NOT
    generate them. They are never otherwise removed, so the folder grows over
    time. This applies a simple time-based retention and is run daily by the
    scheduler. Returns the number of files removed.
    """
    import time
    cutoff = time.time() - max_age_days * 86400
    removed = 0
    for subdir in set(FAMILY_SUBDIR.values()):
        for png in glob.glob(os.path.join(DEFAULT_OUT_ROOT, subdir, "*.png")):
            try:
                if os.path.getmtime(png) < cutoff:
                    os.remove(png)
                    removed += 1
            except OSError:
                pass
    return removed


def _generate_charts(ticker: str, results: list[dict], ohlcv_df: pd.DataFrame) -> int:
    """
    For each scored pattern, call plot_pattern() to generate a K-line chart PNG.
    Returns the number of charts successfully generated.
    """
    if not results:
        return 0

    market_df = ohlcv_df.rename(columns={
        "timestamp": "time",
        "Open": "open", "High": "high", "Low": "low", "Close": "close",
    }).copy()
    market_df["ticker"] = ticker
    market_df = market_df[["ticker", "time", "open", "high", "low", "close"]].copy()

    count = 0
    for rec in results:
        family = rec.get("pattern_family", "candlestick")
        subdir = FAMILY_SUBDIR.get(family, family)
        out_dir = os.path.join(DEFAULT_OUT_ROOT, subdir)
        try:
            path = plot_pattern(pd.Series(rec), market_df, out_dir)
            if path:
                count += 1
        except Exception as e:
            print(f"[viz] chart generation failed for {rec.get('pattern_name')}: {e}")
    return count


def _now_iso():
    return datetime.utcnow().replace(microsecond=0).isoformat() + "Z"


def _create_job_record(job_id: str, symbol: str, interval: str, request_key: str | None):
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            """
            INSERT INTO public.analysis_jobs (job_id, symbol, "interval", status, request_key)
            VALUES (%s, %s, %s, 'pending', %s)
            """,
            (job_id, symbol, interval, request_key),
        )
        conn.commit()
    finally:
        cur.close()
        conn.close()


def _update_job_record(job_id: str, *, status: str, result=None, error: str | None = None):
    conn = get_connection()
    cur = conn.cursor()
    try:
        if status == "running":
            cur.execute(
                """
                UPDATE public.analysis_jobs
                SET status = 'running', started_at = NOW()
                WHERE job_id = %s
                """,
                (job_id,),
            )
        elif status == "done":
            cur.execute(
                """
                UPDATE public.analysis_jobs
                SET status = 'done',
                    finished_at = NOW(),
                    error_message = NULL,
                    result_json = %s::jsonb
                WHERE job_id = %s
                """,
                (Json(result if result is not None else {}), job_id),
            )
        elif status == "failed":
            cur.execute(
                """
                UPDATE public.analysis_jobs
                SET status = 'failed',
                    finished_at = NOW(),
                    error_message = %s
                WHERE job_id = %s
                """,
                (error, job_id),
            )
        conn.commit()
    finally:
        cur.close()
        conn.close()


def _fetch_job_record(job_id: str) -> dict | None:
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            """
            SELECT job_id, symbol, "interval", status, error_message, result_json,
                   created_at, started_at, finished_at
            FROM public.analysis_jobs
            WHERE job_id = %s
            """,
            (job_id,),
        )
        row = cur.fetchone()
    finally:
        cur.close()
        conn.close()

    if row is None:
        return None

    result_json = row[5] if isinstance(row[5], dict) else None
    payload = {
        "job_id": row[0],
        "symbol": row[1],
        "interval": row[2],
        "status": row[3],
        "created_at": row[6].isoformat() if row[6] else None,
        "started_at": row[7].isoformat() if row[7] else None,
        "finished_at": row[8].isoformat() if row[8] else None,
        "error": row[4],
        "result": result_json,
    }
    return payload


def _find_job_id_by_request_key(request_key: str | None) -> str | None:
    if not request_key:
        return None
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            """
            SELECT job_id
            FROM public.analysis_jobs
            WHERE request_key = %s
            ORDER BY created_at DESC
            LIMIT 1
            """,
            (request_key,),
        )
        row = cur.fetchone()
        return row[0] if row else None
    finally:
        cur.close()
        conn.close()

def find_active_detection_job(symbol: str, interval: str) -> str | None:
    conn = get_connection()
    cur = conn.cursor()

    try:
        cur.execute(
            """
            SELECT job_id, status, started_at
            FROM public.analysis_jobs
            WHERE symbol = %s
              AND "interval" = %s
            ORDER BY created_at DESC
            LIMIT 1
            """,
            (symbol, interval),
        )

        row = cur.fetchone()

        if not row:
            return None

        job_id, status, started_at = row

        if status == "running":
            return job_id

        if status == "pending" and started_at is not None:
            return job_id

        return None

    finally:
        cur.close()
        conn.close()

def _enqueue_with_rq(
    job_id: str,
    symbol: str,
    interval: str,
    billing_reservation: dict | None,
) -> bool:
    client = _get_redis_client()
    if Redis is None or Queue is None or client is None:
        return False

    try:
        queue_name = os.getenv("DETECTION_QUEUE", "detection")
        q = Queue(name=queue_name, connection=client, default_timeout=60 * 10)

        # B+ guard: only hand off to the distributed queue when a worker is
        # actually online. Redis.from_url() is lazy, so REDIS_URL being set does
        # NOT mean a consumer exists. Without this, enqueue "succeeds" but the
        # job sits in Redis forever and the DB row stays 'pending'. When no
        # worker is up we return False so the caller falls back to the
        # in-process ThreadPool and the job still runs.
        if Worker is None or Worker.count(connection=client, queue=q) == 0:
            print("[detection] no live RQ worker; falling back to in-process executor")
            return False

        retry_max = max(0, int(os.getenv("DETECTION_RETRY_MAX", "2")))
        retry_interval_sec = max(1, int(os.getenv("DETECTION_RETRY_INTERVAL_SEC", "10")))
        retry_policy = None
        if Retry is not None and retry_max > 0:
            retry_policy = Retry(max=retry_max, interval=retry_interval_sec)
        q.enqueue(
            process_detection_job,
            job_id,
            symbol,
            interval,
            billing_reservation,
            retry=retry_policy,
        )
        return True
    except Exception as exc:
        # Redis configured but unreachable, or any RQ error → fall back to
        # ThreadPool rather than failing the request.
        print(f"[detection] RQ enqueue failed ({exc}); falling back to in-process executor")
        return False


def _update_job(job_id, **fields):
    with _job_lock:
        job = _jobs.get(job_id)
        if job is None:
            return
        job.update(fields)


def get_job_status(job_id):
    db_job = _fetch_job_record(job_id)
    if db_job is not None:
        return db_job

    with _job_lock:
        job = _jobs.get(job_id)
        if job is None:
            return None
        return dict(job)


def enqueue_detection_job(symbol: str, billing_reservation: dict | None = None, interval: str = "1h"):
    require_distributed_queue = (
        os.getenv("REQUIRE_DISTRIBUTED_QUEUE", "false").strip().lower() in ("1", "true", "yes")
    )

    request_key = None
    if billing_reservation:
        request_key = billing_reservation.get("request_key")

    existing_job_id = _find_job_id_by_request_key(request_key)
    if existing_job_id:
        return existing_job_id

    job_id = uuid.uuid4().hex
    job = {
        "job_id": job_id,
        "symbol": symbol,
        "interval": interval,
        "status": "pending",
        "created_at": _now_iso(),
        "started_at": None,
        "finished_at": None,
        "error": None,
        "result": None,
        "billing_reservation": billing_reservation,
    }
    with _job_lock:
        _jobs[job_id] = job
    _create_job_record(job_id, symbol, interval, request_key)
    # Prefer distributed queue; fallback to in-process executor if queue is unavailable.
    enqueued = _enqueue_with_rq(job_id, symbol, interval, billing_reservation)
    if not enqueued:
        if require_distributed_queue:
            raise QueueUnavailableError(
                "Distributed queue is required but REDIS/RQ is unavailable."
            )
        _executor.submit(_run_detection_job, job_id, symbol, interval, billing_reservation)
    return job_id


def _record_live_usage(job_id: str, symbol: str, billing_reservation: dict | None, status: str):
    if not billing_reservation:
        return
    try:
        from billing.service import record_usage

        record_usage(
            user_id=billing_reservation["user_id"],
            module=billing_reservation["module"],
            ticker=symbol,
            source="live",
            analysis_level=billing_reservation.get("analysis_level", "basic"),
            credits_charged=int(billing_reservation.get("credits_charged") or 0),
            used_free_allowance=bool(billing_reservation.get("used_free_allowance")),
            request_key=billing_reservation.get("request_key"),
            job_id=job_id,
            status=status,
        )
    except Exception as e:
        print(f"[billing] usage record failed for {job_id}: {e}")


def _refund_live_usage(billing_reservation: dict | None):
    if not billing_reservation:
        return
    try:
        from billing.service import refund_reservation

        refund_reservation(billing_reservation, reason="analysis_job_failed")
    except Exception as e:
        print(f"[billing] refund failed: {e}")


def _run_detection_job(
    job_id: str,
    symbol: str,
    interval: str = "1h",
    billing_reservation: dict | None = None,
    rethrow_on_failure: bool = False,
):
    run_id = new_run_id("async")
    if job_id in _jobs:
        _update_job(job_id, status="running", started_at=_now_iso(), run_id=run_id)
    _update_job_record(job_id, status="running")
    log_event(
        event="async_detection_started",
        run_id=run_id,
        ticker=symbol,
        interval=interval,
        job_id=job_id,
    )

    try:
        period = {
            "30m": "60d",
            "1h": "60d",
            "4h": "730d",
            "1d": "2y",
            "1wk": "10y",
        }.get(interval, "60d")
        df = fetch_ohlcv(symbol, period=period, interval=interval, run_id=run_id)
        if df.empty:
            if job_id in _jobs:
                _update_job(
                    job_id,
                    status="done",
                    finished_at=_now_iso(),
                    result={
                        "patterns": [],
                        "final": "no_data",
                        "score": 0,
                        "details": [],
                        "interpretation": f"{symbol}: no market data returned.",
                    },
                )
            _update_job_record(
                job_id,
                status="done",
                result={
                    "patterns": [],
                    "final": "no_data",
                    "score": 0,
                    "details": [],
                    "interpretation": f"{symbol}: no market data returned.",
                },
            )
            log_event(event="async_detection_no_data", run_id=run_id, ticker=symbol)
            return

        upsert_market_data(symbol, df, interval=interval)

        raw_results = run_all_patterns(symbol, df)
        results = score_and_filter(raw_results, df, interval=interval)
        results = boost_all(results, df, interval=interval)
        for r in results:
            r.setdefault("time_interval", interval)
        legacy_v1_aggregation = aggregate_results(results)
        aggregation = compute_v2_aggregation(symbol, df, interval=interval)
        saved = save_patterns_batch(results)
        build_context_for_ticker(symbol, ohlcv_df=df, interval=interval)

        charts_generated = 0
        try:
            charts_generated = _generate_charts(symbol, results, df)
        except Exception as e:
            print(f"[viz] chart generation error (non-fatal): {e}")

        cached_result = get_cached_detection_result(symbol) or {}
        result_payload = {
            **cached_result,
            "patterns": cached_result.get("patterns") or [
                {"pattern": r["pattern_name"], "signal": r["direction"], "family": r["pattern_family"]}
                for r in results
            ],
            "signal_engine": aggregation["signal_engine"],
            "final": aggregation["final"],
            "score": aggregation["score"],
            "details": aggregation["details"],
            "interpretation": aggregation["interpretation"],
            "v2_analytical": aggregation["v2_analytical"],
            "v2_actionable": aggregation["v2_actionable"],
            "legacy_v1": legacy_v1_aggregation,
        }
        if job_id in _jobs:
            _update_job(
                job_id,
                status="done",
                finished_at=_now_iso(),
                result=result_payload,
            )
        _update_job_record(job_id, status="done", result=result_payload)
        _record_live_usage(job_id, symbol, billing_reservation, "completed")
        log_event(
            event="async_detection_completed",
            run_id=run_id,
            ticker=symbol,
            interval=interval,
            raw_detected=len(raw_results),
            filtered_kept=len(results),
            signal_engine="v2",
            saved=saved,
            charts_generated=charts_generated,
        )
    except Exception:
        error_text = traceback.format_exc()
        _refund_live_usage(billing_reservation)
        _record_live_usage(job_id, symbol, billing_reservation, "failed")
        if job_id in _jobs:
            _update_job(
                job_id,
                status="failed",
                finished_at=_now_iso(),
                error=error_text,
            )
        _update_job_record(job_id, status="failed", error=error_text)
        log_event(
            event="async_detection_failed",
            run_id=run_id,
            ticker=symbol,
            interval=interval,
            level="error",
            error=error_text,
        )
        if rethrow_on_failure:
            raise RuntimeError(error_text)


def process_detection_job(
    job_id: str,
    symbol: str,
    interval: str = "1h",
    billing_reservation: dict | None = None,
):
    """Worker entrypoint for distributed queue consumers (RQ)."""
    _run_detection_job(
        job_id,
        symbol,
        interval,
        billing_reservation=billing_reservation,
        rethrow_on_failure=True,
    )
