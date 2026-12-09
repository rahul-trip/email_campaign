"""A job seeker's list of open roles over the API (GET /api/roles): close and related titles,
the order, the filters, the counts, paging, a profile change re-sorting it, and who may read
it. Every company is invented."""

from __future__ import annotations

# ruff: noqa: F811  (fixtures are imported from test_open_roles, then used by name)
from typing import Any

from fastapi import FastAPI
from fastapi.testclient import TestClient

from outbound.db.platform import PlatformUnitOfWorkFactory
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.enums import MembershipRole, WorkspaceKind
from outbound.services.workspaces import create_workspace
from tests.api.conftest import Api, add_user, sign_in
from tests.api.test_open_roles import (  # noqa: F401
    FakeBoard,
    app,
    board,
    company,
    jo,
    seeker_ws,
    seller,
)


def role(title: str, published: str = "", **more: Any) -> dict[str, Any]:
    return {
        "title": title,
        "place": "Remote",
        "remote": "yes",
        "team": "",
        "published": published,
        "url": f"https://jobs.example/{title.replace(' ', '-')}",
        "source": "board",
        "match": True,
        **more,
    }


def seed(factory: UnitOfWorkFactory, ws: str) -> None:
    with factory(ws) as uow:  # a role they look for, and a theme that makes a platform role related
        uow.own_workspace.set_sender_profile(
            {"roles_sought": ["Backend Engineer"], "mission": "platform tools"}
        )
        uow.commit()
    company(
        factory,
        ws,
        "acme.example",
        research={
            "open_roles": [
                role("Backend Engineer", "2026-11-01"),
                role("Senior Backend Engineer", "2026-11-20"),
                role("Office Manager"),  # no match: not listed
                role("Data Analyst", "2026-11-25"),  # not a role they look for, not listed
            ],
            "open_roles_read_at": "2026-12-01T10:00:00+00:00",
        },
    )
    company(
        factory,
        ws,
        "zed.example",
        research={
            "open_roles": [role("Backend Engineer"), role("Platform Engineer", "2026-11-30")],
            "open_roles_read_at": "2026-12-03T10:00:00+00:00",
        },
    )
    company(factory, ws, "nothing.example")  # never researched
    company(factory, ws, "blank.example", research={"summary": "no roles key"})


def titles(body: dict[str, Any]) -> list[tuple[str, str]]:
    return [(i["company_id"][:0] + i["domain"], i["title"]) for i in body["items"]]


def test_close_then_related_newest_first_and_counts(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    seed(factory, seeker_ws)
    body = jo.get("/api/roles").json()
    got = [(i["domain"], i["title"], i["closeness"]) for i in body["items"]]
    close = [g for g in got if g[2] == "close"]
    related = [g for g in got if g[2] == "related"]
    assert got == close + related and close and related
    assert body["close"] == len(close) and body["related"] == len(related)
    assert body["total"] == len(got) and body["companies"] == 2
    assert not any(t == "Office Manager" for _, t, _ in got)
    # within close: dated newest first, undated last
    dates = [i["published"] for i in body["items"] if i["closeness"] == "close"]
    assert dates == sorted([d for d in dates if d], reverse=True) + [d for d in dates if not d]
    assert body["read_at"] == "2026-12-03T10:00:00+00:00"
    first = body["items"][0]
    assert set(first) == {
        "company_id", "company_name", "domain", "title", "place", "remote", "team",
        "published", "url", "source", "closeness", "contact", "why",
    }  # fmt: skip
    assert first["url"].startswith("https://jobs.example/")


def test_closeness_filter_keeps_the_counts_of_the_whole_set(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    seed(factory, seeker_ws)
    everything = jo.get("/api/roles").json()
    only = jo.get("/api/roles", params={"closeness": "close"}).json()
    assert {i["closeness"] for i in only["items"]} == {"close"}
    assert only["total"] == everything["close"]
    assert (only["close"], only["related"]) == (everything["close"], everything["related"])
    rel = jo.get("/api/roles", params={"closeness": "related"}).json()
    assert rel["total"] == everything["related"]
    assert {i["closeness"] for i in rel["items"]} <= {"related"}


def test_text_filter_matches_title_or_company_and_counts_follow_it(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    seed(factory, seeker_ws)
    by_company = jo.get("/api/roles", params={"q": "ZED"}).json()
    assert {i["domain"] for i in by_company["items"]} == {"zed.example"}
    assert by_company["companies"] == 1
    by_title = jo.get("/api/roles", params={"q": "platform"}).json()
    assert [i["title"] for i in by_title["items"]] == ["Platform Engineer"]
    assert by_title["close"] + by_title["related"] == 1
    assert jo.get("/api/roles", params={"q": "nonesuch"}).json()["total"] == 0


def test_paging_slices_the_list_but_not_the_counts(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    seed(factory, seeker_ws)
    full = jo.get("/api/roles").json()
    page = jo.get("/api/roles", params={"limit": 2, "offset": 1}).json()
    assert page["items"] == full["items"][1:3]
    assert page["total"] == full["total"]
    assert jo.get("/api/roles", params={"limit": 201}).status_code == 422


def test_a_profile_change_resorts_the_list(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    seed(factory, seeker_ws)
    before = jo.get("/api/roles").json()
    assert any(
        i["title"] == "Backend Engineer" for i in before["items"] if i["closeness"] == "close"
    )
    with factory(seeker_ws) as uow:
        uow.own_workspace.set_sender_profile({"roles_sought": ["Data Analyst"]})
        uow.commit()
    after = jo.get("/api/roles").json()
    top = [i["title"] for i in after["items"] if i["closeness"] == "close"]
    assert "Data Analyst" in top and "Backend Engineer" not in top


def test_another_workspaces_roles_are_not_listed(
    jo: Api, factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, seeker_ws: str
) -> None:
    other = create_workspace(factory, platform, "Bo Jobs", kind=WorkspaceKind.JOB_SEEKER).id
    with factory(other) as uow:
        uow.own_workspace.set_sender_profile({"roles_sought": ["Backend Engineer"]})
        uow.commit()
    company(factory, other, "theirs.example", research={"open_roles": [role("Backend Engineer")]})
    assert jo.get("/api/roles").json()["total"] == 0


def test_a_seller_gets_not_found(seller: Api) -> None:
    assert seller.get("/api/roles").status_code == 404


def test_a_member_reads_and_a_signed_out_caller_does_not(
    app: FastAPI, jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    seed(factory, seeker_ws)
    add_user(app, "member@jobs.example", seeker_ws, MembershipRole.MEMBER)
    member = sign_in(app, "member@jobs.example", seeker_ws)
    assert member.get("/api/roles").status_code == 200
    assert TestClient(app).get("/api/roles").status_code in (401, 403)


def test_companies_without_research_are_skipped(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    company(factory, seeker_ws, "never.example")
    body = jo.get("/api/roles").json()
    assert body == {
        "items": [],
        "total": 0,
        "close": 0,
        "related": 0,
        "companies": 0,
        "read_at": None,
        "yc_jobs": [],
    }


def test_remote_posted_and_contact_filters(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    from datetime import date, timedelta

    with factory(seeker_ws) as uow:
        uow.own_workspace.set_sender_profile({"roles_sought": ["Backend Engineer"]})
        uow.commit()
    recent = (date.today() - timedelta(days=3)).isoformat()
    old = (date.today() - timedelta(days=60)).isoformat()
    company(
        factory,
        seeker_ws,
        "acme.example",
        research={
            "open_roles": [
                role("Backend Engineer", recent, remote="yes"),
                role("Senior Backend Engineer", old, remote="no"),
                role("Staff Backend Engineer", ""),
            ]
        },
    )

    def got(**p: Any) -> set[str]:
        return {i["title"] for i in jo.get("/api/roles", params=p).json()["items"]}

    assert got(remote="no") == {"Senior Backend Engineer"}
    assert got(posted_days=7) == {"Backend Engineer"}  # undated is not "within"
    assert got(posted_days=90) == {"Backend Engineer", "Senior Backend Engineer"}
    assert got(contact="ready") == set()
    assert got(remote="yes", posted_days=7) == {"Backend Engineer"}
    assert jo.get("/api/roles", params={"remote": "maybe"}).status_code == 422
    assert jo.get("/api/roles", params={"posted_days": 0}).status_code == 422
