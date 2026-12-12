"""Who works at the company: the rules, on real results from a live run."""

from __future__ import annotations

import pytest

from outbound.domain.placement import (
    Placement,
    clean_title,
    common_word_employers,
    employer_named,
    is_company_entry,
    place_by_rules,
    without_name,
)


def place(
    name: str, headline: str, employer: str, company: str, domain: str, snippet: str = ""
) -> Placement:
    return place_by_rules(
        name=name,
        headline=headline,
        employer=employer,
        snippet=snippet,
        company=company,
        domain=domain,
    ).placement


@pytest.mark.parametrize(
    ("name", "headline", "employer", "company", "domain", "expected"),
    [
        # the profile names exactly this company
        (
            "Ben Dyer",
            "Founder/CTO, HyperProbe (YC S26)",
            "",
            "HyperProbe",
            "hyperprobe.co",
            "works_here",
        ),
        ("Jane Doe", "CTO", "Acme Energy", "Acme Energy Ltd", "acme.co.uk", "works_here"),
        ("Sam Lee", "CTO at Golf", "", "Golf", "golf.dev", "works_here"),
        # a person who only shares the company's name
        ("Kristen Coval", "Amazon Web Services (AWS)", "", "Coval", "coval.dev", "not_here"),
        (
            "Patrick Coval",
            "East Rochester, New York, United States",
            "",
            "Coval",
            "coval.dev",
            "not_here",
        ),
        ("Aiir Consulting", "", "", "Aiir", "useaiir.com", "not_here"),
        ("Rei Orikata", "", "", "Orikata Bio", "orikata.ai", "not_here"),
        # a different employer
        ("Dan Roth", "CTO", "G&W Electric", "Volue", "volue.com", "not_here"),
        # a longer company name is not this company: the model decides
        ("Jared Solomon", "Co-Founder & CEO, Five Iron Golf", "", "Golf", "golf.dev", "unsure"),
        ("Isak Bergset", "Head of Sale, Volue Power Grid", "", "Volue", "volue.com", "unsure"),
        # nothing to go on
        ("Sam Lee", "Chief Technology Officer", "", "Volue", "volue.com", "unsure"),
    ],
)
def test_rules_place_the_clear_cases_and_leave_the_rest(
    name: str, headline: str, employer: str, company: str, domain: str, expected: str
) -> None:
    assert place(name, headline, employer, company, domain) is Placement(expected)


def test_a_person_the_companys_own_site_names_works_here() -> None:
    placed = place_by_rules(
        name="Kaoru Orikata",
        headline="",
        employer="",
        snippet="",
        company="Orikata Bio",
        domain="orikata.ai",
        site_text="Our team: Kaoru Orikata, founder, and others.",
    )
    assert placed.placement is Placement.WORKS_HERE


def test_a_surname_is_not_read_as_the_company_being_mentioned() -> None:
    assert "coval" not in without_name("Kristen Coval at Amazon", "Kristen Coval").split()


def test_a_snippet_that_names_the_company_keeps_a_namesake_unsure() -> None:
    placed = place_by_rules(
        name="Pierre Coval",
        headline="COO",
        employer="",
        snippet="Pierre leads operations at Coval since 2020",
        company="Coval",
        domain="coval.dev",
    )
    assert placed.placement is Placement.UNSURE


def test_one_shared_word_in_the_employer_is_another_company() -> None:
    placed = place(
        name="Jithin James", headline="Data Science", employer="Gapblue Software Labs Pvt Ltd",
        company="Vibrant Labs", domain="vibrantlabs.com",
    )  # fmt: skip
    assert placed is Placement.NOT_HERE


# ------------------------------------------------------------------ lookalikes and titles (R-58)


def test_a_longer_name_holding_the_company_word_is_named_as_the_employer() -> None:
    assert employer_named("CEO at Maritime Transportation", "", "Maritime", "maritime.io") == (
        "Maritime Transportation"
    )
    assert employer_named("Co-Founder, Five Iron Golf", "", "Golf", "golf.dev") == "Five Iron Golf"
    assert employer_named("CTO at Maritime", "", "Maritime", "maritime.io") == ""  # the company
    assert employer_named("CTO", "G&W Electric", "Volue", "volue.com") == ""  # no shared word


def test_many_different_companies_sharing_the_word_make_it_a_common_word() -> None:
    many = ["Maritime Transportation", "Atlas Maritime", "Maritime Partners", ""]
    assert common_word_employers(many) == {
        "Maritime Transportation", "Atlas Maritime", "Maritime Partners",
    }  # fmt: skip
    # one or two longer names may be a part of the company ("Volue Power Grid"): left alone
    assert common_word_employers(["Volue Power Grid", "Volue Power Grid", ""]) == set()


@pytest.mark.parametrize(
    ("name", "company", "domain", "page"),
    [
        ("Matrix Security", "Matrix Security Group", "matrixsecurity.ai", True),
        ("Acme Careers", "Acme", "acme.com", True),
        ("Zep AI", "Zep AI", "getzep.com", True),
        ("Jane Doe", "Acme", "acme.com", False),
        ("Hue Mach", "Hue", "hue.ai", False),  # a person who shares the name: placement's job
    ],
)
def test_a_company_page_is_not_a_person(name: str, company: str, domain: str, page: bool) -> None:
    assert is_company_entry(name, company, domain) is page


@pytest.mark.parametrize(
    ("title", "company", "domain", "kept"),
    [
        ("Zep AI", "Zep AI", "getzep.com", None),
        ("Hue", "Hue", "hue.ai", None),
        ("Matrix Security Group", "Matrix Security", "matrixsecurity.ai", None),
        ("  ", "Acme", "acme.com", None),
        ("CTO", "Acme", "acme.com", "CTO"),
        ("Founder & CEO, Acme", "Acme", "acme.com", "Founder & CEO, Acme"),
    ],
)
def test_a_title_that_is_only_the_company_name_is_no_title(
    title: str, company: str, domain: str, kept: str | None
) -> None:
    assert clean_title(title, company, domain) == kept


# ------------------------------------------------------------------ the right people (PR 3)


def test_a_namesake_whose_text_only_repeats_the_surname_is_set_aside() -> None:
    from outbound.domain.placement import place_by_rules as place

    for snippet in ("Rindler family, Vienna", "J. Rindler, journalist", "Rindler Law Group"):
        placed = place(
            name="Joe Rindler", headline="Journalist", employer="", snippet=snippet,
            company="Rindler", domain="rindler.com",
        )  # fmt: skip
        assert placed.placement is Placement.NOT_HERE, snippet
    at_company = place(
        name="Eric Rindler", headline="Founder", employer="",
        snippet="Eric is a founder at Rindler", company="Rindler", domain="rindler.com",
    )  # fmt: skip
    assert at_company.placement is Placement.UNSURE


def test_a_role_the_search_asked_for_is_taken_only_when_the_snippet_says_it() -> None:
    from outbound.domain.placement import role_from_snippet as role

    roles = ["Co-Founder", "CTO"]
    said = role("Jane Doe is the co-founder of Rindler, building grids", "Jane Doe", roles,
                "Rindler", "rindler.com")  # fmt: skip
    assert said == "Co-Founder"
    assert role("Jane Doe writes about founders", "Jane Doe", roles, "Rindler", "rindler.com") == ""
    assert role("Co-founder at Elsewhere", "Jane Doe", roles, "Rindler", "rindler.com") == ""


def test_a_profile_address_must_be_the_persons_own() -> None:
    from outbound.domain.placement import profile_matches as ok

    assert ok("Jane Doe", "https://www.linkedin.com/in/jane-doe-1a2b3c4d", "CTO")
    assert ok("Jane Doe", "https://www.linkedin.com/in/jdoe", "CTO")
    assert not ok("Jordan Cornish", "https://www.linkedin.com/in/jordancornishjournalist", "CEO")
    assert ok("Jordan Cornish", "https://www.linkedin.com/in/jordancornishjournalist", "Journalist")
    assert not ok("Shridhar Ramaswamy", "https://www.linkedin.com/in/mark-lee-99", "CTO")


def test_a_first_name_that_is_the_companys_first_word_is_not_a_mention() -> None:
    placed = place_by_rules(
        name="Nga Tran",
        headline="Human Resources Lead",
        employer="",
        snippet="Nga is a people leader in Hanoi",
        company="NGA Human Resources",
        domain="ngahr.example",
    )
    assert placed.placement is Placement.NOT_HERE


def test_a_title_naming_another_unnamed_employer_is_not_here() -> None:
    placed = place_by_rules(
        name="Ravi Test",
        headline="Head of HR in an Autofinance Company",
        employer="",
        snippet="",
        company="Zorbo Capital",
        domain="zorbo.example",
    )
    assert placed.placement is Placement.NOT_HERE
