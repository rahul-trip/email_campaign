"""Mojeek: web search only, used as a backup for role search.

Docs: https://www.mojeek.com/support/api/search/request_parameters.html and
``.../json_response.html``. ``site:`` operators work inside ``q``.

**Plan:** the key must be on Mojeek's **Business** plan or higher. We store results (the meter
caches them), and only Business and Enterprise carry storage rights; Startup allows caching for
one hour. Business: up to 40 results a request, 10 queries a second, GBP 3 per 1,000 requests.

The key travels as a query parameter, so no error or log here ever carries a URL.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta

import httpx

from outbound.providers.errors import ProviderError, VendorLimitReached
from outbound.providers.http import HttpClient, require_api_key
from outbound.providers.ports import PageText, SearchHit

BASE_URL = "https://api.mojeek.com"
_MAX_RESULTS = 40  # the Business plan's limit


class MojeekSearch:
    name = "mojeek"

    def __init__(
        self,
        api_key: str,
        *,
        client: httpx.Client | None = None,
        today: Callable[[], date] = lambda: datetime.now(UTC).date(),
    ) -> None:
        self._key = require_api_key(self.name, api_key)
        self._today = today
        self._http = HttpClient(self.name, BASE_URL, client=client)

    def search(
        self,
        query: str,
        *,
        max_results: int = 5,
        topic: str = "general",
        days: int | None = None,
    ) -> list[SearchHit]:
        if topic != "general":
            raise ProviderError(self.name, "has no news search")
        params: dict[str, str | int] = {
            "q": query,
            "api_key": self._key,
            "t": max(1, min(max_results, _MAX_RESULTS)),
            "fmt": "json",
        }
        if days:
            params["since"] = f"{self._today() - timedelta(days=days):%Y%m%d}"
        answer = self._http.get_object("/search", params).get("response")
        if not isinstance(answer, dict):
            raise ProviderError(self.name, "GET /search: no response in the answer")
        status = str(answer.get("status") or "")
        if status != "OK":
            if "limit" in status.lower():
                raise VendorLimitReached(self.name, "the vendor's query limit is reached")
            raise ProviderError(self.name, "GET /search: the vendor reported an error")
        return [
            SearchHit(
                url=str(item["url"]),
                title=str(item.get("title") or ""),
                snippet=str(item.get("desc") or ""),
            )
            for item in answer.get("results") or []
            if isinstance(item, dict) and item.get("url")
        ]

    def extract(self, urls: list[str], *, links: bool = False) -> list[PageText]:
        """Mojeek only searches. Saying so beats returning no pages as if none could be read."""
        raise ProviderError(self.name, "cannot read pages: it only searches")
