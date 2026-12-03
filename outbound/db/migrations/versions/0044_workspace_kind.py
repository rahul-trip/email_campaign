"""Every workspace has a kind, fixed when it is made (phase 6j).

``workspaces.kind`` is ``seller`` or ``job_seeker``. The server default stays: during a deploy
or after a rollback, code that does not know the column still inserts rows without it.

Revision ID: 0044
Revises: 0043
Create Date: 2026-12-03
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0044"
down_revision: str | None = "0043"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("workspaces") as batch:
        batch.add_column(
            sa.Column("kind", sa.String(length=40), nullable=False, server_default="seller")
        )
        batch.create_check_constraint(
            op.f("ck_workspaces_kind"), "kind IN ('seller', 'job_seeker')"
        )


def downgrade() -> None:
    with op.batch_alter_table("workspaces") as batch:
        batch.drop_constraint(op.f("ck_workspaces_kind"), type_="check")
        batch.drop_column("kind")
