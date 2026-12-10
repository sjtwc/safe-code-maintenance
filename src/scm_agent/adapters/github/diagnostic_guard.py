"""Read-only host guard for onboarding diagnostics."""

from __future__ import annotations

from typing import Any

from scm_agent.adapters.github.dry_run import RemoteWriteGuard
from scm_agent.domain.errors import DiagnosticReadOnlyError


class DiagnosticHostGuard(RemoteWriteGuard):
    """Rejects every repository write with a diagnostic-specific error."""

    def _block(self, method: str) -> Any:
        def _raise(*_args: object, **_kwargs: object) -> None:
            self.violations.append(method)
            raise DiagnosticReadOnlyError(
                f"Diagnostics cannot perform a write: {method}",
                details={"method": method},
            )

        return _raise
