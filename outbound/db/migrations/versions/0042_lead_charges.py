"""A flat price per lead instead of per call (ADR 0045).

``lead_charges`` holds the two parts of a lead's price: ``researched`` (4 AI credits) when its
research is done, ``reached`` (6 more) when it first gets an email draft or a LinkedIn message.
Each part is charged once per lead, ever, so the pair (workspace, lead, part) is unique. The lead
is not a foreign key: deleting a lead does not give its credits back. Calls keep recording what
they cost the platform; from this release they use no credits, and earlier rows keep theirs.

A tenant table with row-level security like the others; the app may only read and add rows.

Follows the staff switch for country rules (0041).

Revision ID: 0042
Revises: 0041
Create Date: 2026-12-02
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0042"
down_revision: str | None = "0041"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

WHEN = sa.DateTime(timezone=True)
APP, PLATFORM = "outbound_app", "outbound_platform"
KEY = "current_setting('app.workspace_id', true)"
PARTS = "'researched', 'reached'"


def upgrade() -> None:
    op.create_table(
        "lead_charges",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=False),
        sa.Column("company_id", sa.String(length=36), nullable=False),
        sa.Column("part", sa.String(length=40), nullable=False),
        sa.Column("credits_milli", sa.BigInteger(), nullable=False),
        sa.Column("run_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", WHEN, nullable=False),
        sa.CheckConstraint(f"part IN ({PARTS})", name=op.f("ck_lead_charges_lead_charge_part")),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspaces.id"],
            name=op.f("fk_lead_charges_workspace_id_workspaces"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lead_charges")),
        sa.UniqueConstraint(
            "workspace_id",
            "company_id",
            "part",
            name=op.f("uq_lead_charges_workspace_id_company_id_part"),
        ),
    )
    op.create_index(op.f("ix_lead_charges_workspace_id"), "lead_charges", ["workspace_id"])
    op.create_index("ix_lead_charges_period", "lead_charges", ["workspace_id", "created_at"])
    op.create_index("ix_lead_charges_run_id", "lead_charges", ["run_id"])
    if op.get_bind().dialect.name == "postgresql":
        op.execute(f"GRANT SELECT, INSERT ON lead_charges TO {APP}")
        op.execute(f"GRANT SELECT ON lead_charges TO {PLATFORM}")
        op.execute("ALTER TABLE lead_charges ENABLE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_rows ON lead_charges FOR ALL TO {APP} "
            f"USING (workspace_id = {KEY}) WITH CHECK (workspace_id = {KEY})"
        )
        op.execute(
            f"CREATE POLICY platform_read ON lead_charges FOR SELECT TO {PLATFORM} USING (true)"
        )


def downgrade() -> None:
    op.drop_index("ix_lead_charges_run_id", table_name="lead_charges")
    op.drop_index("ix_lead_charges_period", table_name="lead_charges")
    op.drop_index(op.f("ix_lead_charges_workspace_id"), table_name="lead_charges")
    op.drop_table("lead_charges")
