"""A person's own next step for each lead.

``lead_plans`` holds, for a lead, what a person decided to do next: approve its email, send the
LinkedIn message, add a person, retry, wait or skip, with a note and an optional date (\"skip
until 1 March\"), and who set it. It is a note for the person and their team, set from the
lead page or a chat app; the engine never reads it. One row per lead, apart from
``companies`` so setting it never bumps the lead's ``row_version`` while the engine works on
it. A tenant table with row-level security like the others.

Revision ID: 0039
Revises: 0038
Create Date: 2026-12-02
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0039"
down_revision: str | None = "0038"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

WHEN = sa.DateTime(timezone=True)
APP, PLATFORM = "outbound_app", "outbound_platform"
KEY = "current_setting('app.workspace_id', true)"
CHOICES = "'approve', 'linkedin', 'add_person', 'retry', 'wait', 'skip'"


def upgrade() -> None:
    op.create_table(
        "lead_plans",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=False),
        sa.Column("company_id", sa.String(length=36), nullable=False),
        sa.Column("choice", sa.String(length=40), nullable=False),
        sa.Column("note", sa.Text(), server_default="", nullable=False),
        sa.Column("until", WHEN, nullable=True),
        sa.Column("set_by", sa.String(length=100), nullable=False),
        sa.Column("created_at", WHEN, nullable=False),
        sa.Column("updated_at", WHEN, nullable=False),
        sa.CheckConstraint(f"choice IN ({CHOICES})", name=op.f("ck_lead_plans_plan_choice")),
        sa.ForeignKeyConstraint(
            ["workspace_id"], ["workspaces.id"], name=op.f("fk_lead_plans_workspace_id_workspaces")
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "company_id"],
            ["companies.workspace_id", "companies.id"],
            name=op.f("fk_lead_plans_company_id_companies"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lead_plans")),
        sa.UniqueConstraint(
            "workspace_id", "company_id", name=op.f("uq_lead_plans_workspace_id_company_id")
        ),
    )
    op.create_index(op.f("ix_lead_plans_workspace_id"), "lead_plans", ["workspace_id"])
    if op.get_bind().dialect.name == "postgresql":
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON lead_plans TO {APP}")
        op.execute(f"GRANT SELECT ON lead_plans TO {PLATFORM}")
        op.execute("ALTER TABLE lead_plans ENABLE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_rows ON lead_plans FOR ALL TO {APP} "
            f"USING (workspace_id = {KEY}) WITH CHECK (workspace_id = {KEY})"
        )
        op.execute(
            f"CREATE POLICY platform_read ON lead_plans FOR SELECT TO {PLATFORM} USING (true)"
        )


def downgrade() -> None:
    op.drop_index(op.f("ix_lead_plans_workspace_id"), table_name="lead_plans")
    op.drop_table("lead_plans")
