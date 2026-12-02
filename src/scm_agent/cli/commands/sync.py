from __future__ import annotations

import typer

from scm_agent.cli.context import AppContext
from scm_agent.cli.output import emit, fail


def _ctx(ctx: typer.Context) -> AppContext:
    if not isinstance(ctx.obj, AppContext):
        raise typer.BadParameter("Application context is not initialized")
    return ctx.obj


def sync(
    ctx: typer.Context,
    run_id: str | None = typer.Option(None, "--run"),
) -> None:
    app = _ctx(ctx)
    try:
        runs = app.run_service.sync(run_id)
    except Exception as exc:
        if hasattr(exc, "to_dict"):
            fail(exc)  # type: ignore[arg-type]
            raise typer.Exit(getattr(exc, "exit_code", 1)) from None
        raise
    emit(
        [
            {
                "run_id": run.id,
                "status": run.status.value,
                "outcome": run.outcome.value if run.outcome else None,
            }
            for run in runs
        ],
        as_json=app.json_output,
    )
