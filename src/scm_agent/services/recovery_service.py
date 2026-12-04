from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from scm_agent.adapters.persistence.repositories import SqliteStore
from scm_agent.services.audit_service import AuditService


class RecoveryService:
    def __init__(
        self,
        store: SqliteStore,
        audit: AuditService,
        workspace_root: Path,
    ) -> None:
        self._store = store
        self._audit = audit
        self._workspace_root = workspace_root

    def recover(self, stale_minutes: int = 30) -> list[str]:
        cutoff = (
            (datetime.now(UTC).replace(microsecond=0) - timedelta(minutes=stale_minutes))
            .isoformat()
            .replace("+00:00", "Z")
        )
        run_ids = self._store.mark_stale_runs_failed(cutoff)
        for run_id in run_ids:
            run = self._store.get_run(run_id)
            action = (
                "dry_run.interrupted"
                if run is not None and run.mode.value == "dry_run"
                else "recovery.stale_run_failed"
            )
            self._audit.record(
                run_id,
                action,
                details={
                    "stale_before": cutoff,
                    "analysis_outcome": (
                        run.analysis_outcome.value
                        if run is not None and run.analysis_outcome
                        else None
                    ),
                    "remote_side_effects": False,
                },
            )
            path = self._workspace_root / run_id
            if path.exists():
                for child in sorted(path.rglob("*"), reverse=True):
                    if child.is_file():
                        child.unlink()
                    elif child.is_dir():
                        child.rmdir()
                path.rmdir()
        return run_ids
