"""OAuth sign-in for the MCP server, as Claude.ai or ChatGPT does it: register, authorize, the
consent page, the code exchange with PKCE, refresh, revoke, and connected apps in Settings.

Everything goes through the real routes (the SDK's OAuth endpoints and the web app's consent
API), so the SDK's protocol checks are exercised along with our storage and rules.
"""

from __future__ import annotations

import base64
import hashlib
import secrets
from collections.abc import Callable, Iterator
from datetime import timedelta
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
import sqlalchemy as sa
from fastapi import FastAPI
from fastapi.testclient import TestClient

from outbound.api.deps import Services
from outbound.db.types import utcnow
from outbound.domain.enums import MembershipRole
from tests.api.conftest import ADMIN, PASSWORD, add_user, sign_in
from tests.api.test_mcp import call, refusal, rpc

REDIRECT = "https://chat.example/api/mcp/auth_callback"


@pytest.fixture
def app(make_app: Callable[..., tuple[FastAPI, Services]]) -> FastAPI:
    return make_app()[0]


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app, follow_redirects=False) as client:
        yield client


def pkce() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode()).digest()
    return verifier, base64.urlsafe_b64encode(digest).decode().rstrip("=")


def register(client: TestClient, **metadata: Any) -> dict[str, Any]:
    body = {
        "client_name": "Chat",
        "redirect_uris": [REDIRECT],
        "token_endpoint_auth_method": "none",
        "grant_types": ["authorization_code", "refresh_token"],
        "response_types": ["code"],
        **metadata,
    }
    response = client.post("/register", json=body)
    assert response.status_code == 201, response.text
    return response.json()  # type: ignore[no-any-return]


def authorize(client: TestClient, client_id: str, challenge: str, **extra: str) -> str:
    """The consent page's request id, from the redirect /authorize answers with."""
    params = {
        "response_type": "code", "client_id": client_id, "redirect_uri": REDIRECT,
        "code_challenge": challenge, "code_challenge_method": "S256", "state": "s-1", **extra,
    }  # fmt: skip
    response = client.get("/authorize", params=params)
    assert response.status_code == 302, response.text
    location = urlsplit(response.headers["location"])
    assert location.path == "/connect"
    return parse_qs(location.query)["request"][0]


def approve(app: FastAPI, ws: str, request_id: str, email: str = ADMIN) -> dict[str, list[str]]:
    api = sign_in(app, email, ws)
    answered = api.post(f"/api/oauth/sign-ins/{request_id}", json={"approve": True})
    assert answered.status_code == 200, answered.text
    url = urlsplit(answered.json()["redirect_url"])
    assert f"{url.scheme}://{url.netloc}{url.path}" == REDIRECT
    return parse_qs(url.query)


def exchange(client: TestClient, client_id: str, code: str, verifier: str, **extra: str) -> Any:
    return client.post(
        "/token",
        data={
            "grant_type": "authorization_code", "code": code, "redirect_uri": REDIRECT,
            "client_id": client_id, "code_verifier": verifier, **extra,
        },
    )  # fmt: skip


def connect(client: TestClient, app: FastAPI, ws: str) -> tuple[str, dict[str, Any]]:
    """A chat app connected all the way: its client id and the token answer."""
    registered = register(client)
    verifier, challenge = pkce()
    request_id = authorize(client, registered["client_id"], challenge)
    query = approve(app, ws, request_id)
    response = exchange(client, registered["client_id"], query["code"][0], verifier)
    assert response.status_code == 200, response.text
    return registered["client_id"], response.json()


# ------------------------------------------------------------------ the whole flow


def test_the_metadata_names_every_endpoint(client: TestClient) -> None:
    meta = client.get("/.well-known/oauth-authorization-server").json()
    for key, path in (("authorization_endpoint", "/authorize"), ("token_endpoint", "/token"),
                      ("registration_endpoint", "/register"),
                      ("revocation_endpoint", "/revoke")):  # fmt: skip
        assert meta[key].endswith(path), meta
    assert meta["code_challenge_methods_supported"] == ["S256"]
    resource = client.get("/.well-known/oauth-protected-resource/mcp").json()
    assert resource["resource"].endswith("/mcp") and resource["authorization_servers"]


def test_a_chat_app_signs_in_and_reads_the_admins_workspace(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    registered = register(client)
    verifier, challenge = pkce()
    request_id = authorize(client, registered["client_id"], challenge)
    page = sign_in(app, ADMIN, ws).get(f"/api/oauth/sign-ins/{request_id}").json()
    assert page["client_name"] == "Chat" and page["redirect_host"] == "chat.example"
    assert [w["slug"] for w in page["workspaces"]]
    query = approve(app, ws, request_id)
    assert query["state"] == ["s-1"]
    tokens = exchange(client, registered["client_id"], query["code"][0], verifier).json()
    assert tokens["token_type"].lower() == "bearer" and tokens["expires_in"] == 3600
    assert call(client, tokens["access_token"], "list_workspaces")["items"]
    assert rpc(client, tokens["refresh_token"], "tools/list", {}).status_code == 401


def test_a_code_works_once_and_only_with_its_verifier(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    registered = register(client)
    verifier, challenge = pkce()
    code = approve(app, ws, authorize(client, registered["client_id"], challenge))["code"][0]
    wrong = exchange(client, registered["client_id"], code, pkce()[0])
    assert wrong.status_code == 400 and wrong.json()["error"] == "invalid_grant"
    assert exchange(client, registered["client_id"], code, verifier).status_code == 200
    replay = exchange(client, registered["client_id"], code, verifier)
    assert replay.status_code == 400 and replay.json()["error"] == "invalid_grant"


def test_a_code_is_for_the_app_and_address_it_was_made_for(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    registered, other = register(client), register(client)
    verifier, challenge = pkce()
    code = approve(app, ws, authorize(client, registered["client_id"], challenge))["code"][0]
    assert exchange(client, other["client_id"], code, verifier).status_code == 400
    elsewhere = exchange(
        client, registered["client_id"], code, verifier, redirect_uri="https://chat.example/x"
    )
    assert elsewhere.status_code == 400


def test_an_unregistered_redirect_is_refused_without_redirecting(
    client: TestClient, app: FastAPI
) -> None:
    registered = register(client)
    response = client.get(
        "/authorize",
        params={"response_type": "code", "client_id": registered["client_id"],
                "redirect_uri": "https://evil.example/cb", "code_challenge": pkce()[1],
                "code_challenge_method": "S256"},
    )  # fmt: skip
    assert response.status_code == 400
    assert "evil.example" not in response.headers.get("location", "")


def test_refusing_sends_the_browser_back_with_access_denied(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    registered = register(client)
    request_id = authorize(client, registered["client_id"], pkce()[1])
    api = sign_in(app, ADMIN, ws)
    answered = api.post(f"/api/oauth/sign-ins/{request_id}", json={"approve": False}).json()
    query = parse_qs(urlsplit(answered["redirect_url"]).query)
    assert query == {"error": ["access_denied"], "state": ["s-1"]}
    again = api.post(f"/api/oauth/sign-ins/{request_id}", json={"approve": True})
    assert again.status_code == 410 and again.json()["code"] == "sign_in_expired"


def test_only_a_workspace_admin_can_approve(client: TestClient, app: FastAPI, ws: str) -> None:
    add_user(app, "member@customer.example", ws, MembershipRole.MEMBER)
    registered = register(client)
    request_id = authorize(client, registered["client_id"], pkce()[1])
    member = sign_in(app, "member@customer.example", ws)
    assert member.get(f"/api/oauth/sign-ins/{request_id}").json()["workspaces"] == []
    refused = member.post(f"/api/oauth/sign-ins/{request_id}", json={"approve": True})
    assert refused.status_code == 403 and "admin" in refused.json()["detail"]


def test_the_consent_page_needs_a_signed_in_person(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    registered = register(client)
    request_id = authorize(client, registered["client_id"], pkce()[1])
    response = client.get(f"/api/oauth/sign-ins/{request_id}")
    assert response.status_code == 401


def test_a_sign_in_expires_after_ten_minutes(
    client: TestClient, app: FastAPI, ws: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    registered = register(client)
    request_id = authorize(client, registered["client_id"], pkce()[1])
    later = utcnow() + timedelta(minutes=11)
    monkeypatch.setattr("outbound.services.oauth.utcnow", lambda: later)
    response = sign_in(app, ADMIN, ws).get(f"/api/oauth/sign-ins/{request_id}")
    assert response.status_code == 410


# ------------------------------------------------------------------ tokens


def test_a_refresh_token_is_replaced_each_time_it_is_used(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    client_id, tokens = connect(client, app, ws)
    form = {"grant_type": "refresh_token", "client_id": client_id}
    renewed = client.post("/token", data={**form, "refresh_token": tokens["refresh_token"]})
    assert renewed.status_code == 200, renewed.text
    fresh = renewed.json()
    assert fresh["refresh_token"] != tokens["refresh_token"]
    assert call(client, fresh["access_token"], "list_workspaces")["items"]
    reused = client.post("/token", data={**form, "refresh_token": tokens["refresh_token"]})
    assert reused.status_code == 400 and reused.json()["error"] == "invalid_grant"


def test_revoking_signs_the_app_out(client: TestClient, app: FastAPI, ws: str) -> None:
    client_id, tokens = connect(client, app, ws)
    # The SDK's revocation form asks for client_secret even from a public client (empty).
    revoked = client.post(
        "/revoke",
        data={"token": tokens["access_token"], "client_id": client_id, "client_secret": ""},
    )
    assert revoked.status_code == 200, revoked.text
    assert rpc(client, tokens["access_token"], "tools/list", {}).status_code == 401
    form = {"grant_type": "refresh_token", "client_id": client_id}
    refreshed = client.post("/token", data={**form, "refresh_token": tokens["refresh_token"]})
    assert refreshed.status_code == 400


def test_an_access_token_lasts_an_hour(
    client: TestClient, app: FastAPI, ws: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, tokens = connect(client, app, ws)
    later = utcnow() + timedelta(minutes=61)
    monkeypatch.setattr("outbound.services.identity.utcnow", lambda: later)
    assert rpc(client, tokens["access_token"], "tools/list", {}).status_code == 401


def test_changing_the_password_signs_every_app_out(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    _, tokens = connect(client, app, ws)
    changed = sign_in(app, ADMIN, ws).post(
        "/api/auth/password/change",
        json={"current_password": PASSWORD, "new_password": "Violet harbour copper 5 sparrow!"},
    )
    assert changed.status_code == 204
    assert rpc(client, tokens["access_token"], "tools/list", {}).status_code == 401


def test_an_oauth_token_reaches_only_admin_workspaces(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    _, tokens = connect(client, app, ws)
    demoted = add_user(app, "peer@customer.example", ws)
    assert demoted  # a second admin, so the first may be made a member
    api = sign_in(app, "peer@customer.example", ws)
    me = next(p for p in api.get("/api/team").json()["members"] if p["email"] == ADMIN)
    assert api.patch(f"/api/team/members/{me['user_id']}", json={"role": "member"}).is_success
    assert "not an admin" in refusal(client, tokens["access_token"], "get_overview")


def test_a_confidential_app_must_send_its_secret(client: TestClient, app: FastAPI, ws: str) -> None:
    registered = register(client, token_endpoint_auth_method="client_secret_post")
    assert registered["client_secret"]
    verifier, challenge = pkce()
    code = approve(app, ws, authorize(client, registered["client_id"], challenge))["code"][0]
    assert exchange(client, registered["client_id"], code, verifier).status_code == 401
    done = exchange(
        client, registered["client_id"], code, verifier, client_secret=registered["client_secret"]
    )
    assert done.status_code == 200, done.text


# ------------------------------------------------------------------ registering


@pytest.mark.parametrize(
    "uri", ["javascript:alert(1)", "http://chat.example/cb", "data:text/html,x", "https://x/#f"]
)
def test_a_dangerous_redirect_cannot_be_registered(client: TestClient, uri: str) -> None:
    response = client.post(
        "/register",
        json={"client_name": "Bad", "redirect_uris": [uri], "token_endpoint_auth_method": "none"},
    )
    assert response.status_code == 400, response.text


@pytest.mark.parametrize(
    "uri", ["http://127.0.0.1:33418/callback", "http://localhost/cb", "cursor://anysphere/cb"]
)
def test_desktop_apps_may_use_loopback_or_their_own_scheme(client: TestClient, uri: str) -> None:
    assert register(client, redirect_uris=[uri])["client_id"]


def test_registrations_are_capped_per_hour(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("outbound.services.oauth.CLIENTS_PER_HOUR", 2)
    register(client)
    register(client)
    assert client.post("/register", json={"redirect_uris": [REDIRECT]}).status_code == 400


# ------------------------------------------------------------------ Settings


def test_settings_lists_connected_apps_and_disconnects_one(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    client_id, tokens = connect(client, app, ws)
    api = sign_in(app, ADMIN, ws)
    card = api.get("/api/integrations/mcp").json()
    assert card["oauth"] is True
    [connected] = card["apps"]
    assert connected["client_id"] == client_id and connected["name"] == "Chat"
    after = api.delete(f"/api/integrations/mcp/apps/{client_id}")
    assert after.status_code == 200 and after.json()["apps"] == []
    assert rpc(client, tokens["access_token"], "tools/list", {}).status_code == 401
    assert api.delete(f"/api/integrations/mcp/apps/{client_id}").status_code == 404


def test_without_https_only_personal_tokens_work(
    make_app: Callable[..., tuple[FastAPI, Services]], ws: str
) -> None:
    from outbound.api.mcp.server import oauth_possible

    assert oauth_possible("https://app.example") and oauth_possible("http://127.0.0.1:8000")
    assert not oauth_possible("http://app.example")


# ------------------------------------------------------------------ read only, and the cap


def test_an_app_approved_for_reading_only_cannot_act_even_after_a_refresh(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    registered = register(client)
    verifier, challenge = pkce()
    request_id = authorize(client, registered["client_id"], challenge)
    api = sign_in(app, ADMIN, ws)
    answered = api.post(
        f"/api/oauth/sign-ins/{request_id}", json={"approve": True, "read_only": True}
    ).json()
    code = parse_qs(urlsplit(answered["redirect_url"]).query)["code"][0]
    tokens = exchange(client, registered["client_id"], code, verifier).json()
    assert call(client, tokens["access_token"], "list_workspaces")["items"]
    targets = [{"website": "x.com"}]
    assert "read-only" in refusal(client, tokens["access_token"], "add_targets", targets=targets)
    renewed = client.post(
        "/token",
        data={"grant_type": "refresh_token", "client_id": registered["client_id"],
              "refresh_token": tokens["refresh_token"]},
    ).json()  # fmt: skip
    assert "read-only" in refusal(client, renewed["access_token"], "add_targets", targets=targets)
    [connected] = api.get("/api/integrations/mcp").json()["apps"]
    assert connected["read_only"] is True


def test_open_sign_ins_are_capped_per_app_and_in_all(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("outbound.services.oauth.WAITING_PER_CLIENT", 2)
    monkeypatch.setattr("outbound.services.oauth.WAITING_IN_ALL", 3)
    first, second = register(client), register(client)
    authorize(client, first["client_id"], pkce()[1])
    authorize(client, first["client_id"], pkce()[1])

    def refused(client_id: str) -> dict[str, list[str]]:
        params = {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": REDIRECT,
            "code_challenge": pkce()[1],
            "code_challenge_method": "S256",
            "state": "s",
        }
        response = client.get("/authorize", params=params)  # fmt: skip
        assert response.status_code == 302, response.text
        location = urlsplit(response.headers["location"])
        assert location.path != "/connect"
        return parse_qs(location.query)

    assert refused(first["client_id"])["error"] == ["temporarily_unavailable"]
    authorize(client, second["client_id"], pkce()[1])  # another app still gets in
    assert refused(second["client_id"])["error"] == ["temporarily_unavailable"]  # 3 in all


def test_answered_sign_ins_no_longer_count_against_the_cap(
    client: TestClient, app: FastAPI, ws: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("outbound.services.oauth.WAITING_PER_CLIENT", 1)
    registered = register(client)
    approve(app, ws, authorize(client, registered["client_id"], pkce()[1]))
    assert authorize(client, registered["client_id"], pkce()[1])


# ------------------------------------------------------------------ sealed secrets, read scope


def stored_secret(app: FastAPI, client_id: str) -> str | None:
    with app.state.container.identity() as ids:
        row = ids.session.execute(
            sa.text("SELECT secret FROM oauth_clients WHERE id = :id"), {"id": client_id}
        ).scalar_one()
    return None if row is None else str(row)


def test_a_client_secret_is_stored_sealed_and_still_works(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    registered = register(client, token_endpoint_auth_method="client_secret_post")
    kept = stored_secret(app, registered["client_id"])
    assert kept and kept.startswith("sealed:") and registered["client_secret"] not in kept
    verifier, challenge = pkce()
    code = approve(app, ws, authorize(client, registered["client_id"], challenge))["code"][0]
    done = exchange(
        client, registered["client_id"], code, verifier, client_secret=registered["client_secret"]
    )
    assert done.status_code == 200, done.text


def test_a_secret_kept_in_the_clear_before_is_sealed_when_next_used(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    registered = register(client, token_endpoint_auth_method="client_secret_post")
    with app.state.container.identity() as ids:
        ids.oauth_clients.set_secret(registered["client_id"], registered["client_secret"])
        ids.commit()
    verifier, challenge = pkce()
    code = approve(app, ws, authorize(client, registered["client_id"], challenge))["code"][0]
    done = exchange(
        client, registered["client_id"], code, verifier, client_secret=registered["client_secret"]
    )
    assert done.status_code == 200, done.text
    assert str(stored_secret(app, registered["client_id"])).startswith("sealed:")


def test_a_sealed_secret_copied_to_another_app_does_not_open(
    client: TestClient, app: FastAPI
) -> None:
    first = register(client, token_endpoint_auth_method="client_secret_post")
    second = register(client, token_endpoint_auth_method="client_secret_post")
    with app.state.container.identity() as ids:
        ids.oauth_clients.set_secret(
            second["client_id"], str(stored_secret(app, first["client_id"]))
        )
        ids.commit()
    response = client.post(
        "/token",
        data={"grant_type": "refresh_token", "client_id": second["client_id"],
              "client_secret": first["client_secret"], "refresh_token": "outbound_x"},
    )  # fmt: skip
    assert response.status_code == 401


def test_an_app_that_asks_only_to_read_gets_only_that(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    registered = register(client)
    verifier, challenge = pkce()
    request_id = authorize(client, registered["client_id"], challenge, scope="outbound:read")
    api = sign_in(app, ADMIN, ws)
    assert api.get(f"/api/oauth/sign-ins/{request_id}").json()["read_only_requested"] is True
    answered = api.post(
        f"/api/oauth/sign-ins/{request_id}", json={"approve": True, "read_only": False}
    ).json()
    code = parse_qs(urlsplit(answered["redirect_url"]).query)["code"][0]
    tokens = exchange(client, registered["client_id"], code, verifier).json()
    assert tokens["scope"] == "outbound:read"
    targets = [{"website": "x.com"}]
    assert "read-only" in refusal(client, tokens["access_token"], "add_targets", targets=targets)
    form = {"grant_type": "refresh_token", "client_id": registered["client_id"]}
    wider = client.post("/token", data={**form, "refresh_token": tokens["refresh_token"],
                                        "scope": "outbound"})  # fmt: skip
    assert wider.status_code == 400 and wider.json()["error"] == "invalid_scope"
    renewed = client.post("/token", data={**form, "refresh_token": tokens["refresh_token"]})
    assert renewed.json()["scope"] == "outbound:read"


def test_a_full_sign_in_reports_the_full_scope(client: TestClient, app: FastAPI, ws: str) -> None:
    _, tokens = connect(client, app, ws)
    assert tokens["scope"] == "outbound"


# ------------------------------------------------------------------ Client ID Metadata Documents

CLIENT_URL = "https://chat.example/oauth/client.json"


def test_the_metadata_says_metadata_documents_are_supported(client: TestClient) -> None:
    meta = client.get("/.well-known/oauth-authorization-server").json()
    assert meta["client_id_metadata_document_supported"] is True
    assert meta["registration_endpoint"].endswith("/register")  # still on for older apps


def test_an_app_known_by_its_metadata_document_signs_in_without_registering(
    client: TestClient, app: FastAPI, ws: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from outbound.providers.client_metadata import ClientMetadata

    fetched: list[str] = []

    def fetch(url: str) -> ClientMetadata:
        fetched.append(url)
        return ClientMetadata(client_id=url, client_name="Chat Desktop", redirect_uris=[REDIRECT])

    monkeypatch.setattr("outbound.api.mcp.oauth.fetch_client_metadata", fetch)
    verifier, challenge = pkce()
    request_id = authorize(client, CLIENT_URL, challenge)
    page = sign_in(app, ADMIN, ws).get(f"/api/oauth/sign-ins/{request_id}").json()
    assert page["client_name"] == "Chat Desktop" and page["verified_host"] == "chat.example"
    code = approve(app, ws, request_id)["code"][0]
    tokens = exchange(client, CLIENT_URL, code, verifier).json()
    assert call(client, tokens["access_token"], "list_workspaces")["items"]
    assert fetched == [CLIENT_URL]  # read once, then trusted for a day
    [connected] = sign_in(app, ADMIN, ws).get("/api/integrations/mcp").json()["apps"]
    assert connected["client_id"] == CLIENT_URL


def test_an_unreadable_metadata_document_means_an_unknown_app(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from outbound.providers.errors import ProviderError

    def fetch(url: str) -> Any:
        raise ProviderError("client_metadata", "the document's client_id is not its own address")

    monkeypatch.setattr("outbound.api.mcp.oauth.fetch_client_metadata", fetch)
    response = client.get(
        "/authorize",
        params={"response_type": "code", "client_id": CLIENT_URL, "redirect_uri": REDIRECT,
                "code_challenge": pkce()[1], "code_challenge_method": "S256"},
    )  # fmt: skip
    assert response.status_code == 400
    assert "chat.example" not in response.headers.get("location", "")


def test_a_registered_app_never_sees_another_apps_document(client: TestClient) -> None:
    registered = register(client)
    assert not registered["client_id"].startswith("https://")


# ------------------------------------------------------------------ the Gemini clients


def flow_with(client: TestClient, app: FastAPI, ws: str, client_id: str, redirect: str) -> Any:
    """A whole sign-in for an app whose callback is ``redirect``: the code reaches the app,
    and its token reads the workspace."""
    verifier, challenge = pkce()
    params = {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": redirect,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "state": "g",
    }
    started = client.get("/authorize", params=params)
    assert started.status_code == 302, started.text
    request_id = parse_qs(urlsplit(started.headers["location"]).query)["request"][0]
    answered = sign_in(app, ADMIN, ws).post(
        f"/api/oauth/sign-ins/{request_id}", json={"approve": True}
    )
    back = urlsplit(answered.json()["redirect_url"])
    assert f"{back.scheme}://{back.netloc}{back.path}" == redirect
    code = parse_qs(back.query)["code"][0]
    tokens = client.post("/token", data={"grant_type": "authorization_code", "code": code,
                         "redirect_uri": redirect, "client_id": client_id,
                         "code_verifier": verifier})  # fmt: skip
    assert tokens.status_code == 200, tokens.text
    assert call(client, tokens.json()["access_token"], "list_workspaces")["items"]
    return tokens.json()


def test_gemini_cli_signs_in_with_its_localhost_callback(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    """Gemini CLI registers itself (dynamic registration) with a callback on a random local
    port and signs in from the browser on the same computer."""
    redirect = "http://localhost:51234/oauth/callback"
    registered = register(client, client_name="Gemini CLI MCP Client", redirect_uris=[redirect])
    flow_with(client, app, ws, registered["client_id"], redirect)


def test_the_gemini_app_signs_in_by_dynamic_registration(
    client: TestClient, app: FastAPI, ws: str
) -> None:
    """The Gemini app's custom apps register themselves when the server supports it (no
    Advanced features needed)."""
    redirect = "https://gemini.google.com/mcp/oauth/callback"
    registered = register(client, client_name="Gemini", redirect_uris=[redirect])
    flow_with(client, app, ws, registered["client_id"], redirect)


def test_antigravity_cli_signs_in_by_its_metadata_document(
    client: TestClient, app: FastAPI, ws: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Antigravity CLI identifies itself by a Client ID Metadata Document and comes back to
    https://antigravity.google/oauth-callback."""
    from outbound.providers.client_metadata import ClientMetadata

    document = "https://antigravity.google/oauth/client-metadata.json"
    redirect = "https://antigravity.google/oauth-callback"
    monkeypatch.setattr(
        "outbound.api.mcp.oauth.fetch_client_metadata",
        lambda url: ClientMetadata(
            client_id=url, client_name="Antigravity", redirect_uris=[redirect]
        ),
    )
    flow_with(client, app, ws, document, redirect)


# ------------------------------------------------------------------ loopback ports (RFC 8252)


def test_claude_code_signs_in_on_whatever_port_it_was_given(
    client: TestClient, app: FastAPI, ws: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Claude Code's metadata document registers port-less loopback callbacks
    (``http://localhost/callback``, ``http://127.0.0.1/callback``) and comes back on a random
    port. RFC 8252 §7.3: a loopback redirect URI matches on any port."""
    from outbound.providers.client_metadata import ClientMetadata

    document = "https://claude.ai/oauth/claude-code-client-metadata"
    monkeypatch.setattr(
        "outbound.api.mcp.oauth.fetch_client_metadata",
        lambda url: ClientMetadata(
            client_id=url, client_name="Claude Code",
            redirect_uris=["http://localhost/callback", "http://127.0.0.1/callback"],
        ),
    )  # fmt: skip
    flow_with(client, app, ws, document, "http://localhost:52938/callback")
    flow_with(client, app, ws, document, "http://127.0.0.1:61001/callback")


@pytest.mark.parametrize(
    "asked",
    [
        "http://localhost:52938/other",  # another path
        "http://evil.example:52938/callback",  # not loopback
        "https://localhost:52938/callback",  # another scheme
        "http://localhost:52938/callback?x=1",  # another query
    ],
)
def test_only_the_port_of_a_loopback_callback_may_differ(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, asked: str
) -> None:
    from outbound.providers.client_metadata import ClientMetadata

    document = "https://claude.ai/oauth/claude-code-client-metadata"
    monkeypatch.setattr(
        "outbound.api.mcp.oauth.fetch_client_metadata",
        lambda url: ClientMetadata(client_id=url, redirect_uris=["http://localhost/callback"]),
    )
    response = client.get(
        "/authorize",
        params={"response_type": "code", "client_id": document, "redirect_uri": asked,
                "code_challenge": pkce()[1], "code_challenge_method": "S256"},
    )  # fmt: skip
    assert response.status_code == 400, response.text
    assert "/connect" not in response.headers.get("location", "")
