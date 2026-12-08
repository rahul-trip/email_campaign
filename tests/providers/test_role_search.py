"""Role-first discovery for job seekers: open roles found by web search, each confirmed on the
company's own board or careers page. Fakes only (no network); every company is invented and the
feeds are shaped as the vendors document them (Ashby jobUrl, Greenhouse absolute_url, Lever
hostedUrl, Workable's widget, Keka's job details)."""

from __future__ import annotations

import pytest

from outbound.domain.job_boards import BoardRef
from outbound.domain.job_roles import Wish
from outbound.providers.adapters.hiring_boards import domain_for_board
from outbound.providers.adapters.role_search import (
    FEW_HITS,
    MAX_SAID,
    MAX_SEARCHES,
    RoleSearch,
    queries,
    searched_title,
)
from outbound.providers.errors import BudgetExceeded, ProviderError, VendorLimitReached
from outbound.providers.ports import (
    CompanyMention,
    JobPosting,
    PageLink,
    PageText,
    SearchHit,
    SourceQuery,
)

WISH = Wish(roles=("Agentic AI Engineer",), skills=("LangChain",))
FEEDS: dict[tuple[str, str], list[JobPosting]] = {
    ("ashby", "northwind"): [
        JobPosting(title="Senior Agentic AI Engineer", place="Bengaluru",
                   url="https://jobs.ashbyhq.com/northwind/1f0e2d3c-aaaa-4bbb-8ccc-000000000001"),
        JobPosting(title="Account Executive", place="Bengaluru",
                   url="https://jobs.ashbyhq.com/northwind/1f0e2d3c-aaaa-4bbb-8ccc-000000000002"),
    ],
    ("greenhouse", "contoso"): [
        JobPosting(title="Applied AI Engineer", place="Remote", remote="yes",
                   url="https://job-boards.greenhouse.io/contoso/jobs/4012345"),
    ],
    ("lever", "fabrikam"): [
        JobPosting(title="Forward Deployed Engineer", place="Pune",
                   url="https://jobs.lever.co/fabrikam/7a1b0000-0000-4000-8000-00000000000a"),
    ],
    ("workable", "tailspin"): [
        JobPosting(title="LLM Engineer", place="Hyderabad",
                   url="https://apply.workable.com/tailspin/j/ABC123DEF/"),
    ],
    ("keka", "wingtip"): [
        JobPosting(title="Generative AI Engineer", place="Bengaluru",
                   url="https://wingtip.keka.com/careers/jobdetails/12345"),
    ],
    ("lever", "oldco"): [JobPosting(title="Office Manager", place="Pune",
                                    url="https://jobs.lever.co/oldco/x1")],
    ("ashby", "salesy"): [JobPosting(title="Account Executive", place="Remote",
                                     url="https://jobs.ashbyhq.com/salesy/a1")],
}  # fmt: skip


class FakeSearch:
    name = "fake"

    def __init__(self, hits: list[SearchHit]) -> None:
        self.hits = hits
        self.asked: list[str] = []

    def search(
        self, query: str, *, max_results: int = 5, topic: str = "general", days: int | None = None
    ) -> list[SearchHit]:
        self.asked.append(query)
        return self.hits if len(self.asked) == 1 else []

    def extract(self, urls: list[str], *, links: bool = False) -> list[PageText]:
        raise AssertionError("role search never extracts")


class FakeBoards:
    name = "job_boards"

    def __init__(self, pages: dict[str, list[PageLink]] | None = None) -> None:
        self.read: list[str] = []
        self.pages = pages or {}

    def postings(self, board: BoardRef) -> list[JobPosting]:
        self.read.append(f"{board.vendor}:{board.name}")
        if (board.vendor, board.name) not in FEEDS:
            raise ProviderError("job_boards", "no such board", retryable=False)
        return FEEDS[(board.vendor, board.name)]

    def careers_links(self, url: str) -> list[PageLink]:
        self.read.append(url)
        if url not in self.pages:
            raise ProviderError("job_boards", "careers page: 404", retryable=False)
        return self.pages[url]


def hit(url: str, title: str = "", snippet: str = "") -> SearchHit:
    return SearchHit(url=url, title=title, snippet=snippet)


def run(
    hits: list[SearchHit], boards: FakeBoards | None = None, skip: tuple[str, ...] = ()
) -> tuple[list[CompanyMention], FakeSearch, FakeBoards]:
    search = FakeSearch(hits)
    boards = boards or FakeBoards()
    source = RoleSearch(search, boards, lambda: WISH)
    query = SourceQuery(regions=("Bengaluru", "India"), exclude_domains=skip)
    return source.find(query, limit=25), search, boards


# ------------------------------------------------------------------ queries


def test_queries_come_from_the_wanted_roles_and_places_boards_first_and_capped() -> None:
    wish = Wish(roles=("Agentic AI Engineer", "LLM Engineer", "AI Architect"))
    got = queries(wish, ("Bengaluru", "India", "Pune"), remote=True)
    assert len(got) == MAX_SEARCHES == len(set(got))
    assert got[0].startswith('"Agentic AI Engineer" Bengaluru (site:jobs.ashbyhq.com')
    assert "site:keka.com/careers" in got[0] and "site:apply.workable.com" in got[0]
    assert all("site:" in q for q in got[:6])  # 2 roles x 3 places of board searches fill it
    assert not any("AI Architect" in q for q in got)  # at most two roles


def test_with_no_place_and_no_role_the_latest_job_is_searched() -> None:
    from outbound.domain.resume_glance import HeldRole

    wish = Wish(held=(HeldRole("LLM Engineer", 2024, 2026),))
    got = queries(wish, (), remote=False)
    assert got[0].startswith('"LLM Engineer" (site:') and len(got) == 2
    assert "careers OR jobs" in got[1]


def test_work_mode_words_are_not_searched_as_part_of_the_title() -> None:
    assert searched_title("Remote Generative AI Architect") == "Generative AI Architect"
    assert searched_title("Fully remote LLM Engineer") == "LLM Engineer"
    assert searched_title("On-site / Remote") == "On-site / Remote"  # nothing left: kept as is
    wish = Wish(roles=("Remote Generative AI Architect", "Generative AI Architect"))
    got = queries(wish, ("India",), remote=True)
    assert got[0].startswith('"Generative AI Architect" India (site:')
    assert not any('"Remote' in q for q in got)
    assert len({q.split('"')[1] for q in got}) == 1  # the same title once, not twice


# ------------------------------------------------------------------ board hits


def test_each_board_host_gives_its_company_with_the_confirmed_matching_roles() -> None:
    found, _, boards = run(
        [
            hit("https://jobs.ashbyhq.com/northwind/1f0e2d3c-aaaa-4bbb-8ccc-000000000001",
                "Senior Agentic AI Engineer @ Northwind"),
            hit("https://job-boards.greenhouse.io/contoso/jobs/4012345",
                "Job Application for Applied AI Engineer at Contoso"),
            hit("https://jobs.lever.co/fabrikam/7a1b0000-0000-4000-8000-00000000000a",
                "Fabrikam - Forward Deployed Engineer"),
            hit("https://apply.workable.com/tailspin/j/ABC123DEF/", "LLM Engineer - Tailspin"),
            hit("https://wingtip.keka.com/careers/jobdetails/12345", "Generative AI Engineer"),
        ]
    )  # fmt: skip
    by_name = {m.name: m for m in found}
    assert set(by_name) == {"Northwind", "Contoso", "Fabrikam", "Tailspin", "Wingtip"}
    northwind = by_name["Northwind"]
    assert northwind.source == "role_search" and northwind.domain is None  # found later
    assert [r["title"] for r in northwind.roles] == ["Senior Agentic AI Engineer"]  # not sales
    assert northwind.roles[0]["url"].startswith("https://jobs.ashbyhq.com/northwind/")
    assert northwind.roles[0]["board"] == {"vendor": "ashby", "name": "northwind", "eu": False}
    assert northwind.roles[0]["why"]
    assert "confirmed on the company's own job board" in northwind.evidence
    assert (
        by_name["Contoso"].roles[0]["url"]
        == "https://job-boards.greenhouse.io/contoso/jobs/4012345"
    )
    assert by_name["Wingtip"].roles[0]["board"]["vendor"] == "keka"
    assert len(boards.read) == 5


def test_what_the_search_said_describes_the_company_for_the_screen() -> None:
    about = "Northwind builds agents that run back-office work for hospitals."
    found, _, _ = run(
        [hit("https://jobs.ashbyhq.com/northwind/1f0e2d3c-aaaa-4bbb-8ccc-000000000001",
             "Senior Agentic AI Engineer @ Northwind", f"About us: {about}"),
         hit("https://jobs.ashbyhq.com/northwind", "Northwind jobs", f"About us: {about}"),
         hit("https://jobs.ashbyhq.com/northwind?team=ai", "Northwind jobs", "x" * 2_000)]
    )  # fmt: skip
    [northwind] = found
    assert about in northwind.description
    assert northwind.description.count(about) == 1  # the same words once
    assert len(northwind.description) <= MAX_SAID


def test_a_posting_the_feed_no_longer_lists_is_dropped() -> None:
    found, _, _ = run(
        [hit("https://jobs.lever.co/fabrikam/gone-0000", "Fabrikam - Agentic AI Engineer")]
    )
    assert found == []


def test_a_company_whose_open_roles_do_not_suit_is_dropped() -> None:
    found, _, _ = run(
        [hit("https://jobs.lever.co/oldco/x1", "Oldco - Office Manager"),
         hit("https://jobs.ashbyhq.com/salesy/a1", "Account Executive @ Salesy")]
    )  # fmt: skip
    assert found == []


def test_a_board_that_cannot_be_read_costs_only_that_hit() -> None:
    found, _, _ = run(
        [hit("https://jobs.ashbyhq.com/nosuch/abc", "AI Engineer"),
         hit("https://job-boards.greenhouse.io/contoso/jobs/4012345", "Applied AI at Contoso")]
    )  # fmt: skip
    assert [m.name for m in found] == ["Contoso"]


def test_two_hits_at_one_company_are_one_mention_and_the_feed_is_read_once() -> None:
    found, _, boards = run(
        [hit("https://jobs.ashbyhq.com/northwind/1f0e2d3c-aaaa-4bbb-8ccc-000000000001", "x"),
         hit("https://jobs.ashbyhq.com/northwind", "Northwind jobs"),
         hit("https://jobs.ashbyhq.com/northwind/1f0e2d3c-aaaa-4bbb-8ccc-000000000001", "again")]
    )  # fmt: skip
    assert len(found) == 1 and len(found[0].roles) == 1
    assert boards.read.count("ashby:northwind") == 1


# ------------------------------------------------------------------ careers pages


CAREERS = "https://www.adatumlabs.dev/careers"


def test_a_careers_page_gives_the_company_by_its_domain_and_each_roles_own_link() -> None:
    boards = FakeBoards(
        {CAREERS: [PageLink(text="Agentic AI Engineer", url="https://www.adatumlabs.dev/careers/agentic-ai-engineer"),
                   PageLink(text="Office Manager", url="https://www.adatumlabs.dev/careers/office-manager"),
                   PageLink(text="Life at Adatum", url="https://www.adatumlabs.dev/about")]}
    )  # fmt: skip
    found, _, _ = run([hit(CAREERS, "Careers at Adatum")], boards)
    [adatum] = found
    assert adatum.domain == "adatumlabs.dev" and adatum.name == "Adatumlabs"
    assert [(r["title"], r["url"]) for r in adatum.roles] == [
        ("Agentic AI Engineer", "https://www.adatumlabs.dev/careers/agentic-ai-engineer")
    ]
    assert adatum.roles[0]["board"] is None and adatum.roles[0]["source"] == "page"


def test_job_aggregators_and_unreadable_pages_are_not_companies() -> None:
    found, _, boards = run(
        [hit("https://www.linkedin.com/jobs/view/123", "Agentic AI Engineer - Someone"),
         hit("https://www.naukri.com/job-listings-agentic-ai-engineer", "Agentic AI Engineer"),
         hit("https://brokenco.dev/careers", "Agentic AI Engineer")]
    )  # fmt: skip
    assert found == []
    assert boards.read == ["https://brokenco.dev/careers"]  # aggregators are never read


def test_known_companies_are_left_out() -> None:
    boards = FakeBoards(
        {CAREERS: [PageLink(text="Agentic AI Engineer", url=f"{CAREERS}/agentic-ai-engineer")]}
    )
    found, _, _ = run([hit(CAREERS, "Careers")], boards, skip=("adatumlabs.dev",))
    assert found == []


def test_only_the_seeker_screen_reads_confirmed_roles_as_evidence() -> None:
    from outbound.prompts.discovery import SCREEN_SYSTEM_PROMPT
    from outbound.prompts.seeker import SEEKER_SCREEN_SYSTEM_PROMPT

    [mention] = run(
        [hit("https://job-boards.greenhouse.io/contoso/jobs/4012345", "Applied AI at Contoso")]
    )[0]
    # The words the evidence uses are the words the screen's rule names.
    said = "confirmed on the company's own job board"
    assert said in mention.evidence
    assert "confirmed on the company's own job board or page" in SEEKER_SCREEN_SYSTEM_PROMPT
    assert said not in SCREEN_SYSTEM_PROMPT


def test_a_listed_boards_company_comes_with_its_own_website() -> None:
    ref = BoardRef("greenhouse", "scaleai")
    assert domain_for_board(ref) == "scale.com"
    assert domain_for_board(BoardRef("greenhouse", "no-such-board")) is None


# ------------------------------------------------------------------ the backup search


class Scripted(FakeSearch):
    """A search that answers every query the same way."""

    def __init__(self, hits: list[SearchHit], error: Exception | None = None) -> None:
        super().__init__(hits)
        self.error = error

    def search(
        self, query: str, *, max_results: int = 5, topic: str = "general", days: int | None = None
    ) -> list[SearchHit]:
        self.asked.append(query)
        if self.error:
            raise self.error
        return self.hits


def _find(search: Scripted, backup: Scripted | None) -> None:
    source = RoleSearch(search, FakeBoards(), lambda: WISH, backup=backup)
    source.find(SourceQuery(regions=("India",)), limit=5)


@pytest.mark.parametrize(
    ("found", "error", "asks_backup"),
    [
        (FEW_HITS, None, False),
        (FEW_HITS - 1, None, True),
        (0, ProviderError("tavily", "503"), True),
    ],
)
def test_the_backup_is_asked_only_when_the_search_falls_short(
    found: int, error: Exception | None, asks_backup: bool
) -> None:
    search = Scripted([hit(f"https://linkedin.com/{n}") for n in range(found)], error)
    backup = Scripted([])
    _find(search, backup)
    assert backup.asked == (search.asked if asks_backup else [])


def test_without_a_backup_a_used_up_search_still_stops_the_run() -> None:
    used_up = VendorLimitReached("tavily", "limit")
    for backup in (None, Scripted([], ProviderError("mojeek", "403"))):
        with pytest.raises(VendorLimitReached):
            _find(Scripted([], used_up), backup)
    _find(Scripted([], used_up), Scripted([hit("https://linkedin.com/1")]))  # the backup answers


def test_a_spend_cap_is_not_worked_around_by_the_backup() -> None:
    backup = Scripted([])
    with pytest.raises(BudgetExceeded):
        _find(Scripted([], BudgetExceeded("tavily", "cap")), backup)
    assert backup.asked == []
