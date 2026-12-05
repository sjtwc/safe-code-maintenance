from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field

from scm_agent.domain.enums import (
    ActorType,
    CandidateKind,
    DecisionAction,
    DryRunOutcome,
    GuardrailStatus,
    PullRequestState,
    RiskLevel,
    RunMode,
    RunOutcome,
    RunStatus,
    ValidationPhase,
    ValidationStatus,
)


def utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class RepositoryConnection(BaseModel):
    id: str
    provider: str = "github"
    owner: str
    name: str
    default_branch: str
    bot_fork_owner: str
    check_commands: list[str] = Field(default_factory=list)
    is_active: bool = True
    created_at: str
    updated_at: str

    @property
    def full_name(self) -> str:
        return f"{self.owner}/{self.name}"


class MaintenanceRun(BaseModel):
    id: str
    repository_id: str
    status: RunStatus = RunStatus.QUEUED
    outcome: RunOutcome | None = None
    trigger: str = "manual"
    mode: RunMode = RunMode.REAL
    analysis_outcome: DryRunOutcome | None = None
    requested_by: str
    base_branch: str
    base_sha: str | None = None
    branch_name: str | None = None
    selected_candidate_id: str | None = None
    graph_version: str = "1"
    attempt: int = Field(default=0, ge=0)
    error_code: str | None = None
    error_message: str | None = None
    created_at: str
    started_at: str | None = None
    finished_at: str | None = None
    updated_at: str


class CandidateChange(BaseModel):
    id: str
    run_id: str
    kind: CandidateKind
    target: str
    summary: str
    rationale: str
    confidence: float = Field(ge=0.0, le=1.0)
    risk: RiskLevel = RiskLevel.LOW
    evidence: dict[str, Any] = Field(default_factory=dict)
    selected: bool = False
    rejection_reason: str | None = None
    created_at: str


class ProposedChangeSet(BaseModel):
    id: str
    run_id: str
    branch_name: str
    base_sha: str
    head_sha: str
    files_changed: int = Field(ge=0)
    lines_added: int = Field(ge=0)
    lines_removed: int = Field(ge=0)
    diff_summary: str
    scope_ok: bool = True
    created_at: str


class ValidationResult(BaseModel):
    id: str
    run_id: str
    phase: ValidationPhase
    attempt: int = Field(default=0, ge=0)
    status: ValidationStatus
    checks: list[dict[str, Any]] = Field(default_factory=list)
    started_at: str
    finished_at: str | None = None
    log_ref: str | None = None


class DraftPullRequest(BaseModel):
    id: str
    run_id: str
    repository_id: str
    number: int
    url: str
    head_ref: str
    base_ref: str
    state: PullRequestState = PullRequestState.DRAFT
    is_draft: bool = True
    created_at: str
    updated_at: str
    merged_at: str | None = None
    closed_at: str | None = None


class HumanDecision(BaseModel):
    id: str
    run_id: str
    pr_number: int
    reviewer: str
    action: DecisionAction
    comment: str | None = None
    decided_at: str
    recorded_at: str


class AuditEvent(BaseModel):
    id: int | None = None
    run_id: str
    seq: int = Field(ge=1)
    occurred_at: str
    actor_type: ActorType
    actor_id: str
    action: str
    details: dict[str, Any] = Field(default_factory=dict)


class GuardrailPolicy(BaseModel):
    id: str
    run_id: str
    max_files: int = Field(gt=0)
    max_lines: int = Field(gt=0)
    max_lockfile_packages: int | None = Field(default=None, gt=0)
    max_lockfile_lines: int | None = Field(default=None, gt=0)
    max_lockfile_size_mb: int | None = Field(default=None, gt=0)
    allowed_kinds: list[str]
    protected_paths: list[str]
    secret_scan_status: GuardrailStatus = GuardrailStatus.PASSED
    created_at: str


@dataclass(frozen=True)
class RepoInfo:
    owner: str
    name: str
    default_branch: str
    private: bool = False
    can_push: bool = False


@dataclass(frozen=True)
class PullRequestInfo:
    number: int
    url: str
    head_ref: str
    base_ref: str
    state: PullRequestState
    is_draft: bool
    merged_at: str | None = None
    closed_at: str | None = None


@dataclass(frozen=True)
class ReviewInfo:
    reviewer: str
    state: str
    submitted_at: str | None = None


@dataclass(frozen=True)
class CommandResult:
    command: str
    exit_code: int
    stdout: str = ""
    stderr: str = ""
    duration_seconds: float = 0.0
    timed_out: bool = False

    @property
    def ok(self) -> bool:
        return self.exit_code == 0 and not self.timed_out


@dataclass(frozen=True)
class CheckSpec:
    name: str
    command: list[str]


@dataclass(frozen=True)
class CheckResult:
    spec: CheckSpec
    result: CommandResult


@dataclass(frozen=True)
class PatchProposal:
    files: dict[str, str] = field(default_factory=dict)
    summary: str = ""
    rationale: str = ""
    risk: RiskLevel = RiskLevel.LOW
