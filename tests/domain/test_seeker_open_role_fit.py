"""A job seeker's open role in their own line of work keeps a company from being screened out.
All companies and titles are invented."""

from __future__ import annotations

from outbound.domain.brief import Brief, Criterion
from outbound.domain.enums import WorkspaceKind
from outbound.domain.qualification import OPEN_ROLE_FLOOR, OpenRole, qualify

SEEKER = WorkspaceKind.JOB_SEEKER
BRIEF = Brief(
    must_haves=(Criterion("has an office in Springfield", 1), Criterion("employs many people", 1)),
    disqualifiers=("a staffing agency",),
)


def test_unknown_must_haves_no_longer_screen_out_a_company_with_a_role_in_the_line() -> None:
    without = qualify(BRIEF, {}, SEEKER)
    role = OpenRole(3, "Senior Manager, Total Rewards", "https://x.example/jobs/1")
    with_role = qualify(BRIEF, {}, SEEKER, role)
    assert without.score < OPEN_ROLE_FLOOR <= with_role.score
    shown = [i for i in with_role.items if i.check.id == "R1"]
    assert shown and shown[0].evidence == role.title and shown[0].check.kind == "signal"


def test_a_related_role_adds_a_signal_but_no_floor() -> None:
    role = OpenRole(2, "People Operations Analyst")
    assert qualify(BRIEF, {}, SEEKER, role).score == qualify(BRIEF, {}, SEEKER).score + 10


def test_a_met_rule_out_still_gives_zero_and_sellers_are_untouched() -> None:
    met = {"D1": {"verdict": "met", "evidence": "It is a staffing agency."}}
    role = OpenRole(3, "Total Rewards Manager")
    assert qualify(BRIEF, met, SEEKER, role).score == 0
    assert qualify(BRIEF, {}, WorkspaceKind.SELLER, role) == qualify(BRIEF, {})
