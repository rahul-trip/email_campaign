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


# ------------------------------------------------------------------ the fact check after it

from outbound.domain.brief import Brief  # noqa: E402

CHECK_BRIEF = Brief.from_json(
    {
        "must_haves": [
            {"text": "operates on the power grid", "weight": 3},
            {"text": "has wind farm customers", "weight": 1},
        ],
        "buying_signals": ["hiring data scientists"],
        "disqualifiers": ["sells forecasting software"],
    }
)
CUSTOMERS = f"{HOME}/customers"


def answer(cid: str, verdict: str, evidence: str = "", source: str = "") -> dict[str, str]:
    return {"id": cid, "verdict": verdict, "evidence": evidence, "source": source}


FIRST = [
    answer("M1", "met", "runs the Leeds grid", HOME),
    answer("M2", "unknown"),
    answer("S1", "met", "two data scientist roles"),
    answer("D1", "not_met"),
]


def checked(second: list[dict[str, str]], first_score_pages: bool = True) -> Any:
    def qualify(user: str) -> dict[str, Any]:
        wide = f"[{CUSTOMERS}]" in user
        return {"criteria": second if wide else FIRST, "why_now": "", "risks": []}

    llm = FakeLlm({"qualify": qualify, "deep": REPLY})
    out, llm, _ = run(0, llm=llm, brief=CHECK_BRIEF)
    return out, llm


def test_a_hot_lead_is_rechecked_and_a_deep_page_upgrades_a_criterion() -> None:
    out, llm = checked(
        [answer("M2", "met", "Globex Power runs Acme forecasts on 40 wind farms", CUSTOMERS)]
    )
    assert llm.calls.count("qualify") == 2 and llm.calls.count("deep") == 1
    q = out.research["qualification"]
    assert out.fit_score == q["score"] == 90
    assert q["recheck"] == {"pages": sorted(EXTRA), "score_before": 80, "changed": ["M2"]}
    m2 = next(c for c in q["criteria"] if c["id"] == "M2")
    assert m2["source"] == CUSTOMERS


def test_an_unknown_or_unsupported_second_answer_changes_nothing() -> None:
    out, _ = checked(
        [
            answer("M1", "unknown"),
            answer("M2", "met", "invented customers", ""),
            answer("S1", "not_met", "nothing"),
        ]
    )
    assert out.fit_score == 80
    assert out.research["qualification"]["recheck"]["changed"] == []


def test_a_rule_out_found_on_a_deep_page_gives_zero() -> None:
    out, _ = checked(
        [answer("D1", "met", "Globex Power runs Acme forecasts on 40 wind farms", CUSTOMERS)]
    )
    assert out.fit_score == 0
    assert out.research["qualification"]["ruled_out"] is True


def test_a_cold_lead_is_not_rechecked() -> None:
    llm = FakeLlm(
        {
            "qualify": {
                "criteria": [answer("M1", "met", "runs the Leeds grid", HOME)],
                "why_now": "",
                "risks": [],
            },
            "deep": REPLY,
        }
    )
    out, llm, _ = run(0, llm=llm, brief=CHECK_BRIEF)
    assert out.fit_score is not None and out.fit_score < DEEP_READ_MIN_FIT
    assert llm.calls.count("qualify") == 1 and "deep" not in llm.calls
    assert "recheck" not in out.research["qualification"]
