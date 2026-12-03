"""Two fixes that apply to sellers and job seekers alike: a name a page shows twice or with a
title after a bar is one person, and a rule-out about what a company lacks is no conflict with a
wanted job title."""

from __future__ import annotations

import pytest

from outbound.domain.brief import Brief, Criterion, contradictions
from outbound.domain.enums import WorkspaceKind
from outbound.domain.names import read_profile_title, split_listed_name

KINDS = [WorkspaceKind.SELLER, WorkspaceKind.JOB_SEEKER, None]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Jane Doe Jane Doe", ("Jane Doe", "")),
        ("Jane Doe Jane Doe | Deputy CTO", ("Jane Doe", "Deputy CTO")),
        ("Jane Doe | Deputy CTO", ("Jane Doe", "Deputy CTO")),
        ("Jane Doe", ("Jane Doe", "")),
        ("Anne-Marie Smith-Jones", ("Anne-Marie Smith-Jones", "")),
        ("Maria del Carmen Lopez", ("Maria del Carmen Lopez", "")),
        ("Jo Jo", ("Jo Jo", "")),
    ],
)
def test_listed_names(raw: str, expected: tuple[str, str]) -> None:
    assert split_listed_name(raw) == expected


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("Jane Doe - CTO - Acme Energy | LinkedIn", ("Jane Doe", "CTO", "Acme Energy")),
        ("Jane Doe - CTO at Acme | LinkedIn", ("Jane Doe", "CTO", "Acme")),
        ("Jane Doe Jane Doe | Deputy CTO | LinkedIn", ("Jane Doe", "Deputy CTO", "")),
        ("Jane Doe Jane Doe - Deputy CTO - Acme | LinkedIn", ("Jane Doe", "Deputy CTO", "Acme")),
        (
            "Maria del Carmen Lopez - CEO - Acme | LinkedIn",
            ("Maria del Carmen Lopez", "CEO", "Acme"),
        ),
        ("Anne-Marie Smith-Jones - CFO at Acme", ("Anne-Marie Smith-Jones", "CFO", "Acme")),
        (
            "Jane Doe - The Grid Needs More Innovators",
            ("Jane Doe", "The Grid Needs More Innovators", ""),
        ),
    ],
)
def test_linkedin_titles(title: str, expected: tuple[str, str, str]) -> None:
    assert read_profile_title(title) == expected


LACKING = Brief(
    summary="Payment start-ups",
    must_haves=(Criterion("builds payment software", 3),),
    disqualifiers=("no engineering team",),
)
NAMED = Brief(summary="x", disqualifiers=("Engineering consultancies",))


@pytest.mark.parametrize("kind", KINDS)
def test_a_lacking_rule_out_does_not_warn(kind: WorkspaceKind | None) -> None:
    assert contradictions(LACKING, ["VP Engineering"], kind) == ()


@pytest.mark.parametrize("kind", KINDS)
def test_a_real_contradiction_still_warns(kind: WorkspaceKind | None) -> None:
    assert len(contradictions(NAMED, ["Head of Engineering"], kind)) == 1
