"""A person's private terms reach no prompt, no search and no output. Synthetic data only."""

from __future__ import annotations

from typing import Any

from outbound.domain.copy_lint import LintRules
from outbound.domain.entities import Campaign, CandidateSource
from outbound.domain.enums import CandidateSourceKind, WorkspaceKind
from outbound.domain.job_roles import Wish
from outbound.domain.private_terms import scrubbed
from outbound.domain.profile_lists import for_prompt, terms_of
from outbound.providers.ports import LlmResult
from outbound.services.brief import draft_brief
from outbound.stages.copy.graph import CopyInput, ProofSeed, revise_email, run_copy
from outbound.stages.linkedin import LinkedInLead, write_linkedin_many
from tests.stages.fakes import FakeLlm

PROFILE: dict[str, Any] = {
    "track": "corporate",
    "signature_name": "Asha Verma",
    "narrative": "I ran Zephyrdesk for payroll queries.",
    "roles_sought": ["Zephyrdesk programme lead"],
    "private_terms": [{"term": "Zephyrdesk", "safe_phrase": "an in-house case tool"}],
    "avoid_companies": [{"name": "Initech", "domain": "initech.example", "avoid": True}],
}


class Recording(FakeLlm):
    """Keeps every prompt it was given."""

    def __init__(self) -> None:
        super().__init__()
        self.seen: list[str] = []

    def complete(self, system: str, user: str, **kwargs: Any) -> LlmResult:
        self.seen.append(f"{system}\n{user}")
        return super().complete(system, user, **kwargs)


def test_the_profile_for_a_prompt_has_neither_list_nor_term() -> None:
    shown = for_prompt(PROFILE)
    assert "private_terms" not in shown and "avoid_companies" not in shown
    assert "Zephyrdesk" not in str(shown) and "initech" not in str(shown).lower()
    assert scrubbed("on zephyrdesk", terms_of(PROFILE)) == "on an in-house case tool"


def test_a_role_search_never_says_a_term() -> None:
    wish = Wish.from_profile(PROFILE, "Zephyrdesk owner | Initech | 2020 - present")
    assert "Zephyrdesk" not in str((wish.roles, wish.about, wish.held))


def test_a_note_and_its_revision_never_see_or_say_a_term() -> None:
    llm = Recording()
    llm.replies["seeker_actor"] = {"subject": "Zephyrdesk", "body": "I ran Zephyrdesk."}
    llm.replies["seeker_revise"] = {"body": "I built Zephyrdesk."}
    sender = dict(PROFILE)
    out = run_copy(
        llm,
        CopyInput(
            sender=sender,
            first_name="Jane",
            title="Head of HR",
            company_name="Hooli",
            notes="Asked about Zephyrdesk",
            kind=WorkspaceKind.JOB_SEEKER,
        ),
    )
    revised = revise_email(
        llm,
        email="I ran Zephyrdesk.",
        instructions="mention Zephyrdesk",
        sender=sender,
        research={},
        subject="x",
        rules=LintRules(),
        kind=WorkspaceKind.JOB_SEEKER,
    )
    assert "Zephyrdesk" not in out.subject + out.body + revised.body
    assert llm.seen and not any("Zephyrdesk" in text for text in llm.seen)


def test_a_linkedin_text_never_sees_or_says_a_term() -> None:
    llm = Recording()
    llm.replies["seeker_linkedin"] = {
        "drafts": [{"n": 1, "note": "Jane, I ran Zephyrdesk.", "message": "Zephyrdesk again."}]
    }
    [draft] = write_linkedin_many(
        llm,
        LinkedInLead(
            sender=dict(PROFILE),
            company_name="Hooli",
            research={},
            notes="Zephyrdesk",
            kind=WorkspaceKind.JOB_SEEKER,
        ),
        [("Jane", "Head of HR")],
    )
    assert draft is not None and "Zephyrdesk" not in draft.note + draft.message
    assert not any("Zephyrdesk" in text for text in llm.seen)


def test_no_prompt_holds_a_listed_term_or_an_avoided_company() -> None:
    """Every writer that is handed the stored profile, with the note's proof page too."""
    stored: dict[str, Any] = {
        **PROFILE,
        "reviewed_at": "2026-01-01",
        "signature_title": "Zephyrdesk owner",
        "case_studies": ["Moved 3,000 people onto Zephyrdesk"],
        "technologies": ["Zephyrdesk"],
        "avoid_companies": [
            {
                "name": "Initech",
                "domain": "initech.example",
                "relation": "current",
                "avoid": True,
                "added_here": True,
            }
        ],
    }
    llm = Recording()
    research = {"summary": "Hooli runs a shared services centre.", "hooks": ["a new centre"]}
    seed = ProofSeed(
        "tok",
        "https://app.example/p/asha/tok",
        (CandidateSource(CandidateSourceKind.RESUME, filename="cv.pdf", text="On Zephyrdesk."),),
    )
    run_copy(
        llm,
        CopyInput(
            sender=stored,
            first_name="Jane",
            title="Head of HR",
            company_name="Hooli",
            research=research,
            kind=WorkspaceKind.JOB_SEEKER,
            proof=seed,
        ),
    )
    revise_email(
        llm,
        email="Hello.",
        instructions="shorter",
        sender=stored,
        research=research,
        subject="x",
        rules=LintRules(),
        kind=WorkspaceKind.JOB_SEEKER,
    )
    write_linkedin_many(
        llm,
        LinkedInLead(stored, "Hooli", research, kind=WorkspaceKind.JOB_SEEKER),
        [("Jane", "Head of HR")],
    )
    draft_brief(
        llm,
        campaign=Campaign(
            id="c",
            workspace_id="w",
            name="Job search",
            target_titles=("CHRO",),
            min_fit_score=60,
            research_questions=(),
            cadence_days=(),
            icp_description="Where Zephyrdesk skills help",
        ),
        profile=stored,
        kind=WorkspaceKind.JOB_SEEKER,
    )
    assert "proof_writer" in llm.calls and "seeker_brief" in llm.calls
    said = "\n".join(llm.seen).lower()
    for hidden in ("zephyrdesk", "initech", "added_here"):
        assert hidden not in said
