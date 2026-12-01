"""Client ID Metadata Documents: how a chat app identifies itself when it signs in by OAuth.

Under the MCP authorization spec (2026-07-28, the preferred way; dynamic registration is
deprecated), an app's ``client_id`` is an https URL, and the JSON document at that URL is its
registration: its name and the redirect addresses it may use. This adapter fetches and checks
that document. The URL comes from whoever calls ``/authorize``, so it is treated like a host a
customer typed: it must resolve to public addresses only (``netguard``), the connection goes to
the address that was checked (with the original name for TLS), no redirect is followed, and the
answer is small and quick or refused.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from urllib.parse import urlsplit, urlunsplit

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from outbound.providers.errors import ProviderError
from outbound.providers.netguard import Resolve, public_address, system_resolve

PROVIDER = "client_metadata"
PUBLIC = "none"  # the OAuth name for a client with no secret
MAX_BYTES = 10_000  # a registration is a few hundred bytes; the draft suggests 5 KB
TIMEOUT = 5.0


class ClientMetadata(BaseModel):
    """The parts of an app's metadata document we use; anything else is ignored."""

    model_config = ConfigDict(extra="ignore")

    client_id: str
    client_name: str | None = Field(default=None, max_length=200)
    client_uri: str | None = None
    logo_uri: str | None = None
    redirect_uris: list[str] = Field(min_length=1, max_length=10)
    token_endpoint_auth_method: str = PUBLIC
    grant_types: list[str] = ["authorization_code", "refresh_token"]
    response_types: list[str] = ["code"]
    scope: str | None = None


def url_refusal(url: str) -> str | None:
    """Why ``url`` cannot be a client id, or None: https, a path, no fragment, user or dots."""
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname:
        return "a client id URL must be https"
    if parts.fragment or parts.username or parts.password:
        return "a client id URL must not carry a fragment or credentials"
    if parts.path in ("", "/") or any(seg in (".", "..") for seg in parts.path.split("/")):
        return "a client id URL must name a document by its path"
    if len(url) > 255:
        return "a client id URL must be at most 255 characters"
    return None


def fetch_client_metadata(
    url: str,
    *,
    resolve: Resolve = system_resolve,
    transport: httpx.BaseTransport | None = None,
) -> ClientMetadata:
    """The checked metadata document at ``url``, or a ProviderError saying why not."""
    refusal = url_refusal(url)
    if refusal:
        raise ProviderError(PROVIDER, refusal)
    parts = urlsplit(url)
    host = parts.hostname or ""
    port = parts.port or 443
    address = public_address(PROVIDER, host, port, allowed_ports={443}, resolve=resolve)
    pinned = f"[{address}]" if ":" in address else address
    target = urlunsplit(("https", f"{pinned}:{port}", parts.path, parts.query, ""))
    try:
        with (
            httpx.Client(transport=transport, timeout=TIMEOUT, follow_redirects=False) as http,
            http.stream(
                "GET",
                target,
                headers={"Host": parts.netloc, "Accept": "application/json"},
                extensions={"sni_hostname": host},
            ) as response,
        ):
            if response.status_code != 200:
                raise ProviderError(PROVIDER, f"the document answered {response.status_code}")
            body = b""
            for chunk in response.iter_bytes():
                body += chunk
                if len(body) > MAX_BYTES:
                    raise ProviderError(PROVIDER, "the document is too large")
    except httpx.HTTPError as error:
        raise ProviderError(PROVIDER, f"cannot read the document: {type(error).__name__}") from None
    return _checked(url, body)


def _checked(url: str, body: bytes) -> ClientMetadata:
    try:
        raw = json.loads(body)
        found = ClientMetadata.model_validate(raw)
    except (ValueError, ValidationError):
        raise ProviderError(
            PROVIDER, "the document is not a valid client metadata document"
        ) from None
    if found.client_id != url:
        raise ProviderError(PROVIDER, "the document's client_id is not its own address")
    if isinstance(raw, dict) and ("client_secret" in raw or "client_secret_expires_at" in raw):
        raise ProviderError(PROVIDER, "a metadata document must not hold a client secret")
    if found.token_endpoint_auth_method != PUBLIC:
        raise ProviderError(PROVIDER, "only public clients (token_endpoint_auth_method none)")
    if "authorization_code" not in found.grant_types or "code" not in found.response_types:
        raise ProviderError(PROVIDER, "the client must use the authorization code flow")
    return found


Fetch = Callable[[str], ClientMetadata]
