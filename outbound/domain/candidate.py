"""Rules for what a job seeker gives to describe themselves (phase 6j). No I/O."""

from __future__ import annotations

import re
from collections.abc import Iterable
from urllib.parse import urlsplit

from outbound.domain.entities import CandidateSource
from outbound.domain.enums import CandidateSourceKind

# GitHub's own rule for a username: 1 to 39 letters, digits or single hyphens, none at either end.
_GITHUB_NAME = re.compile(r"^(?!-)(?!.*--)[A-Za-z0-9-]{1,39}(?<!-)$")
_LINKEDIN_PATH = re.compile(r"^/in/([^/?#\s]{2,100})/?$")
NEEDED = 2  # kinds a profile needs without a résumé: of website, LinkedIn and GitHub

# How many of each a person may keep. Other documents never count toward ``NEEDED``.
LIMITS: dict[CandidateSourceKind, int] = {
    CandidateSourceKind.RESUME: 1,
    CandidateSourceKind.WEBSITE: 5,
    CandidateSourceKind.LINKEDIN: 1,
    CandidateSourceKind.GITHUB: 5,
    CandidateSourceKind.DOCUMENT: 10,
}
_NAMES = {
    CandidateSourceKind.RESUME: "résumé",
    CandidateSourceKind.WEBSITE: "websites",
    CandidateSourceKind.LINKEDIN: "LinkedIn profile",
    CandidateSourceKind.GITHUB: "GitHub accounts",
    CandidateSourceKind.DOCUMENT: "other documents",
}


def kinds_counted(sources: Iterable[CandidateSource]) -> int:
    """How many of the four kinds (résumé, website, LinkedIn, GitHub) have a source that counts.
    Counted by kind: two GitHub accounts are one, and other documents are none. The one place
    this is worked out, for the setup list, the profile's confirmation and the draft."""
    return len({s.kind for s in sources if s.counted})


def enough_sources(sources: Iterable[CandidateSource]) -> bool:
    """Whether the sources are enough to draft and confirm a profile: a résumé alone, or at least
    ``NEEDED`` of the four kinds. The one place this is decided."""
    held = list(sources)
    return (
        any(s.kind is CandidateSourceKind.RESUME and s.counted for s in held)
        or kinds_counted(held) >= NEEDED
    )


def limit_sentence(kind: CandidateSourceKind) -> str:
    """The refusal when a person already holds as many of ``kind`` as they may."""
    more = LIMITS[kind]
    if more == 1:
        return f"You can have one {_NAMES[kind]}. Remove it first, or add it again to replace it."
    return f"You can add up to {more} {_NAMES[kind]}. Remove one first."


def sources_signature(sources: Iterable[CandidateSource]) -> str:
    """Which sources a draft was made from: sorted ``"<id>:<read_at>"`` joined by ``"|"``, with
    ``read_at`` as the API writes it (ISO 8601). The web app computes the same string."""
    ids = []
    for s in sources:
        stamp = s.read_at.isoformat().replace("+00:00", "Z") if s.read_at else ""
        ids.append(f"{s.id}:{stamp}")
    return "|".join(sorted(ids))


def link_key(url: str | None) -> str:
    """What makes two links the same source: case, a leading ``www.`` and a trailing slash do
    not tell them apart."""
    value = (url or "").strip().casefold().rstrip("/")
    value = value.partition("://")[2] or value
    return value.removeprefix("www.")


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


def linkedin_key(url: str) -> str:
    """What a LinkedIn suppression is keyed on: the canonical profile address, lower-cased, or
    the trimmed text when it is not a profile address."""
    return (linkedin_profile_url(url) or url.strip()).lower()


# A drafted line is cut at a clause or a sentence, never inside a word (``cut_clean``).
_CLAUSE_END = re.compile(r",(?=\s)")


def cut_clean(text: str, limit: int) -> str:
    """``text`` (spaces tidied) if it fits in ``limit`` characters, else its longest start that
    ends at a sentence end, a "; " or a ", " that fits, else at the last whole word. Never
    inside a word and never ending on a stray separator."""
    kept = text.strip()
    if len(kept) <= limit:  # as written, paragraphs and all
        return kept
    return split_line(kept, limit)[0] if kept else ""


def split_line(text: str, limit: int) -> list[str]:
    """A drafted line as one or more lines of at most ``limit`` characters, none cut inside a
    word. A line that is too long is cut at the last sentence end or "; " that fits (a fact of
    its own follows each, kept as the next line, so a fact is split rather than lost); with
    none, at the last ", " that fits, else the last whole word. What follows such a cut is the
    rest of the same clause and is dropped up to the next sentence end or ";", because half a
    clause says something else; the facts after that are kept."""
    one = " ".join(text.split())
    pieces: list[str] = []
    while one:
        if len(one) <= limit:
            pieces.append(one.strip(" ;,"))
            break
        end = _last_end(one, limit, _STRONG)
        if end is not None:
            pieces.append(one[:end].strip(" ;,"))
            one = one[end:].lstrip(" ;")
            continue
        end = _last_end(one, limit, _CLAUSE_END)
        if end is None:
            head = one[: limit + 1]
            end = head.rfind(" ")
            if end <= 0:  # one huge word: keep what fits, drop the rest
                pieces.append(one[:limit])
                break
        pieces.append(one[:end].strip(" ;,"))
        later = _STRONG.search(one, end)
        if later is None:
            break
        one = one[later.end() :].lstrip(" ;")
    return [p for p in pieces if p]


_STRONG = re.compile(r"[.!?](?=\s|$)|;(?=\s)")


def _last_end(text: str, limit: int, pattern: re.Pattern[str]) -> int | None:
    """The end (exclusive) of the last separator of ``pattern`` that fits within ``limit``; a
    sentence end keeps its mark, a ";" or "," does not."""
    best: int | None = None
    for found in pattern.finditer(text):
        end = found.end() if found.group() in (".", "!", "?") else found.start()
        if end <= limit and (best is None or end > best):
            best = end
    return best


# Hosts that are a platform, a course or certificate site, or a large vendor: never a person's own
# website, so a link to one in a résumé is not suggested as one (a subdomain of one is not either).
# Medium and Substack are left out on purpose: a blog there can be the person's own.
NOT_PERSONAL_SITES = frozenset({
    "github.com", "gitlab.com", "linkedin.com", "twitter.com", "x.com", "stackoverflow.com",
    "google.com", "apple.com", "youtube.com", "youtu.be", "microsoft.com", "amazon.com",
    "aws.amazon.com", "databricks.com", "oracle.com", "ibm.com", "salesforce.com",
    "coursera.org", "udemy.com", "edx.org", "udacity.com", "credly.com", "accredible.com",
    "datacamp.com", "pluralsight.com", "freecodecamp.org", "hackerrank.com", "leetcode.com",
    "kaggle.com", "medium.com",
})  # fmt: skip
# Certificate pages live on hosts such as credentials.<vendor>.com or certificates.<vendor>.org.
_CERTIFICATE_HOST = re.compile(r"^(credentials?|certificates?|certs?|badges?|verify)\.")
_HOSTISH = re.compile(r"\S*[a-z0-9-]\.[a-z]{2,}\S*", re.IGNORECASE)


def not_a_personal_site(host: str) -> bool:
    """Whether ``host`` is a platform, a course or certificate site, or a large vendor, and so
    never the person's own website."""
    host = host.lower().removeprefix("www.")
    if _CERTIFICATE_HOST.match(host):
        return True
    return any(host == p or host.endswith("." + p) for p in NOT_PERSONAL_SITES)


def github_account_link(url: str) -> str | None:
    """The username in a link to a GitHub *account* (github.com/{user}), or None. A link into a
    repository (github.com/{owner}/{repo}/...) names the owner, often an organisation the person
    only contributed to, so it never counts as their account."""
    parts = urlsplit(url)
    if (parts.hostname or "").lower().removeprefix("www.") != "github.com":
        return None
    segments = [p for p in parts.path.split("/") if p]
    return github_username(segments[0]) if len(segments) == 1 else None


def named_in_text(host: str, text: str) -> bool:
    """Whether the site's name (``daxa`` for daxa.ai) is a word of ``text`` outside its links:
    in a résumé, a company the person worked for, not a site of their own."""
    labels = host.lower().removeprefix("www.").split(".")
    name = labels[-2] if len(labels) >= 2 else ""
    if len(name) < 3 or not text:
        return False
    words = _HOSTISH.sub(" ", text)
    return re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", words, re.IGNORECASE) is not None
