"""The small proof-page fixes and the job seeker's words in code that has no database (phase 6j,
S4): singular counts, the one word of verification that is a claim, and each text a person reads
in both voices."""

from __future__ import annotations

from typing import Any

import pytest

from outbound.domain.brief import Brief, Criterion, contradictions, gaps
from outbound.domain.copy_lint import LintRules, lint
from outbound.domain.entities import CandidateSource
from outbound.domain.enums import (
    CandidateSourceKind,
    ContactStatus,
    EmailStatus,
    WorkspaceKind,
)
from outbound.domain.policies import PolicyDecision, PolicyOutcome, check_send
from outbound.domain.proof_page import ProofPageError, build_facts, headline_of, plain
from outbound.domain.words import hold_words, say
from tests.seeker_support import filler

SEEKER = WorkspaceKind.JOB_SEEKER
SELLER = WorkspaceKind.SELLER


def github(**facts: object) -> CandidateSource:
    return CandidateSource(
        kind=CandidateSourceKind.GITHUB, url="https://github.com/jo", facts=dict(facts)
    )


# ------------------------------------------------------------------ the proof page


@pytest.mark.parametrize(
    ("years", "said"),
    [(1, "1 year of experience"), ("1", "1 year of experience"), (7, "7 years of experience")],
)
def test_one_year_is_singular(years: object, said: str) -> None:
    facts = {f.key: f.text for f in build_facts({"years": years}, [])}
    assert facts["years"] == said


@pytest.mark.parametrize(
    ("repos", "said"), [(1, "1 public repository"), (2, "2 public repositories")]
)
def test_one_repository_is_singular(repos: int, said: str) -> None:
    facts = {f.key: f.text for f in build_facts({}, [github(public_repos=repos)])}
    assert facts["github_repos"] == said


@pytest.mark.parametrize(
    ("years", "said"),
    [
        (1, "Backend engineer, 1 year of experience"),
        (9, "Backend engineer, 9 years of experience"),
        (None, "Backend engineer"),
    ],
)
def test_the_headline_counts_years_in_the_singular_too(years: object, said: str) -> None:
    assert headline_of({"signature_title": "Backend engineer", "years": years}) == said


@pytest.mark.parametrize(
    "text",
    [
        "Built a formal verification tool for smart contracts",
        "Wrote the verifier that checks every release",
        "I verify each migration before it ships",
    ],
)
def test_work_on_verification_may_be_described(text: str) -> None:
    assert plain(text, 300, "Text 1") == text


@pytest.mark.parametrize(
    "text",
    ["A verified engineer", "Verified by the platform", "Our work is Verified."],
)
def test_a_claim_that_the_person_or_page_is_verified_is_refused(text: str) -> None:
    with pytest.raises(ProofPageError, match="verified"):
        plain(text, 300, "Text 1")


# ------------------------------------------------------------------ the helper


def test_say_picks_by_kind_and_a_missing_kind_is_a_seller() -> None:
    assert say(SEEKER, "lead", "company") == "company"
    assert say(SELLER, "lead", "company") == "lead"
    assert say(None, "lead", "company") == "lead"


def test_two_holds_are_worded_for_a_job_seeker_and_the_rest_are_not() -> None:
    assert hold_words("catch_all_resolving", SELLER) == "catch all resolving"
    assert "catch" not in hold_words("catch_all_resolving", SEEKER)
    assert "accepts every address" in hold_words("catch_all_resolving", SEEKER)
    assert "accepts every address" in hold_words("catch_all_unverified", SEEKER)
    assert hold_words("needs_operator", SEEKER) == hold_words("needs_operator", SELLER)


# ------------------------------------------------------------------ the linter


def issues(kind: WorkspaceKind, words: int, step: int = 0) -> list[str]:
    rules = LintRules.with_length(50, 125, kind)
    body = filler(words)
    return [i.message for i in lint(body=body, subject="a note", step=step, rules=rules).issues]


def test_the_linters_messages_call_the_message_a_note_for_a_job_seeker() -> None:
    [length] = [m for m in issues(SEEKER, 151) if "words" in m and "must be" in m]
    assert length == "The note is 151 words; it must be 50 to 125 words."
    seller = lint(
        body=filler(151), subject="a note", step=0, rules=LintRules.with_length(120, 200, SELLER)
    )
    assert [i.message for i in seller.issues] == []  # in range: nothing to say


def test_the_sellers_messages_are_the_ones_they_were() -> None:
    report = lint(
        body=filler(151), subject="a note", step=0, rules=LintRules.with_length(50, 125, SELLER)
    )
    assert "The email is 151 words; it must be 50 to 125 words." in [
        i.message for i in report.issues
    ]
    many = lint(body=filler(60).replace("?", ". Is it? Why? When?"), subject="a note", step=0)
    assert any(i.message.startswith("The email has ") for i in many.issues)


def test_a_note_with_two_questions_and_a_link_is_told_so_in_notes() -> None:
    rules = LintRules.with_length(5, 125, SEEKER)
    body = "Hello there. Is it you? See https://x.example/a. Or is it me?"
    messages = [i.message for i in lint(body=body, subject="a note", step=0, rules=rules).issues]
    assert any(m.startswith("The note has 2 question marks") for m in messages)
    assert "The first note must not contain a link." in messages


# ------------------------------------------------------------------ the brief


def test_the_gaps_in_a_brief_are_a_job_seekers_own() -> None:
    seller = " ".join(gaps(Brief(), SELLER))
    seeker = " ".join(gaps(Brief(), SEEKER))
    assert gaps(Brief()) == gaps(Brief(), SELLER)  # no kind: a seller's, as before
    assert "customer" in seller and "vendors, competitors" in seller
    assert "who you look for" in seller
    assert not any(w in seeker.lower() for w in ("customer", "vendor", "competitor", "buyer"))
    assert "company you want to work for" in seeker
    assert "companies you would not work for" in seeker


BRIEF = Brief(
    summary="Payment start-ups",
    keywords=("payments",),
    must_haves=(Criterion("builds payment software", 3),),
    disqualifiers=("no engineering team",),
)


def test_a_rule_out_that_says_a_company_lacks_something_is_no_conflict_for_a_job_seeker() -> None:
    assert contradictions(BRIEF, ["VP Engineering"], SEEKER) == ()
    [said] = contradictions(BRIEF, ["VP Engineering"], SELLER)  # the seller's check is unchanged
    assert '"VP Engineering" is a wanted job title' in said
    assert contradictions(BRIEF, ["VP Engineering"]) == (said,)


@pytest.mark.parametrize(
    "rule_out", ["Engineering consultancies", "agencies that do engineering for others"]
)
def test_a_rule_out_that_names_a_kind_of_company_still_conflicts_for_a_job_seeker(
    rule_out: str,
) -> None:
    brief = Brief(summary="x", disqualifiers=(rule_out,))
    assert len(contradictions(brief, ["Head of Engineering"], SEEKER)) == 1


@pytest.mark.parametrize(
    "rule_out",
    [
        "no engineering team",
        "Without an engineering team",
        "lacks engineering staff",
        "has no engineering team",
        "does not have engineering staff",
    ],
)
def test_every_way_of_saying_a_company_lacks_the_function_is_no_conflict(rule_out: str) -> None:
    brief = Brief(summary="x", disqualifiers=(rule_out,))
    assert contradictions(brief, ["VP Engineering"], SEEKER) == ()


# ------------------------------------------------------------------ the send check


def test_the_send_checks_reasons_use_the_do_not_contact_list_for_a_job_seeker() -> None:
    allow = PolicyDecision(PolicyOutcome.ALLOW, ())
    args: dict[str, Any] = {
        "email_status": EmailStatus.VALID,
        "contact_status": ContactStatus.ACTIVE,
        "email_suppressed": True,
        "domain_suppressed": True,
        "policy_decision": allow,
    }
    seller = check_send(**args).reasons
    seeker = check_send(**args, kind=SEEKER).reasons
    assert seller == ("email address is suppressed", "domain is suppressed")
    assert seeker == (
        "address is on your do-not-contact list",
        "company is on your do-not-contact list",
    )
