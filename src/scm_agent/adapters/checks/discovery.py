from __future__ import annotations

from pathlib import Path

from scm_agent.domain.errors import UnsupportedRepositoryError
from scm_agent.domain.models import CheckSpec


class CheckDiscovery:
    def discover(self, workspace: Path, configured: list[str]) -> list[CheckSpec]:
        if configured:
            return [
                CheckSpec(name=command, command=["sh", "-lc", command]) for command in configured
            ]
        specs: list[CheckSpec] = []
        pyproject = workspace / "pyproject.toml"
        has_python_project = pyproject.exists() or (workspace / "requirements.txt").exists()
        if not has_python_project:
            raise UnsupportedRepositoryError(
                "Only Python repositories with pyproject.toml or requirements.txt are supported"
            )
        pyproject_text = (
            pyproject.read_text(encoding="utf-8", errors="ignore") if pyproject.exists() else ""
        )
        if (workspace / "tests").is_dir() or "[tool.pytest" in pyproject_text:
            specs.append(CheckSpec(name="pytest", command=["pytest", "-q"]))
        if "[tool.ruff" in pyproject_text or (workspace / "ruff.toml").exists():
            specs.append(CheckSpec(name="ruff", command=["ruff", "check", "."]))
        if "[tool.mypy" in pyproject_text or (workspace / "mypy.ini").exists():
            specs.append(CheckSpec(name="mypy", command=["mypy", "."]))
        if not specs:
            raise UnsupportedRepositoryError("No discoverable checks; pass --check during repo add")
        return specs
