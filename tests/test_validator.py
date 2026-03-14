"""Tests for sql_detective.validator — one test per validation rule."""

from __future__ import annotations

import pytest

from sql_detective.validator import Severity, validate

# Minimal schema fixture used by ERR_UNKNOWN_COLUMN tests.
_SCHEMA = {
    "orders": [
        {"name": "order_id", "type": "INTEGER", "nullable": False},
        {"name": "customer_id", "type": "INTEGER", "nullable": False},
        {"name": "order_date", "type": "DATE", "nullable": False},
        {"name": "total_amount", "type": "DECIMAL", "nullable": False},
        {"name": "status", "type": "VARCHAR", "nullable": False},
    ],
    "customers": [
        {"name": "customer_id", "type": "INTEGER", "nullable": False},
        {"name": "name", "type": "VARCHAR", "nullable": False},
        {"name": "email", "type": "VARCHAR", "nullable": False},
        {"name": "country", "type": "VARCHAR", "nullable": False},
        {"name": "created_at", "type": "DATE", "nullable": False},
    ],
    "order_items": [
        {"name": "order_item_id", "type": "INTEGER", "nullable": False},
        {"name": "order_id", "type": "INTEGER", "nullable": False},
        {"name": "product_id", "type": "INTEGER", "nullable": False},
        {"name": "quantity", "type": "INTEGER", "nullable": False},
        {"name": "unit_price", "type": "DECIMAL", "nullable": False},
    ],
}


# ---------------------------------------------------------------------------
# WARN_SELECT_STAR
# ---------------------------------------------------------------------------


def test_select_star_warns():
    issues = validate("SELECT * FROM customers")
    assert any(i.rule == "WARN_SELECT_STAR" for i in issues)


def test_select_table_star_warns():
    issues = validate("SELECT t.* FROM customers t")
    assert any(i.rule == "WARN_SELECT_STAR" for i in issues)


def test_explicit_columns_no_select_star():
    issues = validate("SELECT customer_id, name FROM customers")
    assert not any(i.rule == "WARN_SELECT_STAR" for i in issues)


# ---------------------------------------------------------------------------
# WARN_CARTESIAN_JOIN
# ---------------------------------------------------------------------------


def test_cross_join_warns():
    issues = validate("SELECT a.x, b.y FROM t1 a CROSS JOIN t2 b")
    assert any(i.rule == "WARN_CARTESIAN_JOIN" for i in issues)


def test_inner_join_with_on_no_cartesian():
    issues = validate("SELECT a.x FROM t1 a JOIN t2 b ON a.id = b.id")
    assert not any(i.rule == "WARN_CARTESIAN_JOIN" for i in issues)


def test_left_join_no_cartesian():
    issues = validate(
        "SELECT a.id FROM orders a LEFT JOIN customers b ON a.customer_id = b.customer_id"
    )
    assert not any(i.rule == "WARN_CARTESIAN_JOIN" for i in issues)


# ---------------------------------------------------------------------------
# ERR_MISSING_JOIN_CONDITION
# ---------------------------------------------------------------------------


def test_join_without_condition_errors():
    issues = validate("SELECT * FROM orders o JOIN customers c")
    assert any(i.rule == "ERR_MISSING_JOIN_CONDITION" for i in issues)
    assert any(
        i.rule == "ERR_MISSING_JOIN_CONDITION" and i.severity == Severity.ERROR
        for i in issues
    )


def test_join_with_on_no_missing_condition():
    issues = validate(
        "SELECT o.order_id FROM orders o JOIN customers c ON o.customer_id = c.customer_id"
    )
    assert not any(i.rule == "ERR_MISSING_JOIN_CONDITION" for i in issues)


def test_join_with_using_no_missing_condition():
    issues = validate(
        "SELECT order_id FROM orders JOIN customers USING (customer_id)"
    )
    assert not any(i.rule == "ERR_MISSING_JOIN_CONDITION" for i in issues)


def test_cross_join_not_flagged_for_missing_condition():
    """CROSS JOIN has no ON/USING by design — should not raise ERR_MISSING_JOIN_CONDITION."""
    issues = validate("SELECT a.x, b.y FROM t1 a CROSS JOIN t2 b")
    assert not any(i.rule == "ERR_MISSING_JOIN_CONDITION" for i in issues)


# ---------------------------------------------------------------------------
# WARN_WRONG_GRAIN
# ---------------------------------------------------------------------------


def test_non_aggregated_col_in_group_by_warns():
    sql = "SELECT customer_id, status, SUM(total_amount) AS total FROM orders GROUP BY customer_id"
    issues = validate(sql)
    assert any(i.rule == "WARN_WRONG_GRAIN" for i in issues)


def test_all_cols_in_group_by_no_grain_warn():
    sql = "SELECT customer_id, SUM(total_amount) AS total FROM orders GROUP BY customer_id"
    issues = validate(sql)
    assert not any(i.rule == "WARN_WRONG_GRAIN" for i in issues)


def test_no_group_by_no_grain_warn():
    issues = validate("SELECT customer_id, total_amount FROM orders")
    assert not any(i.rule == "WARN_WRONG_GRAIN" for i in issues)


def test_all_aggregated_no_grain_warn():
    issues = validate("SELECT COUNT(*), SUM(total_amount) FROM orders")
    assert not any(i.rule == "WARN_WRONG_GRAIN" for i in issues)


# ---------------------------------------------------------------------------
# WARN_LIMIT_NO_ORDER
# ---------------------------------------------------------------------------


def test_limit_without_order_warns():
    issues = validate("SELECT product_id, name FROM products LIMIT 5")
    assert any(i.rule == "WARN_LIMIT_NO_ORDER" for i in issues)


def test_limit_with_order_no_warn():
    issues = validate("SELECT product_id, name FROM products ORDER BY name LIMIT 5")
    assert not any(i.rule == "WARN_LIMIT_NO_ORDER" for i in issues)


def test_no_limit_no_warn():
    issues = validate("SELECT product_id, name FROM products")
    assert not any(i.rule == "WARN_LIMIT_NO_ORDER" for i in issues)


# ---------------------------------------------------------------------------
# WARN_MISSING_DATE_FILTER
# ---------------------------------------------------------------------------


def test_missing_date_filter_warns_on_time_question():
    sql = "SELECT COUNT(*) FROM orders"
    issues = validate(sql, question="How many orders were placed last month?")
    assert any(i.rule == "WARN_MISSING_DATE_FILTER" for i in issues)


def test_missing_date_filter_warns_this_year():
    sql = "SELECT COUNT(*) FROM customers"
    issues = validate(sql, question="How many customers signed up this year?")
    assert any(i.rule == "WARN_MISSING_DATE_FILTER" for i in issues)


def test_date_filter_present_no_warn():
    sql = "SELECT COUNT(*) FROM orders WHERE order_date >= '2024-01-01'"
    issues = validate(sql, question="How many orders were placed last month?")
    assert not any(i.rule == "WARN_MISSING_DATE_FILTER" for i in issues)


def test_no_time_reference_no_date_warn():
    sql = "SELECT COUNT(*) FROM orders"
    issues = validate(sql, question="How many total orders are there?")
    assert not any(i.rule == "WARN_MISSING_DATE_FILTER" for i in issues)


def test_question_required_for_date_check():
    """Without a question string, date filter rule is not evaluated."""
    sql = "SELECT COUNT(*) FROM orders"
    issues = validate(sql)  # no question=
    assert not any(i.rule == "WARN_MISSING_DATE_FILTER" for i in issues)


# ---------------------------------------------------------------------------
# PARSE_ERROR
# ---------------------------------------------------------------------------


def test_invalid_sql_returns_parse_error():
    issues = validate("SELECT FROM WHERE INVALID")
    assert len(issues) == 1
    assert issues[0].rule == "PARSE_ERROR"
    assert issues[0].severity == Severity.ERROR


# ---------------------------------------------------------------------------
# Multiple issues
# ---------------------------------------------------------------------------


def test_select_star_and_limit_no_order():
    issues = validate("SELECT * FROM products LIMIT 5")
    rules = {i.rule for i in issues}
    assert "WARN_SELECT_STAR" in rules
    assert "WARN_LIMIT_NO_ORDER" in rules


def test_cross_join_plus_select_star():
    issues = validate("SELECT * FROM t1 CROSS JOIN t2")
    rules = {i.rule for i in issues}
    assert "WARN_SELECT_STAR" in rules
    assert "WARN_CARTESIAN_JOIN" in rules


def test_empty_sql_returns_parse_error():
    issues = validate("")
    assert any(i.rule == "PARSE_ERROR" for i in issues)


# ---------------------------------------------------------------------------
# ERR_UNKNOWN_COLUMN
# ---------------------------------------------------------------------------


def test_unknown_column_errors():
    """Hallucinated column on a known table is caught."""
    sql = "SELECT T3.event_date FROM order_items T3 WHERE T3.event_date > '2024-01-01'"
    issues = validate(sql, schema=_SCHEMA)
    assert any(i.rule == "ERR_UNKNOWN_COLUMN" for i in issues)
    assert any(
        i.rule == "ERR_UNKNOWN_COLUMN" and i.severity == Severity.ERROR
        for i in issues
    )


def test_unknown_column_message_names_table_and_valid_cols():
    sql = "SELECT o.nonexistent FROM orders o"
    issues = validate(sql, schema=_SCHEMA)
    msg = next(i.message for i in issues if i.rule == "ERR_UNKNOWN_COLUMN")
    assert "orders" in msg
    assert "nonexistent" in msg
    assert "order_id" in msg  # valid column listed in message


def test_valid_qualified_columns_no_error():
    sql = "SELECT o.order_id, o.total_amount FROM orders o"
    issues = validate(sql, schema=_SCHEMA)
    assert not any(i.rule == "ERR_UNKNOWN_COLUMN" for i in issues)


def test_valid_join_columns_no_error():
    sql = (
        "SELECT o.order_id, c.name "
        "FROM orders o JOIN customers c ON o.customer_id = c.customer_id"
    )
    issues = validate(sql, schema=_SCHEMA)
    assert not any(i.rule == "ERR_UNKNOWN_COLUMN" for i in issues)


def test_unknown_column_without_schema_not_checked():
    """Rule is skipped when no schema is supplied."""
    sql = "SELECT T3.event_date FROM order_items T3"
    issues = validate(sql)  # no schema=
    assert not any(i.rule == "ERR_UNKNOWN_COLUMN" for i in issues)


def test_unqualified_column_not_checked():
    """Unqualified columns (no table prefix) are not flagged."""
    sql = "SELECT nonexistent_col FROM orders"
    issues = validate(sql, schema=_SCHEMA)
    assert not any(i.rule == "ERR_UNKNOWN_COLUMN" for i in issues)


def test_subquery_alias_not_flagged():
    """Column references on subquery aliases are skipped (alias not in schema)."""
    sql = (
        "SELECT subq.item_count "
        "FROM (SELECT order_id, COUNT(*) AS item_count FROM order_items GROUP BY order_id) subq"
    )
    issues = validate(sql, schema=_SCHEMA)
    assert not any(i.rule == "ERR_UNKNOWN_COLUMN" for i in issues)


def test_duplicate_unknown_column_reported_once():
    """The same bad column referenced twice produces only one issue."""
    sql = "SELECT o.bad_col, o.bad_col FROM orders o"
    issues = validate(sql, schema=_SCHEMA)
    unknown = [i for i in issues if i.rule == "ERR_UNKNOWN_COLUMN"]
    assert len(unknown) == 1
