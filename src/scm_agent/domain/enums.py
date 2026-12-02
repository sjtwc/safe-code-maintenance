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
