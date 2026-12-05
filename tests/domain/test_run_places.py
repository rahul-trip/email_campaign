"""Places a person points one discovery run at (decision 79): tidied, and the brief as that run
sees it. The brief itself is never changed."""

from __future__ import annotations

from outbound.domain.brief import Brief
from outbound.domain.discovery import (
    MAX_RUN_PLACES,
    REMOTE,
    for_places,
    places_to_offer,
    run_places,
)

BRIEF = Brief.from_json({"regions": ["India", "Bengaluru"], "remote": True, "segments": ["AI"]})


def test_places_are_tidied_once_each_and_remote_is_spelled_one_way() -> None:
    assert run_places(["  germany ", "Germany", "remote", "REMOTE", "", "   ", "New   York"]) == (
        "germany",
        REMOTE,
        "New York",
    )
    assert len(run_places([f"Place {n}" for n in range(20)])) == MAX_RUN_PLACES
    assert run_places(["x" * 200]) == ("x" * 80,)


def test_a_run_for_chosen_places_looks_only_there_and_nothing_chosen_keeps_the_brief() -> None:
    assert for_places(BRIEF, []) is BRIEF
    germany = for_places(BRIEF, ["Germany"])
    assert germany.regions == ("Germany",) and germany.remote is False
    assert germany.segments == BRIEF.segments  # only the places change
    remote = for_places(BRIEF, ["remote"])
    assert remote.regions == (REMOTE,) and remote.remote is True
    both = for_places(BRIEF, ["India", "Remote"])
    assert both.regions == ("India", REMOTE) and both.remote is True
    assert BRIEF.regions == ("India", "Bengaluru")  # the brief itself is kept


def test_the_places_offered_are_the_briefs_own_and_remote_when_it_wants_remote() -> None:
    assert places_to_offer(BRIEF) == ["India", "Bengaluru", REMOTE]
    assert places_to_offer(Brief.from_json({"regions": ["Germany"]})) == ["Germany"]
    assert places_to_offer(Brief()) == []
