"""What came of each company, for a job seeker.

``lead_outcomes`` holds, for a company, what the person recorded: they replied, an interview was
set up, not hiring in the person's country, or a no, and who set it. It is a note for the person;
the engine never reads it and nothing is sent. One row per company, apart from ``companies`` so
recording it never bumps the lead's ``row_version`` while the engine works on it. A tenant table
with row-level security like the others.

Revision ID: 0049
Revises: 0048
Create Date: 2026-12-03
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0049"
down_revision: str | None = "0048"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

WHEN = sa.DateTime(timezone=True)
APP, PLATFORM = "outbound_app", "outbound_platform"
KEY = "current_setting('app.workspace_id', true)"
OUTCOMES = "'replied', 'interview', 'not_here', 'no'"


def upgrade() -> None:
    op.create_table(
        "lead_outcomes",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=False),
        sa.Column("company_id", sa.String(length=36), nullable=False),
        sa.Column("outcome", sa.String(length=40), nullable=False),
        sa.Column("set_by", sa.String(length=100), nullable=False),
        sa.Column("created_at", WHEN, nullable=False),
        sa.Column("updated_at", WHEN, nullable=False),
        sa.CheckConstraint(f"outcome IN ({OUTCOMES})", name=op.f("ck_lead_outcomes_lead_outcome")),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspaces.id"],
            name=op.f("fk_lead_outcomes_workspace_id_workspaces"),
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "company_id"],
            ["companies.workspace_id", "companies.id"],
            name=op.f("fk_lead_outcomes_company_id_companies"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lead_outcomes")),
        sa.UniqueConstraint(
            "workspace_id", "company_id", name=op.f("uq_lead_outcomes_workspace_id_company_id")
        ),
    )
    op.create_index(op.f("ix_lead_outcomes_workspace_id"), "lead_outcomes", ["workspace_id"])
    if op.get_bind().dialect.name == "postgresql":
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON lead_outcomes TO {APP}")
        op.execute(f"GRANT SELECT ON lead_outcomes TO {PLATFORM}")
        op.execute("ALTER TABLE lead_outcomes ENABLE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_rows ON lead_outcomes FOR ALL TO {APP} "
            f"USING (workspace_id = {KEY}) WITH CHECK (workspace_id = {KEY})"
        )
        op.execute(
            f"CREATE POLICY platform_read ON lead_outcomes FOR SELECT TO {PLATFORM} USING (true)"
        )


def downgrade() -> None:
    op.drop_index(op.f("ix_lead_outcomes_workspace_id"), table_name="lead_outcomes")
    op.drop_table("lead_outcomes")
