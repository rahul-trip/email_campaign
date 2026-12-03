"""A job seeker's hand-added company joins the workspace's one active campaign (so it is judged
against that brief and its target titles are searched) on every way in: one place, in intake.
Sellers, a given campaign, a workspace with no active campaign and merges are unchanged."""

from __future__ import annotations

import csv
import io
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from outbound.api.app import create_app
from outbound.api.deps import ServicesFactory
from outbound.bootstrap import container_for
from outbound.config import Settings
from outbound.db.platform import PlatformUnitOfWorkFactory
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.enums import CompanySource, ImportSource, MembershipRole, WorkspaceKind
from outbound.providers.adapters.transactional_email import LogEmail
from outbound.services.intake import IntakeService
from outbound.services.workspaces import create_workspace
from tests.api.conftest import add_user, sign_in
from tests.api.test_mcp import call, token_for

JO = "jo@jobs.example"


@pytest.fixture
def seeker_ws(factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory) -> str:
    return create_workspace(factory, platform, "Jo Jobs", kind=WorkspaceKind.JOB_SEEKER).id


def campaign(factory: UnitOfWorkFactory, ws: str, name: str = "backend", *, on: bool = True) -> str:
    with factory(ws) as uow:
        made = uow.campaigns.create(name, ["Head of Engineering"])
        if on:
            uow.campaigns.activate(made.id)
        uow.commit()
    return made.id


def campaign_of(factory: UnitOfWorkFactory, ws: str, domain: str) -> str | None:
    with factory(ws) as uow:
        company = uow.companies.by_domain(domain)
        assert company is not None
        return company.campaign_id


def intake(factory: UnitOfWorkFactory, ws: str) -> IntakeService:
    return IntakeService(factory, ws, None)


@pytest.mark.parametrize(
    "source", [ImportSource.UI, ImportSource.CSV, ImportSource.XLSX, ImportSource.CLI]
)
def test_every_way_in_gives_a_seekers_company_the_active_campaign(
    factory: UnitOfWorkFactory, seeker_ws: str, source: ImportSource
) -> None:
    active = campaign(factory, seeker_ws)
    intake(factory, seeker_ws).run([{"website": "lumenlabs.com"}], source=source)
    assert campaign_of(factory, seeker_ws, "lumenlabs.com") == active


def test_a_given_campaign_wins(factory: UnitOfWorkFactory, seeker_ws: str) -> None:
    campaign(factory, seeker_ws)
    other = campaign(factory, seeker_ws, "other", on=False)
    intake(factory, seeker_ws).run([{"website": "lumenlabs.com"}], campaign_id=other)
    assert campaign_of(factory, seeker_ws, "lumenlabs.com") == other


def test_with_no_active_campaign_it_stays_without_one(
    factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    campaign(factory, seeker_ws, on=False)
    with factory(seeker_ws) as uow:
        uow.session.execute(text("UPDATE campaigns SET status = 'paused'"))
        uow.commit()
    intake(factory, seeker_ws).run([{"website": "lumenlabs.com"}])
    assert campaign_of(factory, seeker_ws, "lumenlabs.com") is None


def test_a_merge_into_an_existing_lead_keeps_its_campaign(
    factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    first = campaign(factory, seeker_ws, "first", on=False)
    svc = intake(factory, seeker_ws)
    svc.run([{"website": "lumenlabs.com"}], campaign_id=first)
    second = campaign(factory, seeker_ws, "second")  # the active one now
    report = svc.run([{"website": "lumenlabs.com"}])
    assert [r.status.value for r in report.rows] == ["merged"]
    assert campaign_of(factory, seeker_ws, "lumenlabs.com") == first
    assert second != first


def test_a_discovered_company_without_a_campaign_gets_the_active_one_too(
    factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    active = campaign(factory, seeker_ws)
    intake(factory, seeker_ws).run(
        [{"website": "lumenlabs.com"}], company_source=CompanySource.DISCOVERY
    )
    assert campaign_of(factory, seeker_ws, "lumenlabs.com") == active


def test_a_sellers_company_gets_no_campaign_it_was_not_given(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    campaign(factory, ws)
    intake(factory, ws).run([{"website": "lumenlabs.com"}])
    assert campaign_of(factory, ws, "lumenlabs.com") is None


# ------------------------------------------------------------- the web and chat entries


@pytest.fixture
def app(engine: Engine, platform_engine: Engine, seeker_ws: str) -> FastAPI:
    container = container_for(Settings(_env_file=None), engine, platform_engine)
    built = create_app(ServicesFactory(container), web_dist=None, email=LogEmail())
    add_user(built, JO, seeker_ws, MembershipRole.ADMIN)
    return built


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as client:
        yield client


def test_the_web_routes_and_the_chat_tool_all_give_the_active_campaign(
    app: FastAPI, client: TestClient, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    active = campaign(factory, seeker_ws)
    jo = sign_in(app, JO, seeker_ws)

    one = jo.post("/api/targets", json={"website": "lumenlabs.com"})
    assert one.status_code == 200, one.text

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["website"])
    writer.writerow(["brightpath.com"])
    sent = jo.post(
        "/api/targets/upload",
        files={"file": ("t.csv", buffer.getvalue().encode(), "text/csv")},
        data={"preview": "false"},
    )
    assert sent.status_code == 200, sent.text

    token = token_for(app, JO, seeker_ws)
    added: dict[str, Any] = call(
        client, token, "add_targets", targets=[{"website": "northwind.com"}]
    )
    assert added["rows"]

    for domain in ("lumenlabs.com", "brightpath.com", "northwind.com"):
        assert campaign_of(factory, seeker_ws, domain) == active, domain
