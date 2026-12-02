from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import typer

from scm_agent.adapters.persistence.db import init_db
from scm_agent.cli.context import AppContext
from scm_agent.cli.output import emit


def _ctx(ctx: typer.Context) -> AppContext:
    if not isinstance(ctx.obj, AppContext):
        raise typer.BadParameter("Application context is not initialized")
    return ctx.obj


admin_app = typer.Typer(help="Administrative commands.")


@admin_app.command("config-validate")
def config_validate(ctx: typer.Context) -> None:
    app = _ctx(ctx)
    checks: dict[str, str] = {}
    checks["github_token"] = "set" if app.settings.github_token else "missing"
    checks["github_bot_login"] = "set" if app.settings.github_bot_login else "missing"
    checks["llm_model"] = "set" if app.settings.llm_model else "missing"
    checks["llm_api_key"] = (  # pragma: allowlist secret
        "set" if app.settings.llm_api_key else "missing"
    )
    try:
        app.store.list_runs(limit=1)
        checks["database"] = "ok"
    except Exception as exc:  # pragma: no cover - defensive
        checks["database"] = f"error: {exc}"
    try:
        sandbox = app.sandbox
        check_available = getattr(sandbox, "check_available", None)
        if check_available is not None:
            check_available()
        checks["docker_sandbox"] = "ok"
    except Exception as exc:
        checks["docker_sandbox"] = f"error: {exc}"
    payload = {"ok": all(v == "ok" or v == "set" for v in checks.values()), "checks": checks}
    emit(payload, as_json=app.json_output)
    if not payload["ok"]:
        raise typer.Exit(2)


@admin_app.command("db-upgrade")
def db_upgrade(ctx: typer.Context) -> None:
    app = _ctx(ctx)
    try:
        from alembic import command
        from alembic.config import Config

        config = Config(str(Path.cwd() / "alembic.ini"))
        command.upgrade(config, "head")
    except Exception:
        init_db(app.engine)
    typer.echo("Database schema is up to date.")


@admin_app.command("recover")
def recover(
    ctx: typer.Context,
    stale_minutes: int = typer.Option(30, "--stale-minutes"),
) -> None:
    app = _ctx(ctx)
    run_ids = app.recovery_service.recover(stale_minutes=stale_minutes)
    emit({"recovered": run_ids, "count": len(run_ids)}, as_json=app.json_output)


@admin_app.command("purge")
def purge(
    ctx: typer.Context,
    dry_run: bool = typer.Option(False, "--dry-run"),
) -> None:
    app = _ctx(ctx)
    cutoff = (
        (datetime.now(UTC).replace(microsecond=0) - timedelta(days=app.settings.retention_days))
        .isoformat()
        .replace("+00:00", "Z")
    )
    if dry_run:
        emit(
            {
                "dry_run": True,
                "would_purge_before": cutoff,
                "retention_days": app.settings.retention_days,
            },
            as_json=app.json_output,
        )
        return
    count = app.store.purge_runs_before(cutoff)
    emit({"purged": count, "cutoff": cutoff}, as_json=app.json_output)


__all__ = ["admin_app"]
