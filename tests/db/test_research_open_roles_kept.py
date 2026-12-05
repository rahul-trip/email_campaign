"""Research again must not lose what an earlier read of a job seeker's open roles found (S5c):
when the job board is found but its feed fails, or the page lists nothing, the list, its date,
its board and the count stay as they were; with nothing before, they stay absent (never an empty
list that reads as "no open roles"). Every company here is invented."""

from __future__ import annotations

from typing import Any

import pytest

from outbound.db.platform import PlatformUnitOfWorkFactory
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.actors import SYSTEM
from outbound.domain.enums import CompanySource, WorkspaceKind
from outbound.providers.errors import ProviderError
from outbound.providers.ports import JobPosting, PageLink
from outbound.runner.guards import Guards
from outbound.runner.runner import Runner
from outbound.services.workspaces import create_workspace
from outbound.stages.research.graph import ResearchDeps
from outbound.stages.research.stage import ResearchStage
from tests.stages.fakes import PAGES, FakeLlm, FakeSearch
from tests.stages.test_open_roles_research import HOME, Board

BOARD = {"vendor": "lever", "name": "acme", "eu": False}
BEFORE = [{"title": "Backend Engineer", "place": "Remote", "match": True, "source": "board"}]


@pytest.fixture
def seeker(factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory) -> str:
    return create_workspace(factory, platform, "Jo Jobs", kind=WorkspaceKind.JOB_SEEKER).id


def add(factory: UnitOfWorkFactory, ws: str, domain: str, **kwargs: Any) -> str:
    """A company in the workspace's own (active) campaign."""
    with factory(ws) as uow:
        campaign = uow.campaigns.all()[0]
        kwargs.setdefault("source", CompanySource.MANUAL)
        company = uow.companies.create(domain=domain, campaign_id=campaign.id, **kwargs)
        uow.commit()
        return company.id


def with_roles(factory: UnitOfWorkFactory, ws: str, cid: str) -> None:
    with factory(ws) as uow:
        row = uow.companies.get(cid)
        uow.companies.update_fields(
            cid,
            {
                "research": {
                    "open_roles": BEFORE,
                    "open_roles_read_at": "2026-12-01T10:00:00+00:00",
                    "open_roles_board": BOARD,
                },
                "matching_roles": 1,
            },
            actor=SYSTEM,
            expected_version=row.row_version,
        )
        uow.commit()


def research_again(
    factory: UnitOfWorkFactory, ws: str, board: Board, links: list[str] | None = None
) -> None:
    found = {HOME: [PageLink(text="Jobs", url=u) for u in links or []]}
    search = FakeSearch({**PAGES}, [], links=found)
    stage = ResearchStage(ResearchDeps(search, FakeLlm(), None, board))
    Runner(factory, ws, [stage], Guards()).run_pipeline()


def company(factory: UnitOfWorkFactory, ws: str, cid: str) -> Any:
    with factory(ws) as uow:
        return uow.companies.get(cid)


def test_a_feed_that_fails_keeps_the_list_the_date_the_board_and_the_count(
    factory: UnitOfWorkFactory, seeker: str
) -> None:
    cid = add(factory, seeker, "acme.co.uk", name="Acme Energy")
    with_roles(factory, seeker, cid)
    research_again(
        factory,
        seeker,
        Board(ProviderError("job_boards", "down")),
        ["https://jobs.lever.co/acme"],
    )
    got = company(factory, seeker, cid)
    assert got.research["open_roles"] == BEFORE
    assert got.research["open_roles_read_at"] == "2026-12-01T10:00:00+00:00"
    assert got.research["open_roles_board"] == BOARD
    assert got.matching_roles == 1  # not 0: nothing was read this time
    assert got.research["summary"]  # the rest of the research ran


def test_a_page_that_lists_nothing_and_no_board_keeps_what_was_there(
    factory: UnitOfWorkFactory, seeker: str
) -> None:
    cid = add(factory, seeker, "acme.co.uk", name="Acme Energy")
    with_roles(factory, seeker, cid)
    research_again(factory, seeker, Board())
    got = company(factory, seeker, cid)
    assert got.research["open_roles"] == BEFORE and got.matching_roles == 1
    assert got.research["open_roles_board"] == BOARD  # an earlier board is not forgotten


def test_with_nothing_before_a_failed_feed_leaves_the_roles_absent_not_empty(
    factory: UnitOfWorkFactory, seeker: str
) -> None:
    cid = add(factory, seeker, "acme.co.uk", name="Acme Energy")
    research_again(
        factory,
        seeker,
        Board(ProviderError("job_boards", "down")),
        ["https://jobs.lever.co/acme"],
    )
    got = company(factory, seeker, cid)
    assert "open_roles" not in got.research and "open_roles_read_at" not in got.research
    assert got.matching_roles is None
    assert got.research["open_roles_board"] == BOARD  # found, so Check again can try it


def test_a_feed_that_answers_replaces_the_list_even_with_none_open(
    factory: UnitOfWorkFactory, seeker: str
) -> None:
    cid = add(factory, seeker, "acme.co.uk", name="Acme Energy")
    with_roles(factory, seeker, cid)
    research_again(factory, seeker, Board([]), ["https://jobs.lever.co/acme"])
    got = company(factory, seeker, cid)
    assert got.research["open_roles"] == [] and got.matching_roles == 0  # read: really none


def test_a_feed_with_roles_replaces_the_list_and_the_count(
    factory: UnitOfWorkFactory, seeker: str
) -> None:
    cid = add(factory, seeker, "acme.co.uk", name="Acme Energy")
    with_roles(factory, seeker, cid)
    feed = [JobPosting(title="Data Scientist", place="Leeds")]
    research_again(factory, seeker, Board(feed), ["https://jobs.lever.co/acme"])
    got = company(factory, seeker, cid)
    assert [r["title"] for r in got.research["open_roles"]] == ["Data Scientist"]
    assert got.matching_roles == 0  # read, and none suits the person's (empty) wishes


def test_a_board_discovery_confirmed_a_role_on_is_read_without_being_found_again(
    factory: UnitOfWorkFactory, seeker: str
) -> None:
    """Role-first discovery leaves only the board on a new lead; research reads that board."""
    cid = add(factory, seeker, "acme.co.uk", name="Acme Energy")
    with factory(seeker) as uow:
        row = uow.companies.get(cid)
        uow.companies.update_fields(
            cid, {"research": {"open_roles_board": BOARD}},
            actor=SYSTEM, expected_version=row.row_version,
        )  # fmt: skip
        uow.commit()
    board = Board([JobPosting(title="Backend Engineer", url="https://jobs.lever.co/acme/1")])
    research_again(factory, seeker, board)  # no link to the board on the company's pages
    got = company(factory, seeker, cid)
    assert got.research["open_roles_board"] == BOARD
    assert [r["title"] for r in got.research["open_roles"]] == ["Backend Engineer"]
