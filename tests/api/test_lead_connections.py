"""How a lead's parts connect (GET /api/companies/{id}/connections): each person with the
email and LinkedIn message written for them, and the lead's open roles (a job seeker's) or
buying signals (a seller's). Every company and person is invented."""

from __future__ import annotations

# ruff: noqa: F811  (fixtures are imported from test_open_roles, then used by name)
from dataclasses import replace
from datetime import UTC, datetime

from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.actors import SYSTEM
from outbound.domain.entities import Message
from outbound.domain.enums import (
    CandidateVerdict,
    CompanySource,
    ContactSource,
    ContactStatus,
    LinkedInState,
    MessageState,
    PlanChoice,
    RunKind,
)
from outbound.domain.enums import Provenance as Pv
from outbound.services.leads import connect_people
from tests.api.conftest import Api
from tests.api.test_open_roles import (  # noqa: F401
    FakeBoard,
    app,
    board,
    company,
    jo,
    seeker_ws,
    seller,
)


def people(factory: UnitOfWorkFactory, ws: str, cid: str) -> dict[str, str]:
    """Ann has an email waiting and a LinkedIn message sent; Ben only a LinkedIn message; Cy
    nothing."""
    with factory(ws) as uow:
        ann = uow.contacts.add(cid, rank=1, source=ContactSource.SITE, full_name="Ann Lee")
        ben = uow.contacts.add(cid, rank=2, source=ContactSource.SITE, full_name="Ben Ko")
        cy = uow.contacts.add(cid, rank=3, source=ContactSource.SITE, full_name="Cy Dee")
        address = uow.emails.add(ann.id, "ann@acme.example", Pv.API_DATABASE, is_primary=True)
        email = uow.messages.create(
            company_id=cid,
            contact_id=ann.id,
            contact_email_id=address.id,
            step=1,
            subject="Hello",
            generated_body="Hi Ann",
        )
        sent = uow.linkedin.create(
            company_id=cid, contact_id=ann.id, note="n", message="m", issues=[]
        )
        uow.linkedin.transition(sent.id, LinkedInState.SENT, actor=SYSTEM)
        note = uow.linkedin.create(
            company_id=cid, contact_id=ben.id, note="n", message="m", issues=[]
        )
        uow.commit()
    return {"ann": ann.id, "ben": ben.id, "cy": cy.id, "email": email.id, "note": note.id}


def test_each_person_comes_with_their_email_and_linkedin_message(
    seller: Api, factory: UnitOfWorkFactory, ws: str
) -> None:
    cid = company(
        factory,
        ws,
        research={"news_items": [{"date": "2026-12-01", "headline": "Acme opens in Berlin"}]},
    )
    ids = people(factory, ws, cid)
    body = seller.get(f"/api/companies/{cid}/connections").json()
    assert (body["company_id"], body["domain"]) == (cid, "acme.example")
    by_id = {p["contact_id"]: p for p in body["people"]}
    ann, ben, cy = by_id[ids["ann"]], by_id[ids["ben"]], by_id[ids["cy"]]
    assert ann["name"] == "Ann Lee"
    assert ann["email"]["message_id"] == ids["email"] and ann["email"]["state"] == "generated"
    assert ann["linkedin"]["state"] == "sent" and ann["linkedin"]["sent_at"]
    assert ben["email"] is None and ben["linkedin"]["draft_id"] == ids["note"]
    assert cy["email"] is None and cy["linkedin"] is None
    # a seller sees the lead's buying signals, never roles
    assert body["signals"] == [
        {"kind": "news", "headline": "Acme opens in Berlin", "date": "2026-12-01"}
    ]
    assert (body["signals_total"], body["roles"], body["roles_total"]) == (1, [], 0)


def test_a_job_seeker_sees_the_leads_open_roles_and_no_signals(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    roles = [
        {"title": f"Backend Engineer {n}", "url": f"https://jobs.example/{n}"} for n in range(5)
    ]
    cid = company(
        factory,
        seeker_ws,
        research={"open_roles": roles, "news_items": [{"headline": "Not shown here"}]},
    )
    company(factory, seeker_ws, "other.example", research={"open_roles": roles[:1]})
    body = jo.get(f"/api/companies/{cid}/connections").json()
    assert body["people"] == []
    assert len(body["roles"]) == 3 and body["roles_total"] == 5  # a taste, with the total
    assert body["roles"][0]["url"].startswith("https://jobs.example/")
    assert (body["signals"], body["signals_total"]) == ([], 0)


def test_another_workspaces_lead_is_not_found(
    seller: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    theirs = company(factory, seeker_ws, "theirs.example")
    assert seller.get(f"/api/companies/{theirs}/connections").status_code == 404


def test_the_waiting_email_stands_for_the_person_and_the_forgotten_are_left_out(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    cid = company(factory, ws)
    with factory(ws) as uow:
        ann = uow.contacts.add(cid, rank=1, source=ContactSource.SITE, full_name="Ann Lee")
        gone = uow.contacts.add(cid, rank=2, source=ContactSource.SITE)
        address = uow.emails.add(ann.id, "ann@acme.example", Pv.API_DATABASE, is_primary=True)

        def write(step: int) -> Message:
            return uow.messages.create(
                company_id=cid,
                contact_id=ann.id,
                contact_email_id=address.id,
                step=step,
                subject="s",
                generated_body="b",
            )

        first, second = write(1), write(2)
        uow.commit()
    sent = replace(first, state=MessageState.SENT)
    cancelled = replace(second, id="cancelled", state=MessageState.CANCELLED)
    forgotten = replace(gone, status=ContactStatus.FORGOTTEN)
    [person] = connect_people([ann, forgotten], [sent, second, cancelled], [])
    assert person.contact.id == ann.id
    assert person.email is not None and person.email.id == second.id  # waiting wins
    [later] = connect_people([ann], [sent, cancelled], [])
    assert later.email is not None and later.email.id == first.id  # then the furthest along


def test_the_search_that_found_a_lead_its_campaign_and_plan_come_with_it(
    seller: Api, factory: UnitOfWorkFactory, ws: str
) -> None:
    with factory(ws) as uow:
        campaign = uow.campaigns.create("Utilities in the UK", ["CTO"])
        run_id = uow.runs.start(RunKind.PIPELINE, {"discover": 5})
        made = uow.companies.create(
            domain="found.example", source=CompanySource.DISCOVERY, campaign_id=campaign.id
        )
        uow.candidates.add(
            campaign_id=campaign.id,
            run_id=run_id,
            name="Found Co",
            name_key="found co",
            verdict=CandidateVerdict.ACCEPTED,
            company_id=made.id,
        )
        uow.lead_plans.set(
            made.id, PlanChoice.WAIT, note="", until=datetime(2027, 1, 5, tzinfo=UTC), actor="t"
        )
        uow.commit()
    body = seller.get(f"/api/companies/{made.id}/connections").json()
    assert body["found_by"]["run_id"] == run_id and body["found_by"]["kind"] == "pipeline"
    assert body["found_by"]["started_at"]
    assert body["campaign"] == {"id": campaign.id, "name": campaign.name, "active": True}
    assert body["plan"]["choice"] == "wait" and body["plan"]["until"].startswith("2027-01-05")


def test_a_lead_added_by_hand_has_no_search_and_no_plan(
    seller: Api, factory: UnitOfWorkFactory, ws: str
) -> None:
    cid = company(factory, ws, "byhand.example")
    body = seller.get(f"/api/companies/{cid}/connections").json()
    assert body["found_by"] is None and body["plan"] is None
