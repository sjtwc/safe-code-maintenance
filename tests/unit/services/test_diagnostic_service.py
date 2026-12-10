from __future__ import annotations

import uuid
from pathlib import Path

from scm_agent.domain.enums import DiagnosticStatus
from scm_agent.domain.models import utc_now
from scm_agent.domain.scheduling import GroupMember, RepositoryGroup
from tests.fixtures.diagnostics import (
    add_registered_repository,
    blocked_files,
    build_diagnostic_service,
    make_diagnostic_repo,
    ready_files,
)


def test_ready_unregistered_repository_is_read_only(tmp_path: Path) -> None:
    upstream = make_diagnostic_repo(tmp_path, ready_files(), name="upstream")
    service, store, diagnostic_store, _scheduling, host = build_diagnostic_service(
        tmp_path, upstream
    )
    report = service.diagnose_repository("upstream", "repo")

    assert report.status is DiagnosticStatus.READY
    assert report.registered is False
    assert store.find_repository("upstream", "repo") is None
    assert host.calls and all(
        name not in {"ensure_fork", "sync_fork", "create_draft_pull_request"}
        for name, _args in host.calls
    )
    run = diagnostic_store.get_run(report.diagnostic_id)
    assert run is not None and run.status is DiagnosticStatus.READY
    actions = [
        event["action"] for event in diagnostic_store.list_audit_events(report.diagnostic_id)
    ]
    assert actions == ["diagnostic.started", "diagnostic.completed"]
    assert not list((tmp_path / "workspaces").glob("*"))


def test_no_checks_repository_is_blocked(tmp_path: Path) -> None:
    upstream = make_diagnostic_repo(tmp_path, blocked_files(), name="upstream")
    service, _store, _diagnostic_store, _scheduling, _host = build_diagnostic_service(
        tmp_path, upstream
    )
    report = service.diagnose_repository("upstream", "repo")
    assert report.status is DiagnosticStatus.BLOCKED
    failing = [check for check in report.checks if check.status.value == "fail"]
    assert any(check.id == "checks" for check in failing)
    assert report.next_actions


def test_registered_repository_is_reported(tmp_path: Path) -> None:
    upstream = make_diagnostic_repo(tmp_path, ready_files(), name="upstream")
    service, store, _diagnostic_store, _scheduling, _host = build_diagnostic_service(
        tmp_path, upstream
    )
    repo = add_registered_repository(store)
    report = service.diagnose_repository("upstream", "repo")
    assert report.registered is True
    assert report.status is DiagnosticStatus.READY
    assert store.find_repository("upstream", "repo") is not None
    assert repo.id


def test_group_summary_isolates_inactive_repository(tmp_path: Path) -> None:
    upstream = make_diagnostic_repo(tmp_path, ready_files(), name="upstream")
    service, store, _diagnostic_store, scheduling, _host = build_diagnostic_service(
        tmp_path, upstream
    )
    ready = add_registered_repository(store)
    inactive = add_registered_repository(store, name="inactive", is_active=False)
    now = utc_now()
    group = RepositoryGroup(
        id=str(uuid.uuid4()),
        name="fleet",
        description="",
        is_active=True,
        created_by="tester",
        created_at=now,
        updated_at=now,
    )
    scheduling.add_group(group)
    for repo in (ready, inactive):
        scheduling.add_member(
            GroupMember(
                id=str(uuid.uuid4()),
                group_id=group.id,
                repository_id=repo.id,
                created_at=now,
            )
        )
    summary = service.diagnose_group(group.id)
    assert summary.counts["total"] == 2
    assert summary.counts["ready"] == 1
    assert summary.counts["unavailable"] == 1
    assert summary.status is DiagnosticStatus.READY_WITH_WARNINGS
    assert {report.name for report in summary.reports} == {"repo", "inactive"}
