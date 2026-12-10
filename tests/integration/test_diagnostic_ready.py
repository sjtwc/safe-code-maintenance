from __future__ import annotations

import subprocess
from pathlib import Path

from scm_agent.domain.enums import DiagnosticStatus
from tests.fixtures.diagnostics import build_diagnostic_service, make_diagnostic_repo, ready_files


def _head(repo: Path) -> str:
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True
    ).stdout.strip()


def test_ready_repository_is_read_only(tmp_path: Path) -> None:
    upstream = make_diagnostic_repo(tmp_path, ready_files(), name="upstream")
    head = _head(upstream)
    service, store, diagnostic_store, _scheduling, host = build_diagnostic_service(
        tmp_path, upstream
    )
    report = service.diagnose_repository("upstream", "repo", save=True)

    assert report.status is DiagnosticStatus.READY
    assert report.remote_side_effects is False
    assert store.find_repository("upstream", "repo") is None
    assert _head(upstream) == head
    called = {name for name, _args in host.calls}
    assert "ensure_fork" not in called
    assert "sync_fork" not in called
    assert "create_draft_pull_request" not in called
    assert not list((tmp_path / "workspaces").glob("*"))
    assert diagnostic_store.get_run(report.diagnostic_id) is not None
    assert (
        tmp_path / "artifacts" / "diagnostics" / report.diagnostic_id / "diagnostic-report.md"
    ).is_file()


def test_write_capable_host_still_performs_no_writes(tmp_path: Path) -> None:
    upstream = make_diagnostic_repo(tmp_path, ready_files(), name="upstream")
    service, _store, _diagnostic_store, _scheduling, host = build_diagnostic_service(
        tmp_path, upstream
    )
    host.writable_upstream = True
    report = service.diagnose_repository("upstream", "repo")
    assert report.status is DiagnosticStatus.READY
    assert all(
        name
        not in {
            "ensure_fork",
            "sync_fork",
            "create_draft_pull_request",
            "update_pull_request_body",
            "delete_branch",
        }
        for name, _args in host.calls
    )
