"""How many of a company's open roles match a job seeker (phase 6j, step S5b).

``companies.matching_roles`` is the number of open roles research or a re-check found that match
what the person looks for. ``NULL`` means the roles were never read (and is what every seller's
company keeps), ``0`` means they were read and none match. The list itself is in
``companies.research``. The column is nullable and has no default, so code from before this
migration keeps working against it.

Revision ID: 0047
Revises: 0046
Create Date: 2026-12-03
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0047"
down_revision: str | None = "0046"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("companies") as batch:
        batch.add_column(sa.Column("matching_roles", sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("companies") as batch:
        batch.drop_column("matching_roles")
