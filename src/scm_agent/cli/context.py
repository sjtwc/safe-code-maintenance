from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from scm_agent.adapters.artifacts.local_store import LocalArtifactStore
from scm_agent.adapters.github.client import GitHubRepositoryHost
from scm_agent.adapters.model.client import OpenAIModelClient
from scm_agent.adapters.persistence.db import (
    create_db_engine,
    create_session_factory,
    init_db,
)
from scm_agent.adapters.persistence.dependency_store import DependencyStore
from scm_agent.adapters.persistence.diagnostic_store import DiagnosticStore
from scm_agent.adapters.persistence.dry_run_store import DryRunStore
from scm_agent.adapters.persistence.repositories import SqliteStore
from scm_agent.adapters.persistence.scheduling_store import SchedulingStore
from scm_agent.adapters.sandbox.docker_runner import DockerSandboxRunner
from scm_agent.adapters.sandbox.workspace import WorkspaceManager
from scm_agent.config import Settings, get_settings
from scm_agent.domain.errors import ConfigError, NotFoundError
from scm_agent.domain.ports import ModelClient, RepositoryHost, SandboxRunner
from scm_agent.services.audit_service import AuditService
from scm_agent.services.automation_audit_service import AutomationAuditService
from scm_agent.services.batch_executor import BatchExecutor
from scm_agent.services.batch_service import BatchService
from scm_agent.services.dependency_service import DependencyService
from scm_agent.services.diagnostic_service import DiagnosticService
from scm_agent.services.group_service import GroupService
from scm_agent.services.guardrail_service import GuardrailService
from scm_agent.services.recovery_service import RecoveryService
from scm_agent.services.report_service import ReportService
from scm_agent.services.repository_service import RepositoryService
from scm_agent.services.run_service import RunService
from scm_agent.services.schedule_service import ScheduleService
from scm_agent.services.scheduler_lease import SchedulerLeaseService
from scm_agent.services.scheduler_service import SchedulerService


class LazyBatchExecutor:
    """Construct the real executor only when execution is requested."""

    def __init__(self, factory: Any) -> None:
        self._factory = factory

    def run_batch(self, batch_id: str) -> Any:
        return self._factory().run_batch(batch_id)


@dataclass
class AppContext:
    settings: Settings
    engine: Engine
    session_factory: sessionmaker[Session]
    store: SqliteStore
    json_output: bool = False
    no_color: bool = False
    verbose: bool = False
    debug: bool = False
    _host: RepositoryHost | None = field(default=None, init=False)
    _model: ModelClient | None = field(default=None, init=False)
    _sandbox: SandboxRunner | None = field(default=None, init=False)
    _run_service: RunService | None = field(default=None, init=False)
    _scheduling_store: SchedulingStore | None = field(default=None, init=False)
    _automation_audit: AutomationAuditService | None = field(default=None, init=False)
    _group_service: GroupService | None = field(default=None, init=False)
    _schedule_service: ScheduleService | None = field(default=None, init=False)
    _batch_service: BatchService | None = field(default=None, init=False)
    _batch_executor: BatchExecutor | None = field(default=None, init=False)
    _scheduler_service: SchedulerService | None = field(default=None, init=False)
    _dependency_store: DependencyStore | None = field(default=None, init=False)
    _dry_run_store: DryRunStore | None = field(default=None, init=False)
    _diagnostic_store: DiagnosticStore | None = field(default=None, init=False)
    _diagnostic_service: DiagnosticService | None = field(default=None, init=False)

    @classmethod
    def build(cls, **flags: Any) -> AppContext:
        settings = get_settings()
        engine = create_db_engine(settings.database_url)
        init_db(engine)
        factory = create_session_factory(engine)
        return cls(
            settings=settings,
            engine=engine,
            session_factory=factory,
            store=SqliteStore(factory),
            **flags,
        )

    @property
    def workspace_root(self) -> Path:
        return self.settings.artifact_dir.parent / "workspaces"

    @property
    def host(self) -> RepositoryHost:
        if self._host is None:
            try:
                self.settings.require_github()
            except ValueError as exc:
                raise ConfigError(str(exc)) from exc
            self._host = GitHubRepositoryHost(
                token=self.settings.github_token or "",
                bot_login=self.settings.github_bot_login or "",
                api_url=self.settings.github_api_url,
            )
        return self._host

    @property
    def model(self) -> ModelClient:
        if self._model is None:
            try:
                self.settings.require_llm()
            except ValueError as exc:
                raise ConfigError(str(exc)) from exc
            self._model = OpenAIModelClient(
                model=self.settings.llm_model or "",
                api_key=self.settings.llm_api_key or "",
                base_url=self.settings.llm_base_url,
            )
        return self._model

    @property
    def sandbox(self) -> SandboxRunner:
        if self._sandbox is None:
            self._sandbox = DockerSandboxRunner(
                image=self.settings.sandbox_image,
                cpus=self.settings.sandbox_cpus,
                memory_mb=self.settings.sandbox_memory_mb,
                pids=self.settings.sandbox_pids,
                timeout=self.settings.sandbox_timeout_seconds,
            )
        return self._sandbox

    @property
    def audit(self) -> AuditService:
        return AuditService(self.store)

    @property
    def dependency_store(self) -> DependencyStore:
        if self._dependency_store is None:
            self._dependency_store = DependencyStore(self.session_factory)
        return self._dependency_store

    @property
    def dry_run_store(self) -> DryRunStore:
        if self._dry_run_store is None:
            self._dry_run_store = DryRunStore(self.session_factory)
        return self._dry_run_store

    @property
    def diagnostic_store(self) -> DiagnosticStore:
        if self._diagnostic_store is None:
            self._diagnostic_store = DiagnosticStore(self.session_factory)
        return self._diagnostic_store

    @property
    def diagnostic_service(self) -> DiagnosticService:
        if self._diagnostic_service is None:
            self._diagnostic_service = DiagnosticService(
                settings=self.settings,
                store=self.store,
                scheduling=self.scheduling_store,
                host=self.host,
                dependency_service=DependencyService(
                    max_lockfile_size_mb=self.settings.max_lockfile_size_mb,
                    tool_timeout=self.settings.dependency_tool_timeout_seconds,
                    max_lockfile_packages=self.settings.max_lockfile_packages,
                ),
                diagnostic_store=self.diagnostic_store,
                workspace_manager=WorkspaceManager(self.workspace_root),
            )
        return self._diagnostic_service

    @property
    def guardrails(self) -> GuardrailService:
        return GuardrailService(self.store, self.settings, dependency_store=self.dependency_store)

    @property
    def artifacts(self) -> LocalArtifactStore:
        return LocalArtifactStore(self.settings.artifact_dir, self.store)

    @property
    def repository_service(self) -> RepositoryService:
        return RepositoryService(self.store, self.host, self.settings)

    @property
    def run_service(self) -> RunService:
        if self._run_service is None:
            self._run_service = RunService(
                settings=self.settings,
                store=self.store,
                host=self.host,
                sandbox=self.sandbox,
                model=self.model,
                artifacts=self.artifacts,
                workspace_manager=WorkspaceManager(self.workspace_root),
                audit=self.audit,
                guardrails=self.guardrails,
                dependency_store=self.dependency_store,
                dry_run_store=self.dry_run_store,
                progress=(
                    None if self.json_output else lambda message: print(message, file=sys.stderr)
                ),
            )
        return self._run_service

    @property
    def scheduling_store(self) -> SchedulingStore:
        if self._scheduling_store is None:
            self._scheduling_store = SchedulingStore(self.session_factory)
        return self._scheduling_store

    @property
    def automation_audit(self) -> AutomationAuditService:
        if self._automation_audit is None:
            self._automation_audit = AutomationAuditService(self.scheduling_store)
        return self._automation_audit

    @property
    def group_service(self) -> GroupService:
        if self._group_service is None:
            self._group_service = GroupService(self.scheduling_store, self.automation_audit)
        return self._group_service

    @property
    def schedule_service(self) -> ScheduleService:
        if self._schedule_service is None:
            self._schedule_service = ScheduleService(self.scheduling_store, self.automation_audit)
        return self._schedule_service

    @property
    def batch_service(self) -> BatchService:
        if self._batch_service is None:
            self._batch_service = BatchService(self.scheduling_store, self.automation_audit)
        return self._batch_service

    @property
    def batch_executor(self) -> BatchExecutor:
        if self._batch_executor is None:
            self._batch_executor = BatchExecutor(
                store=self.scheduling_store,
                batch_service=self.batch_service,
                run_service=self.run_service,
                settings=self.settings,
                audit=self.automation_audit,
            )
        return self._batch_executor

    @property
    def scheduler_service(self) -> SchedulerService:
        if self._scheduler_service is None:
            self._scheduler_service = SchedulerService(
                store=self.scheduling_store,
                schedules=self.schedule_service,
                batches=self.batch_service,
                executor=LazyBatchExecutor(lambda: self.batch_executor),
                settings=self.settings,
                audit=self.automation_audit,
                lease=SchedulerLeaseService(
                    self.scheduling_store,
                    ttl_seconds=self.settings.scheduler_lease_ttl_seconds,
                ),
            )
        return self._scheduler_service

    @property
    def recovery_service(self) -> RecoveryService:
        return RecoveryService(self.store, self.audit, self.workspace_root)

    @property
    def report_service(self) -> ReportService:
        return ReportService(
            self.store,
            dependency_store=self.dependency_store,
            dry_run_store=self.dry_run_store,
        )

    def cancel_run(self, run_id: str) -> Any:
        from scm_agent.domain.enums import TERMINAL_RUN_STATUSES, RunStatus
        from scm_agent.domain.models import utc_now

        run = self.store.get_run(run_id)
        if run is None:
            raise NotFoundError(f"Run {run_id} not found")
        if run.status in TERMINAL_RUN_STATUSES:
            return run
        updated = self.store.update_run(
            run_id,
            status=RunStatus.ABANDONED.value,
            error_code="abandoned",
            error_message="Cancelled by human request",
            finished_at=utc_now(),
        )
        AuditService(self.store).record(
            run_id, "run.abandoned", details={"reason": "Cancelled by human request"}
        )
        WorkspaceManager(self.workspace_root).cleanup(run_id)
        return updated or run
