from __future__ import annotations

from pathlib import Path

from scm_agent.domain.enums import RunStatus
from scm_agent.domain.scheduling import BatchTrigger
from tests.fixtures.scheduling import add_repository, make_context, make_due_schedule


def test_executor_maps_failed_run(tmp_path: Path) -> None:
    ctx = make_context(tmp_path)
    repo = add_repository(ctx["store"], "acme", "a")  # type: ignore[arg-type]
    schedule = make_due_schedule(
        ctx, name="nightly", repository_id=repo.id, next_run_at="2026-12-03T09:00:00Z"
    )
    ctx["runs"].outcomes[repo.id] = (RunStatus.FAILED, "validation_failed", "fail")  # type: ignore[union-attr]
    batch = ctx["batches"].create_batch(  # type: ignore[union-attr]
        schedule, repository_ids=[repo.id], trigger=BatchTrigger.MANUAL
    )
    finished = ctx["executor"].run_batch(batch.id)  # type: ignore[union-attr]
    assert finished.status.value == "failed"
    item = ctx["batches"].items(batch.id)[0]  # type: ignore[union-attr]
    assert item.status.value == "failed"
    assert item.reason_code == "validation_failed"


def test_executor_maps_abandoned_run_to_skipped(tmp_path: Path) -> None:
    ctx = make_context(tmp_path)
    repo = add_repository(ctx["store"], "acme", "a")  # type: ignore[arg-type]
    schedule = make_due_schedule(
        ctx, name="nightly", repository_id=repo.id, next_run_at="2026-12-03T09:00:00Z"
    )
    ctx["runs"].outcomes[repo.id] = (  # type: ignore[union-attr]
        RunStatus.ABANDONED,
        "no_candidate",
        "no candidate",
    )
    batch = ctx["batches"].create_batch(  # type: ignore[union-attr]
        schedule, repository_ids=[repo.id], trigger=BatchTrigger.MANUAL
    )
    finished = ctx["executor"].run_batch(batch.id)  # type: ignore[union-attr]
    assert finished.status.value == "skipped"
    item = ctx["batches"].items(batch.id)[0]  # type: ignore[union-attr]
    assert item.status.value == "skipped"
    assert item.reason_code == "no_candidate"


def test_cancel_batch_and_item(tmp_path: Path) -> None:
    ctx = make_context(tmp_path)
    repo = add_repository(ctx["store"], "acme", "a")  # type: ignore[arg-type]
    schedule = make_due_schedule(
        ctx, name="nightly", repository_id=repo.id, next_run_at="2026-12-03T09:00:00Z"
    )
    batch = ctx["batches"].create_batch(  # type: ignore[union-attr]
        schedule, repository_ids=[repo.id], trigger=BatchTrigger.MANUAL
    )
    cancelled = ctx["batches"].cancel_batch(batch.id)  # type: ignore[union-attr]
    assert cancelled.status.value == "cancelled"
    assert ctx["batches"].items(batch.id)[0].status.value == "cancelled"  # type: ignore[union-attr]
    assert ctx["executor"].run_batch(batch.id).status.value == "cancelled"  # type: ignore[union-attr]

    batch2 = ctx["batches"].create_batch(  # type: ignore[union-attr]
        schedule, repository_ids=[repo.id], trigger=BatchTrigger.MANUAL
    )
    item = ctx["batches"].cancel_item(batch2.id, repo.id)  # type: ignore[union-attr]
    assert item.status.value == "cancelled"
    assert ctx["batches"].get(batch2.id).status.value == "cancelled"  # type: ignore[union-attr]
