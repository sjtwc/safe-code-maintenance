from __future__ import annotations

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class RepositoryConnectionRow(Base):
    __tablename__ = "repository_connections"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    provider: Mapped[str] = mapped_column(String(32), nullable=False, default="github")
    owner: Mapped[str] = mapped_column(String(255), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    default_branch: Mapped[str] = mapped_column(String(255), nullable=False)
    bot_fork_owner: Mapped[str] = mapped_column(String(255), nullable=False)
    check_commands_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[str] = mapped_column(String(32), nullable=False)
    updated_at: Mapped[str] = mapped_column(String(32), nullable=False)

    __table_args__ = (
        UniqueConstraint("provider", "owner", "name", name="ux_repository_connections"),
        CheckConstraint("provider = 'github'", name="ck_repository_provider"),
    )


class RunRow(Base):
    __tablename__ = "runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    repository_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("repository_connections.id"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    outcome: Mapped[str | None] = mapped_column(String(32), nullable=True)
    trigger: Mapped[str] = mapped_column(String(32), nullable=False, default="manual")
    requested_by: Mapped[str] = mapped_column(String(255), nullable=False)
    base_branch: Mapped[str] = mapped_column(String(255), nullable=False)
    base_sha: Mapped[str | None] = mapped_column(String(40), nullable=True)
    branch_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    selected_candidate_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    graph_version: Mapped[str] = mapped_column(String(32), nullable=False, default="1")
    attempt: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[str] = mapped_column(String(32), nullable=False)
    started_at: Mapped[str | None] = mapped_column(String(32), nullable=True)
    finished_at: Mapped[str | None] = mapped_column(String(32), nullable=True)
    updated_at: Mapped[str] = mapped_column(String(32), nullable=False)

    __table_args__ = (
        CheckConstraint(
            "status IN ('queued','analyzing','change_prepared','validating',"
            "'draft_pr_created','awaiting_human','completed','failed','abandoned')",
            name="ck_run_status",
        ),
        CheckConstraint(
            "outcome IN ('merged','closed_unmerged') OR outcome IS NULL",
            name="ck_run_outcome",
        ),
        CheckConstraint("outcome IS NULL OR status = 'completed'", name="ck_run_outcome_completed"),
        CheckConstraint("attempt >= 0", name="ck_run_attempt"),
        CheckConstraint("branch_name IS NULL OR branch_name LIKE 'agent/%'", name="ck_run_branch"),
        Index(
            "ux_runs_active_repo",
            "repository_id",
            unique=True,
            sqlite_where=text("status NOT IN ('completed','failed','abandoned')"),
        ),
        Index("ix_runs_status_created", "status", "created_at"),
        Index("ix_runs_repository_created", "repository_id", "created_at"),
    )


class CandidateRow(Base):
    __tablename__ = "candidates"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("runs.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    target: Mapped[str] = mapped_column(String(512), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    risk: Mapped[str] = mapped_column(String(16), nullable=False)
    evidence_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    selected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[str] = mapped_column(String(32), nullable=False)

    __table_args__ = (
        CheckConstraint("kind IN ('dependency_upgrade','bug_fix')", name="ck_candidate_kind"),
        CheckConstraint("risk IN ('low','medium','high')", name="ck_candidate_risk"),
        CheckConstraint("confidence >= 0 AND confidence <= 1", name="ck_candidate_confidence"),
        Index(
            "ux_candidates_selected",
            "run_id",
            unique=True,
            sqlite_where=text("selected = 1"),
        ),
        Index("ix_candidates_run", "run_id"),
    )


class ChangeSetRow(Base):
    __tablename__ = "change_sets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("runs.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    branch_name: Mapped[str] = mapped_column(String(255), nullable=False)
    base_sha: Mapped[str] = mapped_column(String(40), nullable=False)
    head_sha: Mapped[str] = mapped_column(String(40), nullable=False)
    files_changed: Mapped[int] = mapped_column(Integer, nullable=False)
    lines_added: Mapped[int] = mapped_column(Integer, nullable=False)
    lines_removed: Mapped[int] = mapped_column(Integer, nullable=False)
    diff_summary: Mapped[str] = mapped_column(Text, nullable=False)
    scope_ok: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[str] = mapped_column(String(32), nullable=False)

    __table_args__ = (
        CheckConstraint("branch_name LIKE 'agent/%'", name="ck_change_set_branch"),
        CheckConstraint("files_changed >= 0", name="ck_change_set_files"),
        CheckConstraint("lines_added >= 0", name="ck_change_set_added"),
        CheckConstraint("lines_removed >= 0", name="ck_change_set_removed"),
        Index("ix_change_sets_run", "run_id"),
    )


class PullRequestRow(Base):
    __tablename__ = "pull_requests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("runs.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    repository_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("repository_connections.id"), nullable=False
    )
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    head_ref: Mapped[str] = mapped_column(String(512), nullable=False)
    base_ref: Mapped[str] = mapped_column(String(255), nullable=False)
    state: Mapped[str] = mapped_column(String(16), nullable=False)
    is_draft: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[str] = mapped_column(String(32), nullable=False)
    updated_at: Mapped[str] = mapped_column(String(32), nullable=False)
    merged_at: Mapped[str | None] = mapped_column(String(32), nullable=True)
    closed_at: Mapped[str | None] = mapped_column(String(32), nullable=True)

    __table_args__ = (
        CheckConstraint("state IN ('draft','open','merged','closed')", name="ck_pr_state"),
        CheckConstraint("state <> 'merged' OR merged_at IS NOT NULL", name="ck_pr_merged_at"),
        UniqueConstraint("repository_id", "number", name="ux_pr_repository_number"),
        Index("ix_pull_requests_run", "run_id"),
    )


class ValidationResultRow(Base):
    __tablename__ = "validation_results"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("runs.id", ondelete="CASCADE"), nullable=False
    )
    phase: Mapped[str] = mapped_column(String(16), nullable=False)
    attempt: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    checks_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    started_at: Mapped[str] = mapped_column(String(32), nullable=False)
    finished_at: Mapped[str | None] = mapped_column(String(32), nullable=True)
    log_ref: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        CheckConstraint("phase IN ('baseline','post_change')", name="ck_validation_phase"),
        CheckConstraint(
            "status IN ('passed','failed','errored','skipped')",
            name="ck_validation_status",
        ),
        CheckConstraint("attempt >= 0", name="ck_validation_attempt"),
        UniqueConstraint("run_id", "phase", "attempt", name="ux_validations_run_phase_attempt"),
        Index("ix_validations_run_phase", "run_id", "phase", "attempt"),
    )


class HumanDecisionRow(Base):
    __tablename__ = "human_decisions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("runs.id", ondelete="CASCADE"), nullable=False
    )
    pr_number: Mapped[int] = mapped_column(Integer, nullable=False)
    reviewer: Mapped[str] = mapped_column(String(255), nullable=False)
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_at: Mapped[str] = mapped_column(String(32), nullable=False)
    recorded_at: Mapped[str] = mapped_column(String(32), nullable=False)

    __table_args__ = (
        CheckConstraint(
            "action IN ('approved','changes_requested','closed','merged','commented')",
            name="ck_decision_action",
        ),
        UniqueConstraint(
            "run_id",
            "reviewer",
            "action",
            "decided_at",
            name="ux_decisions_run_reviewer_action",
        ),
        Index("ix_human_decisions_run", "run_id"),
    )


class AuditEventRow(Base):
    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("runs.id", ondelete="CASCADE"), nullable=False
    )
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    occurred_at: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_type: Mapped[str] = mapped_column(String(16), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(255), nullable=False)
    action: Mapped[str] = mapped_column(String(128), nullable=False)
    details_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")

    __table_args__ = (
        CheckConstraint("seq > 0", name="ck_audit_seq"),
        CheckConstraint("actor_type IN ('agent','human','system')", name="ck_audit_actor"),
        UniqueConstraint("run_id", "seq", name="ux_audit_run_seq"),
        Index("ix_audit_events_run_time", "run_id", "occurred_at"),
    )


class GuardrailSnapshotRow(Base):
    __tablename__ = "guardrail_snapshots"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("runs.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    policy_json: Mapped[str] = mapped_column(Text, nullable=False)
    max_files: Mapped[int] = mapped_column(Integer, nullable=False)
    max_lines: Mapped[int] = mapped_column(Integer, nullable=False)
    allowed_kinds_json: Mapped[str] = mapped_column(Text, nullable=False)
    protected_paths_json: Mapped[str] = mapped_column(Text, nullable=False)
    secret_scan_status: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[str] = mapped_column(String(32), nullable=False)

    __table_args__ = (
        CheckConstraint("max_files > 0", name="ck_guardrail_max_files"),
        CheckConstraint("max_lines > 0", name="ck_guardrail_max_lines"),
        CheckConstraint(
            "secret_scan_status IN ('passed','blocked','error')",
            name="ck_guardrail_secret_status",
        ),
    )


class ArtifactRow(Base):
    __tablename__ = "artifacts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("runs.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    relative_path: Mapped[str] = mapped_column(Text, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[str] = mapped_column(String(32), nullable=False)

    __table_args__ = (
        CheckConstraint(
            "kind IN ('check_log','sandbox_log','diff','report')",
            name="ck_artifact_kind",
        ),
        CheckConstraint("size_bytes >= 0", name="ck_artifact_size"),
        UniqueConstraint("run_id", "relative_path", name="ux_artifacts_run_path"),
        Index("ix_artifacts_run", "run_id"),
    )
