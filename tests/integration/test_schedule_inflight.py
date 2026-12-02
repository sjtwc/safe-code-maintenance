from __future__ import annotations

from pathlib import Path

from scm_agent.domain.scheduling import BatchTrigger
from tests.fixtures.scheduling import add_repository, make_context, make_due_schedule


def test_pause_does_not_cancel_inflight_batch(tmp_path: Path) -> None:
    ctx = make_context(tmp_path)
    repo = add_repository(ctx["store"], "acme", "a")  # type: ignore[arg-type]
    schedule = make_due_schedule(
        ctx, name="nightly", repository_id=repo.id, next_run_at="2026-12-03T09:00:00Z"
    )
    batch = ctx["batches"].create_batch(  # type: ignore[union-attr]
        schedule, repository_ids=[repo.id], trigger=BatchTrigger.MANUAL
    )
    ctx["schedules"].pause(schedule.id)  # type: ignore[union-attr]
    finished = ctx["executor"].run_batch(batch.id)  # type: ignore[union-attr]
    assert finished.status.value == "completed"


def test_delete_does_not_cancel_inflight_batch(tmp_path: Path) -> None:
    ctx = make_context(tmp_path)
    repo = add_repository(ctx["store"], "acme", "a")  # type: ignore[arg-type]
    schedule = make_due_schedule(
        ctx, name="nightly", repository_id=repo.id, next_run_at="2026-12-03T09:00:00Z"
    )
    batch = ctx["batches"].create_batch(  # type: ignore[union-attr]
        schedule, repository_ids=[repo.id], trigger=BatchTrigger.MANUAL
    )
    ctx["schedules"].delete(schedule.id)  # type: ignore[union-attr]
    finished = ctx["executor"].run_batch(batch.id)  # type: ignore[union-attr]
    assert finished.status.value == "completed"
