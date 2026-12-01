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
from outbound.api.mcp import tools_read
from outbound.db.types import utcnow
from outbound.domain.enums import MembershipRole, PlatformRole, UserStatus, WorkspaceStatus
from outbound.domain.permissions import READ
from outbound.services.identity import CurrentUser
from tests.api.conftest import ADMIN, PASSWORD, add_user, sign_in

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


def rpc(client: TestClient, token: str | None, method: str, params: dict[str, Any]) -> Any:
    headers = {"Accept": "application/json, text/event-stream"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return client.post(
        "/mcp", json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers=headers,
    )  # fmt: skip


def call(client: TestClient, token: str, tool: str, **arguments: Any) -> dict[str, Any]:
    """A tool's structured answer; fails the test if the tool reported an error."""
    response = rpc(client, token, "tools/call", {"name": tool, "arguments": arguments})
    assert response.status_code == 200, response.text
    result = response.json()["result"]
    assert not result["isError"], result["content"][0]["text"]
    return result["structuredContent"]  # type: ignore[no-any-return]


def refusal(client: TestClient, token: str, tool: str, **arguments: Any) -> str:
    """The message a tool refused with."""
    response = rpc(client, token, "tools/call", {"name": tool, "arguments": arguments})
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
        json={"current_password": PASSWORD, "new_password": "violet harbour copper sparrow"},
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
    assert call(client, token, "get_overview")["status"]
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
    assert call(client, token, "get_usage", workspace="acme")["usage"]
    assert call(client, token, "get_usage", workspace=ws)["usage"]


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


def test_every_tool_declares_what_it_needs_and_only_reads(app: FastAPI) -> None:
    tools = asyncio.run(app.state.mcp.list_tools())
    names = {t.name for t in tools}
    assert names == set(tools_read.PERMISSIONS)
    for tool in tools:
        permission = tools_read.PERMISSIONS[tool.name]
        assert permission is None or permission in READ, tool.name
        assert tool.annotations is not None and tool.annotations.read_only_hint, tool.name
        assert tool.description, tool.name


def test_the_tools_answer_as_the_web_app_does(client: TestClient, app: FastAPI, ws: str) -> None:
    token = token_for(app, ADMIN, ws)
    api = sign_in(app, ADMIN, ws)
    added = api.post("/api/targets", json={"website": "lumenlabs.com", "country": "UK"})
    assert added.status_code == 200, added.text
    leads = call(client, token, "search_leads")
    assert leads == api.get("/api/companies?include=summary&limit=25").json()
    [lead] = leads["items"]
    detail = call(client, token, "get_lead", company_id=lead["id"])
    assert detail["lead"] == api.get(f"/api/companies/{lead['id']}").json()
    assert call(client, token, "get_overview")["status"] == api.get("/api/status").json()
    assert call(client, token, "get_usage")["usage"] == api.get("/api/usage").json()
    assert call(client, token, "list_mailboxes")["items"] == api.get("/api/mailboxes").json()
    activity = call(client, token, "get_lead_activity", company_id=lead["id"])
    assert activity["timeline"] == api.get(f"/api/companies/{lead['id']}/timeline").json()


def test_every_read_tool_answers_on_a_new_workspace(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    token = token_for(app, ADMIN, ws)
    for tool in tools_read.PERMISSIONS:
        if tool in {"get_lead", "get_lead_activity", "get_draft", "get_run",
                    "list_run_candidates", "get_report"}:  # fmt: skip
            continue
        call(client, token, tool)
    for kind in ("funnel", "cost", "daily", "quality", "sources", "fit", "discovery_plan"):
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
