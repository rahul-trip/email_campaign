"""A job seeker's article searches always take in the lists India and Europe publish.

For regions that take in India: one search for recent funding round-ups of Indian start-ups and
one for Indian product companies hiring engineers, in the words such pages use; for a European
region, one for Tech.eu's funding news. Code adds them when the model proposes none. Nothing is
scraped: only the existing search and extract.
"""

from __future__ import annotations

import json
from typing import Any

from outbound.domain.brief import Brief
from outbound.domain.discovery import required_regional, with_required_regional
from outbound.domain.enums import WorkspaceKind
from outbound.prompts.seeker import SEEKER_PLAN_SYSTEM_PROMPT
from outbound.providers.ports import LlmResult
from outbound.services.discovery import plan_queries

INDIA = Brief(keywords=("developer tools",), segments=("start-ups",), regions=("India",))
EUROPE = Brief(keywords=("developer tools",), segments=("start-ups",), regions=("Germany",))


class Plan:
    """A model that proposes the given searches."""

    name = "plan"
    model = "plan-model"

    def __init__(self, *queries: str) -> None:
        self.queries = queries

    def complete(self, system: str, user: str, **kwargs: Any) -> LlmResult:
        reply = {"queries": [{"q": q, "angle": "x"} for q in self.queries]}
        return LlmResult(text=json.dumps(reply), provider=self.name, model=self.model)


def wording(queries: list[str]) -> str:
    return " | ".join(queries).lower()


def test_india_always_gets_a_funding_round_up_and_a_hiring_search() -> None:
    planned = plan_queries(
        llm=Plan("developer tools start-ups in India", "Indian developer tool companies list"),
        brief=INDIA,
        used=[],
        count=4,
        kind=WorkspaceKind.JOB_SEEKER,
    )
    text = wording([p.q for p in planned])
    assert "funding" in text and "round-up" in text and "indian startups" in text
    assert "indian product companies hiring" in text and "engineers" in text
    assert len(planned) <= 4


def test_a_model_that_proposes_none_still_gets_them() -> None:
    planned = plan_queries(llm=None, brief=INDIA, used=[], count=3, kind=WorkspaceKind.JOB_SEEKER)
    text = wording([p.q for p in planned])
    assert "funding round-up" in text and "hiring software engineers" in text
    assert len(planned) <= 3


def test_one_the_model_already_proposed_is_not_added_twice() -> None:
    funding = "Indian start-ups funding round-up this week"
    missing = required_regional(INDIA, [funding, "Indian product companies hiring engineers"])
    assert missing == []
    assert len(required_regional(INDIA, [funding])) == 1


def test_a_search_already_run_is_not_repeated() -> None:
    first = required_regional(INDIA, [])
    again = with_required_regional(INDIA, ["Indian developer tools list"], used=first, limit=4)
    assert not any(q in again for q in first)


def test_a_european_region_gets_a_tech_eu_search() -> None:
    planned = plan_queries(
        llm=Plan("developer tools start-ups in Germany"),
        brief=EUROPE,
        used=[],
        count=3,
        kind=WorkspaceKind.JOB_SEEKER,
    )
    assert "tech.eu" in wording([p.q for p in planned])


def test_a_european_region_with_a_tech_eu_search_gets_no_second() -> None:
    assert required_regional(EUROPE, ["Tech.eu funding news European start-ups"]) == []


def test_a_region_outside_india_and_europe_gets_neither() -> None:
    assert required_regional(Brief(regions=("Canada",)), []) == []


def test_a_sellers_searches_are_unchanged() -> None:
    planned = plan_queries(llm=None, brief=INDIA, used=[], count=3, kind=WorkspaceKind.SELLER)
    assert "round-up" not in wording([p.q for p in planned])


def test_the_prompt_names_the_indian_publications_and_tech_eu() -> None:
    text = " ".join(SEEKER_PLAN_SYSTEM_PROMPT.split())
    for name in ("Inc42", "Entrackr", "YourStory", "Tech.eu"):
        assert name in text
