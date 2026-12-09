"""Live fixes 15: a corporate note that repeats the stock triad, opens on an award, says "my current
employer", or asks for another title than the matched posting is sent back and, if it never gets
there, stays flagged. Private-list entries that read as job titles are filtered. Synthetic data
only; no model is called."""

from __future__ import annotations

from outbound.domain.enums import WorkspaceKind
from outbound.domain.private_terms import PrivateTerm
from outbound.domain.profile_lists import (
    private_terms,
    shown_profile,
    terms_of,
)
from outbound.stages.copy.graph import CopyInput, run_copy
from tests.stages.fakes import FakeLlm

PROFILE = {
    "track": "corporate",
    "signature_name": "Asha Verma",
    "roles_sought": ["Compensation Analyst"],
    "narrative": "Looks for compensation work.",
    "avoid_companies": [],
    "private_terms": [],
}

ROLES = [{"title": "Compensation Analyst", "match": True, "place": "Pune", "url": ""}]

BAD = (
    "Hooli is a Top Employer for 2026.\n\n"
    "At my current employer I set up and roll out programs and tighten audit controls.\n\n"
    "I'm looking for a Total Rewards Manager role. Is your team hiring for that work?"
)


def _input() -> CopyInput:
    return CopyInput(
        sender=PROFILE,
        first_name="Jane",
        title="Head of HR",
        company_name="Hooli",
        research={
            "summary": "Hooli builds consumer hardware.",
            "open_roles": ROLES,
        },
        kind=WorkspaceKind.JOB_SEEKER,
    )


def test_a_note_with_every_new_fault_is_tried_again_and_stays_flagged() -> None:
    llm = FakeLlm()
    llm.replies["seeker_actor"] = {"subject": "One two three four five six seven", "body": BAD}
    out = run_copy(llm, _input())
    rules = {i.rule for i in out.report.issues}
    assert "role_match" in rules  # the writer never fixed this
    assert len(out.subject.split()) <= 6  # code trimmed the subject
    assert out.attempts > 3  # kept trying past the usual rewrites
    # the last try cut the award opener and the "current employer" sentence
    assert "Top Employer" not in out.body and "current employer" not in out.body
    # the subject is mended in code, so only advisory checks (length, role_match) are left


def test_a_clean_note_with_the_postings_title_passes_the_new_checks() -> None:
    good = (
        "Hooli lists an open Compensation Analyst role in Pune.\n\n"
        "I ran the yearly pay review for 300 people, from market data to the final letters.\n\n"
        "I'm looking for the Compensation Analyst role. Is your team hiring for that work?"
    )
    llm = FakeLlm()
    llm.replies["seeker_actor"] = {"subject": "Compensation analyst, Pune", "body": good}
    out = run_copy(llm, _input())
    rules = {i.rule for i in out.report.issues}
    assert rules.isdisjoint({"weak_opener", "stock_phrase", "role_match", "current_employer"})


def test_saved_entries_that_look_like_job_titles_are_dropped_on_read_and_save() -> None:
    saved = [
        {"term": "Stock administration", "safe_phrase": "stock work", "quote": ""},
        {"term": "Senior Customer Support Officer", "safe_phrase": "support work", "quote": ""},
        {"term": "Project Atlas", "safe_phrase": "an internal project", "quote": ""},
    ]
    profile = {**PROFILE, "private_terms": saved}
    assert terms_of(profile) == [PrivateTerm("Project Atlas", "an internal project", "")]
    assert [r["term"] for r in shown_profile(profile)["private_terms"]] == ["Project Atlas"]
    assert [r["term"] for r in private_terms(saved)] == ["Project Atlas"]
