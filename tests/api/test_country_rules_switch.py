"""Staff switch country rules on or off, for everyone or one customer (ADR 0044)."""

from __future__ import annotations

from fastapi import FastAPI

from outbound.api.deps import Services
from outbound.domain.enums import PlatformRole
from tests.api.conftest import Api, add_user, sign_in


def test_staff_switch_the_rules_for_one_customer_and_for_everyone(
    api: Api, app_and_services: tuple[FastAPI, Services]
) -> None:
    app, services = app_and_services
    add_user(app, "staff@outbound.example", platform_role=PlatformRole.ADMIN)
    staff = sign_in(app, "staff@outbound.example")
    base = f"/api/admin/customers/{services.workspace_id}/country-rules"

    def state() -> str:
        return str(api.get("/api/settings/workspace").json()["country_rules"])

    assert state() == "on"  # the tests' workspace has them on
    off = staff.put(base, json={"choice": "off", "note": "asked by phone"})
    assert off.status_code == 200 and off.json()["row"]["country_rules"] == "off"
    assert state() == "off_by_platform"
    follow = staff.put(base, json={"choice": None})
    assert follow.status_code == 200 and follow.json()["row"]["country_rules"] is None
    assert state() == "off_by_platform"  # the platform default

    settings = staff.get("/api/admin/settings").json()
    assert settings["country_rules_enabled"] is False
    body = {"version": settings["version"], "country_rules_enabled": True}
    assert staff.patch("/api/admin/settings", json=body).json()["country_rules_enabled"] is True
    assert state() == "on"
    own = api.put("/api/settings/workspace", json={"country_policy_enabled": False}).json()
    assert own["country_rules"] == "off_by_workspace"

    audit = staff.get("/api/admin/audit").json()
    entries = audit["items"] if isinstance(audit, dict) else audit
    assert sum("country_rules_switched" in str(e) for e in entries) == 2


def test_a_workspace_admin_cannot_use_the_staff_switch(
    api: Api, app_and_services: tuple[FastAPI, Services]
) -> None:
    base = f"/api/admin/customers/{app_and_services[1].workspace_id}/country-rules"
    assert api.put(base, json={"choice": "off"}).status_code in (403, 404)
    # Nor can they slip the state in with their own settings: it is not a field they can send.
    assert api.put("/api/settings/workspace", json={"country_rules": "on"}).status_code == 422
