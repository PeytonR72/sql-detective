"""SQL execution against DuckDB."""

from __future__ import annotations

from typing import Any

import duckdb


def run_query(
    conn: duckdb.DuckDBPyConnection,
    sql: str,
    limit: int = 1000,
) -> list[tuple[Any, ...]]:
    """Execute *sql* and return up to *limit* rows.

    Args:
        conn: Active DuckDB connection.
        sql: SQL query to execute.
        limit: Maximum rows to return (safety cap).

    Returns:
        List of row tuples.

    Raises:
        duckdb.Error: On SQL execution failure.
    """
    return conn.execute(sql).fetchmany(limit)


def get_column_names(conn: duckdb.DuckDBPyConnection, sql: str) -> list[str]:
    """Return the column names for the result set of *sql*."""
    cursor = conn.execute(sql)
    return [desc[0] for desc in cursor.description]
