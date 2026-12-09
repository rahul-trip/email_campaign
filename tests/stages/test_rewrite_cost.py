"""LLM calls per corporate note: what one write costs in each case (synthetic data, a counting
fake model)."""

from __future__ import annotations

from collections import Counter
from typing import Any

from outbound.domain.enums import WorkspaceKind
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
GOOD = (
    "Hooli lists an open Compensation Analyst role in Pune.\n\n"
    "I ran the yearly pay review for a large team, from market data to the final offer letters. "
    "I kept every step documented so the next person could pick it up quickly.\n\n"
    "I'm looking for the Compensation Analyst role. Is your team hiring for that work?"
)
LONG = "One is here. Two is here. Three is here. Four is here."


def _input(**more: Any) -> CopyInput:
    return CopyInput(
        sender=PROFILE,
        first_name="Jane",
        title="Head of HR",
        company_name="Hooli",
        research={"summary": "Hooli builds consumer hardware.", "open_roles": ROLES},
        kind=WorkspaceKind.JOB_SEEKER,
        **more,
    )


def _run(body: str, subject: str = "Compensation analyst, Pune", **more: Any):  # type: ignore[no-untyped-def]
    llm = FakeLlm()
    llm.replies["seeker_actor"] = {"subject": subject, "body": body}
    out = run_copy(llm, _input(**more))
    return out, Counter(llm.calls)


def test_clean_first_try() -> None:
    _, count = _run(GOOD)
    assert count["seeker_actor"] == 1 and count["seeker_critic"] == 1


def test_award_opener_is_cut_in_code_not_rewritten() -> None:
    out, count = _run("Hooli is a Top Employer for 2026.\n\n" + GOOD)
    assert count["seeker_actor"] == 1 and count["seeker_critic"] == 1
    assert "Top Employer" not in out.body and not out.report.flagged


def test_long_subject_is_trimmed_in_code() -> None:
    out, count = _run(GOOD, subject="Compensation analyst role in Pune for Hooli team")
    assert count["seeker_actor"] == 1 and count["seeker_critic"] == 1
    assert out.subject == "Compensation analyst role"


def test_current_employer_and_stock_phrases_are_cut_in_code() -> None:
    body = GOOD.replace(
        "I ran",
        "At my current employer I set up and roll out programs and tighten audit controls. I ran",
    )
    out, count = _run(body)
    assert count["seeker_actor"] == 1 and count["seeker_critic"] == 1
    assert "current employer" not in out.body and "audit controls" not in out.body


def test_a_fault_code_cannot_fix_fails_every_try_and_the_model_is_never_asked() -> None:
    out, count = _run(GOOD.replace("I ran", LONG + " I ran"))
    assert count["seeker_actor"] == 5 and count["seeker_critic"] == 0
    assert "check_unmet" in {i.rule for i in out.report.issues}


def test_one_critic_call_judges_up_to_five_notes() -> None:
    from outbound.stages.copy.graph import Draft, verdicts_for

    ok = {"grounded": True, "human": True, "problem": "", "wants_role": True}
    llm = FakeLlm()
    llm.replies["seeker_critic"] = {"verdicts": [ok] * 5}
    drafts = [Draft(subject="Hello there", body=GOOD, based_on="", fact_id="") for _ in range(5)]
    verdicts = verdicts_for(llm, drafts, _input())
    assert len(verdicts) == 5 and llm.calls.count("seeker_critic") == 1


def test_the_critic_may_be_another_model_than_the_writer() -> None:
    writer, critic = FakeLlm(), FakeLlm()
    writer.replies["seeker_actor"] = {"subject": "Compensation analyst, Pune", "body": GOOD}
    run_copy(writer, _input(), critic)
    assert "seeker_critic" not in writer.calls and critic.calls == ["seeker_critic"]


def test_capped_writes_stop_early_and_stay_flagged() -> None:
    out, count = _run(GOOD.replace("I ran", LONG + " I ran"), max_writes=2)
    assert count["seeker_actor"] == 2 and count["seeker_critic"] <= 1
    assert "check_unmet" in {i.rule for i in out.report.issues}


def test_a_cut_that_would_shrink_the_note_below_the_minimum_is_not_kept() -> None:
    from outbound.services.review import BLOCKING_RULES

    short = (
        "Hooli is a Top Employer for 2026.\n\n"
        "I am looking for the Compensation Analyst role. Is your team hiring for that work?"
    )
    out, _ = _run(short)
    rules = {i.rule for i in out.report.issues}
    assert "Top Employer" in out.body  # the cut was thrown away
    assert out.report.flagged and "check_unmet" in rules and "too_short" in rules
    assert "too_short" in BLOCKING_RULES
