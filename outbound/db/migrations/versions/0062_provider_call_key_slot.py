"""Each vendor call records the key it used.

``provider_calls.key_slot`` is the console slot of the vendor key behind the call (the last key a
pool tried). NULL for a cache hit, the lead directory, a free service, or a call made before this
migration. It holds no personal data, so erasure is unaffected.

Revision ID: 0062
Revises: 0061
Create Date: 2026-12-11
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0062"
down_revision: str | None = "0061"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("provider_calls") as batch:
        batch.add_column(sa.Column("key_slot", sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("provider_calls") as batch:
        batch.drop_column("key_slot")
