from __future__ import annotations

import uuid

from scm_agent.adapters.persistence.repositories import SqliteStore
from scm_agent.domain.enums import DecisionAction, RunOutcome, RunStatus
from scm_agent.domain.models import HumanDecision, MaintenanceRun, utc_now
from scm_agent.domain.ports import RepositoryHost
from scm_agent.services.audit_service import AuditService


class DecisionSyncService:
    def __init__(self, store: SqliteStore, host: RepositoryHost, audit: AuditService) -> None:
        self._store = store
        self._host = host
        self._audit = audit

    def sync(self, run: MaintenanceRun) -> MaintenanceRun:
        repo = self._store.get_repository(run.repository_id)
        pr = self._store.get_pull_request_for_run(run.id)
        if repo is None or pr is None:
            return run
        info = self._host.get_pull_request(repo.owner, repo.name, pr.number)
        existing = {
            (d.reviewer, d.action.value, d.decided_at)
            for d in self._store.list_human_decisions(run.id)
        }
        for review in self._host.list_reviews(repo.owner, repo.name, pr.number):
            action = {
                "APPROVED": DecisionAction.APPROVED,
                "CHANGES_REQUESTED": DecisionAction.CHANGES_REQUESTED,
                "COMMENTED": DecisionAction.COMMENTED,
            }.get(review.state.upper())
            if action is None:
                continue
            decided_at = review.submitted_at or utc_now()
            key = (review.reviewer, action.value, decided_at)
            if key in existing:
                continue
            self._store.add_human_decision(
                HumanDecision(
                    id=str(uuid.uuid4()),
                    run_id=run.id,
                    pr_number=pr.number,
                    reviewer=review.reviewer,
                    action=action,
                    decided_at=decided_at,
                    recorded_at=utc_now(),
                )
            )
            self._audit.record(
                run.id,
                f"human.{action.value}",
                details={"reviewer": review.reviewer},
            )
        updated_pr = pr.model_copy(
            update={
                "state": info.state,
                "is_draft": info.is_draft,
                "updated_at": utc_now(),
                "merged_at": info.merged_at,
                "closed_at": info.closed_at,
            }
        )
        self._store.upsert_pull_request(updated_pr)
        if info.state.value == "merged":
            return self._complete(run, RunOutcome.MERGED, "human.merged")
        if info.state.value == "closed":
            return self._complete(run, RunOutcome.CLOSED_UNMERGED, "human.closed")
        return run

    def _complete(self, run: MaintenanceRun, outcome: RunOutcome, event: str) -> MaintenanceRun:
        now = utc_now()
        updated = self._store.update_run(
            run.id,
            status=RunStatus.COMPLETED.value,
            outcome=outcome.value,
            finished_at=now,
        )
        self._audit.record(run.id, event, details={"outcome": outcome.value})
        self._audit.record(run.id, "run.completed", details={"outcome": outcome.value})
        return updated or run
