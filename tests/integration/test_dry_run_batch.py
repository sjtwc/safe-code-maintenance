from __future__ import annotations

from pathlib import Path

from scm_agent.domain.enums import RunMode, RunStatus
from scm_agent.domain.scheduling import (
    BatchItemStatus,
    BatchTrigger,
    RecurrenceType,
    ScopeType,
)
from scm_agent.services.batch_service import BatchService
from scm_agent.services.schedule_service import ScheduleService
from tests.fixtures.scheduling import add_repository, make_context, make_due_schedule


def test_scheduled_dry_run_propagates_mode_and_creates_no_pr(tmp_path: Path) -> None:
    ctx = make_context(tmp_path)
    repo = add_repository(ctx["store"], "acme", "a")  # type: ignore[arg-type]
    ctx["runs"].outcomes[repo.id] = RunStatus.COMPLETED  # type: ignore[union-attr]
    make_due_schedule(
        ctx,
        name="nightly-dry",
        repository_id=repo.id,
        next_run_at="2026-12-05T09:00:00Z",
        mode=RunMode.DRY_RUN,
    )
    summary = ctx["scheduler"].tick("2026-12-05T09:00:00Z")  # type: ignore[union-attr]
    assert summary["batches_created"] == 1
    batch = ctx["batches"].list_batches()[0]  # type: ignore[union-attr]
    assert batch.mode is RunMode.DRY_RUN
    finished = ctx["executor"].run_batch(batch.id)  # type: ignore[union-attr]
    assert finished.mode is RunMode.DRY_RUN
    item = ctx["batches"].items(batch.id)[0]  # type: ignore[union-attr]
    assert item.status is BatchItemStatus.SUCCEEDED
    assert finished.analyzed_count == 1
    run = ctx["store"].get_run(item.run_id)  # type: ignore[union-attr]
    assert run is not None and run.mode is RunMode.DRY_RUN
    assert ctx["store"].get_pull_request_for_run(item.run_id) is None  # type: ignore[union-attr]


def test_dry_run_batch_counts_no_candidate_and_guardrail_blocked(tmp_path: Path) -> None:
    ctx = make_context(tmp_path)
    batch_service = ctx["batches"]
    schedule_service = ctx["schedules"]
    assert isinstance(batch_service, BatchService)
    assert isinstance(schedule_service, ScheduleService)
    repos = [add_repository(ctx["store"], "acme", name) for name in ("a", "b", "c")]
    schedule = schedule_service.create(
        "eval",
        recurrence_type=RecurrenceType.DAILY,
        scope_type=ScopeType.REPOSITORY,
        repository_id=repos[0].id,
        time_of_day="09:00",
        mode=RunMode.DRY_RUN,
    )
    batch = batch_service.create_batch(
        schedule,
        repository_ids=[repo.id for repo in repos],
        trigger=BatchTrigger.MANUAL,
        mode=RunMode.DRY_RUN,
    )
    items = batch_service.items(batch.id)
    batch_service.update_item(items[0].id, status=BatchItemStatus.SUCCEEDED, finished=True)
    batch_service.update_item(
        items[1].id,
        status=BatchItemStatus.SKIPPED,
        reason_code="no_candidate",
        reason="No eligible candidate",
        finished=True,
    )
    batch_service.update_item(
        items[2].id,
        status=BatchItemStatus.SKIPPED,
        reason_code="guardrail_blocked",
        reason="Guardrail blocked",
        finished=True,
    )
    refreshed = batch_service.refresh(batch.id)
    assert refreshed.mode is RunMode.DRY_RUN
    assert refreshed.analyzed_count == 1
    assert refreshed.no_candidate_count == 1
    assert refreshed.guardrail_blocked_count == 1
