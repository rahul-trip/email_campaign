"""A job seeker's rule-out the model says is met is asked about once more before it counts.

A live run answered "met" for every disqualifier with words that did not support any of them.
Only a clear "yes" keeps a rule-out; "no", a failed call or an unreadable answer leaves it unknown.
A seller's research is unchanged (no extra call). Every company here is invented."""

from __future__ import annotations

from typing import Any

import pytest

from outbound.domain.brief import Brief
from outbound.domain.enums import WorkspaceKind
from outbound.providers.errors import BudgetExceeded, ProviderError
from outbound.stages.research import graph as graph_module
from outbound.stages.research.graph import (
    ResearchDeps,
    ResearchInput,
    build_research_graph,
    confirm_rule_outs,
    run_research,
)
from tests.stages.fakes import PAGES, FakeLlm, FakeSearch

SEEKER = WorkspaceKind.JOB_SEEKER
BRIEF = Brief.from_json(
    {
        "summary": "Energy software companies with their own engineers.",
        "must_haves": [{"text": "has its own engineering team", "weight": 3}],
        "disqualifiers": ["staffing or recruitment agency", "outsourcing shop selling hours"],
    }
)
BUILDERS = "We are builders at heart. Our team includes researchers and former founders."
TOOLKIT = "We provide a comprehensive toolkit for working with documents."
SITE_BOTH = {
    "summary": "Acme builds grid software.",
    "ruled_out": [{"id": "D1", "evidence": BUILDERS}, {"id": "D2", "evidence": TOOLKIT}],
}
QUALIFY_BOTH = {
    "criteria": [
        {"id": "M1", "verdict": "met", "evidence": "has engineers", "source": ""},
        {"id": "D1", "verdict": "met", "evidence": BUILDERS, "source": ""},
        {"id": "D2", "verdict": "met", "evidence": TOOLKIT, "source": ""},
    ]
}


def inp(kind: WorkspaceKind = SEEKER, **kw: Any) -> ResearchInput:
    values: dict[str, Any] = {
        "domain": "acme.co.uk",
        "company_name": "Acme Energy",
        "icp": "energy software",
        "brief": BRIEF,
        "kind": kind,
        "target_titles": ("CTO",),
    }
    values.update(kw)
    return ResearchInput(**values)


def answer(**is_: str) -> Any:
    def reply(user: str) -> dict[str, Any]:
        return {"answers": [{"id": i, "is": v} for i, v in is_.items()]}

    return reply


def go(llm: FakeLlm, research: ResearchInput) -> Any:
    graph = build_research_graph(ResearchDeps(FakeSearch(PAGES), llm))
    return run_research(graph, research)


# ------------------------------------------------------------ the check itself


def test_a_confirmed_yes_keeps_the_rule_out_at_the_site_gate() -> None:
    llm = FakeLlm({"seeker_site": SITE_BOTH, "seeker_rule_check": answer(D1="yes", D2="no")})
    out = go(llm, inp())
    assert out.ruled_out_by_site and out.fit_score == 0
    assert out.research["qualification"]["ruled_out"] is True
    assert "staffing" in (out.fit_reason or "")
    assert llm.calls.count("seeker_rule_check") == 1  # all rule-outs in one call
    assert llm.calls == ["seeker_site", "seeker_rule_check"]  # still no other workers


def test_a_denied_no_leaves_the_company_in_and_researched_in_full() -> None:
    llm = FakeLlm({"seeker_site": SITE_BOTH, "seeker_rule_check": answer(D1="no", D2="no")})
    out = go(llm, inp())
    assert not out.ruled_out_by_site
    assert "seeker_qualify" in llm.calls and "seeker_news_signals" in llm.calls
    assert (out.fit_score or 0) > 0


def test_a_mixed_answer_keeps_only_the_confirmed_rule() -> None:
    llm = FakeLlm({"seeker_site": SITE_BOTH, "seeker_rule_check": answer(D1="no", D2="yes")})
    out = go(llm, inp())
    assert out.ruled_out_by_site
    assert "outsourcing" in (out.fit_reason or "") and "staffing" not in (out.fit_reason or "")


def test_the_check_is_told_the_company_the_rule_and_the_quote_inside_the_fence() -> None:
    llm = FakeLlm({"seeker_site": SITE_BOTH, "seeker_rule_check": answer(D1="yes")})
    go(llm, inp())
    told = llm.users["seeker_rule_check"]
    assert "D1. The company is: staffing or recruitment agency" in told
    assert "<untrusted>" in told and BUILDERS in told.split("<untrusted>")[-1]
    assert BUILDERS not in told.split("<untrusted>")[0]


@pytest.mark.parametrize(
    "reply", ["not json at all", {"answers": "nope"}, {"other": 1}, {"answers": []}]
)
def test_an_unreadable_answer_confirms_nothing(reply: Any) -> None:
    llm = FakeLlm({"seeker_site": SITE_BOTH, "seeker_rule_check": reply})
    out = go(llm, inp())
    assert not out.ruled_out_by_site and (out.fit_score or 0) > 0


def test_a_failing_call_confirms_nothing_and_logs_an_event(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[str] = []
    monkeypatch.setattr(graph_module.log, "warning", lambda event, **kw: events.append(event))

    class Failing(FakeLlm):
        def complete(self, system: str, user: str, **kw: Any) -> Any:
            if "double-check rules" in system:
                self.calls.append("seeker_rule_check")
                raise ProviderError("fake", "down")
            return super().complete(system, user, **kw)

    llm = Failing({"seeker_site": SITE_BOTH})
    out = go(llm, inp())
    assert not out.ruled_out_by_site and (out.fit_score or 0) > 0
    assert "rule_outs_unconfirmed" in events


def test_a_budget_error_still_stops_the_lead() -> None:
    class Broke(FakeLlm):
        def complete(self, system: str, user: str, **kw: Any) -> Any:
            if "double-check rules" in system:
                raise BudgetExceeded("fake", "over the cap")
            return super().complete(system, user, **kw)

    with pytest.raises(BudgetExceeded):
        go(Broke({"seeker_site": SITE_BOTH}), inp())


def test_nothing_met_means_no_extra_call() -> None:
    llm = FakeLlm()
    go(llm, inp())
    assert "seeker_rule_check" not in llm.calls
    assert confirm_rule_outs(llm, "Acme", "", []) == set()
    assert "seeker_rule_check" not in llm.calls


def test_a_denying_sentence_is_dropped_without_asking() -> None:
    site = {
        "summary": "x",
        "ruled_out": [{"id": "D1", "evidence": "We are not a staffing agency."}],
    }
    llm = FakeLlm({"seeker_site": site})
    go(llm, inp())
    assert "seeker_rule_check" not in llm.calls


# ------------------------------------------------------------ the full fit


def test_the_full_fit_asks_once_and_keeps_only_a_confirmed_rule_out() -> None:
    llm = FakeLlm({"seeker_qualify": QUALIFY_BOTH, "seeker_rule_check": answer(D1="yes")})
    out = go(llm, inp(operator_chosen=True))
    assert llm.calls.count("seeker_rule_check") == 1
    qualification = out.research["qualification"]
    assert qualification["ruled_out"] is True and out.fit_score == 0
    verdicts = {c["id"]: c["verdict"] for c in qualification["criteria"]}
    assert verdicts["D1"] == "met" and verdicts["D2"] == "unknown"


def test_the_full_fit_turns_every_unconfirmed_rule_out_into_unknown() -> None:
    llm = FakeLlm({"seeker_qualify": QUALIFY_BOTH, "seeker_rule_check": answer(D1="no", D2="no")})
    out = go(llm, inp(operator_chosen=True))
    qualification = out.research["qualification"]
    assert qualification["ruled_out"] is False and (out.fit_score or 0) > 0
    verdicts = {c["id"]: c["verdict"] for c in qualification["criteria"]}
    assert verdicts["D1"] == verdicts["D2"] == "unknown"


def test_the_full_fit_with_nothing_met_makes_no_extra_call() -> None:
    quiet = {"criteria": [{"id": "M1", "verdict": "met", "evidence": "e", "source": ""}]}
    llm = FakeLlm({"seeker_qualify": quiet})
    go(llm, inp(operator_chosen=True))
    assert "seeker_rule_check" not in llm.calls


def test_the_full_fit_does_not_ask_again_about_what_the_site_gate_confirmed() -> None:
    llm = FakeLlm(
        {
            "seeker_site": SITE_BOTH,
            "seeker_qualify": QUALIFY_BOTH,
            "seeker_rule_check": answer(D1="yes", D2="yes"),
        }
    )
    out = go(llm, inp(operator_chosen=True))  # chosen by a person: researched in full
    assert llm.calls.count("seeker_rule_check") == 1  # the site gate's; the fit adds none
    assert out.research["qualification"]["ruled_out"] is True


# ------------------------------------------------------------ sellers


def test_a_seller_is_never_asked() -> None:
    llm = FakeLlm({"site": SITE_BOTH, "qualify": QUALIFY_BOTH})
    go(llm, inp(WorkspaceKind.SELLER, operator_chosen=True))
    assert "seeker_rule_check" not in llm.calls
    assert not any("double-check" in c for c in llm.calls)
