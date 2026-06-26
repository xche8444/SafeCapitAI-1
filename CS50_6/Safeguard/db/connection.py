import os
import threading
import psycopg2
from psycopg2 import pool as pg_pool
from dotenv import load_dotenv

# .env lives at Safeguard/.env — resolve relative to this file (db/connection.py)
_ENV_PATH = os.path.join(os.path.dirname(__file__), "..", ".env")
load_dotenv(_ENV_PATH)

DATABASE_URL = os.getenv("DATABASE_URL")

# ── Connection pool (lazy initialization, thread-safe) ───────────────────────────────
_pool: pg_pool.ThreadedConnectionPool | None = None
_pool_lock = threading.Lock()


def _get_pool() -> pg_pool.ThreadedConnectionPool:
    global _pool
    if _pool is None or _pool.closed:
        with _pool_lock:
            if _pool is None or _pool.closed:
                _pool = pg_pool.ThreadedConnectionPool(
                    minconn=2,
                    maxconn=8,
                    dsn=DATABASE_URL,
                )
    return _pool


class _PooledConnection:
    """
    Thin wrapper around a pooled connection:
    - Forwards all attribute/method access to the underlying psycopg2 connection
    - close() returns the connection to the pool instead of actually disconnecting
    - Automatically rolls back before returning, so the next caller gets a clean state
    """

    def __init__(self, raw: psycopg2.extensions.connection):
        self._raw = raw

    def __getattr__(self, name: str):
        return getattr(self._raw, name)

    def close(self) -> None:
        raw = self._raw
        try:
            if not raw.closed:
                try:
                    raw.rollback()   # Clean up any uncommitted transactions
                except Exception:
                    pass
            _get_pool().putconn(raw)
        except Exception:
            # If returning to pool fails, close directly to avoid connection leaks
            try:
                raw.close()
            except Exception:
                pass

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


def _is_alive(raw) -> bool:
    """Ping the physical connection with SELECT 1 to detect silently-dropped SSL links."""
    try:
        cur = raw.cursor()
        cur.execute("SELECT 1")
        cur.close()
        raw.rollback()
        return True
    except Exception:
        try:
            raw.rollback()
        except Exception:
            pass
        return False


def get_connection() -> _PooledConnection:
    """
    Acquire a connection from the pool.
    Calling conn.close() returns the connection to the pool (no actual disconnect).
    Also supports the 'with get_connection() as conn:' context manager pattern.
    """
    pool = _get_pool()
    try:
        for _ in range(pool.maxconn + 1):
            raw = pool.getconn()
            # Neon serverless may silently close idle connections:
            # raw.closed only detects client-side explicit closes, not server-side SSL disconnects.
            # Use SELECT 1 ping to confirm the physical link is alive; dead connections are discarded.
            if raw.closed or not _is_alive(raw):
                try:
                    pool.putconn(raw, close=True)
                except Exception:
                    pass
                continue
            return _PooledConnection(raw)
        # All connections in the pool are dead; rebuild the pool
        with _pool_lock:
            global _pool
            try:
                _pool.closeall()
            except Exception:
                pass
            _pool = None
        return _PooledConnection(_get_pool().getconn())
    except pg_pool.PoolError:
        # Pool exhausted: fall back to a direct connection to keep the service running
        return psycopg2.connect(DATABASE_URL)


def test_connection() -> None:
    """Verify the database connection and print version information."""
    with get_connection() as conn:
        cur = conn.cursor()
        try:
            cur.execute("SELECT version();")
            print(f"Connected successfully.\n{cur.fetchone()[0]}")
        finally:
            cur.close()


if __name__ == "__main__":
    test_connection()
