"""Staff change a customer's "Stop while Review holds" setting; its admins still can too."""

from __future__ import annotations

from fastapi import FastAPI

from outbound.api.deps import Services
from outbound.domain.enums import PlatformRole
from tests.api.conftest import Api, add_user, sign_in


def test_staff_and_the_workspace_edit_the_same_limit(
    api: Api, app_and_services: tuple[FastAPI, Services]
) -> None:
    app, services = app_and_services
    add_user(app, "staff@outbound.example", platform_role=PlatformRole.ADMIN)
    staff = sign_in(app, "staff@outbound.example")
    customer = f"/api/admin/customers/{services.workspace_id}"
    assert staff.get(customer).json()["row"]["review_limit"] == 50  # never set: the default
    before = api.get("/api/settings/workspace").json()

    changed = staff.put(f"{customer}/review-limit", json={"limit": 120, "note": "big team"})
    assert changed.status_code == 200 and changed.json()["row"]["review_limit"] == 120
    assert api.get("/api/runs/auto-discovery").json()["review_limit"] == 120
    after = api.get("/api/settings/workspace").json()
    assert after == {**before, "auto_discovery_review_limit": 120}  # nothing else changed

    api.put("/api/settings/workspace", json={"auto_discovery_review_limit": 30})
    assert staff.get(customer).json()["row"]["review_limit"] == 30
    assert "review_limit_changed" in staff.get("/api/admin/audit").text


def test_the_limit_is_checked_and_only_staff_may_use_the_route(
    api: Api, app_and_services: tuple[FastAPI, Services]
) -> None:
    app, services = app_and_services
    add_user(app, "staff@outbound.example", platform_role=PlatformRole.ADMIN)
    staff = sign_in(app, "staff@outbound.example")
    url = f"/api/admin/customers/{services.workspace_id}/review-limit"
    for bad in (0, 501):
        assert staff.put(url, json={"limit": bad}).status_code == 422
    assert staff.put("/api/admin/customers/nope/review-limit", json={"limit": 9}).status_code == 404
    assert api.put(url, json={"limit": 9}).status_code in (403, 404)
