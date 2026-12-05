"""Redaction for lockfile sources and dependency-tool output."""

from __future__ import annotations

import re

_CREDENTIAL_URL = re.compile(r"(?P<scheme>https?://)(?P<userinfo>[^/@\s]+)@", re.IGNORECASE)
_QUERY_SECRET = re.compile(
    r"(?P<key>[?&](?:token|access_token|api_key|apikey|password|secret)=)(?P<value>[^&\s]+)",
    re.IGNORECASE,
)
_KNOWN_TOKEN = re.compile(
    r"\b(?:ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|pypi-[A-Za-z0-9_-]{20,})\b"
)
_BEARER = re.compile(r"(?P<prefix>Bearer\s+)(?P<token>[A-Za-z0-9._~+/-]+=*)", re.IGNORECASE)


def redact(text: str) -> str:
    """Remove credentials, tokens, and secret query values from text."""

    redacted = _CREDENTIAL_URL.sub(r"\g<scheme>***@", text)
    redacted = _QUERY_SECRET.sub(r"\g<key>***", redacted)
    redacted = _KNOWN_TOKEN.sub("***", redacted)
    return _BEARER.sub(r"\g<prefix>***", redacted)


def sanitize_source(value: str) -> str:
    """Return a shareable source label for storage and reports."""

    if not value:
        return "registry"
    if value in {"registry", "editable", "virtual", "path", "git", "directory"}:
        return value
    return redact(value).strip()
