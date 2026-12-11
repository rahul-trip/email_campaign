"""A strong lead (fit 75 or more) has more of its own site read, once, for the writer's hooks."""

from __future__ import annotations

from typing import Any

from outbound.domain.enums import WorkspaceKind
from outbound.providers.errors import ProviderError
from outbound.providers.ports import PageLink, PageText
from outbound.stages.research.graph import (
    DEEP_READ_MIN_FIT,
    ResearchDeps,
    ResearchInput,
    ResearchOutput,
    build_research_graph,
    run_research,
)
from tests.stages.fakes import PAGES, FakeLlm, FakeSearch

HOME = "https://acme.co.uk"
EXTRA = {
    f"{HOME}/customers": "Customers: Globex Power runs Acme forecasts on 40 wind farms.",
    f"{HOME}/pricing": "Pricing starts at 2,000 pounds a month.",
    f"{HOME}/press": "Press: Acme opened a Leeds office in March.",
}
LINKS = [
    PageLink(text="Customers", url=f"{HOME}/customers"),
    PageLink(text="Pricing", url=f"{HOME}/pricing"),
    PageLink(text="Press", url=f"{HOME}/press"),
    PageLink(text="Log in", url=f"{HOME}/login"),
    PageLink(text="Elsewhere", url="https://other.com/customers"),
]
REPLY = {
    "facts": [
        {"fact": "Globex Power runs its forecasts on 40 wind farms.", "url": f"{HOME}/customers"},
        {"fact": "An invented thing.", "url": f"{HOME}/never-read"},
    ]
}


def search() -> FakeSearch:
    return FakeSearch({**PAGES, **EXTRA}, links={HOME: LINKS})


def run(
    score: int,
    *,
    llm: FakeLlm | None = None,
    srch: FakeSearch | None = None,
    **kw: Any,
) -> tuple[ResearchOutput, FakeLlm, FakeSearch]:
    llm = llm or FakeLlm({"fit": {"score": score, "reason": "x"}, "deep": REPLY})
    srch = srch or search()
    inp = ResearchInput(
        domain="acme.co.uk", company_name="Acme", icp="Utilities that need forecasts", **kw
    )
    return run_research(build_research_graph(ResearchDeps(srch, llm)), inp), llm, srch


def test_a_lead_at_the_threshold_gets_one_more_read_and_its_facts_become_hooks() -> None:
    out, llm, srch = run(DEEP_READ_MIN_FIT)
    assert DEEP_READ_MIN_FIT == 75
    assert len(srch.extracted) == 2  # the fixed pages (with links), then the picked ones
    assert sorted(srch.extracted[1]) == [f"{HOME}/customers", f"{HOME}/press", f"{HOME}/pricing"]
    assert "deep" in llm.calls
    hooks = out.research["hooks"]
    assert "Globex Power runs its forecasts on 40 wind farms." in hooks
    assert "An invented thing." not in hooks  # a fact must cite a page that was read
    assert out.research["deep_read"]["facts"][0]["url"] == f"{HOME}/customers"
    assert f"{HOME}/pricing" in out.research["pages"]


def test_a_lead_one_below_the_threshold_costs_nothing_more() -> None:
    out, llm, srch = run(DEEP_READ_MIN_FIT - 1)
    assert len(srch.extracted) == 1
    assert "deep" not in llm.calls
    assert "deep_read" not in out.research


def test_the_deep_read_never_changes_the_fit_score() -> None:
    deep, _, _ = run(75)
    plain, _, _ = run(75, srch=FakeSearch(PAGES))
    assert deep.fit_score == plain.fit_score == 75
    assert deep.fit_reason == plain.fit_reason


def test_a_site_with_no_useful_links_is_read_as_before() -> None:
    out, llm, srch = run(90, srch=FakeSearch(PAGES))
    assert len(srch.extracted) == 1
    assert "deep" not in llm.calls
    assert "deep_read" not in out.research


def test_an_unreadable_extra_read_leaves_the_research_as_it_was() -> None:
    class Failing(FakeSearch):
        def extract(self, urls: list[str], *, links: bool = False) -> list[PageText]:
            if self.extracted:
                raise ProviderError("fake", "down")
            return super().extract(urls, links=links)

    out, _, _ = run(90, srch=Failing({**PAGES, **EXTRA}, links={HOME: LINKS}))
    assert out.fit_score == 90
    assert "deep_read" not in out.research


def test_a_job_seeker_reads_careers_and_engineering_pages_not_pricing() -> None:
    links = [
        PageLink(text="Careers", url=f"{HOME}/careers"),
        PageLink(text="Engineering", url=f"{HOME}/engineering"),
        PageLink(text="Pricing", url=f"{HOME}/pricing"),
    ]
    pages = {
        **PAGES,
        f"{HOME}/engineering": "Our engineers run Rust services.",
        f"{HOME}/pricing": "Pricing.",
    }
    llm = FakeLlm(
        {
            "seeker_fit": {"score": 80, "reason": "x"},
            "deep": {"facts": [{"fact": "Runs Rust services.", "url": f"{HOME}/engineering"}]},
        }
    )
    srch = FakeSearch(pages, links={HOME: links})
    out, _, _ = run(80, llm=llm, srch=srch, kind=WorkspaceKind.JOB_SEEKER)
    assert len(srch.extracted) == 2
    assert srch.extracted[1] == [f"{HOME}/engineering"]  # /careers was already asked
    assert "Runs Rust services." in out.research["hooks"]
