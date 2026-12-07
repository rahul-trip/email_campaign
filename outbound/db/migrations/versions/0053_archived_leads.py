"""A person may archive a lead and restore it later (ADR 0049).

``companies.archived_at`` is when it was archived; ``NULL`` (every existing row) means it is not.
Archiving changes no status: an archived lead is left out of lists and counts and the engine does
not work on it. The column is nullable with no default, so code from before this migration keeps
working against it. Row-level security is per row, so the table's policy covers it.

Revision ID: 0053
Revises: 0052
Create Date: 2026-12-07
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0053"
down_revision: str | None = "0052"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("companies") as batch:
        batch.add_column(sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("companies") as batch:
        batch.drop_column("archived_at")
