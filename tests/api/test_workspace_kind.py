"""Workspace kinds over the API (phase 6j): a seller unless asked for a job seeker, fixed when
made, and each route refuses a kind it does not know."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from outbound.api.deps import Services
from outbound.db.platform import PlatformUnitOfWorkFactory
from outbound.domain.enums import PlatformRole, WorkspaceKind
from tests.api.conftest import HEADERS, Api, add_user, sign_in

STAFF = "staff@platform.example"
WAITING = "waiting@elsewhere.example"


@pytest.fixture
def staff(app_and_services: tuple[FastAPI, Services]) -> Api:
    app, _ = app_and_services
    add_user(app, STAFF, platform_role=PlatformRole.ADMIN)
    return sign_in(app, STAFF)


def my_kinds(client: Api) -> dict[str, str]:
    """Each workspace the signed-in person is in, with its kind."""
    return {w["id"]: w["kind"] for w in client.get("/api/auth/me").json()["workspaces"]}


def workspace_count(platform: PlatformUnitOfWorkFactory) -> int:
    with platform() as p:
        return len(p.workspaces.all())


def audit_data(staff: Api, workspace_id: str, action: str) -> list[dict[str, Any]]:
    rows = staff.get(
        "/api/admin/audit", params={"workspace_id": workspace_id, "action": action}
    ).json()
    return [{k: v for k, v in row["data"].items() if k != "request_id"} for row in rows]


# ------------------------------------------------------------------ making a workspace


def test_a_workspace_made_without_a_kind_is_a_seller(api: Api) -> None:
    made = api.post("/api/me/workspaces", json={"name": "Acme Ltd"})
    assert made.status_code == 201
    assert made.json()["kind"] == "seller"
    assert my_kinds(api)[made.json()["id"]] == "seller"


def test_a_workspace_made_as_a_job_seeker_says_so(api: Api) -> None:
    made = api.post("/api/me/workspaces", json={"name": "Jo Jobs", "kind": "job_seeker"})
    assert made.status_code == 201
    assert made.json()["kind"] == "job_seeker"
    assert my_kinds(api)[made.json()["id"]] == "job_seeker"


@pytest.mark.parametrize("route", ["me", "customer", "approve"])
def test_an_unknown_kind_is_refused_by_each_route_and_makes_nothing(
    route: str,
    api: Api,
    staff: Api,
    app_and_services: tuple[FastAPI, Services],
    platform: PlatformUnitOfWorkFactory,
) -> None:
    app, _ = app_and_services
    before = workspace_count(platform)
    if route == "me":
        response = api.post("/api/me/workspaces", json={"name": "Acme Ltd", "kind": "recruiter"})
    elif route == "customer":
        response = staff.post(
            "/api/admin/customers",
            json={"name": "Acme Ltd", "admin_email": "owner@acme.example", "kind": "recruiter"},
        )
    else:
        user_id = add_user(app, WAITING)
        response = staff.post(
            f"/api/admin/workspace-requests/{user_id}/approve",
            json={"name": "Acme Ltd", "kind": "recruiter"},
        )
    assert response.status_code == 422
    assert workspace_count(platform) == before


def test_a_blank_name_is_refused_with_the_words_for_the_kind(api: Api) -> None:
    seller = api.post("/api/me/workspaces", json={"name": "   ", "kind": "seller"})
    assert seller.status_code == 422
    assert seller.json()["detail"] == "Give the company's name."
    seeker = api.post("/api/me/workspaces", json={"name": "   ", "kind": "job_seeker"})
    assert seeker.status_code == 422
    assert seeker.json()["detail"] == "Give your name."


# ------------------------------------------------------------------ staff making customers


def test_staff_make_a_seller_unless_they_ask_for_a_job_seeker(
    staff: Api, services: Services
) -> None:
    seller = staff.post(
        "/api/admin/customers", json={"name": "Seller Co", "admin_email": "a@seller.example"}
    )
    seeker = staff.post(
        "/api/admin/customers",
        json={"name": "Jo Jobs", "admin_email": "b@jobs.example", "kind": "job_seeker"},
    )
    assert seller.status_code == 201 and seeker.status_code == 201
    for made, kind in ((seller, "seller"), (seeker, "job_seeker")):
        wid = made.json()["workspace_id"]
        assert staff.get(f"/api/admin/customers/{wid}").json()["row"]["kind"] == kind
        listed = {row["id"]: row["kind"] for row in staff.get("/api/admin/customers").json()}
        assert listed[wid] == kind


def test_the_customer_list_filters_by_kind(staff: Api, services: Services) -> None:
    seller_id = staff.post(
        "/api/admin/customers", json={"name": "Seller Co", "admin_email": "a@seller.example"}
    ).json()["workspace_id"]
    job_id = staff.post(
        "/api/admin/customers",
        json={"name": "Jo Jobs", "admin_email": "b@jobs.example", "kind": "job_seeker"},
    ).json()["workspace_id"]

    def ids(query: str = "") -> set[str]:
        response = staff.get(f"/api/admin/customers{query}")
        return {row["id"] for row in response.json()}

    everyone = {services.workspace_id, seller_id, job_id}
    assert ids() == everyone
    assert ids("?kind=seller") == {services.workspace_id, seller_id}
    assert ids("?kind=job_seeker") == {job_id}
    assert staff.get("/api/admin/customers?kind=recruiter").status_code == 422
    assert ids("?kind=job_seeker&q=Seller Co") == set()


@pytest.mark.parametrize(
    ("body", "kind"),
    [
        ({"name": "Jo Jobs", "kind": "job_seeker"}, "job_seeker"),
        ({"name": "Acme Ltd"}, "seller"),
    ],
    ids=["job_seeker", "seller_by_default"],
)
def test_staff_approve_a_request_for_a_workspace_of_the_right_kind(
    body: dict[str, str],
    kind: str,
    app_and_services: tuple[FastAPI, Services],
    staff: Api,
) -> None:
    app, _ = app_and_services
    user_id = add_user(app, WAITING)
    made = staff.post(f"/api/admin/workspace-requests/{user_id}/approve", json=body)
    assert made.status_code == 201, made.text

    person = sign_in(app, WAITING)
    mine = person.get("/api/auth/me").json()["workspaces"]
    assert [(w["name"], w["role"], w["kind"]) for w in mine] == [(body["name"], "admin", kind)]


# ------------------------------------------------------------------ audit


def test_a_seller_audit_entry_records_only_the_name(staff: Api, api: Api) -> None:
    made = api.post("/api/me/workspaces", json={"name": "Acme Ltd"}).json()["id"]
    assert audit_data(staff, made, "workspace_created") == [{"name": "Acme Ltd"}]
    customer = staff.post(
        "/api/admin/customers", json={"name": "Seller Co", "admin_email": "a@seller.example"}
    ).json()["workspace_id"]
    assert audit_data(staff, customer, "customer_created") == [{"name": "Seller Co"}]


def test_a_job_seeker_audit_entry_also_records_the_kind(staff: Api, api: Api) -> None:
    made = api.post("/api/me/workspaces", json={"name": "Jo Jobs", "kind": "job_seeker"}).json()
    assert audit_data(staff, made["id"], "workspace_created") == [
        {"name": "Jo Jobs", "kind": "job_seeker"}
    ]
    customer = staff.post(
        "/api/admin/customers",
        json={"name": "Jo Two", "admin_email": "c@jobs.example", "kind": "job_seeker"},
    ).json()["workspace_id"]
    assert audit_data(staff, customer, "customer_created") == [
        {"name": "Jo Two", "kind": "job_seeker"}
    ]


# ------------------------------------------------------------------ the kind is fixed


def test_a_workspace_kind_cannot_be_changed_in_its_settings(
    api: Api, services: Services, platform: PlatformUnitOfWorkFactory
) -> None:
    changed = api.put("/api/settings/workspace", json={"kind": "job_seeker"})
    assert changed.status_code == 422
    assert my_kinds(api)[services.workspace_id] == "seller"
    with platform() as p:
        stored = p.workspaces.get(services.workspace_id)
    assert stored is not None and stored.kind is WorkspaceKind.SELLER


# ------------------------------------------------------------------ who may do it


def test_someone_who_is_not_staff_cannot_make_a_customer_of_any_kind(
    api: Api, platform: PlatformUnitOfWorkFactory
) -> None:
    before = workspace_count(platform)
    refused = api.post(
        "/api/admin/customers",
        json={"name": "Jo Jobs", "admin_email": "b@jobs.example", "kind": "job_seeker"},
    )
    assert refused.status_code == 403
    assert workspace_count(platform) == before


def test_a_signed_out_client_cannot_make_a_workspace(anonymous: TestClient) -> None:
    response = anonymous.post(
        "/api/me/workspaces", json={"name": "Jo Jobs", "kind": "job_seeker"}, headers=HEADERS
    )
    assert response.status_code == 401


# ------------------------------------------------------------------ isolation


def test_a_job_seeker_workspace_is_not_shared_with_anyone_else(
    app_and_services: tuple[FastAPI, Services], services: Services
) -> None:
    app, _ = app_and_services
    add_user(app, WAITING)
    person = sign_in(app, WAITING)
    made = person.post("/api/me/workspaces", json={"name": "Jo Jobs", "kind": "job_seeker"})
    assert made.status_code == 201
    assert my_kinds(person) == {made.json()["id"]: "job_seeker"}

    admin = sign_in(app, "admin@customer.example")
    assert made.json()["id"] not in my_kinds(admin)

    peeked = person.get(
        "/api/settings/workspace", headers={"X-Workspace-Id": services.workspace_id}
    )
    assert peeked.status_code == 403, peeked.text
