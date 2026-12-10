from __future__ import annotations

import typer

from scm_agent.cli.context import AppContext
from scm_agent.cli.output import emit, fail
from scm_agent.domain.enums import DiagnosticStatus
from scm_agent.services.diagnostic_report import (
    fleet_payload,
    render_fleet,
    render_repository,
    repository_payload,
)


def _ctx(ctx: typer.Context) -> AppContext:
    if not isinstance(ctx.obj, AppContext):
        raise typer.BadParameter("Application context is not initialized")
    return ctx.obj


def _split(value: str) -> tuple[str, str]:
    parts = value.split("/", 1)
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise typer.BadParameter("Repository must be in owner/name form")
    return parts[0], parts[1]


repo_app = typer.Typer(help="Manage repository connections.")


@repo_app.command("add")
def add(
    ctx: typer.Context,
    repository: str = typer.Argument(..., help="owner/name"),
    default_branch: str | None = typer.Option(None, "--default-branch"),
    check: list[str] | None = typer.Option(None, "--check", help="Check command"),
) -> None:
    app = _ctx(ctx)
    owner, name = _split(repository)
    try:
        record = app.repository_service.add(
            owner,
            name,
            default_branch=default_branch,
            check_commands=check or [],
        )
    except Exception as exc:
        if hasattr(exc, "to_dict"):
            fail(exc)  # type: ignore[arg-type]
            raise typer.Exit(getattr(exc, "exit_code", 1)) from None
        raise
    emit(
        {
            "id": record.id,
            "repository": f"{record.owner}/{record.name}",
            "default_branch": record.default_branch,
            "bot_fork_owner": record.bot_fork_owner,
            "check_commands": record.check_commands,
        },
        as_json=app.json_output,
    )


@repo_app.command("list")
def list_repositories(ctx: typer.Context) -> None:
    app = _ctx(ctx)
    records = app.store.list_repositories()
    emit(
        [
            {
                "id": record.id,
                "repository": f"{record.owner}/{record.name}",
                "default_branch": record.default_branch,
                "checks": record.check_commands,
            }
            for record in records
        ],
        as_json=app.json_output,
    )


@repo_app.command("remove")
def remove(ctx: typer.Context, repository: str = typer.Argument(...)) -> None:
    app = _ctx(ctx)
    owner, name = _split(repository)
    record = app.store.find_repository(owner, name)
    if record is None:
        typer.echo("Repository not found", err=True)
        raise typer.Exit(3)
    if app.store.list_runs(repository_id=record.id, limit=1):
        typer.echo(
            "Repository has runs; delete or archive its runs before removing it.",
            err=True,
        )
        raise typer.Exit(7)
    app.store.remove_repository(record.id)
    typer.echo(f"Removed {owner}/{name}")


def _diagnostic_exit(status: DiagnosticStatus) -> int:
    return {
        DiagnosticStatus.READY: 0,
        DiagnosticStatus.READY_WITH_WARNINGS: 2,
        DiagnosticStatus.UNAVAILABLE: 3,
        DiagnosticStatus.BLOCKED: 4,
    }[status]


@repo_app.command("doctor")
def doctor(
    ctx: typer.Context,
    repository: str | None = typer.Argument(None, help="owner/name"),
    group: str | None = typer.Option(None, "--group", help="Existing repository group"),
    goal: str = typer.Option("auto", "--goal", help="auto, deps, or bug"),
    check: list[str] | None = typer.Option(None, "--check", help="Check command"),
    save: bool = typer.Option(False, "--save", help="Retain a redacted report"),
    timeout: int | None = typer.Option(None, "--timeout", help="Per-repository timeout"),
) -> None:
    app = _ctx(ctx)
    if bool(repository) == bool(group):
        raise typer.BadParameter("Provide exactly one of a repository or --group")
    if goal not in {"auto", "deps", "bug"}:
        raise typer.BadParameter("--goal must be auto, deps, or bug")
    try:
        if group:
            summary = app.diagnostic_service.diagnose_group(
                group,
                goal=goal,
                check_commands=check or [],
                save=save,
                timeout_seconds=timeout,
            )
            if app.json_output:
                emit(fleet_payload(summary), as_json=True)
            else:
                typer.echo(render_fleet(summary))
            raise typer.Exit(_diagnostic_exit(summary.status))
        assert repository is not None
        owner, name = _split(repository)
        report = app.diagnostic_service.diagnose_repository(
            owner,
            name,
            goal=goal,
            check_commands=check or [],
            save=save,
            timeout_seconds=timeout,
        )
    except typer.Exit:
        raise
    except Exception as exc:
        if hasattr(exc, "to_dict"):
            fail(exc)  # type: ignore[arg-type]
            raise typer.Exit(getattr(exc, "exit_code", 1)) from None
        raise
    if app.json_output:
        emit(repository_payload(report), as_json=True)
    else:
        typer.echo(render_repository(report))
    raise typer.Exit(_diagnostic_exit(report.status))
