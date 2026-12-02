from __future__ import annotations

import re
from pathlib import Path
from typing import Any

_PATTERNS = {
    "aws_access_key": re.compile(r"AKIA[0-9A-Z]{16}"),
    "github_token": re.compile(r"gh[pousr]_[A-Za-z0-9_]{20,}"),
    "openai_key": re.compile(r"sk-[A-Za-z0-9_-]{16,}"),
    "private_key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    "generic_secret": re.compile(
        r"(?i)(?:api[_-]?key|secret|password|token)\s*[:=]\s*['\"][^'\"]{8,}['\"]"
    ),
}


class DetectSecretsScanner:
    """Scans candidate files with detect-secrets and a conservative regex fallback."""

    def scan(self, workspace: Path, paths: list[str]) -> list[str]:
        findings: list[str] = []
        findings.extend(self._scan_detect_secrets(workspace, paths))
        for relative in paths:
            path = workspace / relative
            if not path.is_file():
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for name, pattern in _PATTERNS.items():
                if pattern.search(text):
                    findings.append(f"{relative}:{name}")
        return sorted(set(findings))

    @staticmethod
    def _scan_detect_secrets(workspace: Path, paths: list[str]) -> list[str]:
        try:
            from detect_secrets.core.secrets_collection import SecretsCollection
            from detect_secrets.settings import transient_settings
        except Exception:  # pragma: no cover - optional dependency
            return []
        collection = SecretsCollection()
        with transient_settings(
            {
                "plugins": [
                    {"name": "Base64HighEntropyString", "limit": 4.5},
                    {"name": "HexHighEntropyString", "limit": 3.0},
                    {"name": "KeywordDetector"},
                    {"name": "AWSKeyDetector"},
                    {"name": "PrivateKeyDetector"},
                ]
            }
        ):
            for relative in paths:
                path = workspace / relative
                if path.is_file():
                    collection.scan_file(str(path))
        findings: list[str] = []
        data: dict[str, Any] = collection.data
        for filename, secrets in data.items():
            for secret in secrets:
                findings.append(f"{filename}:{secret.type}")
        return findings
