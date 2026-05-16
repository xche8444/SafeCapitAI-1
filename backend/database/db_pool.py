import os
import psycopg2
from psycopg2.pool import PoolError, ThreadedConnectionPool
from contextlib import contextmanager
import time
from application.helper.logging import setup_logging

logger = setup_logging()
pool = None

def init_pool():
    global pool
    if pool is None:
        database_url = os.getenv("DATABASE_URL")
        if not database_url:
            raise RuntimeError("DATABASE_URL environment variable is not set")
        
        # Adjust min connection and max connection as needed based on environment
        minconn = int(os.getenv("DB_POOL_MINCONN", "2"))
        maxconn = int(os.getenv("DB_POOL_MAXCONN", "40"))
        
        pool = ThreadedConnectionPool(minconn, maxconn, dsn=database_url)
        logger.info(f"✅ Initialized ThreadedConnectionPool (min={minconn}, max={maxconn})")

def get_pool():
    if pool is None:
        init_pool()
    return pool


def get_pool_stats():
    p = pool
    if p is None:
        return {
            "initialized": False,
            "minconn": None,
            "maxconn": None,
            "idle": 0,
            "used": 0,
        }

    idle = len(getattr(p, "_pool", []) or [])
    used = len(getattr(p, "_used", {}) or {})
    return {
        "initialized": True,
        "minconn": getattr(p, "minconn", None),
        "maxconn": getattr(p, "maxconn", None),
        "idle": idle,
        "used": used,
    }

def get_conn():
    p = get_pool()
    timeout_seconds = float(os.getenv("DB_POOL_ACQUIRE_TIMEOUT", "5"))
    retry_sleep_seconds = float(os.getenv("DB_POOL_ACQUIRE_RETRY_SLEEP", "0.05"))
    deadline = time.monotonic() + max(0.0, timeout_seconds)
    last_error = None

    while True:
        try:
            return p.getconn()
        except PoolError as exc:
            last_error = exc
            if time.monotonic() >= deadline:
                stats = get_pool_stats()
                logger.error(
                    "Database connection pool exhausted (min=%s, max=%s, idle=%s, used=%s, waited=%.2fs)",
                    stats.get("minconn"),
                    stats.get("maxconn"),
                    stats.get("idle"),
                    stats.get("used"),
                    timeout_seconds,
                )
                raise last_error
            time.sleep(max(0.01, retry_sleep_seconds))

def release_conn(conn):
    if pool and conn:
        close_conn = bool(getattr(conn, "closed", False))
        try:
            if not close_conn:
                conn.rollback()
        except Exception:
            close_conn = True
        try:
            if not close_conn:
                conn.autocommit = False
        except Exception:
            close_conn = True
        try:
            pool.putconn(conn, close=close_conn)
        except Exception:
            logger.exception("Failed to return database connection to the pool")
            try:
                conn.close()
            except Exception:
                pass


def close_pool():
    global pool
    if pool is not None:
        pool.closeall()
        pool = None

@contextmanager
def get_cursor(cursor_factory=None):
    """
    Context manager that yields a database cursor.
    Usage:
        with get_cursor() as cur:
            cur.execute(...)
            # changes are automatically committed if no exception occurs
    """
    conn = get_conn()
    try:
        # yield cursor
        cur = conn.cursor(cursor_factory=cursor_factory)
        try:
            yield cur
        finally:
            cur.close()
        # commit if no exceptions
        conn.commit()
    except Exception:
        # rollback on exception
        conn.rollback()
        raise
    finally:
        release_conn(conn)
