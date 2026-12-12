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
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlparse

from outbound.domain.entities import CandidateSource
from outbound.domain.enums import CandidateSourceKind
from outbound.domain.proof_grounding import real_host
from outbound.domain.sender_claims import claim_issues, remove_claims

MAX_NOTICED = 240
LEGACY_NOTICED = 400  # pages written before the limits came down are still read and kept
LEGACY_TEXT = 300
MAX_TITLE = 80
MAX_TEXT = 200
MAX_DONE = 3  # what the model writes
MAX_DONE_EDIT = 4  # what a person may keep
MAX_MATCH = 90
MAX_METRIC_VALUE = 6
MAX_METRIC_LABEL = 110
MAX_FIGURES = 2
MAX_FIGURE_VALUE = 6
MAX_FIGURE_LABEL = 48
MAX_PROBLEM, MAX_DID, MAX_TRADEOFF = 160, 280, 200
MAX_TECH = 6
MAX_TECH_NAME = 24
MAX_RECORD = 4
MAX_RECORD_UNIT = 24
MAX_RECORD_LABEL = 24
MAX_RECORD_VALUE = 6
MAX_LOOKING_FOR = 100
MAX_ROLE = 100
MAX_OPEN_ROLES = 2  # what code puts on the page, and what a person may keep
MAX_OPEN_ROLES_EDIT = 2
MAX_OPEN_ROLE_TITLE = 60
MAX_ASK = 120
MAX_LINKS_EDIT = 12
MAX_LINK_DETAIL = 90
MAX_NOTICED_SOURCES = 2
ASK_DEFAULT = "A reply to my email reaches me."
PARTS = (
    "noticed",
    "figures",
    "done",
    "shared_tech",
    "record",
    "looking_for",
    "open_roles",
    "ask",
    "links",
    "facts_hidden",
)
LIMITS: dict[str, Any] = {
    "role": MAX_ROLE,
    "looking_for": MAX_LOOKING_FOR,
    "noticed": MAX_NOTICED,
    "noticed_sources": MAX_NOTICED_SOURCES,
    "figures": {"max": MAX_FIGURES, "value": MAX_FIGURE_VALUE, "label": MAX_FIGURE_LABEL},
    "done": {
        "max": MAX_DONE_EDIT,
        "model_max": MAX_DONE,
        "title": MAX_TITLE,
        "text": MAX_TEXT,
        "match": MAX_MATCH,
        "metric": {"value": MAX_METRIC_VALUE, "label": MAX_METRIC_LABEL},
        "how": {"problem": MAX_PROBLEM, "did": MAX_DID, "tradeoff": MAX_TRADEOFF},
    },
    "shared_tech": {"max": MAX_TECH, "name": MAX_TECH_NAME},
    "record": {
        "unit": MAX_RECORD_UNIT,
        "items": MAX_RECORD,
        "label": MAX_RECORD_LABEL,
        "value": MAX_RECORD_VALUE,
    },
    "open_roles": {"max": MAX_OPEN_ROLES_EDIT, "title": MAX_OPEN_ROLE_TITLE},
    "ask": MAX_ASK,
    "links": {"max": MAX_LINKS_EDIT, "detail": MAX_LINK_DETAIL},
}
SOURCE_KINDS = ("code", "write_up", "none")
MAX_REPOS_OFFERED = 10
MAX_URL = 300
MAX_SOURCE_TEXT = 20_000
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
# Markdown: a link, bold, code, a heading, a quote or a list marker at the start. Pages are plain.
_MARKDOWN = re.compile(r"\[[^\]]*\]\([^)]*\)|\*\*|`|^\s*(?:#{1,6}\s|>\s|[-*+]\s)")


class ProofPageError(ValueError):
    """The text is not acceptable on a proof page; the message says what to change, and
    ``field`` names where it is (``noticed``, ``done[0].title``...) so an editor can point at it."""

    def __init__(self, message: str, field: str = "") -> None:
        super().__init__(message)
        self.field = field


def one_line(value: object, limit: int) -> str:
    """Plain text on one line: no control characters, runs of space collapsed, cut at ``limit``."""
    return _SPACE.sub(" ", _CONTROL.sub("", str(value or ""))).strip()[:limit].strip()


def plain(value: object, limit: int, what: str, *, required: bool = True, field: str = "") -> str:
    """``value`` as one plain line, or ``ProofPageError`` (naming ``field``): too long, empty,
    markup, an address (links are chosen by code), or a claim of verification."""
    text = _SPACE.sub(" ", _CONTROL.sub("", str(value or ""))).strip()
    if not text:
        if required:
            raise ProofPageError(f"{what} is empty.", field)
        return ""
    if len(text) > limit:
        raise ProofPageError(
            f"{what} is {len(text)} characters; it must be {limit} or fewer.", field
        )
    if _TAG.search(text):
        raise ProofPageError(f"{what} must be plain text, with no markup.", field)
    if _MARKDOWN.search(text):
        raise ProofPageError(f"{what} must be plain text, with no markdown.", field)
    if _ADDRESS.search(text):
        raise ProofPageError(f"{what} must not contain a link: the page adds links itself.", field)
    if _VERIFIED.search(text):
        raise ProofPageError(f"{what} must not say anything is verified.", field)
    return text


# A sentence after the first that only says why the item matters: the reader can tell.
_WHY = re.compile(
    r"^(?:that(?:'s| is| was)|this (?:is|was|matters)|which (?:is|means|matters)|it (?:matches|"
    r"mirrors|maps to)|matches|mirrors|that matters|so that|that way)\b",
    re.IGNORECASE,
)


def without_why(text: str) -> str:
    """``text`` without the sentences, after the first, that explain why it matters ("That is
    the layer where...", "Matches an API that..."). The first sentence always stays."""
    sentences = re.split(r"(?<=[.!?])\s+", _SPACE.sub(" ", text).strip())
    kept = [x for n, x in enumerate(sentences) if n == 0 or not _WHY.match(x)]
    return " ".join(kept)


def safe_url(value: object) -> str | None:
    """An http(s) address with a host, on one line, or None."""
    url = str(value or "").strip()
    if not url or len(url) > MAX_URL or _SPACE.search(url) or _CONTROL.search(url):
        return None
    parts = urlparse(url)
    if parts.scheme not in ("http", "https") or not parts.netloc or "@" in parts.netloc:
        return None
    return url


_CODE_HOSTS = ("github.com", "gitlab.com", "bitbucket.org", "codeberg.org")


def kind_of(link: Link | None) -> str:
    """``code`` for a repository host, ``write_up`` for any other address, ``none`` for no link."""
    if link is None:
        return "none"
    return "code" if real_host(link.url) in _CODE_HOSTS else "write_up"


@dataclass(frozen=True)
class Link:
    label: str
    url: str
    detail: str = ""  # one line about what is there, built by code or typed by the person


@dataclass(frozen=True)
class Option:
    """One thing the writer may cite: a source of the person's or one of their repositories. The
    writer sees ``n``, the label and the detail; code keeps the address. Only a repository, or a
    website with text to read, may be cited by an item: the general GitHub and LinkedIn profile
    links are no evidence for one thing done, so they are links on the page and nothing more."""

    n: int
    label: str
    url: str
    detail: str = ""
    repo: bool = False
    cite: bool = True  # an item may name it; the general profile links are only links
    text: str = ""  # everything read from it, for the checks (never sent whole to a model)


@dataclass(frozen=True)
class Figure:
    value: str
    label: str


@dataclass(frozen=True)
class How:
    problem: str = ""
    did: str = ""
    tradeoff: str = ""

    def __bool__(self) -> bool:
        return bool(self.problem or self.did or self.tradeoff)


@dataclass(frozen=True)
class Done:
    title: str
    text: str
    source: Link | None = None  # chosen by code from the options, never written by a model
    match: str = ""  # what the company builds that this work relates to
    metric: Figure | None = None  # a value with the exact scope its source gives it
    how: How | None = None
    source_kind: str = "none"  # code (a repository), write_up (a website) or none


@dataclass(frozen=True)
class NoticedSource:
    url: str
    host: str
    date: str = ""

    @property
    def text(self) -> str:
        return f"{self.host} · {self.date}" if self.date else self.host


@dataclass(frozen=True)
class RecordItem:
    label: str
    value: str


@dataclass(frozen=True)
class Record:
    """Counts per project exactly as ONE source states them, never added up."""

    unit: str
    items: tuple[RecordItem, ...]
    source: Link | None = None


@dataclass(frozen=True)
class OpenRole:
    title: str
    url: str


@dataclass(frozen=True)
class Fact:
    key: str
    text: str


def _link_json(item: Link | None) -> dict[str, str] | None:
    if item is None:
        return None
    out = {"label": item.label, "url": item.url}
    if item.detail:
        out["detail"] = item.detail
    return out


def _link_from(item: Any) -> Link | None:
    if isinstance(item, Mapping) and (url := safe_url(item.get("url"))):
        return Link(
            one_line(item.get("label"), 60) or url,
            url,
            one_line(item.get("detail"), MAX_LINK_DETAIL),
        )
    return None


def _figure_from(item: Any, label_max: int, value_max: int = MAX_FIGURE_VALUE) -> Figure | None:
    if isinstance(item, Mapping):
        value, label = (
            one_line(item.get("value"), value_max),
            one_line(item.get("label"), label_max),
        )
        if value and label:
            return Figure(value, label)
    return None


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
    figures: tuple[Figure, ...] = ()
    noticed_sources: tuple[NoticedSource, ...] = ()
    shared_tech: tuple[str, ...] = ()
    record: Record | None = None
    looking_for: str = ""
    open_roles: tuple[OpenRole, ...] = ()
    ask: str = ""
    edited: tuple[str, ...] = ()  # the top-level parts the person changed (``PARTS``)

    @property
    def shown_facts(self) -> tuple[Fact, ...]:
        return tuple(f for f in self.facts if f.key not in self.facts_hidden)

    def to_json(self) -> dict[str, Any]:
        def done(d: Done) -> dict[str, Any]:
            return {
                "title": d.title,
                "text": d.text,
                "source": _link_json(d.source),
                "match": d.match,
                "metric": {"value": d.metric.value, "label": d.metric.label} if d.metric else None,
                "how": (
                    {"problem": d.how.problem, "did": d.how.did, "tradeoff": d.how.tradeoff}
                    if d.how
                    else None
                ),
                "source_kind": d.source_kind,
            }

        return {
            "person": self.person,
            "headline": self.headline,
            "company": self.company,
            "noticed": self.noticed,
            "done": [done(d) for d in self.done],
            "facts": [{"key": f.key, "text": f.text} for f in self.facts],
            "links": [_link_json(x) for x in self.links],
            "facts_hidden": list(self.facts_hidden),
            "figures": [{"value": f.value, "label": f.label} for f in self.figures],
            "noticed_sources": [
                {"text": n.text, "url": n.url, "host": n.host, "date": n.date or None}
                for n in self.noticed_sources
            ],
            "shared_tech": list(self.shared_tech),
            "record": (
                {
                    "unit": self.record.unit,
                    "items": [{"label": i.label, "value": i.value} for i in self.record.items],
                    "source": _link_json(self.record.source),
                }
                if self.record
                else None
            ),
            "looking_for": self.looking_for,
            "open_roles": [{"title": r.title, "url": r.url} for r in self.open_roles],
            "ask": self.ask,
            "edited": list(self.edited),
        }

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> ProofPageContent:
        """Read stored content again. Stored content was validated when written; this reads it
        defensively all the same, because the public page prints whatever it finds. A page
        stored before the richer parts existed has none of them and reads as it always did."""

        def done(d: Mapping[str, Any]) -> Done:
            source = _link_from(d.get("source"))
            kind = d.get("source_kind")
            if kind not in SOURCE_KINDS:  # an old page: say what the link points at
                kind = kind_of(source)
            raw_how = d.get("how")
            how: Mapping[str, Any] = raw_how if isinstance(raw_how, Mapping) else {}
            how_in = How(
                one_line(how.get("problem"), MAX_PROBLEM),
                one_line(how.get("did"), MAX_DID),
                one_line(how.get("tradeoff"), MAX_TRADEOFF),
            )
            return Done(
                one_line(d.get("title"), MAX_TITLE),
                one_line(d.get("text"), LEGACY_TEXT),
                source,
                one_line(d.get("match"), MAX_MATCH),
                _figure_from(d.get("metric"), MAX_METRIC_LABEL, MAX_METRIC_VALUE),
                how_in if how_in else None,
                str(kind),
            )

        record_in = data.get("record")
        record: Record | None = None
        if isinstance(record_in, Mapping):
            items = tuple(
                RecordItem(
                    one_line(i.get("label"), MAX_RECORD_LABEL),
                    one_line(i.get("value"), MAX_RECORD_VALUE),
                )
                for i in record_in.get("items") or []
                if isinstance(i, Mapping) and i.get("label") and i.get("value")
            )[:MAX_RECORD]
            unit = one_line(record_in.get("unit"), MAX_RECORD_UNIT)
            if items and unit:
                record = Record(unit, items, _link_from(record_in.get("source")))
        noticed_sources: list[NoticedSource] = []
        for n in data.get("noticed_sources") or []:
            if isinstance(n, Mapping) and (url := safe_url(n.get("url"))):
                noticed_sources.append(
                    NoticedSource(
                        url,
                        one_line(n.get("host"), 100) or real_host(url),
                        one_line(n.get("date"), 20),
                    )
                )
        ask = one_line(data.get("ask"), MAX_ASK)
        return cls(
            person=one_line(data.get("person"), 120),
            headline=one_line(data.get("headline"), 160),
            company=one_line(data.get("company"), 160),
            noticed=one_line(data.get("noticed"), LEGACY_NOTICED),
            done=tuple(done(d) for d in data.get("done") or [] if isinstance(d, Mapping))[
                :MAX_DONE_EDIT
            ],
            facts=tuple(
                Fact(str(f.get("key")), one_line(f.get("text"), 120))
                for f in data.get("facts") or []
                if isinstance(f, Mapping) and f.get("key") in FACT_KEYS and f.get("text")
            ),
            links=tuple(x for x in map(_link_from, data.get("links") or []) if x)[:MAX_LINKS_EDIT],
            facts_hidden=tuple(str(k) for k in data.get("facts_hidden") or [] if k in FACT_KEYS),
            figures=tuple(
                x
                for x in (_figure_from(f, MAX_FIGURE_LABEL) for f in data.get("figures") or [])
                if x
            )[:MAX_FIGURES],
            noticed_sources=tuple(noticed_sources)[:MAX_NOTICED_SOURCES],
            shared_tech=tuple(
                one_line(t, MAX_TECH_NAME) for t in data.get("shared_tech") or [] if str(t).strip()
            )[:MAX_TECH],
            record=record,
            looking_for=one_line(data.get("looking_for"), MAX_LOOKING_FOR),
            open_roles=tuple(
                OpenRole(one_line(r.get("title"), MAX_OPEN_ROLE_TITLE), url)
                for r in data.get("open_roles") or []
                if isinstance(r, Mapping) and r.get("title") and (url := safe_url(r.get("url")))
            )[:MAX_OPEN_ROLES_EDIT],
            ask=ask,
            edited=tuple(str(p) for p in data.get("edited") or [] if p in PARTS),
        )


# ------------------------------------------------------------------ what code builds


def options_from(sources: Sequence[CandidateSource]) -> tuple[Option, ...]:
    """The things a ``done`` item may cite, numbered from 1: the person's own saved links, then
    their most recent repositories (GitHub's facts). An uploaded résumé or document has no
    address. With several accounts or sites each link is named by its account or host."""
    found: list[Option] = []
    labels = {
        CandidateSourceKind.WEBSITE: "Website",
        CandidateSourceKind.LINKEDIN: "LinkedIn",
        CandidateSourceKind.GITHUB: "GitHub",
    }
    several = {
        kind: sum(1 for s in sources if s.kind is kind and safe_url(s.url) and not s.error) > 1
        for kind in labels
    }
    for source in sources:
        url = safe_url(source.url)
        if source.kind in labels and url and not source.error:
            website = source.kind is CandidateSourceKind.WEBSITE
            detail = (
                one_line(source.facts.get("bio"), 200)
                if source.kind is CandidateSourceKind.GITHUB
                else one_line(source.text, 600)
                if website
                else ""
            )
            label = labels[source.kind]
            if several[source.kind]:
                label = f"{label} ({url.split('//', 1)[-1].removeprefix('www.')[:60]})"
            full = (
                one_line(source.text, MAX_SOURCE_TEXT)
                if website
                else one_line(source.facts.get("bio"), 200)
                if source.kind is CandidateSourceKind.GITHUB
                else ""
            )
            found.append(
                Option(len(found) + 1, label, url, detail, cite=website and bool(detail), text=full)
            )
    repos_left = MAX_REPOS_OFFERED
    for source in sources:
        if source.kind is not CandidateSourceKind.GITHUB or source.error:
            continue
        for repo in (source.facts.get("repos") or [])[:MAX_REPOS_OFFERED]:
            if not isinstance(repo, Mapping) or repos_left <= 0:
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
                found.append(Option(len(found) + 1, name, url, said, repo=True, text=said))
                repos_left -= 1
    return tuple(found)


def _github(sources: Sequence[CandidateSource]) -> list[Mapping[str, Any]]:
    """The facts of every GitHub account that was read, oldest saved first."""
    return [
        s.facts for s in sources if s.kind is CandidateSourceKind.GITHUB and not s.error and s.facts
    ]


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
    accounts = _github(sources)
    # The oldest account sets "since". Counts are never added unless the code adds them here,
    # and then they say so: "across 2 accounts".
    years_since = [
        int(y)
        for g in accounts
        if (y := str(g.get("created_at") or "")[:4]).isdigit()
        and 1990 <= int(y) <= datetime.now(UTC).year
    ]
    if years_since:
        facts.append(Fact("github_since", f"GitHub account since {min(years_since)}"))
    counts = [
        g["public_repos"]
        for g in accounts
        if isinstance(g.get("public_repos"), int) and g["public_repos"] > 0
    ]
    if counts:
        repos = sum(counts)
        noun = "repository" if repos == 1 else "repositories"
        across = f" across {len(counts)} accounts" if len(counts) > 1 else ""
        facts.append(Fact("github_repos", f"{repos} public {noun}{across}"))
    for key, label in (("overlap_hours", "Overlap hours"), ("notice_period", "Notice period")):
        said = one_line(profile.get(key), 80)
        if said and not _ADDRESS.search(said) and not _TAG.search(said):
            facts.append(Fact(key, f"{label}: {said}"))
    return tuple(facts)


def headline_of(profile: Mapping[str, Any]) -> str:
    title = one_line(profile.get("signature_title"), 100)
    years = one_line(profile.get("years"), 10)
    experience = (
        f"{years} year of experience"
        if years in ("1", "1.0")
        else f"{years} years of experience"
        if years
        else ""
    )
    return ", ".join(x for x in (title, experience) if x)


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
        raise ProofPageError(f"source {n!r} is not a number from the list.", "source") from None
    chosen = next((o for o in options if o.n == number), None)
    if chosen is None:
        raise ProofPageError(f"source {number} is not in the list of sources.", "source")
    if not chosen.cite:  # a general profile link: no evidence for one item, so no source
        return None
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
    sender: Mapping[str, Any] | None = None,
) -> ProofPageContent:
    """Validated content from what a model wrote (title, text, source number) and what code
    built. With ``sender`` (the person's profile) a statement about them that it does not give,
    such as where they are, is refused too. Raises ``ProofPageError`` naming the first
    problem."""
    said = plain(noticed, MAX_NOTICED, "What they noticed", field="noticed")
    if not 1 <= len(items) <= MAX_DONE:
        raise ProofPageError(f"Give one to {MAX_DONE} things done, not {len(items)}.", "done")
    done = tuple(
        Done(
            plain(title, MAX_TITLE, f"Title {n}", field=f"done[{n - 1}].title"),
            plain(without_why(text), MAX_TEXT, f"Text {n}", field=f"done[{n - 1}].text"),
            (link := link_of(options, source)),
            source_kind=kind_of(link),
        )
        for n, (title, text, source) in enumerate(items, start=1)
    )
    if sender is not None:
        for where, text in (
            ("noticed", said),
            *((f"done[{n}].title", d.title) for n, d in enumerate(done)),
            *((f"done[{n}].text", d.text) for n, d in enumerate(done)),
        ):
            if found := claim_issues(text, sender):
                raise ProofPageError(f"{where}: {found[0]}", where)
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


def cleaned_of_claims[S](
    noticed: str, items: Sequence[tuple[str, str, S]], sender: Mapping[str, Any]
) -> tuple[str, list[tuple[str, str, S]]]:
    """The writer's page with each sentence that states something about the person the profile
    does not give cut out, where that leaves the text whole; a text that cannot be cleaned is
    left as it is (the checks then refuse it)."""

    def clean(text: str) -> str:
        return remove_claims(text, sender) or text

    return clean(noticed), [(clean(t), clean(x), source) for t, x, source in items]


def without_sources(content: ProofPageContent, items: Sequence[int] = ()) -> ProofPageContent:
    """``content`` with the source of the given items (all, with none given) taken off. The
    page's own list of links is unchanged."""
    return replace(
        content,
        done=tuple(
            replace(d, source=None) if not items or n in items else d
            for n, d in enumerate(content.done)
        ),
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
        raise ProofPageError(f"Keep one to {MAX_DONE} things done.", "done")
    if len({i for i, _, _ in done}) != len(done):
        raise ProofPageError("The same item is listed twice.", "done")
    kept: list[Done] = []
    for index, title, text in done:
        place = len(kept)
        if not 0 <= index < len(current.done):
            raise ProofPageError(f"There is no item {index}.", f"done[{place}].index")
        kept.append(
            Done(
                plain(title, MAX_TITLE, f"Title {place + 1}", field=f"done[{place}].title"),
                plain(text, MAX_TEXT, f"Text {place + 1}", field=f"done[{place}].text"),
                current.done[index].source,
            )
        )
    unknown = sorted(set(facts_hidden) - {f.key for f in current.facts})
    if unknown:
        raise ProofPageError(f"Unknown fact(s): {', '.join(unknown)}.", "facts_hidden")
    kept_done = tuple(
        replace(current.done[i], title=k.title, text=k.text)
        for (i, _, _), k in zip(done, kept, strict=True)
    )
    limit = LEGACY_NOTICED if noticed.strip() == current.noticed else MAX_NOTICED
    return replace(
        current,
        noticed=plain(noticed, limit, "What you noticed", field="noticed"),
        done=kept_done,
        facts_hidden=tuple(sorted(set(facts_hidden))),
        edited=tuple(sorted(set(current.edited) | {"noticed", "done"})),
    )


# ------------------------------------------------------------------ the address and its line


def proof_address(base_url: str, slug: str, token: str) -> str | None:
    """``{base}/p/{slug}/{token}``, only when the public base address is https: a secret address
    must not travel in the clear. None otherwise (the note then has no page)."""
    base = (base_url or "").strip().rstrip("/")
    if not base.startswith("https://") or not slug or not token:
        return None
    return f"{base}/p/{slug}/{token}"


DEAD_LINK_RULE = "proof_link_down"
DEAD_LINK_MESSAGE = (
    "This note links a proof page that is taken down, so the link would not open. "
    "Take the address out of the note."
)


def dead_proof_link(state: str, token: str, body: str) -> bool:
    """True when the note carries a proof page's address (its secret last part) and that page
    is taken down for good: the address answers 404, so a sent note would carry a dead link.
    A page still in draft is not dead: approving the note publishes it (the review service)."""
    return state == "withdrawn" and bool(token) and token in body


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
