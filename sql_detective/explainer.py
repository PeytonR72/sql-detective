"""Human-readable explanations of SQL queries.

Tries an Ollama LLM first; falls back to a structural description built
from the sqlglot AST when Ollama is unavailable.
"""

from __future__ import annotations

import textwrap

import sqlglot
from sqlglot import exp

from sql_detective import llm


def explain(
    sql: str,
    question: str,
    schema: dict | None = None,
    model: str = llm.DEFAULT_MODEL,
) -> str:
    """Return a plain-English explanation of what *sql* does.

    Args:
        sql: The SQL query to explain.
        question: The original natural-language question.
        schema: Optional schema dict (used to enrich the LLM prompt).
        model: Ollama model to use.

    Returns:
        Explanation string.
    """
    try:
        return _explain_via_llm(sql, question, schema, model)
    except Exception:
        return _explain_structurally(sql)


# ---------------------------------------------------------------------------
# Backends
# ---------------------------------------------------------------------------


def _explain_via_llm(
    sql: str,
    question: str,
    schema: dict | None,
    model: str,
) -> str:
    schema_str = ""
    if schema:
        from sql_detective.schema import format_schema
        schema_str = f"\nDatabase schema:\n{format_schema(schema)}\n"

    prompt = textwrap.dedent(f"""\
        Original question: {question}
        {schema_str}
        SQL query:
        {sql}

        Explain in 2-3 sentences what this SQL does in plain English.
        Focus on what business question it answers and how it is computed.
        Return only the explanation, no code.
    """)

    return llm.call(
        prompt,
        system="You are a helpful data analyst who explains SQL clearly and concisely.",
        model=model,
    )


def _explain_structurally(sql: str) -> str:
    """Build a basic explanation from the SQL AST without an LLM."""
    try:
        tree = sqlglot.parse_one(sql, dialect="duckdb")
    except Exception:
        return "Could not parse SQL for explanation."

    parts: list[str] = []

    # Source tables
    tables = list(tree.find_all(exp.Table))
    if tables:
        table_names = list(dict.fromkeys(t.name for t in tables))  # unique, ordered
        parts.append(f"Queries data from: {', '.join(table_names)}.")

    # Aggregate functions
    agg_funcs = list(tree.find_all(exp.AggFunc))
    if agg_funcs:
        func_names = list(dict.fromkeys(type(f).__name__ for f in agg_funcs))
        parts.append(f"Applies aggregate functions: {', '.join(func_names)}.")

    # GROUP BY
    group_node = tree.find(exp.Group)
    if group_node:
        grouped_cols = [c.name for c in group_node.find_all(exp.Column)]
        if grouped_cols:
            parts.append(f"Groups results by: {', '.join(grouped_cols)}.")

    # WHERE
    if tree.find(exp.Where):
        parts.append("Filters rows using a WHERE clause.")

    # ORDER BY
    if tree.find(exp.Order):
        parts.append("Results are ordered.")

    # LIMIT
    limit_node = tree.find(exp.Limit)
    if limit_node:
        try:
            n = limit_node.this.this
            parts.append(f"Returns at most {n} rows.")
        except Exception:
            parts.append("Results are limited to a fixed number of rows.")

    return " ".join(parts) if parts else "No structural explanation available."
