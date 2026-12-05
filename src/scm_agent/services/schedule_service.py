from __future__ import annotations

import uuid
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from scm_agent.adapters.persistence.scheduling_store import SchedulingStore
from scm_agent.domain.batch_state import transition_schedule
from scm_agent.domain.enums import RunMode
from scm_agent.domain.errors import ConflictError, NotFoundError, PolicyError
from scm_agent.domain.models import utc_now
from scm_agent.domain.recurrence import next_occurrence
from scm_agent.domain.scheduling import (
    RecurrenceType,
    Schedule,
    ScheduleState,
    ScopeType,
)
from scm_agent.services.automation_audit_service import AutomationAuditService


def _to_utc(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed.astimezone(UTC)


def _to_iso(value: datetime) -> str:
    return value.astimezone(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class ScheduleService:
    def __init__(self, store: SchedulingStore, audit: AutomationAuditService) -> None:
        self._store = store
        self._audit = audit

    def create(
        self,
        name: str,
        *,
        recurrence_type: RecurrenceType,
        scope_type: ScopeType,
        repository_id: str | None = None,
        group_id: str | None = None,
        interval_minutes: int | None = None,
        time_of_day: str | None = None,
        weekday: int | None = None,
        timezone: str = "UTC",
        goal: str = "auto",
        mode: RunMode = RunMode.REAL,
        created_by: str = "cli",
    ) -> Schedule:
        if self._store.find_schedule_by_name(name) is not None:
            raise ConflictError(f"Schedule {name!r} already exists")
        try:
            ZoneInfo(timezone)
        except Exception as exc:
            raise PolicyError(f"Invalid timezone {timezone!r}") from exc
        if scope_type is ScopeType.REPOSITORY:
            if not repository_id:
                raise PolicyError("Repository scope requires a repository")
            repository = self._store.get_repository(repository_id)
            if repository is None:
                raise NotFoundError(f"Repository {repository_id} is not registered")
            if not repository.is_active:
                raise PolicyError(f"Repository {repository.full_name} is inactive")
            group_id = None
        else:
            if not group_id:
                raise PolicyError("Group scope requires a group")
            if self._store.get_group(group_id) is None:
                raise NotFoundError(f"Group {group_id} was not found")
            repository_id = None
        now = utc_now()
        schedule = Schedule(
            id=str(uuid.uuid4()),
            name=name,
            recurrence_type=recurrence_type,
            interval_minutes=interval_minutes,
            time_of_day=time_of_day,
            weekday=weekday,
            timezone=timezone,
            scope_type=scope_type,
            repository_id=repository_id,
            group_id=group_id,
            goal=goal,
            mode=mode,
            state=ScheduleState.PAUSED,
            created_by=created_by,
            created_at=now,
            updated_at=now,
        )
        self._store.add_schedule(schedule)
        self._audit.record(
            "schedule.created",
            actor_type="human",
            actor_id=created_by,
            schedule_id=schedule.id,
            details={"name": name, "scope_type": scope_type.value, "mode": mode.value},
        )
        return schedule

    def list_schedules(self) -> list[Schedule]:
        return self._store.list_schedules()

    def get(self, name_or_id: str) -> Schedule:
        schedule = self._store.find_schedule_by_name(name_or_id) or self._store.get_schedule(
            name_or_id
        )
        if schedule is None:
            raise NotFoundError(f"Schedule {name_or_id!r} was not found")
        return schedule

    def enable(self, name_or_id: str, *, now: str | None = None) -> Schedule:
        schedule = self.get(name_or_id)
        target = transition_schedule(schedule.state, "schedule.enabled")
        next_run = _to_iso(next_occurrence(schedule, _to_utc(now or utc_now())))
        updated = self._store.update_schedule(
            schedule.id,
            state=target.value,
            next_run_at=next_run,
            deleted_at=None,
        )
        self._audit.record(
            "schedule.enabled",
            actor_type="human",
            actor_id="cli",
            schedule_id=schedule.id,
            details={"next_run_at": next_run},
        )
        return updated or schedule

    def pause(self, name_or_id: str) -> Schedule:
        schedule = self.get(name_or_id)
        target = transition_schedule(schedule.state, "schedule.paused")
        updated = self._store.update_schedule(schedule.id, state=target.value, next_run_at=None)
        self._audit.record(
            "schedule.paused",
            actor_type="human",
            actor_id="cli",
            schedule_id=schedule.id,
        )
        return updated or schedule

    def delete(self, name_or_id: str) -> Schedule:
        schedule = self.get(name_or_id)
        target = transition_schedule(schedule.state, "schedule.deleted")
        updated = self._store.update_schedule(
            schedule.id,
            state=target.value,
            next_run_at=None,
            deleted_at=utc_now(),
        )
        self._audit.record(
            "schedule.deleted",
            actor_type="human",
            actor_id="cli",
            schedule_id=schedule.id,
        )
        return updated or schedule

    def advance(self, schedule: Schedule, occurrence_at: str) -> Schedule:
        next_run = _to_iso(next_occurrence(schedule, _to_utc(occurrence_at)))
        updated = self._store.update_schedule(
            schedule.id, next_run_at=next_run, last_run_at=occurrence_at
        )
        return updated or schedule
