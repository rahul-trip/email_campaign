"""Public job-board feeds of Ashby, Greenhouse, Lever, Workable and Keka: a company's open roles.

Docs: https://developers.ashbyhq.com/docs/public-job-posting-api,
https://developers.greenhouse.io/job-board.html,
https://github.com/lever/postings-api and Workable's help article "Using the Workable API to
create a careers page" (its public widget endpoint). Keka has no public docs: its careers widget
is read in three steps (see ``_keka``), so that feed can change without notice.
All are public and need no key. Only these fixed hosts are ever called (the board's name is
a checked path part, see ``domain.job_boards``) and a redirect is never followed, so a feed
cannot send the engine elsewhere. Only titles, places, teams, dates and links are mapped: the
posting text is never read. No charge.
"""

from __future__ import annotations

import html
import re
from datetime import UTC, datetime
from typing import Any, cast
from urllib.parse import urlsplit

import httpx

from outbound.domain.job_boards import BoardRef, valid_name
from outbound.providers.errors import ProviderError
from outbound.providers.http import HttpClient
from outbound.providers.ports import JobPosting

JOB_BOARDS = "job_boards"
MAX_POSTINGS = 1000
TIMEOUT_SECONDS = 15.0

_HOSTS = frozenset(
    {
        "api.ashbyhq.com",
        "boards-api.greenhouse.io",
        "boards-api.eu.greenhouse.io",
        "api.lever.co",
        "api.eu.lever.co",
        "apply.workable.com",
    }
)
MAX_PAGE_BYTES = 2_000_000  # a Keka page is never read past this
_PORTAL = re.compile(
    r"(?:(?:https?:)?//([A-Za-z0-9.-]+))?(/ats/documents/[A-Za-z0-9-]{1,80}/careerportal/"
    r"[A-Za-z0-9._-]{1,120}\.html)"
)
_KEKA_NAME = re.compile(r"^[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?$")
_SAFE_ID = re.compile(r"^[A-Za-z0-9-]{1,40}$")
_IDENTIFIER = (
    re.compile(r"/careers/api/embedjobs/js/([A-Za-z0-9-]{1,80})(?![A-Za-z0-9-])"),
    re.compile(r"identifier:\s*['\"]([A-Za-z0-9-]{1,80})['\"]"),
)


class _NoRedirects:
    """An HTTP client that treats any redirect as a failure instead of following or returning it."""

    def __init__(self, inner: httpx.Client) -> None:
        self._inner = inner

    def request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        response = self._inner.request(method, url, follow_redirects=False, **kwargs)
        if 300 <= response.status_code < 400:
            raise ProviderError(JOB_BOARDS, "the feed redirected elsewhere", retryable=False)
        return response


class JobBoards:
    name = JOB_BOARDS

    def __init__(self, *, client: httpx.Client | None = None) -> None:
        inner = client or httpx.Client(timeout=TIMEOUT_SECONDS)
        self._client = cast(httpx.Client, _NoRedirects(inner))

    def postings(self, board: BoardRef) -> list[JobPosting]:
        if not valid_name(board.name):
            raise ProviderError(self.name, "the board's name is not a plain name", retryable=False)
        if board.vendor == "keka":
            return self._keka(board)
        parts = urlsplit(board.api_url())
        if parts.hostname not in _HOSTS:  # cannot happen from BoardRef; checked where it is used
            raise ProviderError(self.name, "not a job board host", retryable=False)
        http = HttpClient(self.name, f"https://{parts.hostname}", client=self._client, attempts=2)
        payload = http.get_json(f"{parts.path}?{parts.query}" if parts.query else parts.path)
        if board.vendor == "ashby":
            return _ashby(payload)
        if board.vendor == "greenhouse":
            return _greenhouse(payload)
        if board.vendor == "workable":
            return _workable(payload)
        return _lever(payload)

    def _keka(self, board: BoardRef) -> list[JobPosting]:
        """Keka's careers widget, read the way a browser does, on the one host ``{name}.keka.com``
        (built from the checked name, never from a page): the careers page names the portal
        document, the document names the job list's identifier, and the list is JSON. A page
        that has changed shape is a failed board (not retried), which callers skip."""
        host = board.page_host
        if not _KEKA_NAME.match(board.name):
            raise ProviderError(self.name, "not a job board host", retryable=False)
        careers = self._page(host, "/careers/")
        portal = _portal_path(careers, host)
        if portal is None:
            raise ProviderError(self.name, "the careers page has no job list", retryable=False)
        identifier = _identifier(self._page(host, portal))
        if identifier is None:
            raise ProviderError(self.name, "the careers page has no job list", retryable=False)
        http = HttpClient(self.name, f"https://{host}", client=self._client, attempts=2)
        payload = http.get_json(f"/careers/api/embedjobs/default/active/{identifier}")
        if not isinstance(payload, list):
            raise ProviderError(self.name, "the job list had an unexpected shape", retryable=False)
        return _keka(host, payload)

    def _page(self, host: str, path: str) -> str:
        """One page of the board's own host, as text, at most ``MAX_PAGE_BYTES`` of it."""
        try:
            response = self._client.request("GET", f"https://{host}{path}")
        except httpx.TransportError as exc:
            raise ProviderError(self.name, f"GET {path}: {type(exc).__name__}") from None
        if response.status_code != 200:
            raise ProviderError(
                self.name,
                f"GET {path}: {response.status_code}",
                status_code=response.status_code,
                retryable=False,
            )
        return response.content[:MAX_PAGE_BYTES].decode("utf-8", errors="replace")


def _text(value: Any, limit: int) -> str:
    return " ".join(str(value or "").split())[:limit]


def _plain(value: Any, limit: int) -> str:
    """Like ``_text``, with HTML entities unescaped once (Keka and Workable send "&amp;")."""
    return _text(html.unescape(str(value or "")), limit)


def _items(payload: Any, key: str | None) -> list[dict[str, Any]]:
    found = payload.get(key) if key and isinstance(payload, dict) else payload
    if not isinstance(found, list):
        raise ProviderError(JOB_BOARDS, "the feed was not a list of jobs", retryable=False)
    return [i for i in found[:MAX_POSTINGS] if isinstance(i, dict)]


def _date(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).date().isoformat()
    except ValueError:
        return ""


def _remote_words(*texts: Any) -> str:
    kind = " ".join(str(t or "") for t in texts).lower()
    if "remote" in kind:
        return "yes"
    if "hybrid" in kind or "on-site" in kind or "onsite" in kind or "on site" in kind:
        return "no"
    return "unknown"


def _ashby(payload: Any) -> list[JobPosting]:
    found = []
    for job in _items(payload, "jobs"):
        if job.get("isListed") is False or not _text(job.get("title"), 200):
            continue
        remote = "yes" if job.get("isRemote") is True else _remote_words(job.get("workplaceType"))
        found.append(
            JobPosting(
                title=_text(job.get("title"), 200),
                place=_text(job.get("location"), 120),
                remote=remote,
                team=_text(job.get("team") or job.get("department"), 100),
                published=_date(job.get("publishedAt")),
                url=_text(job.get("jobUrl"), 500),
            )
        )
    return found


def _greenhouse(payload: Any) -> list[JobPosting]:
    found = []
    for job in _items(payload, "jobs"):
        if not _text(job.get("title"), 200):
            continue
        location = job.get("location")
        place = location.get("name") if isinstance(location, dict) else location
        found.append(
            JobPosting(
                title=_text(job.get("title"), 200),
                place=_text(place, 120),
                remote=_remote_words(place),
                published=_date(job.get("first_published")),
                url=_text(job.get("absolute_url"), 500),
            )
        )
    return found


def _lever(payload: Any) -> list[JobPosting]:
    found = []
    for job in _items(payload, None):
        if not _text(job.get("text"), 200):
            continue
        categories = job.get("categories")
        categories = categories if isinstance(categories, dict) else {}
        place = categories.get("location") or job.get("country")
        created = job.get("createdAt")
        published = (
            datetime.fromtimestamp(created / 1000, UTC).date().isoformat()
            if isinstance(created, (int, float)) and 0 < created < 4_102_444_800_000
            else ""
        )
        found.append(
            JobPosting(
                title=_text(job.get("text"), 200),
                place=_text(place, 120),
                remote=_remote_words(job.get("workplaceType"), place),
                team=_text(categories.get("team") or categories.get("department"), 100),
                published=published,
                url=_text(job.get("hostedUrl"), 500),
            )
        )
    return found


def _workable(payload: Any) -> list[JobPosting]:
    found = []
    for job in _items(payload, "jobs"):
        if not _plain(job.get("title"), 200):
            continue
        place = ", ".join(
            part for part in (_plain(job.get(k), 60) for k in ("city", "state", "country")) if part
        )
        found.append(
            JobPosting(
                title=_plain(job.get("title"), 200),
                place=_plain(place, 120),
                remote="yes" if job.get("telecommuting") is True else _remote_words(place),
                team=_plain(job.get("department"), 100),
                published=_date(job.get("published_on")),
                url=_text(job.get("url") or job.get("shortlink"), 500),
            )
        )
    return found


def _portal_path(page: str, host: str) -> str | None:
    """The career-portal document's path, only when it is on this host (or no host is given)."""
    for match in _PORTAL.finditer(page):
        if match.group(1) in (None, host):
            return match.group(2)
    return None


def _identifier(page: str) -> str | None:
    for pattern in _IDENTIFIER:
        if match := pattern.search(page):
            return match.group(1)
    return None


def _keka(host: str, payload: list[Any]) -> list[JobPosting]:
    found = []
    for job in [j for j in payload[:MAX_POSTINGS] if isinstance(j, dict)]:
        if not _plain(job.get("title"), 200):
            continue
        locations = job.get("jobLocations")
        places = []
        for loc in locations if isinstance(locations, list) else []:
            if isinstance(loc, dict):
                one = ", ".join(
                    p
                    for p in (_plain(loc.get("city"), 60), _plain(loc.get("countryName"), 60))
                    if p
                )
                if one:
                    places.append(one)
        place = _plain("; ".join(places[:2]), 120)
        job_id = _text(job.get("id"), 40)
        found.append(
            JobPosting(
                title=_plain(job.get("title"), 200),
                place=place,
                remote=_remote_words(place),
                team=_plain(job.get("departmentName"), 100),
                published=_date(job.get("publishedOn")),
                url=f"https://{host}/careers/jobdetails/{job_id}" if _SAFE_ID.match(job_id) else "",
            )
        )
    return found
