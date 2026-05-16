"""
Smoke tests for L3 cache helpers.

The goal is narrow: DB-backed cache helpers must use database.db_pool.get_cursor
and must not open raw psycopg2 connections.

Run from the backend/ directory:
    python test_l3_pool.py
"""

import ast
import asyncio
import json
import os
import sys
import types
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import MagicMock


fake_psycopg2 = types.ModuleType("psycopg2")
fake_psycopg2.connect = MagicMock(side_effect=AssertionError("psycopg2.connect was called; use the pool"))
fake_psycopg2.extras = types.ModuleType("psycopg2.extras")
fake_psycopg2.extras.RealDictCursor = object
sys.modules["psycopg2"] = fake_psycopg2
sys.modules["psycopg2.extras"] = fake_psycopg2.extras


def _function_source(path: Path, names: set[str]) -> str:
    src = path.read_text(encoding="utf-8")
    tree = ast.parse(src)
    chunks = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in names:
            chunks.append(ast.get_source_segment(src, node))
    missing = names - {ast.parse(chunk).body[0].name for chunk in chunks}
    if missing:
        raise AssertionError(f"Missing function(s): {', '.join(sorted(missing))}")
    return "\n\n".join(chunks)


def _fake_cursor_context(get_cursor_calls, fetchone_return=None):
    @contextmanager
    def fake_get_cursor(cursor_factory=None):
        cur = MagicMock()
        cur.fetchone.return_value = fetchone_return
        get_cursor_calls.append(cursor_factory)
        yield cur

    return fake_get_cursor


def test_cache_service_helpers_use_pool():
    calls = []
    ns = {
        "get_cursor": _fake_cursor_context(calls, fetchone_return=({"price": 100}, "2026-05-02")),
        "json": json,
        "logger": MagicMock(),
        "Any": __import__("typing").Any,
    }
    src = _function_source(
        Path(__file__).parent / "application" / "cache" / "cache_service.py",
        {"_upsert_snapshot", "_read_snapshot"},
    )
    exec(compile(src, "<cache_service_l3>", "exec"), ns)

    ns["_upsert_snapshot"]("market_list:crypto", "crypto", {"data": 1})
    row = ns["_read_snapshot"]("market_list:crypto")

    assert len(calls) == 2, "expected both cache helpers to acquire cursors through get_cursor"
    assert row == ({"price": 100}, "2026-05-02")
    assert not fake_psycopg2.connect.called, "raw psycopg2.connect was called"


def test_main_read_l3_snapshot_uses_pool():
    calls = []
    ns = {
        "get_cursor": _fake_cursor_context(calls, fetchone_return=({"price": 100}, "2026-05-02")),
        "asyncio": asyncio,
        "Optional": __import__("typing").Optional,
    }
    src = _function_source(
        Path(__file__).parent / "application" / "main.py",
        {"_read_l3_snapshot"},
    )
    exec(compile(src, "<main_l3>", "exec"), ns)

    row = asyncio.run(ns["_read_l3_snapshot"]("market_list:crypto"))

    assert calls, "_read_l3_snapshot did not use get_cursor"
    assert row == ({"price": 100}, "2026-05-02")
    assert not fake_psycopg2.connect.called, "raw psycopg2.connect was called"


if __name__ == "__main__":
    os.environ.setdefault("DATABASE_URL", "postgresql://fake/db")
    print("\nRunning L3 cache pool tests...\n")
    try:
        test_cache_service_helpers_use_pool()
        print("  OK  cache_service L3 helpers use pooled cursors")
        test_main_read_l3_snapshot_uses_pool()
        print("  OK  main _read_l3_snapshot uses pooled cursors")
        print("\n2 passed, 0 failed\n")
    except AssertionError as exc:
        print(f"\nTest failed: {exc}\n")
        sys.exit(1)
