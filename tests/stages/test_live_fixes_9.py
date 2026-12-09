"""Corporate seeker notes: roles outrank a stale About text, unsupported claims about what a
company sells, weak openings, the reading-grade rewrite. Synthetic data only."""

from __future__ import annotations

from typing import Any

from outbound.domain.enums import WorkspaceKind
from outbound.domain.role_focus import without_conflicting_functions
from outbound.stages.copy.graph import CopyInput, Draft, company_claim_issues, run_copy
from tests.stages.fakes import FakeLlm

SENDER = {
    "track": "corporate",
    "signature_name": "Asha Verma",
    "roles_sought": ["Total Rewards manager"],
}


def _inp(research: dict[str, Any], company: str = "Hooli Waste") -> CopyInput:
    return CopyInput(
        sender=SENDER,
        first_name="Jane",
        title="Head of HR",
        company_name=company,
        research=research,
        kind=WorkspaceKind.JOB_SEEKER,
    )


def test_a_stale_about_sentence_naming_another_function_is_dropped() -> None:
    about = "Works in operations management. Runs equity plans for 4,000 staff."
    got = without_conflicting_functions(about, ["Total Rewards manager"])
    assert got == "Runs equity plans for 4,000 staff."
    assert without_conflicting_functions(about, ["Operations management lead"]) == about
    assert without_conflicting_functions(about, []) == about


def test_a_claim_about_what_the_company_sells_needs_research() -> None:
    research = {"summary": "Collects and recycles commercial waste.", "hooks": ["HIPAA training"]}
    said = Draft(
        subject="Rewards",
        body="Hooli Waste sells HIPAA and OSHA compliance programs to hospitals and clinics.\n\n"
        "I run equity plans. Is your team hiring?",
    )
    assert any(i.rule == "grounded" for i in company_claim_issues(said, _inp(research)))
    backed = Draft(
        subject="Rewards",
        body="Hooli Waste collects and recycles commercial waste.\n\nI run equity plans.",
    )
    assert not any(i.rule == "grounded" for i in company_claim_issues(backed, _inp(research)))


def test_an_opening_that_gives_size_or_lists_products_is_weak() -> None:
    research = {"summary": "Makes pumps, valves and seals."}
    size = Draft(subject="s", body="Hooli Waste has 4,000 employees across Europe.\n\nI run plans.")
    listed = Draft(subject="s", body="Hooli Waste makes pumps, valves and seals.\n\nI run plans.")
    specific = Draft(subject="s", body="Hooli Waste runs its Pune centre for 14 countries.")
    assert any(i.rule == "weak_opener" for i in company_claim_issues(size, _inp(research)))
    assert any(i.rule == "weak_opener" for i in company_claim_issues(listed, _inp(research)))
    assert not any(i.rule == "weak_opener" for i in company_claim_issues(specific, _inp(research)))


def test_a_reading_grade_over_the_limit_is_never_only_style() -> None:
    from outbound.domain.copy_lint import LintIssue, LintReport
    from outbound.stages.copy.graph import _too_hard

    assert _too_hard(LintReport((LintIssue("reading_level", "x"),)))
    assert not _too_hard(LintReport((LintIssue("jargon", "x"),)))
    hard = "Hooli Waste coordinates multinational environmental infrastructure modernisation."
    llm = FakeLlm()
    llm.replies["seeker_actor"] = {"subject": "Total rewards", "body": hard}
    out = run_copy(llm, _inp({"summary": "Collects waste."}))
    assert any(i.rule == "reading_level" for i in out.report.issues)
