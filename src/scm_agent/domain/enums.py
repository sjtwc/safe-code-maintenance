from __future__ import annotations

from enum import StrEnum


class RunStatus(StrEnum):
    QUEUED = "queued"
    ANALYZING = "analyzing"
    CHANGE_PREPARED = "change_prepared"
    VALIDATING = "validating"
    DRAFT_PR_CREATED = "draft_pr_created"
    AWAITING_HUMAN = "awaiting_human"
    COMPLETED = "completed"
    FAILED = "failed"
    ABANDONED = "abandoned"


TERMINAL_RUN_STATUSES = frozenset({RunStatus.COMPLETED, RunStatus.FAILED, RunStatus.ABANDONED})


class RunOutcome(StrEnum):
    MERGED = "merged"
    CLOSED_UNMERGED = "closed_unmerged"


class CandidateKind(StrEnum):
    DEPENDENCY_UPGRADE = "dependency_upgrade"
    BUG_FIX = "bug_fix"


class RiskLevel(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class ValidationPhase(StrEnum):
    BASELINE = "baseline"
    POST_CHANGE = "post_change"


class ValidationStatus(StrEnum):
    PASSED = "passed"
    FAILED = "failed"
    ERRORED = "errored"
    SKIPPED = "skipped"


class ActorType(StrEnum):
    AGENT = "agent"
    HUMAN = "human"
    SYSTEM = "system"


class DecisionAction(StrEnum):
    APPROVED = "approved"
    CHANGES_REQUESTED = "changes_requested"
    CLOSED = "closed"
    MERGED = "merged"
    COMMENTED = "commented"


class PullRequestState(StrEnum):
    DRAFT = "draft"
    OPEN = "open"
    MERGED = "merged"
    CLOSED = "closed"


class GuardrailStatus(StrEnum):
    PASSED = "passed"
    BLOCKED = "blocked"
    ERROR = "error"


class ArtifactKind(StrEnum):
    CHECK_LOG = "check_log"
    SANDBOX_LOG = "sandbox_log"
    DIFF = "diff"
    REPORT = "report"


class DependencyManager(StrEnum):
    UV = "uv"
    POETRY = "poetry"


class LockfileFormat(StrEnum):
    UV_LOCK = "uv_lock"
    POETRY_LOCK = "poetry_lock"


class DependencyKind(StrEnum):
    DIRECT = "direct"
    TRANSITIVE = "transitive"


class ChangeReason(StrEnum):
    SECURITY = "security"
    OUTDATED = "outdated"


class ChurnClass(StrEnum):
    TARGET = "target"
    REQUIRED_TRANSITIVE = "required_transitive"
    UNRELATED = "unrelated"


class UpgradeOutcome(StrEnum):
    SELECTED = "selected"
    REJECTED_NO_COMPATIBLE_VERSION = "rejected_no_compatible_version"
    REJECTED_CONSTRAINT = "rejected_constraint"
    REJECTED_CHURN = "rejected_churn"
    REJECTED_SOURCE_CHANGE = "rejected_source_change"
    REJECTED_TARGET_MISMATCH = "rejected_target_mismatch"
    REJECTED_VALIDATION = "rejected_validation"


class RunMode(StrEnum):
    REAL = "real"
    DRY_RUN = "dry_run"


class DryRunOutcome(StrEnum):
    ANALYSIS_COMPLETED = "analysis_completed"
    NO_CANDIDATE = "no_candidate"
    VALIDATION_FAILED = "validation_failed"
    GUARDRAIL_BLOCKED = "guardrail_blocked"
    UNSUPPORTED_REPOSITORY = "unsupported_repository"
    EXECUTION_ERROR = "execution_error"
    INTERRUPTED = "interrupted"


class DiagnosticScope(StrEnum):
    REPOSITORY = "repository"
    GROUP = "group"


class DiagnosticStatus(StrEnum):
    READY = "ready"
    READY_WITH_WARNINGS = "ready_with_warnings"
    BLOCKED = "blocked"
    UNAVAILABLE = "unavailable"


class DiagnosticSeverity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    BLOCKING = "blocking"


class DiagnosticCheckStatus(StrEnum):
    PASS = "pass"
    WARN = "warn"
    FAIL = "fail"
    SKIP = "skip"
