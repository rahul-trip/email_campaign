"""Open roles are listed for a job seeker whether or not anyone at the company can be written
to: roles discovery confirmed at a company that never became a lead, and roles at a lead that
stopped for want of a person. Each role once. Every company is invented."""

from __future__ import annotations

# ruff: noqa: F811  (fixtures are imported from test_open_roles, then used by name)
from typing import Any

from sqlalchemy import update

from outbound.db.models import CompanyRow
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.enums import CandidateVerdict, CompanyStatus, FailureKind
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

URL = "https://jobs.lever.co/fabrikam/7a1b0000-0000-4000-8000-00000000000a"


def role(title: str, url: str, **more: Any) -> dict[str, Any]:
    return {"title": title, "place": "Pune", "remote": "no", "team": "", "published": "",
            "url": url, "source": "board", "match": True, **more}  # fmt: skip


def candidate(
    factory: UnitOfWorkFactory, ws: str, name: str, roles: list[dict[str, Any]], **more: Any
) -> None:
    with factory(ws) as uow:
        uow.candidates.add(
            campaign_id=uow.campaigns.all()[0].id, run_id=None, name=name,
            name_key=name.lower(), verdict=more.pop("verdict", CandidateVerdict.REJECTED),
            sources=["role_search"], roles=roles, **more,
        )  # fmt: skip
        uow.commit()


def failed_for_want_of_a_person(factory: UnitOfWorkFactory, ws: str, cid: str) -> None:
    with factory(ws) as uow:
        uow.session.execute(
            update(CompanyRow)
            .where(CompanyRow.id == cid, CompanyRow.workspace_id == ws)
            .values(status=CompanyStatus.FAILED, failure_kind=FailureKind.NO_PERSON, attempts=9)
        )
        uow.commit()


def test_a_role_at_a_screened_out_company_is_listed_with_no_contact(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    candidate(factory, seeker_ws, "Fabrikam", [role("Backend Engineer", URL)])
    [item] = jo.get("/api/roles").json()["items"]
    assert item["company_id"] is None and item["company_name"] == "Fabrikam"
    assert item["contact"] == "none" and item["url"] == URL
    assert item["closeness"] == "close" and item["why"]


def test_a_role_at_a_lead_that_found_nobody_is_listed_with_no_contact(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    cid = company(
        factory, seeker_ws, "fabrikam.dev", research={"open_roles": [role("Backend Engineer", URL)]}
    )
    failed_for_want_of_a_person(factory, seeker_ws, cid)
    [item] = jo.get("/api/roles").json()["items"]
    assert item["company_id"] == cid and item["contact"] == "none"


def test_a_lead_still_at_work_is_searching_and_its_discovery_roles_are_not_listed_twice(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    cid = company(
        factory, seeker_ws, "fabrikam.dev", research={"open_roles": [role("Backend Engineer", URL)]}
    )
    other = "https://jobs.lever.co/fabrikam/other"
    candidate(
        factory, seeker_ws, "Fabrikam",
        [role("Backend Engineer", URL), role("Senior Backend Engineer", other)],
        verdict=CandidateVerdict.ACCEPTED, company_id=cid, domain="fabrikam.dev",
    )  # fmt: skip
    items = jo.get("/api/roles").json()["items"]
    assert sorted(i["url"] for i in items) == sorted([URL, other])  # the shared one once
    assert {i["company_id"] for i in items} == {cid}
    assert {i["contact"] for i in items} == {"searching"}


def test_a_seller_still_has_no_roles_list(seller: Api) -> None:
    assert seller.get("/api/roles").status_code == 404
