from __future__ import annotations

import uuid
from pathlib import Path

from typer.testing import CliRunner

from scm_agent.adapters.github.fake import FakeRepositoryHost
from scm_agent.adapters.persistence.db import (
    create_db_engine,
    create_session_factory,
    init_db,
)
from scm_agent.adapters.persistence.repositories import SqliteStore
from scm_agent.cli.app import app
from scm_agent.cli.context import AppContext
from scm_agent.config import Settings
from scm_agent.domain.enums import PullRequestState, RunStatus
from scm_agent.domain.models import (
    DraftPullRequest,
    MaintenanceRun,
    RepositoryConnection,
    utc_now,
)


class FakeRunService:
    def __init__(self, run: MaintenanceRun) -> None:
        self.run = run

    def start(
        self,
        repo: RepositoryConnection,
        *,
        requested_by: str = "cli",
        goal: str = "auto",
        mode: object | None = None,
    ) -> MaintenanceRun:
        return self.run

    def sync(self, run_id: str | None = None) -> list[MaintenanceRun]:
        return [self.run]


def _context(tmp_path: Path) -> tuple[AppContext, SqliteStore, MaintenanceRun]:
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        artifact_dir=tmp_path / "artifacts",
        github_token="test-token",
        github_bot_login="bot",
    )
    engine = create_db_engine(settings.database_url)
    init_db(engine)
    factory = create_session_factory(engine)
    store = SqliteStore(factory)
    now = utc_now()
    repo = RepositoryConnection(
        id=str(uuid.uuid4()),
        owner="upstream",
        name="repo",
        default_branch="main",
        bot_fork_owner="bot",
        created_at=now,
        updated_at=now,
    )
    store.add_repository(repo)
    run = MaintenanceRun(
        id=str(uuid.uuid4()),
        repository_id=repo.id,
        requested_by="tester",
        base_branch="main",
        status=RunStatus.AWAITING_HUMAN,
        created_at=now,
        updated_at=now,
        branch_name="agent/run-test",
    )
    store.create_run(run)
    store.upsert_pull_request(
        DraftPullRequest(
            id=str(uuid.uuid4()),
            run_id=run.id,
            repository_id=repo.id,
            number=9,
            url="https://example.test/pull/9",
            head_ref="bot:agent/run-test",
            base_ref="main",
            state=PullRequestState.DRAFT,
            is_draft=True,
            created_at=now,
            updated_at=now,
        )
    )
    ctx = AppContext(
        settings=settings,
        engine=engine,
        session_factory=factory,
        store=store,
        json_output=True,
    )
    ctx._host = FakeRepositoryHost(repositories={"upstream/repo"})  # type: ignore[attr-defined]
    ctx._run_service = FakeRunService(run)  # type: ignore[attr-defined]
    return ctx, store, run


def _invoke(monkeypatch, ctx: AppContext, args: list[str]) -> object:
    monkeypatch.setattr(AppContext, "build", staticmethod(lambda **kwargs: ctx))
    return CliRunner().invoke(app, args)


def test_cli_run_start_contract(monkeypatch, tmp_path: Path) -> None:
    ctx, _store, run = _context(tmp_path)
    result = _invoke(monkeypatch, ctx, ["--json", "run", "start", "--repo", "upstream/repo"])
    assert result.exit_code == 0
    assert run.id in result.output
    assert "https://example.test/pull/9" in result.output


def test_cli_sync_contract(monkeypatch, tmp_path: Path) -> None:
    ctx, _store, run = _context(tmp_path)
    result = _invoke(monkeypatch, ctx, ["--json", "sync", "--run", run.id])
    assert result.exit_code == 0
    assert run.id in result.output


def test_cli_run_start_dry_run_contract(monkeypatch, tmp_path: Path) -> None:
    from scm_agent.domain.enums import DryRunOutcome, RunMode

    ctx, _store, run = _context(tmp_path)
    dry_run = run.model_copy(
        update={
            "mode": RunMode.DRY_RUN,
            "status": RunStatus.COMPLETED,
            "analysis_outcome": DryRunOutcome.ANALYSIS_COMPLETED,
        }
    )
    ctx._run_service = FakeRunService(dry_run)  # type: ignore[attr-defined]
    result = _invoke(
        monkeypatch,
        ctx,
        ["--json", "run", "start", "--repo", "upstream/repo", "--dry-run"],
    )
    assert result.exit_code == 0
    assert "dry_run" in result.output
    assert "analysis_completed" in result.output
