"""Live fixes 12: notes written before a profile change are flagged, a corporate note that keeps
failing the grade or opening check stays flagged, and the unsupported "sells" sentence goes on the
last try. Synthetic data only."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from outbound.db.types import utcnow
from outbound.domain.entities import Message
from outbound.domain.enums import MessageState, WorkspaceKind
from outbound.domain.profile_lists import PROFILE_STAMP, profile_stamp
from outbound.services.review import _stale_checked
from outbound.stages.copy.graph import CopyInput, Draft, run_copy, without_company_claims
from tests.stages.fakes import FakeLlm

PROFILE = {
    "track": "corporate",
    "signature_name": "Asha Verma",
    "roles_sought": ["Total Rewards Manager"],
    "narrative": "Looks for Total Rewards work.",
    "avoid_companies": [],
    "private_terms": [],
}


def message(snippets: dict[str, str] | None, at: datetime) -> Message:
    return Message(
        id="m1",
        workspace_id="w",
        company_id="c",
        contact_id="p",
        contact_email_id="e",
        step=0,
        subject="Rewards",
        generated_body="I run equity programs.",
        state=MessageState.GENERATED,
        row_version=1,
        created_at=at,
        snippets=snippets,
    )


def test_a_note_written_from_an_older_profile_is_flagged() -> None:
    old = {**PROFILE, "roles_sought": ["Operations Manager"]}
    stale = message({PROFILE_STAMP: profile_stamp(old)}, utcnow())
    got = _stale_checked(stale, PROFILE, True)
    assert (got.lint_report or {}).get("flagged") is True
    assert got.lint_report["issues"][0]["rule"] == "profile_changed"  # type: ignore[index]
    fresh = message({PROFILE_STAMP: profile_stamp(PROFILE)}, utcnow())
    assert _stale_checked(fresh, PROFILE, True) is fresh


def test_an_old_note_with_no_stamp_is_flagged_when_the_profile_was_confirmed_later() -> None:
    written = utcnow() - timedelta(days=1)
    profile = {**PROFILE, "reviewed_at": datetime.now(UTC).isoformat()}
    assert (_stale_checked(message({}, written), profile, True).lint_report or {})["flagged"]
    assert (
        _stale_checked(message({}, utcnow() + timedelta(days=1)), profile, True).lint_report is None
    )


def test_sellers_and_engineers_are_never_flagged_stale() -> None:
    seller = message({}, utcnow() - timedelta(days=1))
    profile = {"signature_name": "Jo", "reviewed_at": datetime.now(UTC).isoformat()}
    assert _stale_checked(seller, profile, False) is seller
    assert _stale_checked(seller, {**profile, "track": "engineering"}, True) is seller


HARD = (
    "Hooli has 5,000 employees and sells cloud storage, search and phones.\n\n"
    "I ran the annual equity cycle for 300 people, and I did it with a very comprehensive "
    "organizational methodology across multiple jurisdictions simultaneously.\n\n"
    "I'm looking for a Total Rewards Manager role. Is your team hiring for that work?"
)


def _input() -> CopyInput:
    return CopyInput(
        sender=PROFILE,
        first_name="Jane",
        title="Head of HR",
        company_name="Hooli",
        research={"summary": "Hooli builds consumer hardware."},
        kind=WorkspaceKind.JOB_SEEKER,
    )


def test_a_corporate_note_that_keeps_failing_a_check_is_tried_again_then_flagged() -> None:
    llm = FakeLlm()
    llm.replies["seeker_actor"] = {"subject": "Total rewards", "body": HARD}
    out = run_copy(llm, _input())
    rules = {i.rule for i in out.report.issues}
    assert out.attempts > 3  # kept trying past the usual rewrites
    assert "check_unmet" in rules and out.report.flagged


def test_the_unsupported_sells_sentence_and_weak_opener_are_cut() -> None:
    draft = Draft(subject="x", body=HARD)
    cut = without_company_claims(draft, _input())
    assert cut is not None and "sells cloud storage" not in cut
    assert cut.startswith("I ran the annual equity cycle")
