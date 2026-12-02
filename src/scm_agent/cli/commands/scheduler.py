from __future__ import annotations

import typer

from scm_agent.cli.context import AppContext
from scm_agent.cli.output import emit, fail
from scm_agent.domain.errors import ScmAgentError
from scm_agent.workers.scheduler_loop import SchedulerLoop


def _ctx(ctx: typer.Context) -> AppContext:
    if not isinstance(ctx.obj, AppContext):
        raise typer.BadParameter("Application context is not initialized")
    return ctx.obj


scheduler_app = typer.Typer(help="Run and tick the scheduler.")


@scheduler_app.command("tick")
def tick(
    ctx: typer.Context,
    now: str | None = typer.Option(None, "--now", help="ISO 8601 UTC timestamp"),
) -> None:
    app = _ctx(ctx)
    try:
        summary = app.scheduler_service.tick(now)
    except ScmAgentError as exc:
        fail(exc)
        raise typer.Exit(exc.exit_code) from None
    finally:
        # A one-shot tick must not hold the lease until TTL.
        app.scheduler_service.lease.release()
    emit(summary, as_json=app.json_output)


@scheduler_app.command("run")
def run(
    ctx: typer.Context,
    poll_seconds: int = typer.Option(30, "--poll-seconds"),
) -> None:
    app = _ctx(ctx)
    loop = SchedulerLoop(app.scheduler_service, poll_seconds=poll_seconds)
    try:
        loop.run()
    except KeyboardInterrupt:
        typer.echo("Scheduler stopped.")
    except ScmAgentError as exc:
        fail(exc)
        raise typer.Exit(exc.exit_code) from None
