"""What came of a company, for a job seeker, through the web routes: set, shown on the list,
the lead and the quality report, filtered, kept to each kind of workspace, and invisible across
workspaces."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from outbound.api.app import create_app
from outbound.api.deps import ServicesFactory
from outbound.bootstrap import container_for
from outbound.config import Settings
from outbound.db.platform import PlatformUnitOfWorkFactory
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.enums import (
    SEEKER_OUTCOMES,
    SELLER_OUTCOMES,
    CompanySource,
    ContactSource,
    LinkedInState,
    MembershipRole,
    MessageState,
    PlatformRole,
    Provenance,
    WorkspaceKind,
)
from outbound.providers.adapters.transactional_email import LogEmail
from outbound.services.workspaces import create_workspace
from tests.api.conftest import ADMIN, HEADERS, Api, add_user, sign_in
from tests.db.test_candidate_sources import SeekerLlm

JO, BO, MEMBER, STAFF = (
    "jo@jobs.example",
    "bo@jobs.example",
    "member@jobs.example",
    "staff@platform.example",
)
QUALITY = "/api/reports/quality"


@pytest.fixture
def app(engine: Engine, platform_engine: Engine, outbox: LogEmail, ws: str) -> Iterator[FastAPI]:
    container = container_for(Settings(_env_file=None), engine, platform_engine)
    built = create_app(ServicesFactory(container, writer=SeekerLlm()), web_dist=None, email=outbox)
    add_user(built, ADMIN, ws)  # the seller workspace's admin
    yield built


@pytest.fixture
def seeker_ws(factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory) -> str:
    return create_workspace(factory, platform, "Jo Jobs", kind=WorkspaceKind.JOB_SEEKER).id


@pytest.fixture
def other_seeker_ws(factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory) -> str:
    return create_workspace(factory, platform, "Bo Jobs", kind=WorkspaceKind.JOB_SEEKER).id


@pytest.fixture
def jo(app: FastAPI, seeker_ws: str) -> Api:
    add_user(app, JO, seeker_ws, MembershipRole.ADMIN)
    return sign_in(app, JO, seeker_ws)


@pytest.fixture
def seller(app: FastAPI, ws: str) -> Api:
    return sign_in(app, ADMIN, ws)


def lead(factory: UnitOfWorkFactory, ws: str, domain: str = "acme.com") -> str:
    with factory(ws) as uow:
        company = uow.companies.create(domain=domain, source=CompanySource.MANUAL)
        uow.commit()
        return company.id


def reach(
    factory: UnitOfWorkFactory,
    ws: str,
    company_id: str,
    *,
    email: MessageState | None = None,
    linkedin: LinkedInState | None = None,
) -> None:
    with factory(ws) as uow:
        contact = uow.contacts.add(company_id, rank=1, source=ContactSource.OPERATOR)
        if email is not None:
            address = uow.emails.add(
                contact.id, f"sam@{company_id[-8:]}.example", Provenance.API_DATABASE
            )
            uow.messages.create(
                company_id=company_id, contact_id=contact.id, contact_email_id=address.id,
                step=0, subject="Hello", generated_body="Hi", state=email,
            )  # fmt: skip
        if linkedin is not None:
            written = uow.linkedin.create(
                company_id=company_id, contact_id=contact.id, note="n", message="m", issues=[]
            )
            if linkedin is LinkedInState.SENT:
                uow.linkedin.transition(written.id, LinkedInState.SENT, actor="user:jo")
        uow.commit()


def put(api: Api, company_id: str, outcome: str | None) -> object:
    return api.put(f"/api/companies/{company_id}/outcome", json={"outcome": outcome})


def test_an_outcome_is_set_shown_and_cleared_through_the_web_routes(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    company_id = lead(factory, seeker_ws)
    saved = put(jo, company_id, "interview")
    assert saved.status_code == 200, saved.text  # type: ignore[attr-defined]
    answer = saved.json()  # type: ignore[attr-defined]
    assert set(answer) == {"outcome"} and answer["outcome"]["outcome"] == "interview"
    assert answer["outcome"]["updated_at"]
    detail = jo.get(f"/api/companies/{company_id}").json()
    assert detail["outcome"]["outcome"] == "interview"
    [row] = jo.get("/api/companies").json()["items"]
    assert row["outcome"]["outcome"] == "interview"
    changed = put(jo, company_id, "no").json()  # type: ignore[attr-defined]
    assert changed["outcome"]["outcome"] == "no"
    cleared = put(jo, company_id, None)
    assert cleared.status_code == 200 and cleared.json() == {"outcome": None}  # type: ignore[attr-defined]
    detail = jo.get(f"/api/companies/{company_id}").json()
    assert "outcome" not in detail  # nothing recorded: the key is left out
    [row] = jo.get("/api/companies").json()["items"]
    assert "outcome" not in row


@pytest.mark.parametrize("value", [o.value for o in SEEKER_OUTCOMES])
def test_each_of_the_four_values_is_accepted(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str, value: str
) -> None:
    company_id = lead(factory, seeker_ws)
    assert put(jo, company_id, value).json()["outcome"]["outcome"] == value  # type: ignore[attr-defined]


def test_a_bad_value_or_an_unknown_company_is_refused(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    company_id = lead(factory, seeker_ws)
    assert put(jo, company_id, "maybe").status_code == 422  # type: ignore[attr-defined]
    assert jo.put(f"/api/companies/{company_id}/outcome", json={}).status_code == 422
    assert put(jo, "nope", "no").status_code == 404  # type: ignore[attr-defined]


@pytest.mark.parametrize("value", [o.value for o in SELLER_OUTCOMES])
def test_a_seller_records_the_sellers_four_outcomes(
    seller: Api, factory: UnitOfWorkFactory, ws: str, value: str
) -> None:
    company_id = lead(factory, ws)
    saved = put(seller, company_id, value)
    assert saved.status_code == 200, saved.text  # type: ignore[attr-defined]
    assert saved.json()["outcome"]["outcome"] == value  # type: ignore[attr-defined]
    assert seller.get(f"/api/companies/{company_id}").json()["outcome"]["outcome"] == value
    [row] = seller.get("/api/companies", params={"outcome": value}).json()["items"]
    assert row["id"] == company_id
    assert put(seller, company_id, None).json() == {"outcome": None}  # type: ignore[attr-defined]


@pytest.mark.parametrize("value", ["interview", "not_here"])
def test_a_seller_is_refused_a_job_seekers_outcome_and_nothing_is_written(
    seller: Api, factory: UnitOfWorkFactory, ws: str, value: str
) -> None:
    company_id = lead(factory, ws)
    refused = put(seller, company_id, value)
    assert refused.status_code == 409  # type: ignore[attr-defined]
    assert refused.json()["code"] == "outcome_not_for_workspace"  # type: ignore[attr-defined]
    with factory(ws) as uow:
        assert uow.lead_outcomes.counts()["contacted"] == 0
        assert uow.lead_outcomes.get(company_id) is None


@pytest.mark.parametrize("value", ["meeting", "not_now"])
def test_a_job_seeker_is_refused_a_sellers_outcome(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str, value: str
) -> None:
    company_id = lead(factory, seeker_ws)
    refused = put(jo, company_id, value)
    assert refused.status_code == 409  # type: ignore[attr-defined]
    assert refused.json()["code"] == "outcome_not_for_workspace"  # type: ignore[attr-defined]


def test_the_quality_report_counts_a_sellers_outcomes(
    seller: Api, factory: UnitOfWorkFactory, ws: str
) -> None:
    assert "outcomes" not in seller.get(QUALITY).json()  # none recorded yet: as it was
    ids = [lead(factory, ws, f"{n}.com") for n in "abcd"]
    reach(factory, ws, ids[0], email=MessageState.SENT)  # waiting
    put(seller, ids[1], "meeting")
    put(seller, ids[2], "not_now")
    put(seller, ids[3], "no")
    assert seller.get(QUALITY).json()["outcomes"] == {
        "contacted": 4, "waiting": 1, "replied": 0, "meeting": 1, "not_now": 1, "no": 1,
    }  # fmt: skip


def test_a_seller_sees_no_outcome_in_a_list_or_a_lead_until_one_is_recorded(
    seller: Api, factory: UnitOfWorkFactory, ws: str
) -> None:
    company_id = lead(factory, ws)
    reach(factory, ws, company_id, email=MessageState.SENT)
    [row] = seller.get("/api/companies").json()["items"]
    assert "outcome" not in row
    assert "outcome" not in seller.get(f"/api/companies/{company_id}").json()


def test_the_quality_report_counts_a_job_seekers_outcomes(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    assert jo.get(QUALITY).json()["outcomes"] == {
        "contacted": 0, "waiting": 0, "replied": 0, "interview": 0, "not_here": 0, "no": 0,
    }  # fmt: skip
    ids = [lead(factory, seeker_ws, f"{n}.com") for n in "abcde"]
    reach(factory, seeker_ws, ids[0], email=MessageState.SENT)  # waiting
    reach(factory, seeker_ws, ids[1], linkedin=LinkedInState.SENT)  # waiting
    reach(factory, seeker_ws, ids[2], email=MessageState.DRAFTED)  # not sent: not contacted
    put(jo, ids[3], "interview")
    put(jo, ids[4], "no")
    assert jo.get(QUALITY).json()["outcomes"] == {
        "contacted": 4, "waiting": 2, "replied": 0, "interview": 1, "not_here": 0, "no": 1,
    }  # fmt: skip


def test_the_list_filters_by_each_outcome_any_and_none(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    ids = {o.value: lead(factory, seeker_ws, f"{o.value}.com") for o in SEEKER_OUTCOMES}
    waiting = lead(factory, seeker_ws, "waiting.com")
    lead(factory, seeker_ws, "never.com")
    reach(factory, seeker_ws, waiting, linkedin=LinkedInState.SENT)
    for value, company_id in ids.items():
        put(jo, company_id, value)

    def listed(value: str) -> set[str]:
        response = jo.get("/api/companies", params={"outcome": value})
        assert response.status_code == 200, response.text
        return {c["id"] for c in response.json()["items"]}

    for value, company_id in ids.items():
        assert listed(value) == {company_id}
    assert listed("any") == set(ids.values())
    assert listed("none") == {waiting}
    assert jo.get("/api/companies", params={"outcome": "maybe"}).status_code == 422


def test_a_member_may_record_an_outcome_and_a_signed_out_caller_may_not(
    app: FastAPI, jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    company_id = lead(factory, seeker_ws)
    add_user(app, MEMBER, seeker_ws, MembershipRole.MEMBER)
    member = sign_in(app, MEMBER, seeker_ws)
    assert put(member, company_id, "replied").status_code == 200  # type: ignore[attr-defined]
    with TestClient(app) as anonymous:
        response = anonymous.put(
            f"/api/companies/{company_id}/outcome",
            json={"outcome": "no"},
            headers={**HEADERS, "X-Workspace-Id": seeker_ws},
        )
    assert response.status_code == 401 and response.json()["code"] == "unauthenticated"
    assert jo.get(f"/api/companies/{company_id}").json()["outcome"]["outcome"] == "replied"


def test_a_person_who_may_only_read_cannot_record_one(
    app: FastAPI, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    """A superadmin looks into any workspace read-only; a platform admin who is not a member
    does not look in at all."""
    company_id = lead(factory, seeker_ws)
    add_user(app, STAFF, platform_role=PlatformRole.SUPERADMIN)
    staff = sign_in(app, STAFF, seeker_ws)
    refused = put(staff, company_id, "no")
    assert refused.status_code == 403 and refused.json()["code"] == "forbidden"  # type: ignore[attr-defined]
    assert staff.get(f"/api/companies/{company_id}").status_code == 200  # reading is allowed
    add_user(app, "ops@platform.example", platform_role=PlatformRole.ADMIN)
    ops = sign_in(app, "ops@platform.example", seeker_ws)
    assert put(ops, company_id, "no").status_code == 403  # type: ignore[attr-defined]


def test_another_workspaces_company_and_outcomes_are_invisible(
    app: FastAPI,
    jo: Api,
    factory: UnitOfWorkFactory,
    seeker_ws: str,
    other_seeker_ws: str,
) -> None:
    theirs = lead(factory, other_seeker_ws, "theirs.com")
    mine = lead(factory, seeker_ws, "mine.com")
    add_user(app, BO, other_seeker_ws, MembershipRole.ADMIN)
    bo = sign_in(app, BO, other_seeker_ws)
    put(bo, theirs, "replied")
    put(jo, mine, "no")
    assert put(jo, theirs, "no").status_code == 404  # type: ignore[attr-defined]
    items = jo.get("/api/companies").json()["items"]
    assert [c["id"] for c in items] == [mine] and items[0]["outcome"]["outcome"] == "no"
    assert jo.get(f"/api/companies/{theirs}").status_code == 404
    assert jo.get("/api/companies", params={"outcome": "replied"}).json()["items"] == []
    assert jo.get(QUALITY).json()["outcomes"]["replied"] == 0
    assert bo.get(f"/api/companies/{theirs}").json()["outcome"]["outcome"] == "replied"
