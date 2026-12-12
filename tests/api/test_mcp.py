"""The MCP server at /mcp: personal tokens, workspace admins only, and the read tools.

Calls go through the real HTTP route with JSON-RPC, as a chat app sends them, so the SDK's
bearer-token middleware, the transport and the tool registry are all exercised.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Iterator
from datetime import timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from outbound.api.deps import Services
from outbound.api.mcp import tools_read, tools_write
from outbound.api.mcp.access import PREFIX
from outbound.db.types import utcnow
from outbound.domain.enums import (
    CompanyStatus,
    ContactSource,
    HoldReason,
    MembershipRole,
    PlatformRole,
    UserStatus,
    WorkspaceStatus,
)
from outbound.domain.permissions import READ
from outbound.services.identity import CurrentUser
from tests.api.conftest import ADMIN, PASSWORD, add_user, sign_in
from tests.api.test_endpoints import seed_company

PEER = "peer@customer.example"  # a second admin of ``ws``


@pytest.fixture
def app(make_app: Callable[..., tuple[FastAPI, Services]]) -> FastAPI:
    return make_app()[0]


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as client:  # runs the lifespan, which starts the MCP session manager
        yield client


def token_for(app: FastAPI, email: str, workspace_id: str, **body: Any) -> str:
    api = sign_in(app, email, workspace_id)
    response = api.post("/api/integrations/mcp/tokens", json={"name": "Claude", **body})
    assert response.status_code == 201, response.text
    return str(response.json()["token"])


PROTOCOL = "2025-11-25"


def session(client: TestClient, token: str) -> str | None:
    """The session a chat app opens before calling tools (``initialize``), reused like an app
    reuses it; None when the server refuses (the caller's next request shows why)."""
    sessions: dict[str, str] = client.__dict__.setdefault("mcp_sessions", {})
    if token not in sessions:
        headers = {"Accept": "application/json, text/event-stream",
                   "Authorization": f"Bearer {token}"}  # fmt: skip
        params = {"protocolVersion": PROTOCOL, "capabilities": {},
                  "clientInfo": {"name": "test", "version": "1"}}  # fmt: skip
        opened = client.post(
            "/mcp", json={"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": params},
            headers=headers,
        )  # fmt: skip
        found = opened.headers.get("mcp-session-id")
        if opened.status_code != 200 or not found:
            return None
        client.post(
            "/mcp", json={"jsonrpc": "2.0", "method": "notifications/initialized"},
            headers={**headers, "Mcp-Session-Id": found, "MCP-Protocol-Version": PROTOCOL},
        )  # fmt: skip
        sessions[token] = found
    return sessions[token]


def rpc(client: TestClient, token: str | None, method: str, params: dict[str, Any]) -> Any:
    headers = {"Accept": "application/json, text/event-stream"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
        opened = session(client, token)
        if opened:
            headers.update({"Mcp-Session-Id": opened, "MCP-Protocol-Version": PROTOCOL})
    return client.post(
        "/mcp", json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers=headers,
    )  # fmt: skip


def public(tool: str) -> str:
    """A tool's public name, as a chat app calls it."""
    return tool if tool.startswith(PREFIX) else PREFIX + tool


def call(client: TestClient, token: str, tool: str, **arguments: Any) -> dict[str, Any]:
    """A tool's structured answer; fails the test if the tool reported an error."""
    response = rpc(client, token, "tools/call", {"name": public(tool), "arguments": arguments})
    assert response.status_code == 200, response.text
    result = response.json()["result"]
    assert not result["isError"], result["content"][0]["text"]
    return result["structuredContent"]  # type: ignore[no-any-return]


def refusal(client: TestClient, token: str, tool: str, **arguments: Any) -> str:
    """The message a tool refused with."""
    response = rpc(client, token, "tools/call", {"name": public(tool), "arguments": arguments})
    assert response.status_code == 200, response.text
    result = response.json()["result"]
    assert result["isError"], result
    return str(result["content"][0]["text"])


def make_admin(app: FastAPI, user_id: str, workspace_id: str) -> None:
    with app.state.container.identity() as ids:
        ids.memberships.add(workspace_id, user_id, MembershipRole.ADMIN)
        ids.commit()


# ------------------------------------------------------------------ signing in


def test_a_call_without_a_token_is_refused_and_told_where_to_sign_in(client: TestClient) -> None:
    response = rpc(client, None, "tools/list", {})
    assert response.status_code == 401
    assert "oauth-protected-resource" in response.headers["www-authenticate"]


@pytest.mark.parametrize("token", ["", "nonsense", "outbound_" + "x" * 43, "Bearer x"])
def test_an_unknown_token_is_refused(client: TestClient, token: str) -> None:
    assert rpc(client, token or "outbound_", "tools/list", {}).status_code == 401


def test_a_revoked_token_is_refused_from_its_next_call(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    token = token_for(app, ADMIN, ws)
    assert call(client, token, "list_workspaces")["items"]
    api = sign_in(app, ADMIN, ws)
    [item] = api.get("/api/integrations/mcp").json()["tokens"]
    assert api.delete(f"/api/integrations/mcp/tokens/{item['id']}").json()["tokens"] == []
    assert rpc(client, token, "tools/list", {}).status_code == 401


def test_an_expired_token_is_refused(
    client: TestClient, app: FastAPI, ws: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = token_for(app, ADMIN, ws, expires_in_days=1)
    assert rpc(client, token, "tools/list", {}).status_code == 200
    later = utcnow() + timedelta(days=2)
    monkeypatch.setattr("outbound.services.identity.utcnow", lambda: later)
    assert rpc(client, token, "tools/list", {}).status_code == 401


def test_changing_the_password_revokes_every_token(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    token = token_for(app, ADMIN, ws)
    api = sign_in(app, ADMIN, ws)
    changed = api.post(
        "/api/auth/password/change",
        json={"current_password": PASSWORD, "new_password": "Violet harbour copper 5 sparrow!"},
    )
    assert changed.status_code == 204
    assert rpc(client, token, "tools/list", {}).status_code == 401


def test_a_disabled_account_cannot_use_its_token(client: TestClient, app: FastAPI, ws: str) -> None:
    peer = add_user(app, PEER, ws)
    token = token_for(app, PEER, ws)
    app.state.admin.set_user_status(peer, UserStatus.DISABLED, by=peer)
    assert rpc(client, token, "tools/list", {}).status_code == 401


# ------------------------------------------------------------------ admins only


def test_a_member_cannot_make_a_token(app: FastAPI, ws: str) -> None:
    add_user(app, "member@customer.example", ws, MembershipRole.MEMBER)
    api = sign_in(app, "member@customer.example", ws)
    assert api.get("/api/integrations/mcp").status_code == 403
    assert api.post("/api/integrations/mcp/tokens", json={"name": "x"}).status_code == 403


def test_an_admin_made_a_member_loses_the_workspace_at_the_next_call(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    peer = add_user(app, PEER, ws)
    token = token_for(app, PEER, ws)
    assert call(client, token, "get_overview")["leads"] is not None
    demoted = sign_in(app, ADMIN, ws).patch(f"/api/team/members/{peer}", json={"role": "member"})
    assert demoted.status_code == 200, demoted.text
    assert call(client, token, "list_workspaces") == {"items": []}
    assert "not an admin of any workspace" in refusal(client, token, "get_overview")
    assert "not an admin" in refusal(client, token, "search_leads", workspace=ws)


def test_an_admin_of_one_workspace_cannot_read_another(
    client: TestClient, app: FastAPI, ws: str, other_ws: str
) -> None:
    token = token_for(app, ADMIN, ws)
    # A workspace they do not belong to, and one that does not exist, read the same.
    unknown = refusal(client, token, "search_leads", workspace=other_ws)
    missing = refusal(client, token, "search_leads", workspace="no-such-workspace")
    assert unknown == missing
    assert "not an admin of a workspace with that id or slug" in unknown


def test_a_member_of_one_workspace_who_admins_another_reaches_only_that_one(
    client: TestClient, app: FastAPI, ws: str, other_ws: str
) -> None:
    peer = add_user(app, PEER, ws)
    token = token_for(app, PEER, ws)
    sign_in(app, ADMIN, ws).patch(f"/api/team/members/{peer}", json={"role": "member"})
    make_admin(app, peer, other_ws)
    [only] = call(client, token, "list_workspaces")["items"]
    assert only["id"] == other_ws
    assert "not an admin" in refusal(client, token, "get_usage", workspace=ws)


def test_with_several_workspaces_the_tool_asks_which(
    client: TestClient, app: FastAPI, ws: str, other_ws: str
) -> None:
    token = token_for(app, ADMIN, ws)
    make_admin(app, app.state.identity.authenticate_token(token).user.id, other_ws)
    assert len(call(client, token, "list_workspaces")["items"]) == 2
    asked = refusal(client, token, "get_overview")
    assert "Say which workspace" in asked and "acme" in asked and "other" in asked
    # By slug or by id, either works.
    assert call(client, token, "get_usage", workspace="acme")["credits"]
    assert call(client, token, "get_usage", workspace=ws)["credits"]


def test_a_superadmin_who_belongs_to_no_workspace_reads_nothing(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    staff = add_user(app, "staff@outbound.example", platform_role=PlatformRole.SUPERADMIN)
    with app.state.container.identity() as ids:
        user = ids.users.get(staff)
    token, _ = app.state.identity.create_api_token(CurrentUser(user, "test"), "staff")
    assert call(client, token, "list_workspaces") == {"items": []}
    assert "not an admin" in refusal(client, token, "get_overview", workspace=ws)


def test_a_suspended_workspace_is_refused(client: TestClient, app: FastAPI, ws: str) -> None:
    token = token_for(app, ADMIN, ws)
    with app.state.container.platform() as platform:
        platform.workspaces.set_status(ws, WorkspaceStatus.SUSPENDED)
        platform.commit()
    assert "closed" in refusal(client, token, "get_overview")


# ------------------------------------------------------------------ the tools


def test_every_tool_declares_what_it_needs_and_only_six_change_anything(app: FastAPI) -> None:
    tools = asyncio.run(app.state.mcp.list_tools())
    assert all(t.name.startswith(PREFIX) and t.title for t in tools)
    for t in tools:
        t.name = t.name.removeprefix(PREFIX)
    assert {t.name for t in tools} == set(tools_read.PERMISSIONS) | set(tools_write.PERMISSIONS)
    # The fixed list of actions: adding one is a decision (ADR 0038), not a side effect.
    assert set(tools_write.PERMISSIONS) == {
        "add_targets", "retry_lead", "mark_linkedin_sent",
        "update_sender_profile", "update_campaign", "create_campaign", "set_lead_plan",
    }  # fmt: skip
    for tool in tools:
        assert tool.description, tool.name
        assert tool.annotations is not None, tool.name
        if tool.name in tools_read.PERMISSIONS:
            permission = tools_read.PERMISSIONS[tool.name]
            assert permission is None or permission in READ, tool.name
            assert tool.annotations.read_only_hint, tool.name
        else:
            assert tools_write.PERMISSIONS[tool.name] not in READ, tool.name
            assert tool.annotations.read_only_hint is False, tool.name
            assert tool.annotations.destructive_hint is False, tool.name


def test_the_tools_answer_as_the_web_app_does(client: TestClient, app: FastAPI, ws: str) -> None:
    token = token_for(app, ADMIN, ws)
    api = sign_in(app, ADMIN, ws)
    added = api.post("/api/targets", json={"website": "lumenlabs.com", "country": "UK"})
    assert added.status_code == 200, added.text
    leads = call(client, token, "search_leads", response_format="detailed")
    web = api.get("/api/companies?include=summary&limit=25").json()
    assert all(row.pop("web_url").endswith(f"/leads/{row['id']}") for row in leads["items"])
    assert (leads["items"], leads["total"]) == (web["items"], web["total"])
    [lead] = leads["items"]
    detail = call(client, token, "get_lead", company_id=lead["id"], response_format="detailed")
    assert detail["lead"] == api.get(f"/api/companies/{lead['id']}").json()
    overview = call(client, token, "get_overview", response_format="detailed")
    assert overview["status"] == api.get("/api/status").json()
    usage = call(client, token, "get_usage", response_format="detailed")["usage"]
    assert usage == api.get("/api/usage").json()
    assert call(client, token, "list_mailboxes")["items"] == api.get("/api/mailboxes").json()
    activity = call(
        client, token, "get_lead_activity", company_id=lead["id"], response_format="detailed"
    )
    assert activity["timeline"] == api.get(f"/api/companies/{lead['id']}/timeline").json()


def test_every_read_tool_answers_on_a_new_workspace(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    token = token_for(app, ADMIN, ws)
    for tool in tools_read.PERMISSIONS:
        if tool in {"get_lead", "get_lead_activity", "get_draft", "get_run", "list_run_leads",
                    "list_run_candidates", "get_report",
                    "web_app_only"}:  # fmt: skip
            continue
        call(client, token, tool)
    for kind in ("funnel", "cost", "daily", "quality", "fit"):
        call(client, token, "get_report", kind=kind)


def test_something_that_is_not_there_is_reported_plainly(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    token = token_for(app, ADMIN, ws)
    for tool, argument in (("get_lead", "company_id"), ("get_draft", "message_id"),
                           ("get_run", "run_id")):  # fmt: skip
        refused = refusal(client, token, tool, **{argument: "nope"})
        # The reason the web app would give, not a server error.
        assert "does not exist" in refused or "no message 'nope'" in refused, refused


def test_the_team_tool_leaves_out_the_join_code(client: TestClient, app: FastAPI, ws: str) -> None:
    token = token_for(app, ADMIN, ws)
    sign_in(app, ADMIN, ws).post("/api/team/join-code")
    team = call(client, token, "get_team")
    assert "join_code" not in team
    assert [m["email"] for m in team["members"]] == [ADMIN]


# ------------------------------------------------------------------ the Settings card


def test_the_settings_card_shows_the_address_and_never_the_token_again(
    app: FastAPI, ws: str
) -> None:
    token = token_for(app, ADMIN, ws, expires_in_days=30)
    shown = sign_in(app, ADMIN, ws).get("/api/integrations/mcp").json()
    assert shown["enabled"] is True
    assert shown["url"].endswith("/mcp")
    [item] = shown["tokens"]
    assert item["last4"] == token[-4:]
    assert item["expires_at"] is not None
    assert token not in str(shown)


def test_a_person_sees_and_revokes_only_their_own_tokens(app: FastAPI, ws: str) -> None:
    add_user(app, PEER, ws)
    token_for(app, PEER, ws)
    api = sign_in(app, ADMIN, ws)
    assert api.get("/api/integrations/mcp").json()["tokens"] == []
    with app.state.container.identity() as ids:
        peer = ids.users.by_email(PEER)
    assert peer is not None
    [theirs] = app.state.identity.api_tokens(CurrentUser(peer, "test"))
    assert api.delete(f"/api/integrations/mcp/tokens/{theirs.id}").status_code == 404


def test_a_token_needs_a_name_and_a_sensible_lifetime(app: FastAPI, ws: str) -> None:
    api = sign_in(app, ADMIN, ws)
    assert api.post("/api/integrations/mcp/tokens", json={"name": ""}).status_code == 422
    too_long = {"name": "x", "expires_in_days": 400}
    assert api.post("/api/integrations/mcp/tokens", json=too_long).status_code == 422


# ------------------------------------------------------------------ actions


def test_add_targets_adds_leads_and_check_only_saves_nothing(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    token = token_for(app, ADMIN, ws)
    rows = [{"website": "lumenlabs.com", "country": "UK"}, {"website": "brightpath.io"}]
    checked = call(client, token, "add_targets", targets=rows, check_only=True)
    assert checked["checked_only"] is True
    assert all(r["result"].startswith("Would") for r in checked["rows"]), checked
    assert not any("row_id" in r or "lead_id" in r for r in checked["rows"])
    assert call(client, token, "search_leads")["total"] == 0
    added = call(client, token, "add_targets", targets=rows)
    assert [r["website"] for r in added["rows"]] == ["lumenlabs.com", "brightpath.io"]
    [place] = call(client, token, "list_workspaces")["items"]
    assert added["web_url"].endswith(f"/w/{place['slug']}/leads"), added["web_url"]
    leads = call(client, token, "search_leads")
    assert {lead["domain"] for lead in leads["items"]} == {"lumenlabs.com", "brightpath.io"}
    again = call(client, token, "add_targets", targets=rows[:1])
    [row] = again["rows"]
    assert row["result"] == "Already a lead" and "/leads?q=lumenlabs.com" in row["web_url"], row


def test_add_targets_takes_at_most_twenty(client: TestClient, app: FastAPI, ws: str) -> None:
    token = token_for(app, ADMIN, ws)
    many = [{"website": f"c{n}.com"} for n in range(21)]
    assert refusal(client, token, "add_targets", targets=many)
    assert call(client, token, "search_leads")["total"] == 0


def test_retry_lead_retries_a_failed_lead_and_explains_any_other(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    token = token_for(app, ADMIN, ws)
    factory = app.state.container.uow
    failed = seed_company(factory, ws, "a.com", CompanyStatus.FAILED, failed_stage="research")
    fresh = seed_company(factory, ws, "b.com")
    retried = call(client, token, "retry_lead", company_id=failed)
    assert retried["lead"]["status"] == "new"
    assert retried["web_url"].endswith(f"/leads/{failed}")
    assert "not failed" in refusal(client, token, "retry_lead", company_id=fresh)
    assert "does not exist" in refusal(client, token, "retry_lead", company_id="nope")


def test_mark_linkedin_sent_records_it_once(client: TestClient, app: FastAPI, ws: str) -> None:
    token = token_for(app, ADMIN, ws)
    company_id = seed_company(app.state.container.uow, ws, "a.com")
    with app.state.container.uow(ws) as uow:
        contact = uow.contacts.add(
            company_id, rank=1, source=ContactSource.OPERATOR, full_name="Pat Doe"
        )
        message = uow.linkedin.create(
            company_id=company_id, contact_id=contact.id, note="Hi", message="Hello", issues=[]
        )
        uow.commit()
    sent = call(client, token, "mark_linkedin_sent", linkedin_id=message.id)
    assert sent["item"]["state"] == "sent"
    assert "already marked sent" in refusal(
        client, token, "mark_linkedin_sent", linkedin_id=message.id
    )


def test_actions_stop_when_access_has_ended_but_reading_goes_on(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    token = token_for(app, ADMIN, ws)
    with app.state.container.platform() as platform:
        platform.plans.set_plan(
            ws, "free", started_at=utcnow() - timedelta(days=40),
            access_until=utcnow() - timedelta(days=2),
        )  # fmt: skip
        platform.commit()
    refused = refusal(client, token, "add_targets", targets=[{"website": "late.com"}])
    assert "read-only" in refused and "ended" in refused, refused
    call(client, token, "search_leads")


def test_actions_are_for_admins_of_that_workspace_only(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    peer = add_user(app, PEER, ws)
    token = token_for(app, PEER, ws)
    with app.state.container.identity() as ids:
        ids.memberships.set_role(ws, peer, MembershipRole.MEMBER)
        ids.commit()
    refused = refusal(client, token, "add_targets", targets=[{"website": "x.com"}])
    assert "admin" in refused
    assert call(client, token, "list_workspaces")["items"] == []


def test_what_only_the_web_app_does_is_explained_with_a_link(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    token = token_for(app, ADMIN, ws)
    [place] = call(client, token, "list_workspaces")["items"]
    answer = call(client, token, "web_app_only", action="approve_email", message_id="m1")
    assert answer["done"] is False
    assert "cannot be done from a chat" in answer["message"] and "Review" in answer["message"]
    assert answer["web_url"].endswith(f"/w/{place['slug']}/review?message=m1")
    sending = call(client, token, "web_app_only", action="send_email")
    assert "never sends" in sending["message"]
    lead = call(client, token, "web_app_only", action="delete_lead", company_id="c1")
    assert lead["web_url"].endswith("/leads/c1")
    for action in tools_read.WEB_ONLY:
        assert call(client, token, "web_app_only", action=action)["web_url"]
    unknown = call(client, token, "web_app_only", action="drop_database")  # an older list's word
    assert unknown["done"] is False and "not one of the requests" in unknown["message"]


# ------------------------------------------------------------------ read-only tokens


def test_a_read_only_token_reads_but_every_action_is_refused_plainly(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    token = token_for(app, ADMIN, ws, read_only=True)
    company_id = seed_company(app.state.container.uow, ws, "a.com", CompanyStatus.FAILED,
                              failed_stage="research")  # fmt: skip
    assert call(client, token, "search_leads")["total"] == 1
    assert call(client, token, "web_app_only", action="approve_email")["web_url"]
    for tool, arguments in (
        ("add_targets", {"targets": [{"website": "new.com"}]}),
        ("retry_lead", {"company_id": company_id}),
        ("mark_linkedin_sent", {"linkedin_id": "nope"}),
    ):
        refused = refusal(client, token, tool, **arguments)
        assert "read-only" in refused and "Settings" in refused, refused
    assert call(client, token, "search_leads")["items"][0]["state"].startswith("Stopped")
    [item] = sign_in(app, ADMIN, ws).get("/api/integrations/mcp").json()["tokens"]
    assert item["read_only"] is True


def test_a_token_can_act_unless_made_read_only(client: TestClient, app: FastAPI, ws: str) -> None:
    token = token_for(app, ADMIN, ws)
    added = call(client, token, "add_targets", targets=[{"website": "lumenlabs.com"}])
    assert added["rows"][0]["website"] == "lumenlabs.com"


# ------------------------------------------------------------------ everything the web app reads

# Every read route a workspace admin's web app calls, and the MCP tool that answers the same
# question. A new read route fails this test until it has a tool, or a reason it needs none.
ROUTE_TOOLS: dict[str, str] = {
    "/api/companies": "search_leads",
    "/api/triage/hot-leads": "triage_hot_leads",
    "/api/companies/{company_id}": "get_lead",
    "/api/companies/{company_id}/linkedin": "get_lead",
    "/api/companies/{company_id}/connections": "get_lead",
    "/api/companies/{company_id}/journey": "get_lead_activity",
    "/api/companies/{company_id}/proof-page": "get_draft",
    "/api/companies/{company_id}/timeline": "get_lead_activity",
    "/api/companies/{company_id}/waterfall": "get_lead_activity",
    "/api/review": "list_review_queue",
    "/api/review/{message_id}": "get_draft",
    "/api/linkedin": "list_linkedin_messages",
    "/api/status": "get_overview",
    "/api/setup": "get_overview",
    "/api/runs/auto-discovery": "get_overview",
    "/api/engine": "get_overview",
    "/api/runs": "list_runs",
    "/api/runs/{run_id}": "get_run",
    "/api/runs/{run_id}/leads": "list_run_leads",
    "/api/runs/{run_id}/candidates": "list_run_candidates",
    "/api/reports/quality": "get_report",
    "/api/reports/funnel": "get_report",
    "/api/reports/cost": "get_report",
    "/api/reports/daily": "get_report",
    "/api/reports/fit": "get_report",
    "/api/usage": "get_usage",
    "/api/targets/waiting": "get_usage",
    "/api/settings/campaigns": "list_campaigns",
    "/api/settings/sender-profile": "get_sender_profile",
    "/api/settings/workspace": "get_workspace_settings",
    "/api/settings/policies": "get_workspace_settings",
    "/api/settings/suppressions": "list_suppressions",
    "/api/mailboxes": "list_mailboxes",
    "/api/team": "get_team",
    "/api/integrations/webhook": "get_integrations",
    "/api/integrations/mcp": "get_integrations",
}
NO_TOOL = {
    "/api/companies/{company_id}/directory": "the directory is not shown to customers (ADR 0057)",
    "/api/runs/{run_id}/searches": "where discovery looked is not shown to customers (ADR 0057)",
    "/api/runs/{run_id}/calls": "vendor calls are not shown to customers (ADR 0057)",
    "/api/runs/plan": "discovery's sources are not shown to customers (ADR 0057)",
    "/api/reports/sources": "per-source figures are not shown to customers (ADR 0057)",
    "/api/companies/counts": "the counts beside the list's filters; search_leads gives a total",
    "/api/roles": "a job seeker's open roles in one list, shown on the Jobs page of the web app",
    "/api/reports/writing": "the writer's first-try and flagged figures, shown in the web app",
    "/api/settings/sender-profile/template": "an empty form to fill in, not workspace data",
    "/api/settings/profile-versions": "earlier profiles to restore, in the web app's Settings",
    "/api/mailboxes/options": "the choices for connecting a mailbox, which happens in the web app",
    "/api/candidate/sources": "a job seeker's own résumé and links, added during onboarding",
    "/api/setup/profile-draft": "a job seeker's drafted profile kept for the setup screen",
    "/api/setup/findings": "what a job seeker's sources say, shown only in the setup screen",
    "/api/setup/suggestions": "what to suggest a job seeker, shown only in the setup screen",
    "/api/setup/quick-answers": "one-tap answers for the profile form, shown only in the web app",
    "/api/report/job-search.pdf": "a PDF for the person to download, in the web app",
    "/api/setup/regions-for": "places to look for where a job seeker lives, for the setup screen",
    "/api/runs/{run_id}/screening": "why a job seeker's first search found nothing, for setup",
    "/api/runs/{run_id}/explanation": "why a seller's search added nothing, shown on its page",
    "/api/signals": "buying signals across companies, shown on the Signals page of the web app",
    "/api/companies/{company_id}/proof-page/choices": "the edit form's choices, in the web app",
    "/api/review/rewriting": "keeps a note shown as Rewriting in Review across a reload",
}


def test_every_read_route_of_the_web_app_has_a_tool(app: FastAPI) -> None:
    from tests.api.test_permissions import api_routes

    reads = {
        path for method, path, permission in api_routes(app)
        if method == "GET" and permission is not None and not path.startswith("/api/admin")
    }  # fmt: skip
    assert reads == set(ROUTE_TOOLS) | set(NO_TOOL)
    tools = set(tools_read.PERMISSIONS)
    assert set(ROUTE_TOOLS.values()) <= tools


def test_lists_page_to_the_end_with_next_offset(client: TestClient, app: FastAPI, ws: str) -> None:
    token = token_for(app, ADMIN, ws)
    for domain in ("a.com", "b.com", "c.com", "d.com", "e.com"):
        seed_company(app.state.container.uow, ws, domain)
    seen: list[str] = []
    offset: int | None = 0
    while offset is not None:
        page = call(client, token, "search_leads", limit=2, offset=offset)
        assert page["total"] == 5 and page["limit"] == 2 and page["offset"] == offset
        seen += [lead["domain"] for lead in page["items"]]
        offset = page["next_offset"]
    assert sorted(seen) == ["a.com", "b.com", "c.com", "d.com", "e.com"]
    for tool in ("list_review_queue", "list_linkedin_messages", "list_runs",
                 "list_notifications", "list_suppressions"):  # fmt: skip
        empty = call(client, token, tool)
        assert {"items", "total", "offset", "limit", "next_offset"} <= set(empty), tool
        assert empty["next_offset"] is None, tool


def test_held_leads_can_be_found_by_reason(client: TestClient, app: FastAPI, ws: str) -> None:
    token = token_for(app, ADMIN, ws)
    seed_company(app.state.container.uow, ws, "held.com", CompanyStatus.RESEARCHED,
                 CompanyStatus.HELD, hold=HoldReason.COUNTRY_UNKNOWN)  # fmt: skip
    seed_company(app.state.container.uow, ws, "other.com")
    found = call(client, token, "search_leads", hold_reason="country_unknown")
    assert [lead["domain"] for lead in found["items"]] == ["held.com"]


def test_integrations_list_tokens_without_ever_showing_one(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    token = token_for(app, ADMIN, ws, read_only=True)
    answer = call(client, token, "get_integrations")
    assert answer["webhook"]["configured"] is False
    [listed] = answer["personal_tokens"]
    assert listed["read_only"] is True and listed["ends_in"] == token[-4:]
    assert token not in str(answer)


def test_a_runs_leads_report_a_missing_run_plainly(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    token = token_for(app, ADMIN, ws)
    assert "does not exist" in refusal(client, token, "list_run_leads", run_id="nope")


# ------------------------------------------------------------------ the guide


def test_the_guide_names_only_tools_that_exist_and_every_tool(app: FastAPI) -> None:
    import re

    from outbound.api.mcp import guide

    tools = {t.name for t in asyncio.run(app.state.mcp.list_tools())}
    assert all(name.startswith(PREFIX) for name in tools)
    named = set()
    for text in guide.TOPICS.values():
        named |= {n for n in re.findall(r"`([a-z_]+)`", text) if n in tools or "_" in n}
    fields = {"web_url"}  # answer fields the guide mentions, not tools
    tool_like = {
        n for n in named - fields if re.match(r"^outbound_(get|list|search|add|retry|mark|web)_", n)
    }
    assert tool_like <= tools, tool_like - tools
    assert tools <= set(re.findall(r"`([a-z_]+)`", guide.TOOLS)), tools - set(
        re.findall(r"`([a-z_]+)`", guide.TOOLS)
    )


def test_the_guide_is_a_tool_and_a_resource(client: TestClient, app: FastAPI, ws: str) -> None:
    token = token_for(app, ADMIN, ws)
    start = call(client, token, "get_guide")
    assert start["topic"] == "start" and "next_offset" in start["text"]
    assert set(start["topics"]) == {
        "start",
        "concepts",
        "fields",
        "tools",
        "recipes",
        "pages",
        "words",
    }
    listed = rpc(client, token, "resources/list", {}).json()["result"]["resources"]
    assert {r["uri"] for r in listed} >= {"outbound://guide/start", "outbound://guide/recipes"}
    read = rpc(client, token, "resources/read", {"uri": "outbound://guide/concepts"}).json()
    assert "Fit score" in read["result"]["contents"][0]["text"]


# ------------------------------------------------------------------ answers sized for a model


def test_answers_are_concise_unless_asked_for_detail(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    token = token_for(app, ADMIN, ws)
    company_id = seed_company(app.state.container.uow, ws, "a.com")
    concise = call(client, token, "search_leads")["items"][0]
    assert "research" not in concise and "row_version" not in concise
    assert concise["domain"] == "a.com" and "bucket" in concise
    detailed = call(client, token, "search_leads", response_format="detailed")["items"][0]
    assert "research" in detailed and "row_version" in detailed
    lead = call(client, token, "get_lead", company_id=company_id)
    assert lead["domain"] == "a.com" and "row_version" not in lead and "research" not in lead
    whole = call(client, token, "get_lead", company_id=company_id, response_format="detailed")
    assert "research" in whole["lead"]["company"]


def test_a_page_too_large_to_answer_whole_is_shortened_with_a_way_on(
    client: TestClient, app: FastAPI, ws: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("outbound.api.mcp.tools_read.MAX_ANSWER", 600)
    token = token_for(app, ADMIN, ws)
    for n in range(6):
        seed_company(app.state.container.uow, ws, f"company-{n}.com")
    page = call(client, token, "search_leads", limit=6)
    assert page["truncated"] is True and 1 <= len(page["items"]) < 6
    assert page["next_offset"] == len(page["items"]) and "offset=" in page["note"]


def test_lists_declare_their_shape_and_every_tool_has_a_title(app: FastAPI) -> None:
    tools = {t.name.removeprefix(PREFIX): t for t in asyncio.run(app.state.mcp.list_tools())}
    for name in ("search_leads", "list_review_queue", "list_runs", "list_suppressions"):
        schema = tools[name].output_schema or {}
        assert {"items", "total", "next_offset"} <= set(schema.get("properties", {})), name
    for found in tools.values():
        assert found.title and found.annotations and found.annotations.title == found.title


# ------------------------------------------------------------------ MCP Apps (a card in the chat)

APP_TOOLS = {
    "get_overview", "get_briefing", "search_leads", "get_lead", "list_review_queue",
    "list_linkedin_messages", "list_runs", "get_run", "get_usage", "get_report",
    "triage_hot_leads",
}  # fmt: skip


def test_four_tools_point_at_the_app_page_and_the_rest_do_not(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    token = token_for(app, ADMIN, ws)
    tools = rpc(client, token, "tools/list", {}).json()["result"]["tools"]
    bound = {
        t["name"].removeprefix(PREFIX): (t.get("_meta") or {}).get("ui", {}).get("resourceUri")
        for t in tools
    }
    assert {name for name, uri in bound.items() if uri} == APP_TOOLS
    assert {bound[name] for name in APP_TOOLS} == {"ui://outbound/app.html"}


def test_the_app_page_is_served_as_an_mcp_app(client: TestClient, app: FastAPI, ws: str) -> None:
    token = token_for(app, ADMIN, ws)
    read = rpc(client, token, "resources/read", {"uri": "ui://outbound/app.html"}).json()
    [page] = read["result"]["contents"]
    assert page["mimeType"] == "text/html;profile=mcp-app"
    assert page["text"].startswith("<!doctype html>") and "ui/initialize" in page["text"]
    assert page["_meta"]["ui"]["prefersBorder"] is True
    assert "http" not in page["text"].split("<script>")[0].split("<style>")[1]  # nothing fetched


def test_the_server_says_it_offers_mcp_apps(client: TestClient, app: FastAPI, ws: str) -> None:
    """Advertised in server/discover (protocol 2026-07-28). Older protocols have no place for
    server extensions; there a chat app finds the page through each tool's _meta.ui."""
    token = token_for(app, ADMIN, ws)
    envelope = {
        "io.modelcontextprotocol/protocolVersion": "2026-07-28",
        "io.modelcontextprotocol/clientCapabilities": {
            "extensions": {
                "io.modelcontextprotocol/ui": {"mimeTypes": ["text/html;profile=mcp-app"]}
            }
        },
    }
    headers = {
        "Accept": "application/json, text/event-stream",
        "Authorization": f"Bearer {token}",
        "MCP-Protocol-Version": "2026-07-28",
        "Mcp-Method": "server/discover",
    }
    body = {"jsonrpc": "2.0", "id": 1, "method": "server/discover", "params": {"_meta": envelope}}
    found = client.post("/mcp", json=body, headers=headers)
    assert found.status_code == 200, found.text
    assert "io.modelcontextprotocol/ui" in found.json()["result"]["capabilities"]["extensions"]


def test_answers_shown_as_cards_carry_their_web_links(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    token = token_for(app, ADMIN, ws)
    company_id = seed_company(app.state.container.uow, ws, "a.com")
    [place] = call(client, token, "list_workspaces")["items"]
    overview = call(client, token, "get_overview")
    assert overview["workspace"]["slug"] == place["slug"]
    assert overview["web_url"].endswith(f"/w/{place['slug']}/")
    assert call(client, token, "get_lead", company_id=company_id)["web_url"].endswith(
        f"/leads/{company_id}"
    )


def test_reports_say_which_they_are_and_card_answers_link_home(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    token = token_for(app, ADMIN, ws)
    for kind in ("funnel", "cost", "daily", "quality", "fit"):
        answer = call(client, token, "get_report", kind=kind)
        assert answer["report"] == kind and answer["web_url"].endswith("/reports"), kind
    assert call(client, token, "get_usage")["web_url"].endswith("/settings?tab=plan")


# ------------------------------------------------------------------ starters (MCP prompts)


def test_the_starters_are_listed_and_name_only_real_tools(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    import re

    from outbound.api.mcp import prompts

    token = token_for(app, ADMIN, ws)
    listed = rpc(client, token, "prompts/list", {}).json()["result"]["prompts"]
    assert {p["name"] for p in listed} == set(prompts.PROMPTS)
    assert all(p.get("title") and p.get("description") for p in listed)
    tools = {t.name for t in asyncio.run(app.state.mcp.list_tools())}
    for found in listed:
        arguments = {
            a["name"]: "Lumen Labs" for a in found.get("arguments", []) if a.get("required")
        }
        got = rpc(client, token, "prompts/get", {"name": found["name"], "arguments": arguments})
        text = got.json()["result"]["messages"][0]["content"]["text"]
        named = set(re.findall(r"outbound_[a-z_]+", text))
        assert named and named <= tools, (found["name"], named - tools)


def test_a_starter_names_the_workspace_and_the_company_it_is_given(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    token = token_for(app, ADMIN, ws)
    got = rpc(client, token, "prompts/get", {"name": "why_did_this_lead_stop",
              "arguments": {"company": "Lumen Labs", "workspace": "acme"}}).json()  # fmt: skip
    text = got["result"]["messages"][0]["content"]["text"]
    assert "Lumen Labs" in text and "`acme`" in text


# ------------------------------------------------------------------ easy to read and navigate


def test_lists_answer_ten_slim_rows_and_say_where_they_are(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    token = token_for(app, ADMIN, ws)
    for n in range(12):
        seed_company(app.state.container.uow, ws, f"c{n:02d}.com")
    page = call(client, token, "search_leads")
    assert len(page["items"]) == 10 and page["showing"] == "1 to 10 of 12"
    assert page["next_offset"] == 10
    row = page["items"][0]
    assert {"n", "id", "domain", "state", "bucket", "web_url"} <= set(row)
    assert not {"research", "policy_decision", "manual_fields", "row_version"} & set(row)
    rest = call(client, token, "search_leads", offset=10)
    assert rest["showing"] == "11 to 12 of 12" and rest["next_offset"] is None
    whole = call(client, token, "search_leads", response_format="detailed", limit=1)
    assert "row_version" in whole["items"][0]


def test_a_lead_is_found_by_name_or_website_or_the_choices_are_listed(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    token = token_for(app, ADMIN, ws)
    seed_company(app.state.container.uow, ws, "lumenlabs.com")
    seed_company(app.state.container.uow, ws, "lumen-energy.com")
    found = call(client, token, "get_lead", company="https://www.lumenlabs.com/")
    assert found["domain"] == "lumenlabs.com"
    activity = call(client, token, "get_lead_activity", company="lumenlabs.com")
    assert activity["state"] and activity["steps"] and "recent_total" in activity
    several = refusal(client, token, "get_lead", company="lumen")
    assert "Several leads match" in several and "lumen-energy.com" in several
    assert "No lead matches" in refusal(client, token, "get_lead", company="nowhere.example")
    assert "Say which lead" in refusal(client, token, "get_lead")


def test_the_briefing_answers_what_needs_me_in_one_call(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    token = token_for(app, ADMIN, ws)
    seed_company(app.state.container.uow, ws, "a.com", CompanyStatus.RESEARCHED,
                 CompanyStatus.HELD, hold=HoldReason.NEEDS_OPERATOR)  # fmt: skip
    briefing = call(client, token, "get_briefing")
    assert briefing["counts"]["need_a_decision"] == 1
    assert briefing["decisions"][0]["domain"] == "a.com" and briefing["decisions"][0]["web_url"]
    assert {"review", "linkedin", "engine", "credits", "links", "setup_needed"} <= set(briefing)
    assert briefing["links"]["review"].endswith("/review")


def _last_used(app: FastAPI, workspace_id: str) -> Any:
    with app.state.container.uow(workspace_id) as uow:
        workspace = uow.workspace()
    assert workspace is not None
    return workspace.last_used_at


def _make_old(app: FastAPI, workspace_id: str) -> None:
    from sqlalchemy import text

    from outbound.api import last_used

    last_used._noted.clear()  # the in-process throttle, so the next use writes
    with app.state.container.uow(workspace_id) as uow:
        uow.session.execute(
            text("UPDATE workspaces SET last_used_at = :t WHERE id = :i"),
            {"t": "2020-01-01 00:00:00", "i": workspace_id},
        )
        uow.commit()


def test_an_mcp_call_counts_as_use_of_the_workspace(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    token = token_for(app, ADMIN, ws)
    _make_old(app, ws)
    assert _last_used(app, ws).year == 2020
    call(client, token, "get_briefing", workspace=ws)
    assert _last_used(app, ws).year > 2020


def test_a_web_request_counts_as_use_and_is_throttled(app: FastAPI, ws: str) -> None:
    api = sign_in(app, ADMIN, ws)
    _make_old(app, ws)
    assert api.get("/api/settings/campaigns").status_code == 200
    first = _last_used(app, ws)
    assert first.year > 2020
    assert api.get("/api/settings/campaigns").status_code == 200
    assert _last_used(app, ws) == first  # within the hour: no second write
