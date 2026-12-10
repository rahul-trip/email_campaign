"""Each call records the key it used and skipped, and a model call its model and tokens.

``key_slot`` is the console slot of the vendor key behind the call (the last key a pool tried);
``key_skipped`` lists the slots a pool passed over as refused (a key's refusal trend);
``model``, ``tokens_in`` and ``tokens_out`` describe a model call. All are NULL for a cache hit,
the lead directory, a free service, or a call made before this migration. None holds personal
data, so erasure is unaffected.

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
        batch.add_column(sa.Column("key_skipped", sa.String(100), nullable=True))
        batch.add_column(sa.Column("model", sa.String(200), nullable=True))
        batch.add_column(sa.Column("tokens_in", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("tokens_out", sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("provider_calls") as batch:
        for column in ("tokens_out", "tokens_in", "model", "key_skipped", "key_slot"):
            batch.drop_column(column)
