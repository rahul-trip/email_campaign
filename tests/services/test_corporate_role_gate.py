"""Role-first discovery for corporate job seekers: a role hit promotes a company only when it
suits place and level; the planner asks the employer lists before the role search.
Invented companies and titles only."""

from __future__ import annotations

from typing import Any

from outbound.domain.brief import Brief
from outbound.domain.discovery import (
    ARTICLES,
    MIN_SHARE,
    ROLE_SEARCH,
    SOURCE_ORDER,
    SourceYield,
    plan_sources,
    role_misfit,
    seeks_seniority,
    share,
)
from outbound.domain.enums import CandidateVerdict, Track, WorkspaceKind
from outbound.services.discovery import Discoverer, Found, _Tally

SEEKER = WorkspaceKind.JOB_SEEKER
BRIEF = Brief.from_json({"regions": ["Delhi NCR", "India"]})


def gate(roles: list[dict[str, Any]], sources: list[str], *, senior: bool = True):  # type: ignore[no-untyped-def]
    d = Discoverer(uow=None, workspace_id="w", intake=None, search=None, llm=None)  # type: ignore[arg-type]
    kept: list[tuple[str, CandidateVerdict, str]] = []
    d._keep = lambda c, r, item, s, verdict, reason, **k: kept.append(  # type: ignore[method-assign]
        (item.name, verdict, reason)
    )
    item = Found(
        key="acme.example", name="Acme", domain="acme.example", sources=sources, roles=roles
    )
    tally = _Tally()
    out = d._role_gate(None, None, BRIEF, [item], senior, tally)  # type: ignore[arg-type]
    return out, kept, tally


def role(title: str, place: str, remote: str = "no") -> dict[str, Any]:
    return {"title": title, "place": place, "remote": remote, "url": f"https://x.example/{title}"}


def test_a_role_abroad_is_rejected_with_a_reason() -> None:
    out, kept, tally = gate([role("HR Manager", "Singapore")], [ROLE_SEARCH])
    assert out == [] and tally.rejected == 1
    assert kept[0][1] is CandidateVerdict.REJECTED and "Singapore" in kept[0][2]


def test_a_specialist_role_is_rejected_for_a_senior_seeker() -> None:
    out, kept, _ = gate([role("Benefits Specialist", "Gurugram")], [ROLE_SEARCH])
    assert out == [] and "below the level" in kept[0][2]


def test_a_manager_role_in_the_region_is_accepted() -> None:
    out, kept, _ = gate([role("Senior Manager, Total Rewards", "Gurugram, India")], [ROLE_SEARCH])
    assert len(out) == 1 and not kept


def test_specialist_is_fine_for_a_seeker_who_is_not_senior() -> None:
    out, _, _ = gate([role("Benefits Specialist", "Noida")], [ROLE_SEARCH], senior=False)
    assert len(out) == 1


def test_a_company_a_list_also_named_stays_without_the_bad_role() -> None:
    out, kept, _ = gate([role("HR Manager", "Singapore")], ["articles", ROLE_SEARCH])
    assert len(out) == 1 and out[0].roles == [] and not kept


def test_seeking_seniority_reads_the_sought_titles() -> None:
    assert seeks_seniority(["Total Rewards Manager"])
    assert not seeks_seniority(["Payroll Analyst"])
    assert role_misfit(role("Analyst", ""), ["India"], remote_ok=False, senior=True)


def test_planner_asks_lists_first_and_role_search_least_for_corporate() -> None:
    brief = Brief.from_json({"regions": ["India"], "company_type": "any"})
    corporate = plan_sources(brief, available=SOURCE_ORDER, kind=SEEKER, track=Track.CORPORATE)
    assert corporate[-1] == ROLE_SEARCH and corporate.index(ARTICLES) < corporate.index(ROLE_SEARCH)
    engineer = plan_sources(brief, available=SOURCE_ORDER, kind=SEEKER)
    assert engineer[0] == ROLE_SEARCH  # unchanged
    seller = plan_sources(brief, available=SOURCE_ORDER)
    assert ROLE_SEARCH not in seller
    yields = {ARTICLES: SourceYield(20, 10), "hiring_boards": SourceYield(20, 2)}
    assert share(ROLE_SEARCH, yields, Track.CORPORATE) == MIN_SHARE
    assert share(ROLE_SEARCH, yields) == 1.0
