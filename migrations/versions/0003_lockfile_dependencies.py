"""lockfile-aware dependency upgrades

Revision ID: 0003_lockfile_dependencies
Revises: 0002_scheduled_runs
Create Date: 2026-12-04

"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

from scm_agent.adapters.persistence.models import Base

revision = "0003_lockfile_dependencies"
down_revision = "0002_scheduled_runs"
branch_labels = None
depends_on = None

_NEW_TABLES = ("dependency_changes", "dependency_snapshots")
_LOCKFILE_COLUMNS = (
    "max_lockfile_packages",
    "max_lockfile_lines",
    "max_lockfile_size_mb",
)


def _columns(bind: object, table: str) -> set[str]:
    inspector = inspect(bind)
    if table not in inspector.get_table_names():
        return set()
    return {column["name"] for column in inspector.get_columns(table)}


def _checks(bind: object, table: str) -> set[str]:
    inspector = inspect(bind)
    if table not in inspector.get_table_names():
        return set()
    return {constraint["name"] for constraint in inspector.get_check_constraints(table)}


def upgrade() -> None:
    # Metadata create_all is idempotent for tables, and the column checks make
    # the migration safe on databases created by the metadata-based 0001.
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)
    existing = _columns(bind, "guardrail_snapshots")
    missing = [name for name in _LOCKFILE_COLUMNS if name not in existing]
    if missing:
        with op.batch_alter_table("guardrail_snapshots") as batch:
            for name in missing:
                batch.add_column(sa.Column(name, sa.Integer(), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    for name in _NEW_TABLES:
        table = Base.metadata.tables.get(name)
        if table is not None:
            table.drop(bind, checkfirst=True)
    existing = _columns(bind, "guardrail_snapshots")
    present = [name for name in _LOCKFILE_COLUMNS if name in existing]
    checks = _checks(bind, "guardrail_snapshots")
    to_drop = [
        name
        for name in (
            "ck_guardrail_lockfile_packages",
            "ck_guardrail_lockfile_lines",
            "ck_guardrail_lockfile_size",
        )
        if name in checks
    ]
    if present or to_drop:
        with op.batch_alter_table("guardrail_snapshots") as batch:
            for name in to_drop:
                batch.drop_constraint(name, type_="check")
            for name in present:
                batch.drop_column(name)
