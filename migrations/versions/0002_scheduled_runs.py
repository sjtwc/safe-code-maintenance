"""scheduled multi-repository runs

Revision ID: 0002_scheduled_runs
Revises: 0001_initial
Create Date: 2026-12-03

"""

from __future__ import annotations

from alembic import op

from scm_agent.adapters.persistence.models import Base

revision = "0002_scheduled_runs"
down_revision = "0001_initial"
branch_labels = None
depends_on = None

_NEW_TABLES = (
    "scheduler_leases",
    "automation_audit_events",
    "batch_items",
    "scheduled_batches",
    "schedules",
    "repository_group_members",
    "repository_groups",
)


def upgrade() -> None:
    # The scheduling schema is defined once in SQLAlchemy metadata, including
    # partial indexes and CHECK constraints. create_all only creates missing
    # tables, so the existing run tables are untouched.
    Base.metadata.create_all(bind=op.get_bind())


def downgrade() -> None:
    bind = op.get_bind()
    for name in _NEW_TABLES:
        table = Base.metadata.tables.get(name)
        if table is not None:
            table.drop(bind, checkfirst=True)
