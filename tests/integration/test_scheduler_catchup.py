from __future__ import annotations

from pathlib import Path

from tests.fixtures.scheduling import add_repository, make_context, make_due_schedule


def test_catchup_is_capped_at_24_occurrences(tmp_path: Path) -> None:
    ctx = make_context(tmp_path)
    repo = add_repository(ctx["store"], "acme", "a")  # type: ignore[arg-type]
    for index in range(30):
        make_due_schedule(
            ctx,
            name=f"nightly-{index}",
            repository_id=repo.id,
            next_run_at="2026-12-03T09:00:00Z",
        )
    first = ctx["scheduler"].tick("2026-12-03T09:00:00Z")  # type: ignore[union-attr]
    assert first["batches_created"] == 24
    second = ctx["scheduler"].tick("2026-12-03T09:00:00Z")  # type: ignore[union-attr]
    assert second["batches_created"] == 6
