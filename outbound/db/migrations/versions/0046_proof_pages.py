"""A job seeker's public proof-of-work page for each company (phase 6j, step S4).

``proof_pages`` holds, for a job-seeker workspace, one page per company: why this engineer fits
that company. Its ``token`` is the secret in the public address ``/p/{workspace slug}/{token}``
and is unique across every workspace. ``state`` is draft (written, beside the note), published
(the person approved the note that links it) or withdrawn (taken down for good). ``views`` counts
public reads and nothing else about the reader. A tenant table with row-level security like the
others; the page of a deleted lead goes with it.

Revision ID: 0046
Revises: 0045
Create Date: 2026-12-03
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0046"
down_revision: str | None = "0045"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

WHEN = sa.DateTime(timezone=True)
JSON = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")
APP, PLATFORM = "outbound_app", "outbound_platform"
KEY = "current_setting('app.workspace_id', true)"
STATES = "'draft', 'published', 'withdrawn'"


def upgrade() -> None:
    op.create_table(
        "proof_pages",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=False),
        sa.Column("company_id", sa.String(length=36), nullable=False),
        sa.Column("token", sa.String(length=64), nullable=False),
        sa.Column("content", JSON, nullable=False),
        sa.Column("state", sa.String(length=40), nullable=False),
        sa.Column("views", sa.Integer(), server_default="0", nullable=False),
        sa.Column("published_at", WHEN, nullable=True),
        sa.Column("withdrawn_at", WHEN, nullable=True),
        sa.Column("row_version", sa.Integer(), nullable=False),
        sa.Column("created_at", WHEN, nullable=False),
        sa.Column("updated_at", WHEN, nullable=False),
        sa.CheckConstraint(f"state IN ({STATES})", name=op.f("ck_proof_pages_proof_page_state")),
        sa.ForeignKeyConstraint(
            ["workspace_id"], ["workspaces.id"], name=op.f("fk_proof_pages_workspace_id_workspaces")
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "company_id"],
            ["companies.workspace_id", "companies.id"],
            name=op.f("fk_proof_pages_company_id_companies"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_proof_pages")),
        sa.UniqueConstraint(
            "workspace_id", "company_id", name=op.f("uq_proof_pages_workspace_id_company_id")
        ),
        sa.UniqueConstraint("token", name=op.f("uq_proof_pages_token")),
    )
    op.create_index(op.f("ix_proof_pages_workspace_id"), "proof_pages", ["workspace_id"])
    if op.get_bind().dialect.name == "postgresql":
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON proof_pages TO {APP}")
        op.execute(f"GRANT SELECT ON proof_pages TO {PLATFORM}")
        op.execute("ALTER TABLE proof_pages ENABLE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_rows ON proof_pages FOR ALL TO {APP} "
            f"USING (workspace_id = {KEY}) WITH CHECK (workspace_id = {KEY})"
        )
        op.execute(
            f"CREATE POLICY platform_read ON proof_pages FOR SELECT TO {PLATFORM} USING (true)"
        )


def downgrade() -> None:
    op.drop_index(op.f("ix_proof_pages_workspace_id"), table_name="proof_pages")
    op.drop_table("proof_pages")
