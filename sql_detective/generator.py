"""Natural-language to SQL generator using a local Ollama LLM."""

from __future__ import annotations

import re
import textwrap

from sql_detective import llm

_SYSTEM_PROMPT = """\
You are an expert SQL analyst. You produce clean, correct DuckDB SQL queries.

Rules:
- Return ONLY the SQL query — no markdown, no explanation, no code fences.
- Use standard DuckDB syntax.
- When aggregating, always GROUP BY every non-aggregated SELECT column.
- Prefer explicit column names over SELECT *.
- Always use table aliases when joining multiple tables.
- If a time filter is appropriate, include a WHERE clause with a date condition.
- End the query with a semicolon.
"""


def generate_sql(
    question: str,
    schema: str,
    model: str = llm.DEFAULT_MODEL,
) -> str:
    """Generate a DuckDB SQL query for *question* given the database *schema*.

    Args:
        question: Natural-language analytics question.
        schema: Formatted string describing available tables and columns.
        model: Ollama model identifier.

    Returns:
        SQL string (stripped of markdown fences).

    Raises:
        ConnectionError: If Ollama is not reachable.
        RuntimeError: On unexpected LLM response.
    """
    prompt = textwrap.dedent(f"""\
        Database schema:
        {schema}

        Question: {question}

        SQL query:
    """)

    raw = llm.call(prompt, system=_SYSTEM_PROMPT, model=model)
    return _clean_sql(raw)


def _clean_sql(raw: str) -> str:
    """Strip markdown code fences and extraneous whitespace."""
    raw = re.sub(r"```(?:sql)?\s*", "", raw, flags=re.IGNORECASE)
    raw = re.sub(r"```", "", raw)
    return raw.strip()
