"""What a job seeker's words may say about the sender: only what the profile gives.

A real run invented "I'm in <country>" for a person whose profile had no place at all, and the
checking model let it pass. The check is code (``outbound.domain.sender_claims``). The people
here are invented.
"""

from __future__ import annotations

import pytest

from outbound.domain.sender_claims import claim_issues, remove_claims, unsupported_claims

NO_PLACE = {"signature_name": "Mira Test", "geographic_focus": "Remote", "overlap_hours": ""}
LEEDS = {"location": "Leeds, United Kingdom", "overlap_hours": "10:00 to 14:00 CET"}


def kinds(text: str, profile: dict[str, str] = NO_PLACE) -> list[tuple[str, str]]:
    return [(c.kind, c.what) for c in unsupported_claims(text, profile)]


@pytest.mark.parametrize(
    "text",
    [
        "I'm in Norway and looking for remote work.",
        "I\u2019m in Norway and looking for remote work.",
        "I am based in Norway.",
        "I'm currently based in Oslo.",
        "I live in Pune.",
        "I'm from Pune.",
        "Based in Lisbon, I can start in a month.",
        "Here in Lisbon the days are long.",
        "I work from Lisbon most weeks.",
        "I'm a Lisbon-based engineer.",
        "A Lisbon-based developer who likes queues.",
        "I've lived in Oslo for years.",
    ],
)
def test_a_statement_of_where_the_sender_is_is_an_issue_when_no_place_is_given(text: str) -> None:
    found = kinds(text)
    assert found and found[0][0] in ("place", "mention"), found


@pytest.mark.parametrize(
    "text",
    [
        "I can overlap with IST mornings.",
        "My hours are CET, give or take.",
        "I work in PST.",
    ],
)
def test_a_time_zone_claim_needs_the_location_or_the_overlap_hours(text: str) -> None:
    assert kinds(text)[0][0] == "time zone"


def test_a_time_zone_the_overlap_hours_name_is_supported() -> None:
    assert unsupported_claims("I can overlap with CET mornings.", LEEDS) == []
    assert unsupported_claims("I can overlap with IST mornings.", LEEDS) != []


@pytest.mark.parametrize(
    "text",
    [
        "Your Berlin office opened last month.",
        "I did a project for a client in Norway.",
        "I build tools for teams based in Oslo.",
        "Your team is based in Oslo.",
        "Berlin-based start-ups often hire early.",
        "I saw the platform runs in the Frankfurt region.",
        "I'm in Slack all day and answer quickly.",
    ],
)
def test_a_place_that_belongs_to_the_company_or_a_project_is_not_the_senders(text: str) -> None:
    assert kinds(text) == []


def test_a_place_the_location_names_is_supported() -> None:
    assert unsupported_claims("I live in Leeds.", LEEDS) == []
    assert unsupported_claims("I'm based in the UK.", LEEDS) == []  # a name for the same place
    assert unsupported_claims("I'm in Norway.", LEEDS) != []


def test_where_they_want_to_work_is_not_where_they_are() -> None:
    profile = {"location": "", "geographic_focus": "Norway, remote"}
    assert unsupported_claims("I'm in Norway.", profile) != []


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("I speak German and Hindi.", "language"),
        ("I'm fluent in French.", "language"),
        ("I need visa sponsorship.", "permit"),
        ("I hold a work permit for the EU.", "permit"),
        ("I'm 29 and ready to move.", "age"),
        ("As a woman in engineering I care about this.", "gender"),
        ("I'm an Indian engineer.", "nationality"),
    ],
)
def test_languages_permits_age_gender_and_nationality_are_never_stated_unless_given(
    text: str, kind: str
) -> None:
    assert kinds(text)[0][0] == kind


def test_the_profile_may_give_them() -> None:
    profile = {**NO_PLACE, "narrative": "Speaks German and Hindi. Holds a work permit for the EU."}
    assert unsupported_claims("I speak German and Hindi.", profile) == []
    assert unsupported_claims("I hold a work permit for the EU.", profile) == []
    assert unsupported_claims("I speak French.", profile) != []


def test_what_the_person_typed_supports_it() -> None:
    text = "I'm in Norway this month."
    assert unsupported_claims(text, NO_PLACE) != []
    assert unsupported_claims(text, NO_PLACE, stated="Say I am in Norway this month") == []


def test_a_name_or_a_college_says_nothing_so_no_place_is_inferred() -> None:
    profile = {"signature_name": "Priya Nair", "narrative": "Studied at a college in Kerala."}
    assert unsupported_claims("I'm in India and looking for remote work.", profile) != []


def test_the_issue_names_the_words_and_says_what_to_do() -> None:
    [why] = claim_issues("I'm in Norway and looking for remote work.", NO_PLACE)
    assert "I'm in Norway" in why and "take it out" in why


def test_a_sentence_with_a_claim_is_cut_when_that_leaves_a_sound_text() -> None:
    text = (
        "Hi Jo,\n\nYour pages say the team moves jobs to queues. I'm in Norway and looking for "
        "remote work. I wrote a queue of workers.\n\nAre you hiring?\n\nMira"
    )
    cut = remove_claims(text, NO_PLACE)
    assert cut is not None and "Norway" not in cut
    assert cut.endswith("Are you hiring?\n\nMira")
    assert "I wrote a queue of workers." in cut
    assert unsupported_claims(cut, NO_PLACE) == []


def test_a_claim_in_the_ask_is_not_cut_it_is_left_for_a_flag() -> None:
    assert remove_claims("Would UK hours work if I'm in Oslo?", NO_PLACE) is None


def test_nothing_left_means_it_is_not_cleanly_cut() -> None:
    assert remove_claims("I live in Oslo.", NO_PLACE) is None


def test_clean_text_comes_back_unchanged() -> None:
    text = "Your pages say the team moves jobs to queues."
    assert remove_claims(text, NO_PLACE) == text
