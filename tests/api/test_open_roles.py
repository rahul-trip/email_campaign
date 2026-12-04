"""A job seeker's open roles over the API (S5b): reading them again, the ten-minute rule, a seller
and another workspace seeing "not found", the list filter, and the best match on Review. No test
reaches a job board: the board is a fake. Every company is invented."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from outbound import pipeline
from outbound.api.app import create_app
from outbound.api.deps import ServicesFactory
from outbound.bootstrap import container_for
from outbound.config import Settings
from outbound.db.platform import PlatformUnitOfWorkFactory
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.actors import SYSTEM
from outbound.domain.enums import CompanySource, MembershipRole, PlatformRole, WorkspaceKind
from outbound.domain.job_boards import BoardRef
from outbound.providers.adapters.transactional_email import LogEmail
from outbound.providers.errors import ProviderError
from outbound.providers.ports import JobPosting, PageLink
from outbound.services.workspaces import create_workspace
from tests.api.conftest import ADMIN, Api, add_user, sign_in
from tests.api.test_endpoints import seed_review
from tests.stages.fakes import FakeLlm

JO = "jo@jobs.example"
BOARD = {"vendor": "lever", "name": "acme", "eu": False}


class FakeBoard:
    name = "job_boards"

    def __init__(self) -> None:
        self.calls: list[BoardRef] = []
        self.postings_: list[JobPosting] | Exception = [
            JobPosting(title="Backend Engineer", place="Remote", remote="yes"),
            JobPosting(title="Account Executive", place="London"),
        ]
        self.links: list[PageLink] | Exception = []
        self.pages_asked: list[str] = []

    def careers_links(self, url: str) -> list[PageLink]:
        self.pages_asked.append(url)
        if isinstance(self.links, Exception):
            raise self.links
        return list(self.links)

    def postings(self, board: BoardRef) -> list[JobPosting]:
        self.calls.append(board)
        if isinstance(self.postings_, Exception):
            raise self.postings_
        return self.postings_


@pytest.fixture
def board(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeBoard]:
    fake = FakeBoard()

    def refuse() -> None:
        raise AssertionError("a test reached the real job boards")

    monkeypatch.setattr(pipeline, "job_board", lambda: fake)
    monkeypatch.setattr(pipeline, "build_job_board", refuse)
    yield fake


@pytest.fixture
def app(
    engine: Engine, platform_engine: Engine, outbox: LogEmail, ws: str, board: FakeBoard
) -> FastAPI:
    container = container_for(Settings(_env_file=None), engine, platform_engine)
    built = create_app(ServicesFactory(container, writer=FakeLlm()), web_dist=None, email=outbox)
    add_user(built, ADMIN, ws)  # the seller workspace's admin
    return built


@pytest.fixture
def seeker_ws(factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory) -> str:
    created = create_workspace(factory, platform, "Jo Jobs", kind=WorkspaceKind.JOB_SEEKER)
    with factory(created.id) as uow:
        uow.own_workspace.set_sender_profile({"roles_sought": ["Backend Engineer"]})
        uow.commit()
    return created.id


@pytest.fixture
def jo(app: FastAPI, seeker_ws: str) -> Api:
    add_user(app, JO, seeker_ws, MembershipRole.ADMIN)
    return sign_in(app, JO, seeker_ws)


@pytest.fixture
def seller(app: FastAPI, ws: str) -> Api:
    return sign_in(app, ADMIN, ws)


def company(
    factory: UnitOfWorkFactory,
    ws: str,
    domain: str = "acme.example",
    *,
    research: dict[str, Any] | None = None,
    matching: int | None = None,
) -> str:
    with factory(ws) as uow:
        made = uow.companies.create(domain=domain, source=CompanySource.MANUAL)
        changes: dict[str, Any] = {}
        if research is not None:
            changes["research"] = research
        if matching is not None:
            changes["matching_roles"] = matching
        if changes:
            uow.companies.update_fields(
                made.id, changes, actor=SYSTEM, expected_version=made.row_version
            )
        uow.commit()
        return made.id


def read_at(minutes_ago: int) -> str:
    return (datetime.now(UTC) - timedelta(minutes=minutes_ago)).isoformat()


def researched(minutes_ago: int = 120, board: dict[str, Any] | None = BOARD) -> dict[str, Any]:
    return {
        "summary": "Acme",
        "open_roles": [],
        "open_roles_read_at": read_at(minutes_ago),
        "open_roles_board": board,
    }


# ------------------------------------------------------------------ reading again


def test_reading_again_rewrites_the_list_the_date_and_the_count(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str, board: FakeBoard
) -> None:
    cid = company(factory, seeker_ws, research=researched(), matching=0)
    answer = jo.post(f"/api/companies/{cid}/open-roles")
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert board.calls == [BoardRef("lever", "acme")]
    assert body["matching_roles"] == 1
    roles = body["research"]["open_roles"]
    assert [(r["title"], r["match"], r["source"]) for r in roles] == [
        ("Backend Engineer", True, "board"),
        ("Account Executive", False, "board"),
    ]
    assert body["research"]["summary"] == "Acme"  # the rest of the research is kept
    assert body["research"]["open_roles_read_at"] > read_at(1)[:16]
    shown = jo.get(f"/api/companies/{cid}").json()["company"]
    assert shown["matching_roles"] == 1


def test_a_read_within_ten_minutes_of_the_last_is_refused_in_plain_words(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str, board: FakeBoard
) -> None:
    cid = company(factory, seeker_ws, research=researched(minutes_ago=3), matching=0)
    refused = jo.post(f"/api/companies/{cid}/open-roles")
    assert refused.status_code == 409
    assert "a moment ago" in refused.json()["detail"]
    assert board.calls == []
    # and after the window, it is read, and then refused again
    with factory(seeker_ws) as uow:
        current = uow.companies.get(cid)
        uow.companies.update_fields(
            cid,
            {"research": {**(current.research or {}), "open_roles_read_at": read_at(11)}},
            actor=SYSTEM,
            expected_version=current.row_version,
        )
        uow.commit()
    assert jo.post(f"/api/companies/{cid}/open-roles").status_code == 200
    assert jo.post(f"/api/companies/{cid}/open-roles").status_code == 409


def test_a_company_with_no_known_board_says_so(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str, board: FakeBoard
) -> None:
    cid = company(factory, seeker_ws, research=researched(board=None))
    refused = jo.post(f"/api/companies/{cid}/open-roles")
    assert refused.status_code == 409 and "No job board" in refused.json()["detail"]
    never = company(factory, seeker_ws, "never.example")
    assert jo.post(f"/api/companies/{never}/open-roles").status_code == 409
    assert board.calls == []


def test_a_feed_that_fails_is_a_plain_refusal_and_changes_nothing(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str, board: FakeBoard
) -> None:
    board.postings_ = ProviderError("job_boards", "boom: secret detail")
    cid = company(factory, seeker_ws, research=researched(), matching=2)
    refused = jo.post(f"/api/companies/{cid}/open-roles")
    assert refused.status_code == 409 and "secret" not in refused.text
    assert jo.get(f"/api/companies/{cid}").json()["company"]["matching_roles"] == 2


def test_a_stored_board_that_is_not_a_plain_name_is_not_read(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str, board: FakeBoard
) -> None:
    cid = company(
        factory, seeker_ws, research=researched(board={"vendor": "lever", "name": "../x"})
    )
    assert jo.post(f"/api/companies/{cid}/open-roles").status_code == 409
    assert board.calls == []


# ------------------------------------------------------------------ who may


def test_a_sellers_company_is_not_found_in_the_same_words_as_one_that_does_not_exist(
    seller: Api, factory: UnitOfWorkFactory, ws: str, board: FakeBoard
) -> None:
    cid = company(factory, ws, research=researched())
    real = seller.post(f"/api/companies/{cid}/open-roles")
    missing = seller.post("/api/companies/does-not-exist/open-roles")
    assert real.status_code == missing.status_code == 404
    assert real.json() == missing.json()
    assert board.calls == []


def test_another_workspaces_company_is_not_found(
    jo: Api, factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, board: FakeBoard
) -> None:
    other = create_workspace(factory, platform, "Bo Jobs", kind=WorkspaceKind.JOB_SEEKER).id
    theirs = company(factory, other, research=researched())
    assert jo.post(f"/api/companies/{theirs}/open-roles").status_code == 404
    assert board.calls == []


def test_the_route_needs_a_signed_in_person_who_may_change_leads(
    app: FastAPI, jo: Api, factory: UnitOfWorkFactory, seeker_ws: str, board: FakeBoard
) -> None:
    cid = company(factory, seeker_ws, research=researched())
    assert TestClient(app).post(f"/api/companies/{cid}/open-roles").status_code in (401, 403)
    add_user(app, "boss@platform.example", None, platform_role=PlatformRole.SUPERADMIN)
    looking = sign_in(app, "boss@platform.example", seeker_ws)  # a superadmin reads, never writes
    assert looking.post(f"/api/companies/{cid}/open-roles").status_code == 403
    assert board.calls == []


# ------------------------------------------------------------------ the list and the answers


def test_the_list_filters_to_companies_with_a_matching_role(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    some = company(factory, seeker_ws, "some.example", matching=2)
    company(factory, seeker_ws, "none.example", matching=0)
    company(factory, seeker_ws, "unread.example")
    everyone = jo.get("/api/companies").json()
    assert everyone["total"] == 3
    by_domain = {c["domain"]: c for c in everyone["items"]}
    assert by_domain["some.example"]["matching_roles"] == 2
    assert by_domain["none.example"]["matching_roles"] == 0
    assert "matching_roles" not in by_domain["unread.example"]  # never read: left out
    only = jo.get("/api/companies", params={"matching_roles": "true"}).json()
    assert [c["id"] for c in only["items"]] == [some] and only["total"] == 1
    assert jo.get("/api/companies", params={"matching_roles": "false"}).json()["total"] == 3


def test_a_sellers_answers_have_no_roles_field(
    seller: Api, factory: UnitOfWorkFactory, ws: str
) -> None:
    cid = company(factory, ws)
    assert "matching_roles" not in seller.get("/api/companies").json()["items"][0]
    assert "matching_roles" not in seller.get(f"/api/companies/{cid}").json()["company"]


def test_review_shows_the_best_matching_role_even_when_slim(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    cid, _ = seed_review(factory, seeker_ws, "acme.example")
    with factory(seeker_ws) as uow:
        current = uow.companies.get(cid)
        uow.companies.update_fields(
            cid,
            {
                "research": {
                    "open_roles": [
                        {"title": "Office Manager", "place": "Leeds", "url": "", "match": False},
                        {
                            "title": "Backend Engineer",
                            "place": "Remote, UK",
                            "url": "https://jobs.lever.co/acme/1",
                            "match": True,
                        },
                    ]
                }
            },
            actor=SYSTEM,
            expected_version=current.row_version,
        )
        uow.commit()
    for query in ("", "?slim=true"):
        [item] = jo.get(f"/api/review{query}").json()
        assert item["best_role"] == {
            "title": "Backend Engineer",
            "place": "Remote, UK",
            "url": "https://jobs.lever.co/acme/1",
        }


def test_review_leaves_the_field_out_when_nothing_matches(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    seed_review(factory, seeker_ws, "acme.example")
    [item] = jo.get("/api/review").json()
    assert "best_role" not in item


# ------------------------------------------------------------------ roles read off a careers page

PAGE_ROLE = {
    "title": "Backend Engineer",
    "place": "Remote",
    "match": True,
    "source": "page",
    "url": "https://acmegrid.io/careers",
}


def paged(minutes_ago: int = 120) -> dict[str, Any]:
    return {**researched(minutes_ago, board=None), "open_roles": [PAGE_ROLE]}


def test_with_no_board_stored_page_roles_get_their_own_links(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str, board: FakeBoard
) -> None:
    board.links = [PageLink(text="Backend Engineer", url="https://acmegrid.io/jobs/backend-1")]
    cid = company(factory, seeker_ws, "acmegrid.io", research=paged(), matching=1)
    answer = jo.post(f"/api/companies/{cid}/open-roles")
    assert answer.status_code == 200, answer.text
    assert board.pages_asked == ["https://acmegrid.io/careers"] and board.calls == []
    [role] = answer.json()["research"]["open_roles"]
    assert role["url"] == "https://acmegrid.io/jobs/backend-1" and role["source"] == "page"
    assert answer.json()["matching_roles"] == 1
    assert answer.json()["research"]["open_roles_read_at"] > read_at(1)[:16]


def test_with_no_board_and_no_matching_link_the_page_stays_the_link(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str, board: FakeBoard
) -> None:
    board.links = [PageLink(text="Pricing", url="https://acmegrid.io/pricing")]
    cid = company(factory, seeker_ws, "acmegrid.io", research=paged(), matching=1)
    answer = jo.post(f"/api/companies/{cid}/open-roles")
    assert answer.status_code == 200
    assert answer.json()["research"]["open_roles"][0]["url"] == "https://acmegrid.io/careers"


@pytest.mark.parametrize("links", [[], ProviderError("job_boards", "careers page: 403 secret")])
def test_a_careers_page_with_no_readable_links_is_a_plain_refusal_that_changes_nothing(
    jo: Api,
    factory: UnitOfWorkFactory,
    seeker_ws: str,
    board: FakeBoard,
    links: list[PageLink] | Exception,
) -> None:
    board.links = links
    cid = company(factory, seeker_ws, "acmegrid.io", research=paged(), matching=1)
    refused = jo.post(f"/api/companies/{cid}/open-roles")
    assert refused.status_code == 409 and "secret" not in refused.text
    assert jo.get(f"/api/companies/{cid}").json()["company"]["matching_roles"] == 1


def test_with_a_board_the_feed_is_read_and_no_careers_page_is(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str, board: FakeBoard
) -> None:
    cid = company(
        factory,
        seeker_ws,
        research={**researched(), "open_roles": [PAGE_ROLE]},
        matching=1,
    )
    assert jo.post(f"/api/companies/{cid}/open-roles").status_code == 200
    assert board.calls == [BoardRef("lever", "acme")] and board.pages_asked == []
