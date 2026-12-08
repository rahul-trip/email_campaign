"""The richer parts of a proof page, built from what a model proposed and what code can prove.

``build_rich_content`` starts from ``build_content`` (so ``noticed`` and the pieces of work stay
as strict as ever) and then adds, each on its own and each dropped alone when its check fails:

- written by the model, kept only when grounded: figures, noticed sources, and for each piece of
  work a match line, a metric and a "how";
- a record of counts, kept only as ONE source states them;
- made by code and never by a model: the years figure, shared technologies, the roles sought,
  open roles, the ask and its fixed reply line, and the detail line of the links.

A page needs ``noticed`` and one piece of work; nothing else is required. The confirmed profile
wins where it and a source disagree on a number.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import Any

from outbound.domain.entities import CandidateSource
from outbound.domain.enums import CandidateSourceKind
from outbound.domain.job_roles import matching
from outbound.domain.profile_lists import without_sensitive
from outbound.domain.proof_grounding import (
    clean_cut,
    conflicts,
    numbers_ok,
    pair_in,
    real_host,
    shared_tech,
    stem,
    terms_of_roles,
    units_of,
    words,
)
from outbound.domain.proof_page import (
    ASK_DEFAULT,
    MAX_ASK,
    MAX_DID,
    MAX_FIGURE_LABEL,
    MAX_FIGURE_VALUE,
    MAX_FIGURES,
    MAX_LINK_DETAIL,
    MAX_LOOKING_FOR,
    MAX_MATCH,
    MAX_METRIC_LABEL,
    MAX_METRIC_VALUE,
    MAX_NOTICED,
    MAX_NOTICED_SOURCES,
    MAX_OPEN_ROLE_TITLE,
    MAX_OPEN_ROLES,
    MAX_PROBLEM,
    MAX_RECORD,
    MAX_RECORD_LABEL,
    MAX_RECORD_UNIT,
    MAX_RECORD_VALUE,
    MAX_TECH,
    MAX_TEXT,
    MAX_TITLE,
    MAX_TRADEOFF,
    Done,
    Fact,
    Figure,
    How,
    Link,
    NoticedSource,
    OpenRole,
    Option,
    ProofPageContent,
    ProofPageError,
    Record,
    RecordItem,
    build_content,
    kind_of,
    one_line,
    plain,
    safe_url,
)
from outbound.domain.sender_claims import claim_issues
from outbound.domain.track import public_profile


@dataclass(frozen=True)
class ItemExtra:
    """What the model wrote beside one piece of work (the same order as the items)."""

    match: str = ""
    metric: Mapping[str, Any] | None = None
    how: Mapping[str, Any] | None = None


@dataclass(frozen=True)
class Proposed:
    """What a model proposed for the richer parts, as it wrote it (nothing trusted yet)."""

    items: Sequence[ItemExtra] = ()
    figures: Sequence[Mapping[str, Any]] = ()  # {value, label, source}
    noticed_sources: Sequence[object] = ()  # numbers of research items
    record: Mapping[str, Any] | None = None  # {unit, source, items: [{label, value}]}


@dataclass(frozen=True)
class Evidence:
    """Everything a check may rest on. The profile is the confirmed one; source texts are the
    person's own websites, repositories and résumé; other documents are never here."""

    profile: Mapping[str, Any]
    options: Sequence[Option] = ()
    resumes: Sequence[str] = ()
    research: Mapping[str, Any] = field(default_factory=dict)
    sources: Sequence[CandidateSource] = ()


@dataclass(frozen=True)
class ResearchItem:
    n: int
    url: str
    host: str
    date: str
    headline: str

    @property
    def text(self) -> str:
        return f"{self.host}, {self.date}" if self.date else self.host


# ------------------------------------------------------------------ research, flattened


def research_items(research: Mapping[str, Any]) -> list[ResearchItem]:
    """The research items a page may cite as what it noticed, numbered from 1: the company's own
    dated news, then the pages read."""
    found: list[ResearchItem] = []
    for item in research.get("news_items") or []:
        if isinstance(item, Mapping) and (url := safe_url(item.get("url"))):
            found.append(
                ResearchItem(
                    len(found) + 1,
                    url,
                    real_host(url),
                    _date(item.get("date")),
                    one_line(item.get("headline"), 160),
                )
            )
    for page in research.get("pages") or []:
        if url := safe_url(page):
            found.append(ResearchItem(len(found) + 1, url, real_host(url), "", ""))
    return found


def _date(value: object) -> str:
    text = str(value or "").strip()[:10]
    return text if re.fullmatch(r"\d{4}(?:-\d{2}(?:-\d{2})?)?", text) else ""


def _flat(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, Mapping):
        return [t for v in value.values() for t in _flat(v)]
    if isinstance(value, list | tuple):
        return [t for v in value for t in _flat(v)]
    return []


def research_text(research: Mapping[str, Any]) -> str:
    """The words a "match" may rest on: what research read about the company (not the industry
    background, which is about their market)."""
    keys = ("summary", "products", "news", "news_items", "hooks", "hiring", "tech", "sector")
    return "\n".join(t for k in keys for t in _flat(research.get(k)))


def evidence_from(
    profile: Mapping[str, Any],
    options: Sequence[Option],
    sources: Sequence[CandidateSource],
    research: Mapping[str, Any],
) -> Evidence:
    resumes = tuple(
        s.text for s in sources if s.kind is CandidateSourceKind.RESUME and s.text and not s.error
    )
    return Evidence(profile, options, resumes, research, sources)


def profile_units(profile: Mapping[str, Any]) -> list[str]:
    """The profile's own statements, each on its own: a number is read only with its sentence."""
    parts: list[str] = []
    for key in ("case_studies", "value_propositions"):
        parts.extend(_flat(profile.get(key)))
    parts.append(str(profile.get("narrative") or ""))
    return units_of(parts)


def own_texts(ev: Evidence) -> list[str]:
    """Texts that are the person's own: websites, repositories, résumé (for technology)."""
    texts = [o.text for o in ev.options if o.text]
    texts.extend(ev.resumes)
    for source in ev.sources:
        if source.kind is CandidateSourceKind.GITHUB and not source.error:
            for repo in source.facts.get("repos") or []:
                if isinstance(repo, Mapping):
                    texts.append(f"{repo.get('language') or ''} {repo.get('description') or ''}")
    return texts


def _all_text(ev: Evidence) -> str:
    return "\n".join(
        [
            *_flat(list(public_profile(without_sensitive(ev.profile)).values())),
            *own_texts(ev),
            research_text(ev.research),
        ]
    )


# ------------------------------------------------------------------ one text field, dropped alone


def _text(value: object, limit: int, ev: Evidence, *, cut: bool = True) -> str:
    """A model's text, cut cleanly (never mid-word) when over-long, or "" when it is not plain
    or states what the profile does not give about the person. ``cut=False`` drops instead."""
    raw = " ".join(str(value or "").split())
    if len(raw) > limit:
        raw = clean_cut(raw, limit) if cut else raw
    try:
        text = plain(raw, limit, "text", required=False)
    except ProofPageError:
        return ""
    return "" if text and claim_issues(text, ev.profile) else text


def _pair(item: object, value_max: int, label_max: int, ev: Evidence) -> Figure | None:
    """A value and its label, each within its limit as written (a label is never cut: that would
    change its scope)."""
    if not isinstance(item, Mapping):
        return None
    value, label = one_line(item.get("value"), 200), one_line(item.get("label"), 400)
    if not value or not label or len(value) > value_max or len(label) > label_max:
        return None
    if _text(value, value_max, ev, cut=False) != value:
        return None
    if _text(label, label_max, ev, cut=False) != label:
        return None
    return Figure(value, label)


def _option(ev: Evidence, n: object) -> Option | None:
    try:
        number = int(n)  # type: ignore[call-overload]
    except (TypeError, ValueError):
        return None
    return next((o for o in ev.options if o.n == number), None)


# ------------------------------------------------------------------ the parts


def _units_for(ev: Evidence, option: Option | None, *, all_sources: bool = False) -> list[str]:
    """The sentences a value may rest on: the profile's, the résumé's, the named source's (or,
    for a metric that names none, every own source's). Each is read alone."""
    texts = (
        [o.text for o in ev.options if o.text]
        if all_sources
        else ([option.text] if option and option.text else [])
    )
    return [*profile_units(ev.profile), *units_of(ev.resumes), *units_of(texts)]


def years_figure(profile: Mapping[str, Any]) -> Figure | None:
    """The profile's years, by code: "3.5+" stays "3.5+"."""
    raw = one_line(profile.get("years"), 30)
    value = re.sub(r"\s*years?$", "", raw, flags=re.I).strip()
    if not value or len(value) > MAX_FIGURE_VALUE or not re.search(r"\d", value):
        return None
    return Figure(value, "year of experience" if value in ("1", "1.0") else "years of experience")


def build_figures(proposed: Sequence[Mapping[str, Any]], ev: Evidence) -> tuple[Figure, ...]:
    found: list[Figure] = []
    if (years := years_figure(ev.profile)) is not None:
        found.append(years)
    have_years = bool(found)
    for raw in proposed:
        if len(found) >= MAX_FIGURES:
            break
        figure = _pair(raw, MAX_FIGURE_VALUE, MAX_FIGURE_LABEL, ev)
        if figure is None or figure in found:
            continue
        if have_years and "year" in words(figure.label) | {stem(w) for w in figure.label.split()}:
            continue  # the profile's years win; a source's other number for them is not shown
        units = _units_for(ev, _option(ev, raw.get("source")))
        if not pair_in(figure.value, figure.label, units):
            continue
        if conflicts(figure.value, figure.label, profile_units(ev.profile)):
            continue
        found.append(figure)
    return tuple(found)


def build_noticed_sources(raw: Sequence[object], ev: Evidence) -> tuple[NoticedSource, ...]:
    items = {i.n: i for i in research_items(ev.research)}
    found: list[NoticedSource] = []
    for n in raw:
        try:
            number = int(str(n).lstrip("Rr"))
        except ValueError:
            continue
        if (item := items.get(number)) and item.url not in {f.url for f in found}:
            found.append(NoticedSource(item.url, item.host, item.date))
        if len(found) >= MAX_NOTICED_SOURCES:
            break
    return tuple(found)


def build_item(done: Done, extra: ItemExtra | None, ev: Evidence) -> Done:
    """One piece of work with its match, metric and how, each kept only when it holds."""
    if extra is None:
        return done
    research_words = words(research_text(ev.research), minimum=4)
    match = _text(extra.match, MAX_MATCH, ev)
    if match and not (words(match, minimum=4) <= research_words):
        match = ""
    option = next((o for o in ev.options if done.source and o.url == done.source.url), None)
    metric = _pair(extra.metric, MAX_METRIC_VALUE, MAX_METRIC_LABEL, ev)
    if metric is not None:
        units = _units_for(ev, option, all_sources=True)
        if not pair_in(metric.value, metric.label, units) or conflicts(
            metric.value, metric.label, profile_units(ev.profile)
        ):
            metric = None
    how = None
    if isinstance(extra.how, Mapping):
        everything = _all_text(ev)

        def part(key: str, limit: int) -> str:
            text = _text(extra.how.get(key) if extra.how else "", limit, ev)
            return text if text and numbers_ok(text, everything) else ""

        built = How(
            part("problem", MAX_PROBLEM), part("did", MAX_DID), part("tradeoff", MAX_TRADEOFF)
        )
        how = built if built else None
    return replace(done, match=match, metric=metric, how=how)


def build_record(raw: Mapping[str, Any] | None, ev: Evidence) -> Record | None:
    """Counts per project as ONE source states them: every number and every word of a label is
    in that source's sentence; a count is never added to another."""
    if not isinstance(raw, Mapping):
        return None
    option = _option(ev, raw.get("source"))
    if option is None or not option.text or safe_url(option.url) is None:
        return None
    unit = _text(raw.get("unit"), MAX_RECORD_UNIT, ev, cut=False)
    if not unit or not (words(unit) <= words(option.text)):
        return None
    units = units_of([option.text])
    items: list[RecordItem] = []
    for item in raw.get("items") or []:
        if len(items) >= MAX_RECORD:
            break
        pair = _pair(item, MAX_RECORD_VALUE, MAX_RECORD_LABEL, ev)
        if (
            pair is None
            or any(pair.label.lower() == i.label.lower() for i in items)
            or not pair_in(pair.value, pair.label, units)
            or conflicts(pair.value, pair.label, profile_units(ev.profile))
        ):
            continue
        items.append(RecordItem(pair.label, pair.value))
    return Record(unit, tuple(items), Link(option.label, option.url)) if items else None


def looking_for_of(profile: Mapping[str, Any]) -> str:
    """The first two roles the profile looks for, else the mission cut cleanly."""
    roles = [r for r in terms_of_roles(profile.get("roles_sought")) if r][:2]
    said = ", ".join(roles)
    if said and len(said) > MAX_LOOKING_FOR:
        said = roles[0]
    if not said:
        said = clean_cut(str(profile.get("mission") or ""), MAX_LOOKING_FOR)
    return _safe(said, MAX_LOOKING_FOR)


def ask_of(profile: Mapping[str, Any]) -> str:
    """The first sentence of the outreach goal when it fits, else a fixed line."""
    goal = " ".join(str(profile.get("outreach_goal") or "").split())
    first = re.split(r"(?<=[.!?])\s", goal)[0].rstrip(".") if goal else ""
    said = _safe(first, MAX_ASK) if first and len(first) <= MAX_ASK else ""
    return said or ASK_DEFAULT


def _cut(text: str, limit: int) -> str:
    """Whole sentences that fit, else whole words: never mid-word."""
    one = " ".join(str(text or "").split())
    return clean_cut(one, limit) if len(one) > limit else one


def _safe(text: str, limit: int) -> str:
    try:
        return plain(text, limit, "text", required=False)
    except ProofPageError:
        return ""


def open_roles_of(research: Mapping[str, Any]) -> tuple[OpenRole, ...]:
    roles = research.get("open_roles")
    if not isinstance(roles, list):
        return ()
    found: list[OpenRole] = []
    for role in matching([r for r in roles if isinstance(r, Mapping)]):
        url, title = (
            safe_url(role.get("url")),
            clean_cut(one_line(role.get("title"), 200), MAX_OPEN_ROLE_TITLE),
        )
        if url and title and url not in {f.url for f in found}:
            found.append(OpenRole(title, url))
        if len(found) >= MAX_OPEN_ROLES:
            break
    return tuple(found)


def github_detail(facts: Mapping[str, Any]) -> str:
    """One account's own facts: "Since 2019 · 14 public repositories"."""
    year = str(facts.get("created_at") or "")[:4]
    repos = facts.get("public_repos")
    parts = []
    if year.isdigit() and 1990 <= int(year) <= datetime.now(UTC).year:
        parts.append(f"Since {year}")
    if isinstance(repos, int) and repos > 0:
        parts.append(f"{repos} public {'repository' if repos == 1 else 'repositories'}")
    return clean_cut(" · ".join(parts), MAX_LINK_DETAIL)


def with_details(
    links: Sequence[Link], options: Sequence[Option], sources: Sequence[CandidateSource]
) -> tuple[Link, ...]:
    """The links in the page's order, each with one line about what is there: the websites,
    then every GitHub account (with that account's own facts), then the rest; a repository
    carries its description."""
    by_url = {o.url: o for o in options}
    account = {
        s.url: github_detail(s.facts)
        for s in sources
        if s.kind is CandidateSourceKind.GITHUB and not s.error and s.url
    }
    site_urls = {
        s.url for s in sources if s.kind is CandidateSourceKind.WEBSITE and s.url and not s.error
    }
    out: list[Link] = []
    for link in links:
        option = by_url.get(link.url)
        detail = account.get(link.url, "")
        if option is not None and option.repo:
            detail = clean_cut(option.detail, MAX_LINK_DETAIL)
        out.append(replace(link, detail=detail) if detail else link)

    def rank(link: Link) -> int:
        return 0 if link.url in site_urls else 1 if link.url in account else 2

    return tuple(sorted(out, key=rank))  # sorted is stable: the order within a group stays


# ------------------------------------------------------------------ the page


def build_rich_content(
    *,
    person: str,
    headline: str,
    company: str,
    noticed: str,
    items: Sequence[tuple[str, str, object]],
    options: Sequence[Option],
    facts: Sequence[Fact],
    evidence: Evidence,
    proposed: Proposed | None = None,
) -> ProofPageContent:
    """The page: ``build_content``'s (which raises ``ProofPageError`` for ``noticed`` or a piece
    of work) plus every richer part that holds, each dropped alone."""
    base = build_content(
        person=person,
        headline=headline,
        company=company,
        noticed=_cut(noticed, MAX_NOTICED),
        items=[(_cut(t, MAX_TITLE), _cut(x, MAX_TEXT), n) for t, x, n in items],
        options=options,
        facts=facts,
        sender=evidence.profile,
    )
    proposed = proposed or Proposed()
    extras = list(proposed.items)
    done = tuple(
        build_item(d, extras[n] if n < len(extras) else None, evidence)
        for n, d in enumerate(base.done)
    )
    ask = ask_of(evidence.profile)
    tech = shared_tech(
        evidence.profile, own_texts(evidence), evidence.research.get("tech"), MAX_TECH
    )
    return replace(
        base,
        done=done,
        links=with_details(base.links, options, evidence.sources),
        figures=build_figures(proposed.figures, evidence),
        noticed_sources=build_noticed_sources(proposed.noticed_sources, evidence),
        shared_tech=tech,
        record=build_record(proposed.record, evidence),
        looking_for=looking_for_of(evidence.profile),
        open_roles=open_roles_of(evidence.research),
        ask=ask,
    )


__all__ = [
    "Evidence",
    "ItemExtra",
    "Proposed",
    "build_rich_content",
    "evidence_from",
    "kind_of",
    "research_items",
    "research_text",
]
