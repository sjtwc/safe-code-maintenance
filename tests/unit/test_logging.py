from __future__ import annotations

from scm_agent.logging import redact_text, redact_value


def test_redact_text_masks_tokens() -> None:
    text = "token=ghp_abcdefghijklmnopqrstuvwxyz0123456789 key=sk-abcdefghijklmnop"
    redacted = redact_text(text)
    assert "ghp_" not in redacted
    assert "sk-abcdefghijklmnop" not in redacted
    assert "REDACTED" in redacted


def test_redact_value_masks_nested_keys() -> None:
    payload = {
        "token": "secret",
        "nested": {"password": "pw", "safe": "ok"},
        "items": [{"authorization": "Bearer abc"}],
    }
    redacted = redact_value(payload)
    assert redacted["token"] == "[REDACTED]"
    assert redacted["nested"]["password"] == "[REDACTED]"
    assert redacted["nested"]["safe"] == "ok"
    assert redacted["items"][0]["authorization"] == "[REDACTED]"
