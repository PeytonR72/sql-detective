"""Tests for sql_detective.schema."""

from __future__ import annotations

import duckdb
import pytest

from sql_detective.schema import format_schema, get_schema


@pytest.fixture
def schema_conn():
    conn = duckdb.connect(":memory:")
    conn.execute("CREATE TABLE customers (id INTEGER, name VARCHAR, country VARCHAR)")
    conn.execute("CREATE TABLE orders (order_id INTEGER, amount DOUBLE, order_date DATE)")
    yield conn
    conn.close()


def test_get_schema_returns_expected_tables(schema_conn):
    sch = get_schema(schema_conn)
    assert "customers" in sch
    assert "orders" in sch


def test_get_schema_column_names(schema_conn):
    sch = get_schema(schema_conn)
    col_names = [c["name"] for c in sch["customers"]]
    assert "id" in col_names
    assert "name" in col_names
    assert "country" in col_names


def test_get_schema_column_types(schema_conn):
    sch = get_schema(schema_conn)
    type_map = {c["name"]: c["type"] for c in sch["orders"]}
    assert "INTEGER" in type_map["order_id"]
    assert "DOUBLE" in type_map["amount"]


def test_format_schema_contains_table_names(schema_conn):
    sch = get_schema(schema_conn)
    fmt = format_schema(sch)
    assert "customers" in fmt
    assert "orders" in fmt


def test_format_schema_contains_column_names(schema_conn):
    sch = get_schema(schema_conn)
    fmt = format_schema(sch)
    assert "id" in fmt
    assert "amount" in fmt


def test_seeded_schema_has_all_tables(seeded_conn):
    sch = get_schema(seeded_conn)
    for tbl in ("customers", "orders", "products", "order_items", "events"):
        assert tbl in sch


def test_seeded_schema_row_counts(seeded_conn):
    """Sanity-check that the fixture data was actually inserted."""
    (n_cust,) = seeded_conn.execute("SELECT COUNT(*) FROM customers").fetchone()
    (n_ord,) = seeded_conn.execute("SELECT COUNT(*) FROM orders").fetchone()
    assert n_cust == 150
    assert n_ord == 600
