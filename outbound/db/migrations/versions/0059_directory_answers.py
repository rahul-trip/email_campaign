"""The directory keeps every vendor's whole answer (ADR 0056).

``directory_answers`` holds the JSON a vendor sent for a paid call, as it came (secrets blanked,
very large answers left out): provider, operation, the company's domain when the call was for
one, and when. It has no workspace and no request, so it cannot say who asked or what about.
``directory_answer_keys`` holds the hash of every address and LinkedIn profile an answer names,
so a forget or an opt-out removes it on the directory's next pass. The app role may only insert.

Revision ID: 0059
Revises: 0058
Create Date: 2026-12-10
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0059"
down_revision: str | None = "0058"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

WHEN = sa.DateTime(timezone=True)
JSON = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    op.create_table(
        "directory_answers",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("provider", sa.String(length=60), nullable=False),
        sa.Column("operation", sa.String(length=60), nullable=False),
        sa.Column("domain", sa.String(length=253), nullable=True),
        sa.Column("answers", JSON, nullable=False),
        sa.Column("observed_at", WHEN, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_directory_answers")),
    )
    op.create_index(op.f("ix_directory_answers_domain"), "directory_answers", ["domain"])
    op.create_index(op.f("ix_directory_answers_observed_at"), "directory_answers", ["observed_at"])
    op.create_table(
        "directory_answer_keys",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("answer_id", sa.String(length=36), nullable=False),
        sa.Column("value_hash", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(
            ["answer_id"],
            ["directory_answers.id"],
            name=op.f("fk_directory_answer_keys_answer_id_directory_answers"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_directory_answer_keys")),
    )
    op.create_index(
        op.f("ix_directory_answer_keys_answer_id"), "directory_answer_keys", ["answer_id"]
    )
    op.create_index(
        op.f("ix_directory_answer_keys_value_hash"), "directory_answer_keys", ["value_hash"]
    )
    if op.get_bind().dialect.name == "postgresql":
        op.execute(
            "DO $$ BEGIN "
            "IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'outbound_app') THEN "
            "GRANT INSERT ON directory_answers, directory_answer_keys TO outbound_app; "
            "END IF; "
            "IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'outbound_platform') THEN "
            "GRANT SELECT, INSERT, UPDATE, DELETE ON directory_answers, directory_answer_keys "
            "TO outbound_platform; "
            "END IF; "
            "END $$"
        )


def downgrade() -> None:
    op.drop_table("directory_answer_keys")
    op.drop_table("directory_answers")
