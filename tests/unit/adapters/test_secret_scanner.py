from __future__ import annotations

from pathlib import Path

from scm_agent.adapters.secrets.scanner import DetectSecretsScanner


def test_secret_scanner_finds_github_token(tmp_path: Path) -> None:
    workspace = tmp_path / "repo"
    workspace.mkdir()
    (workspace / "config.py").write_text(
        'TOKEN = "ghp_abcdefghijklmnopqrstuvwxyz0123456789"\n', encoding="utf-8"
    )
    findings = DetectSecretsScanner().scan(workspace, ["config.py"])
    assert findings


def test_secret_scanner_ignores_clean_file(tmp_path: Path) -> None:
    workspace = tmp_path / "repo"
    workspace.mkdir()
    (workspace / "config.py").write_text("VALUE = 1\n", encoding="utf-8")
    assert DetectSecretsScanner().scan(workspace, ["config.py"]) == []
