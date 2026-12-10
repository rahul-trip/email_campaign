"""ADR 0057: customers never see vendors, discovery sources or the shared directory; staff do."""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterator
from dataclasses import replace
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from outbound.api.deps import Services
from outbound.api.routers import leads as lead_routes
from outbound.api.routers import runs as run_routes
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.enums import (
    CallOutcome,
    CandidateVerdict,
    ContactSource,
    EmailStatus,
    PlatformRole,
    Provenance,
)
from outbound.domain.enums import (
    CompanyStatus as C,
)
from outbound.domain.vendor_words import neutral_event_data, neutral_words, source_words
from outbound.domain.vendors import VENDORS
from outbound.services.runs import RunRequest, RunService
from tests.api.conftest import ADMIN, Api, add_user, sign_in
from tests.api.test_endpoints import seed_company
from tests.api.test_mcp import call, token_for

STAFF = "staff@platform.example"
# Every vendor's code and display name, the discovery sources, and the directory.
NAMES = {
    *(v.code for v in VENDORS if v.code != "llm"),
    *(v.name for v in VENDORS if v.code != "llm"),
    "yc_directory", "techeu", "hn_hiring", "hiring_boards", "role_search", "articles",
    "Y Combinator", "Tech.eu", "Hacker News",
}  # fmt: skip
LEAK = re.compile(
    r"(?<![\w-])(?:" + "|".join(re.escape(n) for n in sorted(NAMES, key=len, reverse=True)) + r")"
    r"(?![\w-])|directory",
    re.IGNORECASE,
)


def leaks(payload: Any) -> list[str]:
    """Every vendor, source or directory word in a JSON answer (keys and values)."""
    return sorted({m.group(0) for m in LEAK.finditer(json.dumps(payload))})


@pytest.fixture
def lead(api: Api, factory: UnitOfWorkFactory, ws: str) -> str:
    """A lead whose address a vendor found and another checked, with vendor calls on record."""
    cid = seed_company(factory, ws, "acme.com", C.RESEARCHED)
    with factory(ws) as uow:
        contact = uow.contacts.add(cid, rank=1, source=ContactSource.SITE, full_name="Jane Doe")
        uow.emails.add(
            contact.id, "jane@acme.com", Provenance.API_DATABASE, is_primary=True,
            found_by="hunter", verified_by="millionverifier", status=EmailStatus.VALID,
        )  # fmt: skip
        for provider, operation in (
            ("hunter", "find"),
            ("tavily", "search"),
            ("directory", "find"),
        ):
            uow.calls.record(
                provider=provider, operation=operation, request_hash=provider,
                outcome=CallOutcome.HIT, cost_micro_usd=1_000, credits_milli=0, company_id=cid,
            )  # fmt: skip
        uow.commit()
    return cid


@pytest.fixture
def run_id(factory: UnitOfWorkFactory, ws: str) -> str:
    run = RunService(factory, ws).queue(RunRequest())
    with factory(ws) as uow:
        campaign = uow.campaigns.create("grid", ["CTO"])
        uow.candidates.add(
            campaign_id=campaign.id, run_id=run.id, name="Gridcast", name_key="gridcast",
            domain="gridcast.io", sources=["yc_directory", "exa"],
            source_urls=["https://www.ycombinator.com/companies/gridcast"],
            screen_score=40, rank_score=40, verdict=CandidateVerdict.REJECTED, reason="too small",
        )  # fmt: skip
        uow.commit()
    return run.id


def test_a_customer_reads_no_vendor_on_a_lead(api: Api, lead: str) -> None:
    detail = api.get(f"/api/companies/{lead}").json()
    email = detail["contacts"][0]["emails"][0]
    assert email["email"] == "jane@acme.com" and email["found_by"] is None
    assert email["verified_by"] is None
    journey = api.get(f"/api/companies/{lead}/journey").json()
    assert all(stage["calls"] == [] for stage in journey["stages"])
    assert api.get(f"/api/companies/{lead}/waterfall").json() == []
    timeline = api.get(f"/api/companies/{lead}/timeline").json()
    assert leaks(detail) == [] and leaks(journey) == [] and leaks(timeline) == []
    assert api.get(f"/api/companies/{lead}/directory").status_code == 404


def test_a_customer_reads_no_source_on_a_run(api: Api, run_id: str) -> None:
    candidates = api.get(f"/api/runs/{run_id}/candidates").json()
    assert candidates[0]["name"] == "Gridcast" and candidates[0]["verdict"] == "rejected"
    assert candidates[0]["reason"] == "too small"
    assert candidates[0]["sources"] == [] and candidates[0]["source_urls"] == []
    assert api.get(f"/api/runs/{run_id}/calls").json() == []
    assert api.get(f"/api/runs/{run_id}/searches").json() == []
    assert api.get(f"/api/runs/{run_id}/leads").json() == []
    for path in (f"/api/runs/{run_id}", f"/api/runs/{run_id}/candidates"):
        assert leaks(api.get(path).json()) == [], path


def test_a_customer_reads_no_vendor_in_reports_or_the_plan(
    api: Api, run_id: str, lead: str
) -> None:
    assert api.get("/api/reports/sources").json() == []
    funnel = api.get("/api/reports/funnel", params={"days": 7}).json()
    cost = api.get("/api/reports/cost", params={"days": 7}).json()
    assert funnel["vendors"] == [] and funnel["named"] == 1
    assert cost["by_provider"] == {} and cost["calls_by_provider"] == {}
    plan = api.get("/api/runs/plan").json()
    assert plan["sources"] == []
    usage = api.get("/api/usage").json()
    for answer in (funnel, cost, plan, usage):
        assert leaks(answer) == [], answer


def test_a_customer_starting_a_search_is_not_offered_the_directory(api: Api) -> None:
    usage = api.get("/api/usage").json()
    assert "directory_bypass" not in usage["features"]


def test_staff_in_a_workspace_still_see_the_vendors(
    make_app: Callable[..., tuple[FastAPI, Services]],
    app_and_services: tuple[FastAPI, Services],
    lead: str,
    run_id: str,
) -> None:
    app, services = app_and_services
    add_user(app, STAFF, platform_role=PlatformRole.SUPERADMIN)
    staff = sign_in(app, STAFF, services.workspace_id)
    journey = staff.get(f"/api/companies/{lead}/journey").json()
    providers = {c["provider"] for s in journey["stages"] for c in s["calls"]}
    assert {"hunter", "tavily"} <= providers
    assert {s["provider"] for s in staff.get(f"/api/companies/{lead}/waterfall").json()} >= {
        "hunter"
    }
    email = staff.get(f"/api/companies/{lead}").json()["contacts"][0]["emails"][0]
    assert email["found_by"] == "hunter" and email["verified_by"] == "millionverifier"
    [candidate] = staff.get(f"/api/runs/{run_id}/candidates").json()
    assert candidate["sources"] == ["yc_directory", "exa"]
    assert staff.get("/api/reports/sources").status_code == 200


def test_a_direct_route_call_fails_closed(services: Services, lead: str, run_id: str) -> None:
    """MCP and any other direct caller get the customer answer unless the flag is exactly True."""
    assert services.staff is False
    journey = lead_routes.journey(lead, services)
    assert all(stage.calls == [] for stage in journey.stages)
    assert lead_routes.waterfall(lead, services) == []
    assert run_routes.sources(services) == []
    truthy = replace(services, staff="yes")  # type: ignore[arg-type]  # a Depends default is truthy
    assert lead_routes.waterfall(lead, truthy) == []
    staff = replace(services, staff=True)
    assert lead_routes.waterfall(lead, staff)


@pytest.fixture
def client(app_and_services: tuple[FastAPI, Services]) -> Iterator[TestClient]:
    with TestClient(app_and_services[0]) as client:
        yield client


def test_an_mcp_answer_names_no_vendor_source_or_directory(
    client: TestClient, app_and_services: tuple[FastAPI, Services], lead: str, run_id: str
) -> None:
    app, services = app_and_services
    token = token_for(app, ADMIN, services.workspace_id)
    answers = [
        call(client, token, "get_lead", company_id=lead, response_format="detailed"),
        call(client, token, "get_lead_activity", company_id=lead, response_format="detailed"),
        call(client, token, "get_run", run_id=run_id),
        call(client, token, "list_run_candidates", run_id=run_id),
        call(client, token, "get_report", kind="funnel"),
        call(client, token, "get_report", kind="cost", response_format="detailed"),
        call(client, token, "get_usage", response_format="detailed"),
    ]
    for answer in answers:
        assert leaks(answer) == [], answer


def test_neutral_words_cover_what_old_rows_say() -> None:
    said = "researched (people from the shared directory; people search not needed)"
    assert neutral_words(said) == "researched (people from our records; people search not needed)"
    assert neutral_words("Found in the Y Combinator directory") == "Found in our records"
    assert leaks(neutral_words("Hunter, Tavily and Exa failed; icypeas: 429")) == []
    data = {"provider": "hunter", "reason": "tavily: 429", "n": 2, "found_by": "icypeas"}
    assert neutral_event_data(data) == {"reason": "a service we use: 429", "n": 2}


HN_CRITERION = (
    "Careers page lists a Product Manager in Austin, US; the Hacker News post lists roles."
)


def test_a_customer_reads_no_discovery_source_in_research_but_staff_do(
    app_and_services: tuple[FastAPI, Services], api: Api, factory: UnitOfWorkFactory, ws: str
) -> None:
    cid = seed_company(factory, ws, "coder.example", C.RESEARCHED)
    with factory(ws) as uow:
        version = uow.companies.get(cid).row_version
        uow.companies.update_fields(
            cid,
            {
                "research": {
                    "hiring": "The Hacker News post lists a Senior Software Engineer.",
                    "qualification": {"criteria": [{"id": "S1", "evidence": HN_CRITERION}]},
                },
                "research_answers": {"Hiring?": "On Hacker News 'Who is hiring'."},
            },
            actor="engine",
            expected_version=version,
        )
        uow.commit()
    seen = api.get(f"/api/companies/{cid}").json()["company"]
    assert "Hacker" not in json.dumps(seen)
    assert seen["research"]["hiring"] == "The public job post lists a Senior Software Engineer."
    app, services = app_and_services
    add_user(app, STAFF, platform_role=PlatformRole.SUPERADMIN)
    staff = sign_in(app, STAFF, services.workspace_id)
    raw = staff.get(f"/api/companies/{cid}").json()["company"]
    assert "Hacker News post" in raw["research"]["hiring"]


def test_source_words_name_no_site_and_leave_other_text_alone() -> None:
    assert source_words(HN_CRITERION).endswith("the public job post lists roles.")
    assert source_words("The Hacker News post lists a Senior Engineer") == (
        "The public job post lists a Senior Engineer"
    )
    assert source_words("a Hacker News 'Who is hiring' post") == "a public job post"
    assert source_words("Seen on Hacker News") == "Seen in a public listing"
    assert source_words("Y Combinator's job board and Work at a Startup") == (
        "a public listing and a public listing"
    )
    for plain in ("A hacker built a news app", "Press news about hacker spaces", "HNS Ltd"):
        assert source_words(plain) == plain
