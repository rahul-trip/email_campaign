from __future__ import annotations

import json
from datetime import date

import httpx
import pytest

from outbound.providers.adapters.tavily import TavilySearch, _with_links
from outbound.providers.errors import BudgetExceeded
from tests.contract._shared import SECRET
from tests.contract.search_contract import SearchProviderContract
from tests.providers.helpers import Handler, always, mock_client, respond


class TestTavilySearch(SearchProviderContract):
    def build(self, handler: Handler, api_key: str = SECRET) -> TavilySearch:
        return TavilySearch(api_key, client=mock_client(handler), today=lambda: date(2026, 10, 22))

    def search_response(self) -> httpx.Response:
        return respond("tavily/search.json")

    def extract_response(self) -> httpx.Response:
        return respond("tavily/extract.json")

    def test_search_maps_vendor_fields(self) -> None:
        hit = self.build(always(self.search_response())).search("q")[0]
        assert (hit.url, hit.title, hit.snippet, hit.score) == (
            "https://acme.com/team",
            "Acme leadership team",
            "Jane Doe, CTO.",
            0.91,
        )

    def test_failed_and_empty_pages_are_left_out(self) -> None:
        pages = self.build(always(self.extract_response())).extract(["a", "b", "c"])
        assert [page.url for page in pages] == ["https://acme.com/about"]

    def test_key_is_a_bearer_token_and_max_results_is_capped(self) -> None:
        seen: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(request)
            return self.search_response()

        self.build(handler).search("q", max_results=500)
        assert seen[0].headers["authorization"] == f"Bearer {SECRET}"
        assert json.loads(seen[0].read())["max_results"] == 20

    def test_extract_is_split_into_requests_of_at_most_20_urls(self) -> None:
        sizes: list[int] = []

        def handler(request: httpx.Request) -> httpx.Response:
            sizes.append(len(json.loads(request.read())["urls"]))
            return self.extract_response()

        self.build(handler).extract([f"https://acme.com/{i}" for i in range(45)])
        assert sizes == [20, 20, 5]

    @pytest.mark.parametrize("status", [432, 433])
    def test_vendor_plan_limits_are_reported_as_budget_exceeded(self, status: int) -> None:
        with pytest.raises(BudgetExceeded):
            self.build(always(httpx.Response(status))).search("q")

    def test_a_news_search_asks_for_news_since_a_date_and_maps_the_published_date(self) -> None:
        seen: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(request)
            return respond("tavily/news.json")

        hits = self.build(handler).search("Acme", topic="news", days=180)
        body = json.loads(seen[0].read())
        assert (body["topic"], body["start_date"], body["filter_by_published_date"]) == (
            "news",
            "2026-04-25",
            True,
        )
        assert [(h.title, h.published_date) for h in hits] == [
            ("Acme wins Leeds contract", "2026-10-10"),
            ("Acme named a Gartner cool vendor", None),
        ]

    def test_a_general_search_sends_no_topic_or_dates(self) -> None:
        seen: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(request)
            return self.search_response()

        self.build(handler).search("q")
        assert not {"topic", "start_date", "filter_by_published_date"} & set(
            json.loads(seen[0].read())
        )


def test_extract_with_links_asks_for_markdown_and_returns_the_links_and_plain_words() -> None:
    sent: list[dict[str, object]] = []
    markdown = (
        "Grid operators: [Fingrid](https://www.fingrid.fi/en/) and "
        '[Austrian Power Grid](https://www.apg.at/ "APG") ![logo](https://cdn.example/x.png) '
        "[Fingrid](https://www.fingrid.fi/en/)"
    )

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.read()))
        return httpx.Response(
            200, json={"results": [{"url": "https://list.example/p", "raw_content": markdown}]}
        )

    [page] = TavilySearch(SECRET, client=mock_client(handler)).extract(
        ["https://list.example/p"], links=True
    )
    assert sent[0]["format"] == "markdown"
    assert page.text == "Grid operators: Fingrid and Austrian Power Grid  Fingrid"
    assert [(link.text, link.url) for link in page.links] == [
        ("Fingrid", "https://www.fingrid.fi/en/"),
        ("Austrian Power Grid", "https://www.apg.at/"),
    ]


def test_extract_without_links_still_asks_for_plain_text() -> None:
    sent: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.read()))
        return httpx.Response(
            200, json={"results": [{"url": "https://a.example", "raw_content": "words"}]}
        )

    [page] = TavilySearch(SECRET, client=mock_client(handler)).extract(["https://a.example"])
    assert sent[0]["format"] == "text" and page.links == ()


def test_relative_links_are_resolved_against_the_page_and_non_pages_are_dropped() -> None:
    markdown = (
        "[Backend Engineer](../jobs/backend-engineer) [Office](/jobs/office) "
        "[Mail us](mailto:hr@northwind.io) [Top](#top) [Call](tel:+100) "
        "[Run](javascript:void(0)) [Pic](data:text/plain,x) "
        "[Docs](https://docs.northwind.io/a)"
    )
    text, links = _with_links(markdown, "https://northwind.io/company/careers")
    assert [(link.text, link.url) for link in links] == [
        ("Backend Engineer", "https://northwind.io/jobs/backend-engineer"),
        ("Office", "https://northwind.io/jobs/office"),
        ("Docs", "https://docs.northwind.io/a"),
    ]
    assert "](" not in text and "Backend Engineer" in text


def test_without_a_base_relative_links_are_left_out() -> None:
    _, links = _with_links("[Jobs](/jobs) [Docs](https://docs.northwind.io/a)")
    assert [link.url for link in links] == ["https://docs.northwind.io/a"]
