# ruff: noqa: F811  (fixtures imported from test_candidate are used by name)
"""Set up again: a job seeker reopens the guided setup and nothing is deleted; a seller cannot.
(That step 4's search leaves out companies already in the workspace is covered by
``tests/db/test_discovery.py::test_websites_found_on_earlier_runs_are_left_out_of_the_next_search``.)
The people here are invented."""

from __future__ import annotations

from fastapi import FastAPI

from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.enums import CompanySource
from tests.api.conftest import ADMIN, Api, sign_in
from tests.api.test_candidate import app, jo, search, seeker_ws  # noqa: F401  (fixtures)


def test_reopen_sets_and_clears_the_flag_and_keeps_data(
    jo: Api, factory: UnitOfWorkFactory, seeker_ws: str
) -> None:
    with factory(seeker_ws) as uow:
        uow.companies.create(domain="acme-example.com", source=CompanySource.MANUAL)
        uow.commit()
    assert jo.get("/api/setup").json().get("reopened", False) is False
    opened = jo.post("/api/setup/reopen")
    assert opened.status_code == 200 and opened.json()["reopened"] is True
    assert jo.get("/api/setup").json()["reopened"] is True
    with factory(seeker_ws) as uow:
        assert uow.companies.search(archived=None)[1] == 1  # nothing deleted
    assert jo.post("/api/setup/reopen/finish").json().get("reopened", False) is False
    assert jo.get("/api/setup").json().get("reopened", False) is False


def test_a_seller_cannot_reopen(app: FastAPI, ws: str) -> None:
    seller = sign_in(app, ADMIN, ws)
    assert seller.post("/api/setup/reopen").status_code in (404, 409)
    assert seller.get("/api/setup").json().get("reopened", False) is False
