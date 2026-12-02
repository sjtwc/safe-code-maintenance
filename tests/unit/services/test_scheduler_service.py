from __future__ import annotations

import uuid
from pathlib import Path

from scm_agent.domain.enums import RunStatus
from scm_agent.domain.models import MaintenanceRun, utc_now
from scm_agent.domain.scheduling import (
    BatchTrigger,
)
from scm_agent.services.scheduler_service import SchedulerService
from tests.fixtures.scheduling import (
    FakeRunService,
    add_repository,
    make_context,
    make_due_schedule,
)


def _scheduler(ctx: dict[str, object]) -> SchedulerService:
    return ctx["scheduler"]  # type: ignore[return-value]


def test_tick_creates_batch_and_executes(tmp_path: Path) -> None:
    ctx = make_context(tmp_path)
    repo = add_repository(ctx["store"], "acme", "a")  # type: ignore[arg-type]
    schedule = make_due_schedule(
        ctx, name="nightly", repository_id=repo.id, next_run_at="2026-12-03T09:00:00Z"
    )
    summary = _scheduler(ctx).tick("2026-12-03T09:00:00Z")
    assert summary["batches_created"] == 1
    batches = ctx["batches"].list_batches()  # type: ignore[union-attr]
    assert len(batches) == 1
    batch = batches[0]
    assert batch.total_items == 1
    finished = ctx["executor"].run_batch(batch.id)  # type: ignore[union-attr]
    assert finished.status.value == "completed"
    assert finished.awaiting_human_count == 1
    item = ctx["batches"].items(batch.id)[0]  # type: ignore[union-attr]
    assert item.status.value == "awaiting_human"
    updated = ctx["scheduling"].get_schedule(schedule.id)  # type: ignore[union-attr]
    assert updated is not None
    assert updated.next_run_at == "2026-12-04T09:00:00Z"


def test_tick_is_idempotent(tmp_path: Path) -> None:
    ctx = make_context(tmp_path)
    repo = add_repository(ctx["store"], "acme", "a")  # type: ignore[arg-type]
    schedule = make_due_schedule(
        ctx, name="nightly", repository_id=repo.id, next_run_at="2026-12-03T09:00:00Z"
    )
    _scheduler(ctx).tick("2026-12-03T09:00:00Z")
    ctx["scheduling"].update_schedule(  # type: ignore[union-attr]
        schedule.id, next_run_at="2026-12-03T09:00:00Z"
    )
    _scheduler(ctx).tick("2026-12-03T09:00:00Z")
    assert len(ctx["batches"].list_batches()) == 1  # type: ignore[union-attr]


def test_missed_occurrence_is_skipped(tmp_path: Path) -> None:
    ctx = make_context(tmp_path)
    repo = add_repository(ctx["store"], "acme", "a")  # type: ignore[arg-type]
    make_due_schedule(
        ctx, name="nightly", repository_id=repo.id, next_run_at="2026-12-03T06:00:00Z"
    )
    summary = _scheduler(ctx).tick("2026-12-03T09:00:00Z")
    assert summary["batches_skipped"] == 1
    batch = ctx["batches"].list_batches()[0]  # type: ignore[union-attr]
    assert batch.status.value == "skipped"
    assert batch.reason_code == "missed_grace_window"
    assert batch.total_items == 0


def test_overlap_is_skipped(tmp_path: Path) -> None:
    ctx = make_context(tmp_path)
    repo = add_repository(ctx["store"], "acme", "a")  # type: ignore[arg-type]
    schedule = make_due_schedule(
        ctx, name="nightly", repository_id=repo.id, next_run_at="2026-12-03T09:00:00Z"
    )
    ctx["batches"].create_batch(  # type: ignore[union-attr]
        schedule,
        repository_ids=[repo.id],
        trigger=BatchTrigger.SCHEDULED,
        occurrence_at="2026-12-03T08:00:00Z",
    )
    summary = _scheduler(ctx).tick("2026-12-03T09:00:00Z")
    assert summary["batches_skipped"] == 1
    batches = ctx["batches"].list_batches()  # type: ignore[union-attr]
    assert any(batch.reason_code == "previous_occurrence_running" for batch in batches)


def test_group_batch_failure_isolation(tmp_path: Path) -> None:
    ctx = make_context(tmp_path)
    repo_a = add_repository(ctx["store"], "acme", "a")  # type: ignore[arg-type]
    repo_b = add_repository(ctx["store"], "acme", "b")  # type: ignore[arg-type]
    group = ctx["groups"].create("nightly", [repo_a.id, repo_b.id])  # type: ignore[union-attr]
    make_due_schedule(
        ctx, name="nightly-deps", group_id=group.id, next_run_at="2026-12-03T09:00:00Z"
    )
    _scheduler(ctx).tick("2026-12-03T09:00:00Z")
    batch = ctx["batches"].list_batches()[0]  # type: ignore[union-attr]
    assert batch.total_items == 2
    runs: FakeRunService = ctx["runs"]  # type: ignore[assignment]
    runs.outcomes[repo_b.id] = (RunStatus.FAILED, "validation_failed", "checks failed")
    finished = ctx["executor"].run_batch(batch.id)  # type: ignore[union-attr]
    assert finished.status.value == "partial"
    statuses = {item.repository_id: item.status.value for item in ctx["batches"].items(batch.id)}  # type: ignore[union-attr]
    assert statuses[repo_a.id] == "awaiting_human"
    assert statuses[repo_b.id] == "failed"


def test_eligibility_active_run_skips(tmp_path: Path) -> None:
    ctx = make_context(tmp_path)
    repo = add_repository(ctx["store"], "acme", "a")  # type: ignore[arg-type]
    now = utc_now()
    ctx["store"].create_run(  # type: ignore[union-attr]
        MaintenanceRun(
            id=str(uuid.uuid4()),
            repository_id=repo.id,
            requested_by="tester",
            base_branch="main",
            status="analyzing",
            created_at=now,
            updated_at=now,
        )
    )
    make_due_schedule(
        ctx, name="nightly", repository_id=repo.id, next_run_at="2026-12-03T09:00:00Z"
    )
    _scheduler(ctx).tick("2026-12-03T09:00:00Z")
    batch = ctx["batches"].list_batches()[0]  # type: ignore[union-attr]
    finished = ctx["executor"].run_batch(batch.id)  # type: ignore[union-attr]
    assert finished.status.value == "skipped"
    item = ctx["batches"].items(batch.id)[0]  # type: ignore[union-attr]
    assert item.status.value == "skipped"
    assert item.reason_code == "active_run"


def test_lease_held_prevents_tick(tmp_path: Path) -> None:
    ctx = make_context(tmp_path)
    repo = add_repository(ctx["store"], "acme", "a")  # type: ignore[arg-type]
    make_due_schedule(
        ctx, name="nightly", repository_id=repo.id, next_run_at="2026-12-03T09:00:00Z"
    )
    ctx["scheduling"].acquire_lease(  # type: ignore[union-attr]
        "other-holder", ttl_seconds=90, now="2026-12-03T09:00:00Z"
    )
    summary = _scheduler(ctx).tick("2026-12-03T09:00:00Z")
    assert summary["lease_held"] is True
    assert summary["batches_created"] == 0


def test_run_now_does_not_change_next_run(tmp_path: Path) -> None:
    ctx = make_context(tmp_path)
    repo = add_repository(ctx["store"], "acme", "a")  # type: ignore[arg-type]
    schedule = make_due_schedule(
        ctx, name="nightly", repository_id=repo.id, next_run_at="2026-12-04T09:00:00Z"
    )
    batch = _scheduler(ctx).run_now(schedule.id)
    assert batch.trigger.value == "manual"
    assert batch.status.value == "completed"
    updated = ctx["scheduling"].get_schedule(schedule.id)  # type: ignore[union-attr]
    assert updated is not None
    assert updated.next_run_at == "2026-12-04T09:00:00Z"


def test_empty_group_batch_is_skipped(tmp_path: Path) -> None:
    ctx = make_context(tmp_path)
    repo = add_repository(ctx["store"], "acme", "a")  # type: ignore[arg-type]
    group = ctx["groups"].create("nightly", [repo.id])  # type: ignore[union-attr]
    ctx["groups"].update("nightly", remove_repository_ids=[repo.id])  # type: ignore[union-attr]
    make_due_schedule(
        ctx, name="nightly-deps", group_id=group.id, next_run_at="2026-12-03T09:00:00Z"
    )
    summary = _scheduler(ctx).tick("2026-12-03T09:00:00Z")
    assert summary["batches_skipped"] == 1
    batch = ctx["batches"].list_batches()[0]  # type: ignore[union-attr]
    assert batch.reason_code == "empty_group"
