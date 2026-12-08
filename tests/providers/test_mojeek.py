"""Mojeek search, with answers shaped as its documentation shows. No network."""

from __future__ import annotations

from datetime import date

import httpx
import pytest

from outbound.config import Settings
from outbound.providers.adapters.mojeek import MojeekSearch
from outbound.providers.errors import ProviderError, VendorLimitReached
from outbound.providers.registry import build_backup_search

KEY = "mojeek-secret-key"
ANSWER = {
    "response": {
        "status": "OK",
        "head": {"query": "x", "results": 1},
        "results": [
            {"url": "https://acme.test/jobs/1", "title": "Engineer", "desc": "Join us"},
            {"title": "no address"},
        ],
    }
}


def _search(handler: httpx.MockTransport) -> MojeekSearch:
    return MojeekSearch(
        KEY, client=httpx.Client(transport=handler), today=lambda: date(2026, 3, 11)
    )


def test_a_search_sends_the_documented_parameters_and_maps_the_results() -> None:
    seen: list[httpx.URL] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url)
        return httpx.Response(200, json=ANSWER)

    hits = _search(httpx.MockTransport(handler)).search("site:acme.test x", max_results=99, days=10)

    assert [(h.url, h.title, h.snippet) for h in hits] == [
        ("https://acme.test/jobs/1", "Engineer", "Join us")
    ]
    assert seen[0].host == "api.mojeek.com" and seen[0].path == "/search"
    assert dict(seen[0].params) == {
        "q": "site:acme.test x",
        "api_key": KEY,
        "t": "40",
        "fmt": "json",
        "since": "20260301",
    }


@pytest.mark.parametrize(
    ("response", "kind"),
    [
        (httpx.Response(403, text=KEY), ProviderError),
        (httpx.Response(200, json={"response": {"status": f"ERROR: bad {KEY}"}}), ProviderError),
        (
            httpx.Response(200, json={"response": {"status": "ERROR: Daily Limit Reached"}}),
            VendorLimitReached,
        ),
    ],
)
def test_errors_never_carry_the_key(response: httpx.Response, kind: type[Exception]) -> None:
    with pytest.raises(kind) as caught:
        _search(httpx.MockTransport(lambda request: response)).search("x")
    assert KEY not in str(caught.value)


def test_it_says_it_cannot_read_pages() -> None:
    with pytest.raises(ProviderError, match="only searches"):
        _search(httpx.MockTransport(lambda r: httpx.Response(500))).extract(["https://a.test"])


def test_it_exists_only_with_a_key() -> None:
    assert build_backup_search(Settings(_env_file=None)) is None
    built = build_backup_search(Settings(_env_file=None, mojeek_api_key=KEY))
    assert built is not None and built.name == "mojeek"
