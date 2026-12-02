from __future__ import annotations

import json
from typing import Any

import typer

from scm_agent.domain.errors import ScmAgentError


def emit(data: Any, *, as_json: bool) -> None:
    if as_json:
        typer.echo(json.dumps(data, indent=2, sort_keys=True, default=str))
    elif isinstance(data, str):
        typer.echo(data)
    else:
        typer.echo(json.dumps(data, indent=2, sort_keys=True, default=str))


def fail(error: ScmAgentError) -> None:
    typer.echo(f"Error: {error.message}", err=True)
    if error.details:
        typer.echo(json.dumps(error.details, indent=2, sort_keys=True), err=True)


def run_status_label(status: str) -> str:
    return {
        "queued": "Queued",
        "analyzing": "Analyzing repository",
        "change_prepared": "Change prepared",
        "validating": "Running checks",
        "draft_pr_created": "Draft PR created",
        "awaiting_human": "Awaiting human review",
        "completed": "Completed",
        "failed": "Failed",
        "abandoned": "Abandoned",
    }.get(status, status)
