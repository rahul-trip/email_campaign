"""The directory keeps what runs found about a company itself.

``directory_companies.details`` (JSON, nullable) holds the job board and careers page a run
found, newest observation winning. The table is a platform table the app role may only read, so
no grant changes.

Revision ID: 0051
Revises: 0050
Create Date: 2026-12-04
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0051"
down_revision: str | None = "0050"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    with op.batch_alter_table("directory_companies") as batch:
        batch.add_column(sa.Column("details", JSON, nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("directory_companies") as batch:
        batch.drop_column("details")
