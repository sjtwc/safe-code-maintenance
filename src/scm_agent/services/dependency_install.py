"""Install commands that respect the repository's declared dependency tooling."""

from __future__ import annotations

from pathlib import Path

from scm_agent.domain.errors import CheckValidationError


def install_commands(workspace: Path) -> list[list[str]]:
    """Return the sandbox commands that install the repository dependencies.

    Lockfile repositories install from the lockfile with the declared tool;
    repositories without a lockfile keep the existing manifest/requirements
    path.
    """

    commands: list[list[str]] = [["uv", "venv", "--allow-existing", ".sandbox-venv"]]
    if (workspace / "uv.lock").exists():
        commands.append(["uv", "sync", "--frozen"])
    elif (workspace / "poetry.lock").exists():
        commands.append(["poetry", "install", "--sync"])
    elif (workspace / "requirements.txt").exists():
        commands.append(
            [
                "uv",
                "pip",
                "install",
                "--python",
                ".sandbox-venv/bin/python",
                "-r",
                "requirements.txt",
            ]
        )
    elif (workspace / "pyproject.toml").exists():
        commands.append(["uv", "pip", "install", "--python", ".sandbox-venv/bin/python", "-e", "."])
    else:
        raise CheckValidationError("No dependency manifest found")
    return commands
