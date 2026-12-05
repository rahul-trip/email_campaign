"""Discovery candidates keep the open roles a source confirmed at them (role-first discovery).

``discovery_candidates.roles`` (JSON list, default empty) holds each confirmed role with its own
posting link and the board it was read from, so a role is listed for a job seeker even when its
company never becomes a lead.

Revision ID: 0052
Revises: 0051
Create Date: 2026-12-04
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0052"
down_revision: str | None = "0051"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    with op.batch_alter_table("discovery_candidates") as batch:
        batch.add_column(sa.Column("roles", JSON, nullable=False, server_default=sa.text("'[]'")))


def downgrade() -> None:
    with op.batch_alter_table("discovery_candidates") as batch:
        batch.drop_column("roles")
