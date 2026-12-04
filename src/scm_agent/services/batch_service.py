from __future__ import annotations

import uuid

from scm_agent.adapters.persistence.scheduling_store import SchedulingStore
from scm_agent.domain.enums import RunMode
from scm_agent.domain.errors import NotFoundError
from scm_agent.domain.models import utc_now
from scm_agent.domain.scheduling import (
    TERMINAL_BATCH_STATUSES,
    BatchItem,
    BatchItemStatus,
    BatchStatus,
    BatchTrigger,
    Schedule,
    ScheduledBatch,
)
from scm_agent.services.automation_audit_service import AutomationAuditService


class BatchService:
    def __init__(self, store: SchedulingStore, audit: AutomationAuditService) -> None:
        self._store = store
        self._audit = audit

    def create_batch(
        self,
        schedule: Schedule,
        *,
        repository_ids: list[str],
        trigger: BatchTrigger,
        occurrence_at: str | None = None,
        goal: str | None = None,
        mode: RunMode | None = None,
    ) -> ScheduledBatch:
        now = utc_now()
        unique_ids = list(dict.fromkeys(repository_ids))
        batch = ScheduledBatch(
            id=str(uuid.uuid4()),
            schedule_id=schedule.id,
            goal=goal or schedule.goal,
            mode=mode or schedule.mode,
            occurrence_at=occurrence_at,
            trigger=trigger,
            status=BatchStatus.QUEUED,
            total_items=len(unique_ids),
            queued_count=len(unique_ids),
            created_at=now,
        )
        items = [
            BatchItem(
                id=str(uuid.uuid4()),
                batch_id=batch.id,
                repository_id=repository_id,
                status=BatchItemStatus.QUEUED,
                created_at=now,
            )
            for repository_id in unique_ids
        ]
        self._store.create_batch_with_items(batch, items)
        self._audit.record(
            "batch.created",
            schedule_id=schedule.id,
            batch_id=batch.id,
            details={
                "trigger": trigger.value,
                "total_items": len(unique_ids),
                "occurrence_at": occurrence_at,
                "mode": (mode or schedule.mode).value,
            },
        )
        return batch

    def create_skipped_batch(
        self,
        schedule: Schedule,
        *,
        occurrence_at: str | None,
        reason_code: str,
        reason: str,
    ) -> ScheduledBatch:
        now = utc_now()
        batch = ScheduledBatch(
            id=str(uuid.uuid4()),
            schedule_id=schedule.id,
            goal=schedule.goal,
            mode=schedule.mode,
            occurrence_at=occurrence_at,
            trigger=BatchTrigger.SCHEDULED,
            status=BatchStatus.SKIPPED,
            reason_code=reason_code,
            reason=reason,
            finished_at=now,
            created_at=now,
        )
        self._store.add_batch(batch)
        self._audit.record(
            "batch.skipped",
            schedule_id=schedule.id,
            batch_id=batch.id,
            details={"reason_code": reason_code, "reason": reason},
        )
        return batch

    def get(self, batch_id: str) -> ScheduledBatch:
        batch = self._store.get_batch(batch_id)
        if batch is None:
            raise NotFoundError(f"Batch {batch_id} was not found")
        return batch

    def list_batches(
        self,
        *,
        schedule_id: str | None = None,
        status: str | None = None,
        limit: int = 20,
    ) -> list[ScheduledBatch]:
        return self._store.list_batches(schedule_id=schedule_id, status=status, limit=limit)

    def items(self, batch_id: str) -> list[BatchItem]:
        return self._store.list_items(batch_id)

    def queued_batches(self, limit: int = 20) -> list[ScheduledBatch]:
        return self._store.list_batches(status=BatchStatus.QUEUED.value, limit=limit)

    def update_item(
        self,
        item_id: str,
        *,
        status: BatchItemStatus,
        reason_code: str | None = None,
        reason: str | None = None,
        run_id: str | None = None,
        started: bool = False,
        finished: bool = False,
    ) -> BatchItem | None:
        now = utc_now()
        fields: dict[str, object] = {
            "status": status.value,
            "reason_code": reason_code,
            "reason": reason,
        }
        if run_id is not None:
            fields["run_id"] = run_id
        if started:
            fields["started_at"] = now
        if finished:
            fields["finished_at"] = now
        return self._store.update_item(item_id, **fields)

    def refresh(self, batch_id: str) -> ScheduledBatch:
        batch = self.get(batch_id)
        counts = self._store.count_items_by_status(batch_id)
        total = sum(counts.values())
        terminal = (
            counts.get(BatchItemStatus.FAILED.value, 0)
            + counts.get(BatchItemStatus.SKIPPED.value, 0)
            + counts.get(BatchItemStatus.CANCELLED.value, 0)
            + counts.get(BatchItemStatus.DEFERRED.value, 0)
            + counts.get(BatchItemStatus.AWAITING_HUMAN.value, 0)
            + counts.get(BatchItemStatus.SUCCEEDED.value, 0)
        )
        finished = (
            terminal == total
            and counts.get(BatchItemStatus.QUEUED.value, 0) == 0
            and counts.get(BatchItemStatus.RUNNING.value, 0) == 0
        )
        status = batch.status
        if batch.status is not BatchStatus.CANCELLED and finished:
            if total == 0:
                status = BatchStatus.SKIPPED
            elif counts.get(BatchItemStatus.FAILED.value, 0) == total:
                status = BatchStatus.FAILED
            elif counts.get(BatchItemStatus.SKIPPED.value, 0) == total:
                status = BatchStatus.SKIPPED
            elif counts.get(BatchItemStatus.CANCELLED.value, 0) == total:
                status = BatchStatus.CANCELLED
            elif (
                counts.get(BatchItemStatus.AWAITING_HUMAN.value, 0)
                + counts.get(BatchItemStatus.SUCCEEDED.value, 0)
                == total
            ):
                status = BatchStatus.COMPLETED
            else:
                status = BatchStatus.PARTIAL
        items = self._store.list_items(batch_id)
        analyzed = 0
        no_candidate = 0
        guardrail_blocked = 0
        if batch.mode is RunMode.DRY_RUN:
            analyzed = sum(1 for item in items if item.status is BatchItemStatus.SUCCEEDED)
            no_candidate = sum(
                1
                for item in items
                if item.status is BatchItemStatus.SKIPPED and item.reason_code == "no_candidate"
            )
            guardrail_blocked = sum(
                1
                for item in items
                if item.status is BatchItemStatus.SKIPPED
                and item.reason_code == "guardrail_blocked"
            )
        fields: dict[str, object] = {
            "total_items": total,
            "queued_count": counts.get(BatchItemStatus.QUEUED.value, 0),
            "running_count": counts.get(BatchItemStatus.RUNNING.value, 0),
            "awaiting_human_count": counts.get(BatchItemStatus.AWAITING_HUMAN.value, 0),
            "succeeded_count": counts.get(BatchItemStatus.SUCCEEDED.value, 0),
            "analyzed_count": analyzed,
            "no_candidate_count": no_candidate,
            "guardrail_blocked_count": guardrail_blocked,
            "failed_count": counts.get(BatchItemStatus.FAILED.value, 0),
            "skipped_count": counts.get(BatchItemStatus.SKIPPED.value, 0),
            "cancelled_count": counts.get(BatchItemStatus.CANCELLED.value, 0),
            "deferred_count": counts.get(BatchItemStatus.DEFERRED.value, 0),
            "status": status.value,
        }
        if finished and batch.finished_at is None:
            fields["finished_at"] = utc_now()
        updated = self._store.update_batch(batch_id, **fields)
        return updated or batch

    def cancel_batch(
        self, batch_id: str, *, actor_id: str = "cli", reason: str = "operator cancelled"
    ) -> ScheduledBatch:
        batch = self.get(batch_id)
        if batch.status in TERMINAL_BATCH_STATUSES:
            return batch
        for item in self._store.list_items(batch_id):
            if item.status in {BatchItemStatus.QUEUED, BatchItemStatus.DEFERRED}:
                self.update_item(
                    item.id,
                    status=BatchItemStatus.CANCELLED,
                    reason_code="batch_cancelled",
                    reason=reason,
                    finished=True,
                )
        updated = self._store.update_batch(
            batch_id,
            status=BatchStatus.CANCELLED.value,
            reason_code="batch_cancelled",
            reason=reason,
            finished_at=utc_now(),
        )
        self._audit.record(
            "batch.cancelled",
            actor_type="human",
            actor_id=actor_id,
            schedule_id=batch.schedule_id,
            batch_id=batch.id,
            details={"reason": reason},
        )
        return updated or batch

    def cancel_item(
        self,
        batch_id: str,
        repository_id: str,
        *,
        actor_id: str = "cli",
        reason: str = "operator cancelled",
    ) -> BatchItem:
        for item in self._store.list_items(batch_id):
            if item.repository_id == repository_id:
                if item.status not in {
                    BatchItemStatus.QUEUED,
                    BatchItemStatus.DEFERRED,
                    BatchItemStatus.RUNNING,
                }:
                    return item
                updated = self.update_item(
                    item.id,
                    status=BatchItemStatus.CANCELLED,
                    reason_code="operator_cancelled",
                    reason=reason,
                    finished=True,
                )
                self._audit.record(
                    "item.cancelled",
                    actor_type="human",
                    actor_id=actor_id,
                    schedule_id=None,
                    batch_id=batch_id,
                    item_id=item.id,
                    details={"repository_id": repository_id, "reason": reason},
                )
                self.refresh(batch_id)
                return updated or item
        raise NotFoundError(f"Repository {repository_id} is not part of batch {batch_id}")
