"""Conversations between people and the platform staff, and in-app feedback.

Three platform tables (no row-level security, reached only through ``outbound.db.identity``):
``conversations``, ``conversation_messages`` and ``conversation_attachments`` (feedback
screenshots, kept 180 days). A deleted account takes its conversations (``ON DELETE CASCADE``).
``notifications.kind`` gains ``staff_reply``.

The migration also backfills conversations from the audit log, so no open request is lost: the
latest "asked for more credits" of each workspace with no later grant or dismissal, and the
latest "asked for a new workspace" of each person with no later approval or dismissal (when the
person still has an account). :func:`backfill` is idempotent: a request already carried over
(its audit row id is in the conversation's ``data.audit_id``) is skipped.

Revision ID: 0065
Revises: 0064
Create Date: 2026-12-11
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0065"
down_revision: str | None = "0064"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

WHEN = sa.DateTime(timezone=True)
JSON = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")
KINDS = "'credits', 'more_time', 'new_workspace', 'feedback', 'question'"
STATUSES = "'waiting', 'answered', 'done'"
NOTIFICATION_NAME = "ck_notifications_notification_kind"
NOTIFICATIONS_BEFORE = (
    "'join_requested', 'join_approved', 'join_rejected', 'drafts_ready', 'hot_lead',"
    " 'needs_attention', 'auto_approved', 'run_finished', 'run_failed', 'discovery_paused',"
    " 'account', 'platform_alert'"
)
NOTIFICATIONS_AFTER = NOTIFICATIONS_BEFORE + ", 'staff_reply'"
TABLES = ("conversations", "conversation_messages", "conversation_attachments")

CREDITS_ANSWERED = ("credits_granted", "credits_dismissed")
WORKSPACE_ANSWERED = ("workspace_request_approved", "workspace_request_dismissed")


def _set_notification_kinds(values: str) -> None:
    with op.batch_alter_table("notifications") as batch:
        batch.drop_constraint(op.f(NOTIFICATION_NAME), type_="check")
        batch.create_check_constraint(op.f(NOTIFICATION_NAME), sa.text(f"kind IN ({values})"))


def upgrade() -> None:
    op.create_table(
        "conversations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=True),
        sa.Column("user_id", sa.String(length=36), nullable=True),
        sa.Column("kind", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("data", JSON, nullable=False),
        sa.Column("created_at", WHEN, nullable=False),
        sa.Column("updated_at", WHEN, nullable=False),
        sa.Column("closed_at", WHEN, nullable=True),
        sa.Column("closed_by", sa.String(length=36), nullable=True),
        sa.Column("dismiss_reason", sa.String(length=500), nullable=True),
        sa.CheckConstraint(f"kind IN ({KINDS})", name=op.f("ck_conversations_conversation_kind")),
        sa.CheckConstraint(
            f"status IN ({STATUSES})", name=op.f("ck_conversations_conversation_status")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_conversations_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_conversations")),
    )
    op.create_index("ix_conversations_user", "conversations", ["user_id", "updated_at"])
    op.create_index("ix_conversations_status", "conversations", ["status", "updated_at"])
    op.create_table(
        "conversation_messages",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("conversation_id", sa.String(length=36), nullable=False),
        sa.Column("author_user_id", sa.String(length=36), nullable=True),
        sa.Column("from_staff", sa.Boolean(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", WHEN, nullable=False),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name=op.f("fk_conversation_messages_conversation_id_conversations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_conversation_messages")),
    )
    op.create_index(
        "ix_conversation_messages_thread",
        "conversation_messages",
        ["conversation_id", "created_at"],
    )
    op.create_table(
        "conversation_attachments",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("conversation_id", sa.String(length=36), nullable=False),
        sa.Column("mime", sa.String(length=20), nullable=False),
        sa.Column("bytes", sa.LargeBinary(), nullable=False),
        sa.Column("created_at", WHEN, nullable=False),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name=op.f("fk_conversation_attachments_conversation_id_conversations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_conversation_attachments")),
    )
    op.create_index(
        "ix_conversation_attachments_thread", "conversation_attachments", ["conversation_id"]
    )
    _set_notification_kinds(NOTIFICATIONS_AFTER)
    if op.get_bind().dialect.name == "postgresql":
        for table in TABLES:
            op.execute(
                "DO $$ BEGIN "  # noqa: S608 — ``table`` is one of this file's own three names
                "IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'outbound_app') THEN "
                f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO outbound_app; "
                "END IF; "
                "IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'outbound_platform') THEN "
                f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO outbound_platform; "
                "END IF; "
                "END $$"
            )
    backfill(op.get_bind())


def downgrade() -> None:
    # NOTIFICATIONS_BEFORE is a constant list of the old enum values: nothing here comes from
    # outside.
    op.execute(
        sa.text(f"DELETE FROM notifications WHERE kind NOT IN ({NOTIFICATIONS_BEFORE})")  # noqa: S608
    )
    _set_notification_kinds(NOTIFICATIONS_BEFORE)
    op.drop_index("ix_conversation_attachments_thread", table_name="conversation_attachments")
    op.drop_table("conversation_attachments")
    op.drop_index("ix_conversation_messages_thread", table_name="conversation_messages")
    op.drop_table("conversation_messages")
    op.drop_index("ix_conversations_status", table_name="conversations")
    op.drop_index("ix_conversations_user", table_name="conversations")
    op.drop_table("conversations")


# ---------------------------------------------------------------------- the backfill


def _aware(value: Any) -> datetime:
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    moment: datetime = value
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def backfill(connection: sa.Connection) -> int:
    """Carry the open credit and new-workspace requests of the audit log into conversations.
    Safe to run again: a request whose audit row id is already in a conversation is skipped.
    Returns how many conversations it made."""
    from outbound.domain.ids import new_id  # one function, the same ids as the app's

    metadata = sa.MetaData()
    audit = sa.Table("audit_log", metadata, autoload_with=connection)
    users = sa.Table("users", metadata, autoload_with=connection)
    conversations = sa.Table("conversations", metadata, autoload_with=connection)
    messages = sa.Table("conversation_messages", metadata, autoload_with=connection)

    carried = {
        (row.data or {}).get("audit_id")
        for row in connection.execute(sa.select(conversations.c.data))
    }
    existing_users = set(connection.scalars(sa.select(users.c.id)))
    entries = connection.execute(
        sa.select(audit).order_by(audit.c.created_at.desc(), audit.c.id.desc())
    ).all()  # newest first
    made = 0

    def add(
        kind: str, user_id: str, workspace_id: str | None, entry: Any, data: dict[str, Any]
    ) -> None:
        nonlocal made
        if entry.id in carried:
            return
        when = _aware(entry.created_at)
        conversation_id = new_id()
        connection.execute(
            sa.insert(conversations).values(
                id=conversation_id,
                workspace_id=workspace_id,
                user_id=user_id,
                kind=kind,
                status="waiting",
                data={**data, "audit_id": entry.id},
                created_at=when,
                updated_at=when,
            )
        )
        if entry.note:
            connection.execute(
                sa.insert(messages).values(
                    id=new_id(),
                    conversation_id=conversation_id,
                    author_user_id=user_id,
                    from_staff=False,
                    body=str(entry.note)[:4000],
                    created_at=when,
                )
            )
        carried.add(entry.id)
        made += 1

    answered_workspaces: set[str] = set()
    answered_users: set[str] = set()
    for entry in entries:
        if entry.action in CREDITS_ANSWERED and entry.workspace_id:
            answered_workspaces.add(entry.workspace_id)
        elif entry.action == "credits_requested" and entry.workspace_id:
            workspace_id = entry.workspace_id
            if workspace_id in answered_workspaces:
                continue
            answered_workspaces.add(workspace_id)  # only the latest request counts
            if entry.actor_user_id in existing_users:
                amount = (entry.data or {}).get("amount")
                add("credits", entry.actor_user_id, workspace_id, entry, {"credits": amount})
        elif entry.action in WORKSPACE_ANSWERED and entry.target_id:
            answered_users.add(entry.target_id)
        elif entry.action == "workspace_requested":
            user_id = entry.target_id or entry.actor_user_id
            if not user_id or user_id in answered_users:
                continue
            answered_users.add(user_id)
            if user_id in existing_users:
                data = entry.data or {}
                add(
                    "new_workspace",
                    user_id,
                    None,
                    entry,
                    {k: data[k] for k in ("name", "website", "kind") if data.get(k)},
                )
    return made
