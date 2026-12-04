"""A seller's contacts: the campaign's wanted titles first, buying functions before back-office
ones, seniority last; a headline that names another business does not confirm anyone."""

from __future__ import annotations

from outbound.domain.entities import Contact
from outbound.domain.placement import (
    Placement,
    confirm_works_here,
    other_business_named,
    place_by_rules,
)
from outbound.domain.ranking import rank_contacts, wanted_index
from tests.domain.test_ranking import contact

TRADING = ["Head of Trading", "Head of Asset Management", "Head of Operations"]


def order(people: list[Contact], wanted: list[str] = TRADING, *, seeker: bool = False) -> list[str]:
    return [r.contact.id for r in rank_contacts(people, wanted, seeker=seeker)]


def test_an_it_head_does_not_satisfy_head_of_operations() -> None:
    assert wanted_index("Head of IT Operations", TRADING) == len(TRADING)
    assert wanted_index("Head of UK Operations & Maintenance", TRADING) == 2


def test_a_head_of_trading_comes_before_an_it_operations_head() -> None:
    people = [
        contact("ehab", "Head of IT Operations", rank=1),
        contact("dariush", "Head of Trading", rank=2),
    ]
    assert order(people) == ["dariush", "ehab"]


def test_a_wanted_title_beats_seniority() -> None:
    people = [
        contact("ceo", "Chief Executive Officer", rank=1),
        contact("asset", "Head of Asset Management", rank=2),
    ]
    assert order(people) == ["asset", "ceo"]


def test_back_office_heads_come_after_other_directors_unless_wanted() -> None:
    people = [
        contact("hr", "HR Director", rank=1),
        contact("energy", "Director of Energy Markets", rank=2),
    ]
    assert order(people) == ["energy", "hr"]
    assert order(people, ["HR Director"]) == ["hr", "energy"]


def test_the_operator_s_person_still_comes_first() -> None:
    from outbound.domain.enums import ContactSource

    people = [
        contact("trader", "Head of Trading", rank=1),
        contact("mine", "Head of IT", rank=2, source=ContactSource.OPERATOR),
    ]
    assert order(people) == ["mine", "trader"]


def test_a_job_seekers_order_is_unchanged() -> None:
    wanted = ["Engineering Manager"]
    people = [
        contact("sales", "Head of Sales", rank=1),
        contact("em", "Engineering Manager", rank=2),
        contact("cto", "CTO", rank=3),
    ]
    assert order(people, wanted, seeker=True) == ["em", "cto", "sales"]


def test_a_headline_naming_another_business_is_found() -> None:
    headline = "MD, Electric Metals | Capital-light nickel processing for batteries"
    assert other_business_named(headline, "Good Energy", "goodenergy.co.uk") == "Electric Metals"
    assert other_business_named("Head of Trading", "Good Energy", "goodenergy.co.uk") == ""
    assert other_business_named("MD, Good Energy | Power", "Good Energy", "goodenergy.co.uk") == ""


def test_a_models_works_here_is_not_taken_when_the_headline_names_another_business() -> None:
    headline = "MD, Electric Metals | Capital-light nickel processing"
    evidence = f"Andrew Smith - {headline} | Low Carbon alumni, London"
    got = confirm_works_here(
        Placement.WORKS_HERE,
        "x",
        name="Andrew Smith",
        headline=headline,
        evidence=evidence,
        company="Low Carbon",
        domain="lowcarbon.com",
    )
    assert got[0] is Placement.UNSURE


def test_a_works_here_needs_the_company_in_the_text() -> None:
    kw = {"name": "Ann Roe", "company": "Low Carbon", "domain": "lowcarbon.com"}
    no = confirm_works_here(
        Placement.WORKS_HERE, "x", headline="Head of Trading", evidence="Head of Trading", **kw
    )
    yes = confirm_works_here(
        Placement.WORKS_HERE,
        "x",
        headline="Head of Trading",
        evidence="Head of Trading at Low Carbon",
        **kw,
    )
    assert no[0] is Placement.UNSURE and yes[0] is Placement.WORKS_HERE
    assert confirm_works_here(Placement.NOT_HERE, "r", headline="", evidence="", **kw)[0] is (
        Placement.NOT_HERE
    )


def test_the_rules_still_confirm_a_headline_that_names_the_company() -> None:
    placed = place_by_rules(
        name="Ann Roe", headline="Head of Trading, Low Carbon", employer="", snippet="",
        company="Low Carbon", domain="lowcarbon.com",
    )  # fmt: skip
    assert placed.placement is Placement.WORKS_HERE


def test_a_function_after_the_role_is_not_another_business() -> None:
    for headline in (
        "Managing Director, Operations",
        "Director, Energy Trading",
        "Head of Trading",
    ):
        assert other_business_named(headline, "Good Energy", "goodenergy.co.uk") == ""
