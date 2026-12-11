# [hydrogen] DB tests for user_activity, migration 0055, and user marketing/attribution fields.
from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Engine, create_engine, inspect, text
from sqlalchemy.exc import IntegrityError, StatementError

from outbound.db import (
    migrate,
    models,  # noqa: F401  (registers all ORM tables on Base.metadata)
)
from outbound.db.base import Base
from outbound.db.errors import NotFound
from outbound.db.identity import IdentityUnitOfWorkFactory
from outbound.db.isolation import PLATFORM_TABLES, tenant_tables
from outbound.db.platform import PlatformUnitOfWorkFactory
from outbound.db.session import make_session_factory
from outbound.domain.activity import ONBOARDING_COMPLETED, USER_SIGNED_IN
from outbound.domain.enums import (
    ActivityCategory,
    ActivityChannel,
    PlatformRole,
    WorkspaceKind,
)


@pytest.fixture
def identity(engine: Engine) -> IdentityUnitOfWorkFactory:
    return IdentityUnitOfWorkFactory(make_session_factory(engine))


def test_user_activity_is_platform_table_not_tenant_table() -> None:
    assert "user_activity" in PLATFORM_TABLES
    assert "user_activity" not in tenant_tables()


def test_migration_0055_schema_checks_and_downgrade(fresh_url: str) -> None:
    migrate.upgrade(fresh_url, "0054")
    migrate.upgrade(fresh_url, "0055")

    eng = create_engine(fresh_url)
    try:
        insp = inspect(eng)
        assert "user_activity" in insp.get_table_names()
        user_cols = {c["name"] for c in insp.get_columns("users")}
        assert {"marketing_opt_in", "marketing_updated_at", "attribution"} <= user_cols

        indexes = {i["name"] for i in insp.get_indexes("user_activity")}
        assert {
            "ix_user_activity_occurred",
            "ix_user_activity_user_time",
            "ix_user_activity_workspace_time",
            "ix_user_activity_event_time",
        } <= indexes

        checks = {c["name"]: c["sqltext"] for c in insp.get_check_constraints("user_activity")}
        assert set(re.findall(r"'([^']+)'", checks["ck_user_activity_workspace_kind"] or "")) == {
            k.value for k in WorkspaceKind
        }
        cat_sql = checks["ck_user_activity_activity_category"] or ""
        assert set(re.findall(r"'([^']+)'", cat_sql)) == {c.value for c in ActivityCategory}
        chan_sql = checks["ck_user_activity_activity_channel"] or ""
        assert set(re.findall(r"'([^']+)'", chan_sql)) == {ch.value for ch in ActivityChannel}

        with eng.connect() as conn:
            ctx = MigrationContext.configure(
                conn, opts={"compare_type": True, "render_as_batch": True}
            )
            # Tables made by later migrations are not in this revision yet.
            later = {
                "platform_issues",
                "invite_requests",
                "shared_call_cache",
                "directory_answers",
                "directory_answer_keys",
                "profile_versions",
                "conversations",
                "conversation_messages",
                "conversation_attachments",
            }
            # Columns added by later migrations (0062: the key and model of each call).
            later_columns = {
                ("provider_calls", c)
                for c in ("key_slot", "key_skipped", "model", "tokens_in", "tokens_out")
            } | {
                ("workspaces", "last_used_at"),  # 0063
                ("campaigns", "brief_profile_stamp"),
                ("campaigns", "brief_refresh_dismissed"),
            }
            assert [
                d
                for d in compare_metadata(ctx, Base.metadata)
                if not (d[0] == "add_table" and d[1].name in later)
                and not (d[0] == "add_index" and d[1].table.name in later)
                and not (d[0] == "add_column" and (d[2], d[3].name) in later_columns)
            ] == []
    finally:
        eng.dispose()

    migrate.downgrade(fresh_url, "0054")
    eng = create_engine(fresh_url)
    try:
        insp = inspect(eng)
        assert "user_activity" not in insp.get_table_names()
        user_cols = {c["name"] for c in insp.get_columns("users")}
        assert {"marketing_opt_in", "marketing_updated_at", "attribution"}.isdisjoint(user_cols)
    finally:
        eng.dispose()

    migrate.upgrade(fresh_url, "0055")
    eng = create_engine(fresh_url)
    try:
        assert "user_activity" in inspect(eng).get_table_names()
    finally:
        eng.dispose()


def test_user_marketing_opt_in_and_first_touch_attribution(
    identity: IdentityUnitOfWorkFactory,
) -> None:
    with identity() as ids:
        created = ids.users.create("ada@acme.example", "hash", name="Ada")
        assert created.marketing_opt_in is False
        assert created.marketing_updated_at is None
        assert created.attribution is None

        updated = ids.users.set_marketing_opt_in(created.id, True)
        assert updated.marketing_opt_in is True
        assert updated.marketing_updated_at is not None

        assert (
            ids.users.set_attribution_if_empty(
                created.id, {"utm_source": "  ", "unknown": "ignored"}
            )
            is False
        )
        assert (
            ids.users.set_attribution_if_empty(
                created.id, {"utm_source": "hn", "utm_campaign": "alpha", "bad": "drop"}
            )
            is True
        )
        # First-touch wins: second write does not overwrite.
        assert (
            ids.users.set_attribution_if_empty(
                created.id, {"utm_source": "google", "utm_campaign": "paid"}
            )
            is False
        )
        ids.commit()

    with identity() as ids:
        loaded = ids.users.get(created.id)
        assert loaded.marketing_opt_in is True
        assert loaded.attribution == {"utm_source": "hn", "utm_campaign": "alpha"}
        with pytest.raises(NotFound):
            ids.users.set_marketing_opt_in("missing-id", True)


def test_activity_record_sanitizes_and_recent_joins_and_filters(
    identity: IdentityUnitOfWorkFactory,
    platform: PlatformUnitOfWorkFactory,
    ws: str,
) -> None:
    t0 = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    t1 = t0 + timedelta(hours=1)
    t2 = t0 + timedelta(hours=2)

    with platform() as p:
        seeker_ws = p.workspaces.create("Job Search", {}, {}, kind=WorkspaceKind.JOB_SEEKER)
        p.commit()

    with identity() as ids:
        user = ids.users.create("sam@acme.example", "hash", name="Sam")
        ids.users.set_marketing_opt_in(user.id, True)
        ids.users.set_attribution_if_empty(user.id, {"utm_source": "yc", "intent": "job"})
        staff = ids.users.create(
            "staff@outbound.example", "hash", name="Staff", platform_role=PlatformRole.ADMIN
        )

        ev1 = ids.activity.record(
            ActivityCategory.AUTH,
            USER_SIGNED_IN,
            user_id=user.id,
            workspace_id=ws,
            workspace_kind=WorkspaceKind.SELLER,
            actor_role="admin",
            channel=ActivityChannel.WEB,
            properties={"method": "password", "email": "sam@acme.example", "token": "secret"},
            occurred_at=t0,
        )
        assert ev1.properties == {"method": "password"}

        ids.activity.record(
            ActivityCategory.ONBOARDING,
            ONBOARDING_COMPLETED,
            user_id=user.id,
            workspace_id=seeker_ws.id,
            workspace_kind=WorkspaceKind.JOB_SEEKER,
            actor_role="admin",
            channel=ActivityChannel.MCP,
            properties={"client_name": "Claude", "body": "hidden"},
            occurred_at=t1,
        )
        ids.activity.record(
            ActivityCategory.ADMIN,
            "staff_action",
            user_id=staff.id,
            actor_role="superadmin",
            channel=ActivityChannel.WEB,
            occurred_at=t2,
        )
        ids.commit()

    with platform() as p:
        all_rows = p.activity.recent()
        assert [r["event"] for r in all_rows] == [
            "staff_action",
            ONBOARDING_COMPLETED,
            USER_SIGNED_IN,
        ]

        non_staff = p.activity.recent(exclude_staff=True)
        assert [r["event"] for r in non_staff] == [ONBOARDING_COMPLETED, USER_SIGNED_IN]

        seeker_only = p.activity.recent(kind=WorkspaceKind.JOB_SEEKER)
        assert len(seeker_only) == 1
        row = seeker_only[0]
        assert row["user_email"] == "sam@acme.example"
        assert row["user_name"] == "Sam"
        assert row["marketing_opt_in"] is True
        assert row["platform_role"] is None
        assert row["attribution"] == {"utm_source": "yc", "intent": "job"}
        assert row["workspace_name"] == "Job Search"
        assert row["workspace_slug"] == seeker_ws.slug
        assert row["properties"] == {"client_name": "Claude"}

        assert [r["event"] for r in p.activity.recent(workspace_id=ws)] == [USER_SIGNED_IN]
        assert [r["event"] for r in p.activity.recent(channel=ActivityChannel.MCP)] == [
            ONBOARDING_COMPLETED
        ]
        assert [r["event"] for r in p.activity.recent(category=ActivityCategory.AUTH)] == [
            USER_SIGNED_IN
        ]
        assert [r["event"] for r in p.activity.recent(user_id=user.id, since=t1, until=t2)] == [
            ONBOARDING_COMPLETED
        ]

        assert p.activity.has_event(seeker_ws.id, ONBOARDING_COMPLETED) is True
        assert p.activity.has_event(ws, ONBOARDING_COMPLETED) is False


def test_activity_anonymize_prune_and_check_constraints(
    identity: IdentityUnitOfWorkFactory,
    platform: PlatformUnitOfWorkFactory,
    ws: str,
) -> None:
    t0 = datetime(2026, 11, 1, 0, 0, tzinfo=UTC)
    t1 = datetime(2026, 12, 1, 0, 0, tzinfo=UTC)

    with identity() as ids:
        user = ids.users.create("pat@acme.example", "hash", name="Pat")
        ids.activity.record(
            ActivityCategory.OUTREACH,
            "draft_approved",
            user_id=user.id,
            workspace_id=ws,
            workspace_kind=WorkspaceKind.SELLER,
            occurred_at=t0,
        )
        ids.activity.record(
            ActivityCategory.OUTREACH,
            "draft_approved",
            user_id=user.id,
            workspace_id=ws,
            workspace_kind=WorkspaceKind.SELLER,
            occurred_at=t1,
        )
        ids.commit()

    with identity() as ids:
        assert ids.activity.anonymize_user(user.id) == 2
        ids.commit()

    with platform() as p:
        rows = p.activity.recent(user_id=user.id)
        assert rows == []
        all_rows = p.activity.recent(workspace_id=ws)
        assert len(all_rows) == 2
        assert all(r["user_id"] is None and r["user_email"] is None for r in all_rows)
        assert all(r["marketing_opt_in"] is False for r in all_rows)

        deleted = p.activity.prune_before(t1)
        p.commit()
        assert deleted == 1
        assert len(p.activity.recent(workspace_id=ws)) == 1

        # PlatformUnitOfWork also exposes .activity for recording/reading
        rec = p.activity.record(
            ActivityCategory.ADMIN,
            "platform_check",
            workspace_id="deleted-ws-id",
            occurred_at=t1 + timedelta(minutes=5),
        )
        p.commit()
        fetched = p.activity.recent(workspace_id="deleted-ws-id", limit=1)
        assert len(fetched) == 1
        assert fetched[0]["id"] == rec.id
        assert fetched[0]["workspace_name"] is None
        assert fetched[0]["workspace_slug"] is None

    # DB CHECK constraint rejects unknown category
    with identity() as ids, pytest.raises((IntegrityError, StatementError)):
        ids.session.execute(
            text(
                "INSERT INTO user_activity "
                "(id, occurred_at, category, event, channel, properties) "
                "VALUES (:id, :at, 'invalid_cat', 'x', 'web', '{}')"
            ),
            {"id": "00000000-0000-0000-0000-000000000001", "at": t1.isoformat()},
        )
        ids.session.flush()
