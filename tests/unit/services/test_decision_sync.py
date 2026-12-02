from __future__ import annotations

import uuid

from scm_agent.adapters.github.fake import FakeRepositoryHost
from scm_agent.adapters.persistence.repositories import SqliteStore
from scm_agent.domain.enums import PullRequestState, RunOutcome, RunStatus
from scm_agent.domain.models import (
    DraftPullRequest,
    MaintenanceRun,
    PullRequestInfo,
    RepositoryConnection,
    ReviewInfo,
    utc_now,
)
from scm_agent.services.audit_service import AuditService
from scm_agent.services.decision_sync_service import DecisionSyncService


def test_sync_records_reviews_and_completes_on_merge(store: SqliteStore) -> None:
    now = utc_now()
    repo = RepositoryConnection(
        id=str(uuid.uuid4()),
        owner="upstream",
        name="repo",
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
        status=RunStatus.AWAITING_HUMAN,
        created_at=now,
        updated_at=now,
    )
    store.create_run(run)
    store.upsert_pull_request(
        DraftPullRequest(
            id=str(uuid.uuid4()),
            run_id=run.id,
            repository_id=repo.id,
            number=1,
            url="https://example.test/pull/1",
            head_ref="bot:agent/run",
            base_ref="main",
            state=PullRequestState.DRAFT,
            is_draft=True,
            created_at=now,
            updated_at=now,
        )
    )
    host = FakeRepositoryHost()
    host.prs[1] = PullRequestInfo(
        number=1,
        url="https://example.test/pull/1",
        head_ref="agent/run",
        base_ref="main",
        state=PullRequestState.DRAFT,
        is_draft=True,
    )
    host.reviews[1] = [ReviewInfo(reviewer="alice", state="APPROVED")]
    service = DecisionSyncService(store, host, AuditService(store))

    synced = service.sync(run)
    decisions = store.list_human_decisions(run.id)
    assert len(decisions) == 1
    assert decisions[0].action.value == "approved"
    assert synced.status is RunStatus.AWAITING_HUMAN

    host.mark_merged(1)
    completed = service.sync(synced)
    assert completed.status is RunStatus.COMPLETED
    assert completed.outcome is RunOutcome.MERGED
    actions = [event.action for event in store.list_audit_events(run.id)]
    assert "human.merged" in actions
    assert "run.completed" in actions
