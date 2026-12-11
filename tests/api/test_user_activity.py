"""The staff's user activity log: what is recorded where, that recording never breaks the action,
consent and first-touch attribution, and the console's list and exports (staff only)."""

from __future__ import annotations

import csv
import io
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from outbound.api.deps import Services
from outbound.domain.enums import ActivityCategory, MembershipRole, PlatformRole
from outbound.services.activity import ActivityRecorder
from tests.api.conftest import ADMIN, HEADERS, PASSWORD, Api, add_user, sign_in
from tests.api.test_endpoints import BODY, seed_review
from tests.api.test_identity import NEW_PASSWORD, accept, link_token
from tests.api.test_mcp import call, token_for

STAFF = "ops@platform.example"
MEMBER = "member@customer.example"


def events(app: FastAPI, **filters: Any) -> list[dict[str, Any]]:
    with app.state.container.identity() as ids:
        return ids.activity.recent(limit=500, **filters)  # type: ignore[no-any-return]


def named(app: FastAPI, event: str) -> list[dict[str, Any]]:
    return [e for e in events(app) if e["event"] == event]


@pytest.fixture
def app(app_and_services: tuple[FastAPI, Services]) -> FastAPI:
    return app_and_services[0]


@pytest.fixture
def staff(app: FastAPI) -> Api:
    add_user(app, STAFF, platform_role=PlatformRole.ADMIN)
    return sign_in(app, STAFF)


# ------------------------------------------------------------------ recording


def test_a_failed_write_is_logged_and_swallowed() -> None:
    def broken() -> Any:
        raise RuntimeError("database is down")

    recorder = ActivityRecorder(broken)  # type: ignore[arg-type]
    recorder.record("draft_approved", ActivityCategory.REVIEW, user_id="u1")  # does not raise
    recorder.record_onboarding_if_complete(done=True, workspace_id="w1")


def test_an_action_still_works_when_recording_fails(
    app: FastAPI, ws: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*_: object, **__: object) -> None:
        raise RuntimeError("no table")

    monkeypatch.setattr("outbound.db.identity.UserActivityRepository.record", fail)
    response = TestClient(app).post(
        "/api/auth/login", json={"email": ADMIN, "password": PASSWORD}, headers=HEADERS
    )
    assert response.status_code == 200


def test_sign_in_out_and_failures_are_recorded_and_attribution_is_kept_once(
    app: FastAPI, ws: str
) -> None:
    client = TestClient(app)
    bad = {"email": ADMIN, "password": "not the password at all"}
    assert client.post("/api/auth/login", json=bad, headers=HEADERS).status_code == 401
    first = {"utm_source": "newsletter", "utm_campaign": "launch", "intent": "customer"}
    body = {"email": ADMIN, "password": PASSWORD, "attribution": first}
    assert client.post("/api/auth/login", json=body, headers=HEADERS).status_code == 200
    body["attribution"] = {"utm_source": "ads"}
    assert client.post("/api/auth/login", json=body, headers=HEADERS).status_code == 200
    assert client.post("/api/auth/logout", headers=HEADERS).status_code == 204

    [failed] = named(app, "user_sign_in_failed")
    assert failed["properties"] == {"reason": "bad_password"} and failed["category"] == "auth"
    signed = named(app, "user_signed_in")
    assert len(signed) == 2 and signed[0]["properties"] == {"method": "password"}
    assert signed[0]["user_id"] and signed[0]["channel"] == "web"
    assert len(named(app, "user_signed_out")) == 1
    with app.state.container.identity() as ids:
        user = ids.users.by_email(ADMIN)
    assert user is not None and user.attribution == first  # the first touch, not the later one


def test_accepting_an_invitation_records_consent_and_attribution(
    app: FastAPI, api: Api, outbox: Any, ws: str
) -> None:
    api.post("/api/team/invitations", json={"email": "pat@customer.example"})
    token = link_token(outbox, "invite")
    _, joined = accept(
        app, token, name="Pat", password=NEW_PASSWORD, accept_terms=True,
        marketing_opt_in=True, attribution={"utm_source": "partner", "referrer": "x.example"},
    )  # fmt: skip
    assert joined.status_code == 200, joined.text
    assert joined.json()["user"]["marketing_opt_in"] is True
    [accepted] = named(app, "invitation_accepted")
    assert accepted["workspace_id"] == ws and accepted["actor_role"] == "member"
    assert accepted["workspace_kind"] == "seller"
    assert accepted["properties"] == {"has_workspace": True, "role": "member"}
    assert accepted["attribution"] == {"utm_source": "partner", "referrer": "x.example"}


def test_a_person_changes_their_marketing_consent(api: Api, app: FastAPI) -> None:
    assert api.get("/api/auth/me").json()["user"]["marketing_opt_in"] is False
    changed = api.patch("/api/me/marketing", json={"marketing_opt_in": True})
    assert changed.status_code == 200 and changed.json()["marketing_opt_in"] is True
    assert api.get("/api/auth/me").json()["user"]["marketing_opt_in"] is True
    [event] = named(app, "marketing_preference_changed")
    assert event["properties"] == {"opt_in": True}
    assert TestClient(app).patch(
        "/api/me/marketing", json={"marketing_opt_in": True}
    ).status_code in (
        401,
        403,
    )


def test_approving_a_draft_records_it_with_the_role_and_no_text(
    api: Api, app: FastAPI, ws: str
) -> None:
    _, mid = seed_review(app.state.container.uow, ws)
    edited = BODY.replace("Would a call help?", "Open for a call?")
    assert api.post(f"/api/review/{mid}/approve", json={"edited_body": edited}).status_code == 200
    [approved] = named(app, "draft_approved")
    assert approved["workspace_id"] == ws and approved["actor_role"] == "admin"
    assert approved["category"] == "review" and approved["channel"] == "web"
    assert approved["properties"]["edited"] is True
    assert "Open for a call" not in str(approved["properties"])


def test_a_chat_app_suggestion_click_is_recorded_with_its_source_only(
    api: Api, app: FastAPI, ws: str
) -> None:
    assert api.post("/api/activity/nudge", json={"source": "desk_card"}).status_code == 204
    add_user(app, MEMBER, ws, role=MembershipRole.MEMBER)
    member = sign_in(app, MEMBER, ws)
    assert member.post("/api/activity/nudge", json={"source": "network_hint"}).status_code == 204
    clicks = named(app, "nudge_clicked")
    assert sorted(c["properties"]["source"] for c in clicks) == ["desk_card", "network_hint"]
    for click in clicks:
        assert click["workspace_id"] == ws and click["category"] == "integrations"
        assert set(click["properties"]) == {"source"}
        assert "customer.example" not in str(click["properties"])


def test_a_suggestion_click_from_an_unknown_place_is_refused(api: Api, app: FastAPI) -> None:
    assert api.post("/api/activity/nudge", json={"source": "banner"}).status_code == 422
    extra = api.post("/api/activity/nudge", json={"source": "desk_card", "email": "x@y.example"})
    assert extra.status_code == 422
    assert not named(app, "nudge_clicked")


def test_staff_looking_in_are_not_counted_as_clicking(app: FastAPI, ws: str) -> None:
    add_user(app, "super@platform.example", platform_role=PlatformRole.SUPERADMIN)
    viewer = sign_in(app, "super@platform.example", ws)
    assert viewer.post("/api/activity/nudge", json={"source": "onboarding"}).status_code == 204
    assert not named(app, "nudge_clicked")


@pytest.fixture
def mcp_client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as client:
        yield client


def test_a_chat_app_call_is_recorded_on_the_mcp_channel(
    mcp_client: TestClient, app: FastAPI, ws: str
) -> None:
    token = token_for(app, ADMIN, ws)
    call(mcp_client, token, "search_leads")
    [called] = named(app, "mcp_tool_called")
    assert called["channel"] == "mcp" and called["workspace_id"] == ws
    assert called["properties"]["tool"] == "search_leads"
    assert called["properties"]["outcome"] == "ok"
    assert named(app, "mcp_token_created")


def test_onboarding_is_recorded_once_per_workspace(app: FastAPI, ws: str) -> None:
    recorder = ActivityRecorder(app.state.container.identity)
    for _ in range(2):
        recorder.record_onboarding_if_complete(done=True, workspace_id=ws, user_id=None)
    assert len(named(app, "onboarding_completed")) == 1


# ------------------------------------------------------------------ the console


def test_only_staff_read_and_export_the_activity_log(app: FastAPI, api: Api, ws: str) -> None:
    add_user(app, MEMBER, ws, role=MembershipRole.MEMBER)
    member = sign_in(app, MEMBER, ws)
    for path in (
        "/api/admin/activity",
        "/api/admin/activity.csv",
        "/api/admin/activity/audience.csv",
    ):
        assert member.get(path).status_code == 403
        assert api.get(path).status_code == 403  # a workspace admin is not staff


def test_staff_list_filter_and_export_activity(app: FastAPI, api: Api, staff: Api, ws: str) -> None:
    api.patch("/api/me/marketing", json={"marketing_opt_in": True})
    _, mid = seed_review(app.state.container.uow, ws)
    api.post(f"/api/review/{mid}/approve", json={"acknowledge_flag": True})

    listed = staff.get("/api/admin/activity").json()
    assert {"draft_approved", "user_signed_in"} <= {e["event"] for e in listed}
    assert all(e["user_email"] != STAFF for e in listed)  # staff are left out by default
    assert STAFF in {
        e["user_email"] for e in staff.get("/api/admin/activity?include_staff=true").json()
    }
    reviews = staff.get("/api/admin/activity?category=review").json()
    assert [e["event"] for e in reviews] == ["draft_approved"]
    assert reviews[0]["user_email"] == ADMIN and reviews[0]["workspace_name"]
    assert staff.get("/api/admin/activity?q=draft_appr").json()[0]["event"] == "draft_approved"

    exported = staff.get("/api/admin/activity.csv?marketing_only=true")
    assert exported.headers["content-type"].startswith("text/csv")
    rows = list(csv.DictReader(io.StringIO(exported.text)))
    assert rows and {r["email"] for r in rows} == {ADMIN}

    audience = staff.get("/api/admin/activity/audience.csv")
    people = list(csv.DictReader(io.StringIO(audience.text)))
    assert [p["email"] for p in people] == [ADMIN]  # opted in, active, not staff
    assert people[0]["drafts_approved"] == "1"
    assert people[0]["lifecycle_stage"] == "activated"
    everyone = staff.get("/api/admin/activity/audience.csv?marketing_only=false").text
    assert STAFF in everyone


def test_deleting_an_account_detaches_its_activity(app: FastAPI, ws: str) -> None:
    user_id = add_user(app, "gone@customer.example", ws, role=MembershipRole.MEMBER)
    sign_in(app, "gone@customer.example", ws)
    assert events(app, user_id=user_id)
    ids: Any = app.state.identity
    ids.delete_account(user_id, by=user_id, password=PASSWORD)
    assert events(app, user_id=user_id) == []
    assert any(e["event"] == "account_deleted" and e["user_id"] is None for e in events(app))
