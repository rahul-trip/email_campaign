"""Keep every earlier version of what a person saved as their profile.

A save used to overwrite ``workspaces.sender_profile`` and a campaign's who-we-look-for part
(name, wanted titles, description, brief), and nothing else held what they said before.
``profile_versions`` appends what a save replaced (the newest 50 per workspace and kind stay), and
this migration also copies every workspace's current profile and every campaign's current part
in as the first version, so what people have saved today is backed up from the day it runs. A
tenant table with row-level security like the others; deleted with the workspace.

Revision ID: 0060
Revises: 0059
Create Date: 2026-12-10
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0060"
down_revision: str | None = "0059"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

WHEN = sa.DateTime(timezone=True)
APP, PLATFORM = "outbound_app", "outbound_platform"
JSON = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")
KEY = "current_setting('app.workspace_id', true)"
CAMPAIGN_FIELDS = ("name", "target_titles", "icp_description", "icp_brief")


def upgrade() -> None:
    table = op.create_table(
        "profile_versions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=False),
        sa.Column("kind", sa.String(length=40), nullable=False),
        sa.Column("campaign_id", sa.String(length=36), nullable=True),
        sa.Column("data", JSON, nullable=False),
        sa.Column("created_at", WHEN, nullable=False),
        sa.CheckConstraint(
            "kind IN ('sender_profile', 'campaign')",
            name=op.f("ck_profile_versions_profile_version_kind"),
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspaces.id"],
            name=op.f("fk_profile_versions_workspace_id_workspaces"),
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "campaign_id"],
            ["campaigns.workspace_id", "campaigns.id"],
            name=op.f("fk_profile_versions_campaign_id_campaigns"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_profile_versions")),
    )
    op.create_index(op.f("ix_profile_versions_workspace_id"), "profile_versions", ["workspace_id"])
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON profile_versions TO {APP}")
        op.execute(f"GRANT SELECT ON profile_versions TO {PLATFORM}")
        op.execute("ALTER TABLE profile_versions ENABLE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_rows ON profile_versions FOR ALL TO {APP} "
            f"USING (workspace_id = {KEY}) WITH CHECK (workspace_id = {KEY})"
        )
        op.execute(
            f"CREATE POLICY platform_read ON profile_versions FOR SELECT TO {PLATFORM} USING (true)"
        )

    # The first version of each is what it holds today.
    from outbound.domain.ids import new_id

    workspaces = sa.table(
        "workspaces", sa.column("id"), sa.column("sender_profile", sa.JSON), sa.column("status")
    )
    campaigns = sa.table(
        "campaigns",
        sa.column("id"),
        sa.column("workspace_id"),
        *(
            sa.column(f, sa.JSON if f in ("target_titles", "icp_brief") else sa.Text)
            for f in CAMPAIGN_FIELDS
        ),
    )
    now = sa.func.now()
    live = bind.execute(
        sa.select(workspaces.c.id, workspaces.c.sender_profile).where(
            workspaces.c.status != "deleted"
        )
    ).all()
    for wid, profile in live:
        if profile:
            bind.execute(
                table.insert().values(
                    id=new_id(),
                    workspace_id=wid,
                    kind="sender_profile",
                    data=profile,
                    created_at=now,
                )
            )
    alive = {wid for wid, _ in live}
    for row in bind.execute(sa.select(campaigns)).mappings():
        if row["workspace_id"] not in alive:
            continue
        data = {f: row[f] for f in CAMPAIGN_FIELDS}
        bind.execute(
            table.insert().values(
                id=new_id(),
                workspace_id=row["workspace_id"],
                kind="campaign",
                campaign_id=row["id"],
                data=data,
                created_at=now,
            )
        )


def downgrade() -> None:
    op.drop_index(op.f("ix_profile_versions_workspace_id"), table_name="profile_versions")
    op.drop_table("profile_versions")
