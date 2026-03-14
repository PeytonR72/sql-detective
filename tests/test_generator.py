"""Tests for sql_detective.generator (Ollama mocked)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
import requests

from sql_detective.generator import _clean_sql, generate_sql


# ---------------------------------------------------------------------------
# _clean_sql (pure function — no mock needed)
# ---------------------------------------------------------------------------


def test_clean_sql_strips_sql_fence():
    assert _clean_sql("```sql\nSELECT 1\n```") == "SELECT 1"


def test_clean_sql_strips_plain_fence():
    assert _clean_sql("```\nSELECT 1\n```") == "SELECT 1"


def test_clean_sql_strips_whitespace():
    assert _clean_sql("  SELECT 1  ") == "SELECT 1"


def test_clean_sql_passthrough():
    assert _clean_sql("SELECT * FROM t") == "SELECT * FROM t"


def test_clean_sql_case_insensitive_fence():
    assert _clean_sql("```SQL\nSELECT 1\n```") == "SELECT 1"


# ---------------------------------------------------------------------------
# generate_sql — Ollama mocked
# ---------------------------------------------------------------------------


def _mock_ollama_response(sql: str) -> MagicMock:
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"response": sql}
    mock_resp.raise_for_status = MagicMock()
    return mock_resp


def test_generate_sql_calls_ollama_and_returns_sql():
    with patch("requests.post", return_value=_mock_ollama_response("SELECT COUNT(*) FROM orders")) as mock_post:
        result = generate_sql(
            "How many orders?",
            "orders(order_id INTEGER, total DOUBLE)",
        )
    assert "SELECT" in result.upper()
    mock_post.assert_called_once()


def test_generate_sql_strips_markdown_from_response():
    raw = "```sql\nSELECT COUNT(*) FROM orders\n```"
    with patch("requests.post", return_value=_mock_ollama_response(raw)):
        result = generate_sql("How many orders?", "orders(order_id INTEGER)")
    assert "```" not in result


def test_generate_sql_raises_connection_error_when_ollama_down():
    with patch(
        "requests.post",
        side_effect=requests.exceptions.ConnectionError("refused"),
    ):
        with pytest.raises(ConnectionError, match="Ollama"):
            generate_sql("How many orders?", "orders(order_id INTEGER)")


def test_generate_sql_uses_specified_model():
    with patch("requests.post", return_value=_mock_ollama_response("SELECT 1")) as mock_post:
        generate_sql("test", "schema", model="mistral")
    call_kwargs = mock_post.call_args
    payload = call_kwargs[1]["json"] if "json" in call_kwargs[1] else call_kwargs[0][1]
    assert payload["model"] == "mistral"
