from __future__ import annotations

from pathlib import Path

import pytest

from scm_agent.domain.errors import ConflictError, NotFoundError
from scm_agent.domain.scheduling import RecurrenceType, ScopeType
from tests.fixtures.scheduling import add_repository, make_context


def test_group_lifecycle(tmp_path: Path) -> None:
    ctx = make_context(tmp_path)
    groups = ctx["groups"]
    repo_a = add_repository(ctx["store"], "acme", "a")  # type: ignore[arg-type]
    repo_b = add_repository(ctx["store"], "acme", "b")  # type: ignore[arg-type]
    group = groups.create("nightly", [repo_a.id, repo_b.id])  # type: ignore[union-attr]
    assert groups.get("nightly").id == group.id  # type: ignore[union-attr]
    assert set(groups.members(group.id)) == {repo_a.id, repo_b.id}  # type: ignore[union-attr]
    with pytest.raises(ConflictError):
        groups.create("nightly", [repo_a.id])  # type: ignore[union-attr]

    repo_c = add_repository(ctx["store"], "acme", "c")  # type: ignore[arg-type]
    groups.update(  # type: ignore[union-attr]
        "nightly", add_repository_ids=[repo_c.id], remove_repository_ids=[repo_a.id]
    )
    assert set(groups.members(group.id)) == {repo_b.id, repo_c.id}  # type: ignore[union-attr]
    groups.delete("nightly")  # type: ignore[union-attr]
    with pytest.raises(NotFoundError):
        groups.get("nightly")  # type: ignore[union-attr]


def test_group_rejects_invalid_repository(tmp_path: Path) -> None:
    ctx = make_context(tmp_path)
    groups = ctx["groups"]
    with pytest.raises(NotFoundError):
        groups.create("bad", ["missing"])  # type: ignore[union-attr]
    repo = add_repository(ctx["store"], "acme", "inactive")  # type: ignore[arg-type]
    ctx["store"].remove_repository(repo.id)  # type: ignore[union-attr]
    with pytest.raises(NotFoundError):
        groups.create("bad", [repo.id])  # type: ignore[union-attr]


def test_group_cannot_delete_while_scheduled(tmp_path: Path) -> None:
    ctx = make_context(tmp_path)
    groups = ctx["groups"]
    schedules = ctx["schedules"]
    repo = add_repository(ctx["store"], "acme", "a")  # type: ignore[arg-type]
    group = groups.create("nightly", [repo.id])  # type: ignore[union-attr]
    schedule = schedules.create(  # type: ignore[union-attr]
        "nightly-deps",
        recurrence_type=RecurrenceType.DAILY,
        scope_type=ScopeType.GROUP,
        group_id=group.id,
        time_of_day="09:00",
    )
    with pytest.raises(ConflictError):
        groups.delete("nightly")  # type: ignore[union-attr]
    schedules.delete(schedule.id)  # type: ignore[union-attr]
    with pytest.raises(ConflictError):
        groups.delete("nightly")  # type: ignore[union-attr]
