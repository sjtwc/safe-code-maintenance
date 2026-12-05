"""Backward-compatible re-export of the shared redaction helpers."""

from __future__ import annotations

from scm_agent.domain.redaction import redact, sanitize_source

__all__ = ["redact", "sanitize_source"]
