"""Corporate job seeker fixes: level words, employers in the résumé's layout, drafts written before
a privacy change, and the roles chosen in onboarding. Synthetic data only."""

from __future__ import annotations

from typing import Any

from outbound.domain.enums import Track, WorkspaceKind
from outbound.domain.profile_lists import (
    derived_employers,
    level_words_in,
    without_levels,
)
from outbound.domain.resume_glance import employers_in
from outbound.providers.ports import LlmResult
from outbound.stages.copy.graph import CopyInput, run_copy
from tests.stages.fakes import FakeLlm

# The layout of a real résumé: the employer opens a line and prose follows it, the dated line
# holds the title, and its bracket wraps onto the next line.
WRAPPED = """Jo Example
Acme Industries Inc. Leads global programs for a large team across many regions.
Total Rewards Manager - Global Equity (Equity Plans Apr 2021 - Present
Run the annual cycle.
Globex Corp. Ran the shared service for payroll and benefits.
Analyst, Compensation (Pay Jun 2015 - Oct 2019
"""


def test_an_employer_opening_a_line_before_the_dated_title_is_read_and_is_current() -> None:
    got = employers_in(WRAPPED, 2026)
    assert got[0] == ("Acme Industries", True)
    assert ("Globex", False) in got


def test_to_date_and_till_date_mean_current() -> None:
    for end in ("to date", "till date", "to Present", "- ongoing"):
        text = f"Acme Industries\nTotal Rewards Manager  Jan 2020 {end}"
        assert employers_in(text, 2026) == [("Acme Industries", True)], end


def test_a_former_employer_is_not_made_current_when_none_is_current() -> None:
    from outbound.services.setup_draft import _avoid_proposals

    got = _avoid_proposals([], "Globex Ltd\nAnalyst, Compensation  2016 - 2021\n")
    assert {r["relation"] for r in got} == {"former"}


def test_currently_at_in_the_about_text_names_the_current_employer() -> None:
    profile = {
        "track": "corporate",
        "narrative": "Currently manages global equity programs at Acme Industries Inc. for staff.",
    }
    assert ("Acme Industries", True) in derived_employers(profile)


def test_level_words_are_found_and_cut() -> None:
    text = "Looks for mid-level work in Operations or a senior role in Training."
    assert level_words_in(text) == ["mid-level", "senior"]
    assert without_levels(text) == "Looks for work in Operations or a role in Training."


class Recording(FakeLlm):
    def __init__(self) -> None:
        super().__init__()
        self.seen: list[str] = []

    def complete(self, system: str, user: str, **kwargs: Any) -> LlmResult:
        self.seen.append(f"{system}\n{user}")
        return super().complete(system, user, **kwargs)


def test_the_writer_never_sees_a_level_and_a_note_naming_one_is_flagged() -> None:
    llm = Recording()
    llm.replies["seeker_actor"] = {
        "subject": "Total rewards",
        "body": "Your centre grows.\n\nI look for mid-level total rewards work."
        " Is your team hiring?",
    }
    sender = {
        "track": "corporate",
        "signature_name": "Asha Verma",
        "narrative": "Looks for mid-level work in Operations Management.",
        "mission": "",
        "roles_sought": ["Total Rewards manager"],
        "avoid_companies": [],
        "private_terms": [],
    }
    out = run_copy(
        llm,
        CopyInput(
            sender=sender,
            first_name="Jane",
            title="Head of HR",
            company_name="Hooli",
            kind=WorkspaceKind.JOB_SEEKER,
        ),
    )
    seen = "\n".join(llm.seen)
    assert "Looks for mid-level" not in seen and "Operations Management" not in seen
    assert Track.CORPORATE.value == "corporate"
    assert any(i.rule == "level_named" for i in out.report.issues)


def test_a_draft_written_before_a_privacy_change_is_flagged_not_ready() -> None:
    from outbound.db.types import utcnow
    from outbound.domain.entities import Message
    from outbound.domain.enums import MessageState
    from outbound.services.review import _privacy_checked

    message = Message(
        id="m1",
        workspace_id="w",
        company_id="c",
        contact_id="p",
        contact_email_id="e",
        step=0,
        subject="Rewards",
        generated_body="I run equity at Acme Industries.",
        state=MessageState.GENERATED,
        row_version=1,
        created_at=utcnow(),
    )
    profile = {"track": "corporate", "avoid_companies": [{"name": "Acme Industries"}]}
    checked = _privacy_checked(message, profile)
    assert (checked.lint_report or {}).get("flagged") is True
    assert _privacy_checked(message, {"track": "engineering"}) is message


def test_titles_are_not_employers_and_one_employer_is_one_row() -> None:
    from outbound.domain.enums import Track
    from outbound.domain.resume_glance import employer_name
    from outbound.services.setup_draft import _avoid_proposals

    assert employer_name("Stock administration", Track.CORPORATE) == ""
    assert employer_name("Senior Customer Support Officer", Track.CORPORATE) == ""
    got = _avoid_proposals(
        [{"name": "Globex Ltd", "current": True}, {"name": "globex", "current": False}],
        "Globex Ltd  2016 - 2021\nGlobex\n",
    )
    assert sum(1 for r in got if r["name"].lower().startswith("globex")) == 1
