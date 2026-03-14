"""Shared pytest fixtures for SQL Detective tests."""

from __future__ import annotations

import sys
from pathlib import Path

import duckdb
import pytest

# Make sure the project root is on sys.path when running tests directly.
PROJECT_ROOT = Path(__file__).parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


@pytest.fixture(scope="session")
def seeded_conn() -> duckdb.DuckDBPyConnection:
    """In-memory DuckDB connection seeded with fixture data."""
    conn = duckdb.connect(":memory:")
    # Import seed after path is set up.
    sys.path.insert(0, str(PROJECT_ROOT / "fixtures"))
    from seed import seed  # type: ignore[import]

    seed(conn)
    yield conn
    conn.close()


@pytest.fixture
def empty_conn() -> duckdb.DuckDBPyConnection:
    """Minimal in-memory DuckDB connection with a tiny table for runner tests."""
    conn = duckdb.connect(":memory:")
    conn.execute("CREATE TABLE t (id INTEGER, val DOUBLE)")
    conn.execute("INSERT INTO t VALUES (1, 1.5), (2, 2.5), (3, 3.5)")
    yield conn
    conn.close()
