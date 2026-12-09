# [hydrogen] Add shared_call_cache for public vendor answers reused across workspaces.
"""A platform cache of public vendor answers (ADR 0055).

Platform-level table, no workspace_id and no row-level security. Holds a request's hash and the
public answer, never the request.

Revision ID: 0057
Revises: 0056
Create Date: 2026-12-09
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0057"
down_revision: str | None = "0056"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

WHEN = sa.DateTime(timezone=True)
JSON = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    op.create_table(
        "shared_call_cache",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("provider", sa.String(length=60), nullable=False),
        sa.Column("operation", sa.String(length=60), nullable=False),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column("response", JSON, nullable=False),
        sa.Column("created_at", WHEN, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_shared_call_cache")),
        sa.UniqueConstraint(
            "provider", "operation", "request_hash", name="uq_shared_call_cache_key"
        ),
    )
    if op.get_bind().dialect.name == "postgresql":
        op.execute(
            "DO $$ BEGIN "
            "IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'outbound_app') THEN "
            "GRANT SELECT, INSERT, UPDATE, DELETE ON shared_call_cache TO outbound_app; "
            "END IF; "
            "IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'outbound_platform') THEN "
            "GRANT SELECT, INSERT, UPDATE, DELETE ON shared_call_cache TO outbound_platform; "
            "END IF; "
            "END $$"
        )


def downgrade() -> None:
    op.drop_table("shared_call_cache")
