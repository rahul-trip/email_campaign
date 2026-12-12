"""Conversations between people and platform staff, and in-app feedback (migration 0065)."""

from __future__ import annotations

import base64
import importlib.util
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType

import pytest
import structlog
from fastapi import FastAPI

from outbound.api.deps import Services
from outbound.domain.enums import MembershipRole, PlatformRole
from outbound.providers.adapters.transactional_email import LogEmail
from outbound.services.conversations import ConversationHousekeeping
from tests.api.conftest import Api, add_user, sign_in
from tests.api.test_admin import audited

STAFF = "staff@platform.example"
MEMBER = "pat@customer.example"
SECRET_WORDS = "my-very-private-sentence-about-pricing"
PNG = "data:image/png;base64," + base64.b64encode(b"\x89PNG-small").decode()


@pytest.fixture
def staff(app_and_services: tuple[FastAPI, Services]) -> Api:
    app, _ = app_and_services
    add_user(app, STAFF, platform_role=PlatformRole.ADMIN)
    return sign_in(app, STAFF)


@pytest.fixture
def member(app_and_services: tuple[FastAPI, Services], ws: str) -> Api:
    app, _ = app_and_services
    add_user(app, MEMBER, ws, MembershipRole.MEMBER)
    return sign_in(app, MEMBER, ws)


def backfill_module() -> ModuleType:
    path = Path(__file__).resolve().parents[2] / "outbound/db/migrations/versions"
    spec = importlib.util.spec_from_file_location("m0065", path / "0065_conversations.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def feedback(api: Api, **over: object) -> object:
    body: dict[str, object] = {
        "text": SECRET_WORDS,
        "page": "/w/acme/review?token=abc",
        "context": {
            "app_version": "1.2.3", "browser": "Firefox 140", "viewport": "1280x800",
            "errors": [{"request_id": "r1", "status": 500}],
        },
    }  # fmt: skip
    return api.post("/api/feedback", json={**body, **over})


def bell(api: Api, kind: str) -> list[dict]:  # type: ignore[type-arg]
    return [n for n in api.get("/api/me/notifications").json()["items"] if n["kind"] == kind]


# ------------------------------------------------------------------ feedback


def test_feedback_with_text_only_chip_only_and_a_screenshot_with_highlight(
    member: Api, staff: Api
) -> None:
    assert feedback(member).status_code == 201  # type: ignore[attr-defined]
    chip = member.post(
        "/api/feedback", json={"chip": "something_is_wrong", "page": "/w/acme/approve"}
    )
    assert chip.status_code == 201
    shot = feedback(
        member, screenshot=PNG, highlight={"x": 0.1, "y": 0.2, "w": 0.3, "h": 0.4}
    ).json()  # type: ignore[attr-defined]
    thread = staff.get(f"/api/admin/conversations/{shot['id']}").json()
    assert thread["kind"] == "feedback" and thread["has_screenshot"]
    assert thread["data"]["highlight"] == {"x": 0.1, "y": 0.2, "w": 0.3, "h": 0.4}
    assert thread["data"]["page"] == "/w/acme/review"  # the query string is dropped
    assert thread["data"]["errors"] == [{"request_id": "r1", "status": 500}]
    assert thread["messages"][0]["body"] == SECRET_WORDS and not thread["messages"][0]["from_staff"]
    image = staff.get(thread["screenshot_url"])
    assert image.status_code == 200 and image.headers["content-type"] == "image/png"
    assert image.content == b"\x89PNG-small"
    only_chip = staff.get(f"/api/admin/conversations/{chip.json()['id']}").json()
    assert only_chip["messages"] == []
    assert only_chip["title"] == "Feedback on Approve: Something is wrong"


def test_feedback_needs_a_chip_or_text_and_a_small_real_image(member: Api) -> None:
    assert member.post("/api/feedback", json={"page": "/w/a/b"}).status_code == 422
    assert member.post("/api/feedback", json={"text": " ", "page": "/w/a/b"}).status_code == 422
    alone = member.post("/api/feedback", json={"page": "/w/a/b", "screenshot": PNG})
    assert alone.status_code == 201  # a screenshot on its own is enough
    big = "data:image/webp;base64," + base64.b64encode(b"x" * 1_500_001).decode()
    refused = feedback(member, screenshot=big)
    assert refused.status_code == 413  # type: ignore[attr-defined]
    assert "too large" in refused.json()["detail"]  # type: ignore[attr-defined]
    assert feedback(member, screenshot="data:text/html;base64,AAAA").status_code == 422  # type: ignore[attr-defined]
    assert feedback(member, screenshot="not a data url").status_code == 422  # type: ignore[attr-defined]


def test_feedback_is_rate_limited_per_person(member: Api) -> None:
    codes = [feedback(member).status_code for _ in range(11)]  # type: ignore[attr-defined]
    assert codes[:10] == [201] * 10 and codes[10] == 429


def test_feedback_logs_no_message_text_and_records_clean_activity(
    member: Api, services: Services, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("DEBUG")
    with structlog.testing.capture_logs() as captured:
        assert feedback(member, screenshot=PNG).status_code == 201  # type: ignore[attr-defined]
    seen = repr(captured) + caplog.text
    assert SECRET_WORDS not in seen and MEMBER not in seen
    with services.container.identity() as ids:
        events = ids.activity.recent(event="feedback_sent", limit=5)
    assert events and events[0]["properties"] == {
        "chip": None,
        "has_text": True,
        "has_screenshot": True,
    }


# ------------------------------------------------------------------ people read and reply


def test_a_person_sees_only_their_own_conversations(
    member: Api, api: Api, app_and_services: tuple[FastAPI, Services]
) -> None:
    mine = feedback(member).json()["id"]  # type: ignore[attr-defined]
    assert [c["id"] for c in member.get("/api/me/conversations").json()] == [mine]
    assert api.get("/api/me/conversations").json() == []
    assert api.get(f"/api/me/conversations/{mine}").status_code == 404
    assert (
        api.post(f"/api/me/conversations/{mine}/messages", json={"body": "hi"}).status_code == 404
    )
    got = member.get(f"/api/me/conversations/{mine}").json()
    assert got["messages"][0]["body"] == SECRET_WORDS and got["status"] == "waiting"
    assert "person" not in got and "data" not in got  # staff-only fields


def test_a_staff_reply_reaches_the_bell_and_the_email_and_a_user_reply_alerts_staff(
    member: Api, staff: Api, outbox: LogEmail, services: Services
) -> None:
    cid = member.post("/api/requests", json={"kind": "question", "text": "Can I get more?"}).json()[
        "id"
    ]
    alerts = bell(staff, "platform_alert")
    alert = [n for n in alerts if n["data"]["title"].startswith("A customer")]
    assert alert and "Can I get more" not in str(alert) and MEMBER not in str(alert)
    sent_before = len(outbox.sent)
    replied = staff.post(f"/api/admin/conversations/{cid}/reply", json={"body": "Yes, soon."})
    assert replied.status_code == 200 and replied.json()["status"] == "answered"
    [note] = bell(member, "staff_reply")
    assert note["data"]["conversation_id"] == cid and "thread=" in note["data"]["link"]
    [mail] = outbox.sent[sent_before:]
    assert mail.to == MEMBER and mail.subject == "The Outbound team replied"
    assert "Yes, soon." not in mail.text and "Open your messages" in mail.text
    assert len(audited(services, "conversation_replied")) == 1
    back = member.post(f"/api/me/conversations/{cid}/messages", json={"body": "Thanks!"})
    assert back.status_code == 200 and back.json()["status"] == "waiting"
    assert [m["from_staff"] for m in back.json()["messages"]] == [False, True, False]
    titles = [n["data"]["title"] for n in bell(staff, "platform_alert")]
    assert "A customer replied to the team" in titles


# ------------------------------------------------------------------ requests and the old routes


def test_the_old_credit_request_route_still_answers_and_makes_a_conversation(
    member: Api, staff: Api, services: Services
) -> None:
    asked = member.post("/api/usage/request-credits", json={"amount": 500, "note": "pilot week"})
    assert asked.status_code == 202
    assert asked.json() == {"detail": "Your request was sent to the team."}
    assert member.post("/api/usage/request-credits", json={}).status_code == 422
    [row] = member.get("/api/me/conversations").json()
    assert row["kind"] == "credits" and row["title"] == "Asked for 500 more AI credits"
    assert len(audited(services, "credits_requested")) == 1  # the audit row is unchanged
    # a staff grant by the old route settles it
    granted = staff.post(
        f"/api/admin/customers/{services.workspace_id}/grants", json={"amount": 10}
    )
    assert granted.status_code == 201
    assert member.get("/api/me/conversations").json()[0]["status"] == "done"


def test_the_old_workspace_request_route_still_answers_and_makes_a_conversation(
    app_and_services: tuple[FastAPI, Services], staff: Api
) -> None:
    app, _ = app_and_services
    add_user(app, "nobody@customer.example")
    person = sign_in(app, "nobody@customer.example")
    asked = person.post("/api/me/workspace-request", json={"name": "Again Ltd", "note": "please"})
    assert asked.status_code == 201 and asked.json()["name"] == "Again Ltd"
    [row] = person.get("/api/me/conversations").json()
    assert row["kind"] == "new_workspace" and row["workspace_id"] is None
    assert any(
        i["id"] == row["id"] and i["type"] == "conversation"
        for i in staff.get("/api/admin/board").json()
    )
    approved = staff.post(f"/api/admin/conversations/{row['id']}/approve-workspace")
    assert approved.status_code == 200 and approved.json()["status"] == "done"
    assert [w["name"] for w in person.get("/api/auth/me").json()["workspaces"]] == ["Again Ltd"]
    assert person.get("/api/me/workspace-request").json() is None


def test_the_new_request_route_takes_credits_more_time_and_questions(member: Api) -> None:
    assert member.post("/api/requests", json={"kind": "credits", "credits": 200}).status_code == 201
    assert member.post("/api/requests", json={"kind": "more_time"}).status_code == 201
    assert member.post("/api/requests", json={"kind": "question"}).status_code == 422
    assert member.post("/api/requests", json={"kind": "feedback"}).status_code == 422
    kinds = {c["kind"] for c in member.get("/api/me/conversations").json()}
    assert kinds == {"credits", "more_time"}


# ------------------------------------------------------------------ staff actions


def test_grant_extend_and_approve_reuse_the_services_and_post_a_message(
    member: Api, staff: Api, services: Services
) -> None:
    cid = member.post("/api/requests", json={"kind": "credits", "credits": 50}).json()["id"]
    out = staff.post(f"/api/admin/conversations/{cid}/grant-credits", json={"amount": 50})
    assert out.status_code == 200, out.text
    assert out.json()["messages"][-1]["from_staff"] and "50" in out.json()["messages"][-1]["body"]
    assert out.json()["status"] == "answered"
    assert len(audited(services, "credits_granted", services.workspace_id)) == 1  # the service's
    assert len(audited(services, "conversation_action")) == 1
    until = (datetime.now(UTC) + timedelta(days=40)).isoformat()
    with services.container.platform() as p:
        p.plans.set_plan(
            services.workspace_id, "free", started_at=datetime.now(UTC),
            access_until=datetime.now(UTC) + timedelta(days=2),
        )  # fmt: skip
        p.commit()
    ext = staff.post(f"/api/admin/conversations/{cid}/extend", json={"until": until})
    assert ext.status_code == 200, ext.text
    assert len(audited(services, "access_extended", services.workspace_id)) == 1
    assert len(bell(member, "staff_reply")) == 2
    assert (
        staff.post(f"/api/admin/conversations/{cid}/approve-workspace").status_code == 409
    )  # not a workspace request


def test_done_and_dismiss_close_a_conversation_and_are_audited(
    member: Api, staff: Api, services: Services
) -> None:
    a = member.post("/api/requests", json={"kind": "more_time"}).json()["id"]
    b = member.post("/api/requests", json={"kind": "credits", "credits": 9}).json()["id"]
    assert staff.post(f"/api/admin/conversations/{a}/done").json()["status"] == "done"
    dismissed = staff.post(f"/api/admin/conversations/{b}/dismiss", json={"reason": "duplicate"})
    assert dismissed.json()["dismiss_reason"] == "duplicate"
    assert len(audited(services, "conversation_done")) == 1
    assert len(audited(services, "conversation_dismissed")) == 1
    assert staff.get("/api/admin/board").json() == []
    assert {i["id"] for i in staff.get("/api/admin/board?status=done").json()} == {a, b}


def test_the_board_mixes_conversations_and_issues_and_filters(
    member: Api, staff: Api, services: Services
) -> None:
    from outbound.domain.platform_issues import IssueKind, ReplyIssue

    with services.container.platform() as p:
        p.issues.record(
            ReplyIssue(IssueKind.REPLY_CUT_OFF, "tiny-1", "step", 123, None), datetime.now(UTC)
        )
        p.commit()
    feedback(member)
    member.post("/api/requests", json={"kind": "more_time"})
    board = staff.get("/api/admin/board").json()
    assert sorted(i["type"] for i in board) == ["conversation", "conversation", "issue"]
    assert all(i["title"] and "age_seconds" in i for i in board)
    ws_names = {i["workspace_name"] for i in board if i["type"] == "conversation"}
    assert len(ws_names) == 1 and None not in ws_names

    def kinds(q: str) -> list[str]:
        return sorted(i["kind"] for i in staff.get(f"/api/admin/board?{q}").json())

    assert kinds("filter=feedback") == ["feedback"]
    assert kinds("filter=requests") == ["more_time"]
    assert [i["type"] for i in staff.get("/api/admin/board?filter=platform").json()] == ["issue"]
    assert staff.get("/api/admin/board?filter=nope").status_code == 422
    waiting = staff.get("/api/admin/board?status=waiting").json()
    assert {i["type"] for i in waiting} == {"conversation"}


def test_members_are_refused_on_the_admin_routes(member: Api) -> None:
    cid = feedback(member).json()["id"]  # type: ignore[attr-defined]
    for method, path in (
        ("get", "/api/admin/board"),
        ("get", f"/api/admin/conversations/{cid}"),
        ("get", f"/api/admin/conversations/{cid}/screenshot"),
        ("post", f"/api/admin/conversations/{cid}/reply"),
        ("post", f"/api/admin/conversations/{cid}/done"),
        ("post", f"/api/admin/conversations/{cid}/dismiss"),
        ("post", f"/api/admin/conversations/{cid}/grant-credits"),
        ("post", f"/api/admin/conversations/{cid}/extend"),
        ("post", f"/api/admin/conversations/{cid}/approve-workspace"),
    ):
        got = getattr(member, method)(path, **({"json": {}} if method == "post" else {}))
        assert got.status_code in (401, 403), (path, got.status_code)


# ------------------------------------------------------------------ retention and deletion


def test_retention_deletes_only_old_screenshots(
    member: Api, staff: Api, services: Services
) -> None:
    old = feedback(member, screenshot=PNG).json()["id"]  # type: ignore[attr-defined]
    fresh = feedback(member, screenshot=PNG).json()["id"]  # type: ignore[attr-defined]
    with services.container.identity() as ids:
        # age the first screenshot to 181 days
        from sqlalchemy import update

        from outbound.db.models import ConversationAttachmentRow

        ids.session.execute(
            update(ConversationAttachmentRow)
            .where(ConversationAttachmentRow.conversation_id == old)
            .values(created_at=datetime.now(UTC) - timedelta(days=181))
        )
        ids.commit()
    assert ConversationHousekeeping(services.container.identity).prune() == 1
    assert staff.get(f"/api/admin/conversations/{old}/screenshot").status_code == 404
    assert staff.get(f"/api/admin/conversations/{fresh}/screenshot").status_code == 200
    assert staff.get(f"/api/admin/conversations/{old}").json()["has_screenshot"] is False


def test_deleting_an_account_deletes_its_conversations(
    member: Api, services: Services, app_and_services: tuple[FastAPI, Services]
) -> None:
    cid = feedback(member, screenshot=PNG).json()["id"]  # type: ignore[attr-defined]
    with services.container.identity() as ids:
        user = ids.users.by_email(MEMBER)
        assert user is not None
        ids.conversations.delete_for_user(user.id)
        ids.users.delete(user.id)
        ids.commit()
    with services.container.identity() as ids:
        assert ids.conversations.get(cid) is None
        assert ids.conversations.attachment(cid) is None
        assert ids.conversations.messages(cid) == []


# ------------------------------------------------------------------ the backfill


def test_the_backfill_carries_open_requests_once(services: Services, ws: str, member: Api) -> None:
    migration = backfill_module()
    with services.container.identity() as ids:
        user = ids.users.by_email(MEMBER)
        assert user is not None
        ids.audit.record(
            "credits_requested",
            actor_user_id=user.id,
            workspace_id=ws,
            note="old ask",
            data={"amount": 300},
        )
        ids.audit.record(
            "workspace_requested",
            actor_user_id=user.id,
            target_type="user",
            target_id=user.id,
            note="a workspace please",
            data={"name": "Old Co", "kind": "seller"},
        )
        ids.commit()
    engine = services.container.engine
    with engine.begin() as connection:
        first = migration.backfill(connection)
        second = migration.backfill(connection)
    assert first == 2 and second == 0
    with services.container.identity() as ids:
        mine = {c.kind.value: c for c in ids.conversations.for_user(user.id)}
        assert set(mine) == {"credits", "new_workspace"}
        assert mine["credits"].data["credits"] == 300
        assert [m.body for m in ids.conversations.messages(mine["credits"].id)] == ["old ask"]
        assert mine["new_workspace"].data["name"] == "Old Co"


def test_an_answered_request_is_not_carried(services: Services, ws: str, member: Api) -> None:
    migration = backfill_module()
    with services.container.identity() as ids:
        user = ids.users.by_email(MEMBER)
        assert user is not None
        ids.audit.record("credits_requested", actor_user_id=user.id, workspace_id=ws)
        ids.audit.record("credits_granted", actor_user_id=None, workspace_id=ws)
        ids.commit()
    engine = services.container.engine
    with engine.begin() as connection:
        assert migration.backfill(connection) == 0


# ------------------------------------------------------------------ board follow-ups


def test_people_filter_counts_and_customer_conversations(
    member: Api, staff: Api, services: Services
) -> None:
    feedback(member)
    member.post("/api/requests", json={"kind": "credits", "credits": 500})
    people = staff.get("/api/admin/board?filter=people").json()
    assert sorted(i["kind"] for i in people) == ["credits", "feedback"]
    assert staff.get("/api/admin/board/counts").json() == {"people_waiting": 2, "platform_open": 0}
    mine = member.get("/api/me/conversations").json()
    credits = next(i for i in mine if i["kind"] == "credits")
    assert credits["credits"] == 500 and credits["status"] == "waiting" and credits["created_at"]
    theirs = staff.get(f"/api/admin/customers/{services.workspace_id}/conversations").json()
    assert {i["id"] for i in theirs} == {i["id"] for i in mine}
    assert member.get("/api/admin/board/counts").status_code in (401, 403)


def test_a_second_waiting_request_is_refused_and_a_reply_reopens(member: Api, staff: Api) -> None:
    first = member.post("/api/requests", json={"kind": "credits", "credits": 100}).json()["id"]
    again = member.post("/api/requests", json={"kind": "credits", "credits": 200})
    assert again.status_code == 409
    assert again.json()["code"] == "already_waiting"
    assert again.json()["conversation_id"] == first
    assert member.post("/api/requests", json={"kind": "more_time"}).status_code == 201
    staff.post(f"/api/admin/conversations/{first}/reply", json={"body": "On it"})
    assert member.post("/api/requests", json={"kind": "credits", "credits": 5}).status_code == 201
    staff.post(f"/api/admin/conversations/{first}/done")
    back = member.post(f"/api/me/conversations/{first}/messages", json={"body": "Thanks"})
    assert back.status_code == 200 and back.json()["status"] == "waiting"
