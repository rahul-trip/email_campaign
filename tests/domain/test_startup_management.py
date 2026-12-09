"""A corporate seeker who chooses start-ups: who hires, which management roles match, and the note's
wording. Every title and company here is made up."""

from __future__ import annotations

import pytest

from outbound.domain.enums import Track
from outbound.domain.job_roles import Wish, role_match
from outbound.domain.ranking import is_decision_maker, never_target
from outbound.domain.suggestions import STARTUP_HIRERS, titles_to_write_to, wants_startups
from outbound.prompts import seeker, seeker_corporate

CORPORATE = Track.CORPORATE
ROLES = ["Total Rewards Manager"]
LINE = "write to a small team"


def test_startup_hirers_are_added_only_when_start_ups_are_chosen() -> None:
    plain = titles_to_write_to(ROLES, CORPORATE)
    with_startups = titles_to_write_to(ROLES, CORPORATE, startups=True)
    assert set(plain) <= set(with_startups)
    for title in STARTUP_HIRERS:
        assert title in with_startups
    assert "COO" not in plain and "Chief of Staff" not in plain and "CEO" not in plain
    assert plain == titles_to_write_to(ROLES, CORPORATE, startups=False)
    # Engineers are untouched by the flag.
    assert titles_to_write_to([], Track.ENGINEERING, startups=True) == titles_to_write_to(
        [], Track.ENGINEERING
    )


def test_wants_startups() -> None:
    assert wants_startups(["startup", "large"])
    assert wants_startups([], "Funded start-ups")
    assert not wants_startups(["large"], "Global capability centres")


def test_the_server_accepts_founders_and_ceos_as_hirers_when_startups_are_chosen() -> None:
    wanted = titles_to_write_to(ROLES, CORPORATE, startups=True)
    for title in ("Founder", "Co-founder", "CEO", "COO", "Head of People", "Chief of Staff"):
        assert is_decision_maker(title, wanted, seeker=True, track=CORPORATE), title
    # Without start-ups the chief executive still is not a corporate hirer.
    plain = titles_to_write_to(ROLES, CORPORATE)
    assert not is_decision_maker("CEO", plain, seeker=True, track=CORPORATE)
    assert never_target("Chief Executive Officer")
    assert not never_target("Chief Executive Officer", executives=True)
    assert never_target("Chief Technology Officer", executives=True)


@pytest.mark.parametrize(
    "title",
    ["Head of Operations", "Chief of Staff", "Operations Manager", "Head of Finance",
     "Programme Manager", "General Manager", "People Operations Manager"],
)  # fmt: skip
def test_management_titles_match_a_corporate_seeker_who_wants_operations(title: str) -> None:
    wish = Wish(roles=("Operations Manager", "People Operations Manager"), track=CORPORATE)
    assert role_match(title, wish).strength >= 2


def test_management_titles_need_a_management_wish_and_never_engineering_or_selling() -> None:
    rewards = Wish(roles=("Total Rewards Manager",), track=CORPORATE)
    assert role_match("Chief of Staff", rewards).strength == 0
    ops = Wish(roles=("Operations Manager",), track=CORPORATE)
    for title in ("Engineering Manager", "Software Engineer", "Sales Manager"):
        assert role_match(title, ops).strength == 0, title
    engineer = Wish(roles=("Backend Engineer", "Operations Manager"), track=Track.ENGINEERING)
    assert role_match("Chief of Staff", engineer).strength == 0


def _texts(module: object) -> list[str]:
    return [v for v in vars(module).values() if isinstance(v, str)]


def test_only_the_corporate_note_speaks_to_a_small_team() -> None:
    assert LINE in seeker_corporate.seeker_actor_system_prompt(60, 120)
    assert LINE not in seeker.seeker_actor_system_prompt(60, 120)
