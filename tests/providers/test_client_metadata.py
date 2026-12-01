"""Client ID Metadata Documents: the fetch is guarded, and the document is checked."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from outbound.providers.client_metadata import fetch_client_metadata, url_refusal
from outbound.providers.errors import ProviderError

URL = "https://chat.example/oauth/client.json"
DOCUMENT = {
    "client_id": URL,
    "client_name": "Chat",
    "redirect_uris": ["https://chat.example/callback"],
    "token_endpoint_auth_method": "none",
}


def public(host: str, port: int) -> list[str]:
    return ["93.184.216.34"]


def serve(body: Any, status: int = 200, seen: list[httpx.Request] | None = None) -> Any:
    def handle(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        text = body if isinstance(body, bytes) else json.dumps(body).encode()
        return httpx.Response(status, content=text)

    return httpx.MockTransport(handle)


def test_a_good_document_is_read_from_the_checked_address() -> None:
    seen: list[httpx.Request] = []
    found = fetch_client_metadata(URL, resolve=public, transport=serve(DOCUMENT, seen=seen))
    assert found.client_name == "Chat" and found.redirect_uris == ["https://chat.example/callback"]
    [request] = seen
    assert request.url.host == "93.184.216.34" and request.url.path == "/oauth/client.json"
    assert request.headers["host"] == "chat.example"


@pytest.mark.parametrize(
    "url",
    ["http://chat.example/c.json", "https://chat.example/", "https://chat.example",
     "https://u:p@chat.example/c.json", "https://chat.example/c.json#x",
     "https://chat.example/a/../c.json"],
)  # fmt: skip
def test_only_an_https_url_naming_a_document_is_a_client_id(url: str) -> None:
    assert url_refusal(url)


def test_a_private_address_is_never_fetched() -> None:
    with pytest.raises(ProviderError, match="private"):
        fetch_client_metadata(URL, resolve=lambda h, p: ["10.0.0.5"], transport=serve(DOCUMENT))


@pytest.mark.parametrize(
    ("body", "status", "reason"),
    [
        ({**DOCUMENT, "client_id": "https://evil.example/c.json"}, 200, "own address"),
        ({**DOCUMENT, "client_secret": "x"}, 200, "secret"),
        ({**DOCUMENT, "token_endpoint_auth_method": "private_key_jwt"}, 200, "public"),
        ({**DOCUMENT, "redirect_uris": []}, 200, "valid"),
        (b"not json", 200, "valid"),
        (b"x" * 20_000, 200, "too large"),
        (DOCUMENT, 302, "302"),
    ],
)
def test_a_bad_document_is_refused(body: Any, status: int, reason: str) -> None:
    with pytest.raises(ProviderError, match=reason):
        fetch_client_metadata(URL, resolve=public, transport=serve(body, status))
