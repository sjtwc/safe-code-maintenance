from __future__ import annotations

from datetime import UTC, datetime
from typing import Protocol

from scm_agent.adapters.persistence.scheduling_store import SchedulingStore
from scm_agent.config import Settings
from scm_agent.domain.models import utc_now
from scm_agent.domain.recurrence import next_occurrence
from scm_agent.domain.scheduling import (
    BatchTrigger,
    Schedule,
    ScheduledBatch,
    ScopeType,
)
from scm_agent.services.automation_audit_service import AutomationAuditService
from scm_agent.services.batch_service import BatchService
from scm_agent.services.schedule_service import ScheduleService
from scm_agent.services.scheduler_lease import SchedulerLeaseService


def _parse(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)


class BatchRunner(Protocol):
    def run_batch(self, batch_id: str) -> ScheduledBatch: ...


class SchedulerService:
    def __init__(
        self,
        *,
        store: SchedulingStore,
        schedules: ScheduleService,
        batches: BatchService,
        executor: BatchRunner,
        settings: Settings,
        audit: AutomationAuditService,
        lease: SchedulerLeaseService,
    ) -> None:
        self._store = store
        self._schedules = schedules
        self._batches = batches
        self._executor = executor
        self._settings = settings
        self._audit = audit
        self.lease = lease

    def tick(self, now: str | None = None) -> dict[str, int | bool]:
        now_iso = now or utc_now()
        if not self.lease.acquire(now_iso):
            return {
                "batches_created": 0,
                "batches_skipped": 0,
                "items_created": 0,
                "schedules_processed": 0,
                "lease_held": True,
            }
        due = self._store.list_due_schedules(now_iso, limit=self._settings.scheduler_catchup_limit)
        batches_created = 0
        batches_skipped = 0
        items_created = 0
        for schedule in due:
            occurrence = schedule.next_run_at
            if not occurrence:
                continue
            if self._store.find_scheduled_batch(schedule.id, occurrence) is not None:
                self._schedules.advance(schedule, occurrence)
                continue
            if self._store.running_batch_for_schedule(schedule.id) is not None:
                self._batches.create_skipped_batch(
                    schedule,
                    occurrence_at=occurrence,
                    reason_code="previous_occurrence_running",
                    reason="The previous occurrence is still running",
                )
                self._schedules.advance(schedule, occurrence)
                batches_skipped += 1
                continue
            occurrence_dt = _parse(occurrence)
            now_dt = _parse(now_iso)
            if (now_dt - occurrence_dt).total_seconds() > self._settings.schedule_grace_seconds:
                self._batches.create_skipped_batch(
                    schedule,
                    occurrence_at=occurrence,
                    reason_code="missed_grace_window",
                    reason="The occurrence is outside the grace window",
                )
                self._schedules.advance(schedule, occurrence)
                batches_skipped += 1
                continue
            repository_ids = self.resolve_scope(schedule)
            if not repository_ids:
                self._batches.create_skipped_batch(
                    schedule,
                    occurrence_at=occurrence,
                    reason_code="empty_group",
                    reason="The schedule has no eligible repositories",
                )
                self._schedules.advance(schedule, occurrence)
                batches_skipped += 1
                continue
            batch = self._batches.create_batch(
                schedule,
                repository_ids=repository_ids,
                trigger=BatchTrigger.SCHEDULED,
                occurrence_at=occurrence,
            )
            self._schedules.advance(schedule, occurrence)
            batches_created += 1
            items_created += batch.total_items
        self.lease.renew(now_iso)
        return {
            "batches_created": batches_created,
            "batches_skipped": batches_skipped,
            "items_created": items_created,
            "schedules_processed": len(due),
            "lease_held": True,
        }

    def resolve_scope(self, schedule: Schedule) -> list[str]:
        if schedule.scope_type is ScopeType.REPOSITORY:
            repository_id = schedule.repository_id
            if repository_id and self._store.repository_is_active(repository_id):
                return [repository_id]
            return []
        group_id = schedule.group_id
        if not group_id:
            return []
        repository_ids = [
            repository_id
            for repository_id in dict.fromkeys(self._store.list_group_repository_ids(group_id))
            if self._store.repository_is_active(repository_id)
        ]
        return repository_ids[: self._settings.max_repositories_per_batch]

    def create_manual_batch(self, schedule: Schedule, *, actor_id: str = "cli") -> ScheduledBatch:
        repository_ids = self.resolve_scope(schedule)
        batch = self._batches.create_batch(
            schedule,
            repository_ids=repository_ids,
            trigger=BatchTrigger.MANUAL,
        )
        self._audit.record(
            "schedule.triggered",
            actor_type="human",
            actor_id=actor_id,
            schedule_id=schedule.id,
            batch_id=batch.id,
            details={"trigger": "manual", "repositories": repository_ids},
        )
        return batch

    def run_now(self, schedule_id: str, *, actor_id: str = "cli") -> ScheduledBatch:
        schedule = self._schedules.get(schedule_id)
        batch = self.create_manual_batch(schedule, actor_id=actor_id)
        return self._executor.run_batch(batch.id)

    def execute_queued_batches(self) -> list[ScheduledBatch]:
        results: list[ScheduledBatch] = []
        for batch in self._batches.queued_batches():
            results.append(self._executor.run_batch(batch.id))
        return results

    def execute_pending(self) -> None:
        self.execute_queued_batches()

    @staticmethod
    def next_run(schedule: Schedule, after: str) -> str:
        return (
            next_occurrence(schedule, _parse(after))
            .replace(microsecond=0)
            .isoformat()
            .replace("+00:00", "Z")
        )
