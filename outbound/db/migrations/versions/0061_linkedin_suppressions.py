"""A LinkedIn profile can be suppressed.

A person who opted out with no email address was kept from being contacted again only by their
contact row. Emptying a workspace's leads (or deleting a lead) removed that row, so a later search
could find them and write a LinkedIn message. ``suppressions.kind`` gains ``linkedin`` (keyed on
the canonical profile address, hashed like the others); an opt-out writes one and research skips a
suppressed profile.

Revision ID: 0061
Revises: 0060
Create Date: 2026-12-10
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0061"
down_revision: str | None = "0060"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NAME = "ck_suppressions_suppression_kind"


def _set(values: str) -> None:
    with op.batch_alter_table("suppressions") as batch:
        batch.drop_constraint(op.f(NAME), type_="check")
        batch.create_check_constraint(op.f(NAME), sa.text(f"kind IN ({values})"))


def upgrade() -> None:
    _set("'email', 'domain', 'linkedin'")


def downgrade() -> None:
    op.execute("DELETE FROM suppressions WHERE kind = 'linkedin'")
    _set("'email', 'domain'")
