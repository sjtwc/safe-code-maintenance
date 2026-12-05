"""dry-run analysis mode

Revision ID: 0004_dry_run_mode
Revises: 0003_lockfile_dependencies
Create Date: 2026-12-05

"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

from scm_agent.adapters.persistence.models import Base

revision = "0004_dry_run_mode"
down_revision = "0003_lockfile_dependencies"
branch_labels = None
depends_on = None

_NEW_TABLES = ("dry_run_reports",)
_RUN_COLUMNS = ("mode", "analysis_outcome")
_SCHEDULE_COLUMNS = ("mode",)
_BATCH_COLUMNS = (
    "mode",
    "analyzed_count",
    "no_candidate_count",
    "guardrail_blocked_count",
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


def _add_missing(bind: object, table: str, columns: tuple[tuple[str, object], ...]) -> None:
    existing = _columns(bind, table)
    missing = [(name, column) for name, column in columns if name not in existing]
    if missing:
        with op.batch_alter_table(table) as batch:
            for _name, column in missing:
                batch.add_column(column)


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)
    _add_missing(
        bind,
        "runs",
        (
            ("mode", sa.Column("mode", sa.String(16), nullable=False, server_default="real")),
            ("analysis_outcome", sa.Column("analysis_outcome", sa.String(40), nullable=True)),
        ),
    )
    _add_missing(
        bind,
        "schedules",
        (("mode", sa.Column("mode", sa.String(16), nullable=False, server_default="real")),),
    )
    _add_missing(
        bind,
        "scheduled_batches",
        (
            ("mode", sa.Column("mode", sa.String(16), nullable=False, server_default="real")),
            (
                "analyzed_count",
                sa.Column("analyzed_count", sa.Integer(), nullable=False, server_default="0"),
            ),
            (
                "no_candidate_count",
                sa.Column("no_candidate_count", sa.Integer(), nullable=False, server_default="0"),
            ),
            (
                "guardrail_blocked_count",
                sa.Column(
                    "guardrail_blocked_count",
                    sa.Integer(),
                    nullable=False,
                    server_default="0",
                ),
            ),
        ),
    )


def downgrade() -> None:
    bind = op.get_bind()
    for name in _NEW_TABLES:
        table = Base.metadata.tables.get(name)
        if table is not None:
            table.drop(bind, checkfirst=True)
    constrained = {
        "scheduled_batches": ("ck_batch_counts", "ck_batch_mode"),
        "schedules": ("ck_schedule_mode",),
        "runs": ("ck_run_analysis_outcome", "ck_run_mode"),
    }
    for table, names in (
        ("scheduled_batches", _BATCH_COLUMNS),
        ("schedules", _SCHEDULE_COLUMNS),
        ("runs", _RUN_COLUMNS),
    ):
        existing = _columns(bind, table)
        present = [name for name in reversed(names) if name in existing]
        checks = _checks(bind, table)
        to_drop = [name for name in constrained[table] if name in checks]
        if present or to_drop:
            with op.batch_alter_table(table) as batch:
                for name in to_drop:
                    batch.drop_constraint(name, type_="check")
                for name in present:
                    batch.drop_column(name)
