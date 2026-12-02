from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from scm_agent.domain.errors import ConflictError, NotFoundError, PolicyError
from scm_agent.domain.scheduling import RecurrenceType, ScheduleState, ScopeType
from tests.fixtures.scheduling import add_repository, make_context


def test_schedule_lifecycle(tmp_path: Path) -> None:
    ctx = make_context(tmp_path)
    schedules = ctx["schedules"]
    repo = add_repository(ctx["store"], "acme", "a")  # type: ignore[arg-type]
    schedule = schedules.create(  # type: ignore[union-attr]
        "nightly",
        recurrence_type=RecurrenceType.DAILY,
        scope_type=ScopeType.REPOSITORY,
        repository_id=repo.id,
        time_of_day="09:00",
    )
    assert schedule.state is ScheduleState.PAUSED
    assert schedule.next_run_at is None
    enabled = schedules.enable("nightly")  # type: ignore[union-attr]
    assert enabled.state is ScheduleState.ENABLED
    assert enabled.next_run_at is not None
    paused = schedules.pause("nightly")  # type: ignore[union-attr]
    assert paused.state is ScheduleState.PAUSED
    assert paused.next_run_at is None
    deleted = schedules.delete("nightly")  # type: ignore[union-attr]
    assert deleted.state is ScheduleState.DELETED
    with pytest.raises(NotFoundError):
        schedules.get("missing")  # type: ignore[union-attr]


def test_schedule_validation(tmp_path: Path) -> None:
    ctx = make_context(tmp_path)
    schedules = ctx["schedules"]
    repo = add_repository(ctx["store"], "acme", "a")  # type: ignore[arg-type]
    schedule = schedules.create(  # type: ignore[union-attr]
        "nightly",
        recurrence_type=RecurrenceType.DAILY,
        scope_type=ScopeType.REPOSITORY,
        repository_id=repo.id,
        time_of_day="09:00",
    )
    with pytest.raises(ConflictError):
        schedules.create(  # type: ignore[union-attr]
            "nightly",
            recurrence_type=RecurrenceType.DAILY,
            scope_type=ScopeType.REPOSITORY,
            repository_id=repo.id,
            time_of_day="10:00",
        )
    with pytest.raises(PolicyError):
        schedules.create(  # type: ignore[union-attr]
            "bad-timezone",
            recurrence_type=RecurrenceType.DAILY,
            scope_type=ScopeType.REPOSITORY,
            repository_id=repo.id,
            time_of_day="09:00",
            timezone="Not/AZone",
        )
    with pytest.raises(ValidationError):
        schedules.create(  # type: ignore[union-attr]
            "bad-interval",
            recurrence_type=RecurrenceType.CUSTOM,
            scope_type=ScopeType.REPOSITORY,
            repository_id=repo.id,
            interval_minutes=30,
        )
    assert schedule.id


def test_group_schedule_scope(tmp_path: Path) -> None:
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
    assert schedule.group_id == group.id
    with pytest.raises(NotFoundError):
        schedules.create(  # type: ignore[union-attr]
            "missing-group",
            recurrence_type=RecurrenceType.DAILY,
            scope_type=ScopeType.GROUP,
            group_id="missing",
            time_of_day="09:00",
        )
