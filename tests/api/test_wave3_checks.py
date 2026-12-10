"""Wave 3 checks: the reset-link check, the bell scoped to a workspace, who may add to Do not
contact."""

from __future__ import annotations

# ruff: noqa: F811  (the app fixture is imported, then used by name)
from fastapi import FastAPI
from fastapi.testclient import TestClient

from outbound.domain.enums import MembershipRole, NotificationKind
from outbound.providers.adapters.transactional_email import LogEmail
from tests.api.conftest import ADMIN, HEADERS, Api, add_user, sign_in
from tests.api.test_identity import NEW_PASSWORD, app, link_token  # noqa: F401


def test_a_reset_link_is_checked_without_being_used(app: FastAPI, outbox: LogEmail) -> None:
    anonymous = TestClient(app)
    anonymous.post("/api/auth/password/forgot", json={"email": ADMIN}, headers=HEADERS)
    token = link_token(outbox, "reset")
    path = "/api/auth/password/reset"
    for _ in range(2):  # checking twice does not use it up
        checked = anonymous.get(f"{path}/{token}")
        assert checked.status_code == 200 and checked.json() == {"valid": True}
    bad = anonymous.get(f"{path}/not-a-real-token")
    assert bad.status_code == 200 and bad.json() == {"valid": False}  # same shape, no account
    used = anonymous.post(path, json={"token": token, "password": NEW_PASSWORD}, headers=HEADERS)
    assert used.status_code == 200
    assert anonymous.get(f"{path}/{token}").json() == {"valid": False}


def test_checking_reset_links_is_rate_limited(app: FastAPI) -> None:
    anonymous = TestClient(app)
    codes = [anonymous.get(f"/api/auth/password/reset/tok-{i}").status_code for i in range(70)]
    assert codes[0] == 200 and codes[-1] == 429


def test_the_bell_counts_one_workspaces_notices(
    app: FastAPI, api: Api, ws: str, other_ws: str
) -> None:
    me = api.get("/api/auth/me").json()["user"]["id"]
    with app.state.container.identity() as ids:
        ids.notifications.add(me, NotificationKind.HOT_LEAD, workspace_id=ws)
        ids.notifications.add(me, NotificationKind.HOT_LEAD, workspace_id=other_ws)
        ids.notifications.add(me, NotificationKind.HOT_LEAD, workspace_id=other_ws)
        ids.commit()
    everything = api.get("/api/me/notifications").json()
    scoped = api.get("/api/me/notifications", params={"workspace_id": ws}).json()
    elsewhere = api.get("/api/me/notifications", params={"workspace_id": other_ws}).json()
    assert everything["unread"] == 3
    assert scoped["unread"] == 1 and len(scoped["items"]) == 1
    assert elsewhere["unread"] == 2 and len(elsewhere["items"]) == 2


def test_a_member_may_add_to_do_not_contact_but_not_erase(app: FastAPI, ws: str) -> None:
    add_user(app, "member@customer.example", ws, MembershipRole.MEMBER)
    member = sign_in(app, "member@customer.example", ws)
    added = member.post(
        "/api/settings/suppressions",
        json={"kind": "email", "value": "nobody@blocked.example", "reason": "manual"},
    )
    assert added.status_code == 201
    erased = member.post("/api/privacy/forget", json={"email": "nobody@blocked.example"})
    assert erased.status_code == 403
