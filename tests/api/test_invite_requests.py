"""Asking for an invitation: the public request, staff approval and the clean-up."""

from __future__ import annotations

import re
from datetime import timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from outbound.api.deps import Services
from outbound.db.models import InviteRequestRow
from outbound.db.types import utcnow
from outbound.domain.enums import InviteRequestStatus, PlatformRole
from outbound.providers.adapters.transactional_email import LogEmail
from tests.api.conftest import HEADERS, Api, add_user, sign_in
from tests.api.test_admin import audited

STAFF = "staff@platform.example"
ASKER = "asker@elsewhere.example"
BODY: dict[str, Any] = {
    "email": ASKER,
    "name": "Ada Asker",
    "kind": "seller",
    "website": "https://ada.example",
}


@pytest.fixture
def app(app_and_services: tuple[FastAPI, Services]) -> FastAPI:
    return app_and_services[0]


@pytest.fixture
def staff(app: FastAPI) -> Api:
    add_user(app, STAFF, platform_role=PlatformRole.ADMIN)
    return sign_in(app, STAFF)


def ask(app: FastAPI, **over: Any) -> Any:
    return TestClient(app).post("/api/invite-requests", json={**BODY, **over}, headers=HEADERS)


def stored(services: Services) -> list[tuple[str, InviteRequestStatus]]:
    with services.container.identity() as ids:
        return [(r.email, r.status) for r in ids.invite_requests.recent(None)]


def test_a_request_is_stored_and_a_repeat_changes_nothing(
    app: FastAPI, services: Services, staff: Api
) -> None:
    first = ask(app, email="  Asker@Elsewhere.Example ")
    assert first.status_code == 202 and first.content == b""
    again = ask(app, name="Someone Else")
    assert again.status_code == 202 and again.content == b""
    assert stored(services) == [(ASKER, InviteRequestStatus.OPEN)]
    listed = staff.get("/api/admin/invite-requests").json()
    assert [r["name"] for r in listed] == ["Ada Asker"]
    assert listed[0]["already_user"] is False and listed[0]["already_invited"] is False
    # staff were told once, without a name or an address
    notes = staff.get("/api/me/notifications").json()
    alerts = [n for n in str(notes).split("},") if "invitation request" in n]
    assert len(alerts) == 1 and ASKER not in str(notes) and "Ada" not in str(notes)


def test_a_known_address_answers_the_same_and_stores_nothing(
    app: FastAPI, services: Services
) -> None:
    add_user(app, ASKER)
    response = ask(app)
    assert response.status_code == 202 and response.content == b""
    assert stored(services) == []


def test_the_hidden_field_stores_nothing(app: FastAPI, services: Services) -> None:
    assert ask(app, company_hp="Acme").status_code == 202
    assert stored(services) == []


@pytest.mark.parametrize(
    ("over", "field"),
    [
        ({"email": "not-an-email"}, "email"),
        ({"name": "   "}, "name"),
        ({"name": "x" * 121}, "name"),
        ({"kind": "other"}, "kind"),
        ({"kind": "job_seeker"}, "website"),  # BODY has a website
        ({"note": "n" * 501}, "note"),
    ],
)
def test_a_bad_field_is_named(app: FastAPI, over: dict[str, Any], field: str) -> None:
    response = ask(app, **over)
    assert response.status_code == 422
    assert response.json()["field"] == field and response.json()["detail"]


def test_the_limit_is_per_client(app: FastAPI, services: Services) -> None:
    codes = [ask(app, email=f"p{n}@elsewhere.example").status_code for n in range(7)]
    assert codes[:5] == [202] * 5 and codes[5:] == [429, 429]
    assert len(stored(services)) == 5


def test_approving_sends_one_invitation_and_marks_the_row(
    app: FastAPI, services: Services, staff: Api, outbox: LogEmail
) -> None:
    ask(app)
    request_id = staff.get("/api/admin/invite-requests").json()[0]["id"]
    sent = len(outbox.sent)
    assert staff.post(f"/api/admin/invite-requests/{request_id}/approve").status_code == 204
    assert len(outbox.sent) == sent + 1 and outbox.sent[-1].to == ASKER
    assert staff.get("/api/admin/invite-requests").json() == []
    done = staff.get("/api/admin/invite-requests?status=approved").json()
    assert [r["id"] for r in done] == [request_id] and done[0]["decided_at"]
    assert audited(services, "invite_request_approved")
    assert staff.post(f"/api/admin/invite-requests/{request_id}/approve").status_code == 409
    assert len(outbox.sent) == sent + 1
    # the invitation now waits, so a new request from that address stores nothing
    ask(app)
    assert staff.get("/api/admin/invite-requests").json() == []


def test_approving_for_an_existing_account_is_refused(
    app: FastAPI, staff: Api, outbox: LogEmail
) -> None:
    ask(app)
    add_user(app, ASKER)
    listed = staff.get("/api/admin/invite-requests").json()
    assert listed[0]["already_user"] is True
    sent = len(outbox.sent)
    response = staff.post(f"/api/admin/invite-requests/{listed[0]['id']}/approve")
    assert response.status_code == 409 and response.json()["detail"]
    assert len(outbox.sent) == sent


def test_dismissing_keeps_the_reason_and_sends_nothing(
    app: FastAPI, services: Services, staff: Api, outbox: LogEmail
) -> None:
    ask(app)
    request_id = staff.get("/api/admin/invite-requests").json()[0]["id"]
    sent = len(outbox.sent)
    path = f"/api/admin/invite-requests/{request_id}/dismiss"
    assert staff.post(path, json={"reason": "not a fit"}).status_code == 204
    assert len(outbox.sent) == sent
    gone = staff.get("/api/admin/invite-requests?status=dismissed").json()
    assert gone[0]["dismiss_reason"] == "not a fit"
    assert [e["note"] for e in audited(services, "invite_request_dismissed")] == ["not a fit"]
    assert staff.post(path, json={}).status_code == 409


def test_the_list_flags_a_waiting_invitation(app: FastAPI, staff: Api) -> None:
    ask(app)
    staff.post("/api/admin/invitations", json={"email": ASKER})
    listed = staff.get("/api/admin/invite-requests").json()
    assert listed[0]["already_invited"] is True


def test_only_staff_use_the_admin_routes(app: FastAPI, api: Api, staff: Api) -> None:
    ask(app)
    request_id = staff.get("/api/admin/invite-requests").json()[0]["id"]
    anonymous = TestClient(app)
    assert anonymous.get("/api/admin/invite-requests").status_code == 401
    assert api.get("/api/admin/invite-requests").status_code == 403
    for action in ("approve", "dismiss"):
        path = f"/api/admin/invite-requests/{request_id}/{action}"
        assert anonymous.post(path, json={}, headers=HEADERS).status_code == 401
        assert api.post(path, json={}).status_code == 403


def test_retention_deletes_only_old_decided_requests(app: FastAPI, services: Services) -> None:
    for n in range(3):
        ask(app, email=f"r{n}@elsewhere.example")
    old_before = utcnow() - timedelta(days=91)
    with services.container.identity() as ids:
        found = {r.email: r.id for r in ids.invite_requests.recent(None)}
        old, recent = found["r0@elsewhere.example"], found["r1@elsewhere.example"]
        ids.invite_requests.decide(old, InviteRequestStatus.DISMISSED, by=None, reason=None)
        ids.invite_requests.decide(recent, InviteRequestStatus.APPROVED, by=None, reason=None)
        row = ids.session.get(InviteRequestRow, old)
        assert row is not None
        row.decided_at = old_before
        ids.commit()
    with services.container.identity() as ids:
        assert ids.invite_requests.prune(utcnow() - timedelta(days=90)) == 1
        ids.commit()
    assert {email for email, _ in stored(services)} == {
        "r1@elsewhere.example",
        "r2@elsewhere.example",
    }


def test_remove_my_data_deletes_the_requests(
    app: FastAPI, services: Services, outbox: LogEmail
) -> None:
    ask(app)
    ask(app, email="other@elsewhere.example")
    client = TestClient(app)
    client.post("/api/auth/remove-my-data", json={"email": ASKER}, headers=HEADERS)
    token = re.search(r"token=([\w-]+)", outbox.sent[-1].text)
    assert token
    done = client.post(
        "/api/auth/remove-my-data/confirm", json={"token": token.group(1)}, headers=HEADERS
    )
    assert done.status_code == 200
    assert [email for email, _ in stored(services)] == ["other@elsewhere.example"]
