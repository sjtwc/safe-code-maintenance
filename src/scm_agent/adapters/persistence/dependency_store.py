"""Persistence for lockfile-aware dependency snapshots and changes."""

from __future__ import annotations

import json

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from scm_agent.adapters.persistence.models import DependencyChangeRow, DependencySnapshotRow
from scm_agent.domain.dependencies import DependencyChange, DependencySnapshot
from scm_agent.domain.enums import (
    ChangeReason,
    ChurnClass,
    DependencyKind,
    DependencyManager,
    RiskLevel,
    UpgradeOutcome,
)

SessionFactory = sessionmaker[Session]


class DependencyStore:
    """Reads and writes dependency evidence next to the main run store."""

    def __init__(self, session_factory: SessionFactory) -> None:
        self._factory = session_factory

    def add_snapshot(self, snapshot: DependencySnapshot) -> None:
        with self._factory() as session:
            session.add(
                DependencySnapshotRow(
                    id=snapshot.id,
                    run_id=snapshot.run_id,
                    candidate_id=snapshot.candidate_id,
                    manager=snapshot.manager.value,
                    tool_version=snapshot.tool_version,
                    lockfile_format_version=snapshot.lockfile_format_version,
                    manifest_path=snapshot.manifest_path,
                    lockfile_path=snapshot.lockfile_path,
                    package_count=snapshot.package_count,
                    before_json=json.dumps(snapshot.before_graph),
                    after_json=(
                        json.dumps(snapshot.after_graph)
                        if snapshot.after_graph is not None
                        else None
                    ),
                    created_at=snapshot.created_at,
                )
            )
            session.commit()

    def update_snapshot(
        self,
        run_id: str,
        *,
        after_graph: dict[str, object] | None = None,
        package_count: int | None = None,
    ) -> DependencySnapshot | None:
        with self._factory() as session:
            row = session.scalar(
                select(DependencySnapshotRow).where(DependencySnapshotRow.run_id == run_id)
            )
            if row is None:
                return None
            if after_graph is not None:
                row.after_json = json.dumps(after_graph)
            if package_count is not None:
                row.package_count = package_count
            session.commit()
            session.refresh(row)
            return self._snapshot(row)

    def get_snapshot(self, run_id: str) -> DependencySnapshot | None:
        with self._factory() as session:
            row = session.scalar(
                select(DependencySnapshotRow).where(DependencySnapshotRow.run_id == run_id)
            )
            return self._snapshot(row) if row else None

    def add_changes(self, changes: list[DependencyChange]) -> None:
        if not changes:
            return
        with self._factory() as session:
            session.add_all([self._change_row(change) for change in changes])
            session.commit()

    def list_changes(self, snapshot_id: str) -> list[DependencyChange]:
        with self._factory() as session:
            rows = session.scalars(
                select(DependencyChangeRow)
                .where(DependencyChangeRow.snapshot_id == snapshot_id)
                .order_by(DependencyChangeRow.package)
            ).all()
            return [self._change(row) for row in rows]

    @staticmethod
    def _snapshot(row: DependencySnapshotRow) -> DependencySnapshot:
        return DependencySnapshot(
            id=row.id,
            run_id=row.run_id,
            candidate_id=row.candidate_id,
            manager=DependencyManager(row.manager),
            tool_version=row.tool_version,
            lockfile_format_version=row.lockfile_format_version,
            manifest_path=row.manifest_path,
            lockfile_path=row.lockfile_path,
            package_count=row.package_count,
            before_graph=json.loads(row.before_json),
            after_graph=json.loads(row.after_json) if row.after_json else None,
            created_at=row.created_at,
        )

    @staticmethod
    def _change_row(change: DependencyChange) -> DependencyChangeRow:
        return DependencyChangeRow(
            id=change.id,
            snapshot_id=change.snapshot_id,
            package=change.package,
            kind=change.kind.value,
            old_version=change.old_version,
            new_version=change.new_version,
            source=change.source,
            reason=change.reason.value,
            risk=change.risk.value,
            chain_json=json.dumps(change.chain),
            churn_class=change.churn_class.value,
            outcome=change.outcome.value,
            created_at=change.created_at,
        )

    @staticmethod
    def _change(row: DependencyChangeRow) -> DependencyChange:
        return DependencyChange(
            id=row.id,
            snapshot_id=row.snapshot_id,
            package=row.package,
            kind=DependencyKind(row.kind),
            old_version=row.old_version,
            new_version=row.new_version,
            source=row.source,
            reason=ChangeReason(row.reason),
            risk=RiskLevel(row.risk),
            chain=json.loads(row.chain_json),
            churn_class=ChurnClass(row.churn_class),
            outcome=UpgradeOutcome(row.outcome),
            created_at=row.created_at,
        )
