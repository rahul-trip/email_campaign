"""The engine's Start and Stop: admins in their workspace, staff in any, members never."""

from __future__ import annotations

from fastapi import FastAPI

from outbound.api.deps import Services
from outbound.domain.enums import MembershipRole, PlatformRole
from tests.api.conftest import Api, add_user, sign_in


def test_an_admin_stops_and_starts_the_engine_and_can_still_run_by_hand(
    api: Api, app_and_services: tuple[FastAPI, Services]
) -> None:
    assert api.get("/api/engine").json()["running"] is True
    stopped = api.post("/api/engine/stop")
    assert stopped.status_code == 200 and stopped.json()["stopped_by"] == "workspace"
    assert api.get("/api/runs/auto-discovery").json()["reason"] == "engine_stopped"
    assert api.post("/api/runs", json={"limit": 5}).status_code == 202
    assert api.post("/api/engine/start").json()["running"] is True


def test_a_member_cannot_stop_or_start_it(app_and_services: tuple[FastAPI, Services]) -> None:
    app, services = app_and_services
    add_user(app, "member@customer.example", services.workspace_id, MembershipRole.MEMBER)
    member = sign_in(app, "member@customer.example", services.workspace_id)
    assert member.get("/api/engine").status_code == 200
    assert member.post("/api/engine/stop").status_code == 403


def test_staff_stop_any_workspace_and_only_staff_lift_it(
    api: Api, app_and_services: tuple[FastAPI, Services]
) -> None:
    app, services = app_and_services
    add_user(app, "staff@outbound.example", platform_role=PlatformRole.ADMIN)
    staff = sign_in(app, "staff@outbound.example")
    base = f"/api/admin/customers/{services.workspace_id}/engine"
    held = staff.post(base, json={"running": False, "note": "runaway spend"})
    assert held.status_code == 200 and held.json()["row"]["engine_stop"] == "platform"
    refused = api.post("/api/engine/start")
    assert refused.status_code == 409 and refused.json()["code"] == "engine_stopped_by_platform"
    assert api.post("/api/runs", json={"limit": 5}).status_code == 202  # by hand still works
    assert staff.post(base, json={"running": True}).json()["row"]["engine_stop"] is None
    assert api.get("/api/engine").json()["running"] is True


def test_staff_reopen_a_workspaces_setup_and_a_member_cannot(
    api: Api, app_and_services: tuple[FastAPI, Services]
) -> None:
    app, services = app_and_services
    add_user(app, "staff@outbound.example", platform_role=PlatformRole.ADMIN)
    staff = sign_in(app, "staff@outbound.example")
    url = f"/api/admin/customers/{services.workspace_id}/reopen-setup"
    assert api.post(url, json={}).status_code in (401, 403)
    assert staff.post(url, json={"note": "asked by email"}).status_code == 200
    assert services.setup.reopened() is True
    assert staff.post("/api/admin/customers/missing/reopen-setup", json={}).status_code == 404
