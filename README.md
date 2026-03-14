# SQL Detective

> Local-first CLI that converts natural-language analytics questions into SQL and validates them for common mistakes.

No paid APIs. No data leaves your machine.

## Features

- **NL → SQL** powered by a local [Ollama](https://ollama.com) LLM
- **7 validation rules** catching real analytics bugs (see table below)
- **Eval harness** with 20 pre-defined questions and a markdown report
- **DuckDB** backend by default; Postgres can be added later

## Quickstart

### 1. Prerequisites

- Python 3.11+
- [Ollama](https://ollama.com) installed and running (`ollama serve`)
- A model pulled: `ollama pull llama3.2`

### 2. Install

```bash
git clone <repo-url>
cd sql-detective
pip install -e ".[dev]"
```

### 3. Create the demo database

```bash
python fixtures/seed.py
```

This creates `fixtures/demo.duckdb` with ~150 customers, 600 orders, 35 products, and 2 000 events.

### 4. Ask a question

```bash
python -m sql_detective ask "What is the total revenue by country last month?"
```

> **Windows note:** pip may install the `sql_detective` console script to a folder
> that isn't on your PATH. Using `python -m sql_detective` always works and requires
> no PATH changes.

Sample output:

```
╭─ Question ──────────────────────────────────────────────────────────╮
│ What is the total revenue by country last month?                    │
╰─────────────────────────────────────────────────────────────────────╯
╭─ Generated SQL ─────────────────────────────────────────────────────╮
│ SELECT c.country, SUM(o.total_amount) AS revenue                    │
│ FROM orders o                                                       │
│ JOIN customers c ON o.customer_id = c.customer_id                   │
│ WHERE o.order_date >= DATE_TRUNC('month', CURRENT_DATE - INTERVAL   │
│   '1 month') AND o.order_date < DATE_TRUNC('month', CURRENT_DATE)   │
│ GROUP BY c.country ORDER BY revenue DESC;                           │
╰─────────────────────────────────────────────────────────────────────╯
╭─ Explanation ───────────────────────────────────────────────────────╮
│ This query calculates total order revenue per customer country …    │
╰─────────────────────────────────────────────────────────────────────╯
✓ Validation: no issues found.
```

### 5. Run the eval suite

```bash
python -m sql_detective eval
```

Report is saved to `reports/eval_report.md`.

## Validation Rules

| Rule | Severity | Catches |
|------|----------|---------|
| `WARN_SELECT_STAR` | WARNING | `SELECT *` or `SELECT t.*` |
| `WARN_CARTESIAN_JOIN` | WARNING | Explicit `CROSS JOIN` |
| `ERR_MISSING_JOIN_CONDITION` | ERROR | `JOIN` with no `ON` / `USING` |
| `WARN_WRONG_GRAIN` | WARNING | SELECT column not in GROUP BY and not aggregated |
| `WARN_LIMIT_NO_ORDER` | WARNING | `LIMIT` without `ORDER BY` (non-deterministic) |
| `WARN_MISSING_DATE_FILTER` | WARNING | Question implies time range, SQL has no date filter |
| `ERR_UNKNOWN_COLUMN` | ERROR | Qualified column (e.g. `t.col`) doesn't exist on that table |
| `PARSE_ERROR` | ERROR | SQL could not be parsed at all |

All rules default to **WARNING** unless they break correctness (ERROR).

## CLI Reference

```
python -m sql_detective ask "<question>" [OPTIONS]

  Options:
    --db      PATH   DuckDB file (default: fixtures/demo.duckdb)
    --model   TEXT   Ollama model (default: llama3.2)
    --no-execute     Skip SQL execution

python -m sql_detective eval [OPTIONS]

  Options:
    --suite   PATH   Eval suite JSON (default: suites/basic.json)
    --db      PATH   DuckDB file (default: fixtures/demo.duckdb)
    --output  PATH   Report path (default: reports/eval_report.md)
```

## How Eval Works

`suites/basic.json` contains 20 pre-defined cases. Each case has:

- **`sql`** — the query to validate and execute
- **`expected_validations`** — list of rule IDs that should fire
- **`expect_exec_fail`** *(optional)* — `true` for intentionally invalid SQL

A case **passes** when:
1. All `expected_validations` appear in the actual validation output
2. No unexpected `ERROR`-level issues exist
3. Execution succeeds (or `expect_exec_fail: true`)

## Project Structure

```
sql_detective/
├── sql_detective/       # Main package
│   ├── cli.py           # Typer CLI (ask + eval)
│   ├── generator.py     # NL → SQL via Ollama
│   ├── validator.py     # 7 validation rules (sqlglot AST)
│   ├── explainer.py     # SQL → plain-English explanation
│   ├── runner.py        # DuckDB query execution
│   ├── schema.py        # Schema introspection + formatting
│   └── llm.py           # Thin Ollama HTTP client
├── fixtures/
│   └── seed.py          # Creates fixtures/demo.duckdb
├── suites/
│   └── basic.json       # 20 eval questions
├── tests/               # pytest test suite
└── reports/             # Generated eval reports
```

## Running Tests

```bash
pytest                         # all tests
pytest tests/test_validator.py # validation rules only
pytest --cov=sql_detective     # with coverage
```

## Adding a Postgres Connection

The runner accepts any DuckDB connection. To attach a Postgres database:

```python
conn = duckdb.connect()
conn.execute("INSTALL postgres; LOAD postgres;")
conn.execute("ATTACH 'host=localhost dbname=mydb user=me' AS pg (TYPE POSTGRES)")
```

A future `--adapter postgres` CLI flag can wrap this automatically.

## Dependencies

| Package | Purpose |
|---------|---------|
| `typer` | CLI framework |
| `sqlglot` | SQL AST parsing for validation rules |
| `duckdb` | Local analytical database |
| `requests` | Ollama HTTP calls |
| `rich` | Terminal formatting |
