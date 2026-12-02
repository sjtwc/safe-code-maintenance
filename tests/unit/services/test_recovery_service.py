from __future__ import annotations

import uuid
from pathlib import Path

from scm_agent.adapters.persistence.repositories import SqliteStore
from scm_agent.domain.enums import RunStatus
from scm_agent.domain.models import MaintenanceRun, RepositoryConnection
from scm_agent.services.audit_service import AuditService
from scm_agent.services.recovery_service import RecoveryService


def test_recovery_marks_stale_runs_failed(store: SqliteStore, tmp_path: Path) -> None:
    old = "2000-01-01T00:00:00Z"
    repo = RepositoryConnection(
        id=str(uuid.uuid4()),
        owner="acme",
        name="demo",
        default_branch="main",
        bot_fork_owner="bot",
        created_at=old,
        updated_at=old,
    )
    store.add_repository(repo)
    run = MaintenanceRun(
        id=str(uuid.uuid4()),
        repository_id=repo.id,
        requested_by="tester",
        base_branch="main",
        created_at=old,
        updated_at=old,
    )
    store.create_run(run)
    workspace = tmp_path / "workspaces" / run.id
    workspace.mkdir(parents=True)
    (workspace / "file.txt").write_text("x", encoding="utf-8")

    recovered = RecoveryService(store, AuditService(store), tmp_path / "workspaces").recover(
        stale_minutes=0
    )

    assert recovered == [run.id]
    updated = store.get_run(run.id)
    assert updated is not None
    assert updated.status is RunStatus.FAILED
    assert updated.error_code == "stale_run"
    assert not workspace.exists()
