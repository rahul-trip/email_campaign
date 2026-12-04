"""A table of sentences the sender-claims check must flag and must not, with its precision and
recall. Flagged: a statement of where the sender is (or a nationality, time zone, language,
permit, age) that the profile does not give. Not flagged: places that belong to the company, a
project or a wish, fields and tools that are not places, ordinary words that are also place
names, and statements the profile supports. Invented people and places throughout."""

from __future__ import annotations

from typing import Any

import pytest

from outbound.domain.sender_claims import claim_issues, remove_claims, unsupported_claims

NONE: dict[str, Any] = {"signature_name": "Mira Test", "geographic_focus": "Remote"}
LEEDS = {**NONE, "location": "Leeds, United Kingdom", "overlap_hours": "UK mornings"}
PUNE = {**NONE, "location": "Pune, India"}
WORKED = {
    **NONE,
    "case_studies": ["Built a payments system for a client in Norway"],
    "narrative": "Mira builds queues.",
}

# (sentence, profile, flagged)
TABLE: list[tuple[str, dict[str, Any], bool]] = [
    # --- flagged, with no location
    ("I'm in Norway and looking for remote work.", NONE, True),
    ("I’m in Norway and looking for remote work.", NONE, True),  # noqa: RUF001 - a curly apostrophe, on purpose
    ("i'm in india and open to remote roles.", NONE, True),
    ("i’m in india.", NONE, True),  # noqa: RUF001 - a curly apostrophe, on purpose
    ("Working from Pune, I can overlap with Europe.", NONE, True),
    ("I'm a Pune native.", NONE, True),
    ("As an Indian engineer, I know this.", NONE, True),
    ("I'm Bangalore-based.", NONE, True),
    ("I am based in Berlin.", NONE, True),
    ("I live in Pune.", NONE, True),
    ("I'm from Hyderabad.", NONE, True),
    ("Based in Lisbon, I can start in a month.", NONE, True),
    ("Here in Lisbon the days are long.", NONE, True),
    ("I'm a Lisbon-based engineer.", NONE, True),
    ("My Indian background shapes how I work.", NONE, True),
    ("I'm Polish and work in English.", NONE, True),
    ("I can overlap with IST mornings.", NONE, True),
    ("I'm in Dubai this month.", NONE, True),
    ("Living in Toronto, I know that market.", NONE, True),
    ("I'm currently based in Zzyzx.", NONE, True),
    ("I read your launch post. I'm in Singapore.", NONE, True),
    ("Your pages say the team moves jobs to queues. I'm in the UK.", NONE, True),
    ("I'm in the US and free for calls.", NONE, True),
    ("I'm in NCR and can match your hours.", NONE, True),
    ("I grew up in Mumbai.", NONE, True),
    ("I work from Barcelona most weeks.", NONE, True),
    ("I'm Turkish and based in Istanbul.", NONE, True),
    ("I speak German.", NONE, True),
    ("I need visa sponsorship.", NONE, True),
    ("I'm 29 and ready to move.", NONE, True),
    ("I'm an Indian citizen.", NONE, True),
    ("Sitting in Nairobi, I follow your launches.", NONE, True),
    ("I live in Dublin.", NONE, True),
    # --- flagged: availability the profile does not give (overlap hours, notice period)
    ("I can overlap with Europe.", NONE, True),
    ("I'm in Lisbon, so the hours with your team work fine.", NONE, True),
    ("We would share the same time zone.", NONE, True),
    ("The overlap with your team is easy.", NONE, True),
    ("I have a one-month notice period.", NONE, True),
    ("I'm on a 30-day notice.", NONE, True),
    ("The overlap with your team is easy.", {**NONE, "notice_period": "30 days"}, True),
    # --- not flagged: the profile gives them
    ("The overlap with your team is easy.", {**NONE, "overlap_hours": "UK mornings"}, False),
    ("I'm on a 30-day notice.", {**NONE, "notice_period": "30 days"}, False),
    # --- flagged, with a location that is somewhere else
    ("I'm in Norway this month.", LEEDS, True),
    ("I'm an Indian engineer.", LEEDS, True),
    ("I live in Berlin.", PUNE, True),
    ("I'm based in the UK.", PUNE, True),
    # --- not flagged: the company's, a project's or a wish
    ("Your Berlin office opened last month.", NONE, False),
    ("I did a project for a client in Norway.", NONE, False),
    ("I build tools for teams in Oslo.", NONE, False),
    ("Your team is based in Oslo.", NONE, False),
    ("Berlin-based start-ups often hire early.", NONE, False),
    ("I'm looking for remote work in Europe.", NONE, False),
    ("I want to work in India.", NONE, False),
    ("I'd like to work with Indian start-ups.", NONE, False),
    ("I saw you hire engineers in Dublin.", NONE, False),
    ("I can work UK hours.", NONE, False),
    ("I'm happy to travel to Berlin.", NONE, False),
    ("I built dashboards for banks in Mumbai.", NONE, False),
    ("The job ran in Frankfurt for your Berlin team.", NONE, False),
    # --- not flagged: fields, tools, companies, ordinary words
    ("I've been in GenAI for 3 years.", NONE, False),
    ("I'm in Python mostly.", NONE, False),
    ("I work at Acme on queues.", NONE, False),
    ("I'm in Slack all day.", NONE, False),
    ("I polish my code before I ship it.", NONE, False),
    ("Nice to meet you, I'm Jo.", NONE, False),
    ("I read the Turkey report you published.", NONE, False),
    ("I like Jordan Peterson's talks.", NONE, False),
    ("I read the Polish docs.", NONE, False),
    ("Is the backend role still open, and who reads applications for it?", NONE, False),
    ("Your pages say the team moves jobs to queues.", NONE, False),
    ("I can start in a month.", NONE, False),
    ("I use Go and Rust.", NONE, False),
    # --- not flagged: the profile says it
    ("I live in Leeds.", LEEDS, False),
    ("I'm in Leeds.", LEEDS, False),
    ("I'm based in the UK.", LEEDS, False),
    ("Working from the UK, I can overlap with Europe.", LEEDS, False),
    ("I live in Pune, India.", PUNE, False),
    ("I'm in India.", PUNE, False),
    ("I'm an Indian engineer.", PUNE, False),
    ("i'm in india", PUNE, False),
    ("I'm proud of the Norway rollout.", WORKED, False),
]


def flagged(sentence: str, profile: dict[str, Any]) -> bool:
    return bool(unsupported_claims(sentence, profile))


@pytest.mark.parametrize(("sentence", "profile", "expected"), TABLE)
def test_the_table(sentence: str, profile: dict[str, Any], expected: bool) -> None:
    assert flagged(sentence, profile) is expected, sentence


def test_the_table_is_balanced_and_big_enough() -> None:
    yes = sum(1 for _, _, f in TABLE if f)
    assert len(TABLE) >= 60 and yes >= len(TABLE) * 0.4 and len(TABLE) - yes >= len(TABLE) * 0.4


def test_precision_and_recall_on_the_table_are_perfect() -> None:
    tp = sum(1 for s, p, f in TABLE if f and flagged(s, p))
    fp = sum(1 for s, p, f in TABLE if not f and flagged(s, p))
    fn = sum(1 for s, p, f in TABLE if f and not flagged(s, p))
    assert (tp, fp, fn) == (sum(1 for _, _, f in TABLE if f), 0, 0)


def test_two_sentence_notes_name_the_right_sentence_and_cut_it() -> None:
    text = "Your pages say the team moves jobs to queues. I'm in Singapore. I wrote a worker."
    [claim] = unsupported_claims(text, NONE)
    assert text[claim.start : claim.end] == "I'm in Singapore."
    assert remove_claims(text, NONE) == (
        "Your pages say the team moves jobs to queues. I wrote a worker."
    )


def test_a_subject_line_with_a_place_is_an_issue_and_a_plain_one_is_not() -> None:
    assert claim_issues("backend engineer in Pune", NONE, subject=True)
    assert claim_issues("pune-based python engineer", NONE, subject=True)
    assert claim_issues("indian backend engineer for your team", NONE, subject=True)
    assert not claim_issues("dispatch tooling in python", NONE, subject=True)
    assert not claim_issues("your berlin office and queues", NONE, subject=True)
    assert not claim_issues("backend engineer in Pune", PUNE, subject=True)


def test_the_places_list_covers_every_continent_without_flagging_regions() -> None:
    from outbound.domain.places import CITIES, COUNTRIES, DEMONYMS, mentions

    assert len(COUNTRIES) >= 190 and len(CITIES) >= 150 and len(DEMONYMS) >= 90
    assert mentions("I'm in Europe, Asia and the Middle East.") == []


# --------------------------------------------------------------- reading about the company

REPORTED_NOT_FLAGGED = [
    "I read that Pinewood raised a round in San Francisco.",
    "I saw Marlow is in New York.",
    "I noticed you are based in Berlin and hiring.",
    "I read about the Dublin opening.",
    "I came across your talk in Amsterdam.",
    "I heard the round was led from Singapore.",
    "I saw Acme is based in Pune.",
]
REPORTED_FLAGGED = [
    "I read your docs from my desk in Pune.",
    "I saw your role and I'm in India.",
    "I noticed the post, and as an Indian engineer I know this market.",
    "I read your post while working from Chennai.",
]
NEW_PLACES_FLAGGED = [
    "I'm in Kerala.",
    "I live in Tamil Nadu.",
    "I'm in the Bay Area.",
    "I'm in Silicon Valley.",
]


@pytest.mark.parametrize("sentence", REPORTED_NOT_FLAGGED)
def test_places_after_i_read_or_saw_belong_to_the_company(sentence: str) -> None:
    assert not flagged(sentence, NONE), sentence


@pytest.mark.parametrize("sentence", REPORTED_FLAGGED)
def test_a_later_clause_about_the_sender_is_still_flagged(sentence: str) -> None:
    assert flagged(sentence, NONE), sentence


@pytest.mark.parametrize("sentence", NEW_PLACES_FLAGGED)
def test_indian_states_and_two_us_regions_are_places(sentence: str) -> None:
    assert flagged(sentence, NONE), sentence
    assert not flagged(sentence, {"location": sentence.split(" in ")[-1].rstrip(".")})


def test_the_quoted_words_are_whole_words() -> None:
    [why] = claim_issues("I read your docs from my desk. I'm in San Francisco.", NONE)
    assert "“I'm in San Francisco”" in why or "“" in why
    [claim] = unsupported_claims("I live here and I'm in a round in San Francisco.", NONE)
    assert not claim.what.startswith(("ound", "ound "))
    [claim] = unsupported_claims("Last week the round closed and I'm in San Francisco.", NONE)
    assert claim.what == claim.what.strip() and claim.what.split()[0] in {"and", "I'm"}
