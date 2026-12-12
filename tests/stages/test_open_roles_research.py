"""A job seeker's research reads the company's open roles (S5b): from the public job board its
own pages link to, else from its careers text; a failing or empty feed changes nothing else; the
fit is judged with the roles as evidence; a seller's research makes no call and is unchanged.
Every company here is invented."""

from __future__ import annotations

from typing import Any

import pytest

from outbound.domain.enums import WorkspaceKind
from outbound.domain.job_boards import BoardRef
from outbound.domain.job_roles import Wish
from outbound.providers.errors import BudgetExceeded, ProviderError
from outbound.providers.ports import JobPosting, PageLink, SearchHit
from outbound.stages.research.graph import (
    ResearchDeps,
    ResearchInput,
    build_research_graph,
    run_research,
)
from tests.stages.fakes import PAGES, FakeLlm, FakeSearch

SEEKER = WorkspaceKind.JOB_SEEKER
WISH = Wish(roles=("Backend Engineer",))
HOME = "https://acme.co.uk"
CAREERS = "Open roles\nBackend Engineer, remote\nOffice Manager, Leeds\n"


class Board:
    name = "job_boards"

    def __init__(self, postings: list[JobPosting] | Exception | None = None) -> None:
        self.postings_ = [] if postings is None else postings
        self.asked: list[BoardRef] = []
        self.links: list[PageLink] | Exception = []
        self.pages_asked: list[str] = []

    def careers_links(self, url: str) -> list[PageLink]:
        self.pages_asked.append(url)
        if isinstance(self.links, Exception):
            raise self.links
        return list(self.links)

    def postings(self, board: BoardRef) -> list[JobPosting]:
        self.asked.append(board)
        if isinstance(self.postings_, Exception):
            raise self.postings_
        return self.postings_


FEED = [
    JobPosting(title="Account Executive", place="London"),
    JobPosting(
        title="Backend Engineer",
        place="Remote, UK",
        remote="yes",
        url="https://jobs.lever.co/acme/1",
        published="2026-12-01",
    ),
    JobPosting(title="Backend Engineer", place="Evil", url="https://evil.example/x"),
]


def inp(kind: WorkspaceKind = SEEKER, **kw: Any) -> ResearchInput:
    values: dict[str, Any] = {
        "domain": "acme.co.uk",
        "company_name": "Acme Energy",
        "icp": "energy software",
        "kind": kind,
        "target_titles": (),
        "wish": WISH if kind is SEEKER else Wish(),
    }
    values.update(kw)
    return ResearchInput(**values)


def search(links: list[str] | None = None, hits: list[SearchHit] | None = None) -> FakeSearch:
    pages = {**PAGES}
    found = {HOME: [PageLink(text="Jobs", url=u) for u in links or []]}
    return FakeSearch(pages, hits or [], links=found)


def go(
    llm: FakeLlm, board: Board | None, fake: FakeSearch, research: ResearchInput | None = None
) -> Any:
    graph = build_research_graph(ResearchDeps(fake, llm, None, board))
    return run_research(graph, research or inp())


def test_a_board_linked_from_their_own_pages_gives_the_roles_matches_first() -> None:
    board = Board(FEED)
    out = go(FakeLlm(), board, search(["https://jobs.lever.co/acme"]))
    assert board.asked == [BoardRef("lever", "acme")]
    roles = out.research["open_roles"]
    assert [r["title"] for r in roles] == [
        "Backend Engineer",
        "Backend Engineer",
        "Account Executive",
    ]
    assert [r["match"] for r in roles] == [True, True, False]
    assert roles[0]["source"] == "board" and roles[0]["url"] == "https://jobs.lever.co/acme/1"
    assert (
        roles[1]["url"] == "https://jobs.lever.co/acme"
    )  # off-host link dropped; the board page read stands in
    assert out.matching_roles == 2
    assert out.research["open_roles_board"] == {"vendor": "lever", "name": "acme", "eu": False}
    assert out.research["open_roles_read_at"].endswith("+00:00")


@pytest.mark.parametrize(
    ("link", "expected"),
    [
        ("https://apply.workable.com/acme", BoardRef("workable", "acme")),
        ("https://acme.keka.com/careers", BoardRef("keka", "acme")),
    ],
)
def test_a_workable_or_keka_board_linked_from_their_own_pages_gives_the_roles(
    link: str, expected: BoardRef
) -> None:
    board = Board(FEED)
    out = go(FakeLlm(), board, search([link]))
    assert board.asked == [expected]
    assert [r["title"] for r in out.research["open_roles"]][:2] == [
        "Backend Engineer",
        "Backend Engineer",
    ]
    assert out.research["open_roles_board"] == expected.to_json()


def test_a_workable_or_keka_search_hit_is_never_read_even_with_their_name() -> None:
    board = Board(FEED)
    hits = [
        SearchHit(url="https://apply.workable.com/acme-energy", title="Acme Energy jobs"),
        SearchHit(url="https://acmeenergy.keka.com/careers/", title="Acme Energy careers"),
    ]
    out = go(FakeLlm(), board, search(hits=hits))
    assert board.asked == []
    assert "open_roles_board" not in out.research


def test_a_careers_search_hit_for_another_company_is_not_read() -> None:
    board = Board(FEED)
    hits = [SearchHit(url="https://boards.greenhouse.io/rival-systems/jobs/5", title="Rival")]
    out = go(FakeLlm(), board, search(hits=hits))
    assert board.asked == []
    # nothing was read: no list at all, never "no open roles"
    assert "open_roles" not in out.research and out.matching_roles is None
    assert "open_roles_board" not in out.research


def test_a_board_only_a_search_hit_names_is_not_read() -> None:
    board = Board(FEED)
    hits = [SearchHit(url="https://jobs.ashbyhq.com/acme-energy/5", title="Acme jobs")]
    go(FakeLlm(), board, search(hits=hits))
    assert board.asked == []  # a namesake's board looks the same


def test_no_board_takes_the_titles_read_off_the_careers_text() -> None:
    llm = FakeLlm(
        {
            "seeker_news_signals": {
                "company": [],
                "market": [],
                "answers": {},
                "hiring": "x",
                "tech": [],
                "roles": [
                    {"title": "Backend Engineer", "place": "Leeds", "remote": "yes"},
                    {"title": "Staff Quantum Engineer", "place": "Mars"},
                ],
            }
        }
    )
    fake = FakeSearch({**PAGES, f"{HOME}/careers": CAREERS})
    out = go(llm, Board(FEED), fake)
    assert [
        (r["title"], r["source"], r["remote"], r["match"]) for r in out.research["open_roles"]
    ] == [
        ("Backend Engineer", "page", "yes", True)  # the made-up title is not in the text
    ]
    assert out.research["open_roles"][0]["url"] == f"{HOME}/careers"
    assert out.matching_roles == 1


def test_a_failing_feed_changes_nothing_else_and_falls_back_to_the_page() -> None:
    board = Board(ProviderError("job_boards", "down"))
    out = go(FakeLlm(), board, search(["https://jobs.lever.co/acme"]))
    assert board.asked and out.fit_score is not None
    assert "open_roles" not in out.research and out.matching_roles is None  # nothing was read
    assert out.research["open_roles_board"] == {"vendor": "lever", "name": "acme", "eu": False}
    assert out.people is not None


def test_an_empty_feed_stores_an_empty_list_and_zero() -> None:
    out = go(FakeLlm(), Board([]), search(["https://jobs.lever.co/acme"]))
    assert out.research["open_roles"] == [] and out.matching_roles == 0


def test_a_spent_budget_still_stops_the_lead() -> None:
    board = Board(BudgetExceeded("job_boards", "cap"))
    with pytest.raises(BudgetExceeded):
        go(FakeLlm(), board, search(["https://jobs.lever.co/acme"]))


def test_a_huge_feed_keeps_fifty_roles() -> None:
    feed = [JobPosting(title=f"Backend Engineer {i}", place=f"Town {i}") for i in range(3000)]
    out = go(FakeLlm(), Board(feed), search(["https://jobs.lever.co/acme"]))
    assert len(out.research["open_roles"]) == 50 and out.matching_roles == 50


def test_the_fit_is_judged_with_the_roles_as_evidence_and_an_empty_list_is_no_rule_out() -> None:
    llm = FakeLlm()
    from outbound.domain.brief import Brief

    brief = Brief.from_json(
        {"summary": "x", "must_haves": [{"text": "hires remotely", "weight": 3}]}
    )
    go(llm, Board(FEED), search(["https://jobs.lever.co/acme"]), inp(brief=brief))
    told = llm.users["seeker_qualify"]
    assert "Backend Engineer (Remote, UK; remote: yes; suits the person)" in told
    llm = FakeLlm()
    go(llm, Board([]), search(["https://jobs.lever.co/acme"]), inp(brief=brief))
    assert "none found (never a reason to rule it out)" in llm.users["seeker_qualify"]


def test_only_a_job_seekers_news_call_asks_for_roles() -> None:
    from outbound.prompts import research as seller_prompts
    from outbound.prompts import seeker as seeker_prompts

    llm = FakeLlm()
    go(llm, None, FakeSearch(PAGES))
    assert "seeker_news_signals" in llm.calls
    assert '"roles"' in seeker_prompts.SEEKER_NEWS_SIGNALS_SYSTEM_PROMPT
    assert "roles" not in seller_prompts.NEWS_SIGNALS_SYSTEM_PROMPT.replace("roles of", "")


def test_a_seller_makes_no_job_board_call_and_keeps_its_research_unchanged() -> None:
    board = Board(FEED)
    fake = search(["https://jobs.lever.co/acme"])
    out = go(FakeLlm(), board, fake, inp(WorkspaceKind.SELLER))
    assert board.asked == []
    assert out.matching_roles is None
    for key in ("open_roles", "open_roles_read_at", "open_roles_board"):
        assert key not in out.research


def test_without_a_job_board_client_the_roles_still_come_from_the_page() -> None:
    llm = FakeLlm(
        {
            "seeker_news_signals": {
                "company": [],
                "market": [],
                "answers": {},
                "hiring": "",
                "tech": [],
                "roles": [{"title": "Backend Engineer"}],
            }
        }
    )
    fake = FakeSearch(
        {**PAGES, f"{HOME}/careers": CAREERS},
        links={HOME: [PageLink(text="j", url="https://jobs.lever.co/acme")]},
    )
    out = go(llm, None, fake)
    assert [r["source"] for r in out.research["open_roles"]] == ["page"]


def test_page_text_is_not_trusted_for_a_site_that_could_not_be_read() -> None:
    llm = FakeLlm(
        {
            "seeker_news_signals": {
                "company": [],
                "market": [],
                "answers": {},
                "hiring": "",
                "tech": [],
                "roles": [{"title": "Backend Engineer"}],
            }
        }
    )
    hits = [
        SearchHit(url="https://news.example.com/a", title="t", snippet="Backend Engineer wanted")
    ]
    out = go(llm, None, FakeSearch({}, hits))
    assert "open_roles" not in out.research and out.matching_roles is None


def test_a_careers_page_that_lists_nothing_and_no_board_means_nothing_was_read() -> None:
    out = go(FakeLlm(), None, FakeSearch({**PAGES, f"{HOME}/careers": "We are a small team."}))
    assert "open_roles" not in out.research and out.matching_roles is None
    assert "open_roles_read_at" not in out.research


def test_the_fit_without_a_brief_also_gets_the_roles_as_evidence() -> None:
    llm = FakeLlm()
    out = go(llm, Board(FEED), search(["https://jobs.lever.co/acme"]), inp())
    assert out.fit_score is not None
    told = llm.users["seeker_fit"]
    assert "Backend Engineer (Remote, UK; remote: yes; suits the person)" in told
    # and with nothing read, the section is not there at all
    llm = FakeLlm()
    go(llm, Board(ProviderError("job_boards", "down")), search(["https://jobs.lever.co/acme"]))
    assert "Open roles the company lists" not in llm.users["seeker_fit"]


# ------------------------------------------------------------------ a role's own posting link

TWO_ROLES = {
    "seeker_news_signals": {
        "company": [],
        "market": [],
        "answers": {},
        "hiring": "",
        "tech": [],
        "roles": [{"title": "Backend Engineer", "place": "Leeds"}],
    }
}
OWN = f"{HOME}/jobs/backend-engineer"


def test_roles_get_their_own_links_from_the_careers_page_read_directly() -> None:
    # the page reader kept the titles but lost the job cards' links
    board = Board()
    board.links = [
        PageLink(text="Backend Engineer", url=OWN),
        PageLink(text="Pricing", url=f"{HOME}/pricing"),
    ]
    fake = FakeSearch({**PAGES, f"{HOME}/careers": CAREERS})
    out = go(FakeLlm(TWO_ROLES), board, fake)
    assert board.pages_asked == [f"{HOME}/careers"]
    assert [r["url"] for r in out.research["open_roles"]] == [OWN]


def test_links_the_page_reader_already_found_need_no_direct_read() -> None:
    board = Board()
    fake = FakeSearch(
        {**PAGES, f"{HOME}/careers": CAREERS},
        links={f"{HOME}/careers": [PageLink(text="Backend Engineer", url=OWN)]},
    )
    out = go(FakeLlm(TWO_ROLES), board, fake)
    assert board.pages_asked == []
    assert [r["url"] for r in out.research["open_roles"]] == [OWN]


def test_a_careers_page_that_cannot_be_read_directly_keeps_the_page_as_the_link() -> None:
    board = Board()
    board.links = ProviderError("job_boards", "careers page: 403")
    fake = FakeSearch({**PAGES, f"{HOME}/careers": CAREERS})
    out = go(FakeLlm(TWO_ROLES), board, fake)
    assert board.pages_asked == [f"{HOME}/careers"]
    assert [r["url"] for r in out.research["open_roles"]] == [f"{HOME}/careers"]


def test_a_spent_budget_on_the_careers_page_still_stops_the_lead() -> None:
    board = Board()
    board.links = BudgetExceeded("job_boards", "cap")
    fake = FakeSearch({**PAGES, f"{HOME}/careers": CAREERS})
    with pytest.raises(BudgetExceeded):
        go(FakeLlm(TWO_ROLES), board, fake)


def test_a_seller_never_reads_a_careers_page() -> None:
    board = Board()
    board.links = [PageLink(text="Backend Engineer", url=OWN)]
    fake = FakeSearch({**PAGES, f"{HOME}/careers": CAREERS})
    go(FakeLlm(TWO_ROLES), board, fake, inp(WorkspaceKind.SELLER))
    assert board.pages_asked == [] and board.asked == []
