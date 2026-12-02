"""The platform's own country rules: a baseline for every workspace and a rule for one.

``platform_country_rules`` is the baseline by country, with no workspace (a platform table:
the app role reads it, the platform role writes it, like ``platform_settings``). A workspace
may only be stricter: ``domain.policies.effective_policy`` takes the strictest of its own
``country_policies`` row, the baseline and the platform's rule for it. ``workspace_country_rules``
holds that rule per workspace and country, admin-written like ``workspace_plans`` (the
workspace reads its own rows, staff write). ``workspaces.country_rules_forced`` makes the rules
mandatory for one customer; the platform-wide flag is ``force_country_rules`` in the settings
JSON. The table of one workspace's rules is kept when its data is purged: it is the
platform's configuration, with no personal data.

Revision ID: 0041
Revises: 0039
Create Date: 2026-12-02
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0041"
down_revision: str | None = "0039"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")
WHEN = sa.DateTime(timezone=True)
APP, PLATFORM = "outbound_app", "outbound_platform"
KEY = "current_setting('app.workspace_id', true)"
RULES = "'allow', 'allow_with_footer', 'consent_required', 'block'"


def _rule_columns() -> list[sa.Column]:  # type: ignore[type-arg]
    return [
        sa.Column("country_code", sa.String(length=2), nullable=False),
        sa.Column("rule", sa.String(length=40), nullable=False),
        sa.Column(
            "requires_corporate_subscriber", sa.Boolean(), server_default=sa.false(), nullable=False
        ),
        sa.Column("allowed_provenance", JSON, nullable=True),
        sa.Column("footer_template", sa.Text(), nullable=True),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("reviewed_by", sa.String(length=200), nullable=True),
    ]


def upgrade() -> None:
    op.create_table(
        "platform_country_rules",
        sa.Column("id", sa.String(length=36), nullable=False),
        *_rule_columns(),
        sa.Column("created_at", WHEN, nullable=False),
        sa.Column("updated_at", WHEN, nullable=False),
        sa.CheckConstraint(
            "length(country_code) = 2", name=op.f("ck_platform_country_rules_country_code_length")
        ),
        sa.CheckConstraint(
            f"rule IN ({RULES})", name=op.f("ck_platform_country_rules_policy_rule")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_platform_country_rules")),
        sa.UniqueConstraint("country_code", name=op.f("uq_platform_country_rules_country_code")),
    )
    op.create_table(
        "workspace_country_rules",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=False),
        *_rule_columns(),
        sa.Column("created_at", WHEN, nullable=False),
        sa.Column("updated_at", WHEN, nullable=False),
        sa.CheckConstraint(
            "length(country_code) = 2", name=op.f("ck_workspace_country_rules_country_code_length")
        ),
        sa.CheckConstraint(
            f"rule IN ({RULES})", name=op.f("ck_workspace_country_rules_policy_rule")
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspaces.id"],
            name=op.f("fk_workspace_country_rules_workspace_id_workspaces"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_workspace_country_rules")),
        sa.UniqueConstraint(
            "workspace_id",
            "country_code",
            name=op.f("uq_workspace_country_rules_workspace_id_country_code"),
        ),
    )
    op.create_index(
        op.f("ix_workspace_country_rules_workspace_id"), "workspace_country_rules", ["workspace_id"]
    )
    with op.batch_alter_table("workspaces") as batch:
        batch.add_column(sa.Column("country_rules_forced", sa.Boolean(), nullable=True))
    if op.get_bind().dialect.name == "postgresql":
        # A platform table: no workspace, so no policy; grants alone decide.
        op.execute(f"GRANT SELECT ON platform_country_rules TO {APP}")
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON platform_country_rules TO {PLATFORM}")
        # Admin-written, workspace-read: the pattern of workspace_plans (migration 0012).
        op.execute(f"GRANT SELECT ON workspace_country_rules TO {APP}")
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON workspace_country_rules TO {PLATFORM}")
        op.execute("ALTER TABLE workspace_country_rules ENABLE ROW LEVEL SECURITY")
        op.execute(
            "CREATE POLICY tenant_rows ON workspace_country_rules FOR SELECT "
            f"TO {APP} USING (workspace_id = {KEY})"
        )
        op.execute(
            "CREATE POLICY platform_all ON workspace_country_rules FOR ALL "
            f"TO {PLATFORM} USING (true) WITH CHECK (true)"
        )


def downgrade() -> None:
    with op.batch_alter_table("workspaces") as batch:
        batch.drop_column("country_rules_forced")
    op.drop_index(
        op.f("ix_workspace_country_rules_workspace_id"), table_name="workspace_country_rules"
    )
    op.drop_table("workspace_country_rules")
    op.drop_table("platform_country_rules")
