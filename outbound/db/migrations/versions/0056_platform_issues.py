# [hydrogen] Add platform_issues for the admin notice board.
"""Grouped internal platform issues (a reply cut off, a reply in the wrong shape).

Platform-level table, no row-level security. Holds counts and names of a model and a step,
never prompt or reply text.

Revision ID: 0056
Revises: 0055
Create Date: 2026-12-09
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0056"
down_revision: str | None = "0055"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

WHEN = sa.DateTime(timezone=True)
ISSUE_KINDS = "'reply_cut_off', 'reply_misshaped'"


def upgrade() -> None:
    op.create_table(
        "platform_issues",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("issue_key", sa.String(length=300), nullable=False),
        sa.Column("kind", sa.String(length=40), nullable=False),
        sa.Column("model", sa.String(length=200), nullable=False),
        sa.Column("step", sa.String(length=80), nullable=False),
        sa.Column("max_tokens", sa.Integer(), nullable=True),
        sa.Column("workspace_id", sa.String(length=36), nullable=True),
        sa.Column("count", sa.Integer(), nullable=False),
        sa.Column("first_at", WHEN, nullable=False),
        sa.Column("last_at", WHEN, nullable=False),
        sa.Column("dismissed_at", WHEN, nullable=True),
        sa.Column("dismissed_by", sa.String(length=36), nullable=True),
        sa.CheckConstraint(f"kind IN ({ISSUE_KINDS})", name=op.f("ck_platform_issues_issue_kind")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_platform_issues")),
    )
    op.create_index("uq_platform_issues_key", "platform_issues", ["issue_key"], unique=True)
    if op.get_bind().dialect.name == "postgresql":
        op.execute(
            "DO $$ BEGIN "
            "IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'outbound_app') THEN "
            "GRANT SELECT, INSERT, UPDATE, DELETE ON platform_issues TO outbound_app; "
            "END IF; "
            "IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'outbound_platform') THEN "
            "GRANT SELECT, INSERT, UPDATE, DELETE ON platform_issues TO outbound_platform; "
            "END IF; "
            "END $$"
        )


def downgrade() -> None:
    op.drop_index("uq_platform_issues_key", table_name="platform_issues")
    op.drop_table("platform_issues")
