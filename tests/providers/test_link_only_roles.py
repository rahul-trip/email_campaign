"""Link-only job sites: roles from the search hit alone, and no request ever reaches them."""

from __future__ import annotations

import httpx
import pytest

from outbound.domain.enums import Track
from outbound.domain.job_boards import link_only_host
from outbound.domain.job_roles import Wish
from outbound.providers.adapters.jobboards import JobBoards
from outbound.providers.adapters.role_search import (
    MAX_SEARCHES,
    SEARCH_LINK,
    RoleSearch,
    career_hosts,
    queries,
)
from outbound.providers.adapters.tavily import TavilySearch
from outbound.providers.errors import ProviderError
from outbound.providers.ports import CompanyMention, SearchHit, SourceQuery
from scripts.check_career_hosts import check
from tests.providers.test_role_search import FakeBoards, FakeSearch

CORPORATE = Wish(roles=("Talent Acquisition Manager",), track=Track.CORPORATE)
WORKDAY = "https://walmart.wd504.myworkdayjobs.com/WalmartExternal/job/Pune/TA-Manager_R-1"
SMART = "https://jobs.smartrecruiters.com/BoschGroup/7440000-talent-acquisition-manager"
WIPRO = "https://careers.wipro.com/job/Bengaluru-Talent-Acquisition-Manager/12345/"


def _hit(url: str, title: str = "Talent Acquisition Manager - Careers") -> SearchHit:
    return SearchHit(url=url, title=title, snippet="Join us.")


def _find(hits: list[SearchHit], wish: Wish) -> tuple[list[CompanyMention], list[str]]:
    boards = FakeBoards()
    found = RoleSearch(FakeSearch(hits), boards, lambda: wish).find(SourceQuery(), limit=10)
    return found, boards.read


@pytest.mark.parametrize(
    ("url", "key"),
    [
        (WORKDAY, "walmart.wd504.myworkdayjobs.com"),
        (SMART, "jobs.smartrecruiters.com/boschgroup"),
        (WIPRO, "careers.wipro.com"),
        ("https://jpmc.fa.oraclecloud.com/hcmUI/x", "jpmc.fa.oraclecloud.com"),
        ("https://skyroot.zohorecruit.in/jobs/Careers/1", "skyroot.zohorecruit.in"),
        ("https://www.darwinbox.com/", ""),
        ("https://www.wipro.com/careers", ""),
        ("https://myworkdayjobs.com.evil.example/x", ""),
        ("https://docs.oraclecloud.com/x", ""),
    ],
)
def test_link_only_hosts_by_url(url: str, key: str) -> None:
    assert link_only_host(url) == key


def test_roles_come_from_the_hit_and_nothing_is_read() -> None:
    found, read = _find([_hit(WORKDAY), _hit(SMART), _hit(WIPRO)], CORPORATE)
    assert read == []
    assert {m.domain for m in found} == {"walmart.com", "bosch.com", "wipro.com"}
    for mention in found:
        [role] = mention.roles
        assert role["source"] == SEARCH_LINK
        assert role["title"] == "Talent Acquisition Manager"
        assert role["url"] == mention.source_url
        assert role["board"] is None
        assert "found by web search" in mention.evidence


def test_unknown_tenants_listings_and_unsuited_titles_are_dropped() -> None:
    hits = [
        _hit("https://nobody.wd1.myworkdayjobs.com/x/job/Pune/TA_R-1"),
        _hit("https://walmart.wd504.myworkdayjobs.com/WalmartExternal"),
        _hit(WIPRO, "Account Executive"),
    ]
    assert _find(hits, CORPORATE) == ([], [])


def test_engineering_is_unchanged_and_reads_nothing_there() -> None:
    wish = Wish(roles=("Backend Engineer",))
    asked = queries(wish, ("Pune",), remote=True)
    assert asked[:2] == [q for q in asked if "ashbyhq" in q]
    assert not any("myworkdayjobs" in q or "oraclecloud" in q for q in asked)
    assert _find([_hit(WORKDAY, "Backend Engineer"), _hit(WIPRO, "Backend Engineer")], wish) == (
        [],
        [],
    )


def test_corporate_queries_include_link_sites_within_the_limit() -> None:
    wish = Wish(roles=("Talent Acquisition Manager", "HR Manager"), track=Track.CORPORATE)
    asked = queries(wish, ("Pune", "Mumbai"), remote=True)
    assert len(asked) == MAX_SEARCHES
    assert sum("site:myworkdayjobs.com" in q for q in asked) == 2
    assert all(len(q) <= 400 for q in asked)


def test_readers_never_request_a_link_only_host() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"requested {request.url}")

    transport = httpx.MockTransport(refuse)
    boards = JobBoards(page_transport=transport, resolve=lambda *_: ["93.184.216.34"])
    for url in (WORKDAY, SMART, WIPRO):
        with pytest.raises(ProviderError, match="never read"):
            boards.careers_links(url)
    tavily = TavilySearch(api_key="k", client=httpx.Client(transport=transport))
    assert tavily.extract([WORKDAY, SMART, WIPRO], links=True) == []


def test_the_list_loads_and_the_check_asks_only_employer_websites() -> None:
    asked: list[str] = []

    def resolves(host: str) -> bool:
        asked.append(host)
        return True

    assert check(resolves=resolves, out=lambda _line: None) == []
    assert len(asked) == len(career_hosts())
    assert not any(link_only_host(f"https://{h}") for h in asked)
