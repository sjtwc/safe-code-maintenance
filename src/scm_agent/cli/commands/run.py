from __future__ import annotations

import json

import typer

from scm_agent.cli.context import AppContext
from scm_agent.cli.output import emit, fail, run_status_label
from scm_agent.domain.enums import RunMode, RunStatus


def _ctx(ctx: typer.Context) -> AppContext:
    if not isinstance(ctx.obj, AppContext):
        raise typer.BadParameter("Application context is not initialized")
    return ctx.obj


def _split(value: str) -> tuple[str, str]:
    parts = value.split("/", 1)
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise typer.BadParameter("Repository must be in owner/name form")
    return parts[0], parts[1]


def exit_code_for_run(status: str, error_code: str | None) -> int:
    if status in {RunStatus.COMPLETED.value, RunStatus.AWAITING_HUMAN.value}:
        return 0
    if status == RunStatus.ABANDONED.value:
        return 4
    if error_code in {"validation_failed", "baseline_failed"}:
        return 6
    return 1


run_app = typer.Typer(help="Start and inspect maintenance runs.")


@run_app.command("start")
def start(
    ctx: typer.Context,
    repo: str = typer.Option(..., "--repo", help="owner/name"),
    goal: str = typer.Option("auto", "--goal", help="auto, deps, or bug"),
    mode: str = typer.Option("real", "--mode", help="real or dry_run"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Alias for --mode dry_run"),
) -> None:
    app = _ctx(ctx)
    try:
        run_mode = RunMode.DRY_RUN if dry_run else RunMode(mode)
    except ValueError:
        raise typer.BadParameter("--mode must be 'real' or 'dry_run'") from None
    owner, name = _split(repo)
    record = app.repository_service.get(owner, name)
    if record is None:
        typer.echo(f"Repository {owner}/{name} is not registered", err=True)
        raise typer.Exit(3)
    try:
        run = app.run_service.start(record, goal=goal, mode=run_mode)
    except Exception as exc:
        if hasattr(exc, "to_dict"):
            fail(exc)  # type: ignore[arg-type]
            raise typer.Exit(getattr(exc, "exit_code", 1)) from None
        raise
    pr = app.store.get_pull_request_for_run(run.id)
    payload = {
        "run_id": run.id,
        "status": run.status.value,
        "mode": run.mode.value,
        "analysis_outcome": run.analysis_outcome.value if run.analysis_outcome else None,
        "outcome": run.outcome.value if run.outcome else None,
        "branch": run.branch_name,
        "pr_url": pr.url if pr else None,
        "error": run.error_message,
    }
    emit(payload, as_json=app.json_output)
    if not app.json_output:
        typer.echo(f"Mode: {run.mode.value}")
        typer.echo(f"Status: {run_status_label(run.status.value)}")
        if run.analysis_outcome:
            typer.echo(f"Analysis outcome: {run.analysis_outcome.value}")
        if pr:
            typer.echo(f"Draft PR: {pr.url}")
        if run.error_message:
            typer.echo(f"Reason: {run.error_message}")
    raise typer.Exit(exit_code_for_run(run.status.value, run.error_code))


@run_app.command("status")
def status(ctx: typer.Context, run_id: str = typer.Argument(...)) -> None:
    app = _ctx(ctx)
    run = app.store.get_run(run_id)
    if run is None:
        typer.echo(f"Run {run_id} not found", err=True)
        raise typer.Exit(3)
    pr = app.store.get_pull_request_for_run(run.id)
    payload = {
        "run_id": run.id,
        "status": run.status.value,
        "mode": run.mode.value,
        "analysis_outcome": run.analysis_outcome.value if run.analysis_outcome else None,
        "outcome": run.outcome.value if run.outcome else None,
        "branch": run.branch_name,
        "pr_url": pr.url if pr else None,
        "created_at": run.created_at,
        "finished_at": run.finished_at,
        "error_code": run.error_code,
        "error_message": run.error_message,
    }
    emit(payload, as_json=app.json_output)
    if not app.json_output:
        typer.echo(f"Run: {run.id}")
        typer.echo(f"Mode: {run.mode.value}")
        typer.echo(f"Status: {run_status_label(run.status.value)}")
        if run.analysis_outcome:
            typer.echo(f"Analysis outcome: {run.analysis_outcome.value}")
        typer.echo(f"Outcome: {run.outcome.value if run.outcome else 'pending'}")
        typer.echo(f"Branch: {run.branch_name or 'n/a'}")
        typer.echo(f"Draft PR: {pr.url if pr else 'not created'}")
        if run.error_message:
            typer.echo(f"Reason: {run.error_message}")


@run_app.command("list")
def list_runs(
    ctx: typer.Context,
    repo: str | None = typer.Option(None, "--repo"),
    status_filter: str | None = typer.Option(None, "--status"),
    limit: int = typer.Option(20, "--limit"),
) -> None:
    app = _ctx(ctx)
    repository_id = None
    if repo:
        owner, name = _split(repo)
        record = app.repository_service.get(owner, name)
        if record is None:
            typer.echo("Repository not found", err=True)
            raise typer.Exit(3)
        repository_id = record.id
    runs = app.store.list_runs(repository_id=repository_id, status=status_filter, limit=limit)
    emit(
        [
            {
                "run_id": run.id,
                "status": run.status.value,
                "mode": run.mode.value,
                "analysis_outcome": (run.analysis_outcome.value if run.analysis_outcome else None),
                "outcome": run.outcome.value if run.outcome else None,
                "created_at": run.created_at,
                "branch": run.branch_name,
            }
            for run in runs
        ],
        as_json=app.json_output,
    )


@run_app.command("report")
def report(
    ctx: typer.Context,
    run_id: str = typer.Argument(...),
    format: str = typer.Option("markdown", "--format"),
) -> None:
    app = _ctx(ctx)
    if app.store.get_run(run_id) is None:
        typer.echo(f"Run {run_id} not found", err=True)
        raise typer.Exit(3)
    data = app.report_service.build(run_id)
    if format == "json" or app.json_output:
        typer.echo(json.dumps(data, indent=2, sort_keys=True, default=str))
    else:
        typer.echo(app.report_service.render_markdown(data))


@run_app.command("cancel")
def cancel(ctx: typer.Context, run_id: str = typer.Argument(...)) -> None:
    app = _ctx(ctx)
    run = app.cancel_run(run_id)
    emit(
        {"run_id": run.id, "status": run.status.value, "error": run.error_message},
        as_json=app.json_output,
    )
