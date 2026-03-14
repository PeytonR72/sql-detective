"""Thin Ollama HTTP client shared by generator and explainer."""

from __future__ import annotations

import requests

OLLAMA_BASE_URL = "http://localhost:11434"
DEFAULT_MODEL = "llama3.2"
TIMEOUT = 120  # seconds


def call(
    prompt: str,
    system: str = "",
    model: str = DEFAULT_MODEL,
) -> str:
    """Send *prompt* to Ollama and return the model response text.

    Args:
        prompt: The user prompt.
        system: Optional system message.
        model: Ollama model name (e.g. ``"llama3.2"``, ``"mistral"``).

    Returns:
        Model response string.

    Raises:
        ConnectionError: If Ollama is not reachable.
        requests.HTTPError: On non-2xx HTTP response.
    """
    try:
        resp = requests.post(
            f"{OLLAMA_BASE_URL}/api/generate",
            json={
                "model": model,
                "prompt": prompt,
                "system": system,
                "stream": False,
            },
            timeout=TIMEOUT,
        )
        resp.raise_for_status()
    except requests.exceptions.ConnectionError as exc:
        raise ConnectionError(
            f"Cannot reach Ollama at {OLLAMA_BASE_URL}. "
            "Install Ollama (https://ollama.com) and run: ollama serve"
        ) from exc

    return resp.json().get("response", "").strip()


def health_check(model: str = DEFAULT_MODEL) -> bool:
    """Return True if Ollama is reachable and *model* is available."""
    try:
        resp = requests.get(f"{OLLAMA_BASE_URL}/api/tags", timeout=5)
        if resp.status_code != 200:
            return False
        tags = {m["name"].split(":")[0] for m in resp.json().get("models", [])}
        return model.split(":")[0] in tags
    except Exception:
        return False
