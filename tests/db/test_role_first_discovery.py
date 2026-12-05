"""Role-first discovery in a job seeker's run, with the database: the source is asked first,
its confirmed roles are kept on the candidate whatever the screen decides, every web search is
on the ledger and each board is read once (cached), and a seller never asks it. Invented
companies only; no network."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from typing import Any

from sqlalchemy import Engine, select

from outbound.db.models import ProviderCallRow
from outbound.db.platform import PlatformUnitOfWorkFactory
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.discovery import ROLE_SEARCH
from outbound.domain.enums import CandidateVerdict, WorkspaceKind
from outbound.pipeline import assemble, discover_companies
from outbound.providers.ports import JobPosting, SearchHit
from outbound.services.roles import RolesList
from tests.db.test_seeker_engine import SEEKER, SELLER, discovery_world, make
from tests.providers.test_role_search import FEEDS, FakeBoards
from tests.stages.fakes import screen_all

POSTING = "https://jobs.lever.co/fabrikam/7a1b0000-0000-4000-8000-00000000000b"


Screen = Callable[[str], dict[str, Any]]


def run(engine: Engine, ws: str, kind: WorkspaceKind, screen: Screen | None = None):  # type: ignore[no-untyped-def]
    from outbound.bootstrap import container_for
    from outbound.config import Settings

    world = discovery_world(kind)
    world.search.hits = [SearchHit(url=POSTING, title="Fabrikam - Backend Engineer")]
    if screen is not None:
        world.llm.replies["screen"] = screen
    boards = FakeBoards()
    container = container_for(Settings(_env_file=None), engine)
    providers = replace(world.providers(), job_board=boards, role_search=True)
    pipeline = assemble(container, ws, providers)
    discover_companies(pipeline, container, ws, "default", 5, run_id="run-1")
    return world, boards


def setup_module() -> None:
    FEEDS[("lever", "fabrikam")] = [
        *FEEDS[("lever", "fabrikam")],
        JobPosting(title="Senior Backend Engineer", place="Pune", url=POSTING),
    ]


def teardown_module() -> None:
    FEEDS[("lever", "fabrikam")] = FEEDS[("lever", "fabrikam")][:-1]


def test_a_screened_out_companys_confirmed_role_is_kept_and_listed(
    engine: Engine, factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    ws = make(factory, platform, SEEKER)
    run(engine, ws, SEEKER, screen_all(80, Fabrikam=10))
    with factory(ws) as uow:
        [fabrikam] = [c for c in uow.candidates.for_run("run-1") if c.name == "Fabrikam"]
    assert fabrikam.sources == (ROLE_SEARCH,)
    assert fabrikam.verdict is CandidateVerdict.REJECTED
    assert [r["url"] for r in fabrikam.roles] == [POSTING]
    assert fabrikam.roles[0]["board"] == {"vendor": "lever", "name": "fabrikam", "eu": False}
    listed = RolesList(factory, ws).list()
    assert [(i.company_name, i.url, i.contact, i.company_id) for i in listed.items] == [
        ("Fabrikam", POSTING, "none", None)
    ]


def test_searches_are_on_the_ledger_and_the_board_is_read_once_then_cached(
    engine: Engine, factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    ws = make(factory, platform, SEEKER)
    _, boards = run(engine, ws, SEEKER, screen_all(80, Fabrikam=10))
    assert boards.read.count("lever:fabrikam") == 1
    with factory(ws) as uow:
        calls = list(uow.session.scalars(select(ProviderCallRow)))
    board_reads = [c for c in calls if c.operation == "postings"]
    searches = [c for c in calls if c.operation == "search" and "site:" in str(c.detail)]
    assert len(board_reads) == 1 and board_reads[0].cost_micro_usd == 0
    assert 1 <= len(searches) <= 6


def test_a_seller_never_asks_for_open_roles(
    engine: Engine, factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    ws = make(factory, platform, SELLER)
    world, boards = run(engine, ws, SELLER)
    assert boards.read == []
    assert not any("site:jobs.lever.co" in q for q in world.search.searches)


# ------------------------------------------------------------- Y Combinator jobs pages


def test_a_lead_from_the_yc_directory_links_its_yc_jobs_page_and_nothing_reads_it(
    engine: Engine, factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    from outbound.services.leads import LeadService

    ws = make(factory, platform, SEEKER)
    _, boards = run(engine, ws, SEEKER, screen_all(80, Fabrikam=10))
    with factory(ws) as uow:
        [payco] = [c for c in uow.candidates.for_run("run-1") if c.name == "Payco"]
    assert payco.company_id and payco.sources == ("yc_directory",)
    page = "https://www.ycombinator.com/companies/payco/jobs"
    listed = RolesList(factory, ws).list()
    assert [(y.company_id, y.company_name, y.url) for y in listed.yc_jobs] == [
        (payco.company_id, "Payco", page)
    ]
    assert LeadService(factory, ws).detail(payco.company_id).yc_jobs_url == page
    assert not any("ycombinator.com" in r for r in boards.read)  # linked, never read
    gridpay = next(c for c in listed_candidates(factory, ws) if c.name == "Gridpay")
    assert (
        gridpay.company_id
        and LeadService(factory, ws).detail(gridpay.company_id).yc_jobs_url is None
    )


def test_a_sellers_lead_from_the_yc_directory_has_no_jobs_link(
    engine: Engine, factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    from outbound.services.leads import LeadService

    ws = make(factory, platform, SELLER)
    run(engine, ws, SELLER)
    with factory(ws) as uow:
        leads = [c.company_id for c in uow.candidates.for_run("run-1") if c.company_id]
    assert leads
    assert all(LeadService(factory, ws).detail(lead).yc_jobs_url is None for lead in leads)


def listed_candidates(factory: UnitOfWorkFactory, ws: str) -> list[Any]:
    with factory(ws) as uow:
        return list(uow.candidates.for_run("run-1"))
