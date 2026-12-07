"""OAuth sign-in for the MCP server: how Claude.ai and ChatGPT connect without a pasted token.

The MCP SDK serves the OAuth endpoints and checks the protocol (PKCE, the redirect address, code
expiry, client secrets); this service keeps the state behind them and decides who gets a token:

1. A chat app registers itself (``register``).
2. ``/authorize`` opens a sign-in (``open``) and sends the browser to the consent page.
3. On that page a signed-in person who is an admin of at least one workspace approves or
   refuses (``approve``, ``refuse``); approving mints a single-use code.
4. The chat app exchanges the code (``exchange_code``) for an access token (an hour) and a
   refresh token (30 days, replaced each time it is used, ``refresh``).

The tokens are rows of ``api_tokens`` like personal tokens, bound to the person and not to a
workspace, so everything the MCP server does with a personal token holds for them: memberships
read on every call, admins only, and revoked with the password or the account.
"""

from __future__ import annotations

import base64
import binascii
import secrets
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import urlencode, urlsplit

from outbound.db.crypto import Keyring, Sealed, SecretUnreadable
from outbound.db.identity import IdentityUnitOfWorkFactory
from outbound.db.types import utcnow
from outbound.domain import activity as act
from outbound.domain.entities import ApiToken, OAuthClient, OAuthGrant, User, Workspace
from outbound.domain.enums import ActivityCategory, ApiTokenKind, MembershipRole, UserStatus
from outbound.domain.errors import ConfigurationError
from outbound.domain.passwords import hash_token
from outbound.logging import get_logger
from outbound.providers.client_metadata import Fetch
from outbound.providers.errors import ProviderError
from outbound.services.identity import TOKEN_PREFIX, CurrentUser, IdentityError, IdentityService

log = get_logger(__name__)

ACCESS_LIFETIME = timedelta(hours=1)
REFRESH_LIFETIME = timedelta(days=30)
SIGN_IN_LIFETIME = timedelta(minutes=10)  # from /authorize to the code's exchange
CLIENTS_PER_HOUR = 60  # registration is open to anyone; this keeps the table small
# /authorize is open to anyone holding a client id, so sign-ins waiting for an answer are capped
# per app and in all. A person signs in once a minute at most; these leave plenty of room.
WAITING_PER_CLIENT = 20
WAITING_IN_ALL = 500
MAX_REDIRECTS = 10
# Schemes a browser must never be sent to with a code. Others (https, a loopback http, or an
# app's own scheme such as cursor://) are allowed; the consent page names the address.
REFUSED_SCHEMES = {"javascript", "data", "file", "vbscript", "about", "blob"}
LOOPBACK = {"localhost", "127.0.0.1", "[::1]", "::1"}
# Scopes: one for everything a token may do, and one an app asks for to read only. What a token
# reaches is still decided by its person's admin memberships, read on every call.
SCOPE = "outbound"
READ_SCOPE = "outbound:read"
SEALED = "sealed"  # how a stored client secret that is encrypted begins
DOCUMENT_FRESH = timedelta(hours=24)  # how long an app's metadata document is trusted unread


class OAuthRefused(Exception):
    """A step of the OAuth flow refused, with the OAuth error code and a description."""

    def __init__(self, error: str, description: str) -> None:
        super().__init__(description)
        self.error, self.description = error, description


@dataclass(frozen=True)
class Tokens:
    access_token: str
    refresh_token: str
    expires_in: int
    scope: str


@dataclass(frozen=True)
class SignIn:
    """What the consent page shows about a sign-in."""

    client_name: str
    redirect_host: str
    workspaces: list[Workspace]  # where the app will reach: the person's admin workspaces
    read_only_requested: bool  # the app asked only to read (scope outbound:read)
    verified_host: str | None  # the site that publishes the app's metadata document, if any


@dataclass(frozen=True)
class ConnectedApp:
    client_id: str
    name: str
    connected_at: datetime
    last_used_at: datetime | None
    read_only: bool


def redirect_refusal(uri: str) -> str | None:
    """Why a redirect address cannot be registered, or None if it can."""
    parts = urlsplit(uri)
    scheme = parts.scheme.lower()
    if not scheme or scheme in REFUSED_SCHEMES:
        return f"redirect URI {uri!r} is not allowed"
    if parts.fragment:
        return f"redirect URI {uri!r} must not have a fragment"
    if scheme == "http" and (parts.hostname or "") not in LOOPBACK:
        return f"redirect URI {uri!r} must use https"
    if scheme in ("http", "https") and not parts.hostname:
        return f"redirect URI {uri!r} has no host"
    return None


class OAuthService:
    def __init__(
        self, identity_uow: IdentityUnitOfWorkFactory, identity: IdentityService, keyring: Keyring
    ) -> None:
        self._identity = identity_uow
        self._people = identity
        self._keyring = keyring

    # ------------------------------------------------------------------ clients

    def register(
        self, client_id: str, *, name: str, redirect_uris: list[str], details: dict[str, Any],
        secret: str | None,
    ) -> OAuthClient:  # fmt: skip
        if not redirect_uris or len(redirect_uris) > MAX_REDIRECTS:
            raise OAuthRefused(
                "invalid_redirect_uri", f"give from 1 to {MAX_REDIRECTS} redirect URIs"
            )
        for uri in redirect_uris:
            refusal = redirect_refusal(uri)
            if refusal:
                raise OAuthRefused("invalid_redirect_uri", refusal)
        label = " ".join(name.split())[:200] or urlsplit(redirect_uris[0]).hostname or "A chat app"
        try:
            stored = self._seal(client_id, secret) if secret else None
        except ConfigurationError:
            raise OAuthRefused(
                "invalid_client_metadata",
                "this server keeps no client secrets; register as a public client "
                "(token_endpoint_auth_method none)",
            ) from None
        with self._identity() as ids:
            if ids.oauth_clients.registered_since(utcnow() - timedelta(hours=1)) >= (
                CLIENTS_PER_HOUR
            ):
                log.warning("oauth_registration_throttled")
                raise OAuthRefused(
                    "invalid_client_metadata", "too many registrations; try again in an hour"
                )
            client = ids.oauth_clients.add(
                client_id, name=label, redirect_uris=redirect_uris, details=details, secret=stored
            )
            ids.commit()
        log.info("oauth_client_registered", client_id=client_id)
        return replace(client, secret=secret)

    def client(self, client_id: str) -> OAuthClient | None:
        """A registered app, with its secret readable (the SDK compares it as given). A secret
        stored before secrets were encrypted is sealed now."""
        with self._identity() as ids:
            client = ids.oauth_clients.get(client_id)
            if client is None or client.secret is None:
                return client
            if not client.secret.startswith(f"{SEALED}:"):
                ids.oauth_clients.set_secret(client_id, self._seal(client_id, client.secret))
                ids.commit()
                return client
        try:
            return replace(client, secret=self._open(client_id, client.secret))
        except SecretUnreadable:
            log.warning("oauth_client_secret_unreadable", client_id=client_id)
            return None

    def client_from_document(self, url: str, fetch: Fetch) -> OAuthClient | None:
        """An app known by its Client ID Metadata Document (its client id is the document's
        https URL): read again when older than a day, None when it cannot be read or used."""
        now = utcnow()
        with self._identity() as ids:
            known = ids.oauth_clients.get(url)
            if known and known.fetched_at and now - known.fetched_at < DOCUMENT_FRESH:
                return known
            if (
                known is None
                and ids.oauth_clients.registered_since(now - timedelta(hours=1)) >= CLIENTS_PER_HOUR
            ):
                log.warning("oauth_registration_throttled")
                return None
        try:
            document = fetch(url)
        except ProviderError as error:
            log.warning("oauth_client_document_refused", reason=str(error))
            return None
        for uri in document.redirect_uris:
            if redirect_refusal(uri):
                log.warning("oauth_client_document_refused", reason="redirect not allowed")
                return None
        host = urlsplit(url).hostname or "a chat app"
        details = {
            "client_id": url,
            "client_name": document.client_name,
            "client_uri": document.client_uri,
            "logo_uri": document.logo_uri,
            "redirect_uris": document.redirect_uris,
            "token_endpoint_auth_method": "none",
            "grant_types": document.grant_types,
            "response_types": document.response_types,
            "scope": document.scope or f"{SCOPE} {READ_SCOPE}",
        }
        name = " ".join((document.client_name or host).split())[:200]
        with self._identity() as ids:
            saved = ids.oauth_clients.save_document(
                url, name=name, redirect_uris=document.redirect_uris, details=details,
                fetched_at=now,
            )  # fmt: skip
            ids.commit()
        log.info("oauth_client_document_read", client_id=url)
        return saved

    def _seal(self, client_id: str, secret: str) -> str:
        sealed = self._keyring.seal(secret, _aad(client_id))
        nonce = base64.b64encode(sealed.nonce).decode()
        text = base64.b64encode(sealed.ciphertext).decode()
        return f"{SEALED}:{sealed.key_version}:{nonce}:{text}"

    def _open(self, client_id: str, stored: str) -> str:
        try:
            _, version, nonce, text = stored.split(":")
            sealed = Sealed(int(version), base64.b64decode(nonce), base64.b64decode(text))
        except (ValueError, binascii.Error):
            raise SecretUnreadable("the stored secret is not in the sealed form") from None
        return self._keyring.open(sealed, _aad(client_id))

    # ------------------------------------------------------------------ signing in

    def open(
        self, client_id: str, *, redirect_uri: str, redirect_uri_explicit: bool,
        code_challenge: str, state: str | None, scopes: list[str], resource: str | None,
    ) -> str:  # fmt: skip
        """Start a sign-in; returns the id the consent page is opened with (shown once)."""
        request_id = secrets.token_urlsafe(32)
        now = utcnow()
        with self._identity() as ids:
            ids.oauth_grants.forget_before(now - timedelta(days=1))
            if (
                ids.oauth_grants.waiting(now, client_id) >= WAITING_PER_CLIENT
                or ids.oauth_grants.waiting(now) >= WAITING_IN_ALL
            ):
                ids.commit()  # keep the clean-up
                log.warning("oauth_sign_ins_throttled", client_id=client_id)
                raise OAuthRefused(
                    "temporarily_unavailable",
                    "too many sign-ins are waiting; try again in a few minutes",
                )
            ids.oauth_grants.open(
                client_id, hash_token(request_id), redirect_uri=redirect_uri,
                redirect_uri_explicit=redirect_uri_explicit, code_challenge=code_challenge,
                state=state, scopes=" ".join(scopes), resource=resource,
                expires_at=now + SIGN_IN_LIFETIME,
            )  # fmt: skip
            ids.commit()
        return request_id

    def sign_in(self, current: CurrentUser, request_id: str) -> SignIn:
        """What the consent page shows: the app, where it will send the browser, and the
        workspaces it will reach."""
        grant, client = self._pending(request_id)
        return SignIn(
            client_name=client.name,
            redirect_host=_host(grant.redirect_uri),
            workspaces=self._admin_workspaces(current),
            read_only_requested=_asks_to_read_only(grant.scopes),
            verified_host=urlsplit(client.id).hostname if client.fetched_at else None,
        )

    def approve(self, current: CurrentUser, request_id: str, *, read_only: bool = False) -> str:
        """The person said yes, to everything or to reading only: a single-use code, and the
        address to send the browser to. An app that asked only to read gets only that."""
        grant, client = self._pending(request_id)
        read_only = read_only or _asks_to_read_only(grant.scopes)
        if not self._admin_workspaces(current):
            raise IdentityError(
                403,
                "not_an_admin",
                "You are not an admin of any workspace, and chat apps connect only for "
                "workspace admins.",
            )
        code = secrets.token_urlsafe(32)
        with self._identity() as ids:
            if not ids.oauth_grants.decide(
                grant.id, user_id=current.user.id, code_hash=hash_token(code), now=utcnow(),
                read_only=read_only,
            ):  # fmt: skip
                raise _gone()
            ids.audit.record(
                "mcp_app_authorized", actor_user_id=current.user.id, target_type="oauth_client",
                target_id=client.id, data={"name": client.name, "read_only": read_only},
            )  # fmt: skip
            ids.commit()
        log.info("oauth_sign_in_approved", client_id=client.id)
        self._people.activity.record(
            act.MCP_APP_AUTHORIZED, ActivityCategory.INTEGRATIONS, user_id=current.user.id,
            properties={"client_name": client.name, "read_only": read_only},
        )  # fmt: skip
        return _redirect(grant, code=code)

    def refuse(self, current: CurrentUser, request_id: str) -> str:
        """The person said no: the browser goes back with ``access_denied``."""
        grant, client = self._pending(request_id)
        with self._identity() as ids:
            if not ids.oauth_grants.decide(
                grant.id, user_id=current.user.id, code_hash=None, now=utcnow()
            ):
                raise _gone()
            ids.commit()
        log.info("oauth_sign_in_refused", client_id=client.id)
        return _redirect(grant, error="access_denied")

    def _pending(self, request_id: str) -> tuple[OAuthGrant, OAuthClient]:
        with self._identity() as ids:
            grant = ids.oauth_grants.by_request(hash_token(request_id))
            if grant is None or grant.user_id or grant.used_at or grant.expires_at <= utcnow():
                raise _gone()
            client = ids.oauth_clients.get(grant.client_id)
            if client is None:
                raise _gone()
            return grant, client

    def _admin_workspaces(self, current: CurrentUser) -> list[Workspace]:
        return [
            w for w, role in self._people.workspaces_of(current) if role is MembershipRole.ADMIN
        ]

    # ------------------------------------------------------------------ tokens

    def code(self, client_id: str, code: str) -> OAuthGrant | None:
        """An approved, unspent code of this client; None for anything else."""
        with self._identity() as ids:
            grant = ids.oauth_grants.by_code(hash_token(code))
        if grant is None or grant.client_id != client_id or grant.user_id is None:
            return None
        if grant.used_at is not None:
            log.warning("oauth_code_replayed", client_id=client_id)
            return None
        return grant

    def exchange_code(self, client: OAuthClient, grant: OAuthGrant) -> Tokens:
        if grant.user_id is None:
            raise OAuthRefused("invalid_grant", "the sign-in was not approved")
        with self._identity() as ids:
            if not ids.oauth_grants.use(grant.id, utcnow()):
                raise OAuthRefused("invalid_grant", "the code was already used")
            user = ids.users.get(grant.user_id)
            if user.status is not UserStatus.ACTIVE:
                raise OAuthRefused("invalid_grant", "the account is not active")
            tokens = self._mint(ids, user, client, read_only=grant.read_only)
            ids.commit()
        log.info("oauth_tokens_issued", client_id=client.id, user_id=user.id)
        return tokens

    def refresh_token(self, client_id: str, token: str) -> tuple[ApiToken, str] | None:
        """A live refresh token of this client and its person's id; None for anything else."""
        if not token.startswith(TOKEN_PREFIX) or len(token) > 200:
            return None
        with self._identity() as ids:
            found = ids.api_tokens.with_user(hash_token(token))
        if found is None:
            return None
        made, user = found
        if made.kind is not ApiTokenKind.OAUTH_REFRESH or made.client_id != client_id:
            return None
        if made.revoked_at or (made.expires_at and made.expires_at <= utcnow()):
            return None
        if user.status is not UserStatus.ACTIVE:
            return None
        return made, user.id

    def refresh(
        self, client: OAuthClient, token_id: str, user_id: str, *, read_only: bool
    ) -> Tokens:
        """A new pair for a refresh token, which is spent: of two racing uses, one fails. The
        new pair can do what the old one could (reading only stays reading only)."""
        with self._identity() as ids:
            if not ids.api_tokens.revoke_if_live(token_id):
                raise OAuthRefused("invalid_grant", "the refresh token was already used")
            user = ids.users.get(user_id)
            tokens = self._mint(ids, user, client, read_only=read_only)
            ids.commit()
        return tokens

    def revoke(self, token: str) -> None:
        """Revoke a token and, with it, every token its app holds for that person."""
        with self._identity() as ids:
            found = ids.api_tokens.with_user(hash_token(token))
            if found is None or found[0].client_id is None:
                return
            made, user = found
            ids.api_tokens.revoke_client(user.id, made.client_id)  # type: ignore[arg-type]
            ids.commit()
        log.info("oauth_tokens_revoked", client_id=made.client_id)

    def _mint(self, ids: Any, user: User, client: OAuthClient, *, read_only: bool) -> Tokens:
        """An access and a refresh token; the scope they report says what they may do."""
        now = utcnow()
        access = TOKEN_PREFIX + secrets.token_urlsafe(32)
        refresh = TOKEN_PREFIX + secrets.token_urlsafe(32)
        for token, kind, lifetime in (
            (access, ApiTokenKind.OAUTH_ACCESS, ACCESS_LIFETIME),
            (refresh, ApiTokenKind.OAUTH_REFRESH, REFRESH_LIFETIME),
        ):
            ids.api_tokens.create(
                user.id, kind, hash_token(token), name=client.name[:100], last4=token[-4:],
                expires_at=now + lifetime, client_id=client.id, read_only=read_only,
            )  # fmt: skip
        scope = READ_SCOPE if read_only else SCOPE
        return Tokens(access, refresh, int(ACCESS_LIFETIME.total_seconds()), scope)

    # ------------------------------------------------------------------ connected apps

    def apps(self, current: CurrentUser) -> list[ConnectedApp]:
        """The chat apps signed in as this person, with a token that still works."""
        now = utcnow()
        with self._identity() as ids:
            tokens = [
                *ids.api_tokens.live(current.user.id, ApiTokenKind.OAUTH_ACCESS, now),
                *ids.api_tokens.live(current.user.id, ApiTokenKind.OAUTH_REFRESH, now),
            ]
            names = ids.oauth_clients.named(sorted({t.client_id for t in tokens if t.client_id}))
        found: dict[str, ConnectedApp] = {}
        for token in tokens:
            if not token.client_id:
                continue
            seen = found.get(token.client_id)
            used = max(
                (t for t in (token.last_used_at, seen.last_used_at if seen else None) if t),
                default=None,
            )
            since = min(token.created_at, seen.connected_at) if seen else token.created_at
            name = names.get(token.client_id, token.name)
            found[token.client_id] = ConnectedApp(
                token.client_id, name, since, used, token.read_only
            )
        return sorted(found.values(), key=lambda app: app.connected_at, reverse=True)

    def disconnect(self, current: CurrentUser, client_id: str) -> None:
        with self._identity() as ids:
            if not ids.api_tokens.revoke_client(current.user.id, client_id):
                raise IdentityError(404, "not_found", "That app is not connected.")
            ids.audit.record(
                "mcp_app_disconnected", actor_user_id=current.user.id,
                target_type="oauth_client", target_id=client_id,
            )  # fmt: skip
            ids.commit()
        log.info("oauth_app_disconnected", client_id=client_id)
        self._people.activity.record(
            act.MCP_APP_DISCONNECTED, ActivityCategory.INTEGRATIONS, user_id=current.user.id
        )


def _aad(client_id: str) -> bytes:
    return f"oauth_client|{client_id}".encode()


def _asks_to_read_only(scopes: str) -> bool:
    asked = set(scopes.split())
    return READ_SCOPE in asked and SCOPE not in asked


def _gone() -> IdentityError:
    return IdentityError(
        410,
        "sign_in_expired",
        "This sign-in has expired or was already answered. Start connecting again from your "
        "chat app.",
    )


def _host(uri: str) -> str:
    parts = urlsplit(uri)
    return parts.hostname or f"{parts.scheme}:"


def _redirect(grant: OAuthGrant, **values: str) -> str:
    query = {**values, **({"state": grant.state} if grant.state else {})}
    joiner = "&" if urlsplit(grant.redirect_uri).query else "?"
    return f"{grant.redirect_uri}{joiner}{urlencode(query)}"
