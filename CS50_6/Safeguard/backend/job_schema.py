from db.connection import get_connection

# Process-level guard: the DDL only needs to run once per process. Skipping
# repeat calls avoids a 100-500ms Neon round-trip on every startup/import.
_TABLE_READY = False


def ensure_analysis_jobs_table():
    global _TABLE_READY
    if _TABLE_READY:
        return
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS public.analysis_jobs (
                job_id        VARCHAR(64)              NOT NULL PRIMARY KEY,
                symbol        VARCHAR(16)              NOT NULL,
                interval      VARCHAR(8)               NOT NULL DEFAULT '1h',
                status        VARCHAR(16)              NOT NULL,
                request_key   VARCHAR(128),
                error_message TEXT,
                result_json   JSONB,
                created_at    TIMESTAMPTZ              NOT NULL DEFAULT NOW(),
                started_at    TIMESTAMPTZ,
                finished_at   TIMESTAMPTZ
            )
        """)
        cur.execute("""
            CREATE INDEX IF NOT EXISTS idx_analysis_jobs_status
                ON public.analysis_jobs (status)
        """)
        cur.execute("""
            CREATE INDEX IF NOT EXISTS idx_analysis_jobs_created_at
                ON public.analysis_jobs (created_at DESC)
        """)
        cur.execute("""
            CREATE INDEX IF NOT EXISTS idx_analysis_jobs_symbol_interval
                ON public.analysis_jobs (symbol, interval)
        """)
        cur.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_analysis_jobs_request_key
                ON public.analysis_jobs (request_key)
                WHERE request_key IS NOT NULL
        """)
        conn.commit()
        _TABLE_READY = True
    finally:
        cur.close()
        conn.close()


def cleanup_stale_jobs(max_age_minutes: int = 5) -> int:
    """Mark long-pending analysis_jobs as failed.

    A job left in 'pending' usually means it was enqueued to RQ but no worker
    consumed it (REDIS_URL set without a running worker). Sweep them on startup
    so they don't accumulate. Returns the number of jobs failed.
    """
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            """
            UPDATE public.analysis_jobs
            SET status = 'failed',
                error_message = 'stale pending job cleared on startup',
                finished_at = NOW()
            WHERE status = 'pending'
              AND created_at < NOW() - (%s * INTERVAL '1 minute')
            """,
            (max_age_minutes,),
        )
        affected = cur.rowcount
        conn.commit()
        return affected
    finally:
        cur.close()
        conn.close()
