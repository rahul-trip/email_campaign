"""Staff analytics (ADR 0057): who may read it, the filters, the key a call used, no raw keys."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from sqlalchemy import select, update

from outbound.api.deps import Services
from outbound.db.models import ProviderCallRow, WorkspaceRow
from outbound.domain.enums import (
    CallOutcome,
    CompanySource,
    LeadChargePart,
    PlatformRole,
    WorkspaceKind,
)
from outbound.metering.metered import Meter
from outbound.providers.errors import ProviderAuthError
from outbound.providers.keypool import KeyPool
from tests.api.conftest import ADMIN, Api, add_user, sign_in
from tests.db.conftest import make_workspace

STAFF = "ops@platform.example"
RAW_KEY = "not-a-real-key-" + "x" * 12 + "0042"


@pytest.fixture
def staff(app_and_services: tuple[FastAPI, Services]) -> Api:
    app, _ = app_and_services
    add_user(app, STAFF, platform_role=PlatformRole.ADMIN)
    return sign_in(app, STAFF)


@pytest.fixture
def seeker_ws(services: Services) -> str:
    workspace_id = make_workspace(services.container.platform, "seeker")
    with services.container.platform() as p:
        p.session.execute(
            update(WorkspaceRow)
            .where(WorkspaceRow.id == workspace_id)
            .values(kind=WorkspaceKind.JOB_SEEKER)
        )
        p.commit()
    return workspace_id


def call(
    services: Services,
    workspace_id: str,
    provider: str,
    operation: str,
    outcome: CallOutcome,
    *,
    cost: int = 0,
    latency: int | None = 100,
    key_slot: int | None = None,
    detail: dict[str, str] | None = None,
    days_ago: int = 0,
    key_skipped: str | None = None,
    model: str | None = None,
    tokens: tuple[int, int] | None = None,
) -> None:
    with services.container.uow(workspace_id) as uow:
        row_id = uow.calls.record(
            provider=provider, operation=operation, request_hash="h", outcome=outcome,
            cost_micro_usd=cost, latency_ms=latency, key_slot=key_slot, detail=detail,
            key_skipped=key_skipped, model=model,
            tokens_in=tokens[0] if tokens else None, tokens_out=tokens[1] if tokens else None,
        )  # fmt: skip
        if days_ago:
            uow.session.execute(
                update(ProviderCallRow)
                .where(ProviderCallRow.id == row_id)
                .values(created_at=datetime.now(UTC) - timedelta(days=days_ago))
            )
        uow.commit()


@pytest.fixture
def seeded(services: Services, seeker_ws: str) -> str:
    main = services.workspace_id
    call(services, main, "hunter", "find", CallOutcome.HIT, cost=24_500, latency=200, key_slot=1)
    call(services, main, "hunter", "find", CallOutcome.MISS, latency=400, key_slot=2)
    call(services, main, "hunter", "find", CallOutcome.ERROR, latency=900, key_slot=2)
    call(services, main, "hunter", "find", CallOutcome.CACHE_HIT, latency=None)
    call(services, main, "hunter", "find", CallOutcome.BLOCKED_BY_CAP, latency=None)
    call(services, main, "directory", "find", CallOutcome.HIT)
    call(services, main, "millionverifier", "verify", CallOutcome.HIT, cost=3_900,
         detail={"asked": "x", "got": "valid"})  # fmt: skip
    call(services, main, "millionverifier", "verify", CallOutcome.HIT,
         detail={"asked": "x", "got": "catch_all"})  # fmt: skip
    call(services, main, "llm", "complete", CallOutcome.HIT, cost=5_000,
         detail={"asked": "deepseek-v3: write", "got": "120 tokens in, 40 out"})  # fmt: skip
    call(services, seeker_ws, "hunter", "find", CallOutcome.HIT, cost=24_500, key_slot=1)
    call(services, seeker_ws, "hunter", "find", CallOutcome.HIT, cost=24_500, key_slot=1,
         days_ago=40)  # fmt: skip
    return seeker_ws


def get(staff: Api, path: str, **params: object) -> dict[str, Any]:
    response = staff.get(f"/api/admin/analytics/{path}", params=params)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def hunter(body: dict[str, Any]) -> dict[str, Any]:
    return next(t for t in body["totals"] if t["provider"] == "hunter")


def test_staff_only(app_and_services: tuple[FastAPI, Services], staff: Api) -> None:
    app, services = app_and_services
    member = sign_in(app, ADMIN, services.workspace_id)
    for path in ("vendors", "waterfall", "sources", "models", "keys", "costs"):
        assert member.get(f"/api/admin/analytics/{path}").status_code == 403
        assert staff.get(f"/api/admin/analytics/{path}").status_code == 200


def test_vendor_figures_by_outcome(seeded: str, staff: Api) -> None:
    totals = hunter(get(staff, "vendors", days=30))
    assert (totals["calls"], totals["hits"], totals["misses"], totals["errors"]) == (4, 2, 1, 1)
    assert (totals["cache_hits"], totals["blocked"], totals["cost_micro_usd"]) == (1, 1, 49_000)
    assert totals["p95_ms"] == 900
    assert all(row["operation"] != "complete" for row in get(staff, "vendors")["totals"])


def test_days_workspace_and_kind_filters(seeded: str, staff: Api) -> None:
    assert hunter(get(staff, "vendors", days=30))["calls"] == 4
    assert hunter(get(staff, "vendors", days=60))["calls"] == 5  # the 40-day-old call
    assert hunter(get(staff, "vendors", workspace_id=seeded))["calls"] == 1
    assert hunter(get(staff, "vendors", kind="job_seeker"))["calls"] == 1
    assert hunter(get(staff, "vendors", kind="seller"))["calls"] == 3
    assert staff.get("/api/admin/analytics/vendors", params={"days": 400}).status_code == 422


def test_waterfall_sources_and_verifier_outcomes(seeded: str, staff: Api) -> None:
    body = get(staff, "waterfall")
    assert body["found_by"] == {"hunter": 2, "directory": 1}
    assert body["verifier_outcomes"] == {"valid": 1, "catch_all": 1}
    day = body["series"][-1]
    assert day["catch_all_share"] == 0.5
    assert body["verified"] == 1


def test_models_read_the_model_name_and_tokens(seeded: str, staff: Api) -> None:
    total = get(staff, "models")["totals"][0]
    assert (total["model"], total["calls"], total["tokens_in"], total["tokens_out"]) == (
        "deepseek-v3", 1, 120, 40,
    )  # fmt: skip


def test_meter_records_the_key_a_pool_used(services: Services) -> None:
    class Fake:
        name = "hunter"

        def __init__(self, refused: bool = False) -> None:
            self.refused = refused

        def find(self) -> str:
            if self.refused:
                raise ProviderAuthError("hunter", "refused", status_code=401)
            return "ok"

    pool = KeyPool([Fake(True), Fake()], slots=[3, 7])
    meter = Meter(services.container.uow, services.workspace_id, key_slots={"solo": 5})
    meter.call(
        provider="hunter", operation="find", request={"a": 1}, run=pool.find,
        encode=lambda r: {"r": r}, decode=lambda d: d["r"],
    )  # fmt: skip
    meter.call(
        provider="solo", operation="find", request={"a": 1}, run=lambda: "ok",
        encode=lambda r: {"r": r}, decode=lambda d: d["r"],
    )  # fmt: skip
    with services.container.uow(services.workspace_id) as uow:
        rows = uow.session.scalars(select(ProviderCallRow)).all()
    assert {r.provider: r.key_slot for r in rows} == {"hunter": 7, "solo": 5}
    assert {r.provider: r.key_skipped for r in rows} == {"hunter": "3", "solo": None}


def test_keys_show_the_masked_key_and_never_a_raw_one(
    seeded: str, staff: Api, services: Services
) -> None:
    with services.container.platform() as p:
        p.vendor_keys.put("hunter", RAW_KEY, by=None, slot=1)
        p.vendor_keys.put("hunter", RAW_KEY + "-two", by=None, slot=2)
        p.commit()
    response = staff.get("/api/admin/analytics/keys", params={"days": 30})
    assert response.status_code == 200
    assert RAW_KEY not in response.text
    keys = {(k["vendor"], k["slot"]): k for k in response.json()["keys"]}
    assert keys[("hunter", 1)]["total"]["calls"] == 2  # both workspaces' recent calls on slot 1
    assert keys[("hunter", 2)]["total"]["errors"] == 1
    assert keys[("hunter", 1)]["last_used"] is not None


def test_sources_funnel_is_empty_without_candidates(staff: Api) -> None:
    body = get(staff, "sources")
    assert body["totals"] == []
    assert [s["count"] for s in body["funnel"]] == [0, 0, 0, 0]


def test_models_read_the_columns(services: Services, staff: Api) -> None:
    older = {"asked": "other: z", "got": "1 tokens in, 1 out"}
    call(services, services.workspace_id, "llm", "complete", CallOutcome.HIT, cost=1,
         model="qwen-x", tokens=(10, 5), detail=older)  # fmt: skip
    total = get(staff, "models")["totals"][0]
    assert (total["model"], total["tokens_in"], total["tokens_out"]) == ("qwen-x", 10, 5)


def test_a_key_refusal_trend_not_counts(services: Services, staff: Api) -> None:
    main = services.workspace_id
    with services.container.platform() as p:
        p.vendor_keys.put("hunter", RAW_KEY, by=None, slot=1)
        p.commit()
    call(services, main, "hunter", "find", CallOutcome.HIT, key_slot=1, days_ago=2)
    call(
        services, main, "hunter", "find", CallOutcome.ERROR, key_slot=1, key_skipped="1", days_ago=1
    )
    call(services, main, "hunter", "find", CallOutcome.ERROR, key_slot=1, key_skipped="1")
    key = get(staff, "keys", days=5)["keys"][0]
    assert [d["status"] for d in key["daily_status"]][-3:] == ["working", "refusing", "refusing"]
    assert key["refusing_since"] is not None and key["working_since"] is None
    call(services, main, "hunter", "find", CallOutcome.HIT, key_slot=1)
    key = get(staff, "keys", days=5)["keys"][0]
    assert key["daily_status"][-1]["status"] == "working"
    assert key["refusing_since"] is None and key["working_since"] is not None


def test_a_provider_is_never_counted_as_a_model(services: Services, staff: Api) -> None:
    """9 Dec 2026: "anthropic" showed as a model beside the model it serves. A discard marker
    (an unusable reply, never replayed) is not a call; a row naming no model goes to its
    provider's one model."""
    ws = services.workspace_id
    for _ in range(3):
        call(services, ws, "anthropic", "complete", CallOutcome.HIT, cost=10,
             detail={"asked": "claude-sonnet-5-5: hi", "got": "1 tokens in, 2 out"})  # fmt: skip
    call(services, ws, "anthropic", "complete", CallOutcome.MISS, latency=None)  # discard marker
    call(services, ws, "anthropic", "complete", CallOutcome.HIT, cost=10)  # detail erased
    body = get(staff, "models")
    assert [(t["model"], t["provider"], t["calls"]) for t in body["totals"]] == [
        ("claude-sonnet-5-5", "anthropic", 4)
    ]


def test_two_models_of_one_provider_keep_an_unnamed_row_apart(
    services: Services, staff: Api
) -> None:
    ws = services.workspace_id
    call(services, ws, "openai_compatible", "complete", CallOutcome.HIT, model="m-a")
    call(services, ws, "openai_compatible", "complete", CallOutcome.HIT, model="m-b")
    call(services, ws, "openai_compatible", "complete", CallOutcome.HIT)
    models = {t["model"] for t in get(staff, "models")["totals"]}
    assert models == {"m-a", "m-b", "openai_compatible (model not recorded)"}


def _in_lead(services: Services, workspace_id: str, company_id: str) -> None:
    """Give every call of the workspace a lead, as calls inside a lead's run have."""
    with services.container.uow(workspace_id) as uow:
        uow.session.execute(
            update(ProviderCallRow)
            .where(ProviderCallRow.workspace_id == workspace_id)
            .values(company_id=company_id)
        )
        uow.commit()


def _lead(services: Services) -> str:
    with services.container.uow(services.workspace_id) as uow:
        made = uow.companies.create(domain="acme.example", source=CompanySource.MANUAL)
        uow.commit()
    return made.id


@pytest.fixture
def costed(services: Services, seeker_ws: str) -> str:
    main = services.workspace_id
    call(services, main, "hunter", "find", CallOutcome.HIT, cost=24_500)
    call(services, main, "hunter", "find", CallOutcome.CACHE_HIT, latency=None)
    call(services, main, "anthropic", "complete", CallOutcome.HIT, cost=10_000,
         tokens=(100, 50))  # fmt: skip
    call(services, main, "anthropic", "complete", CallOutcome.HIT, tokens=(200, 20))  # no price
    lead = _lead(services)
    _in_lead(services, main, lead)
    call(services, main, "exa", "search", CallOutcome.HIT, cost=7_000)  # outside any lead
    call(services, seeker_ws, "tavily", "search", CallOutcome.HIT, cost=3_000)
    with services.container.uow(main) as uow:
        uow.lead_charges.charge(lead, LeadChargePart.RESEARCHED)
        uow.lead_charges.charge(lead, LeadChargePart.REACHED)
        uow.commit()
    return seeker_ws


def test_costs_split_models_from_vendors_and_leads_from_outside(
    costed: str, services: Services, staff: Api
) -> None:
    body = get(staff, "costs", days=30)
    assert (body["model_micro_usd"], body["vendor_micro_usd"]) == (10_000, 34_500)
    assert body["total_micro_usd"] == 44_500
    assert body["outside_leads_micro_usd"] == 7_000 + 3_000
    assert (body["leads_researched"], body["leads_reached"]) == (1, 1)
    assert body["per_researched_micro_usd"] == 44_500
    assert body["credits_milli"] > 0
    rate = body["credit_value_micro_usd"]
    assert body["list_value_micro_usd"] == body["credits_milli"] * rate // 1000
    by = {t["provider"]: t for t in body["providers"]}
    assert (by["hunter"]["paid_calls"], by["hunter"]["cache_hits"]) == (1, 1)
    assert by["anthropic"]["is_model"] and not by["hunter"]["is_model"]


def test_costs_count_model_calls_with_no_price(costed: str, staff: Api) -> None:
    body = get(staff, "costs")
    assert (body["unpriced_model_calls"], body["unpriced_model_tokens"]) == (1, 220)


def test_costs_per_workspace_and_filter(costed: str, services: Services, staff: Api) -> None:
    body = get(staff, "costs")
    rows = {r["workspace_id"]: r for r in body["workspaces"]}
    main = rows[services.workspace_id]
    assert (main["model_micro_usd"], main["vendor_micro_usd"], main["researched"]) == (
        10_000, 31_500, 1
    )  # fmt: skip
    assert main["per_lead_micro_usd"] == 41_500
    assert rows[costed]["per_lead_micro_usd"] is None
    only = get(staff, "costs", workspace_id=costed)
    assert [r["workspace_id"] for r in only["workspaces"]] == [costed]
    assert only["total_micro_usd"] == 3_000
    assert get(staff, "costs", kind="job_seeker")["total_micro_usd"] == 3_000
