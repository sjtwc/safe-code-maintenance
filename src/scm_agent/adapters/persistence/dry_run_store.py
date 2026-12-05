"""Persistence for dry-run analysis reports."""

from __future__ import annotations

import json

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from scm_agent.adapters.persistence.models import DryRunReportRow
from scm_agent.domain.dry_run import DeliveryPreview, DryRunReport
from scm_agent.domain.enums import DryRunOutcome, RunMode

SessionFactory = sessionmaker[Session]


class DryRunStore:
    """Reads and writes analysis-only reports next to the main run store."""

    def __init__(self, session_factory: SessionFactory) -> None:
        self._factory = session_factory

    def add_report(self, report: DryRunReport) -> None:
        with self._factory() as session:
            row = session.scalar(
                select(DryRunReportRow).where(DryRunReportRow.run_id == report.run_id)
            )
            if row is None:
                row = DryRunReportRow(id=report.id, run_id=report.run_id)
                session.add(row)
            row.outcome = report.outcome.value
            row.duration_seconds = report.duration_seconds
            row.delivery_preview_json = report.delivery_preview.model_dump_json()
            row.report_json = json.dumps(report.report)
            row.created_at = report.created_at
            session.commit()

    def get_report(self, run_id: str) -> DryRunReport | None:
        with self._factory() as session:
            row = session.scalar(select(DryRunReportRow).where(DryRunReportRow.run_id == run_id))
            if row is None:
                return None
            return DryRunReport(
                id=row.id,
                run_id=row.run_id,
                mode=RunMode.DRY_RUN,
                outcome=DryRunOutcome(row.outcome),
                duration_seconds=row.duration_seconds,
                delivery_preview=DeliveryPreview.model_validate_json(row.delivery_preview_json),
                report=json.loads(row.report_json),
                created_at=row.created_at,
            )
