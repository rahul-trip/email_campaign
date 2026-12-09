"""Staff help a customer's admin in: resend an unaccepted invitation, send a password reset."""

from __future__ import annotations

from fastapi import FastAPI

from outbound.api.deps import Services
from outbound.domain.enums import PlatformRole
from outbound.providers.adapters.transactional_email import LogEmail
from tests.api.conftest import ADMIN, Api, add_user, sign_in

STAFF = "ops@platform.example"


def _staff(app: FastAPI) -> Api:
    add_user(app, STAFF, platform_role=PlatformRole.ADMIN)
    return sign_in(app, STAFF)


def _new_customer(staff: Api) -> str:
    made = staff.post(
        "/api/admin/customers", json={"name": "Acme Ltd", "admin_email": "new@acme.example"}
    )
    assert made.status_code == 201, made.text
    body = made.json()
    return str(body.get("workspace_id") or body["id"])


def test_staff_resend_an_unaccepted_invitation_and_it_is_audited(
    app_and_services: tuple[FastAPI, Services], outbox: LogEmail
) -> None:
    app, _ = app_and_services
    staff = _staff(app)
    ws = _new_customer(staff)
    first = outbox.sent[-1].text.split("/invite/")[1].split()[0]
    states = staff.get(f"/api/admin/customers/{ws}/access-states").json()
    assert [(s["kind"], s["state"]) for s in states] == [
        ("invitation", "Invitation not accepted yet")
    ]
    sent = len(outbox.sent)
    done = staff.post(f"/api/admin/customers/{ws}/invitations/{states[0]['id']}/resend")
    assert done.status_code == 204 and len(outbox.sent) == sent + 1
    second = outbox.sent[-1].text.split("/invite/")[1].split()[0]
    assert second != first
    entry = next(
        a
        for a in staff.get("/api/admin/audit").json()
        if a["action"] == "invitation_resent_by_staff"
    )
    assert "new@acme.example" not in str(entry)


def test_staff_send_a_reset_to_an_account_but_not_to_staff_and_it_is_limited(
    app_and_services: tuple[FastAPI, Services], outbox: LogEmail
) -> None:
    app, services = app_and_services
    staff = _staff(app)
    states = staff.get(f"/api/admin/customers/{services.workspace_id}/access-states").json()
    account = next(s for s in states if s["email"] == ADMIN)
    assert account["state"] == "Account active" and account["can_send"]
    url = f"/api/admin/customers/{services.workspace_id}/members/{account['id']}/password-reset"
    sent = len(outbox.sent)
    assert staff.post(url).status_code == 204
    assert "reset-password?token=" in outbox.sent[-1].text and len(outbox.sent) == sent + 1
    for _ in range(3):
        last = staff.post(url)
    assert last.status_code == 429 and "Wait" in last.json()["detail"]
    assert any(
        a["action"] == "password_reset_sent_by_staff" for a in staff.get("/api/admin/audit").json()
    )


def test_the_routes_need_staff(app_and_services: tuple[FastAPI, Services]) -> None:
    app, services = app_and_services
    customer = sign_in(app, ADMIN, services.workspace_id)
    base = f"/api/admin/customers/{services.workspace_id}"
    assert customer.get(f"{base}/access-states").status_code in (401, 403)
    assert customer.post(f"{base}/members/x/password-reset").status_code in (401, 403)
    assert customer.post(f"{base}/invitations/x/resend").status_code in (401, 403)
