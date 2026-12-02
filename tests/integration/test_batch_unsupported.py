from __future__ import annotations

from pathlib import Path

from scm_agent.domain.scheduling import BatchTrigger
from tests.fixtures.scheduling import add_repository, make_context, make_due_schedule


def test_unsupported_repository_is_skipped(tmp_path: Path, monkeypatch) -> None:
    ctx = make_context(tmp_path)
    repo = add_repository(ctx["store"], "acme", "a")  # type: ignore[arg-type]
    schedule = make_due_schedule(
        ctx, name="nightly", repository_id=repo.id, next_run_at="2026-12-03T09:00:00Z"
    )
    batch = ctx["batches"].create_batch(  # type: ignore[union-attr]
        schedule, repository_ids=[repo.id], trigger=BatchTrigger.MANUAL
    )
    monkeypatch.setattr(ctx["scheduling"], "get_repository", lambda repository_id: None)  # type: ignore[union-attr]
    finished = ctx["executor"].run_batch(batch.id)  # type: ignore[union-attr]
    assert finished.status.value == "skipped"
    item = ctx["batches"].items(batch.id)[0]  # type: ignore[union-attr]
    assert item.reason_code == "inactive_repository"
