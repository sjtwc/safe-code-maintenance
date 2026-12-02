from __future__ import annotations

import time
from pathlib import Path

from tests.fixtures.scheduling import add_repository, make_context, make_due_schedule


def test_batch_startup_is_bounded(tmp_path: Path) -> None:
    ctx = make_context(tmp_path)
    repositories = [
        add_repository(ctx["store"], "acme", f"repo-{index}")  # type: ignore[arg-type]
        for index in range(10)
    ]
    group = ctx["groups"].create(  # type: ignore[union-attr]
        "nightly", [repository.id for repository in repositories]
    )
    make_due_schedule(
        ctx, name="nightly-deps", group_id=group.id, next_run_at="2026-12-03T09:00:00Z"
    )
    ctx["scheduler"].tick("2026-12-03T09:00:00Z")  # type: ignore[union-attr]
    batch = ctx["batches"].list_batches()[0]  # type: ignore[union-attr]
    started = time.perf_counter()
    finished = ctx["executor"].run_batch(batch.id)  # type: ignore[union-attr]
    elapsed = time.perf_counter() - started
    assert finished.total_items == 10
    assert elapsed < 5.0
