from __future__ import annotations

from scm_agent.analyzers.lockfiles.redaction import redact, sanitize_source


def test_redacts_url_credentials() -> None:
    value = "https://user:pass@private.example/simple"
    assert redact(value) == "https://***@private.example/simple"


def test_redacts_tokens_and_query_secrets() -> None:
    value = "token=ghp_abcdefghijklmnopqrstuvwxyz0123456789&api_key=secret"
    cleaned = redact(value)
    assert "ghp_" not in cleaned
    assert "secret" not in cleaned


def test_sanitize_source_keeps_safe_labels() -> None:
    assert sanitize_source("registry") == "registry"
    assert sanitize_source("editable") == "editable"
    assert sanitize_source("https://token@private.example/simple") == (
        "https://***@private.example/simple"
    )
    assert sanitize_source("") == "registry"


def test_bearer_tokens_are_redacted() -> None:
    assert redact("Authorization: Bearer abc.def.ghi") == "Authorization: Bearer ***"
