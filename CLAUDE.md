# SQL Detective

## Goal
Build a local-first CLI tool that:
1) turns natural language analytics questions into SQL (DuckDB)
2) validates SQL for common analytics mistakes
3) outputs a human-readable explanation + a validation report
4) includes an eval harness with a fixture dataset + gold expectations

## Non-goals
- No paid LLM APIs or hosted services.
- No web app UI (CLI + markdown output only).
- No huge dependencies; keep it simple and reproducible.

## Tech constraints
- Python 3.11+
- DuckDB default (local file). Optional Postgres adapter can be added later.
- Use `pytest` for testing.
- Use `typer` or `argparse` for CLI.
- Use `sqlglot` (preferred) or another parser for SQL AST. If you add it, include a clear reason and tests.

## Commands
- `sql_detective ask "<question>" --db fixtures/demo.duckdb`
  - prints SQL, explanation, validation warnings/errors
- `sql_detective eval --suite suites/basic.json --db fixtures/demo.duckdb`
  - runs all questions, checks validations & SQL execution, writes `reports/eval_report.md`

## Definition of Done
- `pytest` passes
- `sql_detective ask` works end-to-end on at least 5 questions
- `sql_detective eval` runs ≥20 questions and produces a report
- README contains: install, sample outputs, how validation works, how eval works

## Style
- Prefer small modules and clear naming.
- Add docstrings and type hints.
- Every validation rule must have at least one test.

## When unsure
Ask: “Should this be a WARNING or ERROR?” and default to WARNING unless it breaks correctness.