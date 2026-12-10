"""Ordered, read-only checks for onboarding diagnostics."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from scm_agent.adapters.checks.discovery import CheckDiscovery
from scm_agent.adapters.persistence.repositories import SqliteStore
from scm_agent.adapters.persistence.scheduling_store import SchedulingStore
from scm_agent.adapters.secrets.scanner import DetectSecretsScanner
from scm_agent.analyzers.lockfiles.tooling import run_command
from scm_agent.config import Settings
from scm_agent.domain.diagnostics import DiagnosticCheck
from scm_agent.domain.enums import (
    DiagnosticCheckStatus,
    DiagnosticSeverity,
)
from scm_agent.domain.errors import (
    DependencyError,
    InconsistentLockfileError,
    LockfileTooLargeError,
    UnsupportedLockfileError,
    UnsupportedLockfileFormatError,
    UnsupportedRepositoryError,
)
from scm_agent.domain.models import RepoInfo, RepositoryConnection
from scm_agent.policies.protected_paths import protected_matches
from scm_agent.services.dependency_service import DependencyService

CATALOG: tuple[tuple[str, str, DiagnosticSeverity], ...] = (
    ("access", "Repository access", DiagnosticSeverity.BLOCKING),
    ("registration", "Registration state", DiagnosticSeverity.INFO),
    ("active_work", "Active work", DiagnosticSeverity.WARNING),
    ("agent_branches", "Existing agent branches", DiagnosticSeverity.WARNING),
    ("size", "Repository scope", DiagnosticSeverity.BLOCKING),
    ("checks", "Discoverable checks", DiagnosticSeverity.BLOCKING),
    ("dependencies", "Dependency setup", DiagnosticSeverity.BLOCKING),
    ("protected_paths", "Protected paths", DiagnosticSeverity.INFO),
    ("secrets", "Baseline secrets", DiagnosticSeverity.BLOCKING),
    ("configuration", "Runtime configuration", DiagnosticSeverity.BLOCKING),
    ("readiness_caveat", "Preflight caveat", DiagnosticSeverity.INFO),
)

CATALOG_BY_ID = {item[0]: item for item in CATALOG}
_MAX_TEXT_BYTES = 1_000_000


def make_check(
    check_id: str,
    status: DiagnosticCheckStatus,
    *,
    reason: str = "",
    remediation: str | None = None,
    details: dict[str, Any] | None = None,
    severity: DiagnosticSeverity | None = None,
) -> DiagnosticCheck:
    title, default_severity = CATALOG_BY_ID[check_id][1:]
    return DiagnosticCheck(
        id=check_id,
        title=title,
        severity=severity or default_severity,
        status=status,
        reason=reason,
        remediation=remediation,
        details=details or {},
    )


def tracked_files(workspace: Path, timeout: int) -> list[str]:
    result = run_command(workspace, ["git", "ls-files", "-z"], timeout)
    if not result.ok:
        return []
    return [item for item in result.stdout.split("\0") if item]


def _is_text_file(path: Path) -> bool:
    try:
        if path.stat().st_size > _MAX_TEXT_BYTES:
            return False
        data = path.read_bytes()[:1024]
    except OSError:
        return False
    return b"\0" not in data


def count_lines(workspace: Path, timeout: int) -> int:
    total = 0
    for relative in tracked_files(workspace, timeout):
        path = workspace / relative
        if not path.is_file() or not _is_text_file(path):
            continue
        try:
            data = path.read_bytes()
        except OSError:
            continue
        total += data.count(b"\n") + (1 if data and not data.endswith(b"\n") else 0)
    return total


def check_access(info: RepoInfo | None, error: str | None) -> DiagnosticCheck:
    if info is None:
        return make_check(
            "access",
            DiagnosticCheckStatus.FAIL,
            reason=error or "Repository could not be accessed",
            remediation="Verify the repository name, token permissions, and network access.",
        )
    return make_check(
        "access",
        DiagnosticCheckStatus.PASS,
        reason=f"Read access confirmed for {info.owner}/{info.name}",
        details={"default_branch": info.default_branch},
    )


def check_registration(repo: RepositoryConnection | None) -> DiagnosticCheck:
    if repo is None:
        return make_check(
            "registration",
            DiagnosticCheckStatus.PASS,
            reason="Repository is not registered; the assessment is read-only",
            details={"state": "unregistered"},
        )
    if not repo.is_active:
        return make_check(
            "registration",
            DiagnosticCheckStatus.WARN,
            reason="Repository is registered but inactive",
            remediation="Reactivate the repository before scheduling work.",
            details={"state": "inactive"},
        )
    return make_check(
        "registration",
        DiagnosticCheckStatus.PASS,
        reason="Repository is registered and active",
        details={"state": "active"},
    )


def check_active_work(
    repo_id: str | None,
    store: SqliteStore,
    scheduling: SchedulingStore,
) -> DiagnosticCheck:
    if repo_id is None:
        return make_check(
            "active_work",
            DiagnosticCheckStatus.PASS,
            reason="Repository is not registered; no active work to inspect",
        )
    active = store.active_run_for_repository(repo_id)
    if active is not None:
        return make_check(
            "active_work",
            DiagnosticCheckStatus.WARN,
            reason="An active run exists for this repository",
            remediation="Wait for the active run to finish before starting new work.",
            details={"run_id": active.id, "status": active.status.value},
        )
    if scheduling.has_open_pull_request(repo_id):
        return make_check(
            "active_work",
            DiagnosticCheckStatus.WARN,
            reason="An open Draft PR exists for this repository",
            remediation="Review or close the open Draft PR before starting new work.",
        )
    return make_check(
        "active_work",
        DiagnosticCheckStatus.PASS,
        reason="No active run or open Draft PR",
    )


def check_agent_branches(workspace: Path, timeout: int) -> DiagnosticCheck:
    result = run_command(
        workspace,
        ["git", "ls-remote", "--heads", "origin", "refs/heads/agent/*"],
        timeout,
    )
    if not result.ok:
        return make_check(
            "agent_branches",
            DiagnosticCheckStatus.SKIP,
            reason="Remote branches could not be listed",
            details={"prerequisite": "access"},
        )
    branches = [line.split()[1] for line in result.stdout.splitlines() if line.strip()]
    if branches:
        return make_check(
            "agent_branches",
            DiagnosticCheckStatus.WARN,
            reason=f"{len(branches)} agent branch(es) already exist",
            remediation="Review or clean up stale agent branches before onboarding.",
            details={"branches": branches[:20]},
        )
    return make_check(
        "agent_branches",
        DiagnosticCheckStatus.PASS,
        reason="No agent branches found",
    )


def check_size(workspace: Path, max_lines: int, timeout: int) -> DiagnosticCheck:
    lines = count_lines(workspace, timeout)
    if lines > max_lines:
        return make_check(
            "size",
            DiagnosticCheckStatus.FAIL,
            reason=f"Repository has {lines} tracked lines, above the {max_lines} limit",
            remediation="Reduce the repository scope or split it before onboarding.",
            details={"lines": lines, "max_lines": max_lines},
        )
    if lines > int(max_lines * 0.8):
        return make_check(
            "size",
            DiagnosticCheckStatus.WARN,
            reason=f"Repository has {lines} tracked lines, near the {max_lines} limit",
            remediation="Expect slower runs and review the supported scope.",
            details={"lines": lines, "max_lines": max_lines},
        )
    return make_check(
        "size",
        DiagnosticCheckStatus.PASS,
        reason=f"Repository has {lines} tracked lines",
        details={"lines": lines, "max_lines": max_lines},
    )


def check_checks(
    workspace: Path,
    configured: list[str],
    discovery: CheckDiscovery,
) -> DiagnosticCheck:
    if configured:
        return make_check(
            "checks",
            DiagnosticCheckStatus.PASS,
            reason=f"{len(configured)} configured check(s) supplied",
            details={"configured": len(configured)},
        )
    try:
        specs = discovery.discover(workspace, [])
    except UnsupportedRepositoryError as exc:
        return make_check(
            "checks",
            DiagnosticCheckStatus.FAIL,
            reason=str(exc),
            remediation="Add a tests directory or pass --check with a check command.",
        )
    if not specs:
        return make_check(
            "checks",
            DiagnosticCheckStatus.FAIL,
            reason="No checks were discovered",
            remediation="Add a tests directory or pass --check with a check command.",
        )
    return make_check(
        "checks",
        DiagnosticCheckStatus.PASS,
        reason=f"{len(specs)} check(s) discovered",
        details={"checks": [spec.name for spec in specs]},
    )


def check_dependencies(
    workspace: Path,
    dependency_service: DependencyService,
    timeout: int,
) -> DiagnosticCheck:
    if (
        not (workspace / "pyproject.toml").exists()
        and not (workspace / "requirements.txt").exists()
    ):
        return make_check(
            "dependencies",
            DiagnosticCheckStatus.FAIL,
            reason="No supported Python manifest was found",
            remediation="Add pyproject.toml or requirements.txt before onboarding.",
        )
    try:
        detected = dependency_service.detect(workspace)
    except (
        UnsupportedLockfileError,
        UnsupportedLockfileFormatError,
        InconsistentLockfileError,
        LockfileTooLargeError,
        DependencyError,
    ) as exc:
        return make_check(
            "dependencies",
            DiagnosticCheckStatus.FAIL,
            reason=str(exc),
            remediation=(
                "Fix the dependency setup: one supported uv/Poetry pair with a consistent lockfile."
            ),
        )
    if detected is None:
        return make_check(
            "dependencies",
            DiagnosticCheckStatus.PASS,
            reason="Manifest-only dependency setup (no supported lockfile)",
            details={"manager": "manifest"},
        )
    return make_check(
        "dependencies",
        DiagnosticCheckStatus.PASS,
        reason=f"{detected.manager.value} lockfile is consistent",
        details={
            "manager": detected.manager.value,
            "format_version": detected.format_version,
        },
    )


def check_protected_paths(
    workspace: Path,
    protected_paths: tuple[str, ...],
    timeout: int,
) -> DiagnosticCheck:
    matches = protected_matches(tracked_files(workspace, timeout), protected_paths)
    if matches:
        return make_check(
            "protected_paths",
            DiagnosticCheckStatus.PASS,
            reason=f"{len(matches)} protected path(s) present; modifications will be blocked",
            details={"paths": sorted(matches)[:20]},
        )
    return make_check(
        "protected_paths",
        DiagnosticCheckStatus.PASS,
        reason="No protected paths present",
    )


def check_secrets(
    workspace: Path,
    scanner: DetectSecretsScanner,
    max_scan_files: int,
    timeout: int,
) -> DiagnosticCheck:
    files = [
        relative
        for relative in tracked_files(workspace, timeout)
        if (workspace / relative).is_file() and _is_text_file(workspace / relative)
    ]
    truncated = len(files) > max_scan_files
    scanned = files[:max_scan_files]
    findings = scanner.scan(workspace, scanned)
    if findings:
        return make_check(
            "secrets",
            DiagnosticCheckStatus.FAIL,
            reason=f"{len(findings)} potential secret finding(s) in tracked files",
            remediation="Remove or rotate the secret before onboarding.",
            details={"findings": findings[:20]},
        )
    if truncated:
        return make_check(
            "secrets",
            DiagnosticCheckStatus.WARN,
            reason=f"Secret scan was truncated after {max_scan_files} files",
            remediation="Review remaining files manually or reduce the repository scope.",
            details={"scanned": max_scan_files, "total": len(files)},
        )
    return make_check(
        "secrets",
        DiagnosticCheckStatus.PASS,
        reason=f"No secrets found in {len(scanned)} scanned files",
        details={"scanned": len(scanned)},
    )


def check_configuration(settings: Settings, goal: str) -> DiagnosticCheck:
    missing_repository = not settings.github_token or not settings.github_bot_login
    missing_model = not settings.llm_model or not settings.llm_api_key
    if missing_repository:
        return make_check(
            "configuration",
            DiagnosticCheckStatus.FAIL,
            reason="GitHub token or bot identity is not configured",
            remediation="Set GITHUB_TOKEN and GITHUB_BOT_LOGIN.",
        )
    if missing_model:
        if goal in {"auto", "bug"}:
            return make_check(
                "configuration",
                DiagnosticCheckStatus.FAIL,
                reason="Model configuration is required for the requested goal",
                remediation="Set LLM_MODEL and LLM_API_KEY, or request a deps-only diagnostic.",
            )
        return make_check(
            "configuration",
            DiagnosticCheckStatus.WARN,
            reason="Model configuration is missing; dependency analysis may still run",
            remediation="Set LLM_MODEL and LLM_API_KEY before bug-fix work.",
        )
    return make_check(
        "configuration",
        DiagnosticCheckStatus.PASS,
        reason="Repository and model configuration present",
    )


def check_caveat() -> DiagnosticCheck:
    return make_check(
        "readiness_caveat",
        DiagnosticCheckStatus.PASS,
        reason=(
            "Preflight assessment only; a dry-run is required to verify candidate "
            "selection and validation"
        ),
    )
