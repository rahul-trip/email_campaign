"""The Ashby, Greenhouse and Lever public feeds of a company's open roles (S5b): mapped from
shapes the vendors document, only fixed hosts called, redirects refused, bad feeds named.
Every company is invented. Free, so no charge is asked."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from outbound.domain.job_boards import BoardRef
from outbound.providers.adapters.jobboards import MAX_POSTINGS, JobBoards, anchors
from outbound.providers.errors import ProviderError
from outbound.providers.ports import JobPosting
from tests.providers.helpers import Handler, mock_client

ASHBY = {
    "apiVersion": "1",
    "jobs": [
        {
            "title": "Staff Backend Engineer",
            "location": "Berlin",
            "secondaryLocations": [{"location": "Remote - EU"}],
            "isRemote": True,
            "workplaceType": "Remote",
            "department": "Engineering",
            "team": "Platform",
            "publishedAt": "2026-11-30T09:15:00.000+00:00",
            "jobUrl": "https://jobs.ashbyhq.com/acme-grid/aaa",
            "isListed": True,
            "descriptionPlain": "NEVER KEPT",
        },
        {
            "title": "Hidden Role",
            "location": "Pune",
            "isListed": False,
            "jobUrl": "https://jobs.ashbyhq.com/acme-grid/bbb",
        },
        {
            "title": "Office Lead",
            "location": "Leeds",
            "isRemote": False,
            "workplaceType": "OnSite",
            "department": "Operations",
            "isListed": True,
            "jobUrl": "https://jobs.ashbyhq.com/acme-grid/ccc",
        },
        {"title": "", "isListed": True},
    ],
}
GREENHOUSE = {
    "jobs": [
        {
            "id": 1,
            "title": "Backend Engineer",
            "location": {"name": "Remote, Europe"},
            "absolute_url": "https://boards.greenhouse.io/acmegrid/jobs/1",
            "first_published": "2026-10-05T14:00:00-04:00",
            "updated_at": "2026-12-01T10:00:00-05:00",
            "content": "NEVER KEPT",
        },
        {
            "id": 2,
            "title": "Data Engineer",
            "location": {"name": "Hybrid - Madrid"},
            "absolute_url": "https://boards.greenhouse.io/acmegrid/jobs/2",
        },
    ],
    "meta": {"total": 2},
}
LEVER = [
    {
        "id": "aaa",
        "text": "Platform Engineer",
        "categories": {
            "location": "Amsterdam",
            "team": "Infrastructure",
            "department": "Engineering",
            "commitment": "Full-time",
        },
        "workplaceType": "remote",
        "hostedUrl": "https://jobs.lever.co/acmegrid/aaa",
        "createdAt": 1764547200000,
        "country": "NL",
        "descriptionPlain": "NEVER KEPT",
    },
    {
        "id": "bbb",
        "text": "Support Engineer",
        "categories": {"department": "Support"},
        "workplaceType": "on-site",
        "hostedUrl": "https://jobs.lever.co/acmegrid/bbb",
        "country": "GB",
    },
]


def feed(payload: object, status: int = 200) -> tuple[Handler, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(status, json=payload)

    return handler, seen


def adapter(handler: Handler) -> JobBoards:
    return JobBoards(client=mock_client(handler))


def test_ashby_is_mapped_unlisted_roles_and_texts_dropped() -> None:
    handler, seen = feed(ASHBY)
    found = adapter(handler).postings(BoardRef("ashby", "acme-grid"))
    assert [str(r.url) for r in seen] == ["https://api.ashbyhq.com/posting-api/job-board/acme-grid"]
    assert [p.title for p in found] == ["Staff Backend Engineer", "Office Lead"]
    first, second = found
    assert first == JobPosting(
        title="Staff Backend Engineer",
        place="Berlin",
        remote="yes",
        team="Platform",
        published="2026-11-30",
        url="https://jobs.ashbyhq.com/acme-grid/aaa",
    )
    assert (second.remote, second.team) == ("no", "Operations")
    assert "NEVER KEPT" not in repr(found)


def test_greenhouse_is_mapped_and_the_first_publication_is_the_date() -> None:
    handler, seen = feed(GREENHOUSE)
    found = adapter(handler).postings(BoardRef("greenhouse", "acmegrid"))
    assert str(seen[0].url) == "https://boards-api.greenhouse.io/v1/boards/acmegrid/jobs"
    assert [(p.title, p.place, p.remote, p.published) for p in found] == [
        ("Backend Engineer", "Remote, Europe", "yes", "2026-10-05"),
        ("Data Engineer", "Hybrid - Madrid", "no", ""),
    ]


def test_lever_is_mapped_with_its_millisecond_date() -> None:
    handler, seen = feed(LEVER)
    found = adapter(handler).postings(BoardRef("lever", "acmegrid"))
    assert str(seen[0].url) == "https://api.lever.co/v0/postings/acmegrid?mode=json"
    assert found[0] == JobPosting(
        title="Platform Engineer",
        place="Amsterdam",
        remote="yes",
        team="Infrastructure",
        published="2025-12-01",
        url="https://jobs.lever.co/acmegrid/aaa",
    )
    assert (found[1].place, found[1].remote, found[1].team) == ("GB", "no", "Support")


@pytest.mark.parametrize(
    ("board", "host"),
    [
        (BoardRef("greenhouse", "acmegrid", True), "boards-api.eu.greenhouse.io"),
        (BoardRef("lever", "acmegrid", True), "api.eu.lever.co"),
    ],
)
def test_the_eu_boards_are_asked_at_their_own_hosts(board: BoardRef, host: str) -> None:
    handler, seen = feed(LEVER if board.vendor == "lever" else GREENHOUSE)
    adapter(handler).postings(board)
    assert seen[0].url.host == host


def test_a_board_with_no_open_roles_is_an_empty_list_not_an_error() -> None:
    for board, payload in (
        (BoardRef("ashby", "acme"), {"jobs": []}),
        (BoardRef("greenhouse", "acme"), {"jobs": []}),
        (BoardRef("lever", "acme"), []),
    ):
        assert adapter(feed(payload)[0]).postings(board) == []


def test_a_redirect_is_refused_and_never_followed() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(302, headers={"location": "https://evil.example/feed"}, json=[])

    with pytest.raises(ProviderError, match="redirect"):
        adapter(handler).postings(BoardRef("lever", "acme"))
    assert [r.url.host for r in seen] == ["api.lever.co"]  # evil.example was never asked


@pytest.mark.parametrize("status", [404, 500, 503])
def test_a_failing_feed_is_a_provider_error(status: int) -> None:
    handler, _ = feed({"error": "no"}, status)
    with pytest.raises(ProviderError):
        JobBoards(client=mock_client(handler)).postings(BoardRef("ashby", "acme"))


@pytest.mark.parametrize("payload", ["text", 7, {"nothing": 1}, None])
def test_an_unreadable_answer_is_a_provider_error(payload: object) -> None:
    for board in (BoardRef("ashby", "a"), BoardRef("greenhouse", "a"), BoardRef("lever", "a")):
        with pytest.raises(ProviderError):
            adapter(feed(payload)[0]).postings(board)


def test_a_badly_named_board_is_refused_before_any_request() -> None:
    handler, seen = feed([])
    for name in ("../etc", "a/b", "", "a b", "x" * 81, ".."):
        with pytest.raises(ProviderError):
            adapter(handler).postings(BoardRef("lever", name))
    assert seen == []


def test_a_huge_feed_is_read_only_to_a_thousand_roles() -> None:
    jobs = [{"title": f"Engineer {i}", "isListed": True} for i in range(5000)]
    found = adapter(feed({"jobs": jobs})[0]).postings(BoardRef("ashby", "acme"))
    assert len(found) == MAX_POSTINGS == 1000


FIXTURES = Path(__file__).parent / "fixtures" / "job_boards"
KEKA_PORTAL_PATH = (
    "/ats/documents/11111111-2222-3333-4444-555555555555/careerportal/"
    "0123456789abcdef0123456789abcdef.html"
)
KEKA_FEED_PATH = "/careers/api/embedjobs/default/active/66666666-7777-8888-9999-000000000000"


def _fixture(name: str) -> str:
    return (FIXTURES / name).read_text()


def test_workable_is_mapped_from_the_widget_feed() -> None:
    handler, seen = feed(json.loads(_fixture("workable_widget.json")))
    found = adapter(handler).postings(BoardRef("workable", "acme-widgets"))
    assert [str(r.url) for r in seen] == [
        "https://apply.workable.com/api/v1/widget/accounts/acme-widgets"
    ]
    assert found == [
        JobPosting(
            title="Senior Backend Engineer",
            place="Bengaluru, Karnataka, India",
            remote="yes",
            team="Engineering",  # the job's department (checked against a live feed)
            published="2026-11-20",
            url="https://apply.workable.com/acme-widgets/j/A1B2C3D4E5/",
        ),
        JobPosting(
            title="Office Manager",
            place="Leeds, United Kingdom",
            remote="unknown",
            published="2026-10-02",
            url="https://apply.workable.com/j/F6G7H8I9J0",  # no url: the short link
        ),
        JobPosting(
            title="Support Engineer",
            place="Remote - Europe",
            remote="yes",  # not flagged, but the place says so
            url="https://apply.workable.com/acme-widgets/j/K1L2M3N4O5/",
        ),
    ]


def test_workable_reads_at_most_a_thousand_roles_and_an_unreadable_feed_is_an_error() -> None:
    jobs = [{"title": f"Engineer {i}"} for i in range(5000)]
    assert len(adapter(feed({"jobs": jobs})[0]).postings(BoardRef("workable", "a"))) == 1000
    for payload in ("text", 7, {"nothing": 1}, None):
        with pytest.raises(ProviderError):
            adapter(feed(payload)[0]).postings(BoardRef("workable", "a"))


def test_a_workable_429_is_retried_like_the_others() -> None:
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(429, headers={"retry-after": "0"}, text="Too many requests")
        return httpx.Response(200, json={"jobs": [{"title": "Engineer"}]})

    found = adapter(handler).postings(BoardRef("workable", "acme"))
    assert [p.title for p in found] == ["Engineer"] and len(calls) == 2


def keka_site(
    careers: str | None = None,
    portal: str | None = None,
    jobs: Any = None,
    *,
    redirect_at: str | None = None,
) -> tuple[Handler, list[httpx.Request]]:
    seen: list[httpx.Request] = []
    pages = {
        "/careers/": careers if careers is not None else _fixture("keka_careers.html"),
        KEKA_PORTAL_PATH: portal if portal is not None else _fixture("keka_portal.html"),
    }
    feed_body = jobs if jobs is not None else json.loads(_fixture("keka_jobs.json"))

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        path = request.url.path
        if path == redirect_at:
            return httpx.Response(302, headers={"location": "https://evil.example/x"})
        if path in pages:
            return httpx.Response(200, text=pages[path])
        if path == KEKA_FEED_PATH:
            return httpx.Response(200, json=feed_body)
        return httpx.Response(404, text="no")

    return handler, seen


def test_keka_is_read_in_three_requests_all_on_its_own_host() -> None:
    handler, seen = keka_site()
    found = adapter(handler).postings(BoardRef("keka", "acme"))
    assert [(r.method, str(r.url)) for r in seen] == [
        ("GET", "https://acme.keka.com/careers/"),
        ("GET", "https://acme.keka.com" + KEKA_PORTAL_PATH),
        ("GET", "https://acme.keka.com" + KEKA_FEED_PATH),
    ]
    assert found == [
        JobPosting(
            title="Senior Customer Success Manager",
            place="Pune, India; Manila, Philippines",  # the first two places
            remote="unknown",
            team="Customer Experience",
            published="2026-11-24",
            url="https://acme.keka.com/careers/jobdetails/100001",
        ),
        JobPosting(
            title="Backend Engineer (Remote)",
            place="Remote - India, India",
            remote="yes",
            team="Engineering",
            published="2026-12-01",
            url="https://acme.keka.com/careers/jobdetails/100002",
        ),
        JobPosting(
            title="Receptionist",
            remote="unknown",
            url="https://acme.keka.com/careers/jobdetails/100003",
        ),
    ]
    assert "NEVER KEPT" not in repr(found)


def test_a_keka_portal_link_to_another_host_is_not_followed() -> None:
    other = _fixture("keka_careers.html").replace('src="/ats', 'src="https://evil.example/ats')
    handler, seen = keka_site(careers=other)
    with pytest.raises(ProviderError, match="no job list") as raised:
        adapter(handler).postings(BoardRef("keka", "acme"))
    assert raised.value.retryable is False
    assert {r.url.host for r in seen} == {"acme.keka.com"} and len(seen) == 1


def test_keka_with_no_portal_link_or_no_identifier_is_a_failed_board_not_retried() -> None:
    for kwargs in (
        {"careers": "<html><body>Careers</body></html>"},
        {"portal": "<html><body>no list</body></html>"},
        {"portal": "<script>identifier: '../../etc'</script>"},
    ):
        handler, seen = keka_site(**kwargs)
        with pytest.raises(ProviderError, match="no job list") as raised:
            adapter(handler).postings(BoardRef("keka", "acme"))
        assert raised.value.retryable is False
        assert len(seen) <= 3


@pytest.mark.parametrize("jobs", [{"jobs": []}, "text", 7, None])
def test_keka_with_a_job_list_of_the_wrong_shape_is_a_failed_board_not_retried(
    jobs: Any,
) -> None:
    handler, seen = keka_site(jobs=jobs if jobs is not None else {"x": 1})
    with pytest.raises(ProviderError) as raised:
        adapter(handler).postings(BoardRef("keka", "acme"))
    assert raised.value.retryable is False and len(seen) == 3


def test_keka_with_bad_json_is_a_failed_board() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == KEKA_FEED_PATH:
            return httpx.Response(200, text="<html>not json</html>")
        return httpx.Response(
            200,
            text=_fixture("keka_careers.html")
            if request.url.path == "/careers/"
            else _fixture("keka_portal.html"),
        )

    with pytest.raises(ProviderError):
        adapter(handler).postings(BoardRef("keka", "acme"))


@pytest.mark.parametrize("step", ["/careers/", KEKA_PORTAL_PATH, KEKA_FEED_PATH])
def test_a_keka_redirect_at_any_step_is_refused_and_never_followed(step: str) -> None:
    handler, seen = keka_site(redirect_at=step)
    with pytest.raises(ProviderError, match="redirect") as raised:
        adapter(handler).postings(BoardRef("keka", "acme"))
    assert raised.value.retryable is False
    assert {r.url.host for r in seen} == {"acme.keka.com"}


def test_a_keka_careers_page_that_is_switched_off_is_a_failed_board() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, text="forbidden")

    with pytest.raises(ProviderError) as raised:
        adapter(handler).postings(BoardRef("keka", "acme"))
    assert raised.value.retryable is False and raised.value.status_code == 403


def test_a_keka_page_is_read_only_to_two_megabytes() -> None:
    padding = "x" * 2_100_000
    careers = padding + _fixture("keka_careers.html")  # the link is past the limit
    handler, _ = keka_site(careers=careers)
    with pytest.raises(ProviderError, match="no job list"):
        adapter(handler).postings(BoardRef("keka", "acme"))


def test_a_keka_board_with_a_badly_made_name_is_refused_before_any_request() -> None:
    handler, seen = keka_site()
    for name in ("a.b", "../x", "a_b", "", "-a", "a" * 64):
        with pytest.raises(ProviderError):
            adapter(handler).postings(BoardRef("keka", name))
    assert seen == []


def test_keka_and_workable_text_has_its_html_entities_unescaped_once() -> None:
    jobs = [
        {
            "id": 7,
            "title": "Director - Legal &amp; Compliance",
            "departmentName": "Risk &amp; Legal",
            "jobLocations": [{"city": "Land&#39;s End", "countryName": "UK"}],
        },
        {"id": 8, "title": "Fish &amp;amp; Chips"},  # unescaped once, not twice
    ]
    handler, _ = keka_site(jobs=jobs)
    keka = adapter(handler).postings(BoardRef("keka", "acme"))
    assert (keka[0].title, keka[0].team, keka[0].place) == (
        "Director - Legal & Compliance",
        "Risk & Legal",
        "Land's End, UK",
    )
    assert keka[1].title == "Fish &amp; Chips"
    wk = {"jobs": [{"title": "R&amp;D Lead", "city": "St. John&#39;s", "country": "CA"}]}
    (posting,) = adapter(feed(wk)[0]).postings(BoardRef("workable", "acme"))
    assert (posting.title, posting.place) == ("R&D Lead", "St. John's, CA")


# ------------------------------------------------------------------ a careers page's links

PAGE = (
    "<html><body>"
    '<a href="/jobs/backend-engineer"><div><span>Backend</span> <b>Engineer</b></div></a>'
    '<a href="../jobs/sales#apply">Sales</a>'
    '<a href="https://northwind.io/jobs/sales">Sales</a>'
    '<a href="http://northwind.io/plain">Plain</a>'
    '<a href="mailto:hr@northwind.io">Mail</a><a href="#top">Top</a>'
    '<a href="javascript:void(0)">Run</a><a>No address</a>'
    "</body></html>"
)


def test_anchors_keep_nested_words_resolve_relative_links_and_list_each_once() -> None:
    found = anchors(PAGE, "https://northwind.io/company/careers")
    assert [(link.text, link.url) for link in found] == [
        ("Backend Engineer", "https://northwind.io/jobs/backend-engineer"),
        ("Sales", "https://northwind.io/jobs/sales"),
    ]


def public(host: str, port: int) -> list[str]:
    return ["93.184.216.34"]


def reader(handler: Handler) -> JobBoards:
    return JobBoards(page_transport=httpx.MockTransport(handler), resolve=public)


def page_ok(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, text=PAGE)


def test_a_careers_page_is_read_at_the_pinned_address_and_its_links_returned() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return page_ok(request)

    links = reader(handler).careers_links("https://northwind.io/careers")
    assert [link.text for link in links] == ["Backend Engineer", "Sales"]
    assert seen[0].url.host == "93.184.216.34"
    assert seen[0].headers["host"] == "northwind.io"


def test_a_private_address_is_refused_and_no_request_is_made() -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        return page_ok(request)

    board = JobBoards(
        page_transport=httpx.MockTransport(handler), resolve=lambda host, port: ["10.0.0.5"]
    )
    with pytest.raises(ProviderError):
        board.careers_links("https://northwind.io/careers")
    assert calls == []


def test_a_plain_http_or_non_443_careers_address_is_refused() -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        return page_ok(request)

    board = reader(handler)
    for url in ("http://northwind.io/careers", "https://northwind.io:8443/careers"):
        with pytest.raises(ProviderError):
            board.careers_links(url)
    assert calls == []


def test_a_redirect_on_the_same_site_is_followed() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/careers":
            return httpx.Response(301, headers={"location": "https://www.northwind.io/jobs-hub"})
        return page_ok(request)

    assert reader(handler).careers_links("https://northwind.io/careers")


def test_a_redirect_to_another_site_is_refused() -> None:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.headers["host"])
        return httpx.Response(302, headers={"location": "https://elsewhere.io/x"})

    with pytest.raises(ProviderError):
        reader(handler).careers_links("https://northwind.io/careers")
    assert seen == ["northwind.io"]  # the other site is never asked


def test_three_redirects_are_too_many_and_two_are_fine() -> None:
    def chain(n: int) -> Handler:
        def handler(request: httpx.Request) -> httpx.Response:
            step = int(request.url.path.strip("/") or 0)
            if step < n:
                return httpx.Response(302, headers={"location": f"/{step + 1}"})
            return page_ok(request)

        return handler

    assert reader(chain(2)).careers_links("https://northwind.io/0")
    with pytest.raises(ProviderError):
        reader(chain(3)).careers_links("https://northwind.io/0")


def test_a_page_that_is_not_ok_is_a_provider_error() -> None:
    with pytest.raises(ProviderError) as caught:
        reader(lambda r: httpx.Response(404)).careers_links("https://northwind.io/careers")
    assert caught.value.status_code == 404


# --------------------------------------------------------------------------- Workday


def _wd_job(
    n: int, place: str = "Pune Office", posted: str = "Posted 17 Days Ago"
) -> dict[str, Any]:
    return {
        "title": f"Total Rewards Partner {n}",
        "externalPath": f"/job/Pune-Office/Total-Rewards-Partner-{n}_JR-{n}",
        "locationsText": place,
        "postedOn": posted,
        "bulletFields": [f"JR-{n}"],
    }


def _wd_handler(
    pages: dict[tuple[str, int], dict[str, Any]],
) -> tuple[Handler, list[dict[str, Any]]]:
    asked: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert request.url.host == "acme.wd1.myworkdayjobs.com"
        assert request.url.path == "/wday/cxs/acme/External/jobs"
        body = json.loads(request.content)
        asked.append(body)
        reply = pages.get((body["searchText"], body["offset"]), {"total": 0, "jobPostings": []})
        return httpx.Response(200, json=reply)

    return handler, asked


def test_workday_is_searched_by_each_term_and_mapped() -> None:
    jobs = [_wd_job(1), _wd_job(2, "2 Locations", "Posted Today"), _wd_job(3, "Remote - India")]
    pages = {
        ("total rewards", 0): {"total": 3, "jobPostings": jobs},
        ("compensation", 0): {
            "total": 2,
            "jobPostings": [jobs[0], _wd_job(4, posted="Posted 30+ Days Ago")],
        },
    }
    handler, asked = _wd_handler(pages)
    board = BoardRef("workday", "acme.wd1.External", terms=("total rewards", "compensation"))
    found = adapter(handler).postings(board)
    assert [(a["searchText"], a["offset"], a["limit"]) for a in asked] == [
        ("total rewards", 0, 20),
        ("compensation", 0, 20),
    ]
    assert [p.title for p in found] == [f"Total Rewards Partner {n}" for n in (1, 2, 3, 4)]
    assert found[0].url == (
        "https://acme.wd1.myworkdayjobs.com/External/job/Pune-Office/Total-Rewards-Partner-1_JR-1"
    )
    assert found[1].place == "2 Locations"
    assert found[2].remote == "yes"
    assert found[0].published != ""
    assert found[3].published == ""


def test_workday_without_terms_reads_at_most_three_pages_of_twenty() -> None:
    full = [_wd_job(i) for i in range(20)]
    pages = {("", off): {"total": 500, "jobPostings": full} for off in (0, 20, 40, 60)}
    handler, asked = _wd_handler(pages)
    adapter(handler).postings(BoardRef("workday", "acme.wd1.External"))
    assert [a["offset"] for a in asked] == [0, 20, 40]


def test_workday_stops_when_the_board_is_exhausted_and_caps_requests() -> None:
    handler, asked = _wd_handler({("a", 0): {"total": 5, "jobPostings": [_wd_job(1)]}})
    adapter(handler).postings(BoardRef("workday", "acme.wd1.External", terms=("a",)))
    assert len(asked) == 1
    full = [_wd_job(i) for i in range(20)]
    pages = {(w, o): {"total": 999, "jobPostings": full} for w in "abcd" for o in (0, 20, 40)}
    handler, asked = _wd_handler(pages)
    adapter(handler).postings(BoardRef("workday", "acme.wd1.External", terms=("a", "b", "c")))
    assert len(asked) == 6


def test_workday_a_later_failure_keeps_what_was_read_and_a_first_one_fails() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(200, json={"total": 1, "jobPostings": [_wd_job(1)]})
        return httpx.Response(404, json={})

    board = BoardRef("workday", "acme.wd1.External", terms=("a", "b"))
    assert len(adapter(handler).postings(board)) == 1
    with pytest.raises(ProviderError):
        adapter(lambda r: httpx.Response(404, json={})).postings(board)


def test_workday_odd_shapes_and_paths_are_refused() -> None:
    handler, _ = feed({"total": 1, "jobPostings": "nope"})
    with pytest.raises(ProviderError, match="unexpected shape"):
        adapter(handler).postings(BoardRef("workday", "acme.wd1.External"))
    bad = {"title": "X", "externalPath": "/elsewhere/../x", "locationsText": "Pune"}
    handler, _ = feed({"total": 1, "jobPostings": [bad, {"title": "", "externalPath": "/job/a"}]})
    assert adapter(handler).postings(BoardRef("workday", "acme.wd1.External")) == []
