"""Domain models for read-only onboarding diagnostics."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, model_validator

from scm_agent.domain.enums import (
    DiagnosticCheckStatus,
    DiagnosticScope,
    DiagnosticSeverity,
    DiagnosticStatus,
)


def aggregate_status(checks: list[DiagnosticCheck]) -> DiagnosticStatus:
    """Aggregate checks using the contract order: unavailable, blocked, warnings, ready."""

    if not checks:
        return DiagnosticStatus.UNAVAILABLE
    access = next((check for check in checks if check.id == "access"), None)
    if access is not None and access.status is DiagnosticCheckStatus.FAIL:
        return DiagnosticStatus.UNAVAILABLE
    if any(
        check.status is DiagnosticCheckStatus.FAIL and check.severity is DiagnosticSeverity.BLOCKING
        for check in checks
    ):
        return DiagnosticStatus.BLOCKED
    if any(
        check.status is DiagnosticCheckStatus.WARN
        or (
            check.status is DiagnosticCheckStatus.FAIL
            and check.severity is DiagnosticSeverity.WARNING
        )
        for check in checks
    ):
        return DiagnosticStatus.READY_WITH_WARNINGS
    return DiagnosticStatus.READY


class DiagnosticRequest(BaseModel):
    scope_type: DiagnosticScope
    owner: str | None = None
    name: str | None = None
    group_id: str | None = None
    goal: str = "auto"
    check_commands: list[str] = Field(default_factory=list)
    requested_by: str = "cli"
    save: bool = False
    timeout_seconds: int = Field(default=120, gt=0)

    @model_validator(mode="after")
    def _validate_scope(self) -> DiagnosticRequest:
        if self.scope_type is DiagnosticScope.REPOSITORY:
            if not self.owner or not self.name or self.group_id is not None:
                raise ValueError("repository scope requires owner/name and no group")
        else:
            if not self.group_id or self.owner or self.name:
                raise ValueError("group scope requires a group and no repository")
        if self.goal not in {"auto", "deps", "bug"}:
            raise ValueError("goal must be auto, deps, or bug")
        return self


class DiagnosticCheck(BaseModel):
    id: str
    title: str
    severity: DiagnosticSeverity
    status: DiagnosticCheckStatus
    reason: str = ""
    remediation: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_check(self) -> DiagnosticCheck:
        if self.status in {DiagnosticCheckStatus.WARN, DiagnosticCheckStatus.FAIL}:
            if not self.reason:
                raise ValueError("warn/fail checks require a reason")
            if not self.remediation:
                raise ValueError("warn/fail checks require remediation")
        if self.status is DiagnosticCheckStatus.SKIP:
            if not self.reason:
                raise ValueError("skip checks require a reason")
            if not self.details.get("prerequisite"):
                raise ValueError("skip checks require details.prerequisite")
        if self.status is DiagnosticCheckStatus.FAIL and self.severity is DiagnosticSeverity.INFO:
            raise ValueError("a failing check cannot have info severity")
        return self


class RepositoryDiagnostic(BaseModel):
    id: str
    diagnostic_id: str
    owner: str
    name: str
    default_branch: str | None = None
    registered: bool = False
    status: DiagnosticStatus
    checks: list[DiagnosticCheck] = Field(default_factory=list)
    duration_seconds: int = Field(ge=0)
    started_at: str
    finished_at: str
    caveat: str
    remote_side_effects: bool = False

    @model_validator(mode="after")
    def _validate_report(self) -> RepositoryDiagnostic:
        ids = [check.id for check in self.checks]
        if len(ids) != len(set(ids)):
            raise ValueError("check IDs must be unique")
        if self.status is not DiagnosticStatus.UNAVAILABLE:
            expected = aggregate_status(self.checks)
            if self.status is not expected:
                raise ValueError(
                    f"status {self.status.value} does not match aggregated {expected.value}"
                )
        return self

    @property
    def next_actions(self) -> list[str]:
        actions: list[str] = []
        for check in self.checks:
            if (
                check.status in {DiagnosticCheckStatus.WARN, DiagnosticCheckStatus.FAIL}
                and check.remediation
                and check.remediation not in actions
            ):
                actions.append(check.remediation)
        return actions


class FleetDiagnosticSummary(BaseModel):
    diagnostic_id: str
    group_id: str
    group_name: str
    status: DiagnosticStatus
    reports: list[RepositoryDiagnostic] = Field(default_factory=list)
    duration_seconds: int = Field(ge=0)
    started_at: str
    finished_at: str
    caveat: str
    remote_side_effects: bool = False

    @property
    def counts(self) -> dict[str, int]:
        counts = {
            "total": len(self.reports),
            "ready": 0,
            "ready_with_warnings": 0,
            "blocked": 0,
            "unavailable": 0,
        }
        for report in self.reports:
            counts[report.status.value] += 1
        return counts


class DiagnosticRun(BaseModel):
    id: str
    scope_type: DiagnosticScope
    repository_id: str | None = None
    group_id: str | None = None
    target_label: str
    goal: str
    status: DiagnosticStatus
    started_at: str
    finished_at: str
    duration_seconds: int = Field(ge=0)
    report: dict[str, Any]
    created_at: str
