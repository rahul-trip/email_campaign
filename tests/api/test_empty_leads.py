"""Staff empty a workspace's leads to start fresh: every lead and what was found for it goes; the
profile, campaigns and suppressions stay. Never a customer's button."""

from __future__ import annotations

from fastapi import FastAPI

from outbound.api.deps import Services
from outbound.domain.enums import PlatformRole
from tests.api.conftest import Api, add_user, sign_in


def _staff(app: FastAPI) -> Api:
    add_user(app, "staff@outbound.example", platform_role=PlatformRole.ADMIN)
    return sign_in(app, "staff@outbound.example")


def test_staff_empty_every_lead_and_keep_profile_campaign_and_suppressions(
    api: Api, app_and_services: tuple[FastAPI, Services]
) -> None:
    app, services = app_and_services
    for site in ("acme.com", "globex.com"):
        assert api.post("/api/targets", json={"website": site}).status_code < 300
    api.put("/api/settings/sender-profile", json={"legal_name": "Kept Ltd"})
    api.post("/api/settings/suppressions", json={"kind": "domain", "value": "optedout.com"})
    campaigns = api.get("/api/settings/campaigns").json()
    assert api.get("/api/companies").json()["total"] == 2

    staff = _staff(app)
    slug = staff.get(f"/api/admin/customers/{services.workspace_id}").json()["row"]["slug"]
    url = f"/api/admin/customers/{services.workspace_id}/empty-leads"
    assert staff.post(url, json={"confirm": "wrong"}).status_code == 422
    assert api.get("/api/companies").json()["total"] == 2  # nothing happened

    done = staff.post(url, json={"confirm": slug, "note": "fresh start after a new profile"})
    assert done.status_code == 200 and done.json()["companies"] == 2
    assert api.get("/api/companies").json()["total"] == 0
    assert api.get("/api/settings/sender-profile").json()["legal_name"] == "Kept Ltd"
    assert api.get("/api/settings/campaigns").json() == campaigns
    # the opt-out list stays (it keeps only fingerprints, so count it)
    assert len(api.get("/api/settings/suppressions").json()) == 1
    # a lead can be added again afterwards
    assert api.post("/api/targets", json={"website": "acme.com"}).status_code < 300


def test_a_customer_cannot_empty_their_leads(
    api: Api, app_and_services: tuple[FastAPI, Services]
) -> None:
    _, services = app_and_services
    url = f"/api/admin/customers/{services.workspace_id}/empty-leads"
    assert api.post(url, json={"confirm": "x"}).status_code in (401, 403)


def test_it_waits_while_a_run_is_active(
    api: Api, app_and_services: tuple[FastAPI, Services]
) -> None:
    app, services = app_and_services
    api.post("/api/targets", json={"website": "acme.com"})
    assert api.post("/api/runs", json={"limit": 5}).status_code == 202  # queued
    staff = _staff(app)
    slug = staff.get(f"/api/admin/customers/{services.workspace_id}").json()["row"]["slug"]
    refused = staff.post(
        f"/api/admin/customers/{services.workspace_id}/empty-leads", json={"confirm": slug}
    )
    assert refused.status_code == 409 and refused.json()["code"] == "run_active"
