from __future__ import annotations

import re
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, model_validator

from scm_agent.domain.enums import RunMode
from scm_agent.domain.models import utc_now

_TIME_PATTERN = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")


class ScheduleState(StrEnum):
    PAUSED = "paused"
    ENABLED = "enabled"
    DELETED = "deleted"


class RecurrenceType(StrEnum):
    DAILY = "daily"
    WEEKLY = "weekly"
    CUSTOM = "custom"


class ScopeType(StrEnum):
    REPOSITORY = "repository"
    GROUP = "group"


class BatchStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    PARTIAL = "partial"
    FAILED = "failed"
    CANCELLED = "cancelled"
    SKIPPED = "skipped"


TERMINAL_BATCH_STATUSES = frozenset(
    {
        BatchStatus.COMPLETED,
        BatchStatus.PARTIAL,
        BatchStatus.FAILED,
        BatchStatus.CANCELLED,
        BatchStatus.SKIPPED,
    }
)


class BatchItemStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    AWAITING_HUMAN = "awaiting_human"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    SKIPPED = "skipped"
    CANCELLED = "cancelled"
    DEFERRED = "deferred"


TERMINAL_ITEM_STATUSES = frozenset(
    {
        BatchItemStatus.AWAITING_HUMAN,
        BatchItemStatus.SUCCEEDED,
        BatchItemStatus.FAILED,
        BatchItemStatus.SKIPPED,
        BatchItemStatus.CANCELLED,
        BatchItemStatus.DEFERRED,
    }
)


class BatchTrigger(StrEnum):
    SCHEDULED = "scheduled"
    MANUAL = "manual"


class RepositoryGroup(BaseModel):
    id: str
    name: str
    description: str | None = None
    is_active: bool = True
    created_by: str
    created_at: str
    updated_at: str


class GroupMember(BaseModel):
    id: str
    group_id: str
    repository_id: str
    created_at: str


class Schedule(BaseModel):
    id: str
    name: str
    recurrence_type: RecurrenceType
    interval_minutes: int | None = Field(default=None, ge=60)
    time_of_day: str | None = None
    weekday: int | None = Field(default=None, ge=0, le=6)
    timezone: str = "UTC"
    scope_type: ScopeType
    repository_id: str | None = None
    group_id: str | None = None
    goal: str = "auto"
    mode: RunMode = RunMode.REAL
    state: ScheduleState = ScheduleState.PAUSED
    next_run_at: str | None = None
    last_run_at: str | None = None
    created_by: str
    created_at: str
    updated_at: str
    deleted_at: str | None = None

    @model_validator(mode="after")
    def validate_schedule(self) -> Schedule:
        if self.scope_type is ScopeType.REPOSITORY:
            if self.repository_id is None or self.group_id is not None:
                raise ValueError("repository scope requires repository_id and no group_id")
        else:
            if self.group_id is None or self.repository_id is not None:
                raise ValueError("group scope requires group_id and no repository_id")
        if self.recurrence_type is RecurrenceType.CUSTOM:
            if self.interval_minutes is None or self.interval_minutes < 60:
                raise ValueError("custom recurrence requires interval_minutes >= 60")
        else:
            if self.time_of_day is None or not _TIME_PATTERN.match(self.time_of_day):
                raise ValueError("daily/weekly recurrence requires HH:MM time_of_day")
            if self.recurrence_type is RecurrenceType.WEEKLY and self.weekday is None:
                raise ValueError("weekly recurrence requires weekday 0-6")
        if self.state is ScheduleState.ENABLED and self.next_run_at is None:
            raise ValueError("enabled schedule requires next_run_at")
        return self


class ScheduledBatch(BaseModel):
    id: str
    schedule_id: str
    goal: str = "auto"
    mode: RunMode = RunMode.REAL
    occurrence_at: str | None = None
    trigger: BatchTrigger
    status: BatchStatus = BatchStatus.QUEUED
    reason_code: str | None = None
    reason: str | None = None
    started_at: str | None = None
    finished_at: str | None = None
    total_items: int = Field(default=0, ge=0)
    queued_count: int = Field(default=0, ge=0)
    running_count: int = Field(default=0, ge=0)
    awaiting_human_count: int = Field(default=0, ge=0)
    succeeded_count: int = Field(default=0, ge=0)
    analyzed_count: int = Field(default=0, ge=0)
    no_candidate_count: int = Field(default=0, ge=0)
    guardrail_blocked_count: int = Field(default=0, ge=0)
    failed_count: int = Field(default=0, ge=0)
    skipped_count: int = Field(default=0, ge=0)
    cancelled_count: int = Field(default=0, ge=0)
    deferred_count: int = Field(default=0, ge=0)
    created_at: str

    @model_validator(mode="after")
    def validate_batch(self) -> ScheduledBatch:
        if self.trigger is BatchTrigger.SCHEDULED and self.occurrence_at is None:
            raise ValueError("scheduled batch requires occurrence_at")
        if self.trigger is BatchTrigger.MANUAL and self.occurrence_at is not None:
            raise ValueError("manual batch must not have occurrence_at")
        return self


class BatchItem(BaseModel):
    id: str
    batch_id: str
    repository_id: str
    run_id: str | None = None
    status: BatchItemStatus = BatchItemStatus.QUEUED
    reason_code: str | None = None
    reason: str | None = None
    created_at: str
    started_at: str | None = None
    finished_at: str | None = None


class AutomationAuditEvent(BaseModel):
    id: int | None = None
    schedule_id: str | None = None
    batch_id: str | None = None
    item_id: str | None = None
    actor_type: str
    actor_id: str
    action: str
    occurred_at: str
    details: dict[str, Any] = Field(default_factory=dict)


class SchedulerLease(BaseModel):
    lease_name: str = "scheduler"
    holder: str
    acquired_at: str
    heartbeat_at: str
    expires_at: str

    @model_validator(mode="after")
    def validate_lease(self) -> SchedulerLease:
        if self.lease_name != "scheduler":
            raise ValueError("only the 'scheduler' lease is supported")
        if self.expires_at <= self.heartbeat_at:
            raise ValueError("expires_at must be after heartbeat_at")
        return self


def new_schedule(
    *,
    name: str,
    recurrence_type: RecurrenceType,
    scope_type: ScopeType,
    created_by: str,
    timezone: str = "UTC",
    repository_id: str | None = None,
    group_id: str | None = None,
    interval_minutes: int | None = None,
    time_of_day: str | None = None,
    weekday: int | None = None,
    goal: str = "auto",
    mode: RunMode = RunMode.REAL,
) -> Schedule:
    now = utc_now()
    return Schedule(
        id=__import__("uuid").uuid4().hex,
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
        created_by=created_by,
        created_at=now,
        updated_at=now,
    )
