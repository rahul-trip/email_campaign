"""GitHub's public profile for a job seeker (phase 6j): mapped, forks dropped, failures named,
the token sent only when there is one. Free, so no charge is asked."""

from __future__ import annotations

import json

import httpx
import pytest

from outbound.providers.adapters.github import MAX_REPOS, GitHub
from outbound.providers.errors import ProviderAuthError, ProviderError
from outbound.providers.ports import CodeProfile
from tests.providers.helpers import FIXTURES, Handler, fixture, mock_client, respond

USER = "/users/octocat"
REPOS = "/users/octocat/repos"


def answering(
    user: httpx.Response | None = None, repos: httpx.Response | None = None
) -> tuple[Handler, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path == USER:
            return user if user is not None else respond("github/user.json")
        return repos if repos is not None else respond("github/repos.json")

    return handler, seen


def adapter(handler: Handler, token: str = "") -> GitHub:
    return GitHub(token, client=mock_client(handler))


# ----------------------------------------------------------------------- mapping


def test_the_user_and_their_repositories_are_mapped() -> None:
    handler, _ = answering()
    profile = adapter(handler).profile("octocat")
    assert isinstance(profile, CodeProfile)
    assert profile.username == "octocat"
    assert profile.public_repos == 42
    assert profile.created_at is not None and profile.created_at.year == 2011
    assert profile.bio == "Builds small tools for grid operators."
    assert profile.blog == "https://example.dev"
    first = profile.repos[0]
    assert (first.name, first.language, first.stars) == ("repo-00", "Go", 0)
    assert first.url == "https://github.com/octocat/repo-00"
    assert first.pushed_at is not None


def test_forks_are_dropped_and_at_most_thirty_repositories_are_kept_in_github_order() -> None:
    handler, _ = answering()
    profile = adapter(handler).profile("octocat")
    assert profile is not None
    assert MAX_REPOS == 30
    assert len(profile.repos) == 30
    names = [r.name for r in profile.repos]
    assert "repo-03" not in names and "repo-09" not in names and "repo-34" not in names
    assert names[:4] == ["repo-00", "repo-01", "repo-02", "repo-04"]  # GitHub's order kept
    assert names == sorted(names, key=lambda n: int(n.split("-")[1]))


def test_the_repositories_are_asked_most_recently_pushed_first() -> None:
    handler, seen = answering()
    adapter(handler).profile("octocat")
    listing = next(r for r in seen if r.url.path == REPOS)
    assert listing.url.params["sort"] == "pushed"
    assert listing.url.params["direction"] == "desc"
    assert listing.url.params["type"] == "owner"


# ----------------------------------------------------------------------- failures


def test_an_unknown_user_gives_none() -> None:
    handler, _ = answering(user=httpx.Response(404, json={"message": "Not Found"}))
    assert adapter(handler).profile("octocat") is None


def test_a_refusal_because_the_hourly_limit_is_used_up_says_so() -> None:
    handler, _ = answering(user=httpx.Response(403, json={"message": "rate limit"}))
    with pytest.raises(ProviderError) as info:
        adapter(handler).profile("octocat")
    assert not isinstance(info.value, ProviderAuthError)
    assert "hourly limit" in str(info.value)
    assert info.value.retryable is False


def test_a_server_error_raises_a_provider_error() -> None:
    handler, _ = answering(user=httpx.Response(500))
    with pytest.raises(ProviderError) as info:
        adapter(handler).profile("octocat")
    assert info.value.status_code == 500


# ----------------------------------------------------------------------- credentials


def test_no_authorization_header_is_sent_without_a_token() -> None:
    handler, seen = answering()
    adapter(handler, token="").profile("octocat")
    assert seen and all("authorization" not in r.headers for r in seen)


def test_the_token_is_sent_as_a_bearer_header_when_there_is_one() -> None:
    handler, seen = answering()
    adapter(handler, token="ghp_test_token").profile("octocat")
    assert seen and all(r.headers["authorization"] == "Bearer ghp_test_token" for r in seen)


def test_the_fixtures_are_the_documented_shapes() -> None:
    assert fixture("github/user.json")["login"] == "octocat"
    listing = json.loads((FIXTURES / "github" / "repos.json").read_text())
    assert len(listing) == 35 and sum(1 for r in listing if r["fork"]) == 5
