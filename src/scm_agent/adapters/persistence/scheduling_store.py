from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from scm_agent.adapters.persistence.models import (
    AutomationAuditEventRow,
    BatchItemRow,
    GroupMemberRow,
    PullRequestRow,
    RepositoryConnectionRow,
    RepositoryGroupRow,
    RunRow,
    ScheduledBatchRow,
    SchedulerLeaseRow,
    ScheduleRow,
)
from scm_agent.domain.enums import TERMINAL_RUN_STATUSES
from scm_agent.domain.models import RepositoryConnection, utc_now
from scm_agent.domain.scheduling import (
    AutomationAuditEvent,
    BatchItem,
    GroupMember,
    RepositoryGroup,
    Schedule,
    ScheduledBatch,
    SchedulerLease,
)

SessionFactory = sessionmaker[Session]


def _iso_after(seconds: int, base: str) -> str:
    parsed = datetime.fromisoformat(base.replace("Z", "+00:00")).astimezone(UTC)
    return (
        (parsed + timedelta(seconds=seconds))
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


class SchedulingStore:
    def __init__(self, session_factory: SessionFactory) -> None:
        self._factory = session_factory

    # ------------------------------------------------------------------
    # Groups
    # ------------------------------------------------------------------
    def add_group(self, group: RepositoryGroup) -> None:
        with self._factory() as session:
            session.add(
                RepositoryGroupRow(
                    id=group.id,
                    name=group.name,
                    description=group.description,
                    is_active=group.is_active,
                    created_by=group.created_by,
                    created_at=group.created_at,
                    updated_at=group.updated_at,
                )
            )
            session.commit()

    def update_group(self, group_id: str, **fields: object) -> RepositoryGroup | None:
        with self._factory() as session:
            row = session.get(RepositoryGroupRow, group_id)
            if row is None:
                return None
            for key, value in fields.items():
                if hasattr(row, key):
                    setattr(row, key, value)
            row.updated_at = utc_now()
            session.commit()
            session.refresh(row)
            return RepositoryGroup.model_validate(row, from_attributes=True)

    def get_group(self, group_id: str) -> RepositoryGroup | None:
        with self._factory() as session:
            row = session.get(RepositoryGroupRow, group_id)
            return RepositoryGroup.model_validate(row, from_attributes=True) if row else None

    def find_group_by_name(self, name: str) -> RepositoryGroup | None:
        with self._factory() as session:
            row = session.scalar(select(RepositoryGroupRow).where(RepositoryGroupRow.name == name))
            return RepositoryGroup.model_validate(row, from_attributes=True) if row else None

    def list_groups(self) -> list[RepositoryGroup]:
        with self._factory() as session:
            rows = session.scalars(
                select(RepositoryGroupRow).order_by(RepositoryGroupRow.name)
            ).all()
            return [RepositoryGroup.model_validate(row, from_attributes=True) for row in rows]

    def delete_group(self, group_id: str) -> None:
        with self._factory() as session:
            row = session.get(RepositoryGroupRow, group_id)
            if row:
                session.delete(row)
                session.commit()

    def add_member(self, member: GroupMember) -> None:
        with self._factory() as session:
            session.add(
                GroupMemberRow(
                    id=member.id,
                    group_id=member.group_id,
                    repository_id=member.repository_id,
                    created_at=member.created_at,
                )
            )
            session.commit()

    def remove_member(self, group_id: str, repository_id: str) -> None:
        with self._factory() as session:
            row = session.scalar(
                select(GroupMemberRow).where(
                    GroupMemberRow.group_id == group_id,
                    GroupMemberRow.repository_id == repository_id,
                )
            )
            if row:
                session.delete(row)
                session.commit()

    def list_members(self, group_id: str) -> list[GroupMember]:
        with self._factory() as session:
            rows = session.scalars(
                select(GroupMemberRow)
                .where(GroupMemberRow.group_id == group_id)
                .order_by(GroupMemberRow.created_at)
            ).all()
            return [GroupMember.model_validate(row, from_attributes=True) for row in rows]

    def list_group_repository_ids(self, group_id: str) -> list[str]:
        return [member.repository_id for member in self.list_members(group_id)]

    def count_schedules_for_group(self, group_id: str) -> int:
        with self._factory() as session:
            return int(
                session.scalar(
                    select(func.count())
                    .select_from(ScheduleRow)
                    .where(ScheduleRow.group_id == group_id)
                )
                or 0
            )

    # ------------------------------------------------------------------
    # Repositories and eligibility
    # ------------------------------------------------------------------
    def get_repository(self, repository_id: str) -> RepositoryConnection | None:
        with self._factory() as session:
            row = session.get(RepositoryConnectionRow, repository_id)
            return RepositoryConnection.model_validate(row, from_attributes=True) if row else None

    def repository_is_active(self, repository_id: str) -> bool:
        repo = self.get_repository(repository_id)
        return bool(repo and repo.is_active)

    def has_active_run(self, repository_id: str) -> bool:
        terminal = [status.value for status in TERMINAL_RUN_STATUSES]
        with self._factory() as session:
            row = session.scalar(
                select(RunRow.id)
                .where(
                    RunRow.repository_id == repository_id,
                    RunRow.status.not_in(terminal),
                )
                .limit(1)
            )
            return row is not None

    def has_open_pull_request(self, repository_id: str) -> bool:
        with self._factory() as session:
            row = session.scalar(
                select(PullRequestRow.id)
                .where(
                    PullRequestRow.repository_id == repository_id,
                    PullRequestRow.state.in_(["draft", "open"]),
                )
                .limit(1)
            )
            return row is not None

    # ------------------------------------------------------------------
    # Schedules
    # ------------------------------------------------------------------
    def add_schedule(self, schedule: Schedule) -> None:
        with self._factory() as session:
            session.add(self._schedule_row(schedule))
            session.commit()

    def update_schedule(self, schedule_id: str, **fields: object) -> Schedule | None:
        with self._factory() as session:
            row = session.get(ScheduleRow, schedule_id)
            if row is None:
                return None
            for key, value in fields.items():
                if hasattr(row, key):
                    setattr(row, key, value)
            row.updated_at = utc_now()
            session.commit()
            session.refresh(row)
            return Schedule.model_validate(row, from_attributes=True)

    def get_schedule(self, schedule_id: str) -> Schedule | None:
        with self._factory() as session:
            row = session.get(ScheduleRow, schedule_id)
            return Schedule.model_validate(row, from_attributes=True) if row else None

    def find_schedule_by_name(self, name: str) -> Schedule | None:
        with self._factory() as session:
            row = session.scalar(select(ScheduleRow).where(ScheduleRow.name == name))
            return Schedule.model_validate(row, from_attributes=True) if row else None

    def list_schedules(self) -> list[Schedule]:
        with self._factory() as session:
            rows = session.scalars(select(ScheduleRow).order_by(ScheduleRow.name)).all()
            return [Schedule.model_validate(row, from_attributes=True) for row in rows]

    def list_due_schedules(self, now: str, limit: int) -> list[Schedule]:
        with self._factory() as session:
            rows = session.scalars(
                select(ScheduleRow)
                .where(
                    ScheduleRow.state == "enabled",
                    ScheduleRow.next_run_at.is_not(None),
                    ScheduleRow.next_run_at <= now,
                )
                .order_by(ScheduleRow.next_run_at)
                .limit(limit)
            ).all()
            return [Schedule.model_validate(row, from_attributes=True) for row in rows]

    # ------------------------------------------------------------------
    # Batches and items
    # ------------------------------------------------------------------
    def create_batch_with_items(self, batch: ScheduledBatch, items: list[BatchItem]) -> None:
        with self._factory() as session:
            session.add(self._batch_row(batch))
            session.flush()
            for item in items:
                session.add(self._item_row(item))
            session.commit()

    def add_batch(self, batch: ScheduledBatch) -> None:
        with self._factory() as session:
            session.add(self._batch_row(batch))
            session.commit()

    def get_batch(self, batch_id: str) -> ScheduledBatch | None:
        with self._factory() as session:
            row = session.get(ScheduledBatchRow, batch_id)
            return ScheduledBatch.model_validate(row, from_attributes=True) if row else None

    def find_scheduled_batch(self, schedule_id: str, occurrence_at: str) -> ScheduledBatch | None:
        with self._factory() as session:
            row = session.scalar(
                select(ScheduledBatchRow).where(
                    ScheduledBatchRow.schedule_id == schedule_id,
                    ScheduledBatchRow.occurrence_at == occurrence_at,
                    ScheduledBatchRow.trigger == "scheduled",
                )
            )
            return ScheduledBatch.model_validate(row, from_attributes=True) if row else None

    def running_batch_for_schedule(self, schedule_id: str) -> ScheduledBatch | None:
        with self._factory() as session:
            row = session.scalar(
                select(ScheduledBatchRow)
                .where(
                    ScheduledBatchRow.schedule_id == schedule_id,
                    ScheduledBatchRow.status.in_(["queued", "running"]),
                )
                .order_by(ScheduledBatchRow.created_at.desc())
                .limit(1)
            )
            return ScheduledBatch.model_validate(row, from_attributes=True) if row else None

    def list_batches(
        self,
        *,
        schedule_id: str | None = None,
        status: str | None = None,
        limit: int = 20,
    ) -> list[ScheduledBatch]:
        with self._factory() as session:
            stmt = (
                select(ScheduledBatchRow).order_by(ScheduledBatchRow.created_at.desc()).limit(limit)
            )
            if schedule_id:
                stmt = stmt.where(ScheduledBatchRow.schedule_id == schedule_id)
            if status:
                stmt = stmt.where(ScheduledBatchRow.status == status)
            rows = session.scalars(stmt).all()
            return [ScheduledBatch.model_validate(row, from_attributes=True) for row in rows]

    def update_batch(self, batch_id: str, **fields: object) -> ScheduledBatch | None:
        with self._factory() as session:
            row = session.get(ScheduledBatchRow, batch_id)
            if row is None:
                return None
            for key, value in fields.items():
                if hasattr(row, key):
                    setattr(row, key, value)
            session.commit()
            session.refresh(row)
            return ScheduledBatch.model_validate(row, from_attributes=True)

    def add_items(self, items: list[BatchItem]) -> None:
        with self._factory() as session:
            for item in items:
                session.add(self._item_row(item))
            session.commit()

    def get_item(self, item_id: str) -> BatchItem | None:
        with self._factory() as session:
            row = session.get(BatchItemRow, item_id)
            return BatchItem.model_validate(row, from_attributes=True) if row else None

    def list_items(self, batch_id: str, *, status: str | None = None) -> list[BatchItem]:
        with self._factory() as session:
            stmt = (
                select(BatchItemRow)
                .where(BatchItemRow.batch_id == batch_id)
                .order_by(BatchItemRow.created_at)
            )
            if status:
                stmt = stmt.where(BatchItemRow.status == status)
            rows = session.scalars(stmt).all()
            return [BatchItem.model_validate(row, from_attributes=True) for row in rows]

    def update_item(self, item_id: str, **fields: object) -> BatchItem | None:
        with self._factory() as session:
            row = session.get(BatchItemRow, item_id)
            if row is None:
                return None
            for key, value in fields.items():
                if hasattr(row, key):
                    setattr(row, key, value)
            session.commit()
            session.refresh(row)
            return BatchItem.model_validate(row, from_attributes=True)

    def count_items_by_status(self, batch_id: str) -> dict[str, int]:
        with self._factory() as session:
            rows = session.execute(
                select(BatchItemRow.status, func.count())
                .where(BatchItemRow.batch_id == batch_id)
                .group_by(BatchItemRow.status)
            ).all()
            return {str(status): int(count) for status, count in rows}

    # ------------------------------------------------------------------
    # Automation audit
    # ------------------------------------------------------------------
    def add_automation_event(self, event: AutomationAuditEvent) -> AutomationAuditEvent:
        with self._factory() as session:
            row = AutomationAuditEventRow(
                schedule_id=event.schedule_id,
                batch_id=event.batch_id,
                item_id=event.item_id,
                actor_type=event.actor_type,
                actor_id=event.actor_id,
                action=event.action,
                occurred_at=event.occurred_at,
                details_json=json.dumps(event.details),
            )
            session.add(row)
            session.commit()
            session.refresh(row)
            return self._event(row)

    def list_automation_events(
        self,
        *,
        schedule_id: str | None = None,
        batch_id: str | None = None,
        limit: int = 100,
    ) -> list[AutomationAuditEvent]:
        with self._factory() as session:
            stmt = (
                select(AutomationAuditEventRow)
                .order_by(AutomationAuditEventRow.occurred_at.desc())
                .limit(limit)
            )
            if schedule_id:
                stmt = stmt.where(AutomationAuditEventRow.schedule_id == schedule_id)
            if batch_id:
                stmt = stmt.where(AutomationAuditEventRow.batch_id == batch_id)
            rows = session.scalars(stmt).all()
            return [self._event(row) for row in rows]

    # ------------------------------------------------------------------
    # Scheduler lease
    # ------------------------------------------------------------------
    def acquire_lease(self, holder: str, *, ttl_seconds: int, now: str) -> bool:
        with self._factory() as session:
            row = session.get(SchedulerLeaseRow, "scheduler")
            if row is None:
                row = SchedulerLeaseRow(
                    lease_name="scheduler",
                    holder=holder,
                    acquired_at=now,
                    heartbeat_at=now,
                    expires_at=_iso_after(ttl_seconds, now),
                )
                session.add(row)
                try:
                    session.commit()
                    return True
                except IntegrityError:
                    session.rollback()
                    row = session.get(SchedulerLeaseRow, "scheduler")
            if row is None:
                return False
            if row.expires_at <= now or row.holder == holder:
                row.holder = holder
                row.acquired_at = now
                row.heartbeat_at = now
                row.expires_at = _iso_after(ttl_seconds, now)
                session.commit()
                return True
            return False

    def renew_lease(self, holder: str, *, ttl_seconds: int, now: str) -> bool:
        with self._factory() as session:
            row = session.get(SchedulerLeaseRow, "scheduler")
            if row is None or row.holder != holder:
                return False
            row.heartbeat_at = now
            row.expires_at = _iso_after(ttl_seconds, now)
            session.commit()
            return True

    def release_lease(self, holder: str) -> None:
        with self._factory() as session:
            row = session.get(SchedulerLeaseRow, "scheduler")
            if row is not None and row.holder == holder:
                session.delete(row)
                session.commit()

    def get_lease(self) -> SchedulerLease | None:
        with self._factory() as session:
            row = session.get(SchedulerLeaseRow, "scheduler")
            return SchedulerLease.model_validate(row, from_attributes=True) if row else None

    # ------------------------------------------------------------------
    # Retention
    # ------------------------------------------------------------------
    def purge_automation_before(self, cutoff: str) -> int:
        terminal = (
            "completed",
            "partial",
            "failed",
            "cancelled",
            "skipped",
        )
        with self._factory() as session:
            batch_ids = list(
                session.scalars(
                    select(ScheduledBatchRow.id).where(
                        ScheduledBatchRow.status.in_(terminal),
                        ScheduledBatchRow.created_at < cutoff,
                    )
                )
            )
            if not batch_ids:
                return 0
            session.execute(
                delete(AutomationAuditEventRow).where(
                    AutomationAuditEventRow.batch_id.in_(batch_ids)
                )
            )
            session.execute(delete(ScheduledBatchRow).where(ScheduledBatchRow.id.in_(batch_ids)))
            session.commit()
            return len(batch_ids)

    # ------------------------------------------------------------------
    # Row conversion
    # ------------------------------------------------------------------
    @staticmethod
    def _schedule_row(schedule: Schedule) -> ScheduleRow:
        return ScheduleRow(
            id=schedule.id,
            name=schedule.name,
            recurrence_type=schedule.recurrence_type.value,
            interval_minutes=schedule.interval_minutes,
            time_of_day=schedule.time_of_day,
            weekday=schedule.weekday,
            timezone=schedule.timezone,
            scope_type=schedule.scope_type.value,
            repository_id=schedule.repository_id,
            group_id=schedule.group_id,
            goal=schedule.goal,
            mode=schedule.mode.value,
            state=schedule.state.value,
            next_run_at=schedule.next_run_at,
            last_run_at=schedule.last_run_at,
            created_by=schedule.created_by,
            created_at=schedule.created_at,
            updated_at=schedule.updated_at,
            deleted_at=schedule.deleted_at,
        )

    @staticmethod
    def _batch_row(batch: ScheduledBatch) -> ScheduledBatchRow:
        return ScheduledBatchRow(
            id=batch.id,
            schedule_id=batch.schedule_id,
            goal=batch.goal,
            mode=batch.mode.value,
            occurrence_at=batch.occurrence_at,
            trigger=batch.trigger.value,
            status=batch.status.value,
            reason_code=batch.reason_code,
            reason=batch.reason,
            started_at=batch.started_at,
            finished_at=batch.finished_at,
            total_items=batch.total_items,
            queued_count=batch.queued_count,
            running_count=batch.running_count,
            awaiting_human_count=batch.awaiting_human_count,
            succeeded_count=batch.succeeded_count,
            analyzed_count=batch.analyzed_count,
            no_candidate_count=batch.no_candidate_count,
            guardrail_blocked_count=batch.guardrail_blocked_count,
            failed_count=batch.failed_count,
            skipped_count=batch.skipped_count,
            cancelled_count=batch.cancelled_count,
            deferred_count=batch.deferred_count,
            created_at=batch.created_at,
        )

    @staticmethod
    def _item_row(item: BatchItem) -> BatchItemRow:
        return BatchItemRow(
            id=item.id,
            batch_id=item.batch_id,
            repository_id=item.repository_id,
            run_id=item.run_id,
            status=item.status.value,
            reason_code=item.reason_code,
            reason=item.reason,
            created_at=item.created_at,
            started_at=item.started_at,
            finished_at=item.finished_at,
        )

    @staticmethod
    def _event(row: AutomationAuditEventRow) -> AutomationAuditEvent:
        return AutomationAuditEvent(
            id=row.id,
            schedule_id=row.schedule_id,
            batch_id=row.batch_id,
            item_id=row.item_id,
            actor_type=row.actor_type,
            actor_id=row.actor_id,
            action=row.action,
            occurred_at=row.occurred_at,
            details=json.loads(row.details_json or "{}"),
        )
