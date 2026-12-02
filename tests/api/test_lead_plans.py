"""A person's plan for a lead through the web routes and the chat tool (ADR 0041)."""

from __future__ import annotations

from collections.abc import Callable, Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from outbound.api.deps import Services
from outbound.domain.enums import CompanySource, MembershipRole
from tests.api.conftest import ADMIN, Api, add_user, sign_in
from tests.api.test_mcp import call, refusal, token_for

READER = "reader@customer.example"


@pytest.fixture
def app(make_app: Callable[..., tuple[FastAPI, Services]]) -> FastAPI:
    return make_app()[0]


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as client:
        yield client


def lead(app: FastAPI, ws: str, domain: str = "acme.com") -> str:
    with app.state.container.uow(ws) as uow:
        company = uow.companies.create(domain=domain, source=CompanySource.MANUAL)
        uow.commit()
        return str(company.id)


def test_a_plan_is_set_shown_and_cleared_through_the_web_routes(app: FastAPI, ws: str) -> None:
    company_id = lead(app, ws)
    api: Api = sign_in(app, ADMIN, ws)
    body = {"choice": "skip", "note": "call back in March", "until": "2027-03-01T00:00:00Z"}
    saved = api.put(f"/api/companies/{company_id}/plan", json=body)
    assert saved.status_code == 200, saved.text
    assert saved.json()["choice"] == "skip" and saved.json()["note"] == "call back in March"
    detail = api.get(f"/api/companies/{company_id}").json()
    assert detail["plan"]["choice"] == "skip" and detail["plan"]["until"].startswith("2027-03-01")
    [row] = api.get("/api/companies").json()["items"]
    assert row["plan"]["choice"] == "skip"
    cleared = api.put(f"/api/companies/{company_id}/plan", json={"choice": None})
    assert cleared.status_code == 200 and cleared.json() is None
    assert api.get(f"/api/companies/{company_id}").json()["plan"] is None


def test_a_bad_plan_or_an_unknown_lead_is_refused(app: FastAPI, ws: str) -> None:
    api = sign_in(app, ADMIN, ws)
    company_id = lead(app, ws)
    assert api.put(f"/api/companies/{company_id}/plan", json={"choice": "pause"}).status_code == 422
    long_note = {"choice": "wait", "note": "x" * 501}
    assert api.put(f"/api/companies/{company_id}/plan", json=long_note).status_code == 422
    assert api.put("/api/companies/nope/plan", json={"choice": "wait"}).status_code == 404


def test_a_member_may_set_a_plan(app: FastAPI, ws: str) -> None:
    company_id = lead(app, ws)
    add_user(app, READER, ws, role=MembershipRole.MEMBER)
    member = sign_in(app, READER, ws)
    saved = member.put(f"/api/companies/{company_id}/plan", json={"choice": "linkedin"})
    assert saved.status_code == 200, saved.text


def test_a_chat_app_saves_a_plan_and_the_triage_follows_it(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    company_id = lead(app, ws, "corvera.com")
    with app.state.container.uow(ws) as uow:
        company = uow.companies.get(company_id)
        uow.companies.update_fields(
            company_id, {"fit_score": 95}, actor="system", expected_version=company.row_version
        )
        uow.commit()
    token = token_for(app, ADMIN, ws)
    saved = call(
        client, token, "set_lead_plan", company="corvera.com", choice="skip",
        note="call back in March", until="2099-03-01",
    )  # fmt: skip
    assert saved["saved"] is True and saved["your_plan"].startswith("Skip until 2099-03-01")
    [row] = call(client, token, "triage_hot_leads")["items"]
    assert row["action"] == "Skip (your plan)" and "call back in March" in row["your_plan"]
    [found] = call(client, token, "search_leads")["items"]
    assert "call back in March" in found["your_plan"]
    assert (
        "call back in March" in call(client, token, "get_lead", company="corvera.com")["your_plan"]
    )
    cleared = call(client, token, "set_lead_plan", company_id=company_id, choice="clear")
    assert cleared["cleared"] is True
    assert call(client, token, "triage_hot_leads")["items"][0]["action"] != "Skip (your plan)"


def test_a_plan_whose_date_has_passed_no_longer_holds_the_lead(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    company_id = lead(app, ws, "old.com")
    with app.state.container.uow(ws) as uow:
        company = uow.companies.get(company_id)
        uow.companies.update_fields(
            company_id, {"fit_score": 90}, actor="system", expected_version=company.row_version
        )
        uow.commit()
    token = token_for(app, ADMIN, ws)
    call(client, token, "set_lead_plan", company_id=company_id, choice="wait", until="2020-01-01")
    [row] = call(client, token, "triage_hot_leads")["items"]
    assert row["your_plan"].startswith("Wait until 2020-01-01")  # shown, but no longer holding


def test_saving_a_plan_from_a_chat_is_refused_plainly(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    company_id = lead(app, ws)
    token = token_for(app, ADMIN, ws)
    assert "not a plan" in refusal(
        client, token, "set_lead_plan", company_id=company_id, choice="pause"
    )
    reader = token_for(app, ADMIN, ws, read_only=True)
    assert "read-only" in refusal(
        client, reader, "set_lead_plan", company_id=company_id, choice="skip"
    )


# ------------------------------------------------------------------ plans due, the filter, triage


def hot(app: FastAPI, ws: str, domain: str, fit: int = 92) -> str:
    company_id = lead(app, ws, domain)
    with app.state.container.uow(ws) as uow:
        company = uow.companies.get(company_id)
        uow.companies.update_fields(
            company_id, {"fit_score": fit}, actor="system", expected_version=company.row_version
        )
        uow.commit()
    return company_id


def test_leads_are_filtered_by_plan_and_by_plans_that_are_due(app: FastAPI, ws: str) -> None:
    api = sign_in(app, ADMIN, ws)
    due, later, none, skip = (lead(app, ws, d) for d in ("due.com", "later.com", "none.com",
                                                         "skip.com"))  # fmt: skip
    for company_id, body in (
        (due, {"choice": "wait", "until": "2020-01-01T00:00:00Z"}),
        (later, {"choice": "wait", "until": "2099-01-01T00:00:00Z"}),
        (skip, {"choice": "skip"}),
    ):
        assert api.put(f"/api/companies/{company_id}/plan", json=body).status_code == 200

    def domains(query: str) -> set[str]:
        return {r["domain"] for r in api.get(f"/api/companies?{query}").json()["items"]}

    assert domains("plan=any") == {"due.com", "later.com", "skip.com"}
    assert domains("plan=wait") == {"due.com", "later.com"}
    assert domains("plan_due=true") == {"due.com"}
    assert domains("plan=any&plan_due=false") == {"later.com", "skip.com"}
    assert "none.com" in domains("") and none


def test_the_web_triage_page_matches_the_chat_tool(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    first, second = hot(app, ws, "one.com", 95), hot(app, ws, "two.com", 85)
    lead(app, ws, "cold.com")
    api = sign_in(app, ADMIN, ws)
    api.put(f"/api/companies/{second}/plan", json={"choice": "skip", "note": "not now"})
    page = api.get("/api/triage/hot-leads")
    assert page.status_code == 200, page.text
    found = page.json()
    assert [r["name"] for r in found["items"]] == ["one.com", "two.com"]
    assert [r["n"] for r in found["items"]] == [1, 2]
    skipped = found["items"][1]
    assert skipped["kind"] == "skip" and skipped["do_it_at"] == f"/leads/{second}"
    assert "not now" in skipped["your_plan"]
    chat = call(client, token_for(app, ADMIN, ws), "triage_hot_leads")
    assert [r["action"] for r in chat["items"]] == [r["action"] for r in found["items"]]
    assert chat["counts"] == found["counts"] and first
