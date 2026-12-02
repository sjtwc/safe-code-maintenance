from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from scm_agent.domain.scheduling import RecurrenceType, Schedule


def _parse_local_time(value: str) -> time:
    hour, minute = value.split(":", 1)
    return time(int(hour), int(minute))


def _is_valid_local(candidate: datetime, zone: ZoneInfo) -> bool:
    round_trip = candidate.astimezone(UTC).astimezone(zone)
    return round_trip.replace(tzinfo=None) == candidate.replace(tzinfo=None)


def _first_valid_local(local_date: date, local_time: time, zone: ZoneInfo) -> datetime:
    candidate = datetime.combine(local_date, local_time, tzinfo=zone)
    for offset in range(0, 24 * 60 + 1):
        adjusted = candidate + timedelta(minutes=offset)
        if _is_valid_local(adjusted, zone):
            return adjusted
    return candidate


def _next_daily(schedule: Schedule, after: datetime, zone: ZoneInfo) -> datetime:
    local_time = _parse_local_time(schedule.time_of_day or "00:00")
    local_after = after.astimezone(zone)
    local_date = local_after.date()
    for _ in range(0, 370):
        candidate = _first_valid_local(local_date, local_time, zone)
        if candidate.astimezone(UTC) > after:
            return candidate.astimezone(UTC)
        local_date += timedelta(days=1)
    raise ValueError("Could not compute a daily occurrence within one year")


def _next_weekly(schedule: Schedule, after: datetime, zone: ZoneInfo) -> datetime:
    local_time = _parse_local_time(schedule.time_of_day or "00:00")
    local_after = after.astimezone(zone)
    days_ahead = (schedule.weekday or 0) - local_after.weekday()
    if days_ahead < 0:
        days_ahead += 7
    local_date = local_after.date() + timedelta(days=days_ahead)
    for _ in range(0, 54):
        candidate = _first_valid_local(local_date, local_time, zone)
        if candidate.astimezone(UTC) > after:
            return candidate.astimezone(UTC)
        local_date += timedelta(days=7)
    raise ValueError("Could not compute a weekly occurrence within one year")


def next_occurrence(schedule: Schedule, after: datetime) -> datetime:
    """Return the next occurrence strictly after ``after`` in UTC."""
    if after.tzinfo is None:
        after = after.replace(tzinfo=UTC)
    after = after.astimezone(UTC)
    if schedule.recurrence_type is RecurrenceType.CUSTOM:
        interval = schedule.interval_minutes or 60
        return after + timedelta(minutes=interval)
    zone = ZoneInfo(schedule.timezone)
    if schedule.recurrence_type is RecurrenceType.DAILY:
        return _next_daily(schedule, after, zone)
    if schedule.recurrence_type is RecurrenceType.WEEKLY:
        return _next_weekly(schedule, after, zone)
    raise ValueError(f"Unsupported recurrence type: {schedule.recurrence_type}")
