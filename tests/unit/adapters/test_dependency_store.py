from __future__ import annotations

import uuid

from scm_agent.adapters.persistence.dependency_store import DependencyStore
from scm_agent.adapters.persistence.repositories import SqliteStore
from scm_agent.domain.dependencies import DependencyChange, DependencySnapshot
from scm_agent.domain.enums import (
    CandidateKind,
    ChangeReason,
    ChurnClass,
    DependencyKind,
    DependencyManager,
    RiskLevel,
    UpgradeOutcome,
)
from scm_agent.domain.models import (
    CandidateChange,
    MaintenanceRun,
    RepositoryConnection,
    utc_now,
)


def seed(store: SqliteStore) -> tuple[MaintenanceRun, CandidateChange]:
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
        branch_name="agent/run-test",
    )
    store.create_run(run)
    candidate = CandidateChange(
        id=str(uuid.uuid4()),
        run_id=run.id,
        kind=CandidateKind.DEPENDENCY_UPGRADE,
        target="requests==2.32.0",
        summary="Upgrade requests",
        rationale="Newer release",
        confidence=0.8,
        risk=RiskLevel.LOW,
        created_at=now,
    )
    store.add_candidate(candidate)
    return run, candidate


def snapshot(run: MaintenanceRun, candidate: CandidateChange) -> DependencySnapshot:
    return DependencySnapshot(
        id=str(uuid.uuid4()),
        run_id=run.id,
        candidate_id=candidate.id,
        manager=DependencyManager.UV,
        tool_version="uv 0.9.0",
        lockfile_format_version="1",
        manifest_path="pyproject.toml",
        lockfile_path="uv.lock",
        package_count=2,
        before_graph={"packages": []},
        after_graph=None,
        created_at=utc_now(),
    )


def test_store_round_trip(store: SqliteStore) -> None:
    run, candidate = seed(store)
    dependencies = DependencyStore(store.factory)
    original = snapshot(run, candidate)
    dependencies.add_snapshot(original)

    fetched = dependencies.get_snapshot(run.id)
    assert fetched is not None
    assert fetched.id == original.id
    assert fetched.after_graph is None

    updated = dependencies.update_snapshot(
        run.id, after_graph={"packages": [{"name": "requests"}]}, package_count=3
    )
    assert updated is not None
    assert updated.package_count == 3
    assert updated.after_graph == {"packages": [{"name": "requests"}]}

    change = DependencyChange(
        id=str(uuid.uuid4()),
        snapshot_id=original.id,
        package="requests",
        kind=DependencyKind.DIRECT,
        old_version="2.31.0",
        new_version="2.32.0",
        source="registry",
        reason=ChangeReason.OUTDATED,
        risk=RiskLevel.LOW,
        chain=["requests"],
        churn_class=ChurnClass.TARGET,
        outcome=UpgradeOutcome.SELECTED,
        created_at=utc_now(),
    )
    dependencies.add_changes([change])
    changes = dependencies.list_changes(original.id)
    assert len(changes) == 1
    assert changes[0].package == "requests"
    assert changes[0].chain == ["requests"]


def test_add_changes_short_circuits_empty(store: SqliteStore) -> None:
    _, _ = seed(store)
    dependencies = DependencyStore(store.factory)
    dependencies.add_changes([])
