"""The frozen migration must build exactly what the models describe."""

from __future__ import annotations

import json
import re

import pytest
import sqlalchemy as sa
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine, inspect
from sqlalchemy.engine.interfaces import ReflectedCheckConstraint

from outbound.db import (
    migrate,
    models,  # noqa: F401  (registers the tables)
)
from outbound.db.base import Base

EXPECTED_TABLES = {
    "workspaces", "campaigns", "mailboxes", "country_policies", "suppressions",
    "import_batches", "import_rows",
    "companies", "contacts", "contact_emails", "notes", "consents",
    "messages", "inbound_messages",
    "runs", "provider_calls", "events",
    "users", "memberships", "auth_tokens", "sessions", "audit_log",
    "credentials",
    "workspace_plans", "entitlement_overrides", "credit_grants", "usage_events",
    "platform_settings",
    "platform_credentials",
    "directory_companies", "directory_people", "directory_emails", "directory_observations",
    "directory_flags", "directory_suppressions",
    "join_requests",
    "notifications",
    "discovery_candidates",
    "linkedin_messages",
    "api_tokens",
    "oauth_clients", "oauth_grants",
    "candidate_sources", "lead_plans", "lead_outcomes",
    # migration 0060: earlier versions of a profile
    "profile_versions",
    "lead_charges",
    "proof_pages",
    # migration 0055: user activity log
    "user_activity",
    # migration 0056: grouped platform issues
    "platform_issues",
    # migration 0064: requests for an invitation
    "invite_requests",
    # migration 0065: conversations with the platform staff, and feedback screenshots
    "conversations", "conversation_messages", "conversation_attachments",
    # migration 0057: shared call cache
    "shared_call_cache",
    "directory_answers",
    "directory_answer_keys",
}  # fmt: skip


def table_names(url: str) -> set[str]:
    engine = create_engine(url)
    try:
        return set(inspect(engine).get_table_names()) - {"alembic_version"}
    finally:
        engine.dispose()


def test_the_models_describe_exactly_the_tables_of_the_spec() -> None:
    assert set(Base.metadata.tables) == EXPECTED_TABLES
    # +1 for user_activity (0055)
    assert (
        len(EXPECTED_TABLES) == 57  # +3 (0065), +1 (0064), +1 (0060)
    )  # schema v1's 17, 6b's five identity tables, 6c's one, 6d's six, 6g's six, 6h's two,
    # discovery's one (0019), LinkedIn messages' one (0026), MCP tokens' one (0032), OAuth's
    # two (0033), lead plans' one (0039), lead charges' one (0042), proof pages' one,
    # lead outcomes' one (0049)


def test_upgrade_builds_every_table_and_records_the_head_revision(fresh_url: str) -> None:
    migrate.upgrade(fresh_url)
    assert table_names(fresh_url) == EXPECTED_TABLES
    assert migrate.current_revision(fresh_url) == migrate.head_revision()


def test_downgrade_removes_everything_and_upgrade_can_run_again(fresh_url: str) -> None:
    migrate.upgrade(fresh_url)
    migrate.downgrade(fresh_url, "base")
    assert table_names(fresh_url) == set()
    assert migrate.current_revision(fresh_url) is None
    migrate.upgrade(fresh_url)
    assert table_names(fresh_url) == EXPECTED_TABLES


def test_upgrading_twice_is_harmless(fresh_url: str) -> None:
    migrate.upgrade(fresh_url)
    migrate.upgrade(fresh_url)
    assert migrate.current_revision(fresh_url) == migrate.head_revision()


def test_the_migrated_schema_matches_the_models(fresh_url: str) -> None:
    """Autogenerate finds nothing to add, drop or alter, so migration and models agree."""
    migrate.upgrade(fresh_url)
    engine = create_engine(fresh_url)
    try:
        with engine.connect() as connection:
            context = MigrationContext.configure(
                connection, opts={"compare_type": True, "render_as_batch": True}
            )
            assert compare_metadata(context, Base.metadata) == []
    finally:
        engine.dispose()


def _enum_columns() -> list[tuple[str, sa.Enum, str]]:
    found = []
    for table in Base.metadata.sorted_tables:
        for column in table.columns:
            if isinstance(column.type, sa.Enum):
                found.append((table.name, column.type, column.name))
    return found


def test_there_is_a_check_constraint_for_every_enum_column() -> None:
    # 0039: lead_plans.choice; 0041: workspaces.country_rules; 0042: lead_charges.part
    # 0044: workspaces.kind; 0045: candidate_sources.kind; 0049: lead_outcomes.outcome
    # 0055: user_activity.{workspace_kind, category, channel}
    # 0056: platform_issues.kind; 0064: invite_requests.{kind, status}
    # 0065: conversations.{kind, status}
    assert len(_enum_columns()) == 67


@pytest.fixture(scope="module")
def migrated_checks(
    tmp_path_factory: pytest.TempPathFactory,
) -> dict[str, list[ReflectedCheckConstraint]]:
    """Every table's check constraints, from one migrated database shared by the enum tests.

    On Postgres the session database (already migrated by the ``engine`` fixture) is read.
    """
    from tests.db.conftest import TEST_DATABASE_URL

    url = TEST_DATABASE_URL or f"sqlite:///{tmp_path_factory.mktemp('checks') / 'checks.db'}"
    migrate.upgrade(url)
    engine = create_engine(url)
    try:
        found = inspect(engine)
        return {name: found.get_check_constraints(name) for name in EXPECTED_TABLES}
    finally:
        engine.dispose()


@pytest.mark.parametrize(
    ("table", "enum", "column"), _enum_columns(), ids=lambda v: v if isinstance(v, str) else ""
)
def test_each_check_constraint_allows_exactly_the_values_of_its_enum(
    migrated_checks: dict[str, list[ReflectedCheckConstraint]],
    table: str,
    enum: sa.Enum,
    column: str,
) -> None:
    checks = migrated_checks[table]
    wanted_name = f"ck_{table}_{enum.name}"
    (check,) = [c for c in checks if c["name"] == wanted_name]
    allowed = set(re.findall(r"'([^']+)'", check["sqltext"]))
    assert allowed == set(enum.enums), f"{table}.{column}"


def test_tenant_bound_keys_refuse_to_migrate_over_a_cross_workspace_link(fresh_url: str) -> None:
    """Migration 0007 checks first: a row already pointing into another workspace stops it."""
    migrate.upgrade(fresh_url, "0006")
    engine = create_engine(fresh_url)
    try:
        with engine.begin() as connection:
            now = "2026-10-23 00:00:00+00:00"
            for ws in ("w1", "w2"):
                connection.execute(
                    sa.text(
                        "INSERT INTO workspaces (id, name, sender_profile, settings, created_at, "
                        "updated_at) VALUES (:id, :id, '{}', '{}', :now, :now)"
                    ),
                    {"id": ws, "now": now},
                )
            connection.execute(
                sa.text(
                    "INSERT INTO campaigns (id, workspace_id, name, target_titles, "
                    "research_questions, cadence_days, min_fit_score, status, created_at, "
                    "updated_at) VALUES ('c2', 'w2', 'theirs', '[]', '[]', '[]', 60, 'active', "
                    ":now, :now)"
                ),
                {"now": now},
            )
            connection.execute(
                sa.text(
                    "INSERT INTO companies (id, workspace_id, campaign_id, domain, source, "
                    "priority, status, legal_entity_type, attempts, manual_fields, row_version, "
                    "created_at, updated_at) VALUES ('x1', 'w1', 'c2', 'acme.com', 'manual', 5, "
                    "'new', 'unknown', 0, '[]', 1, :now, :now)"
                ),
                {"now": now},
            )
    finally:
        engine.dispose()
    with pytest.raises(RuntimeError, match=r"companies\.campaign_id"):
        migrate.upgrade(fresh_url)


def test_companies_rejected_by_word_matching_come_back_to_be_screened(fresh_url: str) -> None:
    """Migration 0020 gives the companies a failed model reply got rejected on words (no score,
    the word matcher's reason) the verdict ``unscreened``; every other verdict stays."""
    migrate.upgrade(fresh_url, "0019")
    engine = create_engine(fresh_url)
    now = "2026-11-16 00:00:00+00:00"
    try:
        with engine.begin() as connection:
            connection.execute(
                sa.text(
                    "INSERT INTO workspaces (id, name, slug, join_code, status, sender_profile, "
                    "settings, created_at, updated_at) VALUES ('w1', 'w1', 'w1', 'CODE0001', "
                    "'active', '{}', '{}', :now, :now)"
                ),
                {"now": now},
            )
            connection.execute(
                sa.text(
                    "INSERT INTO campaigns (id, workspace_id, name, target_titles, "
                    "research_questions, cadence_days, min_fit_score, status, icp_brief, "
                    "created_at, updated_at) VALUES ('c1', 'w1', 'default', '[]', '[]', '[]', "
                    "60, 'active', '{}', :now, :now)"
                ),
                {"now": now},
            )
            rows = [  # (name, verdict, score, reason)
                ("lost", "rejected", None, "nothing it says matches the brief"),
                ("judged", "rejected", 20, "nothing it says matches the brief"),
                ("said_why", "rejected", None, "a competitor"),
                ("added", "accepted", None, "its description mentions 'grid'"),
            ]
            for name, verdict, score, reason in rows:
                connection.execute(
                    sa.text(
                        "INSERT INTO discovery_candidates (id, workspace_id, campaign_id, name, "
                        "name_key, sources, source_urls, description, evidence, screen_score, "
                        "verdict, reason, created_at, updated_at) VALUES (:n, 'w1', 'c1', :n, "
                        ":n, '[]', '[]', '', '', :score, :verdict, :reason, :now, :now)"
                    ),
                    {"n": name, "score": score, "verdict": verdict, "reason": reason, "now": now},
                )
        migrate.upgrade(fresh_url)
        with engine.connect() as connection:
            after: dict[str, str] = dict(
                connection.execute(sa.text("SELECT name, verdict FROM discovery_candidates")).all()
            )
        assert after == {
            "lost": "unscreened",
            "judged": "rejected",
            "said_why": "rejected",
            "added": "accepted",
        }
        migrate.downgrade(fresh_url, "0019")
        with engine.connect() as connection:
            back: dict[str, str] = dict(
                connection.execute(sa.text("SELECT name, verdict FROM discovery_candidates")).all()
            )
        assert back["lost"] == "rejected"
    finally:
        engine.dispose()


def test_ai_credits_convert_old_settings_and_grants_but_not_past_calls(fresh_url: str) -> None:
    """Migration 0029: a budget per prospect and a per-prospect override become AI credits, a
    step grant becomes AI credits (x20), a per-step limit is withdrawn, the catalog gains Starter
    and Pro, and calls already made keep no credits."""
    import json

    migrate.upgrade(fresh_url, "0028")
    engine = create_engine(fresh_url)
    now = "2026-11-18 00:00:00+00:00"
    catalog = {"plans": [{"code": "free", "name": "Free", "limits": {"manual": 5}}],
               "default_plan": "free"}  # fmt: skip
    try:
        with engine.begin() as connection:
            run = connection.execute
            run(
                sa.text(
                    "INSERT INTO workspaces (id, name, slug, join_code, status, sender_profile, "
                    "settings, created_at, updated_at) VALUES ('w1', 'w1', 'w1', 'CODE0001', "
                    "'active', '{}', :settings, :now, :now)"
                ),
                {"now": now, "settings": json.dumps({"budget_per_prospect_micro_usd": 500_000})},
            )
            run(
                sa.text(
                    "INSERT INTO credit_grants (id, workspace_id, step, amount, note, created_at) "
                    "VALUES ('g1', 'w1', 'manual', 3, 'pilot', :now)"
                ),
                {"now": now},
            )
            for oid, key, value in (
                ("o1", "limit.manual", 20),
                ("o2", "max_prospect_budget", 250_000),
            ):
                run(
                    sa.text(
                        "INSERT INTO entitlement_overrides (id, workspace_id, key, value, note, "
                        "created_at) VALUES (:id, 'w1', :key, :value, '', :now)"
                    ),
                    {"id": oid, "key": key, "value": json.dumps({"value": value}), "now": now},
                )
            run(
                sa.text(
                    "INSERT INTO platform_settings (id, data, version, updated_at) "
                    "VALUES ('platform', :data, 1, :now)"
                ),
                {"data": json.dumps(catalog), "now": now},
            )
            run(
                sa.text(
                    "INSERT INTO provider_calls (id, workspace_id, provider, operation, "
                    "request_hash, outcome, cost_micro_usd, created_at) VALUES ('p1', 'w1', "
                    "'hunter', 'find', 'h', 'hit', 24500, :now)"
                ),
                {"now": now},
            )
        migrate.upgrade(fresh_url)
        with engine.connect() as connection:
            one = connection.execute

            def loaded(value: object) -> dict:  # type: ignore[type-arg]
                return json.loads(value) if isinstance(value, str) else value  # type: ignore[return-value]

            settings = loaded(one(sa.text("SELECT settings FROM workspaces")).scalar_one())
            grant = one(sa.text("SELECT step, amount, note FROM credit_grants")).one()
            overrides = {
                key: (loaded(value), revoked is not None)
                for key, value, revoked in one(
                    sa.text("SELECT key, value, revoked_at FROM entitlement_overrides")
                )
            }
            data = loaded(one(sa.text("SELECT data FROM platform_settings")).scalar_one())
            credits = one(sa.text("SELECT credits_milli FROM provider_calls")).scalar_one()
        assert settings == {"budget_per_prospect_credits": 50}
        assert (grant.step, grant.amount) == ("manual", 60) and "converted" in grant.note
        assert overrides == {
            "limit.manual": ({"value": 20}, True),  # withdrawn
            "max_prospect_budget": ({"value": 25}, False),
        }
        assert [p["code"] for p in data["plans"]] == ["free", "starter", "pro"]
        assert credits == 0  # past calls are not converted
        migrate.downgrade(fresh_url, "0028")
        with engine.connect() as connection:
            back = connection.execute(sa.text("SELECT settings FROM workspaces")).scalar_one()
        assert loaded(back) == {"budget_per_prospect_micro_usd": 500_000}
    finally:
        engine.dispose()


def test_matching_roles_is_a_nullable_column_that_downgrade_takes_away_again(
    fresh_url: str,
) -> None:
    """Migration 0047: ``companies.matching_roles`` is nullable with no default, so code from
    before it keeps working, and a company that existed before has NULL (never read)."""

    def columns() -> dict[str, bool]:
        engine = create_engine(fresh_url)
        try:
            return {
                c["name"]: bool(c["nullable"]) for c in inspect(engine).get_columns("companies")
            }
        finally:
            engine.dispose()

    migrate.upgrade(fresh_url, "0046")
    assert "matching_roles" not in columns()
    migrate.upgrade(fresh_url)
    assert columns()["matching_roles"] is True
    migrate.downgrade(fresh_url, "0046")
    assert "matching_roles" not in columns()
    migrate.upgrade(fresh_url)
    assert columns()["matching_roles"] is True


def test_profiles_saved_before_0060_become_their_first_version(fresh_url: str) -> None:
    """Migration 0060 backs up what people saved: each live workspace's profile and each
    campaign's who-we-look-for part become the first earlier version; an empty profile does not."""
    migrate.upgrade(fresh_url, "0059")
    engine = create_engine(fresh_url)
    now = "2026-12-10 00:00:00+00:00"
    try:
        with engine.begin() as connection:
            for ws, profile in (("w1", {"signature_name": "Sam"}), ("w2", {})):
                connection.execute(
                    sa.text(
                        "INSERT INTO workspaces (id, name, slug, join_code, status, "
                        "sender_profile, settings, created_at, updated_at) VALUES (:id, :id, :id, "
                        ":code, 'active', :profile, '{}', :now, :now)"
                    ),
                    {
                        "id": ws,
                        "code": f"CODE000{ws[-1]}",
                        "profile": json.dumps(profile),
                        "now": now,
                    },
                )
            connection.execute(
                sa.text(
                    "INSERT INTO campaigns (id, workspace_id, name, target_titles, "
                    "research_questions, cadence_days, min_fit_score, status, icp_brief, "
                    "created_at, updated_at) VALUES ('c1', 'w1', 'default', '[\"CTO\"]', '[]', "
                    "'[]', 60, 'active', '{\"summary\": \"fintech\"}', :now, :now)"
                ),
                {"now": now},
            )
        migrate.upgrade(fresh_url)
        with engine.connect() as connection:
            rows = connection.execute(
                sa.text("SELECT workspace_id, kind, campaign_id, data FROM profile_versions")
            ).all()
    finally:
        engine.dispose()
    found = {(r[0], r[1], r[2]) for r in rows}
    assert found == {("w1", "sender_profile", None), ("w1", "campaign", "c1")}
    data = {r[1]: (json.loads(r[3]) if isinstance(r[3], str) else r[3]) for r in rows}
    assert data["sender_profile"] == {"signature_name": "Sam"}
    assert data["campaign"]["target_titles"] == ["CTO"]
    assert data["campaign"]["icp_brief"] == {"summary": "fintech"}
