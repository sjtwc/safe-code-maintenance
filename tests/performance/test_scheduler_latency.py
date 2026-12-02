from __future__ import annotations

import time
from pathlib import Path

from tests.fixtures.scheduling import add_repository, make_context, make_due_schedule


def test_tick_latency_with_no_due_schedules(tmp_path: Path) -> None:
    ctx = make_context(tmp_path)
    started = time.perf_counter()
    ctx["scheduler"].tick("2026-12-03T09:00:00Z")  # type: ignore[union-attr]
    assert time.perf_counter() - started < 0.2


def test_tick_latency_with_ten_due_schedules(tmp_path: Path) -> None:
    ctx = make_context(tmp_path)
    repo = add_repository(ctx["store"], "acme", "a")  # type: ignore[arg-type]
    for index in range(10):
        make_due_schedule(
            ctx,
            name=f"nightly-{index}",
            repository_id=repo.id,
            next_run_at="2026-12-03T09:00:00Z",
        )
    started = time.perf_counter()
    summary = ctx["scheduler"].tick("2026-12-03T09:00:00Z")  # type: ignore[union-attr]
    elapsed = time.perf_counter() - started
    assert summary["batches_created"] == 10
    assert elapsed < 2.0
