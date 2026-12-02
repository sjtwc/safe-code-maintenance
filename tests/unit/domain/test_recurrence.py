from __future__ import annotations

from datetime import UTC, datetime
from zoneinfo import ZoneInfoNotFoundError

import pytest

from scm_agent.domain.recurrence import next_occurrence
from scm_agent.domain.scheduling import (
    RecurrenceType,
    Schedule,
    ScopeType,
)


def make_schedule(
    *,
    recurrence_type: RecurrenceType,
    timezone: str = "UTC",
    time_of_day: str | None = "09:00",
    weekday: int | None = None,
    interval_minutes: int | None = None,
) -> Schedule:
    return Schedule(
        id="schedule-1",
        name="schedule-1",
        recurrence_type=recurrence_type,
        interval_minutes=interval_minutes,
        time_of_day=time_of_day,
        weekday=weekday,
        timezone=timezone,
        scope_type=ScopeType.REPOSITORY,
        repository_id="repo-1",
        created_by="tester",
        created_at="2026-12-03T00:00:00Z",
        updated_at="2026-12-03T00:00:00Z",
    )


def utc(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)


def test_daily_utc() -> None:
    schedule = make_schedule(recurrence_type=RecurrenceType.DAILY)
    assert next_occurrence(schedule, utc("2026-12-03T09:00:00Z")) == utc("2026-12-04T09:00:00Z")


def test_daily_strictly_after() -> None:
    schedule = make_schedule(recurrence_type=RecurrenceType.DAILY)
    assert next_occurrence(schedule, utc("2026-12-03T08:59:00Z")) == utc("2026-12-03T09:00:00Z")


def test_daily_new_york_dst_spring_forward() -> None:
    schedule = make_schedule(
        recurrence_type=RecurrenceType.DAILY,
        timezone="America/New_York",
        time_of_day="02:30",
    )
    assert next_occurrence(schedule, utc("2026-03-08T00:00:00Z")) == utc("2026-03-08T07:00:00Z")


def test_daily_new_york_dst_fall_back_uses_first_occurrence() -> None:
    schedule = make_schedule(
        recurrence_type=RecurrenceType.DAILY,
        timezone="America/New_York",
        time_of_day="01:30",
    )
    assert next_occurrence(schedule, utc("2026-11-01T00:00:00Z")) == utc("2026-11-01T05:30:00Z")


def test_weekly_monday() -> None:
    schedule = make_schedule(
        recurrence_type=RecurrenceType.WEEKLY,
        weekday=0,
        time_of_day="09:00",
    )
    # 2026-12-01 is a Tuesday; next Monday is 2026-12-07.
    assert next_occurrence(schedule, utc("2026-12-01T10:00:00Z")) == utc("2026-12-07T09:00:00Z")


def test_custom_interval() -> None:
    schedule = make_schedule(
        recurrence_type=RecurrenceType.CUSTOM,
        time_of_day=None,
        interval_minutes=90,
    )
    assert next_occurrence(schedule, utc("2026-12-03T09:00:00Z")) == utc("2026-12-03T10:30:00Z")


def test_invalid_timezone_raises() -> None:
    schedule = make_schedule(recurrence_type=RecurrenceType.DAILY, timezone="Not/AZone")
    with pytest.raises(ZoneInfoNotFoundError):
        next_occurrence(schedule, utc("2026-12-03T00:00:00Z"))
