"""The MCP SDK's OAuth authorization-server provider, over ``services/oauth.py``.

The SDK serves ``/register``, ``/authorize``, ``/token``, ``/revoke`` and the metadata, and
checks the protocol itself: PKCE (S256), the exact redirect address, code expiry and client
secrets. This class only stores and looks up what those steps need, and sends ``/authorize``
to the web app's consent page (``/connect``), where a signed-in admin says yes or no.

It also answers ``load_access_token`` for every bearer token at ``/mcp``: OAuth access tokens
and the personal tokens made in Settings, which are checked the same way.
"""

from __future__ import annotations

from functools import partial
from typing import Any
from urllib.parse import quote, urlsplit

import anyio.to_thread
from mcp.server.auth.provider import (
    AccessToken,
    AuthorizationCode,
    AuthorizationParams,
    AuthorizeError,
    RefreshToken,
    RegistrationError,
    TokenError,
)
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from pydantic import AnyUrl

from outbound.api.mcp.access import CALLER, READ_ONLY
from outbound.logging import get_logger
from outbound.providers.client_metadata import Fetch, fetch_client_metadata
from outbound.services.identity import IdentityService
from outbound.services.oauth import READ_SCOPE, SCOPE, OAuthRefused, OAuthService, Tokens

log = get_logger(__name__)

CONSENT_PATH = "/connect"


LOOPBACK = {"localhost", "127.0.0.1", "::1"}


def _loopback_match(asked: str, registered: list[str]) -> bool:
    """Whether ``asked`` is a loopback callback matching a registered one but for the port.

    A native app (Claude Code, Gemini CLI) listens on whatever port the system gives it, so
    RFC 8252 §7.3 says the server MUST allow any port on a loopback redirect URI: Claude Code
    registers ``http://localhost/callback`` and comes back to ``http://localhost:52938/callback``.
    Scheme, host, path and query must still match exactly."""
    a = urlsplit(asked)
    if a.scheme != "http" or (a.hostname or "") not in LOOPBACK:
        return False
    for uri in registered:
        r = urlsplit(uri)
        if (r.scheme, r.hostname, r.path or "/", r.query) == (
            a.scheme, a.hostname, a.path or "/", a.query
        ):  # fmt: skip
            return True
    return False


class Client(OAuthClientInformationFull):
    """A registered chat app, with RFC 8252's loopback rule: any port on a loopback callback."""

    def validate_redirect_uri(self, redirect_uri: AnyUrl | None) -> AnyUrl:
        registered = [str(u) for u in self.redirect_uris or []]
        if redirect_uri is not None and _loopback_match(str(redirect_uri), registered):
            return redirect_uri
        return super().validate_redirect_uri(redirect_uri)


class Code(AuthorizationCode):
    grant_id: str


class Refresh(RefreshToken):
    token_id: str
    user_id: str
    read_only: bool


class Provider:
    """``OAuthAuthorizationServerProvider[Code, Refresh, AccessToken]`` for the SDK."""

    def __init__(
        self,
        oauth: OAuthService,
        identity: IdentityService,
        base_url: str,
        fetch: Fetch | None = None,
    ) -> None:
        self._oauth = oauth
        self._identity = identity
        self._base = base_url.rstrip("/")
        self._fetch = fetch

    # ------------------------------------------------------------------ clients

    async def get_client(self, client_id: str) -> OAuthClientInformationFull | None:
        if client_id.startswith("https://"):  # a Client ID Metadata Document
            fetch = self._fetch or fetch_client_metadata
            client = await anyio.to_thread.run_sync(
                self._oauth.client_from_document, client_id, fetch
            )
        else:
            client = await anyio.to_thread.run_sync(self._oauth.client, client_id)
        if client is None:
            return None
        return Client.model_validate(
            {**client.details, "client_id": client.id, "client_secret": client.secret}
        )

    async def register_client(self, client_info: OAuthClientInformationFull) -> None:
        if client_info.client_id is None:  # the SDK always sets it
            raise RegistrationError("invalid_client_metadata", "no client id")
        register = partial(
            self._oauth.register,
            client_info.client_id,
            name=client_info.client_name or "",
            redirect_uris=[str(uri) for uri in client_info.redirect_uris or []],
            details=client_info.model_dump(mode="json", exclude={"client_secret"}),
            secret=client_info.client_secret,
        )
        try:
            await anyio.to_thread.run_sync(register)
        except OAuthRefused as refused:
            if refused.error == "invalid_redirect_uri":
                raise RegistrationError("invalid_redirect_uri", refused.description) from None
            raise RegistrationError("invalid_client_metadata", refused.description) from None

    # ------------------------------------------------------------------ signing in

    async def authorize(
        self, client: OAuthClientInformationFull, params: AuthorizationParams
    ) -> str:
        open_sign_in = partial(
            self._oauth.open,
            str(client.client_id),
            redirect_uri=str(params.redirect_uri),
            redirect_uri_explicit=params.redirect_uri_provided_explicitly,
            code_challenge=params.code_challenge,
            state=params.state,
            scopes=params.scopes or [],
            resource=params.resource,
        )
        try:
            request_id = await anyio.to_thread.run_sync(open_sign_in)
        except OAuthRefused as refused:
            raise AuthorizeError("temporarily_unavailable", refused.description) from None
        return f"{self._base}{CONSENT_PATH}?request={quote(request_id)}"

    async def load_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: str
    ) -> Code | None:
        grant = await anyio.to_thread.run_sync(
            self._oauth.code, str(client.client_id), authorization_code
        )
        if grant is None:
            return None
        return Code(
            code=authorization_code,
            scopes=grant.scopes.split(),
            expires_at=grant.expires_at.timestamp(),
            client_id=grant.client_id,
            code_challenge=grant.code_challenge,
            redirect_uri=AnyUrl(grant.redirect_uri),
            redirect_uri_provided_explicitly=grant.redirect_uri_explicit,
            resource=grant.resource,
            subject=grant.user_id,
            grant_id=grant.id,
        )

    async def exchange_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: Code
    ) -> OAuthToken:
        def exchange() -> Tokens:
            found = self._oauth.client(str(client.client_id))
            grant = self._oauth.code(str(client.client_id), authorization_code.code)
            if found is None or grant is None or grant.id != authorization_code.grant_id:
                raise OAuthRefused("invalid_grant", "the code is not valid")
            return self._oauth.exchange_code(found, grant)

        return _token(await _run(exchange))

    # ------------------------------------------------------------------ tokens

    async def load_refresh_token(
        self, client: OAuthClientInformationFull, refresh_token: str
    ) -> Refresh | None:
        found = await anyio.to_thread.run_sync(
            self._oauth.refresh_token, str(client.client_id), refresh_token
        )
        if found is None:
            return None
        made, user_id = found
        return Refresh(
            token=refresh_token,
            client_id=str(made.client_id),
            scopes=[READ_SCOPE if made.read_only else SCOPE],
            expires_at=int(made.expires_at.timestamp()) if made.expires_at else None,
            subject=user_id,
            token_id=made.id,
            user_id=user_id,
            read_only=made.read_only,
        )

    async def exchange_refresh_token(
        self, client: OAuthClientInformationFull, refresh_token: Refresh, scopes: list[str]
    ) -> OAuthToken:
        def rotate() -> Tokens:
            found = self._oauth.client(str(client.client_id))
            if found is None:
                raise OAuthRefused("invalid_client", "the app is no longer registered")
            # A refresh keeps what the sign-in allowed, whatever scope it asks for now.
            return self._oauth.refresh(
                found, refresh_token.token_id, refresh_token.user_id,
                read_only=refresh_token.read_only,
            )  # fmt: skip

        return _token(await _run(rotate))

    async def load_access_token(self, token: str) -> AccessToken | None:
        """Any bearer token at ``/mcp``: an OAuth access token or a personal token."""
        found = await anyio.to_thread.run_sync(self._identity.bearer, token)
        if found is None:
            log.info("mcp_token_refused")
            return None
        user, made = found
        return AccessToken(
            token=token,
            client_id=made.client_id or user.session_id,
            scopes=[READ_SCOPE if made.read_only else SCOPE],
            expires_at=int(made.expires_at.timestamp()) if made.expires_at else None,
            subject=user.user.id,
            claims={CALLER: user, READ_ONLY: made.read_only},
        )

    async def revoke_token(self, token: AccessToken | Refresh) -> None:
        await anyio.to_thread.run_sync(self._oauth.revoke, token.token)


async def _run(step: Any) -> Tokens:
    try:
        tokens: Tokens = await anyio.to_thread.run_sync(step)
    except OAuthRefused as refused:
        raise TokenError(refused.error, refused.description) from None  # type: ignore[arg-type]
    return tokens


def _token(tokens: Tokens) -> OAuthToken:
    return OAuthToken(
        access_token=tokens.access_token,
        token_type="Bearer",  # noqa: S106 - the OAuth token type, not a secret
        expires_in=tokens.expires_in,
        refresh_token=tokens.refresh_token,
        scope=tokens.scope or None,
    )
