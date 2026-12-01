"""Chat apps known by a Client ID Metadata Document.

Under the MCP authorization spec of 2026-07-28 an app may identify itself by an https URL whose
JSON document is its registration, instead of registering. That URL is its client id, so the
client id columns grow from 36 or 64 characters to 255 (``oauth_clients.id``,
``oauth_grants.client_id``, ``api_tokens.client_id``), and ``oauth_clients.fetched_at`` records
when the document was last read (null for an app that registered itself).

Revision ID: 0036
Revises: 0035
Create Date: 2026-12-01
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0036"
down_revision: str | None = "0035"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

WIDE = sa.String(length=255)


def upgrade() -> None:
    postgres = op.get_bind().dialect.name == "postgresql"
    if postgres:  # the key and the column that refers to it change together
        op.drop_constraint("fk_oauth_grants_client_id_oauth_clients", "oauth_grants")
    with op.batch_alter_table("oauth_clients") as batch:
        batch.alter_column("id", existing_type=sa.String(length=36), type_=WIDE)
        batch.add_column(sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=True))
    with op.batch_alter_table("oauth_grants") as batch:
        batch.alter_column("client_id", existing_type=sa.String(length=36), type_=WIDE)
    with op.batch_alter_table("api_tokens") as batch:
        batch.alter_column("client_id", existing_type=sa.String(length=64), type_=WIDE)
    if postgres:
        op.create_foreign_key(
            "fk_oauth_grants_client_id_oauth_clients", "oauth_grants", "oauth_clients",
            ["client_id"], ["id"], ondelete="CASCADE",
        )  # fmt: skip


def downgrade() -> None:
    # Apps known by a document URL do not fit the old columns: they and their sign-ins go, and
    # their tokens are revoked by losing the client (they connect again).
    op.execute("DELETE FROM oauth_clients WHERE length(id) > 36")
    op.execute("UPDATE api_tokens SET client_id = NULL WHERE length(client_id) > 64")
    postgres = op.get_bind().dialect.name == "postgresql"
    if postgres:
        op.drop_constraint("fk_oauth_grants_client_id_oauth_clients", "oauth_grants")
    with op.batch_alter_table("api_tokens") as batch:
        batch.alter_column("client_id", existing_type=WIDE, type_=sa.String(length=64))
    with op.batch_alter_table("oauth_grants") as batch:
        batch.alter_column("client_id", existing_type=WIDE, type_=sa.String(length=36))
    with op.batch_alter_table("oauth_clients") as batch:
        batch.drop_column("fetched_at")
        batch.alter_column("id", existing_type=WIDE, type_=sa.String(length=36))
    if postgres:
        op.create_foreign_key(
            "fk_oauth_grants_client_id_oauth_clients", "oauth_grants", "oauth_clients",
            ["client_id"], ["id"], ondelete="CASCADE",
        )  # fmt: skip
