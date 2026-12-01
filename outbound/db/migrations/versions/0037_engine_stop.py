"""A workspace's engine can be stopped and started.

``workspaces.engine_stop`` says who stopped the workspace's automatic work: ``workspace`` (one
of its admins; any of them may start it again) or ``platform`` (the platform's staff; only they
may). Null means it runs. While stopped, the worker does no automatic lead work, retries or
discovery for the workspace; runs a person starts still run, and the mailbox upkeep (Sent sync,
opt-outs and bounces) goes on. ``engine_stopped_at`` and ``engine_stopped_by`` (a user id) say
when and who.

Revision ID: 0037
Revises: 0036
Create Date: 2026-12-01
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0037"
down_revision: str | None = "0036"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("workspaces") as batch:
        batch.add_column(sa.Column("engine_stop", sa.String(length=40), nullable=True))
        batch.add_column(sa.Column("engine_stopped_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("engine_stopped_by", sa.String(length=36), nullable=True))
        batch.create_check_constraint(
            op.f("ck_workspaces_engine_stop"), "engine_stop IN ('workspace', 'platform')"
        )


def downgrade() -> None:
    with op.batch_alter_table("workspaces") as batch:
        batch.drop_constraint(op.f("ck_workspaces_engine_stop"), type_="check")
        batch.drop_column("engine_stopped_by")
        batch.drop_column("engine_stopped_at")
        batch.drop_column("engine_stop")
