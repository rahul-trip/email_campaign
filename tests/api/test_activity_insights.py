"""The staff Activity page's API: the paged log with chip counts, its facets and the insights.
All staff only; staff's own activity is always left out of the insights."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI

from outbound.api.deps import Services
from outbound.domain.activity_catalogue import CATALOGUE, GROUPS
from outbound.domain.enums import ActivityCategory, ActivityChannel, MembershipRole, PlatformRole
from tests.api.conftest import ADMIN, Api, add_user, sign_in

STAFF = "ops@platform.example"
MEMBER = "member@customer.example"
PATHS = ("/api/admin/activity/page", "/api/admin/activity/facets", "/api/admin/activity/insights")


@pytest.fixture
def app(app_and_services: tuple[FastAPI, Services]) -> FastAPI:
    return app_and_services[0]


@pytest.fixture
def staff(app: FastAPI) -> Api:
    add_user(app, STAFF, platform_role=PlatformRole.ADMIN)
    return sign_in(app, STAFF)


def record(
    app: FastAPI,
    event: str,
    *,
    user_id: str | None = None,
    workspace_id: str | None = None,
    at: datetime | None = None,
    channel: ActivityChannel = ActivityChannel.WEB,
    properties: dict[str, Any] | None = None,
) -> None:
    with app.state.container.identity() as ids:
        ids.activity.record(
            ActivityCategory.REVIEW, event, user_id=user_id, workspace_id=workspace_id,
            workspace_kind=ids.workspace_kind(workspace_id) if workspace_id else None,
            channel=channel, properties=properties, occurred_at=at,
        )  # fmt: skip
        ids.commit()


def admin_id(app: FastAPI) -> str:
    with app.state.container.identity() as ids:
        return str(ids.users.by_email(ADMIN).id)


def test_only_staff_read_the_three_routes(app: FastAPI, api: Api, ws: str) -> None:
    add_user(app, MEMBER, ws, role=MembershipRole.MEMBER)
    member = sign_in(app, MEMBER, ws)
    for path in PATHS:
        assert api.get(path).status_code == 403  # a workspace admin is not staff
        assert member.get(path).status_code == 403


def test_the_page_leaves_staff_out_labels_rows_and_counts_every_group(
    app: FastAPI, api: Api, staff: Api, ws: str
) -> None:
    uid = admin_id(app)
    record(app, "draft_approved", user_id=uid, workspace_id=ws, properties={"lead_count": 3})
    record(app, "some_new_event", user_id=uid, workspace_id=ws)
    body = staff.get("/api/admin/activity/page").json()
    assert set(body["counts"]) == {key for key, _ in GROUPS}
    assert body["total"] == sum(body["counts"].values())
    assert STAFF not in str(body["items"])  # staff are left out
    row = next(i for i in body["items"] if i["event"] == "draft_approved")
    assert row["label"] and row["group"] == CATALOGUE["draft_approved"].group
    assert row["properties_labelled"][0]["key"] == "lead_count"
    assert row["properties_labelled"][0]["value"] == "3"
    assert next(i for i in body["items"] if i["event"] == "some_new_event")["group"] == "other"


def test_group_counts_leave_out_the_group_filter_itself(
    app: FastAPI, api: Api, staff: Api, ws: str
) -> None:
    uid = admin_id(app)
    record(app, "draft_approved", user_id=uid, workspace_id=ws)
    record(app, "brand_new_unknown", user_id=uid, workspace_id=ws)
    everything = staff.get("/api/admin/activity/page").json()
    group = CATALOGUE["draft_approved"].group
    only = staff.get(f"/api/admin/activity/page?group={group}").json()
    assert only["counts"] == everything["counts"]  # every chip still shows what it would add
    assert only["total"] == everything["counts"][group]
    assert {i["group"] for i in only["items"]} == {group}
    other = staff.get("/api/admin/activity/page?group=other").json()
    assert "brand_new_unknown" in {i["event"] for i in other["items"]}  # not in the catalogue
    assert other["total"] == everything["counts"]["other"]


def test_search_runs_in_the_database_and_pages(app: FastAPI, api: Api, staff: Api, ws: str) -> None:
    uid = admin_id(app)
    base = datetime(2026, 1, 1, tzinfo=UTC)
    for i in range(5):
        record(app, "draft_approved", user_id=uid, workspace_id=ws, at=base + timedelta(hours=i))
    found = staff.get("/api/admin/activity/page?q=DRAFT_APPR&limit=2&offset=1").json()
    assert found["total"] == 5 and len(found["items"]) == 2 and found["offset"] == 1
    assert found["items"][0]["occurred_at"] > found["items"][1]["occurred_at"]  # newest first
    by_email = staff.get(f"/api/admin/activity/page?q={ADMIN.split('@')[0].upper()}").json()
    assert by_email["total"] > 0 and {i["user_email"] for i in by_email["items"]} == {ADMIN}
    assert staff.get("/api/admin/activity/page?q=zzz-no-such-thing").json()["total"] == 0
    assert staff.get("/api/admin/activity/page?limit=101").status_code == 422
    assert staff.get("/api/admin/activity/page?offset=-1").status_code == 422


def test_facets_list_customers_and_not_staff(app: FastAPI, api: Api, staff: Api, ws: str) -> None:
    body = staff.get("/api/admin/activity/facets").json()
    assert [p["email"] for p in body["people"]] == [ADMIN]  # the admin signed in; staff left out
    assert ws in {c["id"] for c in body["customers"]}
    assert [g[0] for g in body["groups"]] == [key for key, _ in GROUPS]
    assert {"web", "mcp"} <= set(body["channels"])


def test_insights_validate_window_and_zone(app: FastAPI, api: Api, staff: Api, ws: str) -> None:
    bad = staff.get("/api/admin/activity/insights?tz=Mars/Base")
    assert bad.status_code == 422 and "Unknown time zone" in bad.text
    assert staff.get("/api/admin/activity/insights?days=45").status_code == 422
    assert staff.get("/api/admin/activity/insights?kind=nope").status_code == 422


def test_old_zone_names_browsers_send_are_accepted(
    app: FastAPI, api: Api, staff: Api, ws: str
) -> None:
    """Chrome reports India as ``Asia/Calcutta``. The slim image's system zones lack such
    old aliases, so the ``tzdata`` package must ship with the app (it has them all)."""
    import importlib.resources

    assert importlib.resources.files("tzdata.zoneinfo").joinpath("Asia/Calcutta").is_file()
    for zone in ("Asia/Calcutta", "Asia/Kolkata", "US/Eastern"):
        assert staff.get(f"/api/admin/activity/insights?days=7&tz={zone}").status_code == 200


def test_insights_shape_and_staff_are_left_out(app: FastAPI, api: Api, staff: Api, ws: str) -> None:
    body = staff.get("/api/admin/activity/insights?days=7").json()
    assert len(body["trend"]) == 7 and len(body["channels"]) == 7
    assert len(body["heatmap"]) == 7 and all(len(r) == 24 for r in body["heatmap"])
    assert body["kpis"]["active_people"] == 1  # the admin; staff signed in too
    assert body["kpis"]["new_signups"] >= 1
    assert body["previous"]["active_people"] == 0
    assert {a["feature"] for a in body["adoption"]} >= {"review_drafts"}
    assert body["time_to_value"]["steps"][0]["step"] == "signed_up"
    assert body["time_to_value"]["steps"][0]["pct"] == 100
    assert len(body["retention"]) == 6
    assert body["retention"][-1]["weeks"][1:] == [None] * 5  # weeks that have not started
    assert body["engaged"][0]["email"] == ADMIN and body["engaged"][0]["active_days"] >= 1
    assert all(s["source"] for s in body["sources"])
    assert (
        staff.get("/api/admin/activity/insights?kind=job_seeker").json()["kpis"]["active_people"]
        == 0
    )


def test_days_and_hours_follow_the_time_zone(app: FastAPI, api: Api, staff: Api, ws: str) -> None:
    uid = admin_id(app)
    now = datetime.now(UTC)
    moment = (now - timedelta(days=1)).replace(hour=20, minute=30, second=0, microsecond=0)
    record(app, "draft_approved", user_id=uid, workspace_id=ws, at=moment)
    utc = staff.get("/api/admin/activity/insights?days=7").json()["heatmap"]
    tokyo = staff.get("/api/admin/activity/insights?days=7&tz=Asia/Tokyo").json()["heatmap"]
    assert utc[moment.weekday()][20] >= 1
    assert tokyo[(moment + timedelta(hours=9)).weekday()][5] >= 1  # 20:30 UTC is 05:30 next day


def test_a_chat_app_call_counts_in_the_channels(
    app: FastAPI, api: Api, staff: Api, ws: str
) -> None:
    uid = admin_id(app)
    record(app, "mcp_tool_called", user_id=uid, workspace_id=ws, channel=ActivityChannel.MCP)
    days = staff.get("/api/admin/activity/insights?days=7").json()["channels"]
    assert sum(d["chat_apps"] for d in days) == 1 and sum(d["web"] for d in days) >= 1
    adoption = {
        a["feature"]: a["pct"]
        for a in staff.get("/api/admin/activity/insights?days=7").json()["adoption"]
    }
    assert adoption["chat_apps"] == 100


def test_a_silent_customer_goes_quiet(app: FastAPI, api: Api, staff: Api, ws: str) -> None:
    uid = admin_id(app)
    old = datetime.now(UTC) - timedelta(days=40)
    with app.state.container.identity() as ids:
        ids.activity.record(ActivityCategory.REVIEW, "draft_approved", user_id=uid,
                            workspace_id=ws, occurred_at=old)  # fmt: skip
        ids.commit()
    body = staff.get("/api/admin/activity/insights").json()
    quiet = {q["workspace_id"]: q for q in body["going_quiet"]}
    assert quiet[ws]["days_quiet"] >= 39 and quiet[ws]["slug"]
    assert body["kpis"]["quiet_customers"] >= 1
