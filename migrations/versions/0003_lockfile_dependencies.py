"""lockfile-aware dependency upgrades

Revision ID: 0003_lockfile_dependencies
Revises: 0002_scheduled_runs
Create Date: 2026-12-04

"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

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


def upgrade() -> None:
    # New tables come from SQLAlchemy metadata so CHECK constraints and indexes
    # stay defined in one place. create_all only creates missing tables.
    Base.metadata.create_all(bind=op.get_bind())
    with op.batch_alter_table("guardrail_snapshots") as batch:
        for name in _LOCKFILE_COLUMNS:
            batch.add_column(sa.Column(name, sa.Integer(), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    for name in _NEW_TABLES:
        table = Base.metadata.tables.get(name)
        if table is not None:
            table.drop(bind, checkfirst=True)
    with op.batch_alter_table("guardrail_snapshots") as batch:
        for name in _LOCKFILE_COLUMNS:
            batch.drop_column(name)
