"""The Y Combinator directory for a job seeker: only companies that say they are hiring."""

from __future__ import annotations

import httpx
import pytest

from outbound.providers.adapters.yc_directory import YcDirectory
from outbound.providers.ports import SourceQuery
from tests.providers.helpers import mock_client


def company(name: str, hiring: object) -> dict[str, object]:
    entry: dict[str, object] = {
        "name": name,
        "status": "Active",
        "one_liner": "payments for shops",
        "all_locations": "Bengaluru, KA, India",
        "regions": ["India"],
        "website": f"https://{name.lower()}.com",
        "batch": "Winter 2023",
    }
    if hiring is not None:
        entry["isHiring"] = hiring
    return entry


def directory(*companies: dict[str, object]) -> YcDirectory:
    return YcDirectory(client=mock_client(lambda _: httpx.Response(200, json=list(companies))))


WORLD = (
    company("Hiringco", True),
    company("Quietco", False),
    company("Unknownco", None),
)


def names(query: SourceQuery) -> list[str]:
    return [m.name for m in directory(*WORLD).find(query, limit=10)]


def test_a_seekers_query_returns_only_the_companies_that_are_hiring() -> None:
    assert names(SourceQuery(keywords=("payments",), hiring_only=True)) == ["Hiringco"]


def test_a_sellers_query_returns_both_kinds() -> None:
    assert sorted(names(SourceQuery(keywords=("payments",)))) == [
        "Hiringco",
        "Quietco",
        "Unknownco",
    ]
    assert sorted(names(SourceQuery(keywords=("payments",), hiring_only=False))) == [
        "Hiringco",
        "Quietco",
        "Unknownco",
    ]


def test_hiring_only_still_applies_the_regions_and_keywords() -> None:
    query = SourceQuery(keywords=("payments",), regions=("India",), hiring_only=True)
    assert names(query) == ["Hiringco"]
    assert names(SourceQuery(keywords=("payments",), regions=("Japan",), hiring_only=True)) == []
    assert names(SourceQuery(keywords=("quantum",), hiring_only=True)) == []


@pytest.mark.parametrize("flag", [True, 1])
def test_a_truthy_hiring_flag_counts(flag: object) -> None:
    found = directory(company("Flagco", flag)).find(
        SourceQuery(keywords=("payments",), hiring_only=True), limit=5
    )
    assert [m.name for m in found] == ["Flagco"]
