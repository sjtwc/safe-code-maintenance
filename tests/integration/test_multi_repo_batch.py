from __future__ import annotations

from pathlib import Path

from scm_agent.domain.enums import RunStatus
from tests.fixtures.scheduling import add_repository, make_context, make_due_schedule


def test_multi_repository_batch_is_isolated(tmp_path: Path) -> None:
    ctx = make_context(tmp_path)
    repo_a = add_repository(ctx["store"], "acme", "a")  # type: ignore[arg-type]
    repo_b = add_repository(ctx["store"], "acme", "b")  # type: ignore[arg-type]
    group = ctx["groups"].create("nightly", [repo_a.id, repo_b.id])  # type: ignore[union-attr]
    make_due_schedule(
        ctx, name="nightly-deps", group_id=group.id, next_run_at="2026-12-03T09:00:00Z"
    )
    ctx["scheduler"].tick("2026-12-03T09:00:00Z")  # type: ignore[union-attr]
    batch = ctx["batches"].list_batches()[0]  # type: ignore[union-attr]
    assert batch.total_items == 2
    ctx["runs"].outcomes[repo_b.id] = (RunStatus.FAILED, "validation_failed", "fail")  # type: ignore[union-attr]
    finished = ctx["executor"].run_batch(batch.id)  # type: ignore[union-attr]
    assert finished.status.value == "partial"
    items = {item.repository_id: item for item in ctx["batches"].items(batch.id)}  # type: ignore[union-attr]
    assert items[repo_a.id].status.value == "awaiting_human"
    assert items[repo_b.id].status.value == "failed"
    assert items[repo_b.id].reason_code == "validation_failed"
