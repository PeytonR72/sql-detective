"""Integration tests: run every eval-suite case through the validator and DuckDB."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from sql_detective import runner, validator
from sql_detective.validator import Severity

SUITE_PATH = Path(__file__).parent.parent / "suites" / "basic.json"


@pytest.fixture(scope="module")
def suite():
    return json.loads(SUITE_PATH.read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    "case",
    json.loads(SUITE_PATH.read_text(encoding="utf-8"))["cases"],
    ids=lambda c: c["id"],
)
def test_eval_case(case, seeded_conn):
    """Each case's expected_validations should be a subset of actual issues."""
    sql = case["sql"]
    question = case["question"]

    # ---- Validation ----
    issues = validator.validate(sql, question=question)
    actual_rules = {i.rule for i in issues}
    expected_rules = set(case.get("expected_validations", []))

    # All expected rules must appear in actual.
    missing = expected_rules - actual_rules
    assert not missing, (
        f"{case['id']}: expected rules not found: {missing}. "
        f"Actual: {actual_rules}"
    )

    # No unexpected ERROR-level issues.
    unexpected_errors = {
        i.rule
        for i in issues
        if i.severity == Severity.ERROR and i.rule not in expected_rules
    }
    assert not unexpected_errors, (
        f"{case['id']}: unexpected ERROR-level issues: {unexpected_errors}"
    )

    # ---- Execution ----
    expect_exec_fail = case.get("expect_exec_fail", False)
    try:
        rows = runner.run_query(seeded_conn, sql)
        assert not expect_exec_fail, (
            f"{case['id']}: expected execution failure but query succeeded "
            f"({len(rows)} rows)"
        )
    except Exception as exc:
        assert expect_exec_fail, (
            f"{case['id']}: unexpected execution error: {exc}"
        )
