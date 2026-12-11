"""Notices about credits and access (Phase 6d.8): sent once, to the right people."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI

from outbound.api.deps import Services
from outbound.domain.enums import (
    CallOutcome,
    MembershipRole,
    PlatformRole,
    WorkspaceKind,
    WorkspaceStatus,
)
from outbound.providers.adapters.transactional_email import LogEmail
from outbound.services.admin import AdminService
from outbound.services.notices import NoticeService
from outbound.services.workspaces import create_workspace
from tests.api.conftest import ADMIN, PASSWORD, Api, add_user, sign_in

STAFF = "ops@notices.example"


@pytest.fixture
def notices(app_and_services: tuple[FastAPI, Services], outbox: LogEmail) -> NoticeService:
    app, services = app_and_services
    c = services.container
    with c.platform() as p:
        p.plans.set_plan(
            services.workspace_id, "free", started_at=datetime.now(UTC) - timedelta(days=1),
            access_until=datetime.now(UTC) + timedelta(days=3),
        )  # fmt: skip
        p.commit()
    add_user(app, STAFF, platform_role=PlatformRole.ADMIN)
    outbox.sent.clear()
    return NoticeService(
        AdminService(c.platform, c.identity, c.uow), c.identity, outbox, "https://app.example"
    )


def to(outbox: LogEmail, address: str) -> list[str]:
    return [m.subject for m in outbox.sent if m.to == address]


def use(services: Services, credits: int) -> None:
    with services.container.uow(services.workspace_id) as uow:
        uow.calls.record(
            provider="hunter", operation="find", request_hash="h", outcome=CallOutcome.HIT,
            cost_micro_usd=credits * 10_000, credits_milli=credits * 1000,
        )  # fmt: skip
        uow.commit()


def test_a_workspace_admin_hears_once_when_ai_credits_run_low_and_when_access_nears_its_end(
    api: Api,
    app_and_services: tuple[FastAPI, Services],
    notices: NoticeService,
    outbox: LogEmail,
) -> None:
    _, services = app_and_services
    use(services, 43)  # 43 of the Free plan's 50 AI credits
    notices.run()
    subjects = to(outbox, ADMIN)
    assert "Your AI credits are running low" in subjects
    assert any(s.startswith("Your access to ") and " ends on " in s for s in subjects)
    before = len(outbox.sent)
    notices.run()
    assert len(outbox.sent) == before  # nothing is sent twice
    use(services, 20)
    notices.run()
    assert "Your AI credits have run out" in to(outbox, ADMIN)


def test_a_grant_reaches_the_customer_and_a_request_reaches_staff(
    api: Api, app_and_services: tuple[FastAPI, Services], notices: NoticeService, outbox: LogEmail
) -> None:
    app, services = app_and_services
    staff = sign_in(app, STAFF)
    assert (
        api.post("/api/usage/request-credits", json={"amount": 500, "note": "pilot"}).status_code
        < 300
    )
    staff.post(
        f"/api/admin/customers/{services.workspace_id}/grants",
        json={"amount": 10, "note": "", "resume_now": False},
    )
    notices.run()
    assert "AI credits were added to your workspace" in to(outbox, ADMIN)
    assert any("asked for more credits" in s for s in to(outbox, STAFF))
    assert not any("asked for more credits" in s for s in to(outbox, ADMIN))


# ------------------------------------------------------------ a workspace nobody is left in

WEEK_ONE = datetime(2026, 12, 2, 9, 0, tzinfo=UTC)  # ISO week 49
WEEK_TWO = WEEK_ONE + timedelta(days=7)  # ISO week 50
NAMES = {"suspended": "Zorblax Studio", "job": "Quentin Zorblax"}


def at(services: Services, outbox: LogEmail, now: datetime) -> NoticeService:
    c = services.container
    return NoticeService(
        AdminService(c.platform, c.identity, c.uow),
        c.identity,
        outbox,
        "https://app.example",
        now=lambda: now,
    )


def empty_workspace(
    services: Services,
    name: str,
    *,
    status: WorkspaceStatus = WorkspaceStatus.SUSPENDED,
    kind: WorkspaceKind = WorkspaceKind.SELLER,
    due: datetime | None = None,
) -> str:
    c = services.container
    created = create_workspace(c.uow, c.platform, name, kind=kind)
    if status is not WorkspaceStatus.ACTIVE:
        with c.platform() as p:
            p.workspaces.set_status(created.id, status, deletion_due_at=due)
            p.commit()
    return created.id


def staff_bell(services: Services) -> list[dict[str, Any]]:
    with services.container.identity() as ids:
        staff = next(u for u in ids.users.all() if u.email == STAFF)
        return [
            n.data
            for n in ids.notifications.for_user(staff.id)
            if str(n.data.get("key", "")).startswith("nobody:")
        ]


def nobody(outbox: LogEmail) -> list[Any]:
    return [m for m in outbox.sent if m.to == STAFF and "nobody left" in m.subject]


def test_staff_hear_of_a_suspended_empty_workspace_once_a_week_both_kinds(
    app_and_services: tuple[FastAPI, Services], notices: NoticeService, outbox: LogEmail
) -> None:
    _, services = app_and_services
    seller = empty_workspace(services, NAMES["suspended"])
    seeker = empty_workspace(services, NAMES["job"], kind=WorkspaceKind.JOB_SEEKER)
    notice = at(services, outbox, WEEK_ONE)
    assert notice.run()["staff"] == 2
    mails = nobody(outbox)
    assert len(mails) == 2 and {m.subject for m in mails} == {"A customer has nobody left in it"}
    assert {b["link"] for b in staff_bell(services)} == {
        f"/admin/customers/{seller}",
        f"/admin/customers/{seeker}",
    }
    assert any(f"https://app.example/admin/customers/{seller}" in m.text for m in mails)
    notice.run()  # the same week: nothing again
    assert len(nobody(outbox)) == 2 and len(staff_bell(services)) == 2
    at(services, outbox, WEEK_ONE + timedelta(days=3)).run()  # still week 49
    assert len(nobody(outbox)) == 2
    at(services, outbox, WEEK_TWO).run()  # the next week: told again
    assert len(nobody(outbox)) == 4 and len(staff_bell(services)) == 4


def test_the_notice_names_neither_the_workspace_nor_the_person(
    app_and_services: tuple[FastAPI, Services], notices: NoticeService, outbox: LogEmail
) -> None:
    _, services = app_and_services
    empty_workspace(services, NAMES["suspended"])
    empty_workspace(services, NAMES["job"], kind=WorkspaceKind.JOB_SEEKER)
    at(services, outbox, WEEK_ONE).run()
    texts = [m.subject + "\n" + m.text for m in nobody(outbox)]
    texts += [f"{b['title']}\n{b['text']}" for b in staff_bell(services)]
    assert len(texts) == 4
    for text in texts:
        for name in (*NAMES.values(), "Zorblax", "Quentin"):
            assert name.lower() not in text.lower()


def test_no_notice_for_a_workspace_that_is_active_has_a_member_or_is_to_be_deleted(
    app_and_services: tuple[FastAPI, Services], notices: NoticeService, outbox: LogEmail
) -> None:
    app, services = app_and_services
    empty_workspace(services, "Active Empty", status=WorkspaceStatus.ACTIVE)
    empty_workspace(services, "Paused Empty", status=WorkspaceStatus.PAUSED)
    with_member = empty_workspace(services, "Has A Member")
    add_user(app, "someone@customer.example", with_member, MembershipRole.ADMIN)
    empty_workspace(
        services,
        "Scheduled Away",
        status=WorkspaceStatus.PENDING_DELETION,
        due=WEEK_ONE + timedelta(days=30),
    )
    assert at(services, outbox, WEEK_ONE).run()["staff"] == 0
    assert nobody(outbox) == [] and staff_bell(services) == []


def test_the_notice_stops_when_the_workspace_is_restored_or_gets_a_member(
    app_and_services: tuple[FastAPI, Services], notices: NoticeService, outbox: LogEmail
) -> None:
    app, services = app_and_services
    c = services.container
    restored, joined = empty_workspace(services, "First"), empty_workspace(services, "Second")
    at(services, outbox, WEEK_ONE).run()
    assert len(nobody(outbox)) == 2
    with c.platform() as p:
        p.workspaces.set_status(restored, WorkspaceStatus.ACTIVE)
        p.commit()
    add_user(app, "back@customer.example", joined, MembershipRole.ADMIN)
    at(services, outbox, WEEK_TWO).run()
    assert len(nobody(outbox)) == 2  # neither is told of again


def test_a_deleted_account_that_leaves_a_workspace_empty_reaches_staff_end_to_end(
    api: Api,
    app_and_services: tuple[FastAPI, Services],
    notices: NoticeService,
    outbox: LogEmail,
) -> None:
    _, services = app_and_services
    assert at(services, outbox, WEEK_ONE).run()["staff"] == 0
    assert api.post("/api/auth/account/delete", json={"password": PASSWORD}).status_code == 204
    assert at(services, outbox, WEEK_ONE).run()["staff"] == 1
    [mail] = nobody(outbox)
    assert services.workspace_id in mail.text and "acme" not in (mail.subject + mail.text).lower()
    [bell] = staff_bell(services)
    assert bell["link"] == f"/admin/customers/{services.workspace_id}"
    assert at(services, outbox, WEEK_ONE).run()["staff"] == 0  # once this week


def test_every_notice_is_html_plus_text_and_staff_alerts_name_no_customer(
    api: Api, app_and_services: tuple[FastAPI, Services], notices: NoticeService, outbox: LogEmail
) -> None:
    _, services = app_and_services
    use(services, 43)
    notices.run()
    notices.to_staff("The hunter key is being refused", "9 calls were rejected.", key="k1")
    assert outbox.sent
    for mail in outbox.sent:
        assert mail.html and '<html lang="en"' in mail.html
        assert "https://app.example/" in mail.text and mail.text.count("-- \n") == 1
    admin_mail = next(m for m in outbox.sent if m.to == ADMIN and "running low" in m.subject)
    assert admin_mail.text.startswith("Hi") and "AI credits left" in admin_mail.text
    alert = next(m for m in outbox.sent if m.to == STAFF and "hunter" in m.subject)
    assert alert.text.startswith("9 calls were rejected.") and "UTC" in alert.text
    assert "https://app.example/admin" in alert.text and not alert.text.startswith("Hi")


# ------------------------------------------------------------------ the chat apps announcement


def chat_bell(services: Services, workspace_id: str) -> list[str]:
    with services.container.identity() as ids:
        admin = next(u for u in ids.users.all() if u.email == ADMIN)
        return [
            n.data["text"]
            for n in ids.notifications.for_user(admin.id)
            if n.workspace_id == workspace_id and n.data.get("key") == "chat_apps:announce"
        ]


def chat_notices(
    services: Services, outbox: LogEmail, *, enabled: bool = True, base: str = "https://app.example"
) -> NoticeService:
    c = services.container
    return NoticeService(
        AdminService(c.platform, c.identity, c.uow), c.identity, outbox, base, mcp_enabled=enabled
    )


def test_chat_apps_are_announced_once_in_the_bell_only(
    api: Api, app_and_services: tuple[FastAPI, Services], outbox: LogEmail
) -> None:
    _, services = app_and_services
    n = chat_notices(services, outbox)
    outbox.sent.clear()
    n.run()
    assert chat_bell(services, services.workspace_id) == [
        "New: ask about your accounts from Claude, ChatGPT or Gemini."
    ]
    n.run()
    assert len(chat_bell(services, services.workspace_id)) == 1
    assert not any("Claude" in m.subject for m in outbox.sent)


def test_chat_apps_are_not_announced_with_a_token_or_when_the_server_is_off(
    api: Api, app_and_services: tuple[FastAPI, Services], outbox: LogEmail
) -> None:
    _, services = app_and_services
    chat_notices(services, outbox, enabled=False).run()
    chat_notices(services, outbox, base="http://app.example").run()
    assert chat_bell(services, services.workspace_id) == []
    assert api.post("/api/integrations/mcp/tokens", json={"name": "Claude"}).status_code == 201
    chat_notices(services, outbox).run()
    assert chat_bell(services, services.workspace_id) == []


def test_chat_apps_notice_for_a_job_seeker_says_job_search(
    api: Api, app_and_services: tuple[FastAPI, Services], outbox: LogEmail
) -> None:
    _, services = app_and_services
    c = services.container
    ws = create_workspace(c.uow, c.platform, "Seeker", kind=WorkspaceKind.JOB_SEEKER)
    with c.identity() as ids:
        admin = next(u for u in ids.users.all() if u.email == ADMIN)
        ids.memberships.add(ws.id, admin.id, MembershipRole.ADMIN)
        ids.commit()
    chat_notices(services, outbox).run()
    assert chat_bell(services, ws.id) == [
        "New: ask about your job search from Claude, ChatGPT or Gemini."
    ]
