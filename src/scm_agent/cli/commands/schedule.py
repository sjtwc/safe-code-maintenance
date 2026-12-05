from __future__ import annotations

from typing import Any

import typer

from scm_agent.cli.context import AppContext
from scm_agent.cli.output import emit, fail
from scm_agent.domain.enums import RunMode
from scm_agent.domain.errors import ScmAgentError
from scm_agent.domain.scheduling import RecurrenceType, ScopeType


def _ctx(ctx: typer.Context) -> AppContext:
    if not isinstance(ctx.obj, AppContext):
        raise typer.BadParameter("Application context is not initialized")
    return ctx.obj


def _split(value: str) -> tuple[str, str]:
    parts = value.split("/", 1)
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise typer.BadParameter("Repository must be in owner/name form")
    return parts[0], parts[1]


def _scope(app: AppContext, repo: str | None, group: str | None) -> tuple[ScopeType, str]:
    if bool(repo) == bool(group):
        raise typer.BadParameter("Exactly one of --repo or --group is required")
    if repo:
        owner, name = _split(repo)
        repository = app.store.find_repository(owner, name)
        if repository is None:
            raise typer.BadParameter(f"Repository {repo} is not registered")
        return ScopeType.REPOSITORY, repository.id
    assert group is not None
    return ScopeType.GROUP, app.group_service.get(group).id


def _recurrence(
    daily: str | None, weekly: str | None, every_minutes: int | None
) -> tuple[RecurrenceType, dict[str, Any]]:
    if sum(value is not None for value in (daily, weekly, every_minutes)) != 1:
        raise typer.BadParameter("Exactly one of --daily, --weekly, or --every-minutes is required")
    if daily is not None:
        return RecurrenceType.DAILY, {"time_of_day": daily}
    if weekly is not None:
        parts = weekly.split()
        if len(parts) != 2:
            raise typer.BadParameter("--weekly expects 'WEEKDAY HH:MM'")
        return RecurrenceType.WEEKLY, {
            "weekday": int(parts[0]),
            "time_of_day": parts[1],
        }
    assert every_minutes is not None
    return RecurrenceType.CUSTOM, {"interval_minutes": every_minutes}


schedule_app = typer.Typer(help="Manage recurring maintenance schedules.")


@schedule_app.command("create")
def create(
    ctx: typer.Context,
    name: str = typer.Argument(...),
    repo: str | None = typer.Option(None, "--repo", help="owner/name"),
    group: str | None = typer.Option(None, "--group"),
    daily: str | None = typer.Option(None, "--daily", help="HH:MM local time"),
    weekly: str | None = typer.Option(None, "--weekly", help="WEEKDAY HH:MM"),
    every_minutes: int | None = typer.Option(None, "--every-minutes"),
    timezone: str = typer.Option("UTC", "--timezone"),
    goal: str = typer.Option("auto", "--goal"),
    mode: str = typer.Option("real", "--mode", help="real or dry_run"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Alias for --mode dry_run"),
) -> None:
    app = _ctx(ctx)
    try:
        run_mode = RunMode.DRY_RUN if dry_run else RunMode(mode)
    except ValueError:
        raise typer.BadParameter("--mode must be 'real' or 'dry_run'") from None
    scope_type, scope_id = _scope(app, repo, group)
    recurrence_type, recurrence_fields = _recurrence(daily, weekly, every_minutes)
    try:
        schedule = app.schedule_service.create(
            name,
            recurrence_type=recurrence_type,
            scope_type=scope_type,
            repository_id=scope_id if scope_type is ScopeType.REPOSITORY else None,
            group_id=scope_id if scope_type is ScopeType.GROUP else None,
            timezone=timezone,
            goal=goal,
            mode=run_mode,
            **recurrence_fields,
        )
    except ScmAgentError as exc:
        fail(exc)
        raise typer.Exit(exc.exit_code) from None
    emit(
        {
            "id": schedule.id,
            "name": schedule.name,
            "state": schedule.state.value,
            "next_run_at": schedule.next_run_at,
            "scope_type": schedule.scope_type.value,
            "mode": schedule.mode.value,
        },
        as_json=app.json_output,
    )


@schedule_app.command("list")
def list_schedules(ctx: typer.Context) -> None:
    app = _ctx(ctx)
    emit(
        [
            {
                "id": schedule.id,
                "name": schedule.name,
                "state": schedule.state.value,
                "recurrence_type": schedule.recurrence_type.value,
                "timezone": schedule.timezone,
                "mode": schedule.mode.value,
                "next_run_at": schedule.next_run_at,
                "last_run_at": schedule.last_run_at,
            }
            for schedule in app.schedule_service.list_schedules()
        ],
        as_json=app.json_output,
    )


@schedule_app.command("show")
def show(ctx: typer.Context, name: str = typer.Argument(...)) -> None:
    app = _ctx(ctx)
    try:
        schedule = app.schedule_service.get(name)
    except ScmAgentError as exc:
        fail(exc)
        raise typer.Exit(exc.exit_code) from None
    batches = app.batch_service.list_batches(schedule_id=schedule.id, limit=5)
    events = app.automation_audit.list_events(schedule_id=schedule.id, limit=20)
    emit(
        {
            "id": schedule.id,
            "name": schedule.name,
            "recurrence_type": schedule.recurrence_type.value,
            "interval_minutes": schedule.interval_minutes,
            "time_of_day": schedule.time_of_day,
            "weekday": schedule.weekday,
            "timezone": schedule.timezone,
            "scope_type": schedule.scope_type.value,
            "repository_id": schedule.repository_id,
            "group_id": schedule.group_id,
            "goal": schedule.goal,
            "mode": schedule.mode.value,
            "state": schedule.state.value,
            "next_run_at": schedule.next_run_at,
            "last_run_at": schedule.last_run_at,
            "recent_batches": [
                {
                    "id": batch.id,
                    "status": batch.status.value,
                    "created_at": batch.created_at,
                }
                for batch in batches
            ],
            "audit": [event.model_dump(mode="json") for event in events],
        },
        as_json=app.json_output,
    )


@schedule_app.command("enable")
def enable(ctx: typer.Context, name: str = typer.Argument(...)) -> None:
    app = _ctx(ctx)
    try:
        schedule = app.schedule_service.enable(name)
    except ScmAgentError as exc:
        fail(exc)
        raise typer.Exit(exc.exit_code) from None
    emit(
        {"id": schedule.id, "state": schedule.state.value, "next_run_at": schedule.next_run_at},
        as_json=app.json_output,
    )


@schedule_app.command("pause")
def pause(ctx: typer.Context, name: str = typer.Argument(...)) -> None:
    app = _ctx(ctx)
    try:
        schedule = app.schedule_service.pause(name)
    except ScmAgentError as exc:
        fail(exc)
        raise typer.Exit(exc.exit_code) from None
    emit({"id": schedule.id, "state": schedule.state.value}, as_json=app.json_output)


@schedule_app.command("delete")
def delete(ctx: typer.Context, name: str = typer.Argument(...)) -> None:
    app = _ctx(ctx)
    try:
        schedule = app.schedule_service.delete(name)
    except ScmAgentError as exc:
        fail(exc)
        raise typer.Exit(exc.exit_code) from None
    emit({"id": schedule.id, "state": schedule.state.value}, as_json=app.json_output)


@schedule_app.command("run-now")
def run_now(ctx: typer.Context, name: str = typer.Argument(...)) -> None:
    app = _ctx(ctx)
    try:
        schedule = app.schedule_service.get(name)
        batch = app.scheduler_service.run_now(schedule.id)
    except ScmAgentError as exc:
        fail(exc)
        raise typer.Exit(exc.exit_code) from None
    emit(
        {
            "batch_id": batch.id,
            "schedule_id": schedule.id,
            "status": batch.status.value,
            "total_items": batch.total_items,
        },
        as_json=app.json_output,
    )
