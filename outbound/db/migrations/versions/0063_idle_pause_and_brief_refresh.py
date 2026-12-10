"""When a workspace was last used, and which profile a brief was drafted from.

``workspaces.last_used_at`` is stamped (at most once an hour) when a person uses the workspace
through the web app or an MCP tool; automatic discovery pauses when it is six days old. Existing
workspaces start at the migration time, so none pauses the moment this ships.
``campaigns.brief_profile_stamp`` is the ``profile_stamp`` of the sender profile the brief was
last drafted from, and ``brief_refresh_dismissed`` the stamp for which a person dismissed the
"your profile changed" suggestion. Neither holds personal data.

Revision ID: 0063
Revises: 0062
Create Date: 2026-12-11
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0063"
down_revision: str | None = "0062"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("workspaces") as batch:
        batch.add_column(sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True))
    op.execute(sa.text("UPDATE workspaces SET last_used_at = CURRENT_TIMESTAMP"))
    with op.batch_alter_table("campaigns") as batch:
        batch.add_column(sa.Column("brief_profile_stamp", sa.String(16), nullable=True))
        batch.add_column(sa.Column("brief_refresh_dismissed", sa.String(16), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("campaigns") as batch:
        batch.drop_column("brief_refresh_dismissed")
        batch.drop_column("brief_profile_stamp")
    with op.batch_alter_table("workspaces") as batch:
        batch.drop_column("last_used_at")
