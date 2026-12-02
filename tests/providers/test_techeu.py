"""The Tech.eu Funding Explorer adapter, against fixtures built from its OpenAPI spec."""

from __future__ import annotations

from datetime import date

import httpx
import pytest

from outbound.providers.adapters.techeu import (
    MAX_DETAILS,
    MAX_PAGES,
    TechEuFunding,
    countries_for,
    sectors_for,
)
from outbound.providers.errors import ProviderError
from outbound.providers.ports import SourceQuery
from tests.providers.helpers import fixture, mock_client

GRIDWISE = "a1b2c3d4-0000-4000-8000-000000000001"
VOLTCAST = "a1b2c3d4-0000-4000-8000-000000000002"  # its profile is gone: 404


def explorer(
    seen: list[httpx.Request] | None = None, *, rounds: str = "rounds.json"
) -> TechEuFunding:
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        path = request.url.path
        if path == "/api/v1/rounds":
            last = request.url.params.get("after")
            return httpx.Response(
                200, json=fixture(f"techeu/{'rounds_last.json' if last else rounds}")
            )
        if path == f"/api/v1/companies/{GRIDWISE}":
            return httpx.Response(200, json=fixture("techeu/company.json"))
        if path == f"/api/v1/companies/{VOLTCAST}":
            return httpx.Response(404, json={"error": "Company not found"})
        return httpx.Response(200, json={"id": path.rsplit("/", 1)[-1], "website": None})

    return TechEuFunding(client=mock_client(handler), today=lambda: date(2026, 12, 2))


ENERGY_EUROPE = SourceQuery(keywords=("energy forecasting",), regions=("Europe", "US"))


def test_recent_rounds_become_one_mention_per_company_with_its_site_and_the_attribution() -> None:
    found = explorer().find(ENERGY_EUROPE, limit=10)
    assert [m.name for m in found] == ["Gridwise", "Voltcast", "Old Power Co", "Stromly"]
    gridwise = found[0]  # two rounds, one company: the newest round speaks for it
    assert gridwise.domain == "gridwise.energy"
    assert gridwise.source == "techeu"
    assert gridwise.source_url == "https://funding.tech.eu/companies/gridwise-a1b2c3d4"
    assert "distribution grid operators" in gridwise.description
    assert gridwise.country == "Germany" and gridwise.founded == 2023
    assert gridwise.stage == "Seed" and gridwise.tags == ("Energy", "AI")
    assert gridwise.evidence.startswith("Tech.eu Funding Explorer: Seed round of €2.5M")
    assert "2026-11-20" in gridwise.evidence and "Example Ventures" in gridwise.evidence
    assert "https://funding.tech.eu/deals/r-0c1d2e3f" in gridwise.evidence


def test_a_company_whose_profile_is_gone_keeps_what_the_round_says() -> None:
    voltcast = explorer().find(ENERGY_EUROPE, limit=10)[1]
    assert voltcast.domain is None and voltcast.description == ""
    assert voltcast.source_url == f"https://funding.tech.eu/companies/{VOLTCAST}"
    assert "Series A round of €12M" in voltcast.evidence and "London, UK" in voltcast.evidence


def test_the_request_asks_for_the_sector_and_recent_rounds_and_pages_with_the_cursor() -> None:
    seen: list[httpx.Request] = []
    explorer(seen).find(ENERGY_EUROPE, limit=10)
    rounds = [r for r in seen if r.url.path == "/api/v1/rounds"]
    assert len(rounds) == 2  # the second page is the last
    first = rounds[0].url.params
    assert first["sector"] == "Energy" and first["limit"] == "100"
    assert first["from"] == "2024-12-02"  # two years back
    assert "country" not in first  # Europe as a whole
    assert rounds[1].url.params["after"] == "2026-08-01__r-3f405162"
    profiles = [r for r in seen if r.url.path.startswith("/api/v1/companies/")]
    assert len(profiles) == 4 <= MAX_DETAILS  # one per company, never per round


def test_a_country_brief_filters_by_country_and_founding_year() -> None:
    seen: list[httpx.Request] = []
    query = SourceQuery(keywords=("energy",), regions=("Germany",), founded_after=2020)
    found = explorer(seen).find(query, limit=10)
    assert [m.name for m in found] == ["Gridwise"]  # the fixture ignores the filter; we do not
    first = seen[0].url.params
    assert first["country"] == "Germany" and first["from"] == "2024-12-02"


def test_founded_after_moves_the_start_date_forward() -> None:
    seen: list[httpx.Request] = []
    explorer(seen).find(SourceQuery(keywords=("energy",), founded_after=2026), limit=5)
    assert seen[0].url.params["from"] == "2026-01-01"


def test_known_websites_are_left_out_and_the_limit_holds() -> None:
    query = SourceQuery(keywords=("energy",), exclude_domains=("gridwise.energy",))
    assert "Gridwise" not in [m.name for m in explorer().find(query, limit=10)]
    assert len(explorer().find(SourceQuery(keywords=("energy",)), limit=2)) == 2


def test_no_known_sector_or_no_european_place_means_no_request() -> None:
    seen: list[httpx.Request] = []
    source = explorer(seen)
    assert source.find(SourceQuery(keywords=("widgets",)), limit=5) == []
    assert source.find(SourceQuery(keywords=("fintech",), regions=("US", "India")), limit=5) == []
    assert seen == []


def test_requests_per_search_stay_small(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[httpx.Request] = []
    always_more = fixture("techeu/rounds.json")  # every page says there is another

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path == "/api/v1/rounds":
            return httpx.Response(200, json=always_more)
        return httpx.Response(200, json={})

    query = SourceQuery(keywords=("energy", "fintech", "ai", "health"), regions=("DACH",))
    TechEuFunding(client=mock_client(handler)).find(query, limit=500)
    rounds = [r for r in seen if r.url.path == "/api/v1/rounds"]
    assert len(rounds) <= MAX_PAGES
    # Three countries by three sectors is too many pairs: asked by sector, countries kept here.
    assert all("country" not in r.url.params for r in rounds)


def test_a_profile_that_fails_for_any_reason_but_being_gone_fails_the_search() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/rounds":
            return httpx.Response(200, json=fixture("techeu/rounds_last.json"))
        return httpx.Response(400, json={"error": "bad"})

    with pytest.raises(ProviderError):
        TechEuFunding(client=mock_client(handler)).find(SourceQuery(keywords=("energy",)), limit=5)


@pytest.mark.parametrize(
    ("keywords", "sectors"),
    [
        (("energy forecasting", "grid analytics"), ["Energy"]),
        (("machine learning",), ["AI"]),  # not Edtech for "learning"
        (("payments", "B2B SaaS"), ["Fintech", "Software"]),
        (("real estate",), ["Proptech"]),
        (("Fintech",), ["Fintech"]),
        (("widgets",), []),
    ],
)
def test_the_briefs_words_are_mapped_to_the_explorers_sectors(
    keywords: tuple[str, ...], sectors: list[str]
) -> None:
    assert sectors_for(keywords) == sectors


def test_the_briefs_places_are_mapped_to_the_explorers_countries() -> None:
    assert countries_for(()) is None
    assert countries_for(("Europe", "Germany")) is None  # the whole of it
    assert countries_for(("US", "India")) == ()
    assert countries_for(("the UK", "England", "US")) == ("UK",)
    assert countries_for(("Czechia", "Benelux")) == ("Czech Republic", "Belgium", "Netherlands",
                                                    "Luxembourg")  # fmt: skip
