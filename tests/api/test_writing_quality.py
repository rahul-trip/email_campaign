"""The two writing-quality figures: first-try pass rate and flagged at Review, per workspace and
across the platform. Drafts written before attempts were recorded are unknown, never wins."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from sqlalchemy import Engine

from outbound.api.app import create_app
from outbound.api.deps import ServicesFactory
from outbound.bootstrap import container_for
from outbound.config import Settings
from outbound.db.models import MessageRow
from outbound.db.platform import PlatformUnitOfWorkFactory
from outbound.db.repositories.reports import tally_writing
from outbound.db.types import utcnow
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.enums import (
    CompanySource,
    ContactSource,
    MembershipRole,
    MessageState,
    PlatformRole,
    Provenance,
    WorkspaceKind,
)
from outbound.providers.adapters.transactional_email import LogEmail
from outbound.services.workspaces import create_workspace
from tests.api.conftest import ADMIN, Api, add_user, sign_in
from tests.db.test_candidate_sources import SeekerLlm

WRITING = "/api/reports/writing"
STAFF = "staff@platform.example"
JO = "jo@jobs.example"


@pytest.fixture
def app(engine: Engine, platform_engine: Engine, outbox: LogEmail, ws: str) -> Iterator[FastAPI]:
    container = container_for(Settings(_env_file=None), engine, platform_engine)
    built = create_app(ServicesFactory(container, writer=SeekerLlm()), web_dist=None, email=outbox)
    add_user(built, ADMIN, ws)
    add_user(built, STAFF, platform_role=PlatformRole.ADMIN)
    yield built


@pytest.fixture
def seller(app: FastAPI, ws: str) -> Api:
    return sign_in(app, ADMIN, ws)


@pytest.fixture
def staff(app: FastAPI) -> Api:
    return sign_in(app, STAFF)


def draft(
    factory: UnitOfWorkFactory,
    ws: str,
    n: int,
    report: dict[str, Any] | None,
    *,
    age_days: int = 0,
    step: int = 0,
    state: MessageState = MessageState.GENERATED,
) -> None:
    with factory(ws) as uow:
        company = uow.companies.create(domain=f"c{n}.example", source=CompanySource.MANUAL)
        contact = uow.contacts.add(company.id, rank=1, source=ContactSource.OPERATOR)
        address = uow.emails.add(contact.id, f"p{n}@c{n}.example", Provenance.API_DATABASE)
        message = uow.messages.create(
            company_id=company.id, contact_id=contact.id, contact_email_id=address.id,
            step=step, subject="Hi", generated_body="Hello", state=state, lint_report=report,
        )  # fmt: skip
        uow.session.get(MessageRow, message.id).created_at = (  # type: ignore[union-attr]
            utcnow() - timedelta(days=age_days)
        )
        uow.commit()


def fill(factory: UnitOfWorkFactory, ws: str) -> None:
    """Six drafts count (4 first-try, 1 flagged); three others must not."""
    draft(factory, ws, 1, {"flagged": False, "attempts": 1})
    draft(factory, ws, 2, {"flagged": False, "attempts": 1})
    draft(factory, ws, 3, {"flagged": False, "attempts": 1})
    draft(factory, ws, 4, {"flagged": True, "attempts": 1})
    draft(factory, ws, 5, {"flagged": False, "attempts": 2})
    draft(factory, ws, 6, {"flagged": False, "attempts": 3})
    draft(factory, ws, 7, {"flagged": True, "attempts": 1}, age_days=45)  # outside the window
    draft(factory, ws, 8, {"flagged": False, "attempts": 1}, step=1)  # a follow-up, not first
    draft(factory, ws, 9, {"flagged": False, "attempts": 1}, state=MessageState.CANCELLED)


def test_the_rates_come_from_the_drafts_written_in_the_window(
    seller: Api, factory: UnitOfWorkFactory, ws: str
) -> None:
    fill(factory, ws)
    found = seller.get(WRITING).json()
    assert found == {
        "window_days": 30, "drafts": 6, "measured": 6, "first_try": 4, "first_try_rate": 0.667,
        "flagged": 1, "flagged_rate": 0.167,
    }  # fmt: skip
    wider = seller.get(WRITING, params={"days": 60}).json()
    assert (wider["window_days"], wider["drafts"], wider["flagged"]) == (60, 7, 2)


def test_drafts_without_a_recorded_attempt_count_are_unknown_not_first_try(
    seller: Api, factory: UnitOfWorkFactory, ws: str
) -> None:
    draft(factory, ws, 1, {"flagged": False})  # written before attempts were recorded
    draft(factory, ws, 2, None)
    only_old = seller.get(WRITING).json()
    assert (only_old["drafts"], only_old["measured"], only_old["first_try_rate"]) == (2, 0, None)
    draft(factory, ws, 3, {"flagged": False, "attempts": 2})
    draft(factory, ws, 4, {"flagged": False, "attempts": 1})
    mixed = seller.get(WRITING).json()
    assert (mixed["drafts"], mixed["measured"], mixed["first_try"]) == (4, 2, 1)
    assert mixed["first_try_rate"] == 0.5


def test_an_empty_window_has_zero_counts_and_no_rates(seller: Api) -> None:
    assert seller.get(WRITING).json() == {
        "window_days": 30, "drafts": 0, "measured": 0, "first_try": 0, "first_try_rate": None,
        "flagged": 0, "flagged_rate": None,
    }  # fmt: skip


def test_a_job_seekers_notes_are_counted_the_same_way(
    app: FastAPI, factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    seeker_ws = create_workspace(factory, platform, "Jo Jobs", kind=WorkspaceKind.JOB_SEEKER).id
    add_user(app, JO, seeker_ws, MembershipRole.ADMIN)
    jo = sign_in(app, JO, seeker_ws)
    draft(factory, seeker_ws, 1, {"flagged": False, "attempts": 1})
    draft(factory, seeker_ws, 2, {"flagged": True, "attempts": 2})
    found = jo.get(WRITING).json()
    assert (found["drafts"], found["first_try"], found["flagged"]) == (2, 1, 1)
    assert found["first_try_rate"] == 0.5 and found["flagged_rate"] == 0.5


def test_a_workspace_never_sees_another_workspaces_drafts(
    seller: Api,
    app: FastAPI,
    factory: UnitOfWorkFactory,
    platform: PlatformUnitOfWorkFactory,
    ws: str,
) -> None:
    other = create_workspace(factory, platform, "Other Co").id
    draft(factory, other, 1, {"flagged": True, "attempts": 3})
    draft(factory, ws, 2, {"flagged": False, "attempts": 1})
    assert seller.get(WRITING).json()["drafts"] == 1


def test_the_admin_overview_gives_the_platform_wide_pair(
    staff: Api, factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str
) -> None:
    other = create_workspace(factory, platform, "Other Co").id
    draft(factory, ws, 1, {"flagged": False, "attempts": 1})
    draft(factory, ws, 2, {"flagged": True, "attempts": 2})
    draft(factory, other, 3, {"flagged": False, "attempts": 1})
    draft(factory, other, 4, {"flagged": False}, age_days=40)  # outside the window
    writing = staff.get("/api/admin/overview").json()["writing"]
    assert writing == {
        "window_days": 30, "drafts": 3, "measured": 3, "first_try": 2, "first_try_rate": 0.667,
        "flagged": 1, "flagged_rate": 0.333,
    }  # fmt: skip


def test_the_writing_route_needs_the_reports_permission(app: FastAPI, ws: str) -> None:
    from fastapi.testclient import TestClient

    assert TestClient(app).get(WRITING, headers={"X-Workspace-Id": ws}).status_code == 401


def test_tally_ignores_odd_attempt_values() -> None:
    stats = tally_writing([{"attempts": True}, {"attempts": 0}, {"attempts": "1"}, {"attempts": 1}])
    assert (stats.drafts, stats.measured, stats.first_try) == (4, 1, 1)
