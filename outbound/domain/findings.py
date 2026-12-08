"""What we found in a job seeker's sources, each fact with where it came from (no I/O).

A model reads the sources once and names, for each profile fact, every value it saw with the
number of the source and a quote. Nothing here trusts that: a quote counts only if it really
occurs in that source's own text (case and spacing aside), so provenance is never invented. A
fact with no verified source is *missing*; two sources that give different values for one fact
are a *choice* the person makes. GitHub's account age, repository count and languages come
straight from the stored account facts and never need the model.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit

from outbound.domain.enums import Track
from outbound.domain.resume_glance import glance, years_evidence

QUOTE_CHARS = 160
MAX_OPTIONS = 3  # a scalar fact offers at most this many choices
LIST_LIMITS = {"technologies": 8, "roles_sought": 10, "case_studies": 6}
# key, label, section. "you" is who the person is; "work" is what they do and want.
FIELDS: tuple[tuple[str, str, str], ...] = (
    ("signature_name", "Name", "you"),
    ("signature_title", "Headline", "you"),
    ("location", "Where you live", "you"),
    ("years", "Years of experience", "you"),
    ("contact_info", "Links", "you"),
    ("technologies", "Skills and tools", "work"),
    ("roles_sought", "Roles you want", "work"),
    ("case_studies", "Achievements", "work"),
    ("geographic_focus", "Where you want to work", "work"),
    ("notice_period", "Notice period", "work"),
    ("overlap_hours", "Overlap hours", "work"),
)
SCALARS = ("signature_name", "signature_title", "location", "years", "geographic_focus",
           "notice_period", "overlap_hours")  # fmt: skip
LISTS = tuple(LIST_LIMITS)
# Facts for the job search, kept as ``search:<key>`` (and written only when a source gives one), so
# What we found and the profile fill never see them: ``domain.suggestions`` reads them.
SEARCH_LIMITS = {"company_sizes": 3, "kind": 3, "avoid": 5}
ASKED = (*SCALARS, *LISTS, *SEARCH_LIMITS)  # what the model is asked to give candidates for


@dataclass(frozen=True)
class Origin:
    """One source as the model saw it: its number in the prompt (from 1), its text and, for a
    GitHub account, its facts."""

    number: int
    kind: str  # resume | github | website | linkedin | document
    label: str  # the GitHub login, the site host or the file name
    text: str
    url: str | None = None
    facts: Mapping[str, Any] = field(default_factory=dict)


def norm(text: object) -> str:
    return " ".join(str(text).casefold().split())


def cut(quote: str) -> str:
    return " ".join(quote.split())[:QUOTE_CHARS].strip()


def quote_in(quote: str, text: str) -> bool:
    """The quote really occurs in the text."""
    q = norm(cut(quote))
    return len(q) >= 3 and q in norm(text)


def label_of(kind: str, url: str | None, filename: str | None, facts: Mapping[str, Any]) -> str:
    if kind == "github":
        login = str(facts.get("username") or "")
        if login:
            return login
        return (url or "").rstrip("/").rsplit("/", 1)[-1] or "GitHub"
    if kind == "website" and url:
        host = urlsplit(url if "//" in url else f"https://{url}").hostname or url
        return host.removeprefix("www.")
    if filename:
        return filename
    return {"resume": "Résumé", "linkedin": "LinkedIn", "document": "Document"}.get(kind, kind)


def _ref(origin: Origin, quote: str) -> dict[str, str]:
    return {"kind": origin.kind, "label": origin.label, "quote": cut(quote)}


def _merge(into: list[dict[str, str]], refs: Sequence[dict[str, str]]) -> None:
    for ref in refs:
        if not any(r["kind"] == ref["kind"] and r["label"] == ref["label"] for r in into):
            into.append(ref)


def _years(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        years = int(float(str(value).strip()))
    except ValueError:
        return None
    return years if 0 <= years <= 60 else None


_ABBREVIATIONS = {"sr": "senior", "jr": "junior"}
_COMPANY_TAIL = re.compile(r"\s+(?:[-\u2013\u2014|@]|at)\s+.*$", re.IGNORECASE)


def title_key(title: object) -> str:
    """A job title as compared: case, "Sr." and "Senior", punctuation and a trailing company
    ("- Acme", "at Acme") do not make two titles different."""
    text = _COMPANY_TAIL.sub("", " ".join(str(title).split()))
    words = re.sub(r"[^\w+#]+", " ", text.casefold()).split()
    return " ".join(_ABBREVIATIONS.get(w, w) for w in words)


def _key(field_key: str, value: object) -> str:
    return title_key(value) if field_key == "signature_title" else norm(value)


def _current_years(text: str, year: int) -> tuple[int, str] | None:
    found = years_evidence(text, year)
    return found if found and quote_in(found[1], text) else None


Accept = Callable[[str, Any, Origin], bool]


def _verified(
    key: str, raw: Any, origins: Sequence[Origin], accept: Accept | None
) -> list[tuple[Any, Origin, dict[str, str]]]:
    """The model's candidates for one fact that survive: a known source, a real quote."""
    out: list[tuple[Any, Origin, dict[str, str]]] = []
    for cand in raw if isinstance(raw, list) else []:
        if not isinstance(cand, dict):
            continue
        value = cand.get("value")
        value = _years(value) if key == "years" else " ".join(str(value or "").split())
        if value in (None, ""):
            continue
        try:
            number = int(str(cand.get("source")))
        except (TypeError, ValueError):
            continue
        origin = next((o for o in origins if o.number == number), None)
        if origin is None or not quote_in(str(cand.get("quote") or ""), origin.text):
            continue  # no invented provenance
        if accept is not None and not accept(key, value, origin):
            continue
        out.append((value, origin, _ref(origin, str(cand["quote"]))))
    return out


def _noun(n: int) -> str:
    return "repository" if n == 1 else "repositories"


def _github(origin: Origin) -> tuple[str, list[str]]:
    facts = origin.facts
    repos = int(facts.get("public_repos") or 0)
    parts = [f"{repos} public {_noun(repos)}"]
    since = str(facts.get("created_at") or "")[:4]
    if since:
        parts.insert(0, f"on GitHub since {since}")
    counts: dict[str, int] = {}
    for repo in facts.get("repos") or []:
        language = str(repo.get("language") or "").strip()
        if language:
            counts[language] = counts.get(language, 0) + 1
    languages = sorted(counts, key=lambda k: (-counts[k], k))
    if languages:
        parts.append("mostly " + ", ".join(languages[:3]))
    lines = [f"{counts[k]} {_noun(counts[k])} in {k}" for k in languages]
    return ", ".join(parts), lines


def build_findings(
    candidates: Mapping[str, Any] | None,
    origins: Sequence[Origin],
    *,
    accept: Accept | None = None,
    prefer: Mapping[str, Any] | None = None,
    year: int | None = None,
    track: Track = Track.ENGINEERING,
) -> dict[str, Any]:
    """``{"sources": [{kind, label, facts}], "fields": {key: {status, value?, options?,
    sources?}}}`` for every key in ``FIELDS`` (and one ``github:<login>`` per account).
    ``prefer``: the drafted value of a fact; where sources disagree it is the first option (the
    pick when the person makes none), then the person's current title (the résumé's first role),
    then others; a scalar offers at most ``MAX_OPTIONS``, past roles and near-duplicates ("Sr."
    and "Senior", a trailing company) dropped. A years fact the model missed is read from the
    résumé by code, quoting its own words."""
    year = year or datetime.now(UTC).year
    asked = candidates or {}
    fields: dict[str, dict[str, Any]] = {}
    resumes = [o for o in origins if o.kind == "resume"]
    for key in SCALARS:
        groups: dict[str, dict[str, Any]] = {}
        for value, _origin, ref in _verified(key, asked.get(key), origins, accept):
            group = groups.setdefault(_key(key, value), {"value": value, "sources": []})
            _merge(group["sources"], [ref])
        if not groups and key == "years":
            for o in resumes:
                found = _current_years(o.text, year)
                if found:
                    groups[norm(found[0])] = {"value": found[0], "sources": [_ref(o, found[1])]}
                    break
        if not groups:
            fields[key] = {"status": "missing"}
        elif len(groups) == 1:
            [one] = groups.values()
            fields[key] = {
                "status": "agrees" if len(one["sources"]) > 1 else "single",
                "value": one["value"],
                "sources": one["sources"],
            }
        else:
            first = _key(key, (prefer or {}).get(key) or "")
            now = ""
            if key == "signature_title":  # the latest role, not every past one
                now = next((title_key(glance(o.text, year, track=track).role) for o in resumes), "")
            ordered = sorted(
                groups,
                key=lambda k: (k != first, bool(now) and k != now, -len(groups[k]["sources"])),
            )
            fields[key] = {
                "status": "choose",
                "options": [groups[k] for k in ordered[:MAX_OPTIONS]],
            }
    github_lines: dict[str, list[str]] = {}
    for origin in origins:
        if origin.kind == "github":
            summary, github_lines[origin.label] = _github(origin)
            fields[f"github:{origin.label}"] = {
                "status": "single",
                "value": summary,
                "sources": [_ref(origin, summary)],
            }
    for key in (*LISTS, *SEARCH_LIMITS):
        items: dict[str, dict[str, Any]] = {}
        for value, _origin, ref in _verified(key, asked.get(key), origins, accept):
            item = items.setdefault(norm(value), {"value": value, "sources": []})
            _merge(item["sources"], [ref])
        if key == "technologies":
            for origin in origins:
                for line in github_lines.get(origin.label, []) if origin.kind == "github" else []:
                    language = line.rsplit(" in ", 1)[-1]
                    item = items.setdefault(norm(language), {"value": language, "sources": []})
                    _merge(item["sources"], [_ref(origin, line)])
        searching = key in SEARCH_LIMITS
        kept = list(items.values())[: (SEARCH_LIMITS if searching else LIST_LIMITS)[key]]
        if not kept:
            if not searching:
                fields[key] = {"status": "missing"}
            continue
        key = f"search:{key}" if searching else key
        sources: list[dict[str, str]] = []
        for item in kept:
            _merge(sources, item["sources"])
        fields[key] = {
            "status": "agrees" if len(sources) > 1 else "single",
            "value": [i["value"] for i in kept],
            "sources": sources,
            "items": kept,  # each value with its own sources, for ``domain.suggestions``
        }
    links = [
        (o, o.url or "")
        for o in origins
        if o.kind in ("github", "website", "linkedin") and (o.url or o.kind == "github")
    ]
    if links:
        refs = [
            _ref(o, f"https://github.com/{o.label}" if o.kind == "github" else url)
            for o, url in links
        ]
        fields["contact_info"] = {
            "status": "agrees" if len(refs) > 1 else "single",
            "value": ", ".join(r["quote"] for r in refs)[:500],
            "sources": refs,
        }
    else:
        fields["contact_info"] = {"status": "missing"}
    used: dict[tuple[str, str], int] = {}
    for body in fields.values():
        refs = [r for o in body.get("options", []) for r in o["sources"]] + body.get("sources", [])
        for pair in {(r["kind"], r["label"]) for r in refs}:
            used[pair] = used.get(pair, 0) + 1
    sources_out = [
        {"kind": o.kind, "label": o.label, "facts": used.get((o.kind, o.label), 0)} for o in origins
    ]
    return {"sources": sources_out, "fields": fields}
