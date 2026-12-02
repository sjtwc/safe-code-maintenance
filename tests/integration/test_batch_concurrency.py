from __future__ import annotations

import threading
import time
from pathlib import Path

from scm_agent.domain.scheduling import BatchTrigger
from scm_agent.services.batch_executor import BatchExecutor
from tests.fixtures.scheduling import (
    FakeRunService,
    add_repository,
    make_context,
    make_due_schedule,
)


class TrackingRunService(FakeRunService):
    def __init__(self, *, store) -> None:
        super().__init__(store=store)
        self.active = 0
        self.max_active = 0
        self._lock = threading.Lock()

    def execute_run(self, run_id: str, *, goal: str = "auto"):
        with self._lock:
            self.active += 1
            self.max_active = max(self.max_active, self.active)
        try:
            time.sleep(0.02)
            return super().execute_run(run_id, goal=goal)
        finally:
            with self._lock:
                self.active -= 1


def test_batch_executor_bounds_concurrency(tmp_path: Path) -> None:
    ctx = make_context(tmp_path)
    repositories = [
        add_repository(ctx["store"], "acme", f"repo-{index}")  # type: ignore[arg-type]
        for index in range(6)
    ]
    schedule = make_due_schedule(
        ctx,
        name="nightly",
        repository_id=repositories[0].id,
        next_run_at="2026-12-03T09:00:00Z",
    )
    batch = ctx["batches"].create_batch(  # type: ignore[union-attr]
        schedule,
        repository_ids=[repository.id for repository in repositories],
        trigger=BatchTrigger.MANUAL,
    )
    tracking = TrackingRunService(store=ctx["store"])
    executor = BatchExecutor(
        store=ctx["scheduling"],  # type: ignore[arg-type]
        batch_service=ctx["batches"],  # type: ignore[arg-type]
        run_service=tracking,  # type: ignore[arg-type]
        settings=ctx["settings"],  # type: ignore[arg-type]
        audit=ctx["audit"],  # type: ignore[arg-type]
    )
    finished = executor.run_batch(batch.id)
    assert finished.status.value == "completed"
    assert tracking.max_active <= 4
    assert tracking.max_active > 1
