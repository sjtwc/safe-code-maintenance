from __future__ import annotations

import typer

from scm_agent.cli.context import AppContext
from scm_agent.cli.output import emit, fail
from scm_agent.domain.errors import ScmAgentError
from scm_agent.domain.scheduling import BatchItemStatus


def _ctx(ctx: typer.Context) -> AppContext:
    if not isinstance(ctx.obj, AppContext):
        raise typer.BadParameter("Application context is not initialized")
    return ctx.obj


def _split(value: str) -> tuple[str, str]:
    parts = value.split("/", 1)
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise typer.BadParameter("Repository must be in owner/name form")
    return parts[0], parts[1]


def _batch_payload(app: AppContext, batch_id: str) -> dict[str, object]:
    batch = app.batch_service.get(batch_id)
    items = app.batch_service.items(batch_id)
    item_payload = []
    for item in items:
        run = app.store.get_run(item.run_id) if item.run_id else None
        pr = app.store.get_pull_request_for_run(item.run_id) if item.run_id else None
        item_payload.append(
            {
                "id": item.id,
                "repository_id": item.repository_id,
                "status": item.status.value,
                "reason_code": item.reason_code,
                "reason": item.reason,
                "run_id": item.run_id,
                "run_status": run.status.value if run else None,
                "analysis_outcome": (
                    run.analysis_outcome.value if run and run.analysis_outcome else None
                ),
                "pr_url": pr.url if pr else None,
                "started_at": item.started_at,
                "finished_at": item.finished_at,
            }
        )
    return {
        "id": batch.id,
        "schedule_id": batch.schedule_id,
        "goal": batch.goal,
        "mode": batch.mode.value,
        "trigger": batch.trigger.value,
        "occurrence_at": batch.occurrence_at,
        "status": batch.status.value,
        "reason_code": batch.reason_code,
        "reason": batch.reason,
        "created_at": batch.created_at,
        "started_at": batch.started_at,
        "finished_at": batch.finished_at,
        "counts": {
            "total": batch.total_items,
            "queued": batch.queued_count,
            "running": batch.running_count,
            "awaiting_human": batch.awaiting_human_count,
            "succeeded": batch.succeeded_count,
            "analyzed": batch.analyzed_count,
            "no_candidate": batch.no_candidate_count,
            "guardrail_blocked": batch.guardrail_blocked_count,
            "failed": batch.failed_count,
            "skipped": batch.skipped_count,
            "cancelled": batch.cancelled_count,
            "deferred": batch.deferred_count,
        },
        "draft_prs_created": sum(1 for item in item_payload if item["pr_url"] is not None),
        "items": item_payload,
    }


batch_app = typer.Typer(help="Inspect and control scheduled batches.")


@batch_app.command("list")
def list_batches(
    ctx: typer.Context,
    schedule: str | None = typer.Option(None, "--schedule"),
    status: str | None = typer.Option(None, "--status"),
    limit: int = typer.Option(20, "--limit"),
) -> None:
    app = _ctx(ctx)
    schedule_id = app.schedule_service.get(schedule).id if schedule else None
    batches = app.batch_service.list_batches(schedule_id=schedule_id, status=status, limit=limit)
    emit(
        [
            {
                "id": batch.id,
                "schedule_id": batch.schedule_id,
                "status": batch.status.value,
                "mode": batch.mode.value,
                "trigger": batch.trigger.value,
                "created_at": batch.created_at,
                "counts": {
                    "total": batch.total_items,
                    "awaiting_human": batch.awaiting_human_count,
                    "analyzed": batch.analyzed_count,
                    "no_candidate": batch.no_candidate_count,
                    "guardrail_blocked": batch.guardrail_blocked_count,
                    "failed": batch.failed_count,
                    "skipped": batch.skipped_count,
                },
            }
            for batch in batches
        ],
        as_json=app.json_output,
    )


@batch_app.command("show")
def show(ctx: typer.Context, batch_id: str = typer.Argument(...)) -> None:
    app = _ctx(ctx)
    try:
        payload = _batch_payload(app, batch_id)
    except ScmAgentError as exc:
        fail(exc)
        raise typer.Exit(exc.exit_code) from None
    emit(payload, as_json=app.json_output)


@batch_app.command("run")
def run(ctx: typer.Context, batch_id: str = typer.Argument(...)) -> None:
    app = _ctx(ctx)
    try:
        batch = app.batch_executor.run_batch(batch_id)
    except ScmAgentError as exc:
        fail(exc)
        raise typer.Exit(exc.exit_code) from None
    emit(_batch_payload(app, batch.id), as_json=app.json_output)
    raise typer.Exit(0 if batch.status.value in {"completed", "skipped"} else 6)


@batch_app.command("cancel")
def cancel(
    ctx: typer.Context,
    batch_id: str = typer.Argument(...),
    item: str | None = typer.Option(None, "--item", help="owner/name"),
) -> None:
    app = _ctx(ctx)
    try:
        if item:
            owner, name = _split(item)
            repository = app.store.find_repository(owner, name)
            if repository is None:
                raise typer.BadParameter(f"Repository {item} is not registered")
            app.batch_service.cancel_item(batch_id, repository.id)
        else:
            app.batch_service.cancel_batch(batch_id)
    except ScmAgentError as exc:
        fail(exc)
        raise typer.Exit(exc.exit_code) from None
    emit(_batch_payload(app, batch_id), as_json=app.json_output)


__all__ = ["BatchItemStatus", "batch_app"]
