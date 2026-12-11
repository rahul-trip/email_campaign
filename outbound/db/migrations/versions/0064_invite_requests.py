"""Requests for an invitation, made on the public page (a platform table).

``invite_requests`` has no workspace and no row-level security. It holds the address and name
the person gave, so staff delete a decided request 90 days after the decision. At most one
request per address is open.

Revision ID: 0064
Revises: 0063
Create Date: 2026-12-11
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0064"
down_revision: str | None = "0063"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

WHEN = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "invite_requests",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("kind", sa.String(length=40), nullable=False),
        sa.Column("website", sa.String(length=300), nullable=True),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("dismiss_reason", sa.String(length=300), nullable=True),
        sa.Column("created_at", WHEN, nullable=False),
        sa.Column("decided_at", WHEN, nullable=True),
        sa.Column("decided_by", sa.String(length=36), nullable=True),
        sa.CheckConstraint(
            "kind IN ('seller', 'job_seeker')", name=op.f("ck_invite_requests_invite_request_kind")
        ),
        sa.CheckConstraint(
            "status IN ('open', 'approved', 'dismissed')",
            name=op.f("ck_invite_requests_invite_request_status"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_invite_requests")),
    )
    op.create_index(
        "uq_invite_requests_open",
        "invite_requests",
        ["email"],
        unique=True,
        sqlite_where=sa.text("status = 'open'"),
        postgresql_where=sa.text("status = 'open'"),
    )
    if op.get_bind().dialect.name == "postgresql":
        op.execute(
            "DO $$ BEGIN "
            "IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'outbound_app') THEN "
            "GRANT SELECT, INSERT, UPDATE, DELETE ON invite_requests TO outbound_app; "
            "END IF; "
            "IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'outbound_platform') THEN "
            "GRANT SELECT, INSERT, UPDATE, DELETE ON invite_requests TO outbound_platform; "
            "END IF; "
            "END $$"
        )


def downgrade() -> None:
    op.drop_index("uq_invite_requests_open", table_name="invite_requests")
    op.drop_table("invite_requests")
