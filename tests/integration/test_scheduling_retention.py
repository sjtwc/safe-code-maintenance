from __future__ import annotations

from pathlib import Path

from scm_agent.domain.scheduling import BatchTrigger
from tests.fixtures.scheduling import add_repository, make_context, make_due_schedule


def test_purge_removes_expired_batches_and_audit(tmp_path: Path) -> None:
    ctx = make_context(tmp_path)
    repo = add_repository(ctx["store"], "acme", "a")  # type: ignore[arg-type]
    schedule = make_due_schedule(
        ctx, name="nightly", repository_id=repo.id, next_run_at="2026-12-03T09:00:00Z"
    )
    batch = ctx["batches"].create_batch(  # type: ignore[union-attr]
        schedule, repository_ids=[repo.id], trigger=BatchTrigger.MANUAL
    )
    ctx["scheduling"].update_batch(  # type: ignore[union-attr]
        batch.id, status="completed", created_at="2000-01-01T00:00:00Z"
    )
    assert ctx["scheduling"].purge_automation_before("2020-01-01T00:00:00Z") == 1  # type: ignore[union-attr]
    assert ctx["scheduling"].get_batch(batch.id) is None  # type: ignore[union-attr]
    assert ctx["scheduling"].get_schedule(schedule.id) is not None  # type: ignore[union-attr]
