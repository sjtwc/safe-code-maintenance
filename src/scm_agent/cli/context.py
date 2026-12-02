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
from scm_agent.adapters.persistence.repositories import SqliteStore
from scm_agent.adapters.sandbox.docker_runner import DockerSandboxRunner
from scm_agent.adapters.sandbox.workspace import WorkspaceManager
from scm_agent.config import Settings, get_settings
from scm_agent.domain.errors import ConfigError, NotFoundError
from scm_agent.domain.ports import ModelClient, RepositoryHost, SandboxRunner
from scm_agent.services.audit_service import AuditService
from scm_agent.services.guardrail_service import GuardrailService
from scm_agent.services.recovery_service import RecoveryService
from scm_agent.services.report_service import ReportService
from scm_agent.services.repository_service import RepositoryService
from scm_agent.services.run_service import RunService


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
    def guardrails(self) -> GuardrailService:
        return GuardrailService(self.store, self.settings)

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
                progress=(
                    None if self.json_output else lambda message: print(message, file=sys.stderr)
                ),
            )
        return self._run_service

    @property
    def recovery_service(self) -> RecoveryService:
        return RecoveryService(self.store, self.audit, self.workspace_root)

    @property
    def report_service(self) -> ReportService:
        return ReportService(self.store)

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
