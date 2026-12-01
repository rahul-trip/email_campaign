"""Read-only MCP tokens, and a cap on open OAuth sign-ins.

``api_tokens.read_only``: a token that may only read; the MCP server refuses its three actions.
A person chooses it when making a personal token, or on the consent page when a chat app signs
in by OAuth (``oauth_grants.read_only``, inherited by the tokens issued from that sign-in and
by every refresh). Existing tokens and sign-ins keep full access (false).

Revision ID: 0034
Revises: 0033
Create Date: 2026-12-01
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0034"
down_revision: str | None = "0033"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("api_tokens", "oauth_grants")


def upgrade() -> None:
    for table in TABLES:
        with op.batch_alter_table(table) as batch:
            batch.add_column(
                sa.Column("read_only", sa.Boolean(), nullable=False, server_default=sa.false())
            )


def downgrade() -> None:
    for table in TABLES:
        with op.batch_alter_table(table) as batch:
            batch.drop_column("read_only")
