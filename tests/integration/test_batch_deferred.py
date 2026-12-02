from __future__ import annotations

from pathlib import Path

from scm_agent.domain.scheduling import BatchTrigger
from tests.fixtures.scheduling import add_repository, make_context, make_due_schedule


def test_time_budget_defers_items(tmp_path: Path) -> None:
    ctx = make_context(tmp_path, settings_overrides={"batch_time_budget_seconds": 0})
    repo = add_repository(ctx["store"], "acme", "a")  # type: ignore[arg-type]
    schedule = make_due_schedule(
        ctx, name="nightly", repository_id=repo.id, next_run_at="2026-12-03T09:00:00Z"
    )
    batch = ctx["batches"].create_batch(  # type: ignore[union-attr]
        schedule, repository_ids=[repo.id], trigger=BatchTrigger.MANUAL
    )
    finished = ctx["executor"].run_batch(batch.id)  # type: ignore[union-attr]
    item = ctx["batches"].items(batch.id)[0]  # type: ignore[union-attr]
    assert item.status.value == "deferred"
    assert item.reason_code == "time_budget"
    assert finished.deferred_count == 1
