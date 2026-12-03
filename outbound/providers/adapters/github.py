"""GitHub's public REST API: a person's profile and their recently pushed repositories.

Docs: https://docs.github.com/en/rest/users/users#get-a-user and
https://docs.github.com/en/rest/repos/repos#list-repositories-for-a-user
No key is needed for public data (60 requests an hour per address); an optional token
(``GITHUB_TOKEN``) raises that to 5,000. No charge either way. A username that does not exist
is ``None``, not an error; a refusal because the hourly limit is used up is an error that says so.
"""

from __future__ import annotations

from typing import Any

import httpx

from outbound.providers.errors import ProviderAuthError, ProviderError
from outbound.providers.http import HttpClient
from outbound.providers.ports import CodeProfile, CodeRepo

BASE_URL = "https://api.github.com"
GITHUB = "github"
MAX_REPOS = 30
PAGE = 100  # repositories asked for, so forks can be dropped and still leave thirty
TEXT_CHARS = 500


class GitHub:
    name = GITHUB

    def __init__(self, token: str = "", *, client: httpx.Client | None = None) -> None:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "outbound-profile-reader",
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"
        self._http = HttpClient(self.name, BASE_URL, headers=headers, client=client)

    def profile(self, username: str) -> CodeProfile | None:
        try:
            user = self._http.get_object(f"/users/{username}")
            listing = self._http.get_json(
                f"/users/{username}/repos",
                {"type": "owner", "sort": "pushed", "direction": "desc", "per_page": PAGE},
            )
        except ProviderAuthError as error:
            if error.status_code == 401:  # GitHub refused our token: staff must replace it
                raise ProviderAuthError(
                    self.name, "GitHub refused the token", status_code=401
                ) from None
            # 403: GitHub answers it when the hourly limit is used up (429 is a RateLimited)
            raise ProviderError(
                self.name,
                "the hourly limit for GitHub lookups is used up",
                status_code=error.status_code,
                retryable=False,
            ) from None
        except ProviderError as error:
            if error.status_code == 404:
                return None
            raise
        repos = [
            _repo(item)
            for item in (listing if isinstance(listing, list) else [])
            if isinstance(item, dict) and item.get("name") and not item.get("fork")
        ]
        return CodeProfile(
            username=str(user.get("login") or username),
            created_at=user.get("created_at") or None,
            public_repos=int(user.get("public_repos") or 0),
            bio=_text(user.get("bio")),
            blog=_text(user.get("blog"), 200),
            repos=tuple(repos[:MAX_REPOS]),
        )


def _text(value: Any, limit: int = TEXT_CHARS) -> str:
    return str(value or "").strip()[:limit]


def _repo(item: dict[str, Any]) -> CodeRepo:
    return CodeRepo(
        name=_text(item.get("name"), 100),
        description=_text(item.get("description")),
        language=_text(item.get("language"), 50),
        stars=int(item.get("stargazers_count") or 0),
        pushed_at=item.get("pushed_at") or None,
        url=_text(item.get("html_url"), 300),
    )
