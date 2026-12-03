"""What a job seeker gave to describe themselves (phase 6j).

``candidate_sources`` holds, for a job-seeker workspace, up to one row for each of résumé,
website, LinkedIn and GitHub: the link or file name, the text read from it (never the uploaded
file), GitHub's structured facts, when it was read and, if it could not be, why. A tenant table
with row-level security like the others.

Revision ID: 0045
Revises: 0044
Create Date: 2026-12-03
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0045"
down_revision: str | None = "0044"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

WHEN = sa.DateTime(timezone=True)
JSON = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")
APP, PLATFORM = "outbound_app", "outbound_platform"
KEY = "current_setting('app.workspace_id', true)"
KINDS = "'resume', 'website', 'linkedin', 'github'"


def upgrade() -> None:
    op.create_table(
        "candidate_sources",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=False),
        sa.Column("kind", sa.String(length=40), nullable=False),
        sa.Column("url", sa.String(length=500), nullable=True),
        sa.Column("filename", sa.String(length=300), nullable=True),
        sa.Column("text", sa.Text(), nullable=True),
        sa.Column("facts", JSON, nullable=False),
        sa.Column("read_at", WHEN, nullable=True),
        sa.Column("error", sa.String(length=300), nullable=True),
        sa.Column("created_at", WHEN, nullable=False),
        sa.Column("updated_at", WHEN, nullable=False),
        sa.CheckConstraint(
            f"kind IN ({KINDS})", name=op.f("ck_candidate_sources_candidate_source_kind")
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspaces.id"],
            name=op.f("fk_candidate_sources_workspace_id_workspaces"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_candidate_sources")),
        sa.UniqueConstraint(
            "workspace_id", "kind", name=op.f("uq_candidate_sources_workspace_id_kind")
        ),
    )
    op.create_index(
        op.f("ix_candidate_sources_workspace_id"), "candidate_sources", ["workspace_id"]
    )
    if op.get_bind().dialect.name == "postgresql":
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON candidate_sources TO {APP}")
        op.execute(f"GRANT SELECT ON candidate_sources TO {PLATFORM}")
        op.execute("ALTER TABLE candidate_sources ENABLE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_rows ON candidate_sources FOR ALL TO {APP} "
            f"USING (workspace_id = {KEY}) WITH CHECK (workspace_id = {KEY})"
        )
        op.execute(
            f"CREATE POLICY platform_read ON candidate_sources FOR SELECT TO {PLATFORM} "
            "USING (true)"
        )


def downgrade() -> None:
    op.drop_index(op.f("ix_candidate_sources_workspace_id"), table_name="candidate_sources")
    op.drop_table("candidate_sources")
