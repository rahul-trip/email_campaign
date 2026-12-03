"""Public job-board feeds of Ashby, Greenhouse and Lever: a company's open roles.

Docs: https://developers.ashbyhq.com/docs/public-job-posting-api,
https://developers.greenhouse.io/job-board.html and
https://github.com/lever/postings-api
All three are public and need no key. Only these fixed hosts are ever called (the board's name is
a checked path part, see ``domain.job_boards``) and a redirect is never followed, so a feed
cannot send the engine elsewhere. Only titles, places, teams, dates and links are mapped: the
posting text is never read. No charge.
"""

from __future__ import annotations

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
    }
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
        parts = urlsplit(board.api_url())
        if parts.hostname not in _HOSTS:  # cannot happen from BoardRef; checked where it is used
            raise ProviderError(self.name, "not a job board host", retryable=False)
        http = HttpClient(self.name, f"https://{parts.hostname}", client=self._client, attempts=2)
        payload = http.get_json(f"{parts.path}?{parts.query}" if parts.query else parts.path)
        if board.vendor == "ashby":
            return _ashby(payload)
        if board.vendor == "greenhouse":
            return _greenhouse(payload)
        return _lever(payload)


def _text(value: Any, limit: int) -> str:
    return " ".join(str(value or "").split())[:limit]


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
