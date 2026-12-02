"""The staff API for country rules and the customer's view of them (ADR 0044)."""

from __future__ import annotations

import pytest
from fastapi import FastAPI

from outbound.api.deps import Services
from outbound.domain.entities import CountryPolicy
from outbound.domain.enums import CompanySource, PlatformRole, PolicyRule
from tests.api.conftest import Api, add_user, sign_in

STAFF = "rules-ops@platform.example"
SUPER = "rules-root@platform.example"


@pytest.fixture
def staff(app_and_services: tuple[FastAPI, Services]) -> Api:
    app, _ = app_and_services
    add_user(app, STAFF, platform_role=PlatformRole.ADMIN)
    return sign_in(app, STAFF)


@pytest.fixture
def superadmin(app_and_services: tuple[FastAPI, Services]) -> Api:
    app, _ = app_and_services
    add_user(app, SUPER, platform_role=PlatformRole.SUPERADMIN)
    return sign_in(app, SUPER)


def audited(services: Services, action: str) -> list[dict]:  # type: ignore[type-arg]
    with services.container.identity() as ids:
        return [e for e in ids.audit.recent(limit=500) if e["action"] == action]


def test_only_staff_use_the_routes_and_a_superadmin_only_reads(
    api: Api, staff: Api, superadmin: Api, app_and_services: tuple[FastAPI, Services]
) -> None:
    _, services = app_and_services
    ws = services.workspace_id
    reads = ["/api/admin/country-rules", f"/api/admin/customers/{ws}/country-rules"]
    for path in reads:
        assert api.get(path).status_code == 403
        assert staff.get(path).status_code == 200
        assert superadmin.get(path).status_code == 200
    assert api.put("/api/admin/country-rules/GB", json={"rule": "block"}).status_code == 403


def test_staff_set_a_baseline_the_customer_then_sees_and_cannot_loosen(
    api: Api, staff: Api, app_and_services: tuple[FastAPI, Services]
) -> None:
    _, services = app_and_services
    saved = staff.put("/api/admin/country-rules/gb", json={"rule": "consent_required"})
    assert saved.status_code == 200 and saved.json()["country_code"] == "GB"
    assert [r["country_code"] for r in staff.get("/api/admin/country-rules").json()["rules"]] == [
        "GB"
    ]
    effective = api.get("/api/settings/policies/effective").json()
    gb = next(p for p in effective["items"] if p["country_code"] == "GB")
    assert gb["rule"] == "consent_required" and gb["source"] == "platform"
    # The workspace saves a looser rule: it is kept, but the platform's still applies.
    api.put("/api/settings/policies/GB", json={"rule": "allow"})
    again = api.get("/api/settings/policies/effective").json()
    assert next(p for p in again["items"] if p["country_code"] == "GB")["rule"] == (
        "consent_required"
    )
    assert audited(services, "country_rule_changed")


def test_a_bad_country_or_empty_sources_are_refused(staff: Api) -> None:
    for code in ("ZZ", "GBR", "1A"):
        assert staff.put(
            f"/api/admin/country-rules/{code}", json={"rule": "block"}
        ).status_code in (
            400,
            404,
            422,
        )
    refused = staff.put(
        "/api/admin/country-rules/GB", json={"rule": "allow", "allowed_provenance": []}
    )
    assert refused.status_code in (400, 422)
    assert staff.delete("/api/admin/country-rules/GB").status_code == 404


def test_making_the_rules_mandatory_is_version_checked_and_audited(
    staff: Api, app_and_services: tuple[FastAPI, Services]
) -> None:
    _, services = app_and_services
    version = staff.get("/api/admin/country-rules").json()["version"]
    ok = staff.put("/api/admin/country-rules/forced", json={"forced": True, "version": version})
    assert ok.status_code == 200 and ok.json()["forced"] is True
    stale = staff.put("/api/admin/country-rules/forced", json={"forced": False, "version": version})
    assert stale.status_code == 409
    assert audited(services, "country_rules_forced")[0]["data"]["forced"] is True
    assert staff.get("/api/admin/country-rules").json()["forced"] is True


def test_a_customer_forced_is_refused_a_switch_off_and_can_be_released(
    api: Api, staff: Api, app_and_services: tuple[FastAPI, Services]
) -> None:
    _, services = app_and_services
    base = f"/api/admin/customers/{services.workspace_id}/country-rules"
    forced = staff.put(f"{base}/forced", json={"forced": True})
    assert forced.status_code == 200 and forced.json()["forced"] is True
    off = api.put("/api/settings/workspace", json={"country_policy_enabled": False})
    assert off.status_code in (400, 409, 422)
    assert api.get("/api/settings/policies/effective").json()["forced"] is True
    assert staff.post(f"{base}/release").json() == {"leads": 0}
    assert audited(services, "country_rules_released")


def test_a_rule_for_one_customer_and_the_impact_preview(
    staff: Api, app_and_services: tuple[FastAPI, Services]
) -> None:
    _, services = app_and_services
    base = f"/api/admin/customers/{services.workspace_id}/country-rules"
    with services.container.uow(services.workspace_id) as uow:
        company = uow.companies.create(
            domain="a.co.uk", source=CompanySource.MANUAL, country_code="GB"
        )
        uow.policies.upsert(CountryPolicy("GB", PolicyRule.ALLOW))
        uow.commit()
    put = staff.put(f"{base}/GB", json={"rule": "block"})
    assert put.status_code == 200
    view = staff.get(base).json()
    assert [r["country_code"] for r in view["override"]] == ["GB"]
    impact = staff.get(f"{base}/impact").json()
    assert impact["would_hold"] == 1 and impact["countries"][0]["country_code"] == "GB"
    assert company.id
    everyone = staff.get("/api/admin/country-rules/impact").json()
    assert everyone[0]["workspace_id"] == services.workspace_id
    assert staff.delete(f"{base}/GB").status_code == 204
    assert staff.delete(f"{base}/GB").status_code == 404
