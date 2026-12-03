"""Workspace kinds (phase 6j): migration 0044 adds workspaces.kind, and a new workspace is a
seller unless it is made as a job seeker, with its own starting settings."""

from __future__ import annotations

from typing import Any

import pytest
import sqlalchemy as sa
from sqlalchemy import Engine, create_engine, inspect
from sqlalchemy.exc import IntegrityError

from outbound.db import migrate
from outbound.db.platform import PlatformUnitOfWorkFactory
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.enums import WorkspaceKind
from outbound.domain.policy_seeds import DEFAULT_COUNTRY_POLICIES
from outbound.services import defaults
from outbound.services.workspaces import create_workspace

NOW = "2026-12-03 00:00:00+00:00"

# The columns every workspace row has before 0044; the kind column is left out on purpose.
INSERT_WORKSPACE = (
    "INSERT INTO workspaces (id, name, slug, join_code, status, sender_profile, settings, "
    "created_at, updated_at) VALUES (:id, :name, :slug, :code, 'active', '{}', '{}', :now, :now)"
)


def insert_workspace(engine: Engine, workspace_id: str, name: str) -> None:
    with engine.begin() as connection:
        connection.execute(
            sa.text(INSERT_WORKSPACE),
            {
                "id": workspace_id,
                "name": name,
                "slug": workspace_id,
                "code": "CODE" + workspace_id[-4:].upper(),
                "now": NOW,
            },
        )


def kind_rows(engine: Engine) -> dict[str, str]:
    with engine.connect() as connection:
        return {
            row[0]: row[1] for row in connection.execute(sa.text("SELECT id, kind FROM workspaces"))
        }


# ----------------------------------------------------------------------- the migration


def test_a_workspace_that_existed_before_is_a_seller(fresh_url: str) -> None:
    migrate.upgrade(fresh_url, "0043")
    engine = create_engine(fresh_url)
    try:
        insert_workspace(engine, "w1", "Old Ltd")
        migrate.upgrade(fresh_url, "0044")
        assert kind_rows(engine) == {"w1": "seller"}
    finally:
        engine.dispose()


def test_code_that_does_not_know_the_column_still_gets_a_seller(fresh_url: str) -> None:
    migrate.upgrade(fresh_url, "0044")
    engine = create_engine(fresh_url)
    try:
        insert_workspace(engine, "w2", "Deploy Ltd")  # an old app during a deploy
        assert kind_rows(engine) == {"w2": "seller"}
    finally:
        engine.dispose()


INSERT_WITH_KIND = (
    "INSERT INTO workspaces (id, name, slug, join_code, status, sender_profile, settings, "
    "kind, created_at, updated_at) VALUES (:id, 'Bad', 'bad', 'CODE0003', 'active', '{}', '{}', "
    ":kind, :now, :now)"
)


@pytest.mark.parametrize("kind", ["recruiter", None], ids=["unknown_value", "null"])
def test_the_database_refuses_an_unknown_kind_and_a_null_kind(
    fresh_url: str, kind: str | None
) -> None:
    migrate.upgrade(fresh_url, "0044")
    engine = create_engine(fresh_url)
    try:
        with pytest.raises(IntegrityError), engine.begin() as connection:
            connection.execute(sa.text(INSERT_WITH_KIND), {"id": "w3", "kind": kind, "now": NOW})
        assert kind_rows(engine) == {}
    finally:
        engine.dispose()


def test_downgrading_removes_the_column_and_keeps_the_workspace(fresh_url: str) -> None:
    migrate.upgrade(fresh_url, "0043")
    engine = create_engine(fresh_url)
    try:
        insert_workspace(engine, "w5", "Keep Ltd")
        migrate.upgrade(fresh_url, "0044")
        migrate.downgrade(fresh_url, "0043")
        assert "kind" not in {c["name"] for c in inspect(engine).get_columns("workspaces")}
        with engine.connect() as connection:
            rows = connection.execute(sa.text("SELECT id, name FROM workspaces")).all()
        assert [tuple(row) for row in rows] == [("w5", "Keep Ltd")]

        migrate.upgrade(fresh_url, "0044")
        assert kind_rows(engine) == {"w5": "seller"}
    finally:
        engine.dispose()


# ----------------------------------------------------------------------- the services


def test_a_new_workspace_without_a_kind_is_a_seller_with_the_default_settings(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    made = create_workspace(factory, platform, "Acme Ltd")
    with platform() as p:
        stored = p.workspaces.get(made.id)
    assert stored is not None
    assert stored.kind is WorkspaceKind.SELLER
    assert stored.settings == defaults.default_workspace_settings()


def test_the_default_settings_are_the_sellers_with_the_email_lengths_of_a_sales_email() -> None:
    assert defaults.default_workspace_settings() == defaults.default_workspace_settings(
        WorkspaceKind.SELLER
    )
    settings = defaults.default_workspace_settings()
    assert settings["email_min_words"] == 120
    assert settings["email_max_words"] == 200


def test_a_job_seeker_workspace_has_shorter_emails_and_the_same_other_settings(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    seller = create_workspace(factory, platform, "Acme Ltd")
    seeker = create_workspace(factory, platform, "Jo Jobs", kind=WorkspaceKind.JOB_SEEKER)
    with platform() as p:
        stored_seeker = p.workspaces.get(seeker.id)
        stored_seller = p.workspaces.get(seller.id)
    assert stored_seeker is not None and stored_seller is not None
    assert stored_seeker.kind is WorkspaceKind.JOB_SEEKER
    assert stored_seeker.settings["email_min_words"] == 50
    assert stored_seeker.settings["email_max_words"] == 125
    assert stored_seeker.settings == {
        **stored_seller.settings, "email_min_words": 50, "email_max_words": 125,
    }  # fmt: skip


def test_a_job_seeker_workspace_starts_with_the_same_rows_as_a_sellers(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    seller = create_workspace(factory, platform, "Acme Ltd")
    seeker = create_workspace(factory, platform, "Jo Jobs", kind=WorkspaceKind.JOB_SEEKER)

    def starting_rows(ws: str) -> tuple[int, list[tuple[str, tuple[str, ...]]]]:
        with factory(ws) as uow:
            policies = len(uow.policies.all())
            campaigns = [(c.name, c.target_titles) for c in uow.campaigns.all()]
        return policies, campaigns

    assert starting_rows(seller.id) == (len(DEFAULT_COUNTRY_POLICIES), [("default", ())])
    assert starting_rows(seeker.id) == starting_rows(seller.id)


def test_reading_the_job_seeker_settings_does_not_change_the_default() -> None:
    seeker_settings: dict[str, Any] = defaults.default_workspace_settings(WorkspaceKind.JOB_SEEKER)
    seeker_settings["email_min_words"] = 1  # a caller changing what it was given
    again = defaults.default_workspace_settings()
    assert again["email_min_words"] == 120
    assert again["email_max_words"] == 200
