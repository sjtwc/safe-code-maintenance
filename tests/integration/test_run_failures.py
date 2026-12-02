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
