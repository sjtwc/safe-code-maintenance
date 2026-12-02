from __future__ import annotations

import uuid
from pathlib import Path

from typer.testing import CliRunner

from scm_agent.adapters.persistence.db import (
    create_db_engine,
    create_session_factory,
    init_db,
)
from scm_agent.adapters.persistence.repositories import SqliteStore
from scm_agent.cli.app import app
from scm_agent.cli.context import AppContext
from scm_agent.config import Settings
from scm_agent.domain.enums import PullRequestState
from scm_agent.domain.models import (
    DraftPullRequest,
    MaintenanceRun,
    RepositoryConnection,
    utc_now,
)


def _context(tmp_path: Path) -> tuple[AppContext, SqliteStore, MaintenanceRun]:
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        artifact_dir=tmp_path / "artifacts",
        retention_days=90,
    )
    engine = create_db_engine(settings.database_url)
    init_db(engine)
    factory = create_session_factory(engine)
    store = SqliteStore(factory)
    now = utc_now()
    repo = RepositoryConnection(
        id=str(uuid.uuid4()),
        owner="acme",
        name="demo",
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
        status="awaiting_human",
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
            number=1,
            url="https://example.test/pull/1",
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
    return ctx, store, run


def _invoke(monkeypatch, ctx: AppContext, args: list[str]) -> object:
    monkeypatch.setattr(AppContext, "build", staticmethod(lambda **kwargs: ctx))
    return CliRunner().invoke(app, args)


def test_cli_read_commands(monkeypatch, tmp_path: Path) -> None:
    ctx, _store, run = _context(tmp_path)
    result = _invoke(monkeypatch, ctx, ["--json", "repo", "list"])
    assert result.exit_code == 0
    assert "acme/demo" in result.output

    result = _invoke(monkeypatch, ctx, ["--json", "run", "status", run.id])
    assert result.exit_code == 0
    assert run.id in result.output

    result = _invoke(monkeypatch, ctx, ["--json", "run", "list"])
    assert result.exit_code == 0
    assert run.id in result.output

    result = _invoke(monkeypatch, ctx, ["--json", "run", "report", run.id, "--format", "json"])
    assert result.exit_code == 0
    assert "https://example.test/pull/1" in result.output

    result = _invoke(monkeypatch, ctx, ["--json", "admin", "purge", "--dry-run"])
    assert result.exit_code == 0
    assert "dry_run" in result.output

    result = _invoke(monkeypatch, ctx, ["--json", "admin", "recover"])
    assert result.exit_code == 0
    assert "recovered" in result.output


def test_cli_cancel_and_remove(monkeypatch, tmp_path: Path) -> None:
    ctx, store, run = _context(tmp_path)
    result = _invoke(monkeypatch, ctx, ["--json", "run", "cancel", run.id])
    assert result.exit_code == 0
    assert "abandoned" in result.output

    result = _invoke(monkeypatch, ctx, ["repo", "remove", "acme/demo"])
    assert result.exit_code == 7
    assert store.find_repository("acme", "demo") is not None
