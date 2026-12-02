from __future__ import annotations

import typer

from scm_agent.cli.context import AppContext
from scm_agent.cli.output import emit, fail
from scm_agent.domain.errors import ScmAgentError


def _ctx(ctx: typer.Context) -> AppContext:
    if not isinstance(ctx.obj, AppContext):
        raise typer.BadParameter("Application context is not initialized")
    return ctx.obj


def _split(value: str) -> tuple[str, str]:
    parts = value.split("/", 1)
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise typer.BadParameter("Repository must be in owner/name form")
    return parts[0], parts[1]


def _repo_id(app: AppContext, value: str) -> str:
    owner, name = _split(value)
    repository = app.store.find_repository(owner, name)
    if repository is None:
        raise typer.BadParameter(f"Repository {value} is not registered")
    return repository.id


group_app = typer.Typer(help="Manage repository groups.")


@group_app.command("create")
def create(
    ctx: typer.Context,
    name: str = typer.Argument(...),
    repo: list[str] = typer.Option(..., "--repo", help="owner/name; repeatable"),
    description: str | None = typer.Option(None, "--description"),
) -> None:
    app = _ctx(ctx)
    try:
        group = app.group_service.create(
            name, [_repo_id(app, item) for item in repo], description=description
        )
    except ScmAgentError as exc:
        fail(exc)
        raise typer.Exit(exc.exit_code) from None
    emit(
        {
            "id": group.id,
            "name": group.name,
            "description": group.description,
            "members": [
                member.repository_id for member in app.scheduling_store.list_members(group.id)
            ],
        },
        as_json=app.json_output,
    )


@group_app.command("list")
def list_groups(ctx: typer.Context) -> None:
    app = _ctx(ctx)
    groups = app.group_service.list_groups()
    emit(
        [
            {
                "id": group.id,
                "name": group.name,
                "members": len(app.scheduling_store.list_members(group.id)),
            }
            for group in groups
        ],
        as_json=app.json_output,
    )


@group_app.command("show")
def show(ctx: typer.Context, name: str = typer.Argument(...)) -> None:
    app = _ctx(ctx)
    try:
        group = app.group_service.get(name)
    except ScmAgentError as exc:
        fail(exc)
        raise typer.Exit(exc.exit_code) from None
    members = app.scheduling_store.list_members(group.id)
    schedules = [
        schedule
        for schedule in app.schedule_service.list_schedules()
        if schedule.group_id == group.id
    ]
    batches = app.batch_service.list_batches(limit=5)
    emit(
        {
            "id": group.id,
            "name": group.name,
            "description": group.description,
            "is_active": group.is_active,
            "members": [
                {
                    "repository_id": member.repository_id,
                    "created_at": member.created_at,
                }
                for member in members
            ],
            "schedules": [
                {
                    "id": schedule.id,
                    "name": schedule.name,
                    "state": schedule.state.value,
                    "next_run_at": schedule.next_run_at,
                }
                for schedule in schedules
            ],
            "recent_batches": [
                {
                    "id": batch.id,
                    "status": batch.status.value,
                    "created_at": batch.created_at,
                }
                for batch in batches
            ],
        },
        as_json=app.json_output,
    )


@group_app.command("update")
def update(
    ctx: typer.Context,
    name: str = typer.Argument(...),
    add_repo: list[str] = typer.Option([], "--add-repo"),
    remove_repo: list[str] = typer.Option([], "--remove-repo"),
    description: str | None = typer.Option(None, "--description"),
) -> None:
    app = _ctx(ctx)
    try:
        group = app.group_service.update(
            name,
            add_repository_ids=[_repo_id(app, item) for item in add_repo] or None,
            remove_repository_ids=[_repo_id(app, item) for item in remove_repo] or None,
            description=description,
        )
    except ScmAgentError as exc:
        fail(exc)
        raise typer.Exit(exc.exit_code) from None
    emit({"id": group.id, "name": group.name}, as_json=app.json_output)


@group_app.command("delete")
def delete(ctx: typer.Context, name: str = typer.Argument(...)) -> None:
    app = _ctx(ctx)
    try:
        app.group_service.delete(name)
    except ScmAgentError as exc:
        fail(exc)
        raise typer.Exit(exc.exit_code) from None
    typer.echo(f"Deleted group {name}")
