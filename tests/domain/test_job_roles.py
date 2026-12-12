"""Open roles: matching a title to what a job seeker looks for, the stored list and its limits,
roles read off a careers page, and a note that names a role the list does not hold (S5b)."""

from __future__ import annotations

import pytest

from outbound.domain.job_roles import (
    MAX_ROLES,
    Posting,
    Wish,
    best_role,
    build_roles,
    matches,
    page_roles,
    posting_link,
    role_issues,
    roles_evidence,
    roles_for_note,
)

BACKEND = Wish(
    roles=("Backend Engineer",), themes=("climate and energy software",), skills=("Rust", "Go")
)
GENERIC = Wish(roles=("Software Engineer",))
NOTHING = Wish()

YES_BACKEND = [
    "Backend Engineer",
    "Senior Backend Engineer",
    "Staff Back-end Engineer",
    "Backend Developer",
    "Back End Engineers",
    "Principal Backend Software Engineer (Payments)",
    "Backend Engineer, Platform",
    "Rust Engineer",  # a skill in an engineering title
    "Go Developer",
    "Energy Data Engineer",  # what they want: energy
    "Climate Software Engineer",
]
NO_BACKEND = [
    "Account Executive",
    "Sales Engineer",
    "Solutions Engineer",
    "Solutions Architect",
    "Customer Success Engineer",
    "Support Engineer",
    "Field Engineer",
    "Pre-Sales Engineer",
    "Head of Sales Engineering",
    "Marketing Manager",
    "Technical Recruiter",
    "Talent Partner",
    "People Operations Lead",
    "Partner Engineer",
    "Office Manager",
    "Product Designer",
    "Finance Controller",
    "Go to Market Lead",  # "go" is a skill word but this is not engineering
    "Frontend Engineer",  # a different kind of work from backend
    "Data Scientist",
    "Customer Support Specialist",
    "Legal Counsel",
]


@pytest.mark.parametrize("title", YES_BACKEND)
def test_a_title_that_suits_a_backend_engineer(title: str) -> None:
    assert matches(title, BACKEND)


@pytest.mark.parametrize("title", NO_BACKEND)
def test_a_title_that_does_not_suit_a_backend_engineer(title: str) -> None:
    assert not matches(title, BACKEND)


@pytest.mark.parametrize(
    "title",
    ["Frontend Engineer", "Backend Developer", "Staff Software Engineer", "SRE", "DevOps Engineer"],
)
def test_a_generic_wish_takes_any_engineering_title(title: str) -> None:
    assert matches(title, GENERIC)


@pytest.mark.parametrize(
    "title", ["Sales Engineer", "Recruiter", "Customer Success Engineer", "Marketing Manager"]
)
def test_a_customer_side_title_never_suits_an_engineer_even_with_a_generic_wish(title: str) -> None:
    assert not matches(title, GENERIC)


def test_no_wish_matches_nothing() -> None:
    assert not any(matches(t, NOTHING) for t in YES_BACKEND)


def test_the_table_has_at_least_forty_titles() -> None:
    assert len(YES_BACKEND) + len(NO_BACKEND) + 5 + 4 >= 40


def post(title: str, place: str = "Berlin", url: str = "", **kw: str) -> Posting:
    return Posting(title, place, url=url, **kw)


def built(postings: list[Posting], wish: Wish = BACKEND, domain: str = "acmegrid.io"):  # type: ignore[no-untyped-def]
    return build_roles(
        postings, wish, source="board", hosts=["jobs.lever.co"], company_domain=domain
    )


def test_matches_come_first_the_strongest_first_and_each_role_has_its_fields() -> None:
    roles = built(
        [
            post("Account Executive"),
            post("Site Reliability Engineer"),  # a related family: after the role they look for
            post(
                "Backend Engineer", "Remote", remote="yes", team="Platform", published="2026-12-01"
            ),
        ]
    )
    assert [r["title"] for r in roles] == [
        "Backend Engineer",
        "Site Reliability Engineer",
        "Account Executive",
    ]
    assert [r["match"] for r in roles] == [True, True, False]
    assert roles[0] == {
        "title": "Backend Engineer",
        "place": "Remote",
        "remote": "yes",
        "team": "Platform",
        "published": "2026-12-01",
        "url": "",
        "source": "board",
        "match": True,
        "why": "A role you look for: Backend Engineer",
    }


def test_no_more_than_fifty_roles_are_kept_and_matches_survive_the_cut() -> None:
    sales = [post(f"Account Executive {i}") for i in range(300)]
    wanted = [post(f"Backend Engineer {i}") for i in range(10)]
    roles = built([*sales, *wanted])
    assert len(roles) == MAX_ROLES == 50
    assert all(r["match"] for r in roles[:10])


def test_a_huge_feed_is_cut_to_fifty() -> None:
    roles = built([post(f"Backend Engineer {i}", f"Town {i}") for i in range(5000)])
    assert len(roles) == 50


def test_the_same_title_in_the_same_place_is_listed_once() -> None:
    assert (
        len(
            built(
                [
                    post("Backend Engineer"),
                    post("backend engineer"),
                    post("Backend Engineer", "Pune"),
                ]
            )
        )
        == 2
    )


@pytest.mark.parametrize(
    ("url", "kept"),
    [
        ("https://jobs.lever.co/acmegrid/1", True),  # the board's host
        ("https://careers.acmegrid.io/jobs/1", True),  # the company's own domain
        ("https://acmegrid.io/jobs/1", True),
        ("http://jobs.lever.co/acmegrid/1", False),  # not https
        ("https://evil.example/acmegrid.io", False),
        ("https://acmegrid.io.evil.example/1", False),
        ("https://jobs.ashbyhq.com/acmegrid/1", False),  # another board's host
        ("javascript:alert(1)", False),
        ("//jobs.lever.co/x", False),
        ("https://user:pw@jobs.lever.co/x", False),
    ],
)
def test_a_role_link_is_https_and_on_the_boards_host_or_the_companys_domain(
    url: str, kept: bool
) -> None:
    [role] = built([post("Backend Engineer", url=url)])
    assert (role["url"] == url) is kept
    if not kept:
        assert role["url"] == ""


def test_an_unknown_remote_word_and_a_bad_date_are_made_safe() -> None:
    [role] = built([Posting("Backend Engineer", remote="maybe", published="last Tuesday")])
    assert (role["remote"], role["published"]) == ("unknown", "")


# ------------------------------------------------------------------ the careers page fallback

PAGES = {"https://acmegrid.io/careers": "Open roles\nBackend Engineer (Remote)\nOffice Manager\n"}


def test_a_title_the_page_has_is_kept_with_the_page_as_its_link() -> None:
    roles = page_roles(
        [{"title": "Backend Engineer", "place": "Remote", "remote": "yes"}],
        PAGES,
        BACKEND,
        "acmegrid.io",
    )
    assert [(r["title"], r["source"], r["url"], r["remote"]) for r in roles] == [
        ("Backend Engineer", "page", "https://acmegrid.io/careers", "yes")
    ]


def test_a_title_that_is_not_in_the_page_text_is_dropped() -> None:
    roles = page_roles(
        [
            {"title": "Staff Quantum Engineer", "place": "Mars"},
            {"title": "Backend Engineer"},
            {"title": ""},
        ],
        PAGES,
        BACKEND,
        "acmegrid.io",
    )
    assert [r["title"] for r in roles] == ["Backend Engineer"]


def test_remote_is_unknown_unless_stated() -> None:
    [role] = page_roles(
        [{"title": "Backend Engineer", "remote": "sometimes"}], PAGES, BACKEND, "acmegrid.io"
    )
    assert role["remote"] == "unknown"


# ------------------------------------------------------------------ use


RESEARCH = {
    "open_roles": [
        {"title": "Account Executive", "place": "London", "url": "", "match": False},
        *[
            {
                "title": f"Backend Engineer {i}",
                "place": "Berlin",
                "url": f"https://x/{i}",
                "match": True,
            }
            for i in range(5)
        ],
    ]
}


def test_the_note_is_shown_at_most_three_matching_roles() -> None:
    shown = roles_for_note(RESEARCH)
    assert shown is not None and [r["title"] for r in shown] == [
        f"Backend Engineer {i}" for i in range(3)
    ]


def test_roles_never_read_are_none_and_read_with_no_match_are_empty() -> None:
    assert roles_for_note({}) is None
    assert roles_for_note({"open_roles": [{"title": "Sales", "match": False}]}) == []


def test_the_best_role_is_the_first_match() -> None:
    assert best_role(RESEARCH) == {
        "title": "Backend Engineer 0",
        "place": "Berlin",
        "url": "https://x/0",
    }
    assert best_role({"open_roles": []}) is None
    assert best_role(None) is None


def test_the_evidence_lists_roles_with_place_and_remote() -> None:
    text = roles_evidence(
        [{"title": "Backend Engineer", "place": "Berlin", "remote": "yes", "match": True}]
    )
    assert "Backend Engineer (Berlin; remote: yes; suits the person)" in text
    assert roles_evidence(None) == ""


LISTED = [{"title": "Staff Backend Engineer"}]


@pytest.mark.parametrize(
    "body",
    [
        "I saw your open Staff Backend Engineer role and wanted to ask.",
        "I noticed the advertised Staff Backend Engineer position.",
        "Is your Backend Engineer role still open?",  # words all in a listed title
        "I am looking for a backend role, so are you hiring?",  # not naming one of theirs
    ],
)
def test_a_note_naming_a_listed_role_or_none_is_fine(body: str) -> None:
    assert role_issues(body, LISTED) == []


@pytest.mark.parametrize(
    "body",
    [
        "I saw your open Platform Engineer role.",
        "I noticed the advertised Quantum Researcher position.",
        "Is your Data Engineer opening still there?",
    ],
)
def test_a_note_naming_an_open_role_not_in_the_list_is_flagged(body: str) -> None:
    [issue] = role_issues(body, LISTED)
    assert "not in the open roles list" in issue


def test_with_no_matching_role_any_open_role_named_is_flagged_and_unread_roles_check_nothing() -> (
    None
):
    assert role_issues("I saw your open Backend Engineer role.", [])
    assert role_issues("I saw your open Backend Engineer role.", None) == []


# ------------------------------------------------------------------ a role's own posting link

SITE = "northwind.io"
LINKS = [
    ("Home", "https://northwind.io/"),
    ("Careers", "https://northwind.io/careers"),
    ("All jobs", "https://northwind.io/jobs"),
]


def test_a_link_whose_words_are_the_title_is_the_roles_own_page() -> None:
    links = [*LINKS, ("Backend Engineer", "https://northwind.io/jobs/x7f3")]
    assert posting_link("Backend Engineer", "", links, SITE) == ("https://northwind.io/jobs/x7f3")


def test_a_link_with_a_place_after_the_title_counts() -> None:
    links = [*LINKS, ("Backend Engineer, Lisbon", "https://northwind.io/jobs/x7f3")]
    assert posting_link("Backend Engineer", "Lisbon", links, SITE).endswith("/x7f3")


def test_a_link_that_only_says_view_job_is_found_by_the_words_in_its_path() -> None:
    links = [
        ("View Job", "https://northwind.io/jobs/gtm-engineer"),
        ("View Job", "https://northwind.io/jobs/office-manager"),
    ]
    assert posting_link("GTM Engineer", "Remote", links, SITE) == (
        "https://northwind.io/jobs/gtm-engineer"
    )


def test_several_country_variants_are_told_apart_by_the_place() -> None:
    links = [
        ("Sales Engineer, France", "https://northwind.io/jobs/sales-engineer-france"),
        ("Sales Engineer, Spain", "https://northwind.io/jobs/sales-engineer-spain"),
    ]
    assert posting_link("Sales Engineer", "Spain", links, SITE).endswith("-spain")
    assert posting_link("Sales Engineer", "France", links, SITE).endswith("-france")


def test_several_look_alike_links_and_no_telling_place_give_nothing() -> None:
    links = [
        ("Sales Engineer, France", "https://northwind.io/jobs/sales-engineer-france"),
        ("Sales Engineer, Spain", "https://northwind.io/jobs/sales-engineer-spain"),
    ]
    assert posting_link("Sales Engineer", "", links, SITE) == ""
    assert posting_link("Sales Engineer", "Italy", links, SITE) == ""


def test_a_link_on_another_site_is_refused() -> None:
    links = [("Backend Engineer", "https://elsewhere.io/jobs/backend-engineer")]
    assert posting_link("Backend Engineer", "", links, SITE) == ""


def test_listing_pages_are_never_the_roles_page() -> None:
    links = [
        ("Backend Engineer", "https://northwind.io/jobs"),
        ("Backend Engineer", "https://northwind.io/careers/"),
        ("Backend Engineer", "https://northwind.io/"),
    ]
    assert posting_link("Backend Engineer", "", links, SITE) == ""


def test_a_plain_http_link_is_refused() -> None:
    links = [("Backend Engineer", "http://northwind.io/jobs/backend-engineer")]
    assert posting_link("Backend Engineer", "", links, SITE) == ""


def test_a_www_address_of_the_companys_site_is_accepted() -> None:
    links = [("Backend Engineer", "https://www.northwind.io/jobs/backend-engineer")]
    assert posting_link("Backend Engineer", "", links, SITE) == (
        "https://www.northwind.io/jobs/backend-engineer"
    )


def test_a_title_with_no_words_or_no_links_gives_nothing() -> None:
    assert posting_link("", "", LINKS, SITE) == ""
    assert posting_link("Backend Engineer", "", [], SITE) == ""


def test_the_page_stays_the_link_when_no_link_matches() -> None:
    [role] = page_roles(
        [{"title": "Backend Engineer"}],
        PAGES,
        BACKEND,
        "acmegrid.io",
        links=[("Pricing", "https://acmegrid.io/pricing")],
    )
    assert role["url"] == "https://acmegrid.io/careers"


def test_the_roles_own_link_is_used_when_the_page_has_one() -> None:
    [role] = page_roles(
        [{"title": "Backend Engineer"}],
        PAGES,
        BACKEND,
        "acmegrid.io",
        links=[("Backend Engineer", "https://acmegrid.io/careers/backend-engineer-4")],
    )
    assert role["url"] == "https://acmegrid.io/careers/backend-engineer-4"


def test_a_board_role_remembers_the_page_that_listed_it() -> None:
    posting = Posting(title="Backend Engineer", url="", place="Berlin")
    listed = build_roles(
        [posting],
        BACKEND,
        source="board",
        hosts=["boards.greenhouse.io"],
        company_domain="acme.example",
        listed_on="https://boards.greenhouse.io/acme",
    )
    assert listed[0]["listed_on"] == "https://boards.greenhouse.io/acme"
    best = best_role({"open_roles": listed})
    assert best is not None and best["listed_on"] == "https://boards.greenhouse.io/acme"
    plain = build_roles([posting], BACKEND, source="board", hosts=[], company_domain="acme.example")
    assert "listed_on" not in plain[0]


def test_the_best_role_is_the_one_the_note_names() -> None:
    research = {
        "open_roles": [
            {"title": "Compensation Analyst", "match": True},
            {"title": "Compensation Program Manager", "match": True},
        ]
    }
    named = best_role(research, "I saw your Compensation Program Manager role")
    assert named is not None and named["title"] == "Compensation Program Manager"
    unnamed = best_role(research, "no role named")
    assert unnamed is not None and unnamed["title"] == "Compensation Analyst"


def test_matches_past_the_first_fifty_postings_are_kept_over_non_matches() -> None:
    feed = [post(f"Gardener {i}", f"Town {i}") for i in range(80)]
    feed += [post("Backend Engineer", "Late Town")]
    roles = built(feed)
    assert len(roles) == 50
    assert roles[0]["title"] == "Backend Engineer" and roles[0]["match"]


def test_a_posting_without_a_link_points_at_the_page_that_listed_it() -> None:
    roles = build_roles(
        [post("Backend Engineer", url="http://elsewhere.test/x")],
        BACKEND,
        source="board",
        hosts=["boards.example.org"],
        company_domain="acmegrid.io",
        listed_on="https://boards.example.org/acmegrid",
    )
    assert roles[0]["url"] == "https://boards.example.org/acmegrid"


def test_a_page_role_keeps_the_page_it_was_read_on_even_off_the_company_host() -> None:
    roles = page_roles(
        [{"title": "Backend Engineer", "place": "Remote"}],
        {"https://jobs.vendor.test/acmegrid": "Open: Backend Engineer, Remote"},
        BACKEND,
        "acmegrid.io",
    )
    assert roles[0]["url"] == "https://jobs.vendor.test/acmegrid"
