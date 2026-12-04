from __future__ import annotations

import pytest

from scm_agent.adapters.github.dry_run import RemoteWriteGuard
from scm_agent.adapters.github.fake import FakeRepositoryHost
from scm_agent.domain.errors import DryRunViolationError


def test_read_operations_delegate() -> None:
    host = FakeRepositoryHost(repositories={"upstream/repo"})
    guard = RemoteWriteGuard(host)
    info = guard.verify_access("upstream", "repo")
    assert info.name == "repo"
    assert guard.recent_commits("upstream", "repo") == ["a" * 40]


def test_write_operations_are_blocked() -> None:
    host = FakeRepositoryHost(repositories={"upstream/repo"})
    guard = RemoteWriteGuard(host)
    operations = [
        lambda: guard.ensure_fork("upstream", "repo"),
        lambda: guard.sync_fork("upstream", "repo"),
        lambda: guard.create_draft_pull_request(
            "upstream",
            "repo",
            title="t",
            body="b",
            head_ref="h",
            base_ref="main",
        ),
        lambda: guard.update_pull_request_body("upstream", "repo", 1, "b"),
        lambda: guard.delete_branch("upstream", "repo", "branch"),
    ]
    for operation in operations:
        with pytest.raises(DryRunViolationError):
            operation()
    assert guard.violations
    assert host.calls == []


def test_guard_reports_violation_code() -> None:
    guard = RemoteWriteGuard(FakeRepositoryHost())
    with pytest.raises(DryRunViolationError) as error:
        guard.sync_fork("upstream", "repo")
    assert error.value.to_dict()["code"] == "dry_run_violation"
