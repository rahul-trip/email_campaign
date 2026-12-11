"""The admin console API (Phase 6d): who may use it, what it changes, and that every change is
recorded. The customer's side of each change is checked through the customer's own API."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, event

from outbound.api.deps import Services
from outbound.domain.enums import (
    CallOutcome,
    CandidateVerdict,
    MembershipRole,
    PlatformRole,
    RunKind,
)
from outbound.services.admin import AdminService, playbook_stage
from tests.api.conftest import ADMIN, Api, add_user, sign_in

STAFF = "ops@platform.example"
SUPER = "root@platform.example"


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


@pytest.fixture
def free(app_and_services: tuple[FastAPI, Services]) -> Services:
    _, services = app_and_services
    with services.container.platform() as p:
        p.plans.set_plan(
            services.workspace_id, "free", started_at=datetime.now(UTC) - timedelta(days=1),
            access_until=datetime.now(UTC) + timedelta(days=29),
        )  # fmt: skip
        p.commit()
    return services


def use(services: Services, credits: int) -> None:
    """Calls in the test workspace that used ``credits`` AI credits."""
    with services.container.uow(services.workspace_id) as uow:
        uow.calls.record(
            provider="hunter", operation="find", request_hash="h", outcome=CallOutcome.HIT,
            cost_micro_usd=credits * 10_000, credits_milli=credits * 1000,
        )  # fmt: skip
        uow.commit()


def no_credits(staff: Api, services: Services) -> None:
    staff.put(
        f"/api/admin/customers/{services.workspace_id}/overrides",
        json={"key": "monthly_credits", "value": 0},
    )


def audited(services: Services, action: str, workspace_id: str | None = None) -> list[dict]:  # type: ignore[type-arg]
    with services.container.identity() as ids:
        return [
            e
            for e in ids.audit.recent(workspace_id=workspace_id, limit=500)
            if e["action"] == action
        ]


# ------------------------------------------------------------------ who may use it


def test_only_platform_staff_use_the_console(
    api: Api, staff: Api, free: Services, app_and_services: tuple[FastAPI, Services]
) -> None:
    app, _ = app_and_services
    base = "/api/admin"
    paths = [
        f"{base}/{name}"
        for name in ("overview", "customers", "users", "plans", "settings", "audit")
    ]
    paths.append(f"{base}/customers/{free.workspace_id}")
    anonymous = TestClient(app)
    for path in paths:
        assert anonymous.get(path).status_code == 401
        assert api.get(path).status_code == 403  # a workspace admin is not platform staff
        assert staff.get(path).status_code == 200
    forbidden = api.patch(
        f"/api/admin/customers/{free.workspace_id}/status", json={"status": "paused"}
    )
    assert forbidden.status_code == 403


# ------------------------------------------------------------------ overview and customers


def test_the_overview_and_customer_list_show_use_without_any_lead_content(
    api: Api, staff: Api, free: Services
) -> None:
    for n in range(7):
        api.post("/api/targets", json={"website": f"lead{n}.com", "country": "UK"})
    use(free, 90)
    overview = staff.get("/api/admin/overview").json()
    assert overview["customers"] >= 1 and overview["leads_added"] == 7 and overview["waiting"] == 0
    assert overview["credits_milli"] >= 90_000 and overview["credits_by_provider"]["hunter"]
    assert overview["cost_micro_usd"] >= 900_000  # staff also see what the calls cost in dollars
    [row] = [c for c in staff.get("/api/admin/customers").json() if c["id"] == free.workspace_id]
    credits = row["credits"]
    assert (credits["plan_monthly"], credits["used_milli"], credits["remaining_milli"]) == (
        100,
        90_000,
        10_000,
    )
    assert row["cost_micro_usd"] == 900_000
    assert row["plan_code"] == "free" and row["access"] == "full" and row["near_limit"] is True
    text = str(staff.get(f"/api/admin/customers/{free.workspace_id}").json())
    assert "lead0.com" not in text  # counts and settings, never the leads themselves


def test_customers_can_be_searched_and_filtered(staff: Api, free: Services) -> None:
    assert [c["id"] for c in staff.get("/api/admin/customers?q=zzz-nothing").json()] == []
    assert free.workspace_id in [
        c["id"] for c in staff.get("/api/admin/customers?plan=free").json()
    ]
    assert staff.get("/api/admin/customers?access=read_only").json() == []
    assert free.workspace_id not in [
        c["id"] for c in staff.get("/api/admin/customers?waiting=true").json()
    ]


# ------------------------------------------------------------------ the gate: limit, grant, resume


def test_a_lead_added_with_no_credits_waits_and_a_grant_with_resume_now_adds_it(
    api: Api, staff: Api, free: Services
) -> None:
    no_credits(staff, free)
    api.post("/api/targets", json={"website": "sixth.com", "country": "UK"})
    assert api.get("/api/usage").json()["waiting_rows"] == 1

    granted = staff.post(
        f"/api/admin/customers/{free.workspace_id}/grants",
        json={"amount": 4, "note": "pilot week"},  # a lead needs 4 to start (ADR 0045)
    )
    assert granted.status_code == 201
    body = granted.json()
    assert (body["grant"]["amount"], body["grant"]["step"]) == (4, None)
    assert (body["resumed_rows"], body["resumed_leads"]) == (1, 0)
    assert api.get("/api/usage").json()["waiting_rows"] == 0
    assert api.get("/api/companies?q=sixth.com").json()["total"] == 1
    [entry] = audited(free, "credits_granted", free.workspace_id)
    assert entry["note"] == "pilot week" and entry["data"]["amount"] == 4


def test_a_grant_without_resume_now_leaves_waiting_work_for_the_tick(
    api: Api, staff: Api, free: Services
) -> None:
    no_credits(staff, free)
    api.post("/api/targets", json={"website": "lead0.com", "country": "UK"})
    made = staff.post(
        f"/api/admin/customers/{free.workspace_id}/grants",
        json={"amount": 4, "resume_now": False},
    ).json()
    assert made["resumed_rows"] == 0 and api.get("/api/usage").json()["waiting_rows"] == 1
    assert staff.post(f"/api/admin/customers/{free.workspace_id}/resume").status_code == 200
    assert api.get("/api/usage").json()["waiting_rows"] == 0


def test_a_grant_is_validated_and_can_be_withdrawn(api: Api, staff: Api, free: Services) -> None:
    base = f"/api/admin/customers/{free.workspace_id}"
    assert staff.post(f"{base}/grants", json={"amount": 0}).status_code == 422
    assert staff.post(f"{base}/grants", json={"step": "manual", "amount": 2}).status_code == 422
    past = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    expired = staff.post(f"{base}/grants", json={"amount": 2, "expires_at": past})
    assert expired.status_code == 422
    made = staff.post(f"{base}/grants", json={"amount": 400}).json()["grant"]
    assert api.get("/api/usage").json()["credits"]["granted"] == 400
    detail = staff.delete(f"{base}/grants/{made['id']}").json()
    assert detail["grants"][0]["revoked_at"] is not None
    assert api.get("/api/usage").json()["credits"]["granted"] == 0
    assert staff.delete(f"{base}/grants/not-a-grant").status_code == 404
    assert len(audited(free, "grant_revoked", free.workspace_id)) == 1


def test_overrides_change_the_monthly_credits_at_once_and_unlimited_is_a_value(
    api: Api, staff: Api, free: Services
) -> None:
    base = f"/api/admin/customers/{free.workspace_id}"
    staff.put(f"{base}/overrides", json={"key": "monthly_credits", "value": 2000, "note": "agreed"})
    credits = api.get("/api/usage").json()["credits"]
    assert (credits["monthly"], credits["remaining_milli"]) == (2000, 2_000_000)
    detail = staff.put(f"{base}/overrides", json={"key": "seats", "value": None}).json()
    assert api.get("/api/usage").json()["seats"] is None
    ids = {o["key"]: o["id"] for o in detail["overrides"]}
    staff.delete(f"{base}/overrides/{ids['monthly_credits']}")
    assert api.get("/api/usage").json()["credits"]["monthly"] == 100
    for old in ("limit.manual", "limit.nonsense"):  # per-step limits are gone
        assert staff.put(f"{base}/overrides", json={"key": old, "value": 1}).status_code == 422
    assert staff.put(f"{base}/overrides", json={"key": "seats", "value": -1}).status_code == 422
    assert len(audited(free, "override_set", free.workspace_id)) == 2


# ------------------------------------------------------------------ plan, access and status


def test_changing_the_plan_is_audited_and_unknown_plans_are_refused(
    staff: Api, free: Services
) -> None:
    base = f"/api/admin/customers/{free.workspace_id}"
    assert staff.patch(f"{base}/plan", json={"plan": "nope"}).status_code == 422
    assert (
        staff.patch(f"{base}/plan", json={"plan": "unlimited", "note": "friend"}).status_code == 200
    )
    [entry] = audited(free, "plan_changed", free.workspace_id)
    assert {k: v for k, v in entry["data"].items() if k != "request_id"} == {
        "from": "free",
        "to": "unlimited",
    } and entry["note"] == "friend"


def test_extending_access_reopens_a_read_only_workspace_at_once(
    api: Api, staff: Api, free: Services
) -> None:
    base = f"/api/admin/customers/{free.workspace_id}"
    with free.container.platform() as p:
        p.plans.set_access_until(free.workspace_id, datetime.now(UTC) - timedelta(days=2))
        p.commit()
    assert api.post("/api/targets", json={"website": "late.com"}).json()["code"] == "access_ended"
    assert staff.get("/api/admin/customers").json()[0]["access"] in ("read_only", "full")
    assert staff.post(f"{base}/access", json={}).status_code == 422  # say how long
    reopened = staff.post(f"{base}/access", json={"days": 14, "note": "pilot"})
    assert reopened.status_code == 200 and reopened.json()["row"]["access"] == "full"
    assert (
        api.post("/api/targets", json={"website": "late.com", "country": "UK"}).status_code == 200
    )
    assert staff.post(f"{base}/access", json={"until": "2020-01-01T00:00:00Z"}).status_code == 422
    assert len(audited(free, "access_extended", free.workspace_id)) == 1


def test_a_suspended_customer_is_locked_out_and_can_be_reopened(
    api: Api, staff: Api, free: Services
) -> None:
    base = f"/api/admin/customers/{free.workspace_id}"
    assert (
        staff.patch(f"{base}/status", json={"status": "suspended", "note": "unpaid"}).status_code
        == 200
    )
    assert api.get("/api/companies").status_code in (
        401,
        403,
    )  # sessions ended; the workspace is closed
    again = TestClient(api.app)
    again.post(
        "/api/auth/login",
        json={"email": ADMIN, "password": "Plum kettle orbit 7 lantern!"},
        headers={"X-Requested-With": "outbound"},
    )
    assert (
        again.get("/api/companies", headers={"X-Workspace-Id": free.workspace_id}).status_code
        == 403
    )
    assert staff.patch(f"{base}/status", json={"status": "active"}).status_code == 200
    assert sign_in(api.app, ADMIN).get("/api/companies").status_code == 200  # type: ignore[arg-type]
    assert staff.patch(f"{base}/status", json={"status": "deleted"}).status_code == 422


def test_the_workspace_is_checked_while_signing_in_not_in_a_transaction_of_its_own(
    api: Api, free: Services
) -> None:
    """Each transaction costs several round trips to a remote database, so a request that names
    its workspace asks whether it is closed in the sign-in transaction: sign-in, then the
    page's own work, and nothing else."""
    checkouts: list[int] = []

    def counted(*_: object) -> None:
        checkouts.append(1)

    engine = free.container.engine
    event.listen(engine, "checkout", counted)
    try:
        assert api.get("/api/status").status_code == 200
    finally:
        event.remove(engine, "checkout", counted)
    assert len(checkouts) == 2


def test_a_closed_workspace_is_refused_with_or_without_the_workspace_header(
    api: Api, staff: Api, superadmin: Api, free: Services
) -> None:
    base = f"/api/admin/customers/{free.workspace_id}"
    staff.patch(f"{base}/status", json={"status": "suspended", "note": "unpaid"})
    login = {"email": ADMIN, "password": "Plum kettle orbit 7 lantern!"}
    for named in (True, False):
        again = TestClient(api.app)
        again.post("/api/auth/login", json=login, headers={"X-Requested-With": "outbound"})
        headers = {"X-Workspace-Id": free.workspace_id} if named else {}
        refused = again.get("/api/companies", headers=headers)
        assert refused.status_code == 403 and refused.json()["code"] == "workspace_closed"
    # A superadmin may still look into it, read-only; an unknown workspace is still not found.
    seen = superadmin.client.get("/api/companies", headers={"X-Workspace-Id": free.workspace_id})
    assert seen.status_code == 200
    unknown = superadmin.client.get("/api/companies", headers={"X-Workspace-Id": "no-such-id"})
    assert unknown.status_code == 404


def test_a_paused_engine_is_shown_to_the_customer_and_stops_runs(
    api: Api, staff: Api, free: Services
) -> None:
    base = f"/api/admin/customers/{free.workspace_id}"
    staff.patch(f"{base}/status", json={"status": "paused"})
    usage = api.get("/api/usage").json()
    assert usage["access"] == "full" and usage["engine"] is False
    staff.patch(f"{base}/status", json={"status": "active"})
    assert api.get("/api/usage").json()["engine"] is True


# ------------------------------------------------------------------ credit requests


def test_a_request_for_credits_is_open_until_a_grant_or_a_dismissal(
    api: Api, staff: Api, free: Services
) -> None:
    api.post("/api/usage/request-credits", json={"amount": 500, "note": "need more"})
    overview = staff.get("/api/admin/overview").json()
    assert [(a["kind"], a["workspace_id"]) for a in overview["attention"]] == [
        ("credit_request", free.workspace_id)
    ]
    assert (
        staff.get(f"/api/admin/customers/{free.workspace_id}").json()["requests"][0]["note"]
        == "need more"
    )
    staff.post(f"/api/admin/customers/{free.workspace_id}/grants", json={"amount": 500})
    assert staff.get("/api/admin/overview").json()["attention"] == []  # answered by the grant
    api.post("/api/usage/request-credits", json={"note": "again"})
    assert len(staff.get("/api/admin/overview").json()["attention"]) == 1
    staff.post(f"/api/admin/customers/{free.workspace_id}/dismiss-request")
    assert staff.get("/api/admin/overview").json()["attention"] == []


# ------------------------------------------------------------------ people


def test_users_are_listed_disabled_signed_out_and_never_by_themselves(
    api: Api, staff: Api, free: Services, app_and_services: tuple[FastAPI, Services]
) -> None:
    app, _ = app_and_services
    listed = {u["email"]: u for u in staff.get("/api/admin/users").json()}
    assert listed[ADMIN]["workspaces"] and listed[STAFF]["platform_role"] == "admin"
    assert [u["email"] for u in staff.get("/api/admin/users?q=ops").json()] == [STAFF]
    me = listed[STAFF]["id"]
    assert staff.post(f"/api/admin/users/{me}/disable").status_code == 409
    target = listed[ADMIN]["id"]
    assert staff.post(f"/api/admin/users/{target}/sign-out").json() == {"signed_out": 1}
    assert api.get("/api/companies").status_code == 401
    assert staff.post(f"/api/admin/users/{target}/disable").status_code == 204
    rejected = TestClient(app).post(
        "/api/auth/login",
        json={"email": ADMIN, "password": "Plum kettle orbit 7 lantern!"},
        headers={"X-Requested-With": "outbound"},
    )
    assert rejected.status_code == 403 and rejected.json()["code"] == "account_disabled"
    assert staff.post(f"/api/admin/users/{target}/enable").status_code == 204
    assert sign_in(app, ADMIN).get("/api/auth/me").status_code == 200


def test_only_a_superadmin_changes_platform_roles_and_the_last_one_stays(
    staff: Api, superadmin: Api, app_and_services: tuple[FastAPI, Services], ws: str
) -> None:
    app, _ = app_and_services
    user = add_user(app, "new@platform.example", ws, MembershipRole.MEMBER)
    assert (
        staff.put(f"/api/admin/users/{user}/platform-role", json={"role": "admin"}).status_code
        == 403
    )
    assert (
        superadmin.put(f"/api/admin/users/{user}/platform-role", json={"role": "admin"}).status_code
        == 204
    )
    me = next(u["id"] for u in superadmin.get("/api/admin/users").json() if u["email"] == SUPER)
    last = superadmin.put(f"/api/admin/users/{me}/platform-role", json={"role": "admin"})
    assert last.status_code == 409 and last.json()["code"] == "last_superadmin"
    assert (
        superadmin.put(f"/api/admin/users/{user}/platform-role", json={"role": None}).status_code
        == 204
    )


def test_only_a_superadmin_deletes_an_account_and_never_their_own_or_the_last_one(
    staff: Api,
    superadmin: Api,
    services: Services,
    app_and_services: tuple[FastAPI, Services],
    ws: str,
) -> None:
    app, _ = app_and_services
    victim = add_user(app, "victim@customer.example", ws, MembershipRole.MEMBER)
    with services.container.uow(ws) as uow:
        uow.mailboxes.create("v@customer.example", "customer.example", owner_user_id=victim)
        uow.commit()
    ids = {u["email"]: u["id"] for u in superadmin.get("/api/admin/users").json()}
    assert staff.delete(f"/api/admin/users/{victim}").status_code == 403
    mine = ids[SUPER]
    assert superadmin.delete(f"/api/admin/users/{mine}").status_code == 409
    assert superadmin.delete("/api/admin/users/missing").status_code == 404
    assert superadmin.delete(f"/api/admin/users/{victim}").status_code == 204
    assert victim not in {u["id"] for u in superadmin.get("/api/admin/users").json()}
    with services.container.uow(ws) as uow:
        assert uow.mailboxes.all() == []
    found = audited(services, "user_deleted")
    assert len(found) == 1 and found[0]["target_id"] == victim
    assert "victim@customer.example" not in str(found[0])
    # The last superadmin is protected even from another platform admin's request.
    other = add_user(app, "second-super@platform.example", platform_role=PlatformRole.SUPERADMIN)
    assert superadmin.delete(f"/api/admin/users/{other}").status_code == 204
    only = sign_in(app, SUPER)
    assert only.delete(f"/api/admin/users/{ids[STAFF]}").status_code == 204


# ------------------------------------------------------------------ plans and settings


def test_superadmins_edit_plans_with_a_version_check_and_choose_the_default(
    staff: Api, superadmin: Api, free: Services
) -> None:
    catalog = superadmin.get("/api/admin/plans").json()
    assert [p["code"] for p in catalog["plans"]] == ["free", "starter", "pro"]
    assert catalog["default_plan"] == "free" and catalog["can_edit"] is True
    free_plan = catalog["plans"][0]
    assert free_plan["monthly_credits"] == 100 and free_plan["customers"] == 1
    body = {"name": "Pro", "monthly_credits": 25_000, "seats": 10, "mailboxes": 5,
            "active_campaigns": None, "features": ["discovery", "directory_bypass"],
            "max_prospect_budget_credits": 100, "access_days": None,
            "version": catalog["version"]}  # fmt: skip
    # Platform admins see the plans but may not change them.
    assert staff.get("/api/admin/plans").json()["can_edit"] is False
    assert staff.put("/api/admin/plans/pro", json=body).status_code == 403
    saved = superadmin.put("/api/admin/plans/pro", json=body)
    assert saved.status_code == 200
    pro = next(p for p in saved.json()["plans"] if p["code"] == "pro")
    assert (pro["monthly_credits"], pro["max_prospect_budget_credits"]) == (25_000, 100)
    stale = superadmin.put("/api/admin/plans/pro", json=body)  # the version moved on
    assert stale.status_code == 409 and stale.json()["code"] == "version_conflict"
    assert (
        superadmin.put(
            "/api/admin/plans/unlimited", json={**body, "version": saved.json()["version"]}
        ).status_code
        == 422
    )
    set_default = superadmin.put(
        "/api/admin/plans/default", json={"plan": "pro", "version": saved.json()["version"]}
    )
    assert set_default.json()["default_plan"] == "pro"
    assert (
        superadmin.put(
            "/api/admin/plans/default",
            json={"plan": "ghost", "version": set_default.json()["version"]},
        ).status_code
        == 422
    )
    assert len(audited(free, "plan_saved")) == 1


def test_a_superadmin_sets_what_an_ai_credit_stands_for(
    staff: Api, superadmin: Api, free: Services
) -> None:
    catalog = superadmin.get("/api/admin/plans").json()
    assert catalog["credit_value_micro_usd"] == 10_000
    body = {"credit_value_micro_usd": 5_000, "version": catalog["version"]}
    assert staff.put("/api/admin/plans/credit-value", json=body).status_code == 403
    changed = superadmin.put("/api/admin/plans/credit-value", json=body)
    assert changed.status_code == 200 and changed.json()["credit_value_micro_usd"] == 5_000
    assert superadmin.put("/api/admin/plans/credit-value", json=body).status_code == 409  # stale
    [entry] = audited(free, "credit_value_set")
    assert {k: v for k, v in entry["data"].items() if k != "request_id"} == {
        "from": 10_000,
        "to": 5_000,
    }


def test_platform_admins_set_what_each_model_call_uses(staff: Api, free: Services) -> None:
    body = {
        "charges": [{"model": "deepseek-v3", "per_million_input": 30, "per_million_output": 110}]
    }
    saved = staff.patch("/api/admin/vendors/llm", json=body)
    assert saved.status_code == 200
    assert saved.json()["llm_charges"] == [
        {"model": "deepseek-v3", "per_million_input": 30.0, "per_million_output": 110.0}
    ]
    negative = {"charges": [{"model": "x", "per_million_input": -1, "per_million_output": 1}]}
    assert staff.patch("/api/admin/vendors/llm", json=negative).status_code == 422
    cleared = staff.patch("/api/admin/vendors/llm", json={"charges": []}).json()
    assert cleared["llm_charges"] == []
    assert len(audited(free, "llm_charges_changed")) == 2


def test_a_customer_made_now_starts_on_the_default_plan(
    staff: Api, superadmin: Api, free: Services
) -> None:
    catalog = superadmin.get("/api/admin/plans").json()
    body = {
        "name": "Pro",
        "monthly_credits": 10_000,
        "access_days": 60,
        "version": catalog["version"],
    }
    saved = superadmin.put("/api/admin/plans/pro", json=body).json()
    superadmin.put("/api/admin/plans/default", json={"plan": "pro", "version": saved["version"]})
    made = staff.post(
        "/api/admin/customers", json={"name": "Initech", "admin_email": "boss@initech.example"}
    )
    assert made.status_code == 201
    row = next(
        c
        for c in staff.get("/api/admin/customers").json()
        if c["id"] == made.json()["workspace_id"]
    )
    assert row["plan_code"] == "pro"
    assert 59 <= (datetime.fromisoformat(row["access_until"]) - datetime.now(UTC)).days <= 60


def test_the_kill_switch_and_announcement_reach_every_customer(
    api: Api, staff: Api, free: Services
) -> None:
    current = staff.get("/api/admin/settings").json()
    changed = staff.patch(
        "/api/admin/settings",
        json={
            "version": current["version"],
            "kill_runs": True,
            "announcement": "Maintenance Sunday",
        },
    )
    assert changed.status_code == 200 and changed.json()["kill_runs"] is True
    usage = api.get("/api/usage").json()
    assert usage["engine"] is False and usage["announcement"] == "Maintenance Sunday"
    stale = staff.patch(
        "/api/admin/settings", json={"version": current["version"], "kill_runs": False}
    )
    assert stale.status_code == 409
    staff.patch(
        "/api/admin/settings", json={"version": changed.json()["version"], "kill_runs": False}
    )
    assert api.get("/api/usage").json()["engine"] is True
    [entry] = [
        e
        for e in audited(free, "platform_settings_changed")
        if "kill_runs" in e["data"] and e["data"]["kill_runs"]
    ]
    assert entry["data"]["announcement"] == "set"  # the text itself is not copied into the log


# ------------------------------------------------------------------ audit


def test_the_audit_log_filters_and_exports_without_formula_injection(
    api: Api, staff: Api, free: Services
) -> None:
    base = f"/api/admin/customers/{free.workspace_id}"
    staff.post(f"{base}/grants", json={"amount": 2, "note": '=HYPERLINK("http://evil")'})
    staff.patch(f"{base}/plan", json={"plan": "unlimited"})
    everything = staff.get("/api/admin/audit").json()
    assert {"credits_granted", "plan_changed"} <= {e["action"] for e in everything}
    grants = staff.get("/api/admin/audit?action=credits_granted").json()
    assert [e["action"] for e in grants] == ["credits_granted"] and grants[0]["actor"] == STAFF
    assert grants[0]["workspace"]
    assert staff.get(f"/api/admin/audit?workspace_id={free.workspace_id}").json()
    assert staff.get("/api/admin/audit?actor=no-such-user").json() == []
    csv_text = staff.get("/api/admin/audit.csv")
    assert csv_text.headers["content-type"].startswith("text/csv")
    assert "'=HYPERLINK" in csv_text.text and ",=HYPERLINK" not in csv_text.text


def _seed_audit(services: Services, actor: str | None) -> None:
    with services.container.identity() as ids:
        ids.audit.record(
            "plan_changed", actor_user_id=actor, workspace_id=services.workspace_id,
            data={"changes": [{"field": "plan", "before": "free", "after": "pro"}]},
        )  # fmt: skip
        ids.audit.record("user_deleted", actor_user_id=actor, note="Gone after a request")
        ids.audit.record("totally_new_action", actor_user_id="deleted-user-id", note="odd")
        ids.commit()


def test_the_audit_page_searches_filters_pages_and_counts(
    api: Api, staff: Api, free: Services
) -> None:
    staff.patch(f"/api/admin/customers/{free.workspace_id}/plan", json={"plan": "unlimited"})
    _seed_audit(free, None)
    page = staff.get("/api/admin/audit/page").json()
    assert page["total"] == len(page["items"]) >= 3 and page["offset"] == 0
    assert page["counts"]["destructive"] >= 1 and page["counts"]["other"] >= 1
    by = {e["action"]: e for e in page["items"]}
    plan = next(
        e
        for e in page["items"]
        if e["action"] == "plan_changed" and e["changes"][0]["after"] == "Pro"
    )
    assert plan["category"] == "plans_credits" and plan["summary"]
    assert plan["changes"] == [{"field": "plan", "label": "Plan", "before": "Free", "after": "Pro"}]
    assert by["user_deleted"]["destructive"] is True
    # No workspace gives a null customer; a deleted actor keeps empty names.
    assert by["user_deleted"]["workspace_id"] is None and by["user_deleted"]["workspace"] == ""
    assert by["totally_new_action"]["actor"] == "" and by["totally_new_action"]["actor_name"] == ""
    # Search: the note, never the data.
    assert [
        e["action"] for e in staff.get("/api/admin/audit/page?q=gone after").json()["items"]
    ] == ["user_deleted"]
    # data is never searched: "pro" is only in a change value.
    assert staff.get("/api/admin/audit/page?q=pro").json()["total"] == 0
    # Category: counts ignore the category filter; "other" includes uncatalogued actions.
    only = staff.get("/api/admin/audit/page?category=other").json()
    assert "totally_new_action" in {e["action"] for e in only["items"]}
    assert only["counts"] == staff.get("/api/admin/audit/page").json()["counts"]
    destructive = staff.get("/api/admin/audit/page?category=destructive").json()
    assert destructive["total"] and all(e["destructive"] for e in destructive["items"])
    # Paging.
    first = staff.get("/api/admin/audit/page?limit=1").json()
    second = staff.get("/api/admin/audit/page?limit=1&offset=1").json()
    assert first["total"] == page["total"] and len(first["items"]) == 1
    assert first["items"][0]["id"] != second["items"][0]["id"]
    # A date-only until is inclusive of that day; the day before excludes today.
    today = datetime.now(UTC).date()
    assert staff.get(f"/api/admin/audit/page?until={today}").json()["total"] == page["total"]
    before = today - timedelta(days=1)
    assert staff.get(f"/api/admin/audit/page?until={before}").json()["total"] == 0
    # Customer filter, facets.
    mine = staff.get(f"/api/admin/audit/page?workspace_id={free.workspace_id}").json()
    assert 0 < mine["total"] < page["total"]
    facets = staff.get("/api/admin/audit/facets").json()
    assert any(c["id"] == free.workspace_id for c in facets["customers"])
    assert any(a["email"] == STAFF for a in facets["actors"])
    assert facets["categories"][0] == ["destructive", "Destructive"]
    assert api.get("/api/admin/audit/page").status_code in (401, 403)


def test_the_audit_csv_takes_the_page_filters_and_writes_json_details(
    staff: Api, free: Services
) -> None:
    _seed_audit(free, None)
    text = staff.get("/api/admin/audit.csv?category=destructive&q=gone").text
    header, *rows = text.strip().splitlines()
    assert header.startswith("time,who,customer,action,summary,category")
    assert len(rows) == 1 and "user_deleted" in rows[0]
    plan = staff.get(f"/api/admin/audit.csv?workspace_id={free.workspace_id}&q=plan_changed").text
    assert '""field"": ""plan""' in plan


# ---- a customer's people and mailboxes


def test_staff_change_a_members_role_remove_them_and_keep_the_last_admin(
    api: Api, staff: Api, services: Services, app_and_services: tuple[FastAPI, Services]
) -> None:
    app, _ = app_and_services
    add_user(app, "second@customer.example", services.workspace_id, MembershipRole.MEMBER)
    team = {m["email"]: m["user_id"] for m in api.get("/api/team").json()["members"]}
    other, me = team["second@customer.example"], team[ADMIN]
    base = f"/api/admin/customers/{services.workspace_id}/members"
    assert api.patch(f"{base}/{other}", json={"role": "admin"}).status_code == 403  # not staff
    assert staff.patch(f"{base}/{other}", json={"role": "admin"}).status_code == 204
    assert staff.delete(f"{base}/{other}").status_code == 204
    # Only one admin is left: the workspace keeps them.
    assert staff.delete(f"{base}/{me}").status_code == 409
    assert audited(services, "role_changed", services.workspace_id)
    assert audited(services, "member_removed", services.workspace_id)


def test_staff_can_make_a_customer_connect_a_mailbox_again(
    api: Api, staff: Api, services: Services
) -> None:
    with services.container.uow(services.workspace_id) as uow:
        box = uow.mailboxes.create("sam@customer.example", "customer.example")
        uow.commit()
    url = f"/api/admin/customers/{services.workspace_id}/mailboxes/{box.id}/reconnect"
    assert api.post(url).status_code == 403
    assert staff.post(url).status_code == 204
    with services.container.uow(services.workspace_id) as uow:
        assert [m.status.value for m in uow.mailboxes.all()] == ["needs_reconnect"]
    assert audited(services, "mailbox_reconnect_forced", services.workspace_id)
    assert staff.post(url.replace(box.id, "missing")).status_code == 404


def test_the_overview_says_whether_the_worker_is_alive_and_how_long_work_has_waited(
    staff: Api, free: Services
) -> None:
    worker = staff.get("/api/admin/overview").json()["worker"]
    assert worker["alive"] is False and worker["last_beat_at"] is None  # it never reported
    assert (worker["queued"], worker["oldest_queued_seconds"]) == (0, None)
    with free.container.platform() as p:  # what the worker writes every minute
        p.settings.beat_worker({"threads": 6, "busy": 2, "overdue_ticks": 1})
        p.commit()
    with free.container.uow(free.workspace_id) as uow:
        uow.runs.queue(RunKind.PIPELINE, {})
        uow.commit()
    worker = staff.get("/api/admin/overview").json()["worker"]
    assert worker["alive"] is True and worker["last_beat_at"]
    assert (worker["threads"], worker["busy"], worker["overdue_ticks"]) == (6, 2, 1)
    assert worker["queued"] == 1 and worker["oldest_queued_seconds"] >= 0
    # The heartbeat is its own row: it never changes the settings an admin edits.
    version = staff.get("/api/admin/settings").json()["version"]
    with free.container.platform() as p:
        p.settings.beat_worker({"threads": 6, "busy": 0, "overdue_ticks": 0})
        p.commit()
    assert staff.get("/api/admin/settings").json()["version"] == version


# ------------------------------------------------------------------ getting started (progress)


def test_staff_see_how_a_new_customer_is_getting_on_as_counts_only(
    api: Api, staff: Api, free: Services
) -> None:
    url = f"/api/admin/customers/{free.workspace_id}/progress"
    assert api.get(url).status_code == 403  # a workspace admin is not platform staff
    assert staff.get("/api/admin/customers/missing/progress").status_code == 404

    before = staff.get(url).json()
    assert before["first_run_at"] is None and before["first_run_status"] is None
    assert (before["candidates"], before["leads"], before["in_review"], before["approved"]) == (
        0, 0, 0, 0,
    )  # fmt: skip
    assert 0 <= before["setup_done"] <= before["setup_total"] and before["setup_total"] >= 5
    assert before["credits_remaining_milli"] == 100_000  # the free plan's 100, none used
    assert before["stage"] in ("day0", "day1", "day3", "day5")
    assert before["last_active"]  # the workspace admin signed in

    for n in range(3):
        api.post("/api/targets", json={"website": f"lead{n}.com", "country": "UK"})
    with free.container.uow(free.workspace_id) as uow:
        uow.runs.queue(RunKind.PIPELINE, {})
        campaign = uow.campaigns.active() or uow.campaigns.create("Founders", ["CEO"])
        uow.candidates.add(
            campaign_id=campaign.id, run_id=None, name="Found Ltd", name_key="found ltd",
            verdict=CandidateVerdict.REJECTED, domain="found.example",
        )  # fmt: skip
        uow.commit()
    use(free, 10)
    after = staff.get(url).json()
    assert after["leads"] == 3 and after["candidates"] == 1
    assert after["first_run_at"] and after["first_run_status"] in ("queued", "running")
    assert after["credits_remaining_milli"] == 90_000
    text = str(after)
    for secret in ("lead0.com", "found.example", "Found Ltd", ADMIN):
        assert secret not in text  # counts and times, never names, addresses or websites
    assert set(after) == {
        "workspace_id", "slug", "created_at", "setup_done", "setup_total", "first_run_at",
        "first_run_status", "candidates", "leads", "in_review", "approved", "last_active",
        "credits_remaining_milli", "stage", "pages_live", "next_step",
    }  # fmt: skip


def test_the_playbook_stage_follows_the_days_since_the_workspace_was_made() -> None:
    now = datetime(2026, 12, 3, 12, tzinfo=UTC)
    stage = [playbook_stage(now - timedelta(days=d, hours=1), now) for d in (0, 1, 2, 3, 4, 5, 30)]
    assert stage == ["day0", "day1", "day1", "day3", "day3", "day5", "day5"]
    assert playbook_stage(None, now) == "day0"


def test_the_customer_list_and_overview_take_the_same_queries_for_any_number_of_workspaces(
    app_and_services: tuple[FastAPI, Services], free: Services
) -> None:
    """No query per workspace: on a remote database each one is a round trip."""
    app, _ = app_and_services
    c = free.container
    service = AdminService(c.platform, c.identity, c.uow)

    def add_workspaces(n: int) -> None:
        for i in range(n):
            with c.platform() as p:
                w = p.workspaces.create(f"Counted {n}-{i}", {}, {})
                p.plans.set_plan(w.id, "free", started_at=datetime.now(UTC) - timedelta(days=3))
                p.plans.add_grant(w.id, 5)
                p.plans.add_override(w.id, "monthly_credits", 50)
                p.commit()
            add_user(app, f"counted-{n}-{i}@example.com", w.id)

    def statements() -> dict[str, int]:
        seen: list[int] = []

        def count(*_: object) -> None:
            seen.append(1)

        counts: dict[str, int] = {}
        for name, read in (("customers", service.customers), ("overview", service.overview)):
            seen.clear()
            event.listen(Engine, "before_cursor_execute", count)
            try:
                read()
            finally:
                event.remove(Engine, "before_cursor_execute", count)
            counts[name] = len(seen)
        return counts

    add_workspaces(3)
    few = statements()
    add_workspaces(3)
    assert statements() == few
    assert few["customers"] < 30 and few["overview"] < 40
