from __future__ import annotations

import uuid
from pathlib import Path

import pytest

from scm_agent.adapters.github.fake import FakeRepositoryHost
from scm_agent.adapters.persistence.db import (
    create_db_engine,
    create_session_factory,
    init_db,
)
from scm_agent.adapters.persistence.repositories import SqliteStore
from scm_agent.cli.context import AppContext
from scm_agent.config import Settings
from scm_agent.domain.errors import NotFoundError
from scm_agent.domain.models import MaintenanceRun, RepositoryConnection, utc_now


def _context(tmp_path: Path) -> tuple[AppContext, SqliteStore]:
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        artifact_dir=tmp_path / "artifacts",
        github_token="test-token",
        github_bot_login="bot",
        llm_model="fake",
        llm_api_key="fake",
    )
    engine = create_db_engine(settings.database_url)
    init_db(engine)
    factory = create_session_factory(engine)
    store = SqliteStore(factory)
    ctx = AppContext(
        settings=settings,
        engine=engine,
        session_factory=factory,
        store=store,
        json_output=True,
    )
    ctx._host = FakeRepositoryHost()  # type: ignore[attr-defined]
    return ctx, store


def test_context_lazy_components(tmp_path: Path) -> None:
    ctx, _store = _context(tmp_path)
    assert ctx.workspace_root.name == "workspaces"
    assert ctx.audit is not None
    assert ctx.guardrails is not None
    assert ctx.artifacts is not None
    assert ctx.repository_service is not None
    assert ctx.recovery_service is not None
    assert ctx.report_service is not None
    assert ctx.host is not None
    assert ctx.model is not None
    assert ctx.sandbox is not None
    assert ctx.run_service is not None


def test_cancel_missing_and_terminal(tmp_path: Path) -> None:
    ctx, store = _context(tmp_path)
    with pytest.raises(NotFoundError):
        ctx.cancel_run("missing")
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
        created_at=now,
        updated_at=now,
    )
    store.create_run(run)
    cancelled = ctx.cancel_run(run.id)
    assert cancelled.status.value == "abandoned"
    assert ctx.cancel_run(run.id).status.value == "abandoned"
