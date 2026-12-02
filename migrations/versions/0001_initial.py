"""initial domain schema

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-02

"""

from __future__ import annotations

from alembic import op

from scm_agent.adapters.persistence.models import Base

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # The initial schema is defined once in SQLAlchemy metadata, including
    # partial indexes and CHECK constraints. Keeping the migration in sync
    # with metadata avoids drift during the first release.
    Base.metadata.create_all(bind=op.get_bind())


def downgrade() -> None:
    Base.metadata.drop_all(bind=op.get_bind())
