"""onboarding diagnostics mode

Revision ID: 0005_onboarding_diagnostics
Revises: 0004_dry_run_mode
Create Date: 2026-12-10

"""

from __future__ import annotations

from alembic import op

from scm_agent.adapters.persistence.models import Base

revision = "0005_onboarding_diagnostics"
down_revision = "0004_dry_run_mode"
branch_labels = None
depends_on = None

_NEW_TABLES = ("diagnostic_audit_events", "diagnostic_runs")


def upgrade() -> None:
    # The 0001 migration derives schema from current metadata, so fresh
    # databases already contain these tables. create_all is idempotent for
    # tables and makes this migration safe on both fresh and upgraded stores.
    Base.metadata.create_all(bind=op.get_bind())


def downgrade() -> None:
    bind = op.get_bind()
    for name in _NEW_TABLES:
        table = Base.metadata.tables.get(name)
        if table is not None:
            table.drop(bind, checkfirst=True)
