"""A job seeker may keep several websites and GitHub accounts, and other documents (phase 6j).

``candidate_sources`` gets the kind ``document`` and loses "one row per kind". Instead a link is
unique for a workspace and kind (the same link twice is one source), and a résumé or a LinkedIn
profile, of which there is one, is held to one row by a partial unique index. Rows already there
are kept. The downgrade keeps the oldest row of each kind per workspace and drops the documents.

Revision ID: 0048
Revises: 0047
Create Date: 2026-12-03
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0048"
down_revision: str | None = "0047"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_KINDS = "'resume', 'website', 'linkedin', 'github'"
NEW_KINDS = "'resume', 'website', 'linkedin', 'github', 'document'"
CHECK = "ck_candidate_sources_candidate_source_kind"
ONE_KIND = "uq_candidate_sources_workspace_id_kind"
ONE_LINK = "uq_candidate_sources_workspace_id_kind_url"
SINGLE = "uq_candidate_sources_one_per_kind"
SINGLE_WHERE = "kind IN ('resume', 'linkedin')"

sources = sa.table(
    "candidate_sources",
    sa.column("id", sa.String),
    sa.column("workspace_id", sa.String),
    sa.column("kind", sa.String),
    sa.column("created_at", sa.DateTime(timezone=True)),
)


def upgrade() -> None:
    with op.batch_alter_table("candidate_sources") as batch:
        batch.drop_constraint(op.f(ONE_KIND), type_="unique")
        batch.drop_constraint(op.f(CHECK), type_="check")
        batch.create_check_constraint(op.f(CHECK), sa.text(f"kind IN ({NEW_KINDS})"))
        batch.create_unique_constraint(op.f(ONE_LINK), ["workspace_id", "kind", "url"])
    op.create_index(
        SINGLE,
        "candidate_sources",
        ["workspace_id", "kind"],
        unique=True,
        postgresql_where=sa.text(SINGLE_WHERE),
        sqlite_where=sa.text(SINGLE_WHERE),
    )


def downgrade() -> None:
    op.drop_index(SINGLE, table_name="candidate_sources")
    older = sources.alias("older")
    op.execute(
        sa.delete(sources).where(
            sa.or_(
                sources.c.kind == "document",
                sa.exists().where(
                    older.c.workspace_id == sources.c.workspace_id,
                    older.c.kind == sources.c.kind,
                    sa.or_(
                        older.c.created_at < sources.c.created_at,
                        sa.and_(
                            older.c.created_at == sources.c.created_at,
                            older.c.id < sources.c.id,
                        ),
                    ),
                ),
            )
        )
    )
    with op.batch_alter_table("candidate_sources") as batch:
        batch.drop_constraint(op.f(ONE_LINK), type_="unique")
        batch.drop_constraint(op.f(CHECK), type_="check")
        batch.create_check_constraint(op.f(CHECK), sa.text(f"kind IN ({OLD_KINDS})"))
        batch.create_unique_constraint(op.f(ONE_KIND), ["workspace_id", "kind"])
