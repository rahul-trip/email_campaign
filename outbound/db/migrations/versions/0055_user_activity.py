# [hydrogen] Add user_activity table and marketing/attribution columns on users.
"""User activity log plus marketing opt-in and first-touch attribution on users.

``user_activity`` is a platform-level table (no row-level security) used for the admin
activity feed and marketing lifecycle segmentation.

Revision ID: 0055
Revises: 0054
Create Date: 2026-12-07
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0055"
down_revision: str | None = "0054"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

WHEN = sa.DateTime(timezone=True)
JSON = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")
WORKSPACE_KINDS = "'seller', 'job_seeker'"
ACTIVITY_CATEGORIES = (
    "'auth', 'account', 'onboarding', 'discovery', 'review', "
    "'outreach', 'integrations', 'mcp', 'billing', 'admin'"
)
ACTIVITY_CHANNELS = "'web', 'mcp', 'api', 'cli', 'webhook', 'system'"


def upgrade() -> None:
    op.create_table(
        "user_activity",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("occurred_at", WHEN, nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=True),
        sa.Column("workspace_id", sa.String(length=36), nullable=True),
        sa.Column("workspace_kind", sa.String(length=40), nullable=True),
        sa.Column("actor_role", sa.String(length=30), nullable=True),
        sa.Column("category", sa.String(length=40), nullable=False),
        sa.Column("event", sa.String(length=80), nullable=False),
        sa.Column("channel", sa.String(length=40), nullable=False),
        sa.Column("properties", JSON, nullable=False),
        sa.CheckConstraint(
            f"workspace_kind IN ({WORKSPACE_KINDS})",
            name=op.f("ck_user_activity_workspace_kind"),
        ),
        sa.CheckConstraint(
            f"category IN ({ACTIVITY_CATEGORIES})",
            name=op.f("ck_user_activity_activity_category"),
        ),
        sa.CheckConstraint(
            f"channel IN ({ACTIVITY_CHANNELS})",
            name=op.f("ck_user_activity_activity_channel"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_activity")),
    )
    op.create_index("ix_user_activity_occurred", "user_activity", ["occurred_at"])
    op.create_index("ix_user_activity_user_time", "user_activity", ["user_id", "occurred_at"])
    op.create_index(
        "ix_user_activity_workspace_time", "user_activity", ["workspace_id", "occurred_at"]
    )
    op.create_index("ix_user_activity_event_time", "user_activity", ["event", "occurred_at"])

    with op.batch_alter_table("users") as batch:
        batch.add_column(
            sa.Column(
                "marketing_opt_in",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )
        batch.add_column(sa.Column("marketing_updated_at", WHEN, nullable=True))
        batch.add_column(sa.Column("attribution", JSON, nullable=True))

    if op.get_bind().dialect.name == "postgresql":
        op.execute(
            "DO $$ BEGIN "
            "IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'outbound_app') THEN "
            "GRANT SELECT, INSERT, UPDATE, DELETE ON user_activity TO outbound_app; "
            "END IF; "
            "IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'outbound_platform') THEN "
            "GRANT SELECT, INSERT, UPDATE, DELETE ON user_activity TO outbound_platform; "
            "END IF; "
            "END $$"
        )


def downgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.drop_column("attribution")
        batch.drop_column("marketing_updated_at")
        batch.drop_column("marketing_opt_in")
    op.drop_index("ix_user_activity_event_time", table_name="user_activity")
    op.drop_index("ix_user_activity_workspace_time", table_name="user_activity")
    op.drop_index("ix_user_activity_user_time", table_name="user_activity")
    op.drop_index("ix_user_activity_occurred", table_name="user_activity")
    op.drop_table("user_activity")
