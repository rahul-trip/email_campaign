"""A job seeker's rule-out needs evidence that SUPPORTS it.

A real run ruled a company out ("consultancy that sells developers' hours", score 0) on the
words "We do not sell hours and we do not staff...": the opposite. A seller's rule-outs are
unchanged. The companies here are invented.
"""

from __future__ import annotations

from outbound.domain.brief import Brief
from outbound.domain.enums import WorkspaceKind
from outbound.domain.qualification import Verdict, denies, qualify
from outbound.prompts.seeker import SEEKER_QUALIFY_SYSTEM_PROMPT, SEEKER_SITE_SYSTEM_PROMPT
from outbound.stages.research.graph import (
    ResearchInput,
    SiteFacts,
    _RuledOut,
    after_site,
    site_rulings,
)

RULE = "consultancy that sells developers' hours"
DENIAL = "We do not sell hours and we do not staff other companies' projects."
BRIEF = Brief(disqualifiers=(RULE, "no engineering team"))


def test_a_denying_sentence_is_not_support_for_a_rule_that_is_not_a_negative() -> None:
    assert denies(RULE, DENIAL)
    assert denies(RULE, "We are not a staffing firm.")
    assert denies(RULE, "Acme never rents out engineers.")
    assert denies(RULE, "It is no longer a consultancy.")
    assert denies(RULE, "We don't sell hours.")


def test_a_sentence_that_says_it_supports_the_rule() -> None:
    assert not denies(RULE, "We sell developers' hours to banks and insurers.")
    assert not denies(RULE, "")


def test_a_rule_that_is_itself_a_negative_is_supported_by_a_negated_sentence() -> None:
    assert not denies("no engineering team", "We do not have any engineers.")
    assert not denies("does not hire remotely", "We never hire remotely.")


def test_the_fit_step_leaves_such_a_rule_unknown_for_a_seeker() -> None:
    answers = {"D1": {"verdict": "met", "evidence": DENIAL}}
    result = qualify(BRIEF, answers, WorkspaceKind.JOB_SEEKER)
    assert not result.ruled_out and result.score > 0
    disqualifier = next(i for i in result.items if i.check.id == "D1")
    assert disqualifier.verdict is Verdict.UNKNOWN


def test_a_supported_rule_still_rules_the_company_out_for_a_seeker() -> None:
    answers = {"D1": {"verdict": "met", "evidence": "We sell developers' hours to banks."}}
    result = qualify(BRIEF, answers, WorkspaceKind.JOB_SEEKER)
    assert result.ruled_out and result.score == 0


def test_a_negative_rule_is_still_met_by_a_negated_sentence_for_a_seeker() -> None:
    answers = {"D2": {"verdict": "met", "evidence": "We do not have any engineers."}}
    assert qualify(BRIEF, answers, WorkspaceKind.JOB_SEEKER).ruled_out


def test_a_sellers_rule_out_is_unchanged() -> None:
    answers = {"D1": {"verdict": "met", "evidence": DENIAL}}
    result = qualify(BRIEF, answers)  # the default kind is a seller's
    assert result.ruled_out and result.score == 0


def inp(kind: WorkspaceKind) -> ResearchInput:
    return ResearchInput("acme.example", "Acme", brief=BRIEF, kind=kind)


def test_the_site_read_does_not_stop_a_seekers_lead_on_a_denial() -> None:
    site = SiteFacts(ruled_out=[_RuledOut(id="D1", evidence=DENIAL)])
    assert site_rulings(inp(WorkspaceKind.JOB_SEEKER), site) == {}
    assert (
        "fit" not in after_site(inp(WorkspaceKind.JOB_SEEKER), site)
        or len(after_site(inp(WorkspaceKind.JOB_SEEKER), site)) > 1
    )  # the planned workers run: the lead is researched on


def test_the_site_read_still_stops_a_lead_on_supporting_evidence() -> None:
    site = SiteFacts(ruled_out=[_RuledOut(id="D1", evidence="We sell developers' hours.")])
    assert set(site_rulings(inp(WorkspaceKind.JOB_SEEKER), site)) == {"D1"}
    assert after_site(inp(WorkspaceKind.JOB_SEEKER), site) == ["fit"]


def test_a_sellers_site_read_is_unchanged() -> None:
    site = SiteFacts(ruled_out=[_RuledOut(id="D1", evidence=DENIAL)])
    assert set(site_rulings(inp(WorkspaceKind.SELLER), site)) == {"D1"}


def test_both_prompts_say_a_denial_is_not_evidence() -> None:
    for prompt in (SEEKER_QUALIFY_SYSTEM_PROMPT, SEEKER_SITE_SYSTEM_PROMPT):
        text = " ".join(prompt.split())
        assert "SUPPORT" in text and "we do not hire out developers" in text
