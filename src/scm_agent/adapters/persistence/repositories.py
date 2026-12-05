from __future__ import annotations

import json
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from scm_agent.adapters.persistence.models import (
    ArtifactRow,
    AuditEventRow,
    CandidateRow,
    ChangeSetRow,
    GuardrailSnapshotRow,
    HumanDecisionRow,
    PullRequestRow,
    RepositoryConnectionRow,
    RunRow,
    ValidationResultRow,
)
from scm_agent.domain.enums import (
    TERMINAL_RUN_STATUSES,
    ActorType,
    CandidateKind,
    GuardrailStatus,
    RiskLevel,
    RunStatus,
    ValidationPhase,
    ValidationStatus,
)
from scm_agent.domain.models import (
    AuditEvent,
    CandidateChange,
    DraftPullRequest,
    GuardrailPolicy,
    HumanDecision,
    MaintenanceRun,
    ProposedChangeSet,
    RepositoryConnection,
    ValidationResult,
    utc_now,
)

SessionFactory = sessionmaker[Session]


def _loads(value: str | None) -> Any:
    if not value:
        return None
    return json.loads(value)


class SqliteStore:
    """Persistence facade over the domain tables."""

    def __init__(self, session_factory: SessionFactory) -> None:
        self._factory = session_factory

    @property
    def factory(self) -> SessionFactory:
        """Expose the session factory so sibling stores share one database."""

        return self._factory

    # ------------------------------------------------------------------
    # Repositories
    # ------------------------------------------------------------------
    def add_repository(self, repo: RepositoryConnection) -> None:
        with self._factory() as session:
            session.add(
                RepositoryConnectionRow(
                    id=repo.id,
                    provider=repo.provider,
                    owner=repo.owner,
                    name=repo.name,
                    default_branch=repo.default_branch,
                    bot_fork_owner=repo.bot_fork_owner,
                    check_commands_json=json.dumps(repo.check_commands),
                    is_active=repo.is_active,
                    created_at=repo.created_at,
                    updated_at=repo.updated_at,
                )
            )
            session.commit()

    def get_repository(self, repo_id: str) -> RepositoryConnection | None:
        with self._factory() as session:
            row = session.get(RepositoryConnectionRow, repo_id)
            return self._repo(row) if row else None

    def find_repository(self, owner: str, name: str) -> RepositoryConnection | None:
        with self._factory() as session:
            row = session.scalar(
                select(RepositoryConnectionRow).where(
                    RepositoryConnectionRow.owner == owner,
                    RepositoryConnectionRow.name == name,
                )
            )
            return self._repo(row) if row else None

    def list_repositories(self) -> list[RepositoryConnection]:
        with self._factory() as session:
            rows = session.scalars(
                select(RepositoryConnectionRow).order_by(RepositoryConnectionRow.owner)
            ).all()
            return [self._repo(row) for row in rows]

    def remove_repository(self, repo_id: str) -> None:
        with self._factory() as session:
            row = session.get(RepositoryConnectionRow, repo_id)
            if row:
                session.delete(row)
                session.commit()

    # ------------------------------------------------------------------
    # Runs
    # ------------------------------------------------------------------
    def create_run(self, run: MaintenanceRun) -> None:
        with self._factory() as session:
            session.add(self._run_row(run))
            session.commit()

    def get_run(self, run_id: str) -> MaintenanceRun | None:
        with self._factory() as session:
            row = session.get(RunRow, run_id)
            return self._run(row) if row else None

    def update_run(self, run_id: str, **fields: object) -> MaintenanceRun | None:
        with self._factory() as session:
            row = session.get(RunRow, run_id)
            if row is None:
                return None
            for key, value in fields.items():
                if hasattr(row, key):
                    setattr(row, key, value)
            row.updated_at = utc_now()
            session.commit()
            session.refresh(row)
            return self._run(row)

    def list_runs(
        self,
        *,
        repository_id: str | None = None,
        status: str | None = None,
        limit: int = 20,
    ) -> list[MaintenanceRun]:
        with self._factory() as session:
            stmt = select(RunRow).order_by(RunRow.created_at.desc()).limit(limit)
            if repository_id:
                stmt = stmt.where(RunRow.repository_id == repository_id)
            if status:
                stmt = stmt.where(RunRow.status == status)
            return [self._run(row) for row in session.scalars(stmt).all()]

    def active_run_for_repository(self, repo_id: str) -> MaintenanceRun | None:
        terminal = [status.value for status in TERMINAL_RUN_STATUSES]
        with self._factory() as session:
            row = session.scalar(
                select(RunRow)
                .where(
                    RunRow.repository_id == repo_id,
                    RunRow.status.not_in(terminal),
                )
                .order_by(RunRow.created_at.desc())
                .limit(1)
            )
            return self._run(row) if row else None

    def count_active_runs(self) -> int:
        terminal = [status.value for status in TERMINAL_RUN_STATUSES]
        with self._factory() as session:
            return int(
                session.scalar(
                    select(func.count()).select_from(RunRow).where(RunRow.status.not_in(terminal))
                )
                or 0
            )

    # ------------------------------------------------------------------
    # Candidates
    # ------------------------------------------------------------------
    def add_candidate(self, candidate: CandidateChange) -> None:
        with self._factory() as session:
            session.add(
                CandidateRow(
                    id=candidate.id,
                    run_id=candidate.run_id,
                    kind=candidate.kind.value,
                    target=candidate.target,
                    summary=candidate.summary,
                    rationale=candidate.rationale,
                    confidence=candidate.confidence,
                    risk=candidate.risk.value,
                    evidence_json=json.dumps(candidate.evidence),
                    selected=candidate.selected,
                    rejection_reason=candidate.rejection_reason,
                    created_at=candidate.created_at,
                )
            )
            session.commit()

    def select_candidate(
        self, run_id: str, candidate_id: str, rejections: dict[str, str] | None = None
    ) -> None:
        rejections = rejections or {}
        with self._factory() as session:
            rows = session.scalars(select(CandidateRow).where(CandidateRow.run_id == run_id)).all()
            for row in rows:
                row.selected = row.id == candidate_id
                if row.id == candidate_id:
                    row.rejection_reason = None
                elif row.id in rejections:
                    row.rejection_reason = rejections[row.id]
            session.commit()

    def list_candidates(self, run_id: str) -> list[CandidateChange]:
        with self._factory() as session:
            rows = session.scalars(
                select(CandidateRow)
                .where(CandidateRow.run_id == run_id)
                .order_by(CandidateRow.created_at)
            ).all()
            return [self._candidate(row) for row in rows]

    # ------------------------------------------------------------------
    # Change sets
    # ------------------------------------------------------------------
    def add_change_set(self, change_set: ProposedChangeSet) -> None:
        with self._factory() as session:
            session.add(
                ChangeSetRow(
                    id=change_set.id,
                    run_id=change_set.run_id,
                    branch_name=change_set.branch_name,
                    base_sha=change_set.base_sha,
                    head_sha=change_set.head_sha,
                    files_changed=change_set.files_changed,
                    lines_added=change_set.lines_added,
                    lines_removed=change_set.lines_removed,
                    diff_summary=change_set.diff_summary,
                    scope_ok=change_set.scope_ok,
                    created_at=change_set.created_at,
                )
            )
            session.commit()

    def get_change_set(self, run_id: str) -> ProposedChangeSet | None:
        with self._factory() as session:
            row = session.scalar(select(ChangeSetRow).where(ChangeSetRow.run_id == run_id))
            return self._change_set(row) if row else None

    def update_change_set(self, run_id: str, **fields: object) -> ProposedChangeSet | None:
        with self._factory() as session:
            row = session.scalar(select(ChangeSetRow).where(ChangeSetRow.run_id == run_id))
            if row is None:
                return None
            for key, value in fields.items():
                if hasattr(row, key):
                    setattr(row, key, value)
            session.commit()
            session.refresh(row)
            return self._change_set(row)

    # ------------------------------------------------------------------
    # Pull requests
    # ------------------------------------------------------------------
    def upsert_pull_request(self, pr: DraftPullRequest) -> None:
        with self._factory() as session:
            row = session.scalar(select(PullRequestRow).where(PullRequestRow.run_id == pr.run_id))
            if row is None:
                row = PullRequestRow(id=pr.id, run_id=pr.run_id)
                session.add(row)
            row.repository_id = pr.repository_id
            row.number = pr.number
            row.url = pr.url
            row.head_ref = pr.head_ref
            row.base_ref = pr.base_ref
            row.state = pr.state.value
            row.is_draft = pr.is_draft
            row.created_at = pr.created_at
            row.updated_at = pr.updated_at
            row.merged_at = pr.merged_at
            row.closed_at = pr.closed_at
            session.commit()

    def get_pull_request_for_run(self, run_id: str) -> DraftPullRequest | None:
        with self._factory() as session:
            row = session.scalar(select(PullRequestRow).where(PullRequestRow.run_id == run_id))
            return self._pr(row) if row else None

    # ------------------------------------------------------------------
    # Validations
    # ------------------------------------------------------------------
    def add_validation(self, validation: ValidationResult) -> None:
        with self._factory() as session:
            session.add(
                ValidationResultRow(
                    id=validation.id,
                    run_id=validation.run_id,
                    phase=validation.phase.value,
                    attempt=validation.attempt,
                    status=validation.status.value,
                    checks_json=json.dumps(validation.checks),
                    started_at=validation.started_at,
                    finished_at=validation.finished_at,
                    log_ref=validation.log_ref,
                )
            )
            session.commit()

    def list_validations(self, run_id: str) -> list[ValidationResult]:
        with self._factory() as session:
            rows = session.scalars(
                select(ValidationResultRow)
                .where(ValidationResultRow.run_id == run_id)
                .order_by(ValidationResultRow.started_at)
            ).all()
            return [self._validation(row) for row in rows]

    # ------------------------------------------------------------------
    # Audit
    # ------------------------------------------------------------------
    def add_audit_event(
        self,
        run_id: str,
        actor_type: ActorType,
        actor_id: str,
        action: str,
        details: dict[str, Any] | None = None,
    ) -> AuditEvent:
        with self._factory() as session:
            max_seq = session.scalar(
                select(func.max(AuditEventRow.seq)).where(AuditEventRow.run_id == run_id)
            )
            seq = int(max_seq or 0) + 1
            row = AuditEventRow(
                run_id=run_id,
                seq=seq,
                occurred_at=utc_now(),
                actor_type=actor_type.value,
                actor_id=actor_id,
                action=action,
                details_json=json.dumps(details or {}),
            )
            session.add(row)
            session.commit()
            session.refresh(row)
            return self._audit(row)

    def list_audit_events(self, run_id: str) -> list[AuditEvent]:
        with self._factory() as session:
            rows = session.scalars(
                select(AuditEventRow)
                .where(AuditEventRow.run_id == run_id)
                .order_by(AuditEventRow.seq)
            ).all()
            return [self._audit(row) for row in rows]

    # ------------------------------------------------------------------
    # Human decisions
    # ------------------------------------------------------------------
    def add_human_decision(self, decision: HumanDecision) -> None:
        with self._factory() as session:
            session.add(
                HumanDecisionRow(
                    id=decision.id,
                    run_id=decision.run_id,
                    pr_number=decision.pr_number,
                    reviewer=decision.reviewer,
                    action=decision.action.value,
                    comment=decision.comment,
                    decided_at=decision.decided_at,
                    recorded_at=decision.recorded_at,
                )
            )
            session.commit()

    def list_human_decisions(self, run_id: str) -> list[HumanDecision]:
        with self._factory() as session:
            rows = session.scalars(
                select(HumanDecisionRow)
                .where(HumanDecisionRow.run_id == run_id)
                .order_by(HumanDecisionRow.decided_at)
            ).all()
            return [self._decision(row) for row in rows]

    # ------------------------------------------------------------------
    # Guardrails and artifacts
    # ------------------------------------------------------------------
    def add_guardrail_snapshot(self, policy: GuardrailPolicy) -> None:
        with self._factory() as session:
            session.add(
                GuardrailSnapshotRow(
                    id=policy.id,
                    run_id=policy.run_id,
                    policy_json=policy.model_dump_json(),
                    max_files=policy.max_files,
                    max_lines=policy.max_lines,
                    max_lockfile_packages=policy.max_lockfile_packages,
                    max_lockfile_lines=policy.max_lockfile_lines,
                    max_lockfile_size_mb=policy.max_lockfile_size_mb,
                    allowed_kinds_json=json.dumps(policy.allowed_kinds),
                    protected_paths_json=json.dumps(policy.protected_paths),
                    secret_scan_status=policy.secret_scan_status.value,
                    created_at=policy.created_at,
                )
            )
            session.commit()

    def get_guardrail_snapshot(self, run_id: str) -> GuardrailPolicy | None:
        with self._factory() as session:
            row = session.scalar(
                select(GuardrailSnapshotRow).where(GuardrailSnapshotRow.run_id == run_id)
            )
            if row is None:
                return None
            return GuardrailPolicy(
                id=row.id,
                run_id=row.run_id,
                max_files=row.max_files,
                max_lines=row.max_lines,
                max_lockfile_packages=row.max_lockfile_packages,
                max_lockfile_lines=row.max_lockfile_lines,
                max_lockfile_size_mb=row.max_lockfile_size_mb,
                allowed_kinds=json.loads(row.allowed_kinds_json),
                protected_paths=json.loads(row.protected_paths_json),
                secret_scan_status=GuardrailStatus(row.secret_scan_status),
                created_at=row.created_at,
            )

    def add_artifact(
        self,
        *,
        artifact_id: str,
        run_id: str,
        kind: str,
        relative_path: str,
        sha256: str,
        size_bytes: int,
    ) -> None:
        with self._factory() as session:
            session.add(
                ArtifactRow(
                    id=artifact_id,
                    run_id=run_id,
                    kind=kind,
                    relative_path=relative_path,
                    sha256=sha256,
                    size_bytes=size_bytes,
                    created_at=utc_now(),
                )
            )
            session.commit()

    def list_artifacts(self, run_id: str) -> list[dict[str, Any]]:
        with self._factory() as session:
            rows = session.scalars(select(ArtifactRow).where(ArtifactRow.run_id == run_id)).all()
            return [
                {
                    "id": row.id,
                    "kind": row.kind,
                    "relative_path": row.relative_path,
                    "sha256": row.sha256,
                    "size_bytes": row.size_bytes,
                    "created_at": row.created_at,
                }
                for row in rows
            ]

    # ------------------------------------------------------------------
    # Recovery and retention
    # ------------------------------------------------------------------
    def mark_stale_runs_failed(self, stale_before: str) -> list[str]:
        terminal = [status.value for status in TERMINAL_RUN_STATUSES]
        now = utc_now()
        with self._factory() as session:
            rows = session.scalars(
                select(RunRow).where(
                    RunRow.status.not_in(terminal),
                    RunRow.updated_at < stale_before,
                )
            ).all()
            ids: list[str] = []
            for row in rows:
                row.status = RunStatus.FAILED.value
                if row.mode == "dry_run":
                    row.analysis_outcome = "interrupted"
                    row.error_code = "dry_run_interrupted"
                    row.error_message = "Dry-run interrupted during recovery."
                else:
                    row.error_code = "stale_run"
                    row.error_message = "Run heartbeat expired during recovery."
                row.finished_at = now
                row.updated_at = now
                ids.append(row.id)
            session.commit()
            return ids

    def purge_runs_before(self, cutoff: str) -> int:
        terminal = [status.value for status in TERMINAL_RUN_STATUSES]
        with self._factory() as session:
            rows = session.scalars(
                select(RunRow).where(
                    RunRow.status.in_(terminal),
                    RunRow.updated_at < cutoff,
                )
            ).all()
            count = 0
            for row in rows:
                session.delete(row)
                count += 1
            session.commit()
            return count

    # ------------------------------------------------------------------
    # Row conversion
    # ------------------------------------------------------------------
    @staticmethod
    def _repo(row: RepositoryConnectionRow) -> RepositoryConnection:
        return RepositoryConnection(
            id=row.id,
            provider=row.provider,
            owner=row.owner,
            name=row.name,
            default_branch=row.default_branch,
            bot_fork_owner=row.bot_fork_owner,
            check_commands=list(_loads(row.check_commands_json) or []),
            is_active=row.is_active,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    @staticmethod
    def _run(row: RunRow) -> MaintenanceRun:
        return MaintenanceRun.model_validate(row, from_attributes=True)

    @staticmethod
    def _candidate(row: CandidateRow) -> CandidateChange:
        return CandidateChange(
            id=row.id,
            run_id=row.run_id,
            kind=CandidateKind(row.kind),
            target=row.target,
            summary=row.summary,
            rationale=row.rationale,
            confidence=row.confidence,
            risk=RiskLevel(row.risk),
            evidence=dict(_loads(row.evidence_json) or {}),
            selected=row.selected,
            rejection_reason=row.rejection_reason,
            created_at=row.created_at,
        )

    @staticmethod
    def _change_set(row: ChangeSetRow) -> ProposedChangeSet:
        return ProposedChangeSet.model_validate(row, from_attributes=True)

    @staticmethod
    def _pr(row: PullRequestRow) -> DraftPullRequest:
        return DraftPullRequest.model_validate(row, from_attributes=True)

    @staticmethod
    def _validation(row: ValidationResultRow) -> ValidationResult:
        return ValidationResult(
            id=row.id,
            run_id=row.run_id,
            phase=ValidationPhase(row.phase),
            attempt=row.attempt,
            status=ValidationStatus(row.status),
            checks=list(_loads(row.checks_json) or []),
            started_at=row.started_at,
            finished_at=row.finished_at,
            log_ref=row.log_ref,
        )

    @staticmethod
    def _audit(row: AuditEventRow) -> AuditEvent:
        return AuditEvent(
            id=row.id,
            run_id=row.run_id,
            seq=row.seq,
            occurred_at=row.occurred_at,
            actor_type=ActorType(row.actor_type),
            actor_id=row.actor_id,
            action=row.action,
            details=dict(_loads(row.details_json) or {}),
        )

    @staticmethod
    def _decision(row: HumanDecisionRow) -> HumanDecision:
        return HumanDecision.model_validate(row, from_attributes=True)

    @staticmethod
    def _run_row(run: MaintenanceRun) -> RunRow:
        return RunRow(
            id=run.id,
            repository_id=run.repository_id,
            status=run.status.value,
            outcome=run.outcome.value if run.outcome else None,
            trigger=run.trigger,
            mode=run.mode.value,
            analysis_outcome=(run.analysis_outcome.value if run.analysis_outcome else None),
            requested_by=run.requested_by,
            base_branch=run.base_branch,
            base_sha=run.base_sha,
            branch_name=run.branch_name,
            selected_candidate_id=run.selected_candidate_id,
            graph_version=run.graph_version,
            attempt=run.attempt,
            error_code=run.error_code,
            error_message=run.error_message,
            created_at=run.created_at,
            started_at=run.started_at,
            finished_at=run.finished_at,
            updated_at=run.updated_at,
        )
