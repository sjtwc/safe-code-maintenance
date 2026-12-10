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
    mode: Mapped[str] = mapped_column(String(16), nullable=False, default="real")
    analysis_outcome: Mapped[str | None] = mapped_column(String(40), nullable=True)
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
        CheckConstraint("mode IN ('real','dry_run')", name="ck_run_mode"),
        CheckConstraint(
            "analysis_outcome IS NULL OR analysis_outcome IN ("
            "'analysis_completed','no_candidate','validation_failed','guardrail_blocked',"
            "'unsupported_repository','execution_error','interrupted')",
            name="ck_run_analysis_outcome",
        ),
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
    max_lockfile_packages: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_lockfile_lines: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_lockfile_size_mb: Mapped[int | None] = mapped_column(Integer, nullable=True)
    allowed_kinds_json: Mapped[str] = mapped_column(Text, nullable=False)
    protected_paths_json: Mapped[str] = mapped_column(Text, nullable=False)
    secret_scan_status: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[str] = mapped_column(String(32), nullable=False)

    __table_args__ = (
        CheckConstraint("max_files > 0", name="ck_guardrail_max_files"),
        CheckConstraint("max_lines > 0", name="ck_guardrail_max_lines"),
        CheckConstraint(
            "max_lockfile_packages IS NULL OR max_lockfile_packages > 0",
            name="ck_guardrail_lockfile_packages",
        ),
        CheckConstraint(
            "max_lockfile_lines IS NULL OR max_lockfile_lines > 0",
            name="ck_guardrail_lockfile_lines",
        ),
        CheckConstraint(
            "max_lockfile_size_mb IS NULL OR max_lockfile_size_mb > 0",
            name="ck_guardrail_lockfile_size",
        ),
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


class RepositoryGroupRow(Base):
    __tablename__ = "repository_groups"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_by: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[str] = mapped_column(String(32), nullable=False)
    updated_at: Mapped[str] = mapped_column(String(32), nullable=False)

    __table_args__ = (
        CheckConstraint("is_active IN (0,1)", name="ck_group_active"),
        Index("ix_groups_active", "is_active"),
    )


class GroupMemberRow(Base):
    __tablename__ = "repository_group_members"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    group_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("repository_groups.id", ondelete="CASCADE"), nullable=False
    )
    repository_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("repository_connections.id"), nullable=False
    )
    created_at: Mapped[str] = mapped_column(String(32), nullable=False)

    __table_args__ = (
        UniqueConstraint("group_id", "repository_id", name="ux_group_member"),
        Index("ix_group_members_repository", "repository_id"),
    )


class ScheduleRow(Base):
    __tablename__ = "schedules"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    recurrence_type: Mapped[str] = mapped_column(String(16), nullable=False)
    interval_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    time_of_day: Mapped[str | None] = mapped_column(String(5), nullable=True)
    weekday: Mapped[int | None] = mapped_column(Integer, nullable=True)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="UTC")
    scope_type: Mapped[str] = mapped_column(String(16), nullable=False)
    repository_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("repository_connections.id"), nullable=True
    )
    group_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("repository_groups.id"), nullable=True
    )
    goal: Mapped[str] = mapped_column(String(16), nullable=False, default="auto")
    mode: Mapped[str] = mapped_column(String(16), nullable=False, default="real")
    state: Mapped[str] = mapped_column(String(16), nullable=False, default="paused")
    next_run_at: Mapped[str | None] = mapped_column(String(32), nullable=True)
    last_run_at: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_by: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[str] = mapped_column(String(32), nullable=False)
    updated_at: Mapped[str] = mapped_column(String(32), nullable=False)
    deleted_at: Mapped[str | None] = mapped_column(String(32), nullable=True)

    __table_args__ = (
        CheckConstraint(
            "recurrence_type IN ('daily','weekly','custom')",
            name="ck_schedule_recurrence",
        ),
        CheckConstraint("scope_type IN ('repository','group')", name="ck_schedule_scope"),
        CheckConstraint(
            "(scope_type = 'repository' AND repository_id IS NOT NULL AND group_id IS NULL) OR "
            "(scope_type = 'group' AND group_id IS NOT NULL AND repository_id IS NULL)",
            name="ck_schedule_scope_target",
        ),
        CheckConstraint(
            "recurrence_type <> 'custom' OR (interval_minutes IS NOT NULL AND interval_minutes >= 60)",
            name="ck_schedule_custom_interval",
        ),
        CheckConstraint(
            "recurrence_type = 'custom' OR time_of_day IS NOT NULL",
            name="ck_schedule_time",
        ),
        CheckConstraint(
            "recurrence_type <> 'weekly' OR (weekday IS NOT NULL AND weekday BETWEEN 0 AND 6)",
            name="ck_schedule_weekday",
        ),
        CheckConstraint("mode IN ('real','dry_run')", name="ck_schedule_mode"),
        CheckConstraint("state IN ('paused','enabled','deleted')", name="ck_schedule_state"),
        CheckConstraint(
            "state <> 'enabled' OR next_run_at IS NOT NULL",
            name="ck_schedule_next_run",
        ),
        Index("ix_schedules_due", "state", "next_run_at"),
        Index("ix_schedules_group", "group_id"),
        Index("ix_schedules_repository", "repository_id"),
    )


class ScheduledBatchRow(Base):
    __tablename__ = "scheduled_batches"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    schedule_id: Mapped[str] = mapped_column(String(36), ForeignKey("schedules.id"), nullable=False)
    goal: Mapped[str] = mapped_column(String(16), nullable=False, default="auto")
    mode: Mapped[str] = mapped_column(String(16), nullable=False, default="real")
    occurrence_at: Mapped[str | None] = mapped_column(String(32), nullable=True)
    trigger: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="queued")
    reason_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[str | None] = mapped_column(String(32), nullable=True)
    finished_at: Mapped[str | None] = mapped_column(String(32), nullable=True)
    total_items: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    queued_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    running_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    awaiting_human_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    succeeded_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    analyzed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    no_candidate_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    guardrail_blocked_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    skipped_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cancelled_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    deferred_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[str] = mapped_column(String(32), nullable=False)

    __table_args__ = (
        CheckConstraint("trigger IN ('scheduled','manual')", name="ck_batch_trigger"),
        CheckConstraint("mode IN ('real','dry_run')", name="ck_batch_mode"),
        CheckConstraint(
            "status IN ('queued','running','completed','partial','failed','cancelled','skipped')",
            name="ck_batch_status",
        ),
        CheckConstraint(
            "trigger <> 'scheduled' OR occurrence_at IS NOT NULL",
            name="ck_batch_occurrence",
        ),
        CheckConstraint(
            "total_items >= 0 AND queued_count >= 0 AND running_count >= 0 "
            "AND awaiting_human_count >= 0 AND succeeded_count >= 0 AND failed_count >= 0 "
            "AND analyzed_count >= 0 AND no_candidate_count >= 0 "
            "AND guardrail_blocked_count >= 0 "
            "AND skipped_count >= 0 AND cancelled_count >= 0 AND deferred_count >= 0",
            name="ck_batch_counts",
        ),
        Index(
            "ux_batches_schedule_occurrence",
            "schedule_id",
            "occurrence_at",
            unique=True,
            sqlite_where=text("trigger = 'scheduled'"),
        ),
        Index("ix_batches_schedule_created", "schedule_id", "created_at"),
        Index("ix_batches_status_created", "status", "created_at"),
    )


class BatchItemRow(Base):
    __tablename__ = "batch_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    batch_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("scheduled_batches.id", ondelete="CASCADE"), nullable=False
    )
    repository_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("repository_connections.id"), nullable=False
    )
    run_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("runs.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="queued")
    reason_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[str] = mapped_column(String(32), nullable=False)
    started_at: Mapped[str | None] = mapped_column(String(32), nullable=True)
    finished_at: Mapped[str | None] = mapped_column(String(32), nullable=True)

    __table_args__ = (
        CheckConstraint(
            "status IN ('queued','running','awaiting_human','succeeded','failed',"
            "'skipped','cancelled','deferred')",
            name="ck_batch_item_status",
        ),
        UniqueConstraint("batch_id", "repository_id", name="ux_batch_item_repository"),
        Index("ix_batch_items_batch_status", "batch_id", "status"),
        Index("ix_batch_items_repository_status", "repository_id", "status"),
    )


class AutomationAuditEventRow(Base):
    __tablename__ = "automation_audit_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    schedule_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("schedules.id"), nullable=True
    )
    batch_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("scheduled_batches.id"), nullable=True
    )
    item_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("batch_items.id"), nullable=True
    )
    actor_type: Mapped[str] = mapped_column(String(16), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(255), nullable=False)
    action: Mapped[str] = mapped_column(String(128), nullable=False)
    occurred_at: Mapped[str] = mapped_column(String(32), nullable=False)
    details_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")

    __table_args__ = (
        CheckConstraint("actor_type IN ('human','system','agent')", name="ck_automation_actor"),
        Index("ix_automation_audit_schedule", "schedule_id", "occurred_at"),
        Index("ix_automation_audit_batch", "batch_id", "occurred_at"),
        Index("ix_automation_audit_item", "item_id", "occurred_at"),
    )


class SchedulerLeaseRow(Base):
    __tablename__ = "scheduler_leases"

    lease_name: Mapped[str] = mapped_column(String(32), primary_key=True)
    holder: Mapped[str] = mapped_column(String(255), nullable=False)
    acquired_at: Mapped[str] = mapped_column(String(32), nullable=False)
    heartbeat_at: Mapped[str] = mapped_column(String(32), nullable=False)
    expires_at: Mapped[str] = mapped_column(String(32), nullable=False)

    __table_args__ = (
        CheckConstraint("lease_name = 'scheduler'", name="ck_lease_name"),
        CheckConstraint("expires_at > heartbeat_at", name="ck_lease_window"),
    )


class DependencySnapshotRow(Base):
    __tablename__ = "dependency_snapshots"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("runs.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    candidate_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("candidates.id"), nullable=False
    )
    manager: Mapped[str] = mapped_column(String(16), nullable=False)
    tool_version: Mapped[str] = mapped_column(String(64), nullable=False)
    lockfile_format_version: Mapped[str] = mapped_column(String(32), nullable=False)
    manifest_path: Mapped[str] = mapped_column(Text, nullable=False)
    lockfile_path: Mapped[str] = mapped_column(Text, nullable=False)
    package_count: Mapped[int] = mapped_column(Integer, nullable=False)
    before_json: Mapped[str] = mapped_column(Text, nullable=False)
    after_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[str] = mapped_column(String(32), nullable=False)

    __table_args__ = (
        UniqueConstraint("run_id", "candidate_id", name="ux_dependency_snapshots_run_candidate"),
        CheckConstraint("manager IN ('uv','poetry')", name="ck_dependency_snapshot_manager"),
        CheckConstraint(
            "package_count >= 0 AND package_count <= 2000",
            name="ck_dependency_snapshot_packages",
        ),
        CheckConstraint(
            "manifest_path <> '' AND lockfile_path <> ''",
            name="ck_dependency_snapshot_paths",
        ),
        Index("ix_dependency_snapshots_run", "run_id"),
    )


class DependencyChangeRow(Base):
    __tablename__ = "dependency_changes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    snapshot_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("dependency_snapshots.id", ondelete="CASCADE"), nullable=False
    )
    package: Mapped[str] = mapped_column(String(255), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    old_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    new_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source: Mapped[str | None] = mapped_column(Text, nullable=True)
    reason: Mapped[str] = mapped_column(String(16), nullable=False)
    risk: Mapped[str] = mapped_column(String(16), nullable=False)
    chain_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    churn_class: Mapped[str] = mapped_column(String(24), nullable=False)
    outcome: Mapped[str] = mapped_column(String(40), nullable=False)
    created_at: Mapped[str] = mapped_column(String(32), nullable=False)

    __table_args__ = (
        UniqueConstraint(
            "snapshot_id",
            "package",
            "old_version",
            "new_version",
            name="ux_dependency_changes_identity",
        ),
        CheckConstraint("kind IN ('direct','transitive')", name="ck_dependency_change_kind"),
        CheckConstraint("reason IN ('security','outdated')", name="ck_dependency_change_reason"),
        CheckConstraint("risk IN ('low','medium','high')", name="ck_dependency_change_risk"),
        CheckConstraint(
            "churn_class IN ('target','required_transitive','unrelated')",
            name="ck_dependency_change_churn",
        ),
        CheckConstraint(
            "old_version IS NOT NULL OR new_version IS NOT NULL",
            name="ck_dependency_change_version",
        ),
        CheckConstraint(
            "churn_class <> 'unrelated' OR outcome LIKE 'rejected_%'",
            name="ck_dependency_change_unrelated",
        ),
        CheckConstraint(
            "outcome IN ('selected','rejected_no_compatible_version','rejected_constraint',"
            "'rejected_churn','rejected_source_change','rejected_target_mismatch',"
            "'rejected_validation')",
            name="ck_dependency_change_outcome",
        ),
        Index("ix_dependency_changes_snapshot", "snapshot_id"),
        Index("ix_dependency_changes_package", "package"),
    )


class DryRunReportRow(Base):
    __tablename__ = "dry_run_reports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("runs.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    outcome: Mapped[str] = mapped_column(String(40), nullable=False)
    duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    delivery_preview_json: Mapped[str] = mapped_column(Text, nullable=False)
    report_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[str] = mapped_column(String(32), nullable=False)

    __table_args__ = (
        CheckConstraint("duration_seconds >= 0", name="ck_dry_run_duration"),
        CheckConstraint(
            "outcome IN ('analysis_completed','no_candidate','validation_failed',"
            "'guardrail_blocked','unsupported_repository','execution_error','interrupted')",
            name="ck_dry_run_outcome",
        ),
        Index("ix_dry_run_reports_created", "created_at"),
    )


class DiagnosticRunRow(Base):
    __tablename__ = "diagnostic_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    scope_type: Mapped[str] = mapped_column(String(16), nullable=False)
    repository_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("repository_connections.id"), nullable=True
    )
    group_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("repository_groups.id"), nullable=True
    )
    target_label: Mapped[str] = mapped_column(String(512), nullable=False)
    goal: Mapped[str] = mapped_column(String(16), nullable=False, default="auto")
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    started_at: Mapped[str] = mapped_column(String(32), nullable=False)
    finished_at: Mapped[str] = mapped_column(String(32), nullable=False)
    duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    report_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[str] = mapped_column(String(32), nullable=False)

    __table_args__ = (
        CheckConstraint("scope_type IN ('repository','group')", name="ck_diagnostic_scope"),
        CheckConstraint("goal IN ('auto','deps','bug')", name="ck_diagnostic_goal"),
        CheckConstraint(
            "status IN ('ready','ready_with_warnings','blocked','unavailable')",
            name="ck_diagnostic_status",
        ),
        CheckConstraint("duration_seconds >= 0", name="ck_diagnostic_duration"),
        CheckConstraint(
            "(scope_type = 'repository' AND group_id IS NULL) OR "
            "(scope_type = 'group' AND group_id IS NOT NULL AND repository_id IS NULL)",
            name="ck_diagnostic_scope_target",
        ),
        Index("ix_diagnostic_runs_created", "created_at"),
        Index("ix_diagnostic_runs_repository", "repository_id"),
        Index("ix_diagnostic_runs_group", "group_id"),
    )


class DiagnosticAuditEventRow(Base):
    __tablename__ = "diagnostic_audit_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    diagnostic_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("diagnostic_runs.id", ondelete="CASCADE"), nullable=False
    )
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    actor_type: Mapped[str] = mapped_column(String(16), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(255), nullable=False)
    occurred_at: Mapped[str] = mapped_column(String(32), nullable=False)
    details_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")

    __table_args__ = (
        CheckConstraint(
            "action IN ('diagnostic.started','diagnostic.completed',"
            "'diagnostic.failed','diagnostic.unavailable')",
            name="ck_diagnostic_audit_action",
        ),
        CheckConstraint("actor_type IN ('human','system')", name="ck_diagnostic_audit_actor"),
        Index(
            "ix_diagnostic_audit_diagnostic",
            "diagnostic_id",
            "occurred_at",
        ),
    )
