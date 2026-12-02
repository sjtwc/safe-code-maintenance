from __future__ import annotations

import uuid

from scm_agent.adapters.persistence.repositories import SqliteStore
from scm_agent.domain.enums import ActorType
from scm_agent.domain.models import MaintenanceRun, RepositoryConnection, utc_now
from scm_agent.services.audit_service import AuditService


def _seed_run(store: SqliteStore) -> MaintenanceRun:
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


def test_audit_sequence_is_monotonic(store: SqliteStore) -> None:
    run = _seed_run(store)
    audit = AuditService(store)
    first = audit.record(run.id, "run.created")
    second = audit.record(run.id, "access.verified", actor_type=ActorType.SYSTEM)
    assert first.seq == 1
    assert second.seq == 2
    assert [event.action for event in audit.list(run.id)] == [
        "run.created",
        "access.verified",
    ]


def test_audit_redacts_details(store: SqliteStore) -> None:
    run = _seed_run(store)
    event = AuditService(store).record(
        run.id, "secret.test", details={"token": "ghp_abcdefghijklmnopqrstuvwxyz0123456789"}
    )
    assert "REDACTED" in event.details["token"] or "ghp_" not in event.details["token"]
