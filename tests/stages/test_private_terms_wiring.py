"""A person's private terms reach no prompt, no search and no output. Synthetic data only."""

from __future__ import annotations

from typing import Any

from outbound.domain.copy_lint import LintRules
from outbound.domain.enums import WorkspaceKind
from outbound.domain.job_roles import Wish
from outbound.domain.private_terms import for_prompt, scrubbed, terms_of
from outbound.providers.ports import LlmResult
from outbound.stages.copy.graph import CopyInput, revise_email, run_copy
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
        self.seen.append(user)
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
