"""A corporate seeker confirmed before the Don't contact list was filled in: the employer the
text names never reaches a prompt or a note. Synthetic data only."""

from __future__ import annotations

from typing import Any

from outbound.domain.enums import WorkspaceKind
from outbound.domain.profile_lists import (
    employer_issues,
    employer_names,
    for_prompt,
    proposed_employers,
    without_employer_sentences,
)
from outbound.providers.ports import LlmResult
from outbound.stages.copy.graph import CopyInput, run_copy
from tests.stages.fakes import FakeLlm

OLD: dict[str, Any] = {
    "track": "corporate",
    "signature_name": "Asha Verma",
    "narrative": "I run global equity programs at Acme Industries. Before that I led payroll.",
    "roles_sought": ["Total Rewards manager"],
    "avoid_companies": [],
    "private_terms": [],
}


class Recording(FakeLlm):
    def __init__(self) -> None:
        super().__init__()
        self.seen: list[str] = []

    def complete(self, system: str, user: str, **kwargs: Any) -> LlmResult:
        self.seen.append(f"{system}\n{user}")
        return super().complete(system, user, **kwargs)


def test_an_empty_list_still_hides_the_employer_the_text_names() -> None:
    shown = for_prompt(OLD)
    assert "Acme" not in str(shown)
    assert "my current employer" in shown["narrative"]
    assert employer_names(OLD) == ["Acme Industries"]


def test_the_resume_text_names_employers_too() -> None:
    resume = "Asha Verma\nTotal Rewards Manager | Acme Industries | 2019 - present"
    profile = {**OLD, "narrative": "Rewards professional."}
    assert "Acme Industries" in employer_names(profile, [resume])
    assert "Acme" not in str(for_prompt(profile, [resume]))


def test_an_engineer_profile_is_untouched() -> None:
    profile = {**OLD, "track": "engineering"}
    assert for_prompt(profile)["narrative"] == OLD["narrative"]
    assert employer_names(profile) == []


def test_proposals_only_when_the_saved_list_is_empty() -> None:
    assert proposed_employers(OLD)[0]["name"] == "Acme Industries"
    assert proposed_employers(OLD)[0]["avoid"] is False
    saved = {**OLD, "avoid_companies": [{"name": "Other", "domain": "o.example"}]}
    assert proposed_employers(saved) == []


def test_sentences_naming_an_employer_are_cut() -> None:
    text = "I like your centre. I run equity at Acme Industries. Is your team hiring?"
    assert employer_issues(text, ["Acme Industries"]) == ["Acme Industries"]
    assert without_employer_sentences(text, ["Acme Industries"]) == (
        "I like your centre. Is your team hiring?"
    )
    assert without_employer_sentences("Is Acme Industries hiring?", ["Acme Industries"]) is None


def test_no_prompt_has_the_employer_and_a_note_naming_it_is_never_ready() -> None:
    llm = Recording()
    llm.replies["seeker_actor"] = {
        "subject": "Total rewards",
        "body": "Your centre grows.\n\nI run global equity programs at Acme Industries.\n\n"
        "I look for a total rewards role. Is your team hiring?",
    }
    out = run_copy(
        llm,
        CopyInput(
            sender=dict(OLD),
            first_name="Jane",
            title="Head of HR",
            company_name="Hooli",
            kind=WorkspaceKind.JOB_SEEKER,
        ),
    )
    assert llm.seen and "Acme" not in llm.seen[0]  # the writer's first prompt
    assert "Acme" not in out.body  # the sentence was cut on the last try
