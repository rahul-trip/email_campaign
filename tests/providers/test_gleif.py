"""GLEIF groups, with answers shaped as api.gleif.org gives them. Invented companies."""

from __future__ import annotations

from typing import Any

import httpx
import pytest

from outbound.providers.adapters.gleif import GleifGroups
from outbound.providers.errors import ProviderError
from outbound.providers.ports import GroupMember
from outbound.services.setup_draft import _avoid_proposals

OWN, TOP, SIB, DEAD = (c * 20 for c in "ABCD")


def record(lei: str, name: str, *, status: str = "ACTIVE", parent: bool = False) -> dict[str, Any]:
    link = "lei-record" if parent else "reporting-exception"
    return {
        "id": lei,
        "attributes": {"entity": {"legalName": {"name": name}, "status": status}},
        "relationships": {"ultimate-parent": {"links": {link: "https://api.gleif.org/x"}}},
    }


def page(*rows: dict[str, Any], total: int | None = None) -> dict[str, Any]:
    return {"meta": {"pagination": {"total": total or len(rows)}}, "data": list(rows)}


def groups(answers: dict[str, Any], seen: list[httpx.URL] | None = None) -> GleifGroups:
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request.url)
        path = request.url.path.removeprefix("/api/v1")
        if path not in answers:
            return httpx.Response(404, json={})
        return httpx.Response(200, json=answers[path])

    return GleifGroups(client=httpx.Client(transport=httpx.MockTransport(handler)))


def test_the_parent_and_its_other_active_companies_are_given() -> None:
    seen: list[httpx.URL] = []
    answers = {
        "/lei-records": page(
            record(OWN, "INITECH INDIA PRIVATE LIMITED", parent=True),
            record(SIB, "INITECH INDIA SERVICES LIMITED"),
        ),
        f"/lei-records/{OWN}/ultimate-parent": {"data": record(TOP, "INITECH HOLDINGS PLC")},
        f"/lei-records/{TOP}/ultimate-children": page(
            record(OWN, "INITECH INDIA PRIVATE LIMITED"),
            record(SIB, "INITECH LABS GMBH"),
            record(DEAD, "INITECH OLD LTD", status="INACTIVE"),
        ),
    }

    found = groups(answers, seen).members("Initech India Pvt Ltd")

    assert [m.name for m in found] == ["INITECH HOLDINGS PLC", "INITECH LABS GMBH"]
    assert seen[0].params["filter[entity.legalName]"] == "Initech India Pvt Ltd"


@pytest.mark.parametrize(
    "rows",
    [
        page(record(OWN, "INITECH GLOBAL LTD")),  # only part of the name
        page(record(OWN, "INITECH LTD"), record(SIB, "Initech Inc")),  # two companies
        page(record(OWN, "INITECH LTD", status="INACTIVE")),
        page(record(OWN, "INITECH LTD"), total=500),  # too many to be sure
    ],
)
def test_an_uncertain_name_gives_nothing(rows: dict[str, Any]) -> None:
    assert groups({"/lei-records": rows}).members("Initech") == []


def test_a_company_with_nothing_under_it_gives_nothing() -> None:
    assert groups({"/lei-records": page(record(OWN, "INITECH LTD"))}).members("Initech") == []


class Registry:
    name = "gleif"

    def __init__(self, *, fails: bool = False) -> None:
        self.asked: list[str] = []
        self.fails = fails

    def members(self, legal_name: str) -> list[GroupMember]:
        self.asked.append(legal_name)
        if self.fails:
            raise ProviderError("gleif", "GET /lei-records: 503")
        return [
            GroupMember(name="Initech Labs GmbH", group="Initech"),
            GroupMember(name="INITECH PRIVATE LIMITED", group="Initech"),  # the employer
        ]


RESUME = "Initech Private Limited | 2021 - present\nHooli | 2017 - 2021\n"
EMPLOYERS = [
    {"name": "Initech Private Limited", "current": True},
    {"name": "Hooli", "current": False},
]


def test_members_are_proposed_unticked_without_a_domain_for_the_current_employer_only() -> None:
    registry = Registry()
    got = _avoid_proposals(EMPLOYERS, RESUME, registry)

    assert registry.asked == ["Initech Private Limited"]
    assert got[:-1] == _avoid_proposals(EMPLOYERS, RESUME)
    assert got[-1] == {
        "name": "Initech Labs GmbH",
        "domain": "",
        "relation": "current",
        "avoid": False,
    }


def test_a_failed_lookup_changes_nothing() -> None:
    assert _avoid_proposals(EMPLOYERS, RESUME, Registry(fails=True)) == _avoid_proposals(
        EMPLOYERS, RESUME
    )


def test_the_latest_employer_is_proposed_when_the_model_named_none() -> None:
    resume = "Jo Example\nTotal Rewards Manager - Fictional Foods Pvt Ltd  2021 - Present\n"
    got = _avoid_proposals([], resume)
    assert [(row["relation"], row["avoid"]) for row in got] == [("current", True)]
    assert "Fictional Foods" in got[0]["name"]
