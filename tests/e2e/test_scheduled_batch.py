from __future__ import annotations

from pathlib import Path

from tests.fixtures.scheduling import add_repository, make_context, make_due_schedule


def test_scheduled_batch_end_to_end(tmp_path: Path) -> None:
    ctx = make_context(tmp_path)
    repo = add_repository(ctx["store"], "acme", "a")  # type: ignore[arg-type]
    make_due_schedule(
        ctx, name="nightly", repository_id=repo.id, next_run_at="2026-12-03T09:00:00Z"
    )
    summary = ctx["scheduler"].tick("2026-12-03T09:00:00Z")  # type: ignore[union-attr]
    assert summary["batches_created"] == 1
    batch = ctx["batches"].list_batches()[0]  # type: ignore[union-attr]
    finished = ctx["executor"].run_batch(batch.id)  # type: ignore[union-attr]
    assert finished.status.value == "completed"
    items = ctx["batches"].items(batch.id)  # type: ignore[union-attr]
    assert len(items) == 1
    assert items[0].status.value == "awaiting_human"
    actions = [
        event.action
        for event in ctx["audit"].list_events(batch_id=batch.id)  # type: ignore[union-attr]
    ]
    assert "batch.created" in actions
    assert "batch.started" in actions
    assert "item.awaiting_human" in actions
