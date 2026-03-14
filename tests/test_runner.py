"""Tests for sql_detective.runner."""

from __future__ import annotations

import duckdb
import pytest

from sql_detective.runner import get_column_names, run_query


def test_run_query_returns_all_rows(empty_conn):
    rows = run_query(empty_conn, "SELECT * FROM t")
    assert len(rows) == 3


def test_run_query_respects_limit(empty_conn):
    rows = run_query(empty_conn, "SELECT * FROM t", limit=2)
    assert len(rows) == 2


def test_run_query_aggregation(empty_conn):
    rows = run_query(empty_conn, "SELECT COUNT(*) AS n FROM t")
    assert rows[0][0] == 3


def test_get_column_names(empty_conn):
    cols = get_column_names(empty_conn, "SELECT id, val FROM t")
    assert cols == ["id", "val"]


def test_run_query_raises_on_bad_sql(empty_conn):
    with pytest.raises(duckdb.Error):
        run_query(empty_conn, "SELECT * FROM nonexistent_xyz_table")


def test_run_query_empty_result(empty_conn):
    rows = run_query(empty_conn, "SELECT * FROM t WHERE id = 999")
    assert rows == []
