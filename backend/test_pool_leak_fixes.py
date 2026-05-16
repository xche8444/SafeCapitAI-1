"""
Regression tests for connection-pool leak fixes.

Run from backend/:
    python test_pool_leak_fixes.py
"""

import importlib
import sys
import types
from pathlib import Path
from unittest.mock import MagicMock, patch


PASS_COUNT = 0
FAIL_COUNT = 0


def run(label, fn):
    global PASS_COUNT, FAIL_COUNT
    try:
        fn()
        print(f"  OK  {label}")
        PASS_COUNT += 1
    except AssertionError as exc:
        print(f"  ERR {label}\n      {exc}")
        FAIL_COUNT += 1
    except Exception as exc:
        print(f"  ERR {label}\n      {type(exc).__name__}: {exc}")
        FAIL_COUNT += 1


class FakeCursor:
    def __init__(self, *, execute_error=None):
        self.execute_error = execute_error
        self.closed = False
        self.executemany_calls = []

    def execute(self, *args, **kwargs):
        if self.execute_error:
            raise self.execute_error

    def executemany(self, sql, rows):
        self.executemany_calls.append((sql, rows))

    def fetchall(self):
        return []

    def close(self):
        self.closed = True

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()
        return False


def make_conn(cursor):
    conn = MagicMock()
    conn.cursor.return_value = cursor
    return conn


def test_government_safe_query_releases_on_execute_error():
    fake_db_pool = types.ModuleType("database.db_pool")
    cursor = FakeCursor(execute_error=RuntimeError("missing table"))
    conn = make_conn(cursor)
    fake_db_pool.get_conn = MagicMock(return_value=conn)
    fake_db_pool.release_conn = MagicMock()

    old_db_pool = sys.modules.get("database.db_pool")
    sys.modules["database.db_pool"] = fake_db_pool
    sys.modules.pop("application.clients.government_client", None)
    try:
        module = importlib.import_module("application.clients.government_client")
        result = module.GovernmentClient()._safe_query("select broken")
    finally:
        if old_db_pool is not None:
            sys.modules["database.db_pool"] = old_db_pool
        else:
            sys.modules.pop("database.db_pool", None)
        sys.modules.pop("application.clients.government_client", None)

    assert result == [], "government fallback should still return an empty list"
    assert cursor.closed, "cursor was not closed after query failure"
    fake_db_pool.release_conn.assert_called_once_with(conn)


def test_social_ingestion_returns_connection_to_pool():
    from database.scripts import data_ingestion

    cursor = FakeCursor()
    conn = make_conn(cursor)
    rows = [
        {
            "platform_id": "post-1",
            "posted_at": "2026-05-02T00:00:00Z",
            "title": "title",
            "content": "body",
            "author": "author",
            "url": "https://example.com/1",
            "comments": [],
        }
    ]

    with patch.object(data_ingestion, "_get_conn", return_value=conn), patch.object(
        data_ingestion, "release_conn"
    ) as release_conn:
        result = data_ingestion.social_ingestion(1, "job-1", rows)

    assert result["success"] is True
    assert cursor.closed, "cursor was not closed"
    conn.commit.assert_called_once()
    release_conn.assert_called_once_with(conn)


def test_social_ingestion_no_psycopg_connection_context_manager():
    src = (Path(__file__).parent / "database" / "scripts" / "data_ingestion.py").read_text(encoding="utf-8")
    assert "with _get_conn() as conn" not in src, "pooled psycopg2 connections must be released explicitly"


if __name__ == "__main__":
    print("\nRunning pool leak regression tests...\n")
    run("government query errors release pooled connections", test_government_safe_query_releases_on_execute_error)
    run("social ingestion releases pooled connections", test_social_ingestion_returns_connection_to_pool)
    run("social ingestion avoids psycopg2 connection context leak", test_social_ingestion_no_psycopg_connection_context_manager)
    print(f"\n{PASS_COUNT} passed, {FAIL_COUNT} failed\n")
    if FAIL_COUNT:
        sys.exit(1)
