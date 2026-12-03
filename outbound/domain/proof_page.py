"""A job seeker's proof-of-work page: why this engineer fits this company (phase 6j, step S4).

The page has four parts. Two are written by a model and checked here: ``noticed`` (one
observation about what the company builds) and ``done`` (one to three things the person has done
that bear on it). Two are built by code and never by a model: ``facts`` (what the profile and
GitHub state: the account's year, the repository count, overlap hours, notice period, years) and
``links`` (the person's own saved sources and repository addresses). A ``done`` item's link is
chosen by code from the sources the model was given, by number; no address a model wrote ever
reaches the page. Text is plain, size-limited, and never says a thing is "verified": nothing here
has been checked by anyone but the person.

No I/O: the stage, the review service and the public page all read these types.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlparse

from outbound.domain.entities import CandidateSource
from outbound.domain.enums import CandidateSourceKind

MAX_NOTICED = 400
MAX_TITLE = 80
MAX_TEXT = 300
MAX_DONE = 3
MAX_REPOS_OFFERED = 10
MAX_URL = 300
FACT_KEYS = ("years", "github_since", "github_repos", "overlap_hours", "notice_period")

_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
_SPACE = re.compile(r"\s+")
_TAG = re.compile(r"<[^>]*>")
_ADDRESS = re.compile(
    r"https?://|www\.|\b[a-z0-9-]+\.(?:com|io|co|net|org|ai|dev|app|uk|de)/", re.I
)
# Only a claim about the person or the page: "verified" ("verified by"). Words such as "verify",
# "verification" and "verifier" describe work, and an engineer may say they built one.
_VERIFIED = re.compile(r"\bverified\b", re.I)


class ProofPageError(ValueError):
    """The text is not acceptable on a proof page; the message says what to change."""


def one_line(value: object, limit: int) -> str:
    """Plain text on one line: no control characters, runs of space collapsed, cut at ``limit``."""
    return _SPACE.sub(" ", _CONTROL.sub("", str(value or ""))).strip()[:limit].strip()


def plain(value: object, limit: int, what: str, *, required: bool = True) -> str:
    """``value`` as one plain line, or ``ProofPageError``: too long, empty, markup, an address
    (links are chosen by code), or a claim of verification."""
    text = _SPACE.sub(" ", _CONTROL.sub("", str(value or ""))).strip()
    if not text:
        if required:
            raise ProofPageError(f"{what} is empty.")
        return ""
    if len(text) > limit:
        raise ProofPageError(f"{what} is {len(text)} characters; it must be {limit} or fewer.")
    if _TAG.search(text):
        raise ProofPageError(f"{what} must be plain text, with no markup.")
    if _ADDRESS.search(text):
        raise ProofPageError(f"{what} must not contain a link: the page adds links itself.")
    if _VERIFIED.search(text):
        raise ProofPageError(f"{what} must not say anything is verified.")
    return text


def safe_url(value: object) -> str | None:
    """An http(s) address with a host, on one line, or None."""
    url = str(value or "").strip()
    if not url or len(url) > MAX_URL or _SPACE.search(url) or _CONTROL.search(url):
        return None
    parts = urlparse(url)
    if parts.scheme not in ("http", "https") or not parts.netloc or "@" in parts.netloc:
        return None
    return url


@dataclass(frozen=True)
class Link:
    label: str
    url: str


@dataclass(frozen=True)
class Option:
    """One thing the writer may cite: a source of the person's or one of their repositories. The
    writer sees ``n``, the label and the detail; code keeps the address."""

    n: int
    label: str
    url: str
    detail: str = ""
    repo: bool = False


@dataclass(frozen=True)
class Done:
    title: str
    text: str
    source: Link | None = None  # chosen by code from the options, never written by a model


@dataclass(frozen=True)
class Fact:
    key: str
    text: str


@dataclass(frozen=True)
class ProofPageContent:
    person: str  # the person's name, from their profile
    headline: str  # "Backend engineer, 9 years", from their profile
    company: str
    noticed: str
    done: tuple[Done, ...]
    facts: tuple[Fact, ...] = ()
    links: tuple[Link, ...] = ()
    facts_hidden: tuple[str, ...] = field(default=())

    @property
    def shown_facts(self) -> tuple[Fact, ...]:
        return tuple(f for f in self.facts if f.key not in self.facts_hidden)

    def to_json(self) -> dict[str, Any]:
        def link(item: Link | None) -> dict[str, str] | None:
            return {"label": item.label, "url": item.url} if item else None

        return {
            "person": self.person,
            "headline": self.headline,
            "company": self.company,
            "noticed": self.noticed,
            "done": [
                {"title": d.title, "text": d.text, "source": link(d.source)} for d in self.done
            ],
            "facts": [{"key": f.key, "text": f.text} for f in self.facts],
            "links": [link(x) for x in self.links],
            "facts_hidden": list(self.facts_hidden),
        }

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> ProofPageContent:
        """Read stored content again. Stored content was validated when written; this reads it
        defensively all the same, because the public page prints whatever it finds."""

        def link(item: Any) -> Link | None:
            if isinstance(item, Mapping) and (url := safe_url(item.get("url"))):
                return Link(one_line(item.get("label"), 60) or url, url)
            return None

        return cls(
            person=one_line(data.get("person"), 120),
            headline=one_line(data.get("headline"), 160),
            company=one_line(data.get("company"), 160),
            noticed=one_line(data.get("noticed"), MAX_NOTICED),
            done=tuple(
                Done(
                    one_line(d.get("title"), MAX_TITLE),
                    one_line(d.get("text"), MAX_TEXT),
                    link(d.get("source")),
                )
                for d in data.get("done") or []
                if isinstance(d, Mapping)
            )[:MAX_DONE],
            facts=tuple(
                Fact(str(f.get("key")), one_line(f.get("text"), 120))
                for f in data.get("facts") or []
                if isinstance(f, Mapping) and f.get("key") in FACT_KEYS and f.get("text")
            ),
            links=tuple(x for x in map(link, data.get("links") or []) if x),
            facts_hidden=tuple(str(k) for k in data.get("facts_hidden") or [] if k in FACT_KEYS),
        )


# ------------------------------------------------------------------ what code builds


def options_from(sources: Sequence[CandidateSource]) -> tuple[Option, ...]:
    """The things a ``done`` item may cite, numbered from 1: the person's own saved links, then
    their most recent repositories (GitHub's facts). An uploaded résumé has no address."""
    found: list[Option] = []
    labels = {
        CandidateSourceKind.WEBSITE: "Website",
        CandidateSourceKind.LINKEDIN: "LinkedIn",
        CandidateSourceKind.GITHUB: "GitHub",
    }
    for source in sources:
        url = safe_url(source.url)
        if source.kind in labels and url and not source.error:
            detail = (
                one_line(source.facts.get("bio"), 200)
                if source.kind is CandidateSourceKind.GITHUB
                else ""
            )
            found.append(Option(len(found) + 1, labels[source.kind], url, detail))
    for source in sources:
        if source.kind is not CandidateSourceKind.GITHUB or source.error:
            continue
        for repo in (source.facts.get("repos") or [])[:MAX_REPOS_OFFERED]:
            if not isinstance(repo, Mapping):
                continue
            url, name = safe_url(repo.get("url")), one_line(repo.get("name"), 100)
            if url and name:
                said = " · ".join(
                    x
                    for x in (
                        one_line(repo.get("description"), 200),
                        one_line(repo.get("language"), 40),
                        f"{int(repo['stars'])} stars" if int(repo.get("stars") or 0) else "",
                    )
                    if x
                )
                found.append(Option(len(found) + 1, name, url, said, repo=True))
    return tuple(found)


def _github(sources: Sequence[CandidateSource]) -> Mapping[str, Any]:
    for source in sources:
        if source.kind is CandidateSourceKind.GITHUB and not source.error and source.facts:
            return source.facts
    return {}


def build_facts(profile: Mapping[str, Any], sources: Sequence[CandidateSource]) -> tuple[Fact, ...]:
    """Only what is known, and only as the profile or GitHub states it."""
    facts: list[Fact] = []
    years = profile.get("years")
    if isinstance(years, int | float | str) and str(years).strip() != "":
        label = one_line(years, 20)
        if label:
            one = label == "1" or label == "1.0"
            facts.append(
                Fact(
                    "years",
                    f"{label} year of experience" if one else f"{label} years of experience",
                )
            )
    github = _github(sources)
    since = str(github.get("created_at") or "")[:4]
    if since.isdigit() and 1990 <= int(since) <= datetime.now(UTC).year:
        facts.append(Fact("github_since", f"GitHub account since {since}"))
    repos = github.get("public_repos")
    if isinstance(repos, int) and repos > 0:
        facts.append(
            Fact("github_repos", f"{repos} public {'repository' if repos == 1 else 'repositories'}")
        )
    for key, label in (("overlap_hours", "Overlap hours"), ("notice_period", "Notice period")):
        said = one_line(profile.get(key), 80)
        if said and not _ADDRESS.search(said) and not _TAG.search(said):
            facts.append(Fact(key, f"{label}: {said}"))
    return tuple(facts)


def headline_of(profile: Mapping[str, Any]) -> str:
    title = one_line(profile.get("signature_title"), 100)
    years = one_line(profile.get("years"), 10)
    return ", ".join(
        x
        for x in (
            title,
            (f"{years} year" if years in ("1", "1.0") else f"{years} years") if years else "",
        )
        if x
    )


def can_write_page(options: Sequence[Option], profile: Mapping[str, Any]) -> bool:
    """A page needs something to show: a repository or a confirmed achievement. With neither, an
    honest note beats a weak page."""
    achievements = [a for a in profile.get("case_studies") or [] if str(a).strip()]
    return bool(achievements or any(o.repo for o in options))


def link_of(options: Sequence[Option], n: object) -> Link | None:
    """The option a model named by number; None when it named none. Raises when the number is
    not one it was given (a rewrite is asked for)."""
    if n is None or n == "":
        return None
    try:
        number = int(n)  # type: ignore[call-overload]
    except (TypeError, ValueError):
        raise ProofPageError(f"source {n!r} is not a number from the list.") from None
    chosen = next((o for o in options if o.n == number), None)
    if chosen is None:
        raise ProofPageError(f"source {number} is not in the list of sources.")
    return Link(chosen.label, chosen.url)


def build_content(
    *,
    person: str,
    headline: str,
    company: str,
    noticed: str,
    items: Sequence[tuple[str, str, object]],
    options: Sequence[Option],
    facts: Sequence[Fact],
) -> ProofPageContent:
    """Validated content from what a model wrote (title, text, source number) and what code
    built. Raises ``ProofPageError`` naming the first problem."""
    said = plain(noticed, MAX_NOTICED, "What they noticed")
    if not 1 <= len(items) <= MAX_DONE:
        raise ProofPageError(f"Give one to {MAX_DONE} things done, not {len(items)}.")
    done = tuple(
        Done(
            plain(title, MAX_TITLE, f"Title {n}"),
            plain(text, MAX_TEXT, f"Text {n}"),
            link_of(options, source),
        )
        for n, (title, text, source) in enumerate(items, start=1)
    )
    chosen = {d.source.url for d in done if d.source}
    links = tuple(Link(o.label, o.url) for o in options if not o.repo or o.url in chosen)
    return ProofPageContent(
        person=one_line(person, 120),
        headline=one_line(headline, 160),
        company=one_line(company, 160),
        noticed=said,
        done=done,
        facts=tuple(facts),
        links=links,
    )


def edited(
    current: ProofPageContent,
    *,
    noticed: str,
    done: Sequence[tuple[int, str, str]],
    facts_hidden: Sequence[str],
) -> ProofPageContent:
    """The person's edit: new words for ``noticed`` and for the ``done`` items they keep (by
    their number in the current page; leaving one out removes it). Links and facts stay as code
    built them; the person may only choose which facts to leave out."""
    if not 1 <= len(done) <= MAX_DONE:
        raise ProofPageError(f"Keep one to {MAX_DONE} things done.")
    if len({i for i, _, _ in done}) != len(done):
        raise ProofPageError("The same item is listed twice.")
    kept: list[Done] = []
    for index, title, text in done:
        if not 0 <= index < len(current.done):
            raise ProofPageError(f"There is no item {index}.")
        kept.append(
            Done(
                plain(title, MAX_TITLE, f"Title {len(kept) + 1}"),
                plain(text, MAX_TEXT, f"Text {len(kept) + 1}"),
                current.done[index].source,
            )
        )
    unknown = sorted(set(facts_hidden) - {f.key for f in current.facts})
    if unknown:
        raise ProofPageError(f"Unknown fact(s): {', '.join(unknown)}.")
    return ProofPageContent(
        person=current.person,
        headline=current.headline,
        company=current.company,
        noticed=plain(noticed, MAX_NOTICED, "What you noticed"),
        done=tuple(kept),
        facts=current.facts,
        links=current.links,
        facts_hidden=tuple(sorted(set(facts_hidden))),
    )


# ------------------------------------------------------------------ the address and its line


def proof_address(base_url: str, slug: str, token: str) -> str | None:
    """``{base}/p/{slug}/{token}``, only when the public base address is https: a secret address
    must not travel in the clear. None otherwise (the note then has no page)."""
    base = (base_url or "").strip().rstrip("/")
    if not base.startswith("https://") or not slug or not token:
        return None
    return f"{base}/p/{slug}/{token}"


def put_link_line(main: str, url: str) -> str:
    """``main`` (greeting, paragraphs, sign-off) with the address on its own line before the
    sign-off, which is the last paragraph. A text with one paragraph gets it at the end."""
    if url in main:
        return main
    paragraphs = main.rstrip().split("\n\n")
    if len(paragraphs) < 2:
        return f"{main.rstrip()}\n\n{url}"
    return "\n\n".join([*paragraphs[:-1], url, paragraphs[-1]])


def drop_link_line(body: str, url: str) -> str:
    """``body`` without the line that is the address (and the blank line it leaves)."""
    lines = [line for line in body.split("\n") if line.strip() != url]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines))
