"""SQL Detective CLI — entry point for ``sql_detective ask`` and ``sql_detective eval``."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

import duckdb
import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from sql_detective import explainer, generator, llm, runner, schema, validator
from sql_detective.validator import Severity

app = typer.Typer(
    name="sql_detective",
    help="Convert natural-language analytics questions into SQL with validation.",
    add_completion=False,
)
console = Console()
err_console = Console(stderr=True)


# ---------------------------------------------------------------------------
# ask command
# ---------------------------------------------------------------------------


@app.command()
def ask(
    question: str = typer.Argument(..., help="Natural language analytics question"),
    db: Path = typer.Option(
        Path("fixtures/demo.duckdb"),
        "--db",
        help="Path to DuckDB database file",
    ),
    model: str = typer.Option(
        llm.DEFAULT_MODEL,
        "--model",
        help="Ollama model name (e.g. llama3.2, mistral)",
    ),
    no_execute: bool = typer.Option(
        False,
        "--no-execute",
        help="Skip SQL execution against the database",
    ),
) -> None:
    """Generate SQL for a natural-language question with explanation and validation."""
    if not db.exists():
        err_console.print(
            f"[red]Database not found:[/red] {db}\n"
            "Run [bold]python fixtures/seed.py[/bold] to create the demo database."
        )
        raise typer.Exit(1)

    conn = duckdb.connect(str(db))
    db_schema = schema.get_schema(conn)
    schema_str = schema.format_schema(db_schema)

    # --- Generate SQL ---
    with console.status("[bold green]Generating SQL via Ollama…"):
        try:
            sql_text = generator.generate_sql(question, schema_str, model=model)
        except ConnectionError as exc:
            err_console.print(f"[red]{exc}[/red]")
            raise typer.Exit(1)
        except Exception as exc:
            err_console.print(f"[red]Generation error:[/red] {exc}")
            raise typer.Exit(1)

    console.print(
        Panel(f"[bold]{question}[/bold]", title="Question", border_style="blue")
    )
    console.print(Panel(sql_text, title="Generated SQL", border_style="cyan"))

    # --- Explain ---
    with console.status("[bold green]Generating explanation…"):
        explanation = explainer.explain(sql_text, question, db_schema, model=model)
    console.print(Panel(explanation, title="Explanation", border_style="green"))

    # --- Validate ---
    issues = validator.validate(sql_text, question=question, schema=db_schema)
    _print_validation_report(issues)

    # --- Execute ---
    if not no_execute:
        try:
            rows = runner.run_query(conn, sql_text, limit=10)
            col_names = runner.get_column_names(conn, sql_text)
            _print_results(col_names, rows)
        except duckdb.Error as exc:
            err_console.print(f"[red]Execution error:[/red] {exc}")

    conn.close()


# ---------------------------------------------------------------------------
# eval command
# ---------------------------------------------------------------------------


@app.command()
def eval(
    suite: Path = typer.Option(
        Path("suites/basic.json"),
        "--suite",
        help="Path to the eval suite JSON file",
    ),
    db: Path = typer.Option(
        Path("fixtures/demo.duckdb"),
        "--db",
        help="Path to DuckDB database file",
    ),
    output: Path = typer.Option(
        Path("reports/eval_report.md"),
        "--output",
        help="Output path for the markdown report",
    ),
) -> None:
    """Run the eval suite and write a markdown report."""
    if not suite.exists():
        err_console.print(f"[red]Suite file not found:[/red] {suite}")
        raise typer.Exit(1)
    if not db.exists():
        err_console.print(
            f"[red]Database not found:[/red] {db}\n"
            "Run [bold]python fixtures/seed.py[/bold] to create the demo database."
        )
        raise typer.Exit(1)

    suite_data = json.loads(suite.read_text(encoding="utf-8"))
    cases = suite_data.get("cases", [])
    conn = duckdb.connect(str(db))
    db_schema = schema.get_schema(conn)

    results: list[dict] = []
    passed = 0

    with console.status(f"[bold green]Running {len(cases)} eval cases…"):
        for case in cases:
            sql_text = case["sql"]

            # Validate
            issues = validator.validate(sql_text, question=case["question"], schema=db_schema)
            actual_rules = {i.rule for i in issues}
            expected_rules = set(case.get("expected_validations", []))

            # Execute
            exec_ok = True
            exec_error: str | None = None
            row_count = 0
            try:
                rows = runner.run_query(conn, sql_text, limit=1000)
                row_count = len(rows)
            except Exception as exc:
                exec_ok = False
                exec_error = str(exc)

            # Validation pass: expected ⊆ actual, no unexpected ERRORs
            unexpected_errors = {
                i.rule
                for i in issues
                if i.severity == Severity.ERROR and i.rule not in expected_rules
            }
            validation_pass = (expected_rules <= actual_rules) and not unexpected_errors

            exec_acceptable = exec_ok or case.get("expect_exec_fail", False)
            case_pass = validation_pass and exec_acceptable
            if case_pass:
                passed += 1

            results.append(
                {
                    "case": case,
                    "issues": issues,
                    "exec_ok": exec_ok,
                    "exec_error": exec_error,
                    "row_count": row_count,
                    "actual_rules": actual_rules,
                    "expected_rules": expected_rules,
                    "validation_pass": validation_pass,
                    "pass": case_pass,
                }
            )

    conn.close()

    # Summary
    total = len(cases)
    pct = 100 * passed / total if total else 0
    color = "green" if passed == total else "yellow" if pct >= 75 else "red"
    console.print(f"\n[{color}]Passed {passed}/{total} ({pct:.0f}%)[/{color}]")

    # Write report
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(_build_eval_report(suite_data, results), encoding="utf-8")
    console.print(f"[green]Report written to[/green] {output}")


# ---------------------------------------------------------------------------
# Rendering helpers
# ---------------------------------------------------------------------------


def _print_validation_report(issues: list[validator.ValidationIssue]) -> None:
    if not issues:
        console.print("[green]✓ Validation: no issues found.[/green]\n")
        return

    table = Table(title="Validation Report", show_header=True, header_style="bold")
    table.add_column("Severity", width=10)
    table.add_column("Rule", style="cyan")
    table.add_column("Message")
    for issue in issues:
        color = "red" if issue.severity == Severity.ERROR else "yellow"
        table.add_row(
            f"[{color}]{issue.severity}[/{color}]",
            issue.rule,
            issue.message,
        )
    console.print(table)
    console.print()


def _print_results(col_names: list[str], rows: list[tuple]) -> None:
    if not rows:
        console.print("[dim]Query returned 0 rows.[/dim]\n")
        return
    table = Table(title=f"Results ({len(rows)} rows shown)", show_header=True)
    for col in col_names:
        table.add_column(col)
    for row in rows:
        table.add_row(*[str(v) if v is not None else "NULL" for v in row])
    console.print(table)


def _build_eval_report(suite_data: dict, results: list[dict]) -> str:
    total = len(results)
    passed = sum(1 for r in results if r["pass"])
    pct = 100 * passed / total if total else 0

    lines: list[str] = [
        "# SQL Detective — Eval Report",
        "",
        f"**Suite:** {suite_data.get('name', 'unknown')}  ",
        f"**Description:** {suite_data.get('description', '')}  ",
        f"**Result:** {passed}/{total} passed ({pct:.1f}%)  ",
        "",
        "---",
        "",
    ]

    for r in results:
        case = r["case"]
        status = "✅ PASS" if r["pass"] else "❌ FAIL"
        lines += [
            f"## {case['id']} — {status}",
            "",
            f"**Question:** {case['question']}  ",
            "",
            "```sql",
            case["sql"],
            "```",
            "",
        ]

        if r["exec_ok"]:
            lines.append(f"**Execution:** ✅ OK ({r['row_count']} rows)  ")
        elif case.get("expect_exec_fail"):
            lines.append(f"**Execution:** ⚠️ Expected failure — `{r['exec_error']}`  ")
        else:
            lines.append(f"**Execution:** ❌ ERROR — `{r['exec_error']}`  ")
        lines.append("")

        if r["issues"]:
            lines.append("**Validation issues:**")
            lines.append("")
            for issue in r["issues"]:
                icon = "🔴" if issue.severity == Severity.ERROR else "🟡"
                lines.append(
                    f"- {icon} `{issue.rule}` ({issue.severity}): {issue.message}"
                )
            lines.append("")

        exp_v = r["expected_rules"]
        act_v = r["actual_rules"]
        if exp_v or act_v:
            lines.append(
                f"**Expected validations:** {', '.join(sorted(exp_v)) or '—'}  "
            )
            lines.append(
                f"**Actual validations:** {', '.join(sorted(act_v)) or '—'}  "
            )
            lines.append(
                f"**Validation match:** {'✅' if r['validation_pass'] else '❌'}  "
            )
            lines.append("")

        if case.get("tags"):
            lines.append(f"*Tags: {', '.join(case['tags'])}*  ")
            lines.append("")

        lines.append("---")
        lines.append("")

    return "\n".join(lines)
