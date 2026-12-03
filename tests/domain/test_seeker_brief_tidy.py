"""A job seeker's drafted brief keeps no must-have nobody can judge.

The real brief said "hires remotely from where <name> lives" with no location, and had five
narrow must-haves (libraries, self-hosted inference). Invented people.
"""

from __future__ import annotations

from outbound.domain.brief import Brief, Criterion, for_seeker
from outbound.prompts.seeker import SEEKER_BRIEF_SYSTEM_PROMPT


def brief(*musts: tuple[str, int]) -> Brief:
    return Brief(must_haves=tuple(Criterion(t, w) for t, w in musts))


def texts(b: Brief) -> list[str]:
    return [c.text for c in b.must_haves]


def test_a_condition_about_where_the_person_lives_goes_when_no_place_is_given() -> None:
    drafted = brief(
        ("has its own engineering team", 3), ("hires remotely from where Mira lives", 2)
    )
    assert texts(for_seeker(drafted, location="")) == ["has its own engineering team"]
    assert texts(for_seeker(drafted, location="  ")) == ["has its own engineering team"]


def test_it_stays_when_a_place_is_given() -> None:
    drafted = brief(("hires remotely from where Mira lives", 2))
    assert texts(for_seeker(drafted, location="Leeds, UK")) == texts(drafted)


def test_a_must_have_that_names_the_person_goes() -> None:
    drafted = brief(("has its own engineering team", 3), ("would value Mira Test's background", 1))
    assert texts(for_seeker(drafted, name="Mira Test")) == ["has its own engineering team"]


def test_at_most_four_are_kept_the_heaviest_first_in_the_order_written() -> None:
    drafted = brief(
        ("uses pgvector", 1),
        ("has its own engineering team", 3),
        ("self-hosts inference", 1),
        ("builds a software product", 3),
        ("hires engineers remotely", 2),
        ("uses FastAPI", 1),
    )
    kept = for_seeker(drafted)
    assert texts(kept) == [
        "uses pgvector",  # first of the weight-1 ones, which fill the fourth place
        "has its own engineering team",
        "builds a software product",
        "hires engineers remotely",
    ]


def test_four_or_fewer_are_left_alone() -> None:
    drafted = brief(("a", 1), ("b", 2), ("c", 3), ("d", 1))
    assert for_seeker(drafted) == drafted


def test_the_prompt_asks_for_three_judgeable_must_haves_and_no_name_or_invented_place() -> None:
    text = " ".join(SEEKER_BRIEF_SYSTEM_PROMPT.split())
    assert "At most THREE must-haves" in text
    assert "company's own website would usually say" in text
    assert "stack items" in text and "buying_signals" in text
    assert 'Never write "where <the person> lives"' in text
    assert "Never use the person's name" in text
    assert "The summary describes the employer" in text
