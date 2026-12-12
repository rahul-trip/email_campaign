"""Which job board a company uses is found only from a link, never guessed (S5b).
Every company here is invented."""

from __future__ import annotations

import pytest

from outbound.domain.job_boards import (
    BoardRef,
    board_of,
    find_board,
    plausibly_theirs,
    workday_terms,
)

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
        "acmegrid.io",
        page_links=["https://acmegrid.io/about", "https://jobs.lever.co/some-agency"],
    )
    assert found == BoardRef("lever", "some-agency")  # their own site says so


def test_nothing_is_guessed_from_the_name() -> None:
    # A namesake's board looks the same, so only their pages (or the curated list) name one.
    assert find_board("acmegrid.io", page_links=["https://acmegrid.io/jobs"]) is None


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


def test_workable_and_keka_links_on_the_companys_own_pages_count() -> None:
    for link, board in (
        ("https://apply.workable.com/rival", BoardRef("workable", "rival")),
        ("https://rival.keka.com/careers/", BoardRef("keka", "rival")),
    ):
        assert find_board("acme.io", page_links=["/x", link]) == board


# ----------------------------------------------------------------- the curated list


def test_the_curated_list_is_the_last_resort_by_registrable_domain() -> None:
    mine = BoardRef("greenhouse", "adyen")
    curated = {"adyen.com": mine}
    assert find_board("careers.adyen.com", page_links=[], curated=curated) == mine
    assert find_board("other.com", page_links=[], curated=curated) is None
    assert find_board("adyen.com", page_links=[]) is None


def test_a_link_on_their_pages_wins_over_the_curated_list() -> None:
    curated = {"acme.com": BoardRef("greenhouse", "acme-old")}
    page = find_board("acme.com", page_links=["https://jobs.lever.co/acme"], curated=curated)
    assert page == BoardRef("lever", "acme")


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


@pytest.mark.parametrize(
    ("url", "name"),
    [
        ("https://equinix.wd1.myworkdayjobs.com/External", "equinix.wd1.External"),
        ("https://equinix.wd1.myworkdayjobs.com/en-US/External/", "equinix.wd1.External"),
        (
            "https://mastercard.wd1.myworkdayjobs.com/CorporateCareers",
            "mastercard.wd1.CorporateCareers",
        ),
        (
            "https://acme-co.wd103.myworkdayjobs.com/en/Acme_Careers/job/Pune/Lead_R-1",
            "acme-co.wd103.Acme_Careers",
        ),
    ],
)
def test_workday_links_name_their_board(url: str, name: str) -> None:
    ref = board_of(url)
    assert ref == BoardRef("workday", name)
    assert ref is not None
    assert ref.api_url().endswith("/jobs")
    assert ref.page_url == f"https://{ref.page_host}/{name.split('.')[2]}"


@pytest.mark.parametrize(
    "url",
    [
        "https://www.myworkdayjobs.com/External",
        "https://myworkdayjobs.com.evil.example/External",
        "https://acme.myworkdayjobs.com/External",  # no pod
        "https://a.b.wd1.myworkdayjobs.com/External",
        "https://acme.wd1.myworkdayjobs.com/",  # no site
        "https://acme.wd1.myworkdayjobs.com/en-US",  # a locale only
        "https://acme.wd1.myworkdayjobs.com/Ex.ternal",
        "https://acme.wd1.myworkdayjobs.com:8443/External",
    ],
)
def test_workday_look_alikes_name_nothing(url: str) -> None:
    assert board_of(url) is None


def test_workday_board_urls_and_stored_form() -> None:
    ref = BoardRef("workday", "equinix.wd1.External")
    assert ref.api_url() == "https://equinix.wd1.myworkdayjobs.com/wday/cxs/equinix/External/jobs"
    assert BoardRef.from_json(ref.to_json()) == ref
    assert BoardRef.from_json({"vendor": "workday", "name": "equinix"}) is None
    assert BoardRef.from_json({"vendor": "workday", "name": "a.b.c"}) is None
    assert BoardRef.from_json({"vendor": "workday", "name": "a.wd1.c", "eu": True}) is None


def test_workday_terms_are_distinct_titles_at_most_three() -> None:
    assert workday_terms(["HR Manager", "hr  manager", "", "Total Rewards", "A", "B"]) == (
        "HR Manager",
        "Total Rewards",
        "A",
    )
    assert BoardRef("workday", "a.wd1.c", terms=("x",)) == BoardRef("workday", "a.wd1.c")


def test_a_workday_link_on_their_own_pages_names_the_board() -> None:
    found = find_board(
        "equinix.com", page_links=["https://equinix.wd1.myworkdayjobs.com/en-US/External"]
    )
    assert found == BoardRef("workday", "equinix.wd1.External")
