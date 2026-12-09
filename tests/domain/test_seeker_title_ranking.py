"""Whom a job seeker writes to: a title on the customer side is not who hires engineers.

A real run ranked "Head of Solutions Engineering" above two founders for the wanted title "Head
of Engineering". Another showed one person read as two ("First Last First Last | Deputy CTO").
Invented people. A seller's ranking and names are unchanged.
"""

from __future__ import annotations

import pytest

from outbound.domain.entities import Contact
from outbound.domain.enums import ContactSource, ContactStatus
from outbound.domain.names import collapse_repeated_name, read_profile_title, split_listed_name
from outbound.domain.ranking import (
    can_be_written_to,
    is_commercial,
    is_decision_maker,
    rank_contacts,
    wanted_index,
)
from outbound.providers.ports import SearchHit
from outbound.stages.research.graph import search_people
from tests.stages.fakes import FakeSearch

WANTED = ["Head of Engineering"]


def contact(name: str, title: str | None, rank: int = 9) -> Contact:
    return Contact(
        id=name,
        workspace_id="w",
        company_id="c",
        rank=rank,
        source=ContactSource.SITE,
        status=ContactStatus.CANDIDATE,
        full_name=name,
        title=title,
    )


TEAM = [
    contact("Sol Eng", "Head of Solutions Engineering", rank=1),
    contact("Fay Founder", "Co-Founder", rank=2),
    contact("Cy Tee", "CTO", rank=3),
    contact("Hed Eng", "Head of Engineering", rank=4),
]


def order(seeker: bool) -> list[str]:
    return [r.contact.id for r in rank_contacts(TEAM, WANTED, seeker=seeker)]


def test_a_commercial_title_does_not_match_an_engineering_title_for_a_seeker() -> None:
    assert wanted_index("Head of Solutions Engineering", WANTED) == 0  # a seller: as before
    assert wanted_index("Head of Solutions Engineering", WANTED, seeker=True) == 1
    assert wanted_index("Head of Engineering", WANTED, seeker=True) == 0


def test_founders_and_ctos_outrank_it_and_it_comes_last() -> None:
    assert order(seeker=True) == ["Hed Eng", "Fay Founder", "Cy Tee", "Sol Eng"]


def test_a_sellers_ranking_is_unchanged() -> None:
    assert order(seeker=False)[0] == "Sol Eng"


def test_each_commercial_word_is_one() -> None:
    for title in (
        "Head of Solutions Engineering",
        "VP Sales Engineering",
        "Director of Support Engineering",
        "Customer Success Engineer",
        "Field CTO",
        "Pre-Sales Engineer",
        "Partner Engineering Lead",
        "People Engineering Manager",
        "Talent Lead",
        "Head of Marketing Engineering",
    ):
        assert is_commercial(title), title
    assert not is_commercial("Head of Engineering")
    assert not is_commercial("Co-Founder and CTO")


def test_a_commercial_title_is_no_decision_maker_for_a_seeker_unless_asked_for() -> None:
    assert is_decision_maker("Head of Solutions Engineering", WANTED)  # a seller's: as before
    assert not is_decision_maker("Head of Solutions Engineering", WANTED, seeker=True)
    assert is_decision_maker("Head of Solutions Engineering", ["Head of Solutions"], seeker=True)
    assert is_decision_maker("Co-Founder", WANTED, seeker=True)
    assert is_decision_maker("CTO", WANTED, seeker=True)


def test_nobody_is_written_to_who_is_only_a_commercial_title() -> None:
    sol = TEAM[0]
    assert can_be_written_to(sol, WANTED)
    assert not can_be_written_to(sol, WANTED, seeker=True)


def test_a_recruiter_matches_only_when_the_person_asked_for_one() -> None:
    lead = "Head of Talent Acquisition"
    assert not is_decision_maker(lead, ["Head of Engineering"], seeker=True)
    assert wanted_index("Technical Recruiter", ["Technical Recruiter"], seeker=True) == 0
    assert wanted_index("Technical Recruiter", ["Head of Engineering"], seeker=True) == 1
    # Not a founder who happens to recruit.
    assert is_decision_maker("Founder and CEO", WANTED, seeker=True)


def test_a_founder_who_also_sells_still_counts() -> None:
    people = [
        contact("Sol Eng", "Head of Sales", rank=1),
        contact("Fay", "Founder & Head of Sales"),
    ]
    ranked = [r.contact.id for r in rank_contacts(people, WANTED, seeker=True)]
    assert ranked == ["Fay", "Sol Eng"]


# ------------------------------------------------------------------ one person, not two


def test_a_name_shown_twice_is_one_name() -> None:
    assert collapse_repeated_name("Jane Doe Jane Doe") == "Jane Doe"
    assert collapse_repeated_name("jane doe Jane Doe") == "jane doe"
    assert collapse_repeated_name("Jane Doe") == "Jane Doe"
    assert collapse_repeated_name("Jo Jo") == "Jo Jo"  # two words: not a repeat
    assert collapse_repeated_name("Anna Maria Anna") == "Anna Maria Anna"


def test_a_listed_name_with_a_bar_gives_the_name_once_and_the_title() -> None:
    assert split_listed_name("Jane Doe Jane Doe | Deputy CTO") == ("Jane Doe", "Deputy CTO")
    assert split_listed_name("Jane Doe") == ("Jane Doe", "")


def test_a_linkedin_title_with_the_name_twice_is_read_as_one_person() -> None:
    title = "Jane Doe Jane Doe | Deputy CTO | LinkedIn"
    assert read_profile_title(title)[0] == "Jane Doe"


def test_the_people_search_reads_it_as_one_person() -> None:
    hit = SearchHit(
        url="https://www.linkedin.com/in/jane-doe-1234",
        title="Jane Doe Jane Doe - Deputy CTO - Acme | LinkedIn",
        snippet="Deputy CTO at Acme",
    )
    people = search_people(FakeSearch({}, [hit]), "Acme", "acme.example", ["CTO"])
    assert [p.name for p in people] == ["Jane Doe"]


# ------------------------------------------------------------------ hirers before engineers


def test_a_seeker_reaches_a_hirer_before_an_individual_contributor() -> None:
    people = [
        contact("Ivy Ic", "Senior Software Engineer", rank=1),
        contact("Rae Rec", "Technical Recruiter", rank=2),
        contact("Eli Em", "Engineering Manager", rank=3),
        contact("Dee Dir", "Director of Engineering", rank=4),
        contact("Cy Tee", "CTO", rank=5),
        contact("Pat Peer", "Staff Engineer", rank=6),
    ]
    ranked = [r.contact.id for r in rank_contacts(people, WANTED, seeker=True)]
    assert set(ranked[:4]) == {"Rae Rec", "Eli Em", "Dee Dir", "Cy Tee"}
    assert ranked[4:] == ["Ivy Ic", "Pat Peer"]


def test_an_individual_contributor_is_used_when_nobody_better_is_found() -> None:
    people = [contact("Ivy Ic", "Software Engineer", rank=1), contact("Pat", None, rank=2)]
    ranked = [r.contact.id for r in rank_contacts(people, WANTED, seeker=True)]
    assert ranked == ["Ivy Ic", "Pat"]


def test_a_sellers_order_of_individual_contributors_and_recruiters_is_unchanged() -> None:
    people = [
        contact("Ivy Ic", "Senior Software Engineer", rank=1),
        contact("Rae Rec", "Technical Recruiter", rank=2),
        contact("Eli Em", "Engineering Manager", rank=3),
    ]
    # by seniority level, then the finder's rank: the manager first, as before this change
    assert [r.contact.id for r in rank_contacts(people, WANTED)] == ["Eli Em", "Ivy Ic", "Rae Rec"]


@pytest.mark.parametrize(
    "title",
    [
        "HR Manager",
        "Total Rewards Manager",
        "Recruiter",
        "People Operations Lead",
        "Head of People",
    ],
)
def test_corporate_seeker_writes_to_people_function_staff(title: str) -> None:
    from outbound.domain.enums import Track
    from outbound.domain.ranking import is_decision_maker

    assert is_decision_maker(title, (), seeker=True, track=Track.CORPORATE)
    if title != "Head of People":  # the engineer track is unchanged
        assert not is_decision_maker(title, (), seeker=True)
