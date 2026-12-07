# ruff: noqa: F811  (fixtures imported by name are used as arguments)
"""The drafted profile never cuts a line inside a word (job seeker); a seller's drafting is as it
was. The prompt asks for one achievement and one proof per line. Every name is invented."""

from __future__ import annotations

from typing import Any

from outbound.db.uow import UnitOfWorkFactory
from outbound.prompts import setup as setup_prompts
from tests.db.test_candidate_sources import (  # noqa: F401  (fixtures used by name)
    SEEKER_REPLY,
    SeekerLlm,
    add_full_sources,
    drafts,
    seeker,
)
from tests.db.test_setup_draft import drafts as seller_drafts
from tests.db.test_setup_draft import workspace  # noqa: F401
from tests.stages.fakes import FakeLlm

LONG = (
    "Maintained the retry layer used by 5 services, with 14 merged PRs in some-org/some-repo, "
    "wrote the on-call guide that new engineers still use when they join the platform team, "
    "and ran the migration of every service to the new queue without a single outage in a year"
)


def reply(**more: Any) -> dict[str, Any]:
    return {**SEEKER_REPLY, **more}


def test_a_long_achievement_is_cut_at_a_clause_never_in_a_word(
    factory: UnitOfWorkFactory, seeker: str
) -> None:
    add_full_sources(factory, seeker)
    llm = SeekerLlm(replies={"seeker_profile": reply(case_studies=[LONG])})
    [line] = drafts(factory, seeker, llm=llm).seeker_profile().fields["case_studies"]
    assert len(LONG) > 200 and 150 < len(line) <= 200
    assert LONG.startswith(line)
    assert LONG[len(line)] == ","  # ended where a clause ended, not inside a word


def test_a_long_line_with_a_semicolon_is_split_into_two_facts_not_lost(
    factory: UnitOfWorkFactory, seeker: str
) -> None:
    first = "Maintained the retry layer used by 5 services and its on-call guide for new engineers"
    second = (
        "14 merged PRs in some-org/some-repo, a project with many outside contributors and a "
        "strict review process that every change went through before it was released"
    )
    long = f"{first}; {second}; and a talk about both at a regional meetup for platform engineers"
    add_full_sources(factory, seeker)
    llm = SeekerLlm(replies={"seeker_profile": reply(case_studies=[long, "Won a hackathon"])})
    lines = drafts(factory, seeker, llm=llm).seeker_profile().fields["case_studies"]
    assert lines[0] == first
    assert lines[1].startswith("14 merged PRs in some-org/some-repo")  # the number kept whole
    assert "Won a hackathon" in lines
    assert all(len(x) <= 200 for x in lines)


def test_a_line_that_fits_is_kept_as_written(factory: UnitOfWorkFactory, seeker: str) -> None:
    exact = "w" * 100 + " " + "v" * 99  # exactly 200 characters
    add_full_sources(factory, seeker)
    llm = SeekerLlm(
        replies={"seeker_profile": reply(case_studies=[exact, "32 merged PRs in A and B"])}
    )
    assert drafts(factory, seeker, llm=llm).seeker_profile().fields["case_studies"] == [
        exact,
        "32 merged PRs in A and B",  # a total kept in the source's words, with what it covers
    ]


def test_long_text_fields_are_cut_at_a_sentence_not_a_word(
    factory: UnitOfWorkFactory, seeker: str
) -> None:
    sentence = "I build payment services and care about small, reliable systems. "
    narrative = sentence * 200  # about 13,000 characters
    add_full_sources(factory, seeker)
    llm = SeekerLlm(replies={"seeker_profile": reply(narrative=narrative, mission="m" * 3)})
    fields = drafts(factory, seeker, llm=llm).seeker_profile().fields
    assert len(fields["narrative"]) <= 8000
    assert fields["narrative"].endswith("systems.")
    assert fields["mission"] == "mmm"


def test_the_seller_drafting_cuts_as_it_always_did(
    factory: UnitOfWorkFactory, workspace: str
) -> None:
    line = "word " * 60  # 300 characters
    llm = FakeLlm({"profile_draft": {"case_studies": [line], "narrative": "y" * 9000}})
    fields = seller_drafts(factory, workspace, llm=llm).profile("globex-sensors.com").fields
    assert fields["case_studies"] == [line.strip()[:200]]  # a hard cut, as before
    assert fields["narrative"] == "y" * 8000


def test_the_prompt_asks_for_one_achievement_and_one_proof_per_line() -> None:
    text = " ".join(setup_prompts.SEEKER_PROFILE_SYSTEM_PROMPT.split())
    for phrase in (
        "One achievement per line, each with ONE proof",
        "at most about 160 characters",
        "never a line that stops mid-phrase",
        "Keep a count in the source's own words and scope",
        "never add counts together and never widen or move a count",
    ):
        assert phrase in text, phrase
    assert "One achievement per line" not in setup_prompts.PROFILE_SYSTEM_PROMPT


def test_a_model_failure_says_the_sources_were_read(
    factory: UnitOfWorkFactory, seeker: str
) -> None:
    add_full_sources(factory, seeker)
    llm = SeekerLlm(replies={"seeker_profile": "no json here"})
    found = drafts(factory, seeker, llm=llm).seeker_profile()
    assert (found.drafted, found.reason) == (False, "model_unavailable")
