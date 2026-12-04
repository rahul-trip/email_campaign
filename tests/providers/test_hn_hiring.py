"""Hacker News "Who is hiring?" (S7): the thread is chosen by its title, read once, parsed by the
first-line convention and filtered locally. Fixtures are shaped like the Algolia API's answers
(https://hn.algolia.com/api); every company in them is invented."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from outbound.providers.adapters.hn_hiring import KEEP_SECONDS, HnWhoIsHiring, suits_regions
from outbound.providers.ports import SourceQuery
from tests.providers.helpers import FIXTURES, mock_client

SEARCH = json.loads((FIXTURES / "hn_hiring/search_by_date.json").read_text())
ITEMS = json.loads((FIXTURES / "hn_hiring/items.json").read_text())
T0 = 1_796_137_200  # 2026-12-01 15:00 UTC, when the fixture's thread was posted


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def adapter(
    search: Any = SEARCH,
    items: Any = ITEMS,
    seen: list[httpx.Request] | None = None,
    *,
    clock: Clock | None = None,
    wall: float = T0 + 5 * 86400,
) -> HnWhoIsHiring:
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        if request.url.path.endswith("/search_by_date"):
            return httpx.Response(200, json=search)
        return httpx.Response(200, json=items)

    return HnWhoIsHiring(
        client=mock_client(handler), clock=clock or Clock(), wall_clock=lambda: wall
    )


def names(found: list[Any]) -> list[str]:
    return [m.name for m in found]


def test_the_hiring_thread_is_chosen_not_wants_to_be_hired_or_freelancer() -> None:
    seen: list[httpx.Request] = []
    adapter(seen=seen).find(SourceQuery(), limit=50)
    assert seen[0].url.params["tags"] == "story,author_whoishiring"
    assert seen[1].url.path.endswith("/items/9001")  # not 9003 (wants to be hired) or 9002


def test_a_thread_older_than_45_days_gives_nothing() -> None:
    seen: list[httpx.Request] = []
    stale = adapter(seen=seen, wall=T0 + 46 * 86400)
    assert stale.find(SourceQuery(), limit=50) == []
    assert len(seen) == 1  # the thread itself was never read
    assert adapter(wall=T0 + 44 * 86400).find(SourceQuery(), limit=50)


def test_no_hiring_thread_among_the_hits_gives_nothing() -> None:
    only_other = {"hits": [h for h in SEARCH["hits"] if "hiring" not in h["title"]]}
    assert adapter(search=only_other).find(SourceQuery(), limit=50) == []


def test_posts_are_parsed_by_their_first_line() -> None:
    found = {m.name: m for m in adapter().find(SourceQuery(), limit=50)}
    acme = found["Acme Grid"]
    assert acme.stage == "Series A"
    assert acme.domain == "acmegrid-example.io"  # an entity-encoded link, read as text
    assert acme.source == "hn_hiring"
    assert acme.source_url == "https://news.ycombinator.com/item?id=1001"
    assert acme.description.startswith("We build grid forecasting software in Python & Rust")
    assert "Apply by email" in acme.description
    assert acme.evidence == (
        "Posted in Ask HN: Who is hiring? (December 2026): "
        "Acme Grid (Series A) | Backend Engineer | Bengaluru, India | ONSITE | "
        "https://acmegrid-example.io/careers"
    )
    assert "backend" in acme.tags and "remote" not in acme.tags
    assert "remote" in found["Remote Co"].tags


def test_a_bare_url_is_the_website_and_an_ats_link_is_not() -> None:
    found = {m.name: m for m in adapter().find(SourceQuery(), limit=50)}
    assert found["Remote Co"].domain == "remoteco-example.io"  # no scheme on the line
    assert found["Berlin Labs"].domain == "berlinlabs-example.io"  # greenhouse link skipped


def test_a_post_without_a_website_has_none_and_a_url_name_comes_from_its_domain() -> None:
    found = {m.name: m for m in adapter().find(SourceQuery(), limit=50)}
    assert found["Us Only Inc"].domain is None
    assert found["Urlfirst Example"].domain == "urlfirst-example.io"


def test_deleted_dead_empty_posts_and_replies_are_ignored() -> None:
    found = adapter().find(SourceQuery(), limit=50)
    assert names(found) == [
        "Acme Grid", "Berlin Labs", "Remote Co", "Us Only Inc", "Urlfirst Example", "Plain Co",
    ]  # fmt: skip
    assert all(
        m.source_url.rsplit("=", 1)[1] not in {"1005", "1006", "1009", "2001"} for m in found
    )


def test_an_india_city_brief_keeps_that_city_and_worldwide_remote() -> None:
    found = adapter().find(SourceQuery(regions=("India",)), limit=50)
    assert names(found) == ["Acme Grid", "Remote Co"]  # US-only remote is dropped
    assert names(adapter().find(SourceQuery(regions=("Bengaluru",)), limit=50)) == [
        "Acme Grid",
        "Remote Co",
    ]


def test_a_europe_brief_takes_european_countries_and_a_country_brief_its_own() -> None:
    europe = adapter().find(SourceQuery(regions=("Europe",)), limit=50)
    assert names(europe) == ["Berlin Labs", "Remote Co", "Urlfirst Example", "Plain Co"]
    assert names(adapter().find(SourceQuery(regions=("Germany",)), limit=50)) == [
        "Berlin Labs",
        "Remote Co",
    ]


def test_a_us_brief_takes_us_posts_and_worldwide_remote_only() -> None:
    found = adapter().find(SourceQuery(regions=("US",)), limit=50)
    assert names(found) == ["Remote Co", "Us Only Inc"]


def test_keywords_are_required_and_matched_by_stem_over_the_whole_post() -> None:
    engineers = adapter().find(SourceQuery(keywords=("engineers",)), limit=50)
    assert "Plain Co" not in names(engineers)  # "no code roles": no word of the query
    assert len(engineers) == 5
    assert names(adapter().find(SourceQuery(keywords=("logistics",)), limit=50)) == ["Berlin Labs"]
    assert adapter().find(SourceQuery(keywords=("quantum",)), limit=50) == []


def test_more_keyword_hits_come_first_then_the_threads_order() -> None:
    found = adapter().find(SourceQuery(keywords=("engineer", "python")), limit=50)
    assert names(found)[0] == "Acme Grid"  # both words, though it is also first in the thread
    found = adapter().find(SourceQuery(keywords=("logistics", "engineer")), limit=50)
    assert names(found)[:2] == ["Berlin Labs", "Acme Grid"]  # two hits beat the thread's order


def test_exclude_domains_and_limit() -> None:
    query = SourceQuery(exclude_domains=("acmegrid-example.io", "REMOTECO-example.io"))
    assert "Acme Grid" not in names(adapter().find(query, limit=50))
    assert "Remote Co" not in names(adapter().find(query, limit=50))
    assert len(adapter().find(SourceQuery(), limit=2)) == 2


def test_the_thread_is_kept_for_six_hours_then_read_again() -> None:
    seen: list[httpx.Request] = []
    clock = Clock()
    hn = adapter(seen=seen, clock=clock)
    hn.find(SourceQuery(), limit=5)
    clock.now = KEEP_SECONDS - 1
    hn.find(SourceQuery(keywords=("engineer",)), limit=5)
    assert len(seen) == 2  # one search, one thread
    clock.now = KEEP_SECONDS + 1
    hn.find(SourceQuery(), limit=5)
    assert len(seen) == 4


def test_hiring_sources_are_cached_no_longer_than_the_hiring_they_report() -> None:
    from datetime import timedelta

    from outbound.metering.metered import SEARCH_TTL, MeteredLeadSource

    class _Source:
        def __init__(self, name: str) -> None:
            self.name = name

        def find(self, query: object, *, limit: int) -> list[object]:
            return []

    def ttl(name: str) -> timedelta:
        return MeteredLeadSource(_Source(name), meter=None)._ttl  # type: ignore[arg-type]

    assert ttl("hn_hiring") == timedelta(days=1)
    assert ttl("hiring_boards") == timedelta(hours=6)
    assert ttl("yc_directory") == SEARCH_TTL == ttl("techeu")


def test_a_first_line_without_pipes_is_cut_at_a_spaced_dash_or_is_hiring() -> None:
    def named(text: str) -> str:
        child = {"id": 1, "text": text, "children": []}
        found = adapter(items={**ITEMS, "children": [child]}).find(SourceQuery(), limit=5)
        return found[0].name

    assert (
        named("Tether / Holepunch \u2013 Senior Node.js Engineer \u2013 100% Remote Worldwide")
        == "Tether / Holepunch"
    )
    assert named("Acme \u2014 Backend Engineer") == "Acme"
    assert named("Acme - Backend Engineer") == "Acme"
    assert named("Acme Robotics is hiring a backend engineer") == "Acme Robotics"
    assert named("Beta Corp ARE HIRING engineers") == "Beta Corp"
    assert named("Coca-Cola Labs | Engineer | Remote") == "Coca-Cola Labs"
    assert named("Coca-Cola") == "Coca-Cola"  # an internal hyphen is not a spaced dash
    assert len(named("X" * 200)) == 80


def test_sizes_drop_a_known_other_class_and_keep_an_unknown_one() -> None:
    everyone = names(adapter().find(SourceQuery(), limit=50))
    large = names(adapter().find(SourceQuery(sizes=("large",)), limit=50))
    assert "Acme Grid" not in large  # Series A is a start-up
    assert large == [n for n in everyone if n != "Acme Grid"]  # the rest have no stage: kept
    assert "Acme Grid" in names(adapter().find(SourceQuery(sizes=("startup",)), limit=50))


def test_a_known_stage_sets_the_size_label_and_an_unknown_one_leaves_it_empty() -> None:
    found = {m.name: m for m in adapter().find(SourceQuery(), limit=50)}
    assert found["Acme Grid"].size == "Start-up"
    assert found["Remote Co"].size == ""


@pytest.mark.parametrize("region", ["United States", "US", "USA", "U.S.", "America"])
@pytest.mark.parametrize(
    "place",
    ["San Francisco, CA", "New York, NY", "Remote (US)", "Remote - USA", "Austin, TX",
     "Cambridge, MA", "SF Bay Area", "Washington DC"],
)  # fmt: skip
def test_every_spelling_of_the_us_suits_a_us_place(region: str, place: str) -> None:
    assert suits_regions([region], place)


@pytest.mark.parametrize("region", ["United States", "US", "USA", "U.S.", "America"])
@pytest.mark.parametrize(
    "place",
    ["Moscow, Russia", "Cambridge, UK", "London", "Columbus Circle Ltd", "Belarus", "Berlin, DE",
     "status page", "Pune, India"],
)  # fmt: skip
def test_the_us_does_not_suit_other_places(region: str, place: str) -> None:
    assert not suits_regions([region], place)


def test_a_us_post_is_kept_for_the_united_states_and_dropped_for_india() -> None:
    items = {
        "id": 9001,
        "children": [
            {
                "id": 3001,
                "text": "Acme | Backend | San Francisco, CA | Onsite<p>Payments backend.",
            }
        ],
    }
    found = adapter(items=items)
    assert names(found.find(SourceQuery(regions=("United States",)), limit=5)) == ["Acme"]
    assert found.find(SourceQuery(regions=("India",)), limit=5) == []


def test_a_remote_search_without_regions_keeps_only_remote_posts() -> None:
    everyone = names(adapter().find(SourceQuery(), limit=50))
    remote = names(adapter().find(SourceQuery(remote=True), limit=50))
    assert "Remote Co" in remote and "Berlin Labs" not in remote and "Acme Grid" not in remote
    assert set(remote) < set(everyone)


def test_a_remote_search_with_regions_is_unchanged() -> None:
    plain = adapter().find(SourceQuery(regions=("India",)), limit=50)
    assert adapter().find(SourceQuery(regions=("India",), remote=True), limit=50) == plain


def test_europe_suits_a_european_post_and_not_a_us_one() -> None:
    found = names(adapter().find(SourceQuery(regions=("Europe",)), limit=50))
    assert "Berlin Labs" in found and "Us Only Inc" not in found
