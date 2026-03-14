"""Database schema introspection helpers."""

from __future__ import annotations

import duckdb


def get_schema(conn: duckdb.DuckDBPyConnection) -> dict[str, list[dict]]:
    """Return schema information for all tables in *conn*.

    Returns a mapping of ``table_name → [{"name": str, "type": str, "nullable": bool}]``.
    """
    tables = conn.execute("SHOW TABLES").fetchall()
    schema: dict[str, list[dict]] = {}
    for (table_name,) in tables:
        cols = conn.execute(f'DESCRIBE "{table_name}"').fetchall()
        schema[table_name] = [
            {
                "name": col[0],
                "type": col[1],
                "nullable": col[2] == "YES",
            }
            for col in cols
        ]
    return schema


def format_schema(schema: dict[str, list[dict]]) -> str:
    """Format *schema* as a human-readable string suitable for LLM prompts.

    Example output::

        orders(order_id INTEGER, customer_id INTEGER, order_date DATE, ...)
        customers(customer_id INTEGER, name VARCHAR, ...)
    """
    lines: list[str] = []
    for table, cols in schema.items():
        col_defs = ", ".join(f"{c['name']} {c['type']}" for c in cols)
        lines.append(f"  {table}({col_defs})")
    return "\n".join(lines)
