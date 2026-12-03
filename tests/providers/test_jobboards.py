"""The Ashby, Greenhouse and Lever public feeds of a company's open roles (S5b): mapped from
shapes the vendors document, only fixed hosts called, redirects refused, bad feeds named.
Every company is invented. Free, so no charge is asked."""

from __future__ import annotations

import httpx
import pytest

from outbound.domain.job_boards import BoardRef
from outbound.providers.adapters.jobboards import MAX_POSTINGS, JobBoards
from outbound.providers.errors import ProviderError
from outbound.providers.ports import JobPosting
from tests.providers.helpers import Handler, mock_client

ASHBY = {
    "apiVersion": "1",
    "jobs": [
        {
            "title": "Staff Backend Engineer",
            "location": "Berlin",
            "secondaryLocations": [{"location": "Remote - EU"}],
            "isRemote": True,
            "workplaceType": "Remote",
            "department": "Engineering",
            "team": "Platform",
            "publishedAt": "2026-11-30T09:15:00.000+00:00",
            "jobUrl": "https://jobs.ashbyhq.com/acme-grid/aaa",
            "isListed": True,
            "descriptionPlain": "NEVER KEPT",
        },
        {
            "title": "Hidden Role",
            "location": "Pune",
            "isListed": False,
            "jobUrl": "https://jobs.ashbyhq.com/acme-grid/bbb",
        },
        {
            "title": "Office Lead",
            "location": "Leeds",
            "isRemote": False,
            "workplaceType": "OnSite",
            "department": "Operations",
            "isListed": True,
            "jobUrl": "https://jobs.ashbyhq.com/acme-grid/ccc",
        },
        {"title": "", "isListed": True},
    ],
}
GREENHOUSE = {
    "jobs": [
        {
            "id": 1,
            "title": "Backend Engineer",
            "location": {"name": "Remote, Europe"},
            "absolute_url": "https://boards.greenhouse.io/acmegrid/jobs/1",
            "first_published": "2026-10-05T14:00:00-04:00",
            "updated_at": "2026-12-01T10:00:00-05:00",
            "content": "NEVER KEPT",
        },
        {
            "id": 2,
            "title": "Data Engineer",
            "location": {"name": "Hybrid - Madrid"},
            "absolute_url": "https://boards.greenhouse.io/acmegrid/jobs/2",
        },
    ],
    "meta": {"total": 2},
}
LEVER = [
    {
        "id": "aaa",
        "text": "Platform Engineer",
        "categories": {
            "location": "Amsterdam",
            "team": "Infrastructure",
            "department": "Engineering",
            "commitment": "Full-time",
        },
        "workplaceType": "remote",
        "hostedUrl": "https://jobs.lever.co/acmegrid/aaa",
        "createdAt": 1764547200000,
        "country": "NL",
        "descriptionPlain": "NEVER KEPT",
    },
    {
        "id": "bbb",
        "text": "Support Engineer",
        "categories": {"department": "Support"},
        "workplaceType": "on-site",
        "hostedUrl": "https://jobs.lever.co/acmegrid/bbb",
        "country": "GB",
    },
]


def feed(payload: object, status: int = 200) -> tuple[Handler, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(status, json=payload)

    return handler, seen


def adapter(handler: Handler) -> JobBoards:
    return JobBoards(client=mock_client(handler))


def test_ashby_is_mapped_unlisted_roles_and_texts_dropped() -> None:
    handler, seen = feed(ASHBY)
    found = adapter(handler).postings(BoardRef("ashby", "acme-grid"))
    assert [str(r.url) for r in seen] == ["https://api.ashbyhq.com/posting-api/job-board/acme-grid"]
    assert [p.title for p in found] == ["Staff Backend Engineer", "Office Lead"]
    first, second = found
    assert first == JobPosting(
        title="Staff Backend Engineer",
        place="Berlin",
        remote="yes",
        team="Platform",
        published="2026-11-30",
        url="https://jobs.ashbyhq.com/acme-grid/aaa",
    )
    assert (second.remote, second.team) == ("no", "Operations")
    assert "NEVER KEPT" not in repr(found)


def test_greenhouse_is_mapped_and_the_first_publication_is_the_date() -> None:
    handler, seen = feed(GREENHOUSE)
    found = adapter(handler).postings(BoardRef("greenhouse", "acmegrid"))
    assert str(seen[0].url) == "https://boards-api.greenhouse.io/v1/boards/acmegrid/jobs"
    assert [(p.title, p.place, p.remote, p.published) for p in found] == [
        ("Backend Engineer", "Remote, Europe", "yes", "2026-10-05"),
        ("Data Engineer", "Hybrid - Madrid", "no", ""),
    ]


def test_lever_is_mapped_with_its_millisecond_date() -> None:
    handler, seen = feed(LEVER)
    found = adapter(handler).postings(BoardRef("lever", "acmegrid"))
    assert str(seen[0].url) == "https://api.lever.co/v0/postings/acmegrid?mode=json"
    assert found[0] == JobPosting(
        title="Platform Engineer",
        place="Amsterdam",
        remote="yes",
        team="Infrastructure",
        published="2025-12-01",
        url="https://jobs.lever.co/acmegrid/aaa",
    )
    assert (found[1].place, found[1].remote, found[1].team) == ("GB", "no", "Support")


@pytest.mark.parametrize(
    ("board", "host"),
    [
        (BoardRef("greenhouse", "acmegrid", True), "boards-api.eu.greenhouse.io"),
        (BoardRef("lever", "acmegrid", True), "api.eu.lever.co"),
    ],
)
def test_the_eu_boards_are_asked_at_their_own_hosts(board: BoardRef, host: str) -> None:
    handler, seen = feed(LEVER if board.vendor == "lever" else GREENHOUSE)
    adapter(handler).postings(board)
    assert seen[0].url.host == host


def test_a_board_with_no_open_roles_is_an_empty_list_not_an_error() -> None:
    for board, payload in (
        (BoardRef("ashby", "acme"), {"jobs": []}),
        (BoardRef("greenhouse", "acme"), {"jobs": []}),
        (BoardRef("lever", "acme"), []),
    ):
        assert adapter(feed(payload)[0]).postings(board) == []


def test_a_redirect_is_refused_and_never_followed() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(302, headers={"location": "https://evil.example/feed"}, json=[])

    with pytest.raises(ProviderError, match="redirect"):
        adapter(handler).postings(BoardRef("lever", "acme"))
    assert [r.url.host for r in seen] == ["api.lever.co"]  # evil.example was never asked


@pytest.mark.parametrize("status", [404, 500, 503])
def test_a_failing_feed_is_a_provider_error(status: int) -> None:
    handler, _ = feed({"error": "no"}, status)
    with pytest.raises(ProviderError):
        JobBoards(client=mock_client(handler)).postings(BoardRef("ashby", "acme"))


@pytest.mark.parametrize("payload", ["text", 7, {"nothing": 1}, None])
def test_an_unreadable_answer_is_a_provider_error(payload: object) -> None:
    for board in (BoardRef("ashby", "a"), BoardRef("greenhouse", "a"), BoardRef("lever", "a")):
        with pytest.raises(ProviderError):
            adapter(feed(payload)[0]).postings(board)


def test_a_badly_named_board_is_refused_before_any_request() -> None:
    handler, seen = feed([])
    for name in ("../etc", "a/b", "", "a b", "x" * 81, ".."):
        with pytest.raises(ProviderError):
            adapter(handler).postings(BoardRef("lever", name))
    assert seen == []


def test_a_huge_feed_is_read_only_to_a_thousand_roles() -> None:
    jobs = [{"title": f"Engineer {i}", "isListed": True} for i in range(5000)]
    found = adapter(feed({"jobs": jobs})[0]).postings(BoardRef("ashby", "acme"))
    assert len(found) == MAX_POSTINGS == 1000
