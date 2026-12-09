"""Live fixes 16: the corporate lints read stored notes at review time, notes written under older
writing rules are flagged, and the private list reads titles after NFKC. Invented data only."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from outbound.db.types import utcnow
from outbound.domain.entities import Message
from outbound.domain.enums import MessageState, WorkspaceKind
from outbound.domain.private_terms import PrivateTerm
from outbound.domain.profile_lists import without_title_terms
from outbound.domain.resume_glance import looks_like_title
from outbound.services.review import BLOCKING_RULES, _checked
from outbound.stages.copy.stage import WRITER_FINGERPRINT_VERSION

PROFILE = {"track": "corporate", "signature_name": "Asha Verma", "avoid_companies": []}
PAGE = (
    "Hi Sam,\n\nYou are hiring a Total Rewards Manager.\n\nI run pay reviews. Is it open?\n\nAsha"
)


def ws(
    kind: WorkspaceKind = WorkspaceKind.JOB_SEEKER, profile: dict[str, Any] | None = None
) -> Any:
    return SimpleNamespace(kind=kind, sender_profile=profile or PROFILE)


def note(body: str, version: str | None = WRITER_FINGERPRINT_VERSION) -> Message:
    return Message(
        id="m", workspace_id="w", company_id="c", contact_id="p", contact_email_id="e",
        step=0, subject="Rewards", generated_body=body, state=MessageState.GENERATED,
        row_version=1, created_at=utcnow(),
        snippets={"writer_version": version} if version else {},
    )  # fmt: skip


def rules(m: Message) -> list[str]:
    return [i["rule"] for i in (m.lint_report or {}).get("issues", [])]


def test_stock_triad_current_employer_award_opener_and_old_version() -> None:
    triad = "Hi Sam,\n\nI set up and roll out programs, tighten audit controls, and more.\n\nBye."
    assert "stock_phrase" in rules(_checked(note(triad), ws()))
    mine = "Hi Sam,\n\nAt my current employer I ran pay reviews.\n\nIs it open?"
    got = _checked(note(mine), ws())
    assert "current_employer" in rules(got) and (got.lint_report or {})["flagged"]
    assert "current_employer" in BLOCKING_RULES
    award = "Hi Sam,\n\nYour Top Employer award is great.\n\nIs it open?"
    assert "weak_opener" in rules(_checked(note(award), ws()))
    old = _checked(note(PAGE, None), ws())
    assert "writer_old" in rules(old)
    assert "Written under older writing rules" in (old.lint_report or {})["issues"][-1]["message"]


def test_wrong_role_against_the_posting_and_a_clean_new_note() -> None:
    research = {
        "open_roles": [
            {"title": "Compensation Analyst", "place": "Pune", "url": "u", "match": True}
        ]
    }
    wrong = _checked(note(PAGE), ws(), research)
    assert "role_match" in rules(wrong)
    clean = note(PAGE)
    assert _checked(clean, ws()) is clean


def test_sellers_and_engineers_are_untouched() -> None:
    seller = note("Hi Sam,\n\nAt my current employer I did it.\n\nOk?", None)
    assert _checked(seller, ws(WorkspaceKind.SELLER)) is seller
    assert _checked(seller, ws(profile={"track": "engineering"})) is seller


def test_ligature_and_function_phrases_are_titles() -> None:
    assert looks_like_title("Senior Customer Support Oﬃcer")
    assert looks_like_title("Stock administration")
    assert looks_like_title("Treasury Coordinator")
    assert not looks_like_title("Hooli Systems")
    terms = [PrivateTerm("Hooli Systems", "a firm"), PrivateTerm("Stock Admin Support", "x")]
    assert [t.term for t in without_title_terms(terms)] == ["Hooli Systems"]
