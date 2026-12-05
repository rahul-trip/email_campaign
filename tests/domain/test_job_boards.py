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


@pytest.mark.parametrize(
    ("url", "board"),
    [
        ("https://apply.workable.com/acme-widgets", BoardRef("workable", "acme-widgets")),
        ("https://apply.workable.com/acme-widgets/", BoardRef("workable", "acme-widgets")),
        ("https://apply.workable.com/acme-widgets/j/ABC123/", BoardRef("workable", "acme-widgets")),
        ("https://acme.keka.com/careers", BoardRef("keka", "acme")),
        ("https://acme.keka.com/careers/", BoardRef("keka", "acme")),
        ("https://hr.keka.com/careers/jobdetails/148175", BoardRef("keka", "hr")),
        ("HTTPS://Acme-Co2.Keka.Com/careers/", BoardRef("keka", "acme-co2")),
    ],
)
def test_workable_and_keka_links_name_their_board(url: str, board: BoardRef) -> None:
    assert board_of(url) == board


@pytest.mark.parametrize(
    "url",
    [
        "https://apply.workable.com/",  # no account
        "https://jobs.workable.com/acme",  # another host: not known to be the same account
        "https://workable.com/acme",
        "https://apply.workable.com.evil.test/acme",
        "https://notapply.workable.com/acme",
        "https://acme.keka.com/",  # not the careers path
        "https://acme.keka.com/careersfoo",
        "https://acme.keka.com/login",
        "https://www.keka.com/careers/",
        "https://keka.com/careers/",
        "https://acme.keka.com.evil.test/careers/",
        "https://keka.com.evil.test/careers/",
        "https://acme.notkeka.com/careers/",
        "https://a.b.keka.com/careers/",
        "https://-acme.keka.com/careers/",
        "https://" + "a" * 64 + ".keka.com/careers/",
        "https://user@acme.keka.com/careers/",
        "https://acme.keka.com:8443/careers/",
    ],
)
def test_look_alikes_and_other_pages_of_workable_and_keka_name_no_board(url: str) -> None:
    assert board_of(url) is None


def test_the_public_page_of_every_board() -> None:
    assert BoardRef("ashby", "acme").page_url == "https://jobs.ashbyhq.com/acme"
    assert BoardRef("greenhouse", "acme").page_url == "https://boards.greenhouse.io/acme"
    assert BoardRef("greenhouse", "acme", True).page_url == "https://boards.eu.greenhouse.io/acme"
    assert BoardRef("lever", "acme").page_url == "https://jobs.lever.co/acme"
    assert BoardRef("lever", "acme", True).page_url == "https://jobs.eu.lever.co/acme"
    assert BoardRef("workable", "acme").page_url == "https://apply.workable.com/acme/"
    assert BoardRef("keka", "acme").page_url == "https://acme.keka.com/careers/"
    assert BoardRef("lever", "acme").page_host == "jobs.lever.co"  # still works for callers


def test_the_feed_address_of_workable_and_keka_is_ours() -> None:
    assert (
        BoardRef("workable", "acme").api_url()
        == "https://apply.workable.com/api/v1/widget/accounts/acme"
    )
    assert BoardRef("keka", "acme").api_url() == "https://acme.keka.com/careers/"


def test_a_stored_workable_or_keka_board_is_checked_again_and_has_no_eu_form() -> None:
    for vendor in ("workable", "keka"):
        assert BoardRef.from_json({"vendor": vendor, "name": "acme", "eu": False}) == BoardRef(
            vendor, "acme"
        )
        assert BoardRef.from_json({"vendor": vendor, "name": "acme", "eu": True}) is None
        assert BoardRef.from_json({"vendor": vendor, "name": "../x"}) is None
    assert BoardRef.from_json({"vendor": "keka", "name": "a.b"}) is None
    assert BoardRef.from_json({"vendor": "keka", "name": "a_b"}) is None


def test_workable_and_keka_search_hits_never_name_a_board_even_when_the_name_fits() -> None:
    hits = [
        "https://apply.workable.com/acmegrid",
        "https://acmegrid.keka.com/careers/",
    ]
    assert find_board("Acme Grid", "acmegrid.io", page_links=[], hit_urls=hits) is None
    # an old vendor after them in the hits is still found
    found = find_board(
        "Acme Grid",
        "acmegrid.io",
        page_links=[],
        hit_urls=[*hits, "https://jobs.lever.co/acmegrid"],
    )
    assert found == BoardRef("lever", "acmegrid")


def test_workable_and_keka_links_on_the_companys_own_pages_count() -> None:
    for link, board in (
        ("https://apply.workable.com/rival", BoardRef("workable", "rival")),
        ("https://rival.keka.com/careers/", BoardRef("keka", "rival")),
    ):
        assert find_board("Acme", "acme.io", page_links=["/x", link], hit_urls=[]) == board


# ----------------------------------------------------------------- the curated list


def test_the_curated_list_is_the_last_resort_by_registrable_domain() -> None:
    mine = BoardRef("greenhouse", "adyen")
    curated = {"adyen.com": mine}
    assert (
        find_board("Adyen", "careers.adyen.com", page_links=[], hit_urls=[], curated=curated)
        == mine
    )
    assert find_board("Other", "other.com", page_links=[], hit_urls=[], curated=curated) is None
    assert find_board("Adyen", "adyen.com", page_links=[], hit_urls=[]) is None


def test_a_link_on_their_pages_or_a_careers_hit_wins_over_the_curated_list() -> None:
    curated = {"acme.com": BoardRef("greenhouse", "acme-old")}
    page = find_board(
        "Acme",
        "acme.com",
        page_links=["https://jobs.lever.co/acme"],
        hit_urls=[],
        curated=curated,
    )
    assert page == BoardRef("lever", "acme")
    hit = find_board(
        "Acme",
        "acme.com",
        page_links=[],
        hit_urls=["https://jobs.ashbyhq.com/acme"],
        curated=curated,
    )
    assert hit == BoardRef("ashby", "acme")


def test_a_yc_directory_page_gives_its_jobs_page_and_nothing_else_does() -> None:
    from outbound.domain.job_boards import yc_jobs_url

    jobs = "https://www.ycombinator.com/companies/bolna-ai/jobs"
    assert yc_jobs_url("https://www.ycombinator.com/companies/bolna-ai") == jobs
    assert yc_jobs_url("https://ycombinator.com/companies/bolna-ai/") == jobs
    assert yc_jobs_url("https://www.ycombinator.com/companies/bolna-ai/jobs/x1-engineer") == jobs
    for other in (
        "http://www.ycombinator.com/companies/bolna-ai",  # not https
        "https://www.ycombinator.com.evil.dev/companies/bolna-ai",  # look-alike host
        "https://www.ycombinator.com/library/abc",
        "https://www.ycombinator.com/companies",
        "https://www.ycombinator.com/companies/Bolna%20AI",
        "https://jobs.lever.co/fabrikam",
        "",
    ):
        assert yc_jobs_url(other) == "", other
