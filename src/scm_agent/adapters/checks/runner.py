from __future__ import annotations

from pathlib import Path

from scm_agent.domain.models import CheckResult, CheckSpec


class SandboxCheckRunner:
    def __init__(self, sandbox: object) -> None:
        self._sandbox = sandbox

    def run(self, workspace: Path, specs: list[CheckSpec]) -> list[CheckResult]:
        verify = getattr(self._sandbox, "verify", None)
        if verify is None:  # pragma: no cover - defensive
            raise TypeError("sandbox does not implement verify()")
        return list(verify(workspace, specs))
