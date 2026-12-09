"""A job seeker's two sensitive lists: employers not to contact (kept on the do-not-contact
list while ticked) and words to keep private. Sellers cannot set them."""

from __future__ import annotations

from typing import Any

import pytest

from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.enums import SuppressionKind, SuppressionReason
from outbound.domain.profile_lists import without_sensitive
from tests.api.conftest import Api
from tests.api.test_seeker_preferences import (  # noqa: F401  (fixtures used by name)
    app,
    jo,
    profile,
    seeker_ws,
    seller,
    two_sources,
)

PATH = "/api/settings/sender-profile"
TERM = {"term": "Project Zephyr", "safe_phrase": "an internal billing system", "quote": ""}


def company(domain: str, *, avoid: bool = True, name: str = "Acme") -> dict[str, Any]:
    return {"name": name, "domain": domain, "relation": "current", "avoid": avoid}


@pytest.fixture
def ready(jo: Api, factory: UnitOfWorkFactory, seeker_ws: str) -> Api:  # noqa: F811
    two_sources(factory, seeker_ws)
    return jo


def blocked(factory: UnitOfWorkFactory, ws: str, domain: str) -> bool:
    with factory(ws) as uow:
        return uow.suppressions.is_domain_suppressed(domain)


def save(api: Api, **fields: Any) -> dict[str, Any]:
    got = api.put(PATH, json=fields)
    assert got.status_code == 200, got.text
    return dict(got.json())


def test_the_lists_are_saved_and_the_answer_can_be_sent_back(
    ready: Api,
    factory: UnitOfWorkFactory,
    seeker_ws: str,  # noqa: F811
) -> None:
    saved = save(
        ready,
        private_terms=[TERM],
        avoid_companies=[company("https://www.acme-synthetic.com/about")],
    )
    assert saved["private_terms"] == [TERM]
    assert saved["avoid_companies"] == [company("acme-synthetic.com")]
    assert blocked(factory, seeker_ws, "acme-synthetic.com")

    body = ready.get(PATH).json()
    assert save(ready, **body)["avoid_companies"] == [company("acme-synthetic.com")]
    assert profile(factory, seeker_ws)["avoid_companies"][0]["added_here"] is True


def test_unticking_or_removing_takes_off_only_what_this_list_added(
    ready: Api,
    factory: UnitOfWorkFactory,
    seeker_ws: str,  # noqa: F811
) -> None:
    with factory(seeker_ws) as uow:
        uow.suppressions.add(SuppressionKind.DOMAIN, "own-synthetic.com", SuppressionReason.MANUAL)
        uow.commit()
    save(
        ready,
        avoid_companies=[
            company("own-synthetic.com"),
            company("ours-synthetic.com"),
            company("gone-synthetic.com"),
            company("optout-synthetic.com"),
            company("claimed-synthetic.com"),
        ],
    )
    with factory(seeker_ws) as uow:  # an opt-out arrives for a domain the list had added
        uow.suppressions.add(
            SuppressionKind.DOMAIN, "optout-synthetic.com", SuppressionReason.OPT_OUT
        )
        uow.commit()
    added = ready.post(
        "/api/settings/suppressions",
        json={"kind": "domain", "value": "claimed-synthetic.com", "reason": "manual"},
    )
    assert added.status_code < 300, added.text

    save(
        ready,
        avoid_companies=[
            company("own-synthetic.com", avoid=False),
            company("ours-synthetic.com", avoid=False),
            company("optout-synthetic.com", avoid=False),
            company("claimed-synthetic.com", avoid=False),
        ],
    )
    assert not blocked(factory, seeker_ws, "ours-synthetic.com")
    assert not blocked(factory, seeker_ws, "gone-synthetic.com")
    for kept in ("own-synthetic.com", "optout-synthetic.com", "claimed-synthetic.com"):
        assert blocked(factory, seeker_ws, kept), kept


@pytest.mark.parametrize(
    ("fields", "says"),
    [
        ({"avoid_companies": [company("")]}, "add the website of Acme"),
        ({"avoid_companies": [company("gmail.com")]}, "shared service"),
        ({"avoid_companies": [company("not a site")]}, "not a web address"),
        (
            {"avoid_companies": [company("a-synthetic.com")] * 2},
            "listed twice",
        ),
        ({"private_terms": [{**TERM, "term": "x"}]}, "Keep private"),
        ({"private_terms": [{**TERM, "safe_phrase": ""}]}, "what to write instead"),
        ({"private_terms": [{**TERM, "safe_phrase": "the project zephyr work"}]}, "still say"),
        ({"private_terms": [{**TERM, "term": f"term {n}"} for n in range(51)]}, "at most 50"),
    ],
)
def test_a_bad_row_is_refused_in_plain_words(ready: Api, fields: dict[str, Any], says: str) -> None:
    got = ready.put(PATH, json=fields)
    assert got.status_code == 422
    assert says in got.json()["detail"]


def test_the_profile_file_never_holds_them(ready: Api) -> None:
    save(ready, private_terms=[TERM], avoid_companies=[company("acme-synthetic.com")])
    for query in ("", "?current=true"):
        file = ready.get(f"{PATH}/template{query}").json()
        assert "private_terms" not in file
        assert "avoid_companies" not in file
    assert (
        without_sensitive(ready.get(PATH).json())
        .keys()
        .isdisjoint({"private_terms", "avoid_companies"})
    )


def test_a_seller_cannot_set_them(seller: Api) -> None:  # noqa: F811
    for field in ("private_terms", "avoid_companies"):
        got = seller.put(PATH, json={field: []})
        assert got.status_code == 422
        assert "unknown sender profile field" in got.json()["detail"]


def test_the_setup_answer_says_a_seekers_track_and_nothing_to_a_seller(
    ready: Api,
    seller: Api,  # noqa: F811
) -> None:
    assert ready.get("/api/setup").json()["track"] == "engineering"
    assert "track" not in seller.get("/api/setup").json()
    save(ready, roles_sought=["Total Rewards Manager"])
    assert ready.get("/api/setup").json()["track"] == "corporate"
    assert "track" not in ready.get(PATH).json()


def test_an_older_profile_gets_its_track_stored_once_and_never_overwritten(
    ready: Api,
    factory: UnitOfWorkFactory,
    seeker_ws: str,  # noqa: F811
) -> None:
    with factory(seeker_ws) as uow:
        uow.own_workspace.set_sender_profile(
            {"signature_title": "Total Rewards Manager", "roles_sought": ["Total Rewards Manager"]}
        )
        uow.commit()
    assert ready.get("/api/setup").json()["track"] == "corporate"
    with factory(seeker_ws) as uow:
        workspace = uow.workspace()
        assert workspace is not None and workspace.sender_profile["track"] == "corporate"
        uow.own_workspace.set_sender_profile(
            {**workspace.sender_profile, "roles_sought": ["Backend Engineer"]}
        )
        uow.commit()
    assert ready.get("/api/setup").json()["track"] == "corporate"  # the stored value stays


def test_a_former_employer_stays_former_after_saving_and_reading_again(
    ready: Api,
    seeker_ws: str,  # noqa: F811
) -> None:
    rows = [
        {"name": "Acme", "domain": "acme-synthetic.com", "relation": "former", "avoid": False},
        {"name": "Globex", "domain": "", "relation": "former", "avoid": False},
    ]
    assert save(ready, avoid_companies=rows)["avoid_companies"] == rows
    shown = ready.get(PATH).json()
    assert shown["avoid_companies"] == rows
    assert "avoid_proposals" not in shown


def test_group_rows_keep_their_relation_through_every_save(
    ready: Api,
    seeker_ws: str,  # noqa: F811
) -> None:
    """One current employer with several group domains, a former one, flipped and saved twice."""
    rows = [
        {"name": "Acme", "domain": "acme-synthetic.com", "relation": "current", "avoid": True},
        {
            "name": "Acme Retail",
            "domain": "acme-retail-synthetic.com",
            "relation": "current",
            "avoid": True,
        },
        {"name": "Globex", "domain": "", "relation": "former", "avoid": False},
    ]
    save(ready, avoid_companies=rows)
    flipped = [{**rows[0], "relation": "former"}, rows[1], rows[2]]
    assert save(ready, avoid_companies=flipped)["avoid_companies"] == flipped
    again = save(ready, avoid_companies=ready.get(PATH).json()["avoid_companies"])
    assert again["avoid_companies"] == flipped
    shown = ready.get(PATH).json()
    assert shown["avoid_companies"] == flipped
    assert "avoid_proposals" not in shown  # a saved list is never re-proposed over
