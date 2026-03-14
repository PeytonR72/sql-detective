"""SQL validation rules for common analytics mistakes.

Each public function in this module returns a list of :class:`ValidationIssue`
objects. The top-level :func:`validate` function runs all rules and aggregates
the results.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

import sqlglot
from sqlglot import exp


class Severity(str, Enum):
    WARNING = "WARNING"
    ERROR = "ERROR"


@dataclass
class ValidationIssue:
    """A single validation finding."""

    rule: str
    severity: Severity
    message: str

    def __str__(self) -> str:  # noqa: D105
        return f"[{self.severity}] {self.rule}: {self.message}"


# ---------------------------------------------------------------------------
# Keyword lists
# ---------------------------------------------------------------------------

# Natural-language phrases that imply the user wants a time-bounded result.
_TIME_KEYWORDS: list[str] = [
    "today",
    "yesterday",
    "last week",
    "last month",
    "last year",
    "this month",
    "this week",
    "this year",
    "past",
    "recent",
    "daily",
    "weekly",
    "monthly",
    "ytd",
    "year to date",
    "trailing",
    "last 7 days",
    "last 30 days",
    "last 90 days",
    "q1",
    "q2",
    "q3",
    "q4",
    "quarterly",
    "previous month",
    "prior month",
]

# Column-name fragments that suggest a date/timestamp column.
_DATE_COL_HINTS: list[str] = [
    "date",
    "time",
    "created",
    "updated",
    "modified",
    "_at",
    "period",
    "day",
    "month",
    "year",
]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def validate(
    sql: str,
    question: str = "",
    schema: dict[str, list[dict]] | None = None,
) -> list[ValidationIssue]:
    """Run all validation rules on *sql*.

    Args:
        sql: The SQL string to validate.
        question: Original natural-language question (enables semantic rules).
        schema: Database schema from :func:`sql_detective.schema.get_schema`.
                When provided, enables the schema-aware ``ERR_UNKNOWN_COLUMN`` rule.

    Returns:
        List of :class:`ValidationIssue` objects (may be empty).
    """
    try:
        tree = sqlglot.parse_one(sql, dialect="duckdb")
    except sqlglot.errors.ParseError as exc:
        return [ValidationIssue("PARSE_ERROR", Severity.ERROR, str(exc))]

    issues: list[ValidationIssue] = []
    issues.extend(_check_select_star(tree))
    issues.extend(_check_cartesian_join(tree))
    issues.extend(_check_missing_join_condition(tree))
    issues.extend(_check_group_by_mismatch(tree))
    issues.extend(_check_limit_without_order(tree))
    if question:
        issues.extend(_check_missing_date_filter(tree, question))
    if schema:
        issues.extend(_check_unknown_columns(tree, schema))
    return issues


# ---------------------------------------------------------------------------
# Individual rules
# ---------------------------------------------------------------------------


def _check_select_star(tree: exp.Expression) -> list[ValidationIssue]:
    """Warn when SELECT * (or SELECT t.*) is used."""
    issues: list[ValidationIssue] = []
    for select_node in tree.find_all(exp.Select):
        for item in select_node.expressions:
            if isinstance(item, exp.Star):
                issues.append(
                    ValidationIssue(
                        rule="WARN_SELECT_STAR",
                        severity=Severity.WARNING,
                        message=(
                            "SELECT * found. Prefer explicit column names "
                            "for clarity and performance."
                        ),
                    )
                )
                break  # one warning per SELECT block
            if isinstance(item, exp.Column) and isinstance(item.this, exp.Star):
                issues.append(
                    ValidationIssue(
                        rule="WARN_SELECT_STAR",
                        severity=Severity.WARNING,
                        message=(
                            f"SELECT {item.table}.* found. Prefer explicit "
                            "column names for clarity and performance."
                        ),
                    )
                )
                break
    return issues


def _check_cartesian_join(tree: exp.Expression) -> list[ValidationIssue]:
    """Warn on explicit CROSS JOINs."""
    issues: list[ValidationIssue] = []
    for join in tree.find_all(exp.Join):
        if (join.kind or "").upper() == "CROSS":
            issues.append(
                ValidationIssue(
                    rule="WARN_CARTESIAN_JOIN",
                    severity=Severity.WARNING,
                    message=(
                        "CROSS JOIN detected. This generates a Cartesian product "
                        "and can produce very large result sets."
                    ),
                )
            )
    return issues


def _check_missing_join_condition(tree: exp.Expression) -> list[ValidationIssue]:
    """Error when an INNER/LEFT/RIGHT JOIN has no ON or USING clause."""
    issues: list[ValidationIssue] = []
    for join in tree.find_all(exp.Join):
        kind = (join.kind or "").upper()
        if kind == "CROSS":
            continue  # CROSS JOIN intentionally has no condition
        if not join.args.get("on") and not join.args.get("using"):
            table_name = _join_table_name(join)
            issues.append(
                ValidationIssue(
                    rule="ERR_MISSING_JOIN_CONDITION",
                    severity=Severity.ERROR,
                    message=(
                        f"JOIN on '{table_name}' has no ON or USING condition. "
                        "This will produce a Cartesian product."
                    ),
                )
            )
    return issues


def _check_group_by_mismatch(tree: exp.Expression) -> list[ValidationIssue]:
    """Warn when a SELECT column is neither in GROUP BY nor aggregated."""
    issues: list[ValidationIssue] = []
    seen_cols: set[str] = set()

    for select_node in tree.find_all(exp.Select):
        group = select_node.args.get("group")
        if not group:
            continue

        # Normalised set of grouped column names.
        grouped: set[str] = set()
        for g_expr in group.expressions:
            if isinstance(g_expr, exp.Column):
                grouped.add(g_expr.name.lower())

        for sel_item in select_node.expressions:
            actual = sel_item.this if isinstance(sel_item, exp.Alias) else sel_item

            # Aggregated expressions are fine.
            if actual.find(exp.AggFunc):
                continue

            # Literals, stars, and anonymous functions are fine.
            if isinstance(actual, (exp.Literal, exp.Star, exp.Anonymous)):
                continue

            # Bare column reference: must be in GROUP BY.
            if isinstance(actual, exp.Column):
                col_name = actual.name.lower()
                if col_name not in grouped and col_name not in seen_cols:
                    seen_cols.add(col_name)
                    issues.append(
                        ValidationIssue(
                            rule="WARN_WRONG_GRAIN",
                            severity=Severity.WARNING,
                            message=(
                                f"Column '{actual.name}' in SELECT is not in GROUP BY "
                                "and not wrapped in an aggregate. "
                                "This may produce non-deterministic or incorrect results."
                            ),
                        )
                    )
    return issues


def _check_limit_without_order(tree: exp.Expression) -> list[ValidationIssue]:
    """Warn when LIMIT is present without ORDER BY (non-deterministic top-N)."""
    issues: list[ValidationIssue] = []
    for select_node in tree.find_all(exp.Select):
        if select_node.args.get("limit") and not select_node.args.get("order"):
            issues.append(
                ValidationIssue(
                    rule="WARN_LIMIT_NO_ORDER",
                    severity=Severity.WARNING,
                    message=(
                        "LIMIT without ORDER BY returns an arbitrary subset of rows. "
                        "Add ORDER BY for deterministic results."
                    ),
                )
            )
    return issues


def _check_missing_date_filter(
    tree: exp.Expression, question: str
) -> list[ValidationIssue]:
    """Warn when the question implies a time range but SQL has no date filter."""
    q_lower = question.lower()
    if not any(kw in q_lower for kw in _TIME_KEYWORDS):
        return []

    # Look for WHERE conditions that compare a date-like column.
    for where in tree.find_all(exp.Where):
        for cmp in where.find_all(
            (exp.GT, exp.GTE, exp.LT, exp.LTE, exp.Between, exp.EQ)
        ):
            for col in cmp.find_all(exp.Column):
                if any(hint in col.name.lower() for hint in _DATE_COL_HINTS):
                    return []  # date filter found

    return [
        ValidationIssue(
            rule="WARN_MISSING_DATE_FILTER",
            severity=Severity.WARNING,
            message=(
                "The question implies a time range but no date/time filter "
                "was detected in the WHERE clause."
            ),
        )
    ]


def _check_unknown_columns(
    tree: exp.Expression,
    schema: dict[str, list[dict]],
) -> list[ValidationIssue]:
    """Error when a qualified column reference does not exist in the schema.

    Only checks columns that carry an explicit table qualifier (e.g. ``T3.event_date``).
    Unqualified columns and references to subquery/CTE aliases are skipped.
    """
    # table_name_lower → set of column_names_lower
    table_cols: dict[str, set[str]] = {
        tbl.lower(): {c["name"].lower() for c in cols}
        for tbl, cols in schema.items()
    }

    # Build alias map from every Table node in the tree:
    #   alias_or_name_lower → real_table_name_lower
    alias_map: dict[str, str] = {}
    for table_node in tree.find_all(exp.Table):
        real = table_node.name.lower()
        alias = (table_node.alias or "").lower() or real
        alias_map[alias] = real
        alias_map[real] = real  # bare name also resolves to itself

    issues: list[ValidationIssue] = []
    seen: set[tuple[str, str]] = set()

    for col in tree.find_all(exp.Column):
        table_ref = col.table  # empty string when unqualified
        if not table_ref:
            continue  # unqualified columns are too ambiguous to check statically

        table_ref_lower = table_ref.lower()
        col_name = col.name
        col_name_lower = col_name.lower()

        real_table = alias_map.get(table_ref_lower)
        if real_table is None:
            continue  # subquery alias or CTE — skip
        if real_table not in table_cols:
            continue  # table itself not in schema — let DB catch it

        if col_name_lower not in table_cols[real_table]:
            key = (real_table, col_name_lower)
            if key not in seen:
                seen.add(key)
                valid = ", ".join(sorted(c["name"] for c in schema[real_table]))
                issues.append(
                    ValidationIssue(
                        rule="ERR_UNKNOWN_COLUMN",
                        severity=Severity.ERROR,
                        message=(
                            f"Column '{table_ref}.{col_name}' does not exist on "
                            f"table '{real_table}'. "
                            f"Available columns: {valid}."
                        ),
                    )
                )
    return issues


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _join_table_name(join: exp.Join) -> str:
    """Try to extract the joined table name for error messages."""
    try:
        return join.this.name or str(join.this)
    except Exception:
        return "<unknown>"
