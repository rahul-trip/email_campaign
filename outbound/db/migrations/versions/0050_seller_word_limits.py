"""Sellers' saved email word limits follow the new defaults (message standards).

Data only, no schema change. New seller workspaces start at 50 to 90 words; workspaces made
before saved the old defaults, 120 and 200, at creation. A seller workspace whose settings hold
exactly both old values moves to 50 and 90. Any other values are a person's choice and stay, and
job seekers are untouched. Downgrade restores 120 and 200 only where a seller holds exactly 50
and 90.

Revision ID: 0050
Revises: 0049
Create Date: 2026-12-04
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0050"
down_revision: str | None = "0049"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")

workspaces = sa.table(
    "workspaces",
    sa.column("id", sa.String),
    sa.column("kind", sa.String),
    sa.column("settings", JSON),
)


def _move(before: tuple[int, int], after: tuple[int, int]) -> None:
    bind = op.get_bind()
    rows = bind.execute(
        sa.select(workspaces.c.id, workspaces.c.settings).where(workspaces.c.kind == "seller")
    ).all()
    for workspace_id, stored in rows:
        settings: Any = json.loads(stored) if isinstance(stored, str) else stored
        if not isinstance(settings, dict):
            continue
        low, high = settings.get("email_min_words"), settings.get("email_max_words")
        if (low, high) != before or isinstance(low, bool) or isinstance(high, bool):
            continue
        settings = {**settings, "email_min_words": after[0], "email_max_words": after[1]}
        bind.execute(
            sa.update(workspaces).where(workspaces.c.id == workspace_id).values(settings=settings)
        )


def upgrade() -> None:
    _move((120, 200), (50, 90))


def downgrade() -> None:
    _move((50, 90), (120, 200))
