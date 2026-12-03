"""Command execution helpers for dependency tooling."""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path

from scm_agent.domain.models import CommandResult

CommandRunner = Callable[[Path, list[str], int], CommandResult]


def run_command(workspace: Path, command: list[str], timeout: int) -> CommandResult:
    """Run a dependency-tool command and capture bounded output."""

    printable = " ".join(command)
    try:
        completed = subprocess.run(
            command,
            cwd=workspace,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError as exc:
        return CommandResult(command=printable, exit_code=127, stderr=str(exc))
    except subprocess.TimeoutExpired:
        return CommandResult(
            command=printable,
            exit_code=124,
            stderr=f"command timed out after {timeout}s",
            timed_out=True,
        )
    except OSError as exc:
        return CommandResult(command=printable, exit_code=126, stderr=str(exc))
    return CommandResult(
        command=printable,
        exit_code=completed.returncode,
        stdout=completed.stdout[-20_000:],
        stderr=completed.stderr[-20_000:],
    )
