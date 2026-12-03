"""A search result whose name is two people's run together is unconfirmed, never split.

"Alan West Amit Abram" beside "Amit Abram" is not proven to be either person, so no address is
searched and no note is written to it unless the operator confirms. Both kinds of workspace.
Every person here is invented."""

from __future__ import annotations

import pytest

from outbound.domain.enums import WorkspaceKind
from outbound.domain.names import merges_another_name
from outbound.domain.placement import Placement
from outbound.providers.ports import SearchHit
from outbound.stages.research.graph import (
    Person,
    ResearchDeps,
    ResearchInput,
    _unconfirm_merged_names,
    build_research_graph,
    run_research,
)
from tests.stages.fakes import FakeLlm, FakeSearch

MERGED = "Alan West Amit Abram"
FOUNDER = "Amit Abram"


@pytest.mark.parametrize(
    ("name", "others", "merged"),
    [
        (MERGED, [FOUNDER], True),
        (MERGED, ["Someone Else"], False),  # no other person with that name
        (MERGED, [], False),
        ("Maria del Carmen Lopez", ["Carmen Lopez"], True),  # two extra words
        ("Maria del Carmen Lopez", ["Maria Lopez"], False),  # not consecutive
        ("Anna Maria Louise Doe", ["Maria Louise Doe"], False),  # one extra word: a middle name
        ("Anna Maria Louise Doe", ["Anna Maria Louise Doe"], False),  # the same name
        ("Jane Mary Doe", ["Mary Doe"], False),  # fewer than four words
        ("Jane Mary Doe Smith", ["Doe"], False),  # a single word is not a full name
        ("alan west amit abram", ["AMIT ABRAM"], True),
    ],
)
def test_which_names_run_another_found_name_into_more_words(
    name: str, others: list[str], merged: bool
) -> None:
    assert merges_another_name(name, others) is merged


def _person(name: str, source: str, placement: Placement = Placement.WORKS_HERE) -> Person:
    return Person(name, "CTO", None, source, placement)


@pytest.mark.parametrize("order", ["merged_first", "founder_first"])
def test_the_merged_search_name_is_unconfirmed_in_either_order(order: str) -> None:
    merged = _person(MERGED, "search")
    founder = _person(FOUNDER, "search")
    people = [merged, founder] if order == "merged_first" else [founder, merged]
    kept = {p.name: p for p in _unconfirm_merged_names(people)}
    assert kept[MERGED].placement is Placement.UNSURE
    assert kept[FOUNDER].placement is Placement.WORKS_HERE
    assert len(kept) == 2  # not split and not dropped


def test_a_person_the_site_lists_is_left_as_it_is() -> None:
    people = [_person(MERGED, "site"), _person(FOUNDER, "search")]
    assert [p.placement for p in _unconfirm_merged_names(people)] == [Placement.WORKS_HERE] * 2


def test_a_normal_four_word_name_and_a_middle_name_stay_placed() -> None:
    people = [
        _person("Maria del Carmen Lopez", "search"),
        _person("Anna Maria Louise Doe", "search"),
        _person("Maria Louise Doe", "search"),
    ]
    assert all(p.placement is Placement.WORKS_HERE for p in _unconfirm_merged_names(people))


@pytest.mark.parametrize("kind", [WorkspaceKind.SELLER, WorkspaceKind.JOB_SEEKER])
def test_research_leaves_the_merged_profile_unconfirmed(kind: WorkspaceKind) -> None:
    hits = [
        SearchHit(
            url="https://www.linkedin.com/in/alan-west-amit-abram",
            title="Alan West Amit Abram - Deputy Chief Technology Officer at Acme Energy",
        ),
        SearchHit(
            url="https://www.linkedin.com/in/amit-abram",
            title="Amit Abram - Founder at Acme Energy",
        ),
    ]
    inp = ResearchInput(
        domain="acme.co.uk",
        company_name="Acme Energy",
        icp="Utilities that need forecasts",
        target_titles=("Deputy Chief Technology Officer", "Founder"),
        kind=kind,
    )
    graph = build_research_graph(ResearchDeps(FakeSearch({}, hits), FakeLlm(), None))
    placed = {p.name: p.placement for p in run_research(graph, inp).people}
    assert placed[MERGED] is Placement.UNSURE
    assert placed[FOUNDER] is Placement.WORKS_HERE
