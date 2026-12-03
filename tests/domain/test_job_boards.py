"""Which job board a company uses is found only from a link, never guessed (S5b).
Every company here is invented."""

from __future__ import annotations

import pytest

from outbound.domain.job_boards import BoardRef, board_of, find_board, plausibly_theirs

CASES = [
    ("https://jobs.ashbyhq.com/acme-grid", BoardRef("ashby", "acme-grid")),
    (
        "https://jobs.ashbyhq.com/acme-grid/0a1b2c3d-1111-2222-3333-444455556666",
        BoardRef("ashby", "acme-grid"),
    ),
    ("https://boards.greenhouse.io/acmegrid", BoardRef("greenhouse", "acmegrid")),
    ("https://job-boards.greenhouse.io/acmegrid/jobs/12345", BoardRef("greenhouse", "acmegrid")),
    ("https://job-boards.eu.greenhouse.io/acmegrid", BoardRef("greenhouse", "acmegrid", True)),
    (
        "https://boards.greenhouse.io/embed/job_board?for=acmegrid",
        BoardRef("greenhouse", "acmegrid"),
    ),
    ("https://jobs.lever.co/acme.grid", BoardRef("lever", "acme.grid")),
    ("https://jobs.eu.lever.co/acme_grid/abc", BoardRef("lever", "acme_grid", True)),
    ("HTTPS://Jobs.Lever.Co/Acme", BoardRef("lever", "Acme")),
    ("https://jobs.lever.co/acme%2Dgrid", BoardRef("lever", "acme-grid")),  # decoded once
]


@pytest.mark.parametrize(("url", "board"), CASES)
def test_a_link_to_a_known_board_names_it(url: str, board: BoardRef) -> None:
    assert board_of(url) == board


@pytest.mark.parametrize(
    "url",
    [
        "https://jobs.lever.co.evil.example/acme",  # a look-alike host
        "https://notjobs.lever.co/acme",
        "https://jobs.lever.co@evil.example/acme",  # the real host is evil.example
        "https://user:pw@jobs.lever.co/acme",
        "https://jobs.lever.co:8443/acme",
        "https://evil.example/jobs.lever.co/acme",
        "https://lever.co/acme",
        "https://api.lever.co/v0/postings/acme",
        "https://boards-api.greenhouse.io/v1/boards/acme/jobs",
        "ftp://jobs.lever.co/acme",
        "javascript:alert(1)",
        "https://jobs.lever.co/",  # no name
        "https://jobs.lever.co/%2e%2e",  # encoded dots
        "https://jobs.lever.co/..",
        "https://jobs.lever.co/a%2Fb",  # an encoded slash is not a name
        "https://jobs.lever.co/a%20b",
        "https://jobs.lever.co/" + "a" * 81,  # over-long
        "https://boards.greenhouse.io/embed/job_board",  # no name given
        "not a url at all",
        "",
    ],
)
def test_anything_else_names_no_board(url: str) -> None:
    assert board_of(url) is None


def test_a_name_of_eighty_characters_is_the_longest_allowed() -> None:
    assert board_of("https://jobs.lever.co/" + "a" * 80) is not None


def test_the_feed_address_is_ours_never_the_links() -> None:
    assert (
        BoardRef("ashby", "acme").api_url() == "https://api.ashbyhq.com/posting-api/job-board/acme"
    )
    assert (
        BoardRef("greenhouse", "acme").api_url()
        == "https://boards-api.greenhouse.io/v1/boards/acme/jobs"
    )
    assert (
        BoardRef("greenhouse", "acme", True)
        .api_url()
        .startswith("https://boards-api.eu.greenhouse.io/")
    )
    assert BoardRef("lever", "acme").api_url() == "https://api.lever.co/v0/postings/acme?mode=json"
    assert BoardRef("lever", "acme", True).api_url().startswith("https://api.eu.lever.co/")


def test_a_stored_board_is_checked_again() -> None:
    assert BoardRef.from_json({"vendor": "lever", "name": "acme", "eu": False}) == BoardRef(
        "lever", "acme"
    )
    assert BoardRef.from_json({"vendor": "lever", "name": "../x"}) is None
    assert BoardRef.from_json({"vendor": "workday", "name": "acme"}) is None
    assert BoardRef.from_json(None) is None


@pytest.mark.parametrize(
    ("board", "company", "domain", "expected"),
    [
        ("acmegrid", "Acme Grid", "acmegrid.io", True),
        ("acme-grid", "Acme Grid", "other.com", True),  # the name, squashed
        ("acmegrid-eu", "Acme Grid", "acmegrid.io", True),  # holds the name
        ("rival", "Acme Grid", "acmegrid.io", False),  # another company
        ("acme", "Acme Grid", "other.com", True),  # four letters, held by the name
        ("ac", "Acme Grid", "other.com", False),  # too short to count as held
        ("grid", "Acme Grid", "other.com", True),  # four letters, held by the name
        ("gri", "Acme Grid", "other.com", False),
        ("x", "X", "x.io", True),  # equal
    ],
)
def test_a_search_hit_counts_only_when_the_board_could_be_this_company(
    board: str, company: str, domain: str, expected: bool
) -> None:
    assert plausibly_theirs(board, company, domain) is expected


def test_a_link_on_the_companys_own_pages_always_counts() -> None:
    found = find_board(
        "Acme Grid",
        "acmegrid.io",
        page_links=["https://acmegrid.io/about", "https://jobs.lever.co/some-agency"],
        hit_urls=[],
    )
    assert found == BoardRef("lever", "some-agency")  # their own site says so


def test_another_companys_board_in_search_hits_is_not_read() -> None:
    hits = ["https://jobs.lever.co/rival-systems/123", "https://boards.greenhouse.io/unrelated"]
    assert find_board("Acme Grid", "acmegrid.io", page_links=[], hit_urls=hits) is None


def test_the_first_plausible_search_hit_is_used() -> None:
    hits = [
        "https://jobs.lever.co/rival-systems",
        "https://jobs.ashbyhq.com/acmegrid",
        "https://boards.greenhouse.io/acme-grid",
    ]
    assert find_board("Acme Grid", "acmegrid.io", page_links=[], hit_urls=hits) == BoardRef(
        "ashby", "acmegrid"
    )


def test_nothing_is_guessed_from_the_name() -> None:
    assert (
        find_board("Acme Grid", "acmegrid.io", page_links=["https://acmegrid.io/jobs"], hit_urls=[])
        is None
    )
