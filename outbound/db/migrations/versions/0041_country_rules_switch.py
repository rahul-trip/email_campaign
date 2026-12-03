"""The platform's staff can switch a workspace's country rules on or off (ADR 0044).

``workspaces.country_rules`` is ``on`` or ``off``; null means the platform setting
``country_rules_enabled`` applies, which is off unless staff switch it on.

Revision ID: 0041
Revises: 0040
Create Date: 2026-12-02
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0041"
down_revision: str | None = "0040"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("workspaces") as batch:
        batch.add_column(sa.Column("country_rules", sa.String(length=40), nullable=True))
        batch.create_check_constraint(
            op.f("ck_workspaces_country_rules"), "country_rules IN ('on', 'off')"
        )


def downgrade() -> None:
    with op.batch_alter_table("workspaces") as batch:
        batch.drop_constraint(op.f("ck_workspaces_country_rules"), type_="check")
        batch.drop_column("country_rules")
