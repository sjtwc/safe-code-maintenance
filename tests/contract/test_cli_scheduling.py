from __future__ import annotations

import json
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
from scm_agent.domain.enums import RunStatus
from tests.fixtures.scheduling import FakeRunService, add_repository


def _context(tmp_path: Path) -> tuple[AppContext, SqliteStore, FakeRunService]:
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'cli.db'}",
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
    runs = FakeRunService(store=store)
    ctx = AppContext(
        settings=settings,
        engine=engine,
        session_factory=factory,
        store=store,
        json_output=True,
    )
    ctx._run_service = runs  # type: ignore[attr-defined]
    return ctx, store, runs


def _invoke(monkeypatch, ctx: AppContext, args: list[str]) -> object:
    monkeypatch.setattr(AppContext, "build", staticmethod(lambda **kwargs: ctx))
    return CliRunner().invoke(app, args)


def _json(result: object) -> object:
    return json.loads(result.output)  # type: ignore[attr-defined]


def test_cli_group_and_schedule_lifecycle(monkeypatch, tmp_path: Path) -> None:
    ctx, store, _runs = _context(tmp_path)
    add_repository(store, "acme", "a")
    add_repository(store, "acme", "b")

    result = _invoke(
        monkeypatch,
        ctx,
        ["--json", "group", "create", "nightly", "--repo", "acme/a", "--repo", "acme/b"],
    )
    assert result.exit_code == 0
    group = _json(result)
    assert group["name"] == "nightly"

    result = _invoke(
        monkeypatch,
        ctx,
        [
            "--json",
            "schedule",
            "create",
            "nightly-deps",
            "--group",
            "nightly",
            "--daily",
            "09:00",
            "--timezone",
            "UTC",
        ],
    )
    assert result.exit_code == 0
    schedule = _json(result)
    assert schedule["state"] == "paused"

    result = _invoke(monkeypatch, ctx, ["--json", "schedule", "enable", "nightly-deps"])
    assert result.exit_code == 0
    enabled = _json(result)
    assert enabled["state"] == "enabled"

    result = _invoke(monkeypatch, ctx, ["--json", "schedule", "show", "nightly-deps"])
    assert result.exit_code == 0
    assert _json(result)["name"] == "nightly-deps"

    result = _invoke(monkeypatch, ctx, ["--json", "group", "show", "nightly"])
    assert result.exit_code == 0
    assert _json(result)["name"] == "nightly"

    result = _invoke(monkeypatch, ctx, ["--json", "group", "delete", "nightly"])
    assert result.exit_code == 7

    result = _invoke(monkeypatch, ctx, ["--json", "schedule", "delete", "nightly-deps"])
    assert result.exit_code == 0

    # Soft-deleted schedules still preserve the group reference for history.
    result = _invoke(monkeypatch, ctx, ["--json", "group", "delete", "nightly"])
    assert result.exit_code == 7


def test_cli_tick_run_show_and_cancel(monkeypatch, tmp_path: Path) -> None:
    ctx, store, runs = _context(tmp_path)
    add_repository(store, "acme", "a")
    result = _invoke(
        monkeypatch,
        ctx,
        ["--json", "schedule", "create", "nightly", "--repo", "acme/a", "--daily", "09:00"],
    )
    assert result.exit_code == 0
    schedule = _json(result)
    ctx.scheduling_store.update_schedule(
        schedule["id"], state="enabled", next_run_at="2026-12-03T09:00:00Z"
    )

    result = _invoke(
        monkeypatch, ctx, ["--json", "scheduler", "tick", "--now", "2026-12-03T09:00:00Z"]
    )
    assert result.exit_code == 0
    assert json.loads(result.output)["batches_created"] == 1

    result = _invoke(monkeypatch, ctx, ["--json", "batch", "list"])
    assert result.exit_code == 0
    batch = json.loads(result.output)[0]

    result = _invoke(monkeypatch, ctx, ["--json", "batch", "run", batch["id"]])
    assert result.exit_code == 0
    assert json.loads(result.output)["status"] == "completed"

    result = _invoke(monkeypatch, ctx, ["--json", "batch", "show", batch["id"]])
    assert result.exit_code == 0
    assert json.loads(result.output)["counts"]["awaiting_human"] == 1
    assert runs.calls

    result = _invoke(monkeypatch, ctx, ["--json", "schedule", "run-now", "nightly"])
    assert result.exit_code == 0
    # The repository still has an awaiting-human run, so the manual batch is skipped.
    manual = json.loads(result.output)
    assert manual["status"] == "skipped"
    manual_items = ctx.batch_service.items(manual["batch_id"])
    assert manual_items[0].reason_code == "active_run"

    result = _invoke(monkeypatch, ctx, ["--json", "schedule", "pause", "nightly"])
    assert result.exit_code == 0
    assert json.loads(result.output)["state"] == "paused"


def test_cli_batch_run_failure_exit_code(monkeypatch, tmp_path: Path) -> None:
    ctx, store, runs = _context(tmp_path)
    repo = add_repository(store, "acme", "a")
    runs.outcomes[repo.id] = (RunStatus.FAILED, "validation_failed", "fail")
    _invoke(
        monkeypatch,
        ctx,
        ["--json", "schedule", "create", "nightly", "--repo", "acme/a", "--daily", "09:00"],
    )
    schedule = ctx.schedule_service.get("nightly")
    ctx.scheduling_store.update_schedule(
        schedule.id, state="enabled", next_run_at="2026-12-03T09:00:00Z"
    )
    _invoke(monkeypatch, ctx, ["--json", "scheduler", "tick", "--now", "2026-12-03T09:00:00Z"])
    batch = ctx.batch_service.list_batches()[0]
    result = _invoke(monkeypatch, ctx, ["--json", "batch", "run", batch.id])
    assert result.exit_code == 6
    assert json.loads(result.output)["status"] == "failed"


def test_cli_batch_cancel(monkeypatch, tmp_path: Path) -> None:
    ctx, store, _runs = _context(tmp_path)
    add_repository(store, "acme", "a")
    _invoke(
        monkeypatch,
        ctx,
        ["--json", "schedule", "create", "nightly", "--repo", "acme/a", "--daily", "09:00"],
    )
    schedule = ctx.schedule_service.get("nightly")
    ctx.scheduling_store.update_schedule(
        schedule.id, state="enabled", next_run_at="2026-12-03T09:00:00Z"
    )
    _invoke(monkeypatch, ctx, ["--json", "scheduler", "tick", "--now", "2026-12-03T09:00:00Z"])
    batch = ctx.batch_service.list_batches()[0]
    result = _invoke(monkeypatch, ctx, ["--json", "batch", "cancel", batch.id])
    assert result.exit_code == 0
    assert json.loads(result.output)["status"] == "cancelled"
