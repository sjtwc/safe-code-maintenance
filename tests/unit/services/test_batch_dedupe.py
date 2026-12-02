from __future__ import annotations

from pathlib import Path

from tests.fixtures.scheduling import add_repository, make_context


def test_group_creation_deduplicates_repositories(tmp_path: Path) -> None:
    ctx = make_context(tmp_path)
    repo = add_repository(ctx["store"], "acme", "a")  # type: ignore[arg-type]
    group = ctx["groups"].create("nightly", [repo.id, repo.id])  # type: ignore[union-attr]
    members = ctx["groups"].members(group.id)  # type: ignore[union-attr]
    assert members == [repo.id]
