from __future__ import annotations

import re
import threading
import uuid
from collections.abc import Callable
from typing import Any

from sqlalchemy.exc import IntegrityError

from scm_agent.adapters.checks.discovery import CheckDiscovery
from scm_agent.adapters.github.dry_run import RemoteWriteGuard
from scm_agent.adapters.persistence.dependency_store import DependencyStore
from scm_agent.adapters.persistence.dry_run_store import DryRunStore
from scm_agent.adapters.persistence.repositories import SqliteStore
from scm_agent.adapters.sandbox.workspace import GitWorkspace, WorkspaceManager
from scm_agent.analyzers.bug_fixes import BugFixAnalyzer
from scm_agent.analyzers.dependencies import DependencyAnalyzer
from scm_agent.config import Settings
from scm_agent.domain.enums import (
    TERMINAL_RUN_STATUSES,
    ActorType,
    CandidateKind,
    DryRunOutcome,
    RunMode,
    RunStatus,
    ValidationPhase,
    ValidationStatus,
)
from scm_agent.domain.errors import (
    CheckValidationError,
    ConcurrentRunError,
    DryRunViolationError,
    GuardrailViolationError,
    NoCandidateError,
    NotFoundError,
    PolicyError,
    ScmAgentError,
)
from scm_agent.domain.models import (
    CandidateChange,
    CheckResult,
    CheckSpec,
    DraftPullRequest,
    MaintenanceRun,
    ProposedChangeSet,
    RepositoryConnection,
    ValidationResult,
    utc_now,
)
from scm_agent.domain.ports import (
    ArtifactStore,
    ModelClient,
    RepositoryHost,
    SandboxRunner,
)
from scm_agent.domain.redaction import redact
from scm_agent.domain.state_machine import RunStateMachine
from scm_agent.policies.protected_paths import is_protected
from scm_agent.services.audit_service import AuditService
from scm_agent.services.candidate_service import CandidateService
from scm_agent.services.decision_sync_service import DecisionSyncService
from scm_agent.services.dependency_install import install_commands
from scm_agent.services.dependency_service import ApplyResult, DependencyService
from scm_agent.services.dry_run_service import DryRunService
from scm_agent.services.guardrail_service import GuardrailService
from scm_agent.services.report_service import ReportService
from scm_agent.services.repository_service import RepositoryService


class RunService:
    def __init__(
        self,
        *,
        settings: Settings,
        store: SqliteStore,
        host: RepositoryHost,
        sandbox: SandboxRunner,
        model: ModelClient,
        artifacts: ArtifactStore,
        workspace_manager: WorkspaceManager,
        audit: AuditService,
        guardrails: GuardrailService,
        check_discovery: CheckDiscovery | None = None,
        dependency_analyzer: DependencyAnalyzer | None = None,
        bug_analyzer: BugFixAnalyzer | None = None,
        candidates: CandidateService | None = None,
        dependency_service: DependencyService | None = None,
        dependency_store: DependencyStore | None = None,
        dry_run_store: DryRunStore | None = None,
        dry_run_service: DryRunService | None = None,
        progress: Callable[[str], None] | None = None,
    ) -> None:
        self.settings = settings
        self.store = store
        self.host = host
        self.sandbox = sandbox
        self.model = model
        self.artifacts = artifacts
        self.workspace_manager = workspace_manager
        self.audit = audit
        self.guardrails = guardrails
        self.repositories = RepositoryService(store, host, settings)
        self.check_discovery = check_discovery or CheckDiscovery()
        self.dependency_store = dependency_store or DependencyStore(store.factory)
        self.dependency_service = dependency_service or DependencyService(
            max_lockfile_size_mb=settings.max_lockfile_size_mb,
            tool_timeout=settings.dependency_tool_timeout_seconds,
            max_lockfile_packages=settings.max_lockfile_packages,
        )
        self.dependency_analyzer = dependency_analyzer or DependencyAnalyzer(
            lockfile_service=self.dependency_service
        )
        self.bug_analyzer = bug_analyzer or BugFixAnalyzer()
        self.candidate_service = candidates or CandidateService()
        self._progress = progress or (lambda _message: None)
        self._lockfile_results: dict[str, ApplyResult] = {}
        self.dry_run_store = dry_run_store or DryRunStore(store.factory)
        self.dry_run_service = dry_run_service or DryRunService()
        self.report_service = ReportService(
            store, dependency_store=self.dependency_store, dry_run_store=self.dry_run_store
        )
        self.decision_sync = DecisionSyncService(store, host, audit)
        self._state_machine = RunStateMachine(settings.max_repair_attempts)
        self._semaphore = threading.BoundedSemaphore(settings.max_concurrent_runs)
        self._workspaces: dict[str, GitWorkspace] = {}
        from scm_agent.agent.graph import RunGraph

        self._graph = RunGraph(self)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def create_run(
        self,
        repo: RepositoryConnection,
        *,
        requested_by: str = "cli",
        goal: str = "auto",
        actor_type: ActorType = ActorType.HUMAN,
        mode: RunMode = RunMode.REAL,
    ) -> MaintenanceRun:
        if self.store.active_run_for_repository(repo.id) is not None:
            raise ConcurrentRunError("An active run already exists for this repository")
        now = utc_now()
        run = MaintenanceRun(
            id=str(uuid.uuid4()),
            repository_id=repo.id,
            mode=mode,
            requested_by=requested_by,
            base_branch=repo.default_branch,
            created_at=now,
            updated_at=now,
        )
        try:
            self.store.create_run(run)
        except IntegrityError as exc:
            raise ConcurrentRunError("An active run already exists for this repository") from exc
        self.audit.record(
            run.id,
            "run.created",
            actor_type=actor_type,
            actor_id=requested_by,
            details={"goal": goal, "mode": mode.value},
        )
        return run

    def execute_run(self, run_id: str, *, goal: str = "auto") -> MaintenanceRun:
        run = self._require_run(run_id)
        try:
            self._graph.execute(run.id, run.repository_id, goal, mode=run.mode)
        except NoCandidateError as exc:
            self.stage_abandon(run.id, exc.message)
        except GuardrailViolationError as exc:
            self.stage_abandon(run.id, exc.message)
        except ScmAgentError as exc:
            self.stage_fail(run.id, exc.code, exc.message)
        except Exception as exc:  # pragma: no cover - defensive boundary
            self.stage_fail(run.id, "internal_error", str(exc))
        finally:
            self.sandbox.cleanup()
        return self.store.get_run(run.id) or run

    def start(
        self,
        repo: RepositoryConnection,
        *,
        requested_by: str = "cli",
        goal: str = "auto",
        mode: RunMode = RunMode.REAL,
    ) -> MaintenanceRun:
        if not self._semaphore.acquire(blocking=False):
            raise ConcurrentRunError("The maximum number of concurrent runs is in use")
        try:
            run = self.create_run(repo, requested_by=requested_by, goal=goal, mode=mode)
            return self.execute_run(run.id, goal=goal)
        finally:
            self._semaphore.release()

    def status(self, run_id: str) -> MaintenanceRun:
        return self._require_run(run_id)

    def list_runs(
        self, *, repository_id: str | None = None, status: str | None = None, limit: int = 20
    ) -> list[MaintenanceRun]:
        return self.store.list_runs(repository_id=repository_id, status=status, limit=limit)

    def report(self, run_id: str) -> dict[str, Any]:
        self._require_run(run_id)
        return self.report_service.build(run_id)

    def cancel(self, run_id: str) -> MaintenanceRun:
        run = self._require_run(run_id)
        if run.status in TERMINAL_RUN_STATUSES:
            return run
        self.stage_abandon(run_id, "Cancelled by human request")
        return self.store.get_run(run_id) or run

    def sync(self, run_id: str | None = None) -> list[MaintenanceRun]:
        runs = (
            [self._require_run(run_id)]
            if run_id
            else [
                run
                for run in self.store.list_runs(limit=100)
                if run.status is RunStatus.AWAITING_HUMAN
            ]
        )
        return [self.decision_sync.sync(run) for run in runs]

    # ------------------------------------------------------------------
    # Graph stages
    # ------------------------------------------------------------------
    def _host_for(self, run: MaintenanceRun) -> Any:
        if run.mode is RunMode.DRY_RUN:
            return RemoteWriteGuard(self.host)
        return self.host

    def stage_validate_access(self, run_id: str, repo_id: str) -> None:
        run = self._require_run(run_id)
        repo = self._require_repo(repo_id)
        host = self._host_for(run)
        info = host.verify_access(repo.owner, repo.name)
        if info.can_push:
            raise PolicyError(
                "The bot has write access to the upstream repository; refusing to run"
            )
        if run.mode is RunMode.REAL:
            host.ensure_fork(repo.owner, repo.name)
            host.sync_fork(repo.owner, repo.name)
        self._progress("Analyzing repository")
        self._transition(run_id, "run.started")
        self.store.update_run(run_id, started_at=utc_now())
        self.audit.record(
            run_id,
            "access.verified",
            details={
                "mode": run.mode.value,
                "fork_created": run.mode is RunMode.REAL,
                "fork_synced": run.mode is RunMode.REAL,
            },
        )
        if run.mode is RunMode.DRY_RUN:
            self.audit.record(run_id, "dry_run.started")
        self.audit.record(run_id, "run.started")

    def stage_prepare_workspace(self, run_id: str, repo_id: str) -> str:
        run = self._require_run(run_id)
        repo = self._require_repo(repo_id)
        self._progress("Preparing workspace")
        branch_name = f"agent/{run.id[:8]}-maintenance"
        workspace = self.workspace_manager.create(
            run.id, branch_name, read_only=run.mode is RunMode.DRY_RUN
        )
        workspace.clone(self.repositories.clone_url(repo), token=self.settings.github_token)
        if run.mode is RunMode.REAL:
            workspace.create_branch()
            workspace.set_remote("fork", self.repositories.fork_url(repo))
        self._workspaces[run.id] = workspace
        self.store.update_run(run.id, base_sha=workspace.base_sha, branch_name=branch_name)
        self.audit.record(
            run.id,
            "workspace.prepared",
            details={
                "branch_name": branch_name,
                "branch_created": run.mode is RunMode.REAL,
                "remote_added": run.mode is RunMode.REAL,
            },
        )
        return branch_name

    def stage_analyze_and_baseline(self, run_id: str, repo_id: str, goal: str) -> str | None:
        run = self._require_run(run_id)
        repo = self._require_repo(repo_id)
        workspace = self._require_workspace(run_id)
        specs = self.check_discovery.discover(workspace.repo, repo.check_commands)
        self._progress("Running baseline checks")
        prepare_results = self._install_dependencies(workspace)
        if any(not result.ok for result in prepare_results):
            details = "\n".join(
                f"{result.command}: {result.stderr or result.stdout}"
                for result in prepare_results
                if not result.ok
            )
            raise CheckValidationError(
                "Dependency installation failed", details={"output": details[-4000:]}
            )
        baseline = self.sandbox.verify(workspace.repo, specs)
        self._store_validation(run, ValidationPhase.BASELINE, 0, baseline)
        baseline_ok = all(result.result.ok for result in baseline)
        self.audit.record(run_id, "baseline.passed" if baseline_ok else "baseline.failed")

        candidates: list[CandidateChange] = []
        if baseline_ok and goal != "bug":
            candidates.extend(self.dependency_analyzer.find_candidates(run_id, workspace.repo))
        if not baseline_ok and goal != "deps":
            candidates.extend(self.bug_analyzer.find_candidates(run_id, baseline, workspace.repo))
        if not candidates:
            self.audit.record(run_id, "no_candidate")
            return None
        for candidate in candidates:
            self.store.add_candidate(candidate)
        selection = self.candidate_service.select(candidates)
        if selection.selected is None:
            self.audit.record(run_id, "no_candidate")
            return None
        self.store.select_candidate(run_id, selection.selected.id, selection.rejections)
        self._transition(run_id, "candidate.selected")
        self.store.update_run(run_id, selected_candidate_id=selection.selected.id)
        self.audit.record(
            run_id,
            "candidate.selected",
            details={"candidate_id": selection.selected.id, "kind": selection.selected.kind.value},
        )
        if selection.selected.evidence.get("strategy") == "lockfile":
            evidence = selection.selected.evidence
            self.audit.record(
                run_id,
                "dependency.detected",
                details={
                    "manager": evidence.get("manager"),
                    "manifest": evidence.get("manifest"),
                    "lockfile": evidence.get("lockfile"),
                    "format_version": evidence.get("format_version"),
                    "tool_version": evidence.get("tool_version"),
                },
            )
            self.audit.record(run_id, "dependency.checked", details={"consistent": True})
            self.audit.record(
                run_id,
                "dependency.selected",
                details={
                    "package": evidence.get("package"),
                    "current": evidence.get("current"),
                    "target": evidence.get("latest"),
                    "direct": evidence.get("direct"),
                    "security": evidence.get("security"),
                },
            )
        return selection.selected.id

    def stage_apply_change(self, run_id: str) -> None:
        run = self._require_run(run_id)
        candidate = self._require_candidate(run)
        workspace = self._require_workspace(run_id)
        self._progress("Change prepared")
        if candidate.kind is CandidateKind.DEPENDENCY_UPGRADE:
            if candidate.evidence.get("strategy") == "lockfile":
                self._apply_lockfile_change(run, candidate, workspace)
            else:
                self._apply_dependency_change(candidate, workspace)
        else:
            patch = self.model.propose_patch(
                candidate_kind=candidate.kind.value,
                target=candidate.target,
                summary=candidate.summary,
                failure_context=str(candidate.evidence.get("output_tail", "")),
                files_context=self._files_context(workspace),
            )
            workspace.write_files(patch.files)
        changed_files = workspace.changed_files()
        if not changed_files:
            raise CheckValidationError("The proposed change did not modify any files")
        files_changed, lines_added, lines_removed = workspace.diff_stats()
        change_set = ProposedChangeSet(
            id=str(uuid.uuid4()),
            run_id=run_id,
            branch_name=workspace.branch_name,
            base_sha=workspace.base_sha or workspace.current_sha(),
            head_sha=workspace.current_sha(),
            files_changed=files_changed,
            lines_added=lines_added,
            lines_removed=lines_removed,
            diff_summary=workspace.diff_text()[:20_000],
            created_at=utc_now(),
        )
        if self.store.get_change_set(run_id) is None:
            self.store.add_change_set(change_set)
        else:
            self.store.update_change_set(
                run_id,
                branch_name=change_set.branch_name,
                base_sha=change_set.base_sha,
                head_sha=change_set.head_sha,
                files_changed=change_set.files_changed,
                lines_added=change_set.lines_added,
                lines_removed=change_set.lines_removed,
                diff_summary=change_set.diff_summary,
                scope_ok=change_set.scope_ok,
            )
        self.audit.record(
            run_id,
            "change.applied",
            details={
                "files_changed": files_changed,
                "lines_added": lines_added,
                "lines_removed": lines_removed,
            },
        )

    def stage_guardrail_review(self, run_id: str) -> bool:
        run = self._require_run(run_id)
        candidate = self._require_candidate(run)
        change_set = self._require_change_set(run_id)
        workspace = self._require_workspace(run_id)
        self._progress("Reviewing guardrails")
        changed_files = workspace.changed_files()
        result = self.guardrails.evaluate(
            run_id=run_id,
            kind=candidate.kind,
            workspace=workspace.repo,
            changed_files=changed_files,
            lines_added=change_set.lines_added,
            lines_removed=change_set.lines_removed,
        )
        if not result.passed:
            self.audit.record(
                run_id,
                "guardrail.blocked",
                details={"violations": result.violations},
            )
            return False
        self.audit.record(run_id, "guardrail.passed")
        return True

    def stage_post_change_validation(self, run_id: str) -> bool:
        run = self._require_run(run_id)
        candidate = self._require_candidate(run)
        workspace = self._require_workspace(run_id)
        repo = self._require_repo(run.repository_id)
        self._progress("Running checks")
        self._transition(run_id, "validation.started")
        self.audit.record(run_id, "validation.started")
        specs = self.check_discovery.discover(workspace.repo, repo.check_commands)
        attempt = run.attempt
        while True:
            if candidate.kind is CandidateKind.DEPENDENCY_UPGRADE:
                prepare_results = self._install_dependencies(workspace)
                if any(not result.ok for result in prepare_results):
                    results = [
                        CheckResult(
                            spec=CheckSpec(name="install", command=["uv", "pip", "install"]),
                            result=result,
                        )
                        for result in prepare_results
                    ]
                else:
                    results = self.sandbox.verify(workspace.repo, specs)
            else:
                results = self.sandbox.verify(workspace.repo, specs)
            self._store_validation(run, ValidationPhase.POST_CHANGE, attempt, results)
            if all(result.result.ok for result in results):
                if run.mode is RunMode.REAL:
                    self._transition(run_id, "validation.passed")
                self.audit.record(run_id, "validation.passed")
                return True
            if (
                candidate.kind is CandidateKind.BUG_FIX
                and attempt < self.settings.max_repair_attempts
            ):
                attempt += 1
                self.store.update_run(run_id, attempt=attempt)
                self._repair_bug_fix(run, candidate, workspace, results)
                self.audit.record(run_id, "validation.retried", details={"attempt": attempt})
                continue
            break
        self.audit.record(run_id, "validation.failed")
        return False

    def stage_dry_run_report(
        self,
        run_id: str,
        outcome: DryRunOutcome,
        reason: str = "",
    ) -> None:
        run = self._require_run(run_id)
        self._finish_dry_run(run, outcome, reason, status=RunStatus.COMPLETED)

    def _finish_dry_run(
        self,
        run: MaintenanceRun,
        outcome: DryRunOutcome,
        reason: str,
        *,
        status: RunStatus,
        error_code: str | None = None,
    ) -> None:
        repo = self._require_repo(run.repository_id)
        candidates = self.store.list_candidates(run.id)
        candidate = next((item for item in candidates if item.selected), None)
        change_set = self.store.get_change_set(run.id)
        validations = self.store.list_validations(run.id)
        guardrails = self.store.get_guardrail_snapshot(run.id)
        diff_text = change_set.diff_summary if change_set is not None else ""
        report = self.dry_run_service.build_report(
            run=run,
            repo=repo,
            candidate=candidate,
            change_set=change_set,
            validations=validations,
            guardrails=guardrails,
            outcome=outcome,
            reason=reason,
            diff_text=diff_text,
        )
        self.dry_run_store.add_report(report)
        rendered = f"# Dry-Run Analysis: {run.id}\n\n{report.delivery_preview.body}\n"
        report_ref = self.artifacts.write_text(run.id, "dry-run-report.md", redact(rendered))
        self.artifacts.write_text(run.id, "dry-run-diff.txt", redact(diff_text))
        self.audit.record(
            run.id,
            "dry_run.previewed",
            details={
                "outcome": outcome.value,
                "artifact": report_ref,
                "remote_side_effects": False,
            },
        )
        now = utc_now()
        if status is RunStatus.COMPLETED and run.status not in TERMINAL_RUN_STATUSES:
            self._transition(run.id, "dry_run.completed")
        else:
            self.store.update_run(run.id, status=status.value)
        if outcome is DryRunOutcome.ANALYSIS_COMPLETED:
            final_code = None
            final_message = None
        else:
            final_code = error_code or outcome.value
            final_message = reason or None
        self.store.update_run(
            run.id,
            analysis_outcome=outcome.value,
            error_code=final_code,
            error_message=final_message,
            finished_at=now,
        )
        self.audit.record(
            run.id,
            "dry_run.completed" if status is RunStatus.COMPLETED else "run.failed",
            details={
                "outcome": outcome.value,
                "duration_seconds": report.duration_seconds,
                "remote_side_effects": False,
            },
        )
        self._progress("Dry-run report ready")
        self._cleanup_workspace(run.id)

    def stage_create_draft_pr(self, run_id: str) -> None:
        run = self._require_run(run_id)
        if run.mode is RunMode.DRY_RUN:
            raise DryRunViolationError("Dry-run cannot create a Draft PR")
        repo = self._require_repo(run.repository_id)
        candidate = self._require_candidate(run)
        change_set = self._require_change_set(run_id)
        workspace = self._require_workspace(run_id)
        self._progress("Creating Draft PR")
        message = self._commit_message(candidate)
        head_sha = workspace.commit(message)
        workspace.push(self.repositories.fork_url(repo))
        body = self._pr_body(run, repo, candidate, change_set)
        pr_info = self.host.create_draft_pull_request(
            repo.owner,
            repo.name,
            title=message,
            body=body,
            head_ref=workspace.branch_name,
            base_ref=run.base_branch,
        )
        now = utc_now()
        self.store.upsert_pull_request(
            DraftPullRequest(
                id=str(uuid.uuid4()),
                run_id=run_id,
                repository_id=repo.id,
                number=pr_info.number,
                url=pr_info.url,
                head_ref=pr_info.head_ref,
                base_ref=pr_info.base_ref,
                state=pr_info.state,
                is_draft=pr_info.is_draft,
                created_at=now,
                updated_at=now,
            )
        )
        self._transition(run_id, "pr.created")
        self.store.update_run(
            run_id,
            base_sha=workspace.base_sha,
            branch_name=workspace.branch_name,
        )
        self.audit.record(
            run_id,
            "pr.created",
            details={"number": pr_info.number, "url": pr_info.url, "head_sha": head_sha},
        )
        self.audit.record(run_id, "run.awaiting_human")
        self._progress("Awaiting human review")

    def stage_abandon(self, run_id: str, reason: str) -> None:
        run = self.store.get_run(run_id)
        if run is None or run.status in TERMINAL_RUN_STATUSES:
            return
        if run.mode is RunMode.DRY_RUN:
            self._finish_dry_run(
                run,
                DryRunOutcome.INTERRUPTED,
                reason,
                status=RunStatus.ABANDONED,
                error_code="dry_run_interrupted",
            )
            return
        self.store.update_run(
            run_id,
            status=RunStatus.ABANDONED.value,
            error_code="abandoned",
            error_message=reason,
            finished_at=utc_now(),
        )
        self.audit.record(run_id, "run.abandoned", details={"reason": reason})
        self._cleanup_workspace(run_id)

    def stage_fail(self, run_id: str, code: str, message: str) -> None:
        run = self.store.get_run(run_id)
        if run is None or run.status in TERMINAL_RUN_STATUSES:
            return
        if run.mode is RunMode.DRY_RUN:
            outcome = (
                DryRunOutcome.UNSUPPORTED_REPOSITORY
                if code
                in {
                    "unsupported_repository",
                    "unsupported_lockfile_setup",
                    "inconsistent_lockfile",
                }
                else DryRunOutcome.EXECUTION_ERROR
            )
            self._finish_dry_run(
                run,
                outcome,
                message,
                status=RunStatus.FAILED,
                error_code=code,
            )
            return
        self.store.update_run(
            run_id,
            status=RunStatus.FAILED.value,
            error_code=code,
            error_message=message,
            finished_at=utc_now(),
        )
        self.audit.record(run_id, "run.failed", details={"code": code, "message": message})
        self._cleanup_workspace(run_id)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _transition(self, run_id: str, event: str) -> str:
        run = self._require_run(run_id)
        target = self._state_machine.transition(run.status, event, attempt=run.attempt)
        self.store.update_run(run_id, status=target.value)
        return target.value

    def _require_run(self, run_id: str) -> MaintenanceRun:
        run = self.store.get_run(run_id)
        if run is None:
            raise NotFoundError(f"Run {run_id} not found")
        return run

    def _require_repo(self, repo_id: str) -> RepositoryConnection:
        repo = self.store.get_repository(repo_id)
        if repo is None:
            raise NotFoundError(f"Repository {repo_id} not found")
        return repo

    def _require_candidate(self, run: MaintenanceRun) -> CandidateChange:
        if run.selected_candidate_id is None:
            raise NoCandidateError("No candidate selected")
        candidates = self.store.list_candidates(run.id)
        for candidate in candidates:
            if candidate.id == run.selected_candidate_id:
                return candidate
        raise NoCandidateError("Selected candidate was not found")

    def _require_change_set(self, run_id: str) -> ProposedChangeSet:
        change_set = self.store.get_change_set(run_id)
        if change_set is None:
            raise CheckValidationError("No change set exists for this run")
        return change_set

    def _require_workspace(self, run_id: str) -> GitWorkspace:
        workspace = self._workspaces.get(run_id)
        if workspace is None:
            raise NotFoundError(f"Workspace for run {run_id} is not available")
        return workspace

    def _install_dependencies(self, workspace: GitWorkspace) -> list[Any]:
        return self.sandbox.prepare(workspace.repo, install_commands(workspace.repo))

    def _store_validation(
        self,
        run: MaintenanceRun,
        phase: ValidationPhase,
        attempt: int,
        results: list[CheckResult],
    ) -> None:
        checks = [
            {
                "name": result.spec.name,
                "command": result.result.command,
                "exit_code": result.result.exit_code,
                "ok": result.result.ok,
            }
            for result in results
        ]
        log_text = "\n\n".join(
            f"$ {result.result.command}\nexit={result.result.exit_code}\n"
            f"stdout:\n{result.result.stdout}\nstderr:\n{result.result.stderr}"
            for result in results
        )
        log_ref = self.artifacts.write_text(run.id, f"{phase.value}-{attempt}.log", log_text)
        status = (
            ValidationStatus.PASSED
            if all(result.result.ok for result in results)
            else ValidationStatus.FAILED
        )
        self.store.add_validation(
            ValidationResult(
                id=str(uuid.uuid4()),
                run_id=run.id,
                phase=phase,
                attempt=attempt,
                status=status,
                checks=checks,
                started_at=run.started_at or utc_now(),
                finished_at=utc_now(),
                log_ref=log_ref,
            )
        )

    def _apply_lockfile_change(
        self,
        run: MaintenanceRun,
        candidate: CandidateChange,
        workspace: GitWorkspace,
    ) -> None:
        result = self.dependency_service.apply(candidate, workspace.repo)
        self._lockfile_results[run.id] = result
        snapshot = self.dependency_store.get_snapshot(run.id)
        if snapshot is None:
            snapshot = self.dependency_service.build_snapshot(run.id, candidate.id, result)
            self.dependency_store.add_snapshot(snapshot)
        else:
            updated = self.dependency_store.update_snapshot(
                run.id,
                after_graph=result.after_graph.model_dump(mode="json"),
                package_count=result.after_graph.package_count,
            )
            snapshot = updated or snapshot
        if not self.dependency_store.list_changes(snapshot.id):
            self.dependency_store.add_changes(
                self.dependency_service.build_changes(snapshot.id, candidate, result)
            )
        self.audit.record(
            run.id,
            "dependency.applied",
            details={
                "manager": result.detection.manager.value,
                "tool_version": result.detection.tool_version,
                "format_version": result.detection.format_version,
                "constraint_change": result.constraint_change,
            },
        )
        diff_lines = [
            f"{change.churn_class.value}: {change.package} "
            f"{change.old_version or 'new'} -> {change.new_version or 'removed'}"
            for change in result.diff.changes
        ]
        self.artifacts.write_text(
            run.id,
            "dependency-diff.txt",
            "\n".join(
                [
                    f"manager={result.detection.manager.value}",
                    f"tool={result.detection.tool_version}",
                    f"format={result.detection.format_version}",
                    f"constraint_change={result.constraint_change}",
                    *diff_lines,
                    "",
                ]
            ),
        )
        self.audit.record(
            run.id,
            "dependency.diffed",
            details={
                "packages": [
                    {
                        "package": change.package,
                        "old": change.old_version,
                        "new": change.new_version,
                        "churn": change.churn_class.value,
                    }
                    for change in result.diff.changes
                ]
            },
        )
        self.audit.record(run.id, "dependency.verified", details={"snapshot_id": snapshot.id})

    def _apply_dependency_change(self, candidate: CandidateChange, workspace: GitWorkspace) -> None:
        evidence = candidate.evidence
        package = str(evidence.get("package", ""))
        current = str(evidence.get("current", ""))
        latest = str(evidence.get("latest", ""))
        source = str(evidence.get("source", ""))
        if not package or not current or not latest or not source:
            raise CheckValidationError("Dependency candidate is missing upgrade details")
        path = workspace.repo / source
        after = path.read_text(encoding="utf-8")
        pattern = re.compile(rf"({re.escape(package)}(?:\[[^\]]+\])?\s*==\s*){re.escape(current)}")
        updated = pattern.sub(rf"\g<1>{latest}", after)
        if updated == after:
            raise CheckValidationError(
                f"Could not update {package} from {current} to {latest} in {source}"
            )
        workspace.write_files({source: updated})

    def _repair_bug_fix(
        self,
        run: MaintenanceRun,
        candidate: CandidateChange,
        workspace: GitWorkspace,
        results: list[CheckResult],
    ) -> None:
        failure = "\n".join(
            (result.result.stderr or result.result.stdout)[-4000:]
            for result in results
            if not result.result.ok
        )
        patch = self.model.propose_patch(
            candidate_kind=candidate.kind.value,
            target=candidate.target,
            summary=candidate.summary,
            failure_context=failure,
            files_context=self._files_context(workspace),
        )
        workspace.write_files(patch.files)
        files_changed, lines_added, lines_removed = workspace.diff_stats()
        self.store.update_change_set(
            run.id,
            head_sha=workspace.current_sha(),
            files_changed=files_changed,
            lines_added=lines_added,
            lines_removed=lines_removed,
            diff_summary=workspace.diff_text()[:20_000],
        )

    @staticmethod
    def _files_context(workspace: GitWorkspace) -> str:
        chunks: list[str] = []
        for path in sorted(workspace.repo.rglob("*.py")):
            relative = path.relative_to(workspace.repo)
            if any(
                part in {".sandbox-venv", ".venv", "__pycache__", ".git"} for part in relative.parts
            ):
                continue
            if is_protected(str(relative), (".github/", "secrets/")):
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            chunks.append(f"### {relative}\n{text[:4000]}")
            if len(chunks) >= 20:
                break
        return "\n\n".join(chunks)

    def _commit_message(self, candidate: CandidateChange) -> str:
        if candidate.kind is CandidateKind.DEPENDENCY_UPGRADE:
            package = str(candidate.evidence.get("package", "dependency"))
            latest = str(candidate.evidence.get("latest", ""))
            message = f"fix(deps): bump {package} to {latest}"
        else:
            message = f"fix: address failing check {candidate.target}"
        return message[:72]

    def _pr_body(
        self,
        run: MaintenanceRun,
        repo: RepositoryConnection,
        candidate: CandidateChange,
        change_set: ProposedChangeSet,
    ) -> str:
        return self.dry_run_service.render_body(
            run=run,
            repo=repo,
            candidate=candidate,
            change_set=change_set,
            validations=self.store.list_validations(run.id),
            guardrails=self.store.get_guardrail_snapshot(run.id),
            mode=run.mode,
        )

    def _cleanup_workspace(self, run_id: str) -> None:
        workspace = self._workspaces.pop(run_id, None)
        if workspace is not None:
            workspace.cleanup()
        self.sandbox.cleanup()
