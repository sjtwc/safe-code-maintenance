from __future__ import annotations

import uuid

from scm_agent.adapters.persistence.repositories import SqliteStore
from scm_agent.domain.enums import (
    ArtifactKind,
    CandidateKind,
    DecisionAction,
    GuardrailStatus,
    PullRequestState,
    RiskLevel,
    RunStatus,
    ValidationPhase,
    ValidationStatus,
)
from scm_agent.domain.models import (
    CandidateChange,
    DraftPullRequest,
    GuardrailPolicy,
    HumanDecision,
    MaintenanceRun,
    ProposedChangeSet,
    RepositoryConnection,
    ValidationResult,
    utc_now,
)


def _seed(store: SqliteStore) -> tuple[RepositoryConnection, MaintenanceRun]:
    now = utc_now()
    repo = RepositoryConnection(
        id=str(uuid.uuid4()),
        owner="acme",
        name="demo",
        default_branch="main",
        bot_fork_owner="bot",
        check_commands=["true"],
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
    return repo, run


def test_run_and_candidate_lifecycle(store: SqliteStore) -> None:
    repo, run = _seed(store)
    assert store.find_repository("acme", "demo").id == repo.id  # type: ignore[union-attr]
    assert len(store.list_repositories()) == 1
    assert store.active_run_for_repository(repo.id).id == run.id  # type: ignore[union-attr]
    assert store.count_active_runs() == 1
    assert len(store.list_runs(repository_id=repo.id, status="queued")) == 1

    updated = store.update_run(run.id, status=RunStatus.ANALYZING.value)
    assert updated is not None and updated.status is RunStatus.ANALYZING

    candidate = CandidateChange(
        id=str(uuid.uuid4()),
        run_id=run.id,
        kind=CandidateKind.BUG_FIX,
        target="pytest",
        summary="fix",
        rationale="why",
        confidence=0.5,
        risk=RiskLevel.MEDIUM,
        evidence={"x": 1},
        created_at=utc_now(),
    )
    store.add_candidate(candidate)
    store.select_candidate(run.id, candidate.id, {})
    candidates = store.list_candidates(run.id)
    assert candidates[0].selected is True
    assert candidates[0].evidence == {"x": 1}


def test_change_set_validation_pr_and_decisions(store: SqliteStore) -> None:
    repo, run = _seed(store)
    store.add_change_set(
        ProposedChangeSet(
            id=str(uuid.uuid4()),
            run_id=run.id,
            branch_name="agent/run",
            base_sha="a" * 40,
            head_sha="b" * 40,
            files_changed=1,
            lines_added=1,
            lines_removed=1,
            diff_summary="diff",
            created_at=utc_now(),
        )
    )
    assert store.get_change_set(run.id) is not None
    assert store.update_change_set(run.id, files_changed=2) is not None
    store.add_validation(
        ValidationResult(
            id=str(uuid.uuid4()),
            run_id=run.id,
            phase=ValidationPhase.BASELINE,
            attempt=0,
            status=ValidationStatus.PASSED,
            checks=[{"name": "true"}],
            started_at=utc_now(),
            finished_at=utc_now(),
        )
    )
    assert store.list_validations(run.id)[0].status is ValidationStatus.PASSED
    store.upsert_pull_request(
        DraftPullRequest(
            id=str(uuid.uuid4()),
            run_id=run.id,
            repository_id=repo.id,
            number=3,
            url="https://example.test/pull/3",
            head_ref="bot:agent/run",
            base_ref="main",
            state=PullRequestState.DRAFT,
            is_draft=True,
            created_at=utc_now(),
            updated_at=utc_now(),
        )
    )
    assert store.get_pull_request_for_run(run.id).number == 3  # type: ignore[union-attr]
    store.add_human_decision(
        HumanDecision(
            id=str(uuid.uuid4()),
            run_id=run.id,
            pr_number=3,
            reviewer="alice",
            action=DecisionAction.APPROVED,
            decided_at=utc_now(),
            recorded_at=utc_now(),
        )
    )
    assert store.list_human_decisions(run.id)[0].reviewer == "alice"


def test_guardrails_artifacts_recovery_and_purge(store: SqliteStore) -> None:
    _, run = _seed(store)
    store.add_guardrail_snapshot(
        GuardrailPolicy(
            id=str(uuid.uuid4()),
            run_id=run.id,
            max_files=10,
            max_lines=300,
            allowed_kinds=["bug_fix"],
            protected_paths=[".github/"],
            secret_scan_status=GuardrailStatus.PASSED,
            created_at=utc_now(),
        )
    )
    snapshot = store.get_guardrail_snapshot(run.id)
    assert snapshot is not None
    assert snapshot.max_files == 10
    store.add_artifact(
        artifact_id=str(uuid.uuid4()),
        run_id=run.id,
        kind=ArtifactKind.REPORT.value,
        relative_path="run/report.md",
        sha256="c" * 64,
        size_bytes=3,
    )
    assert store.list_artifacts(run.id)[0]["kind"] == "report"

    stale = store.mark_stale_runs_failed("2999-01-01T00:00:00Z")
    assert stale == [run.id]
    updated = store.get_run(run.id)
    assert updated is not None and updated.status is RunStatus.FAILED
    purged = store.purge_runs_before("2999-01-01T00:00:00Z")
    assert purged == 1
    assert store.get_run(run.id) is None


def test_repository_removal_without_runs(store: SqliteStore) -> None:
    now = utc_now()
    repo = RepositoryConnection(
        id=str(uuid.uuid4()),
        owner="acme",
        name="empty",
        default_branch="main",
        bot_fork_owner="bot",
        created_at=now,
        updated_at=now,
    )
    store.add_repository(repo)
    store.remove_repository(repo.id)
    assert store.get_repository(repo.id) is None
