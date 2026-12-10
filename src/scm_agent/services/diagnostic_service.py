"""Read-only onboarding diagnostic orchestration."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

from scm_agent.adapters.checks.discovery import CheckDiscovery
from scm_agent.adapters.github.diagnostic_guard import DiagnosticHostGuard
from scm_agent.adapters.persistence.diagnostic_store import DiagnosticStore
from scm_agent.adapters.persistence.repositories import SqliteStore
from scm_agent.adapters.persistence.scheduling_store import SchedulingStore
from scm_agent.adapters.sandbox.workspace import GitWorkspace, WorkspaceManager
from scm_agent.adapters.secrets.scanner import DetectSecretsScanner
from scm_agent.config import Settings
from scm_agent.domain.diagnostics import (
    DiagnosticCheck,
    DiagnosticRequest,
    DiagnosticRun,
    FleetDiagnosticSummary,
    RepositoryDiagnostic,
    aggregate_status,
)
from scm_agent.domain.enums import (
    DiagnosticCheckStatus,
    DiagnosticScope,
    DiagnosticSeverity,
    DiagnosticStatus,
)
from scm_agent.domain.errors import NotFoundError, ScmAgentError
from scm_agent.domain.models import RepositoryConnection, utc_now
from scm_agent.domain.ports import RepositoryHost
from scm_agent.services import diagnostic_checks as checks
from scm_agent.services.dependency_service import DependencyService
from scm_agent.services.diagnostic_report import (
    fleet_payload,
    overall_for_reports,
    render_fleet,
    render_repository,
    repository_payload,
    write_saved_report,
)

CAVEAT = (
    "Preflight assessment only. No repository code or model was run, and a ready "
    "result does not authorize delivery; a dry-run is required to verify candidate "
    "selection and validation."
)


class DiagnosticService:
    """Runs an ordered, read-only readiness assessment for repositories."""

    def __init__(
        self,
        *,
        settings: Settings,
        store: SqliteStore,
        scheduling: SchedulingStore,
        host: RepositoryHost,
        dependency_service: DependencyService,
        diagnostic_store: DiagnosticStore,
        workspace_manager: WorkspaceManager,
        scanner: DetectSecretsScanner | None = None,
        check_discovery: CheckDiscovery | None = None,
    ) -> None:
        self.settings = settings
        self.store = store
        self.scheduling = scheduling
        self.host = host
        self.dependency_service = dependency_service
        self.diagnostic_store = diagnostic_store
        self.workspace_manager = workspace_manager
        self.scanner = scanner or DetectSecretsScanner()
        self.check_discovery = check_discovery or CheckDiscovery()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def diagnose_repository(
        self,
        owner: str,
        name: str,
        *,
        goal: str = "auto",
        check_commands: list[str] | None = None,
        requested_by: str = "cli",
        save: bool = False,
        timeout_seconds: int | None = None,
    ) -> RepositoryDiagnostic:
        request = DiagnosticRequest(
            scope_type=DiagnosticScope.REPOSITORY,
            owner=owner,
            name=name,
            goal=goal,
            check_commands=check_commands or [],
            requested_by=requested_by,
            save=save,
            timeout_seconds=timeout_seconds or self.settings.diagnostic_timeout_seconds,
        )
        diagnostic_id = str(uuid.uuid4())
        registered = self.store.find_repository(owner, name)
        report = self._evaluate_repository(request, diagnostic_id=diagnostic_id)
        self._persist(
            diagnostic_id=diagnostic_id,
            scope_type=DiagnosticScope.REPOSITORY,
            repository_id=registered.id if registered else None,
            group_id=None,
            target_label=f"{owner}/{name}",
            goal=goal,
            report=report,
            payload=repository_payload(report),
            requested_by=requested_by,
        )
        if save:
            write_saved_report(
                self.settings.artifact_dir,
                diagnostic_id,
                markdown=render_repository(report),
                payload=repository_payload(report),
            )
        return report

    def diagnose_group(
        self,
        group_id: str,
        *,
        goal: str = "auto",
        check_commands: list[str] | None = None,
        requested_by: str = "cli",
        save: bool = False,
        timeout_seconds: int | None = None,
    ) -> FleetDiagnosticSummary:
        group = self.scheduling.get_group(group_id)
        if group is None:
            raise NotFoundError(f"Group {group_id} was not found")
        repository_ids = list(dict.fromkeys(self.scheduling.list_group_repository_ids(group.id)))
        diagnostic_id = str(uuid.uuid4())
        started_at = utc_now()
        reports = self._evaluate_group(
            repository_ids,
            diagnostic_id=diagnostic_id,
            goal=goal,
            check_commands=check_commands or [],
            timeout_seconds=timeout_seconds or self.settings.diagnostic_timeout_seconds,
        )
        finished_at = utc_now()
        summary = FleetDiagnosticSummary(
            diagnostic_id=diagnostic_id,
            group_id=group.id,
            group_name=group.name,
            status=overall_for_reports(reports),
            reports=reports,
            duration_seconds=self._duration_seconds(started_at, finished_at),
            started_at=started_at,
            finished_at=finished_at,
            caveat=CAVEAT,
        )
        payload = fleet_payload(summary)
        self._persist(
            diagnostic_id=diagnostic_id,
            scope_type=DiagnosticScope.GROUP,
            repository_id=None,
            group_id=group.id,
            target_label=group.name,
            goal=goal,
            report=None,
            payload=payload,
            requested_by=requested_by,
            status=summary.status,
            started_at=summary.started_at,
            finished_at=summary.finished_at,
            duration_seconds=summary.duration_seconds,
        )
        if save:
            write_saved_report(
                self.settings.artifact_dir,
                diagnostic_id,
                markdown=render_fleet(summary),
                payload=payload,
            )
        return summary

    # ------------------------------------------------------------------
    # Evaluation
    # ------------------------------------------------------------------
    def _evaluate_group(
        self,
        repository_ids: list[str],
        *,
        diagnostic_id: str,
        goal: str,
        check_commands: list[str],
        timeout_seconds: int,
    ) -> list[RepositoryDiagnostic]:
        if not repository_ids:
            return []
        limit = self.settings.max_repositories_per_batch
        entries: list[tuple[str, RepositoryConnection | None]] = [
            (repo_id, self.store.get_repository(repo_id)) for repo_id in repository_ids
        ]
        reports: list[RepositoryDiagnostic | None] = [None] * len(entries)
        active_requests: list[tuple[int, DiagnosticRequest]] = []
        for index, (repo_id, repo) in enumerate(entries):
            if index >= limit:
                reports[index] = self._unavailable_report(
                    diagnostic_id,
                    owner="unavailable",
                    name=repo_id[:8],
                    reason="Repository exceeds the configured fleet limit",
                )
                continue
            if repo is None or not repo.is_active:
                reports[index] = self._unavailable_report(
                    diagnostic_id,
                    owner=repo.owner if repo else "unavailable",
                    name=repo.name if repo else repo_id[:8],
                    reason=(
                        "Repository is inactive"
                        if repo is not None
                        else "Repository is missing from the registry"
                    ),
                )
                continue
            active_requests.append(
                (
                    index,
                    DiagnosticRequest(
                        scope_type=DiagnosticScope.REPOSITORY,
                        owner=repo.owner,
                        name=repo.name,
                        goal=goal,
                        check_commands=check_commands,
                        timeout_seconds=timeout_seconds,
                    ),
                )
            )
        if active_requests:
            workers = min(self.settings.diagnostic_max_parallel, len(active_requests))
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futures = {
                    index: pool.submit(
                        self._evaluate_repository, request, diagnostic_id=diagnostic_id
                    )
                    for index, request in active_requests
                }
                for index, future in futures.items():
                    reports[index] = future.result()
        return [report for report in reports if report is not None]

    def _unavailable_report(
        self,
        diagnostic_id: str,
        *,
        owner: str,
        name: str,
        reason: str,
        started_at: str | None = None,
    ) -> RepositoryDiagnostic:
        start = started_at or utc_now()
        checks_list = [
            checks.make_check(
                "access",
                DiagnosticCheckStatus.FAIL,
                reason=reason,
                remediation="Register an active repository and verify read access.",
            ),
            checks.check_registration(None),
            checks.check_caveat(),
        ]
        return self._report(
            diagnostic_id,
            owner,
            name,
            default_branch=None,
            registered=False,
            checks_list=checks_list,
            started_at=start,
        )

    def _evaluate_repository(
        self,
        request: DiagnosticRequest,
        *,
        diagnostic_id: str,
    ) -> RepositoryDiagnostic:
        assert request.owner is not None and request.name is not None
        owner, name = request.owner, request.name
        started_at = utc_now()
        checks_list: list[DiagnosticCheck] = []
        repo = self.store.find_repository(owner, name)
        workspace: GitWorkspace | None = None
        try:
            info = None
            access_error = None
            try:
                info = DiagnosticHostGuard(self.host).verify_access(owner, name)
            except ScmAgentError as exc:
                access_error = exc.message
            except Exception as exc:  # pragma: no cover - defensive boundary
                access_error = str(exc)
            checks_list.append(checks.check_access(info, access_error))
            checks_list.append(checks.check_registration(repo))

            if info is None:
                checks_list.append(checks.check_caveat())
                return self._report(
                    diagnostic_id,
                    owner,
                    name,
                    default_branch=None,
                    registered=repo is not None,
                    checks_list=checks_list,
                    started_at=started_at,
                )

            try:
                workspace = self.workspace_manager.create(
                    f"{diagnostic_id}-{owner}-{name}",
                    f"diagnostic/{diagnostic_id[:8]}",
                    read_only=True,
                )
                workspace.clone(
                    self._clone_url(owner, name),
                    token=self.settings.github_token,
                    depth=1,
                )
            except Exception as exc:
                checks_list[0] = checks.make_check(
                    "access",
                    DiagnosticCheckStatus.FAIL,
                    reason=f"Repository could not be cloned: {exc}",
                    remediation="Verify read access and network availability, then retry.",
                )
                checks_list.append(checks.check_caveat())
                return self._report(
                    diagnostic_id,
                    owner,
                    name,
                    default_branch=info.default_branch,
                    registered=repo is not None,
                    checks_list=checks_list,
                    started_at=started_at,
                )

            workspace_path = workspace.repo
            timeout = request.timeout_seconds
            checks_list.extend(
                [
                    self._safe(
                        "active_work",
                        lambda: checks.check_active_work(
                            repo.id if repo else None, self.store, self.scheduling
                        ),
                    ),
                    self._safe(
                        "agent_branches",
                        lambda: checks.check_agent_branches(workspace_path, timeout),
                    ),
                    self._safe(
                        "size",
                        lambda: checks.check_size(
                            workspace_path, self.settings.max_repository_lines, timeout
                        ),
                    ),
                    self._safe(
                        "checks",
                        lambda: checks.check_checks(
                            workspace_path, request.check_commands, self.check_discovery
                        ),
                    ),
                    self._safe(
                        "dependencies",
                        lambda: checks.check_dependencies(
                            workspace_path, self.dependency_service, timeout
                        ),
                    ),
                    self._safe(
                        "protected_paths",
                        lambda: checks.check_protected_paths(
                            workspace_path,
                            tuple(self.settings.protected_paths),
                            timeout,
                        ),
                    ),
                    self._safe(
                        "secrets",
                        lambda: checks.check_secrets(
                            workspace_path,
                            self.scanner,
                            self.settings.diagnostic_max_scan_files,
                            timeout,
                        ),
                    ),
                    self._safe(
                        "configuration",
                        lambda: checks.check_configuration(self.settings, request.goal),
                    ),
                    checks.check_caveat(),
                ]
            )
            return self._report(
                diagnostic_id,
                owner,
                name,
                default_branch=info.default_branch,
                registered=repo is not None,
                checks_list=checks_list,
                started_at=started_at,
            )
        finally:
            if workspace is not None:
                workspace.cleanup()

    def _report(
        self,
        diagnostic_id: str,
        owner: str,
        name: str,
        *,
        default_branch: str | None,
        registered: bool,
        checks_list: list[DiagnosticCheck],
        started_at: str,
    ) -> RepositoryDiagnostic:
        finished_at = utc_now()
        return RepositoryDiagnostic(
            id=str(uuid.uuid4()),
            diagnostic_id=diagnostic_id,
            owner=owner,
            name=name,
            default_branch=default_branch,
            registered=registered,
            status=aggregate_status(checks_list),
            checks=checks_list,
            duration_seconds=self._duration_seconds(started_at, finished_at),
            started_at=started_at,
            finished_at=finished_at,
            caveat=CAVEAT,
        )

    @staticmethod
    def _safe(check_id: str, runner: Callable[[], DiagnosticCheck]) -> DiagnosticCheck:
        try:
            return runner()
        except Exception as exc:  # pragma: no cover - defensive boundary
            return checks.make_check(
                check_id,
                DiagnosticCheckStatus.FAIL,
                reason=f"{check_id} check failed: {exc}",
                remediation="Review the repository setup and retry the diagnostic.",
                severity=DiagnosticSeverity.BLOCKING,
            )

    # ------------------------------------------------------------------
    # Persistence and helpers
    # ------------------------------------------------------------------
    def _persist(
        self,
        *,
        diagnostic_id: str,
        scope_type: DiagnosticScope,
        repository_id: str | None,
        group_id: str | None,
        target_label: str,
        goal: str,
        report: RepositoryDiagnostic | None,
        payload: dict[str, object],
        requested_by: str,
        status: DiagnosticStatus | None = None,
        started_at: str | None = None,
        finished_at: str | None = None,
        duration_seconds: int | None = None,
    ) -> None:
        final_status = status or (report.status if report else DiagnosticStatus.UNAVAILABLE)
        final_started = started_at or (report.started_at if report else utc_now())
        final_finished = finished_at or (report.finished_at if report else utc_now())
        final_duration = duration_seconds or (
            report.duration_seconds
            if report
            else self._duration_seconds(final_started, final_finished)
        )
        run = DiagnosticRun(
            id=diagnostic_id,
            scope_type=scope_type,
            repository_id=repository_id,
            group_id=group_id,
            target_label=target_label,
            goal=goal,
            status=final_status,
            started_at=final_started,
            finished_at=final_finished,
            duration_seconds=final_duration,
            report=payload,
            created_at=utc_now(),
        )
        self.diagnostic_store.add_run(run)
        self.diagnostic_store.add_audit_event(
            diagnostic_id,
            "diagnostic.started",
            actor_id=requested_by,
            details={"scope": scope_type.value, "target": target_label, "goal": goal},
        )
        action = (
            "diagnostic.unavailable"
            if final_status is DiagnosticStatus.UNAVAILABLE
            else "diagnostic.completed"
        )
        self.diagnostic_store.add_audit_event(
            diagnostic_id,
            action,
            actor_id=requested_by,
            details={
                "status": final_status.value,
                "duration_seconds": final_duration,
                "remote_side_effects": False,
            },
        )

    def _clone_url(self, owner: str, name: str) -> str:
        builder = getattr(self.host, "clone_url", None)
        if builder is not None:
            return str(builder(owner, name))
        return f"https://github.com/{owner}/{name}.git"

    @staticmethod
    def _duration_seconds(started_at: str, finished_at: str) -> int:
        try:
            start = datetime.fromisoformat(started_at.replace("Z", "+00:00"))
            end = datetime.fromisoformat(finished_at.replace("Z", "+00:00"))
        except ValueError:
            return 0
        if start.tzinfo is None:
            start = start.replace(tzinfo=UTC)
        if end.tzinfo is None:
            end = end.replace(tzinfo=UTC)
        return max(0, int((end - start).total_seconds()))
