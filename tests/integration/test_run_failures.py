from __future__ import annotations

import uuid
from pathlib import Path

import pytest

from scm_agent.domain.enums import RunStatus
from scm_agent.domain.errors import ConcurrentRunError
from scm_agent.domain.models import MaintenanceRun, utc_now
from tests.fixtures.fakes import FakeModelClient
from tests.integration.test_run_happy_path import _build_service


class EmptyAnalyzer:
    def find_candidates(self, run_id: str, workspace: Path) -> list[object]:
        return []


def test_no_candidate_abandons(tmp_path: Path) -> None:
    service, store, _host, *_ = _build_service(
        tmp_path, verify_sequences=[[True]], dependency_analyzer=EmptyAnalyzer()
    )
    repo = service._test_repo  # type: ignore[attr-defined]
    run = service.start(repo, goal="deps")
    assert run.status is RunStatus.ABANDONED
    assert store.get_pull_request_for_run(run.id) is None
    actions = [event.action for event in store.list_audit_events(run.id)]
    assert "no_candidate" in actions


def test_guardrail_block_abandons(tmp_path: Path) -> None:
    service, store, _host, *_ = _build_service(
        tmp_path,
        verify_sequences=[[True], [True]],
        settings_overrides={"protected_paths_raw": "requirements.txt"},
    )
    repo = service._test_repo  # type: ignore[attr-defined]
    run = service.start(repo, goal="deps")
    assert run.status is RunStatus.ABANDONED
    assert store.get_pull_request_for_run(run.id) is None
    actions = [event.action for event in store.list_audit_events(run.id)]
    assert "guardrail.blocked" in actions


def test_validation_failure_fails_run(tmp_path: Path) -> None:
    service, store, _host, *_ = _build_service(tmp_path, verify_sequences=[[True], [False]])
    repo = service._test_repo  # type: ignore[attr-defined]
    run = service.start(repo, goal="deps")
    assert run.status is RunStatus.FAILED
    assert run.error_code == "validation_failed"
    assert store.get_pull_request_for_run(run.id) is None


def test_concurrent_run_is_rejected(tmp_path: Path) -> None:
    service, _store, _host, *_ = _build_service(tmp_path, verify_sequences=[[True], [True]])
    repo = service._test_repo  # type: ignore[attr-defined]
    first = service.start(repo, goal="deps")
    assert first.status is RunStatus.AWAITING_HUMAN
    with pytest.raises(ConcurrentRunError):
        service.start(repo, goal="deps")


def test_cancel_active_run(tmp_path: Path) -> None:
    service, store, _host, *_ = _build_service(tmp_path, verify_sequences=[[True], [True]])
    repo = service._test_repo  # type: ignore[attr-defined]
    now = utc_now()
    run = MaintenanceRun(
        id=str(uuid.uuid4()),
        repository_id=repo.id,
        requested_by="tester",
        base_branch="main",
        status=RunStatus.ANALYZING,
        created_at=now,
        updated_at=now,
    )
    store.create_run(run)
    cancelled = service.cancel(run.id)
    assert cancelled.status is RunStatus.ABANDONED


def test_bug_fix_repair_attempt(tmp_path: Path) -> None:
    model = FakeModelClient(files={"src/example.py": "VALUE = 2\n"})
    service, store, _host, *_ = _build_service(
        tmp_path,
        verify_sequences=[[False], [False], [True]],
        model=model,
    )
    repo = service._test_repo  # type: ignore[attr-defined]
    run = service.start(repo, goal="bug")
    assert run.status is RunStatus.AWAITING_HUMAN
    assert len(model.calls) == 2
    actions = [event.action for event in store.list_audit_events(run.id)]
    assert "validation.retried" in actions


def test_dry_run_no_candidate_completes_with_report(tmp_path: Path) -> None:
    from scm_agent.domain.enums import DryRunOutcome, RunMode

    service, store, _host, *_ = _build_service(
        tmp_path, verify_sequences=[[True]], dependency_analyzer=EmptyAnalyzer()
    )
    repo = service._test_repo  # type: ignore[attr-defined]
    run = service.start(repo, goal="deps", mode=RunMode.DRY_RUN)
    assert run.status is RunStatus.COMPLETED
    assert run.analysis_outcome is DryRunOutcome.NO_CANDIDATE
    assert store.get_pull_request_for_run(run.id) is None
    assert service.report(run.id)["dry_run_report"]["outcome"] == "no_candidate"


def test_dry_run_guardrail_block_completes_with_report(tmp_path: Path) -> None:
    from scm_agent.domain.enums import DryRunOutcome, RunMode

    service, _store, _host, *_ = _build_service(
        tmp_path,
        verify_sequences=[[True], [True]],
        settings_overrides={"protected_paths_raw": "requirements.txt"},
    )
    repo = service._test_repo  # type: ignore[attr-defined]
    run = service.start(repo, goal="deps", mode=RunMode.DRY_RUN)
    assert run.status is RunStatus.COMPLETED
    assert run.analysis_outcome is DryRunOutcome.GUARDRAIL_BLOCKED
    assert service.report(run.id)["dry_run_report"]["outcome"] == "guardrail_blocked"


def test_dry_run_validation_failure_completes_with_report(tmp_path: Path) -> None:
    from scm_agent.domain.enums import DryRunOutcome, RunMode

    service, _store, _host, *_ = _build_service(tmp_path, verify_sequences=[[True], [False]])
    repo = service._test_repo  # type: ignore[attr-defined]
    run = service.start(repo, goal="deps", mode=RunMode.DRY_RUN)
    assert run.status is RunStatus.COMPLETED
    assert run.analysis_outcome is DryRunOutcome.VALIDATION_FAILED
    assert service.report(run.id)["dry_run_report"]["outcome"] == "validation_failed"


def test_cancel_dry_run_records_interruption(tmp_path: Path) -> None:
    from scm_agent.domain.enums import DryRunOutcome, RunMode

    service, store, _host, *_ = _build_service(tmp_path, verify_sequences=[[True], [True]])
    repo = service._test_repo  # type: ignore[attr-defined]
    now = utc_now()
    run = MaintenanceRun(
        id=str(uuid.uuid4()),
        repository_id=repo.id,
        requested_by="tester",
        base_branch="main",
        status=RunStatus.ANALYZING,
        mode=RunMode.DRY_RUN,
        created_at=now,
        updated_at=now,
    )
    store.create_run(run)
    cancelled = service.cancel(run.id)
    assert cancelled.status is RunStatus.ABANDONED
    assert cancelled.analysis_outcome is DryRunOutcome.INTERRUPTED
    assert store.get_pull_request_for_run(run.id) is None


def test_recovery_marks_dry_run_interrupted(tmp_path: Path) -> None:
    from scm_agent.domain.enums import DryRunOutcome, RunMode
    from scm_agent.services.audit_service import AuditService
    from scm_agent.services.recovery_service import RecoveryService

    service, store, _host, *_ = _build_service(tmp_path, verify_sequences=[[True], [True]])
    repo = service._test_repo  # type: ignore[attr-defined]
    run = MaintenanceRun(
        id=str(uuid.uuid4()),
        repository_id=repo.id,
        requested_by="tester",
        base_branch="main",
        status=RunStatus.ANALYZING,
        mode=RunMode.DRY_RUN,
        created_at="2026-01-01T00:00:00Z",
        updated_at="2026-01-01T00:00:00Z",
    )
    store.create_run(run)
    recovery = RecoveryService(store, AuditService(store), tmp_path / "workspaces")
    recovered = recovery.recover(stale_minutes=1)
    assert run.id in recovered
    refreshed = store.get_run(run.id)
    assert refreshed is not None
    assert refreshed.status is RunStatus.FAILED
    assert refreshed.analysis_outcome is DryRunOutcome.INTERRUPTED
    actions = [event.action for event in store.list_audit_events(run.id)]
    assert "dry_run.interrupted" in actions
