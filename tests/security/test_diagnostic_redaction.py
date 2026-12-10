from __future__ import annotations

from pathlib import Path

from scm_agent.services.diagnostic_report import render_repository, repository_payload
from tests.fixtures.diagnostics import build_diagnostic_service, make_diagnostic_repo, secret_files


def test_diagnostic_reports_and_artifacts_are_redacted(tmp_path: Path) -> None:
    upstream = make_diagnostic_repo(tmp_path, secret_files(), name="upstream")
    service, _store, _diagnostic_store, _scheduling, _host = build_diagnostic_service(
        tmp_path, upstream
    )
    report = service.diagnose_repository("upstream", "repo", save=True)
    payload = str(repository_payload(report))
    rendered = render_repository(report)
    saved = (
        tmp_path / "artifacts" / "diagnostics" / report.diagnostic_id / "diagnostic-report.md"
    ).read_text(encoding="utf-8")
    saved_json = (
        tmp_path / "artifacts" / "diagnostics" / report.diagnostic_id / "diagnostic-report.json"
    ).read_text(encoding="utf-8")

    for value in (payload, rendered, saved, saved_json):
        assert "ghp_" not in value
        assert "abcdefghijklmnopqrstuvwxyz" not in value
    assert "github_token" in payload
