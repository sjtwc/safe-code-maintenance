"""Persistence for onboarding diagnostics."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from scm_agent.adapters.persistence.models import (
    DiagnosticAuditEventRow,
    DiagnosticRunRow,
)
from scm_agent.domain.diagnostics import DiagnosticRun
from scm_agent.domain.enums import DiagnosticScope, DiagnosticStatus
from scm_agent.domain.models import utc_now

SessionFactory = sessionmaker[Session]


class DiagnosticStore:
    """Reads and writes diagnostic reports and their audit trail."""

    def __init__(self, session_factory: SessionFactory) -> None:
        self._factory = session_factory

    def add_run(self, run: DiagnosticRun) -> None:
        with self._factory() as session:
            session.add(
                DiagnosticRunRow(
                    id=run.id,
                    scope_type=run.scope_type.value,
                    repository_id=run.repository_id,
                    group_id=run.group_id,
                    target_label=run.target_label,
                    goal=run.goal,
                    status=run.status.value,
                    started_at=run.started_at,
                    finished_at=run.finished_at,
                    duration_seconds=run.duration_seconds,
                    report_json=json.dumps(run.report),
                    created_at=run.created_at,
                )
            )
            session.commit()

    def get_run(self, diagnostic_id: str) -> DiagnosticRun | None:
        with self._factory() as session:
            row = session.get(DiagnosticRunRow, diagnostic_id)
            return self._run(row) if row else None

    def update_run(self, diagnostic_id: str, **fields: Any) -> DiagnosticRun | None:
        with self._factory() as session:
            row = session.get(DiagnosticRunRow, diagnostic_id)
            if row is None:
                return None
            for key, value in fields.items():
                if key == "report":
                    row.report_json = json.dumps(value)
                elif key == "status":
                    row.status = value.value if isinstance(value, DiagnosticStatus) else str(value)
                elif hasattr(row, key):
                    setattr(row, key, value)
            session.commit()
            session.refresh(row)
            return self._run(row)

    def add_audit_event(
        self,
        diagnostic_id: str,
        action: str,
        *,
        actor_type: str = "human",
        actor_id: str = "cli",
        details: dict[str, Any] | None = None,
    ) -> None:
        with self._factory() as session:
            session.add(
                DiagnosticAuditEventRow(
                    diagnostic_id=diagnostic_id,
                    action=action,
                    actor_type=actor_type,
                    actor_id=actor_id,
                    occurred_at=utc_now(),
                    details_json=json.dumps(details or {}),
                )
            )
            session.commit()

    def list_audit_events(self, diagnostic_id: str) -> list[dict[str, Any]]:
        with self._factory() as session:
            rows = session.scalars(
                select(DiagnosticAuditEventRow)
                .where(DiagnosticAuditEventRow.diagnostic_id == diagnostic_id)
                .order_by(DiagnosticAuditEventRow.occurred_at, DiagnosticAuditEventRow.id)
            ).all()
            return [
                {
                    "id": row.id,
                    "diagnostic_id": row.diagnostic_id,
                    "action": row.action,
                    "actor_type": row.actor_type,
                    "actor_id": row.actor_id,
                    "occurred_at": row.occurred_at,
                    "details": json.loads(row.details_json),
                }
                for row in rows
            ]

    @staticmethod
    def _run(row: DiagnosticRunRow) -> DiagnosticRun:
        return DiagnosticRun(
            id=row.id,
            scope_type=DiagnosticScope(row.scope_type),
            repository_id=row.repository_id,
            group_id=row.group_id,
            target_label=row.target_label,
            goal=row.goal,
            status=DiagnosticStatus(row.status),
            started_at=row.started_at,
            finished_at=row.finished_at,
            duration_seconds=row.duration_seconds,
            report=json.loads(row.report_json),
            created_at=row.created_at,
        )
