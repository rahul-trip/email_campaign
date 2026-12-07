"""A token purpose for signing in by an emailed link (ADR 0050).

Revision ID: 0054
Revises: 0053
Create Date: 2026-12-07
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0054"
down_revision: str | None = "0053"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NAME = "ck_auth_tokens_auth_token_purpose"


def _set(values: str) -> None:
    with op.batch_alter_table("auth_tokens") as batch:
        batch.drop_constraint(op.f(NAME), type_="check")
        batch.create_check_constraint(op.f(NAME), sa.text(f"purpose IN ({values})"))


def upgrade() -> None:
    _set("'invite', 'reset', 'remove_data', 'sign_in'")


def downgrade() -> None:
    op.execute("DELETE FROM auth_tokens WHERE purpose = 'sign_in'")
    _set("'invite', 'reset', 'remove_data'")
