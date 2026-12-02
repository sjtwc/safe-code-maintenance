from __future__ import annotations

import uuid
from pathlib import Path

from scm_agent.adapters.persistence.scheduling_store import SchedulingStore
from scm_agent.domain.models import (
    DraftPullRequest,
    MaintenanceRun,
    utc_now,
)
from scm_agent.domain.scheduling import (
    AutomationAuditEvent,
    BatchItem,
    BatchItemStatus,
    BatchTrigger,
    GroupMember,
    RepositoryGroup,
    ScheduledBatch,
)
from tests.fixtures.scheduling import add_repository, make_context


def test_group_members_and_schedule_due(tmp_path: Path) -> None:
    ctx = make_context(tmp_path)
    scheduling: SchedulingStore = ctx["scheduling"]  # type: ignore[assignment]
    repo = add_repository(ctx["store"], "acme", "widgets")  # type: ignore[arg-type]
    now = utc_now()
    group = RepositoryGroup(
        id=str(uuid.uuid4()),
        name="nightly",
        created_by="tester",
        created_at=now,
        updated_at=now,
    )
    scheduling.add_group(group)
    scheduling.add_member(
        GroupMember(
            id=str(uuid.uuid4()),
            group_id=group.id,
            repository_id=repo.id,
            created_at=now,
        )
    )
    assert scheduling.find_group_by_name("nightly") is not None
    assert scheduling.list_group_repository_ids(group.id) == [repo.id]

    schedule = ctx["schedules"].create(  # type: ignore[union-attr]
        "nightly-deps",
        recurrence_type=__import__(
            "scm_agent.domain.scheduling", fromlist=["RecurrenceType"]
        ).RecurrenceType.DAILY,
        scope_type=__import__(
            "scm_agent.domain.scheduling", fromlist=["ScopeType"]
        ).ScopeType.GROUP,
        group_id=group.id,
        time_of_day="09:00",
    )
    scheduling.update_schedule(schedule.id, state="enabled", next_run_at="2026-12-03T09:00:00Z")
    due = scheduling.list_due_schedules("2026-12-03T09:00:00Z", limit=10)
    assert [item.id for item in due] == [schedule.id]


def test_batch_items_and_audit(tmp_path: Path) -> None:
    ctx = make_context(tmp_path)
    scheduling: SchedulingStore = ctx["scheduling"]  # type: ignore[assignment]
    repo = add_repository(ctx["store"], "acme", "widgets")  # type: ignore[arg-type]
    schedule = ctx["schedules"].create(  # type: ignore[union-attr]
        "nightly-deps",
        recurrence_type=__import__(
            "scm_agent.domain.scheduling", fromlist=["RecurrenceType"]
        ).RecurrenceType.DAILY,
        scope_type=__import__(
            "scm_agent.domain.scheduling", fromlist=["ScopeType"]
        ).ScopeType.REPOSITORY,
        repository_id=repo.id,
        time_of_day="09:00",
    )
    now = utc_now()
    batch = ScheduledBatch(
        id=str(uuid.uuid4()),
        schedule_id=schedule.id,
        occurrence_at="2026-12-03T09:00:00Z",
        trigger=BatchTrigger.SCHEDULED,
        total_items=1,
        queued_count=1,
        created_at=now,
    )
    item = BatchItem(
        id=str(uuid.uuid4()),
        batch_id=batch.id,
        repository_id=repo.id,
        status=BatchItemStatus.QUEUED,
        created_at=now,
    )
    scheduling.create_batch_with_items(batch, [item])
    assert scheduling.get_batch(batch.id).total_items == 1  # type: ignore[union-attr]
    assert scheduling.list_items(batch.id)[0].repository_id == repo.id
    assert scheduling.count_items_by_status(batch.id) == {"queued": 1}

    event = scheduling.add_automation_event(
        AutomationAuditEvent(
            schedule_id=schedule.id,
            batch_id=batch.id,
            actor_type="system",
            actor_id="tester",
            action="batch.created",
            occurred_at=now,
        )
    )
    assert event.action == "batch.created"
    assert scheduling.list_automation_events(batch_id=batch.id)[0].action == "batch.created"


def test_eligibility_and_lease(tmp_path: Path) -> None:
    ctx = make_context(tmp_path)
    scheduling: SchedulingStore = ctx["scheduling"]  # type: ignore[assignment]
    store = ctx["store"]
    repo = add_repository(store, "acme", "widgets")  # type: ignore[arg-type]
    assert not scheduling.has_active_run(repo.id)
    now = utc_now()
    run = MaintenanceRun(
        id=str(uuid.uuid4()),
        repository_id=repo.id,
        requested_by="tester",
        base_branch="main",
        status="analyzing",
        created_at=now,
        updated_at=now,
    )
    store.create_run(run)  # type: ignore[union-attr]
    assert scheduling.has_active_run(repo.id)
    store.upsert_pull_request(  # type: ignore[union-attr]
        DraftPullRequest(
            id=str(uuid.uuid4()),
            run_id=run.id,
            repository_id=repo.id,
            number=1,
            url="https://example.test/1",
            head_ref="bot:agent",
            base_ref="main",
            state="draft",
            is_draft=True,
            created_at=now,
            updated_at=now,
        )
    )
    assert scheduling.has_open_pull_request(repo.id)

    assert scheduling.acquire_lease("holder-a", ttl_seconds=90, now="2026-12-03T09:00:00Z")
    assert not scheduling.acquire_lease("holder-b", ttl_seconds=90, now="2026-12-03T09:00:30Z")
    assert scheduling.acquire_lease("holder-b", ttl_seconds=90, now="2026-12-03T09:02:00Z")
    scheduling.release_lease("holder-b")
    assert scheduling.get_lease() is None
