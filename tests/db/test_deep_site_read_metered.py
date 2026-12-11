"""The deeper read goes through the meter: one ledger row for its extract, and a rerun is free."""

from __future__ import annotations

from datetime import timedelta

from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.enums import CallOutcome
from outbound.metering.metered import MeteredLlm, MeteredSearch
from outbound.providers.ports import PageLink
from outbound.stages.research.graph import (
    ResearchDeps,
    ResearchInput,
    build_research_graph,
    run_research,
)
from tests.db.test_metered import ledger, meter
from tests.stages.fakes import PAGES, FakeLlm, FakeSearch

HOME = "https://acme.co.uk"


def test_the_extra_read_is_one_ledger_row_and_a_rerun_makes_no_new_call(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    inner = FakeSearch(
        {**PAGES, f"{HOME}/customers": "Customers: Globex Power, 40 wind farms."},
        links={HOME: [PageLink(text="Customers", url=f"{HOME}/customers")]},
    )
    fake_llm = FakeLlm(
        {
            "fit": {"score": 80, "reason": "x"},
            "deep": {
                "facts": [{"fact": "Globex Power is a customer.", "url": f"{HOME}/customers"}]
            },
        }
    )
    m = meter(factory, ws)
    deps = ResearchDeps(MeteredSearch(inner, m), MeteredLlm(fake_llm, m, ttl=timedelta(days=30)))
    inp = ResearchInput(domain="acme.co.uk", company_name="Acme", icp="Utilities")

    first = run_research(build_research_graph(deps), inp)
    searches, models = len(inner.extracted), len(fake_llm.calls)
    again = run_research(build_research_graph(deps), inp)

    assert searches == 2  # the fixed pages and the one extra read
    assert (len(inner.extracted), len(fake_llm.calls)) == (searches, models)  # nothing re-bought
    assert again.research["hooks"] == first.research["hooks"]
    assert "Globex Power is a customer." in again.research["hooks"]
    extracts = [row for row in ledger(factory, ws) if row[0] == "extract"]
    bought = [row for row in extracts if row[1] is not CallOutcome.CACHE_HIT]
    assert len(bought) == 2  # one call for the fixed pages, one for the extra read
    # the rerun's reads are cache hits, recorded at no cost
    assert all(row[2] == 0 for row in extracts if row[1] is CallOutcome.CACHE_HIT)


def test_the_fact_check_is_one_more_model_call_and_a_rerun_is_free(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    from outbound.domain.brief import Brief

    brief = Brief.from_json({"must_haves": [{"text": "runs a grid", "weight": 1}]})
    answer = {"id": "M1", "verdict": "met", "evidence": "runs the grid", "source": HOME}
    inner = FakeSearch(
        {**PAGES, f"{HOME}/customers": "Customers: Globex Power, 40 wind farms."},
        links={HOME: [PageLink(text="Customers", url=f"{HOME}/customers")]},
    )
    fake_llm = FakeLlm(
        {
            "qualify": {"criteria": [answer], "why_now": "", "risks": []},
            "deep": {"facts": []},
        }
    )
    m = meter(factory, ws)
    deps = ResearchDeps(MeteredSearch(inner, m), MeteredLlm(fake_llm, m, ttl=timedelta(days=30)))
    inp = ResearchInput(domain="acme.co.uk", company_name="Acme", icp="Utilities", brief=brief)

    first = run_research(build_research_graph(deps), inp)
    assert fake_llm.calls.count("qualify") == 2  # the first look and the fact check
    calls = len(fake_llm.calls)
    again = run_research(build_research_graph(deps), inp)

    assert len(fake_llm.calls) == calls  # the rerun is all cache
    assert again.fit_score == first.fit_score
    assert "recheck" in again.research["qualification"]
