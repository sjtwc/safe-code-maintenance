from __future__ import annotations

import uuid
from pathlib import Path

from scm_agent.adapters.persistence.repositories import SqliteStore
from scm_agent.config import Settings
from scm_agent.domain.enums import CandidateKind, GuardrailStatus
from scm_agent.domain.models import MaintenanceRun, RepositoryConnection, utc_now
from scm_agent.services.guardrail_service import GuardrailService


def _seed(store: SqliteStore) -> MaintenanceRun:
    now = utc_now()
    repo = RepositoryConnection(
        id=str(uuid.uuid4()),
        owner="acme",
        name="demo",
        default_branch="main",
        bot_fork_owner="bot",
        created_at=now,
        updated_at=now,
    )
    store.add_repository(repo)
    run = MaintenanceRun(
        id=str(uuid.uuid4()),
        repository_id=repo.id,
        requested_by="tester",
        base_branch="main",
        created_at=now,
        updated_at=now,
    )
    store.create_run(run)
    return run


def test_guardrail_service_blocks_secret(
    store: SqliteStore, settings: Settings, tmp_path: Path
) -> None:
    run = _seed(store)
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    (workspace / "secret.py").write_text(
        'TOKEN = "ghp_abcdefghijklmnopqrstuvwxyz0123456789"\n', encoding="utf-8"
    )
    service = GuardrailService(store, settings)
    result = service.evaluate(
        run_id=run.id,
        kind=CandidateKind.BUG_FIX,
        workspace=workspace,
        changed_files=["secret.py"],
        lines_added=1,
        lines_removed=0,
    )
    assert not result.passed
    assert any("secret" in violation for violation in result.violations)
    snapshot = store.get_guardrail_snapshot(run.id)
    assert snapshot is not None
    assert snapshot.secret_scan_status is GuardrailStatus.BLOCKED

    again = service.evaluate(
        run_id=run.id,
        kind=CandidateKind.BUG_FIX,
        workspace=workspace,
        changed_files=["secret.py"],
        lines_added=1,
        lines_removed=0,
    )
    assert not again.passed
