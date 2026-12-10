"""The desk's routes (Today for a job seeker): what happened while away, the feed of what was
done, the outcomes of the week, approving the notes that pass, and the reason line on a slim
review item. Sellers keep their answers exactly."""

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
from outbound.db.platform import PlatformUnitOfWorkFactory
from outbound.db.types import utcnow
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.enums import (
    CompanySource,
    CompanyStatus,
    ContactSource,
    EntityType,
    MembershipRole,
    MessageState,
    Provenance,
    WorkspaceKind,
)
from outbound.providers.adapters.transactional_email import LogEmail
from outbound.services.workspaces import create_workspace
from tests.api.conftest import ADMIN, Api, add_user, sign_in
from tests.db.test_candidate_sources import SeekerLlm

JO, MEMBER = "jo@jobs.example", "member@jobs.example"


@pytest.fixture
def app(engine: Engine, platform_engine: Engine, outbox: LogEmail, ws: str) -> Iterator[FastAPI]:
    container = container_for(Settings(_env_file=None), engine, platform_engine)
    built = create_app(ServicesFactory(container, writer=SeekerLlm()), web_dist=None, email=outbox)
    add_user(built, ADMIN, ws)
    yield built


@pytest.fixture
def seeker_ws(factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory) -> str:
    return create_workspace(factory, platform, "Jo Jobs", kind=WorkspaceKind.JOB_SEEKER).id


@pytest.fixture
def jo(app: FastAPI, seeker_ws: str) -> Api:
    add_user(app, JO, seeker_ws, MembershipRole.ADMIN)
    return sign_in(app, JO, seeker_ws)


@pytest.fixture
def seller(app: FastAPI, ws: str) -> Api:
    return sign_in(app, ADMIN, ws)


def company(factory: UnitOfWorkFactory, ws: str, domain: str, **fields: Any) -> str:
    with factory(ws) as uow:
        made = uow.companies.create(domain=domain, source=CompanySource.MANUAL)
        if fields:
            uow.companies.update_fields(made.id, fields, actor="system", expected_version=1)
        uow.commit()
        return made.id


def note(
    factory: UnitOfWorkFactory,
    ws: str,
    company_id: str,
    n: int,
    report: dict[str, Any] | None = None,
    *,
    ready: bool = True,
) -> str:
    """A note waiting for review. ``ready`` also moves its company to copy_ready, as the engine
    does (with the status events that go with it)."""
    with factory(ws) as uow:
        if ready:
            for step in ("researched", "qualified", "contacts_found", "email_ready", "copy_ready"):
                version = uow.companies.get(company_id).row_version
                uow.companies.transition(
                    company_id, CompanyStatus(step), expected_version=version, reason="test"
                )
        contact = uow.contacts.add(company_id, rank=1, source=ContactSource.OPERATOR)
        address = uow.emails.add(contact.id, f"p{n}@c{n}.example", Provenance.API_DATABASE)
        made = uow.messages.create(
            company_id=company_id, contact_id=contact.id, contact_email_id=address.id,
            step=0, subject="Hi", generated_body="Hello there", state=MessageState.GENERATED,
            lint_report=report,
        )  # fmt: skip
        uow.commit()
        return made.id


def moved(factory: UnitOfWorkFactory, ws: str, company_id: str, **data: Any) -> None:
    with factory(ws) as uow:
        uow.events.append(EntityType.COMPANY, company_id, "status_changed", "system", data)
        uow.commit()


# ------------------------------------------------------------------------------ away


def test_away_counts_what_the_history_records_since_the_moment(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    a, b, c = (company(factory, seeker_ws, f"{n}.com") for n in "abc")
    for cid in (a, b, c):
        moved(factory, seeker_ws, cid, to="researched")
    moved(factory, seeker_ws, a, to="qualified")
    moved(factory, seeker_ws, b, to="held", hold_reason="catch_all_unverified")
    moved(factory, seeker_ws, c, to="held", hold_reason="catch_all_unverified")
    note(factory, seeker_ws, a, 1, ready=False)
    got = jo.get("/api/today/away").json()
    assert (got["read"], got["worth_your_time"], got["written"]) == (3, 1, 1)
    assert got["held"] == [
        {"reason": "address on a server that accepts every address, not proven", "count": 2}
    ]
    assert got["paused"] is False
    future = (utcnow() + timedelta(hours=1)).isoformat()  # a moment ahead falls back to 24 hours
    assert jo.get("/api/today/away", params={"since": future}).json()["read"] == 3
    old = (utcnow() - timedelta(days=400)).isoformat()  # never further back than 30 days
    assert jo.get("/api/today/away", params={"since": old}).status_code == 200


def test_away_says_paused_when_the_engine_is_stopped(jo: Api) -> None:
    assert jo.post("/api/engine/stop").status_code == 200
    assert jo.get("/api/today/away").json()["paused"] is True


def test_away_is_this_workspaces_only(
    jo: Api, seller: Api, factory: UnitOfWorkFactory, ws: str, seeker_ws: str
) -> None:
    moved(factory, ws, company(factory, ws, "x.com"), to="researched")
    assert jo.get("/api/today/away").json()["read"] == 0
    assert seller.get("/api/today/away").json()["read"] == 1  # a seller may read it too


# ------------------------------------------------------------------------------ feed


def test_the_feed_is_plain_newest_first_and_pages_back(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    a = company(factory, seeker_ws, "a.com")
    b = company(factory, seeker_ws, "b.com", name="Bee Co")
    moved(factory, seeker_ws, a, to="researched")
    moved(factory, seeker_ws, b, to="failed", kind="error", failed_stage="research")
    note(factory, seeker_ws, a, 1, ready=False)
    rows = jo.get("/api/activity/feed").json()
    assert [r["action"] for r in rows] == [
        "Wrote a note",
        "Could not finish this one",
        "Read the company's site",
    ]
    failed = rows[1]
    assert failed["company_name"] == "Bee Co" and failed["fix"] == "retry"
    assert failed["why_url"] == f"/leads/{b}#journey"
    assert rows[0]["fix"] is None and rows[0]["company_name"] == "a.com"
    page = jo.get("/api/activity/feed", params={"limit": 1}).json()
    older = jo.get("/api/activity/feed", params={"before": page[0]["at"], "limit": 5}).json()
    assert len(page) == 1 and all(r["at"] <= page[0]["at"] for r in older)


def test_the_feed_never_shows_another_workspaces_work(
    jo: Api, factory: UnitOfWorkFactory, ws: str
) -> None:
    moved(factory, ws, company(factory, ws, "x.com"), to="researched")
    assert jo.get("/api/activity/feed").json() == []


# ------------------------------------------------------------------------------ outcomes


def test_outcomes_count_the_weeks_records_and_zero_is_zero(
    jo: Api, seller: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    empty = jo.get("/api/reports/outcomes").json()
    assert empty == {
        "days": 7,
        "counts": {"replied": 0, "interview": 0, "not_here": 0, "no": 0},
        "recent": [],
    }
    a, b = company(factory, seeker_ws, "a.com", name="Acme"), company(factory, seeker_ws, "b.com")
    jo.put(f"/api/companies/{a}/outcome", json={"outcome": "interview"})
    jo.put(f"/api/companies/{b}/outcome", json={"outcome": "no"})
    week = jo.get("/api/reports/outcomes").json()
    assert week["counts"] == {"replied": 0, "interview": 1, "not_here": 0, "no": 1}
    assert {r["name"] for r in week["recent"]} == {"Acme", "b.com"}
    assert seller.get("/api/reports/outcomes").status_code == 409  # job seekers only


# ------------------------------------------------------------------------------ approve-passing


def state_of(factory: UnitOfWorkFactory, ws: str, message_id: str) -> MessageState:
    with factory(ws) as uow:
        return uow.messages.get(message_id).state


def test_only_the_notes_that_pass_every_check_are_approved(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    clean = note(factory, seeker_ws, company(factory, seeker_ws, "a.com"), 1)
    flagged = note(
        factory, seeker_ws, company(factory, seeker_ws, "b.com"), 2,
        {"flagged": True, "issues": [{"rule": "weak_opener", "message": "weak opener"}]},
    )  # fmt: skip
    answer = jo.post("/api/review/approve-passing", json={"ids": [clean, flagged, "nope"]})
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert body["approved"] == [clean], body
    assert {s["id"] for s in body["skipped"]} == {flagged, "nope"}
    assert all(s["why"] for s in body["skipped"])
    assert state_of(factory, seeker_ws, clean) is MessageState.APPROVED  # a draft, not sent
    assert state_of(factory, seeker_ws, flagged) is MessageState.GENERATED
    again = jo.post("/api/review/approve-passing", json={"ids": [clean]}).json()
    assert again["approved"] == [] and again["skipped"][0]["id"] == clean  # no longer waiting


def test_a_note_with_a_page_waits_until_it_is_looked_at(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    cid = company(factory, seeker_ws, "a.com")
    mid = note(factory, seeker_ws, cid, 1)
    with factory(seeker_ws) as uow:
        token, _ = uow.proof_pages.token_for(cid)
        uow.proof_pages.save_draft(cid, token, {"headline": "x"}, actor="system")
        uow.commit()
    body = jo.post("/api/review/approve-passing", json={"ids": [mid]}).json()
    assert body["approved"] == [] and "page" in body["skipped"][0]["why"].lower()


def test_a_seller_cannot_approve_in_a_batch(
    seller: Api, factory: UnitOfWorkFactory, ws: str
) -> None:
    mid = note(factory, ws, company(factory, ws, "a.com"), 1)
    refused = seller.post("/api/review/approve-passing", json={"ids": [mid]})
    assert refused.status_code == 409 and refused.json()["code"] == "not_job_seeker"
    assert state_of(factory, ws, mid) is MessageState.GENERATED


def test_the_batch_is_bounded_and_needs_ids(jo: Api) -> None:
    assert jo.post("/api/review/approve-passing", json={"ids": []}).status_code == 422
    assert jo.post("/api/review/approve-passing", json={"ids": ["x"] * 11}).status_code == 422


def test_a_member_may_batch_approve_and_a_signed_out_caller_may_not(
    app: FastAPI, jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    add_user(app, MEMBER, seeker_ws, MembershipRole.MEMBER)
    member = sign_in(app, MEMBER, seeker_ws)
    mid = note(factory, seeker_ws, company(factory, seeker_ws, "a.com"), 1)
    assert member.post("/api/review/approve-passing", json={"ids": [mid]}).json()["approved"] == [
        mid
    ]
    jo.client.cookies.clear()
    assert jo.post("/api/review/approve-passing", json={"ids": [mid]}).status_code in (401, 403)


# ------------------------------------------------------------------------------ reason


FIT = {
    "qualification": {
        "criteria": [
            {
                "kind": "must_have", "verdict": "met", "criterion": "Hires platform engineers",
                "evidence": "Three open platform roles",
            },
        ]
    }
}  # fmt: skip


def test_a_slim_item_gives_a_job_seeker_a_reason_and_a_seller_nothing_new(
    jo: Api, seller: Api, factory: UnitOfWorkFactory, seeker_ws: str, ws: str
) -> None:
    note(factory, seeker_ws, company(factory, seeker_ws, "a.com", research=FIT), 1)
    note(factory, ws, company(factory, ws, "b.com", research=FIT, fit_reason="fits"), 2)
    [mine] = jo.get("/api/review", params={"slim": "true"}).json()
    assert mine["reason"] == "Hires platform engineers: Three open platform roles"
    assert "reason" not in jo.get("/api/review").json()[0]  # only the slim list carries it
    [theirs] = seller.get("/api/review", params={"slim": "true"}).json()
    assert "reason" not in theirs
