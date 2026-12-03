"""Rules for what a job seeker gives to describe themselves (phase 6j). No I/O."""

from __future__ import annotations

import re
from urllib.parse import urlsplit

# GitHub's own rule for a username: 1 to 39 letters, digits or single hyphens, none at either end.
_GITHUB_NAME = re.compile(r"^(?!-)(?!.*--)[A-Za-z0-9-]{1,39}(?<!-)$")
_LINKEDIN_PATH = re.compile(r"^/in/([^/?#\s]{2,100})/?$")
NEEDED = 2  # sources a profile needs: of résumé, website, LinkedIn and GitHub


def github_username(text: str) -> str | None:
    """A GitHub username from ``name``, ``@name`` or a github.com profile address, or None."""
    value = text.strip()
    if not value:
        return None
    if "/" in value or "." in value:
        parts = urlsplit(value if "//" in value else f"https://{value}")
        host = (parts.hostname or "").lower()
        if host not in ("github.com", "www.github.com"):
            return None
        segments = [p for p in parts.path.split("/") if p]
        if len(segments) != 1:
            return None
        value = segments[0]
    value = value.removeprefix("@")
    return value if _GITHUB_NAME.match(value) else None


def linkedin_profile_url(text: str) -> str | None:
    """The canonical address of a LinkedIn profile (linkedin.com/in/...), or None. The address
    is only checked, never fetched."""
    value = text.strip()
    if not value or " " in value:
        return None
    parts = urlsplit(value if "//" in value else f"https://{value}")
    host = (parts.hostname or "").lower()
    if parts.scheme not in ("http", "https") or not (
        host == "linkedin.com" or host.endswith(".linkedin.com")
    ):
        return None
    match = _LINKEDIN_PATH.match(parts.path)
    return f"https://www.linkedin.com/in/{match.group(1)}" if match else None
