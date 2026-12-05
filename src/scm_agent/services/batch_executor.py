from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor

from scm_agent.adapters.persistence.scheduling_store import SchedulingStore
from scm_agent.config import Settings
from scm_agent.domain.enums import ActorType, DryRunOutcome, RunMode, RunStatus
from scm_agent.domain.errors import ConcurrentRunError
from scm_agent.domain.models import utc_now
from scm_agent.domain.scheduling import (
    TERMINAL_BATCH_STATUSES,
    BatchItem,
    BatchItemStatus,
    BatchStatus,
    ScheduledBatch,
)
from scm_agent.services.automation_audit_service import AutomationAuditService
from scm_agent.services.batch_service import BatchService
from scm_agent.services.run_service import RunService


class BatchExecutor:
    def __init__(
        self,
        *,
        store: SchedulingStore,
        batch_service: BatchService,
        run_service: RunService,
        settings: Settings,
        audit: AutomationAuditService,
    ) -> None:
        self._store = store
        self._batch_service = batch_service
        self._run_service = run_service
        self._settings = settings
        self._audit = audit

    def run_batch(self, batch_id: str) -> ScheduledBatch:
        batch = self._batch_service.get(batch_id)
        if batch.status in TERMINAL_BATCH_STATUSES:
            return batch
        if batch.status is BatchStatus.QUEUED:
            batch = (
                self._store.update_batch(
                    batch_id,
                    status=BatchStatus.RUNNING.value,
                    started_at=utc_now(),
                )
                or batch
            )
            self._audit.record(
                "batch.started",
                schedule_id=batch.schedule_id,
                batch_id=batch.id,
            )
        queued = self._store.list_items(batch_id, status=BatchItemStatus.QUEUED.value)
        if not queued:
            return self._batch_service.refresh(batch_id)
        deadline = time.monotonic() + self._settings.batch_time_budget_seconds
        workers = max(1, min(self._settings.max_concurrent_runs, len(queued)))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(self._execute_item, batch, item, deadline) for item in queued]
            for future in futures:
                future.result()
        return self._batch_service.refresh(batch_id)

    def _execute_item(self, batch: ScheduledBatch, item: BatchItem, deadline: float) -> None:
        current_batch = self._store.get_batch(batch.id)
        if current_batch is not None and current_batch.status is BatchStatus.CANCELLED:
            self._batch_service.update_item(
                item.id,
                status=BatchItemStatus.CANCELLED,
                reason_code="batch_cancelled",
                reason="Batch was cancelled before the item started",
                finished=True,
            )
            return
        if time.monotonic() > deadline:
            self._batch_service.update_item(
                item.id,
                status=BatchItemStatus.DEFERRED,
                reason_code="time_budget",
                reason="The batch time budget was exhausted before this item started",
                finished=True,
            )
            self._audit.record(
                "item.deferred",
                batch_id=batch.id,
                item_id=item.id,
                details={"reason_code": "time_budget"},
            )
            return
        repository = self._store.get_repository(item.repository_id)
        if repository is None or not repository.is_active:
            self._skip(item, "inactive_repository", "Repository is missing or inactive")
            return
        if self._store.has_active_run(repository.id):
            self._skip(item, "active_run", "Repository already has an active run")
            return
        if self._store.has_open_pull_request(repository.id):
            self._skip(item, "open_pull_request", "Repository already has an open Draft PR")
            return
        try:
            run = self._run_service.create_run(
                repository,
                requested_by="scheduler",
                goal=batch.goal,
                actor_type=ActorType.SYSTEM,
                mode=batch.mode,
            )
        except ConcurrentRunError:
            self._skip(item, "active_run", "Repository already has an active run")
            return
        self._batch_service.update_item(
            item.id,
            status=BatchItemStatus.RUNNING,
            run_id=run.id,
            started=True,
        )
        self._audit.record(
            "item.started",
            schedule_id=batch.schedule_id,
            batch_id=batch.id,
            item_id=item.id,
            details={"repository_id": repository.id, "run_id": run.id},
        )
        try:
            finished_run = self._run_service.execute_run(run.id, goal=batch.goal)
        except Exception as exc:  # pragma: no cover - defensive
            self._finish(
                item,
                BatchItemStatus.FAILED,
                reason_code="run_failed",
                reason=str(exc),
            )
            return
        if finished_run.mode is RunMode.DRY_RUN:
            self._finish_dry_run(item, finished_run)
        elif finished_run.status is RunStatus.AWAITING_HUMAN:
            self._finish(item, BatchItemStatus.AWAITING_HUMAN)
        elif finished_run.status is RunStatus.COMPLETED:
            self._finish(item, BatchItemStatus.SUCCEEDED)
        elif finished_run.status is RunStatus.FAILED:
            self._finish(
                item,
                BatchItemStatus.FAILED,
                reason_code=finished_run.error_code or "run_failed",
                reason=finished_run.error_message or "Run failed",
            )
        elif finished_run.status is RunStatus.ABANDONED:
            self._finish(
                item,
                BatchItemStatus.SKIPPED,
                reason_code=finished_run.error_code or "abandoned",
                reason=finished_run.error_message or "Run abandoned",
            )
        else:
            self._finish(
                item,
                BatchItemStatus.FAILED,
                reason_code="unexpected_run_status",
                reason=f"Unexpected run status {finished_run.status.value}",
            )

    def _skip(self, item: BatchItem, code: str, reason: str) -> None:
        self._batch_service.update_item(
            item.id,
            status=BatchItemStatus.SKIPPED,
            reason_code=code,
            reason=reason,
            finished=True,
        )
        self._audit.record(
            "item.skipped",
            batch_id=item.batch_id,
            item_id=item.id,
            details={"reason_code": code, "reason": reason},
        )

    def _finish_dry_run(self, item: BatchItem, run: object) -> None:
        outcome = getattr(run, "analysis_outcome", None)
        status = getattr(run, "status", None)
        if outcome is DryRunOutcome.ANALYSIS_COMPLETED:
            self._finish(item, BatchItemStatus.SUCCEEDED)
        elif outcome in {DryRunOutcome.NO_CANDIDATE, DryRunOutcome.GUARDRAIL_BLOCKED}:
            self._finish(
                item,
                BatchItemStatus.SKIPPED,
                reason_code=outcome.value,
                reason=f"Dry-run outcome: {outcome.value}",
            )
        elif outcome is DryRunOutcome.INTERRUPTED or status is RunStatus.ABANDONED:
            self._finish(
                item,
                BatchItemStatus.SKIPPED,
                reason_code="interrupted",
                reason="Dry-run was interrupted",
            )
        else:
            code = getattr(run, "error_code", None) or (outcome.value if outcome else "run_failed")
            message = getattr(run, "error_message", None) or "Dry-run failed"
            self._finish(
                item,
                BatchItemStatus.FAILED,
                reason_code=code,
                reason=message,
            )

    def _finish(
        self,
        item: BatchItem,
        status: BatchItemStatus,
        *,
        reason_code: str | None = None,
        reason: str | None = None,
    ) -> None:
        self._batch_service.update_item(
            item.id,
            status=status,
            reason_code=reason_code,
            reason=reason,
            finished=True,
        )
        self._audit.record(
            f"item.{status.value}",
            batch_id=item.batch_id,
            item_id=item.id,
            details={"reason_code": reason_code, "reason": reason},
        )
