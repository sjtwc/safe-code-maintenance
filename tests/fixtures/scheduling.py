from __future__ import annotations

import uuid
from pathlib import Path

from scm_agent.adapters.persistence.db import (
    create_db_engine,
    create_session_factory,
    init_db,
)
from scm_agent.adapters.persistence.repositories import SqliteStore
from scm_agent.adapters.persistence.scheduling_store import SchedulingStore
from scm_agent.config import Settings
from scm_agent.domain.enums import ActorType, DryRunOutcome, RunMode, RunStatus
from scm_agent.domain.models import (
    MaintenanceRun,
    RepositoryConnection,
    utc_now,
)
from scm_agent.domain.scheduling import RecurrenceType, ScopeType
from scm_agent.services.automation_audit_service import AutomationAuditService
from scm_agent.services.batch_executor import BatchExecutor
from scm_agent.services.batch_service import BatchService
from scm_agent.services.group_service import GroupService
from scm_agent.services.schedule_service import ScheduleService
from scm_agent.services.scheduler_lease import SchedulerLeaseService
from scm_agent.services.scheduler_service import SchedulerService


class FakeRunService:
    def __init__(
        self,
        outcomes: dict[str, object] | None = None,
        *,
        store: SqliteStore | None = None,
    ) -> None:
        self.outcomes = outcomes or {}
        self.runs: dict[str, MaintenanceRun] = {}
        self.repo_by_run: dict[str, str] = {}
        self.calls: list[tuple[str, str]] = []
        self._store = store

    def create_run(
        self,
        repo: RepositoryConnection,
        *,
        requested_by: str = "cli",
        goal: str = "auto",
        actor_type: ActorType = ActorType.HUMAN,
        mode: RunMode = RunMode.REAL,
    ) -> MaintenanceRun:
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
        self.runs[run.id] = run
        self.repo_by_run[run.id] = repo.id
        self.calls.append(("create_run", repo.id))
        if self._store is not None:
            self._store.create_run(run)
        return run

    def execute_run(self, run_id: str, *, goal: str = "auto") -> MaintenanceRun:
        run = self.runs[run_id]
        repo_id = self.repo_by_run[run_id]
        outcome = self.outcomes.get(repo_id, RunStatus.AWAITING_HUMAN)
        error_code = None
        error_message = None
        if isinstance(outcome, tuple):
            status, error_code, error_message = outcome
        else:
            status = outcome
        updates: dict[str, object] = {
            "status": status,
            "error_code": error_code,
            "error_message": error_message,
        }
        if run.mode is RunMode.DRY_RUN and status is RunStatus.COMPLETED:
            updates["analysis_outcome"] = DryRunOutcome.ANALYSIS_COMPLETED
        updated = run.model_copy(update=updates)
        self.runs[run_id] = updated
        self.calls.append(("execute_run", repo_id))
        if self._store is not None:
            self._store.update_run(
                run_id,
                status=status.value,
                error_code=error_code,
                error_message=error_message,
            )
        return updated


def make_context(
    tmp_path: Path,
    *,
    outcomes: dict[str, object] | None = None,
    settings_overrides: dict[str, object] | None = None,
):
    values: dict[str, object] = {
        "database_url": f"sqlite:///{tmp_path / 'scheduling.db'}",
        "artifact_dir": tmp_path / "artifacts",
        "github_token": "test-token",
        "github_bot_login": "bot",
        "llm_model": "fake",
        "llm_api_key": "fake",
        "max_concurrent_runs": 4,
        "max_repositories_per_batch": 50,
    }
    values.update(settings_overrides or {})
    settings = Settings(_env_file=None, **values)  # type: ignore[arg-type]
    engine = create_db_engine(settings.database_url)
    init_db(engine)
    factory = create_session_factory(engine)
    store = SqliteStore(factory)
    scheduling = SchedulingStore(factory)
    audit = AutomationAuditService(scheduling)
    groups = GroupService(scheduling, audit)
    schedules = ScheduleService(scheduling, audit)
    batches = BatchService(scheduling, audit)
    runs = FakeRunService(outcomes, store=store)
    executor = BatchExecutor(
        store=scheduling,
        batch_service=batches,
        run_service=runs,  # type: ignore[arg-type]
        settings=settings,
        audit=audit,
    )
    scheduler = SchedulerService(
        store=scheduling,
        schedules=schedules,
        batches=batches,
        executor=executor,
        settings=settings,
        audit=audit,
        lease=SchedulerLeaseService(scheduling, ttl_seconds=settings.scheduler_lease_ttl_seconds),
    )
    return {
        "settings": settings,
        "engine": engine,
        "factory": factory,
        "store": store,
        "scheduling": scheduling,
        "audit": audit,
        "groups": groups,
        "schedules": schedules,
        "batches": batches,
        "runs": runs,
        "executor": executor,
        "scheduler": scheduler,
    }


def add_repository(store: SqliteStore, owner: str, name: str) -> RepositoryConnection:
    now = utc_now()
    repo = RepositoryConnection(
        id=str(uuid.uuid4()),
        owner=owner,
        name=name,
        default_branch="main",
        bot_fork_owner="bot",
        created_at=now,
        updated_at=now,
    )
    store.add_repository(repo)
    return repo


def make_due_schedule(
    context: dict[str, object],
    *,
    name: str,
    repository_id: str | None = None,
    group_id: str | None = None,
    recurrence_type: RecurrenceType = RecurrenceType.DAILY,
    time_of_day: str = "09:00",
    timezone: str = "UTC",
    next_run_at: str = "2026-12-03T09:00:00Z",
    mode: RunMode = RunMode.REAL,
):
    schedules = context["schedules"]
    scheduling = context["scheduling"]
    assert isinstance(schedules, ScheduleService)
    assert isinstance(scheduling, SchedulingStore)
    scope_type = ScopeType.REPOSITORY if repository_id else ScopeType.GROUP
    schedule = schedules.create(
        name,
        recurrence_type=recurrence_type,
        scope_type=scope_type,
        repository_id=repository_id,
        group_id=group_id,
        time_of_day=time_of_day if recurrence_type is not RecurrenceType.CUSTOM else None,
        timezone=timezone,
        mode=mode,
    )
    return scheduling.update_schedule(schedule.id, state="enabled", next_run_at=next_run_at)
