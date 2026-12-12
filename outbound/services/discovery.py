"""Finding new companies for a campaign: look in several places, screen, add the best.

A run works from the campaign's brief (``outbound.domain.brief``; drafted on the first run if
nobody has). It asks every source that suits the brief (``domain.discovery.plan_sources``):

- start-up directories such as Y Combinator, which name companies with a description;
- pages that list many companies (rankings, funding round-ups, cohorts), found by web search and
  read by a model, which reports each company the page describes and what it says about it.

Discovery settles as it goes: as each source (and each article search) answers, what it found
is merged (a company named twice is one company), the companies already screened for this
campaign, already leads, or settled earlier in this run are set aside, and the rest are screened
against the brief by a model in batches. In each batch the best fits get a website (from the
source, or one search) and are added as leads, up to the run's count; the discovery credit is
charged then, as before. Every company is saved with its verdict (``discovery_candidates``) as
soon as its batch is judged, so a person watches them arrive and none is screened twice. Once
the run has enough leads it asks no further source: it takes the first good fits, not the best
of everything (sources are ordered by past yield; ADR 0031). Between sources and batches it
beats the run's heartbeat and stops when the run is cancelled or out of AI credits.

Every paid call is metered: the sources, the searches and the model arrive behind the meter.
"""

from __future__ import annotations

import contextvars
import re
from collections import deque
from collections.abc import Callable, Generator, Iterable, Iterator, Mapping, Sequence
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from datetime import timedelta
from functools import partial
from typing import Any

from outbound.db.types import utcnow
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.actors import SYSTEM
from outbound.domain.brief import Brief, fill_gaps, lacks_substance
from outbound.domain.company_size import size_classes
from outbound.domain.discovery import (
    ARTICLES,
    ROLE_SEARCH,
    YIELD_DAYS,
    article_queries,
    clean,
    cover_regions,
    for_places,
    name_key,
    plan_sources,
    role_misfit,
    search_terms,
    seeks_seniority,
    share,
    sources_found_in,
    website_from_links,
    with_india,
    with_required_regional,
)
from outbound.domain.domains import (
    is_country_site,
    is_free_mail,
    is_platform,
    is_reserved,
    registrable_domain,
)
from outbound.domain.entities import Campaign
from outbound.domain.enums import (
    CandidateVerdict,
    CompanySource,
    EntityType,
    ImportRowStatus,
    ImportSource,
    RunPhase,
    Track,
    WorkspaceKind,
)
from outbound.domain.private_terms import scrubbed
from outbound.domain.profile_lists import AVOID_COMPANIES, profile_stamp, terms_of
from outbound.domain.track import TRACK_KEY, track_of, with_track
from outbound.logging import get_logger
from outbound.prompts.discovery import (
    EXTRACT_SYSTEM_PROMPT,
    SCREEN_SYSTEM_PROMPT,
    SYSTEM_PROMPT,
    WEBSITE_SYSTEM_PROMPT,
    extract_user_prompt,
    screen_user_prompt,
    user_prompt,
    website_user_prompt,
)
from outbound.prompts.tracks import seeker_for
from outbound.providers.corporate_groups import group_for, normalise_name
from outbound.providers.errors import BudgetExceeded, ProviderError
from outbound.providers.llm_json import ask_object
from outbound.providers.ports import (
    CompanyMention,
    LeadSource,
    LlmClient,
    SearchProvider,
    SourceQuery,
)
from outbound.services.brief import draft
from outbound.services.intake import DomainResolver, IntakeService, SiteCandidate
from outbound.services.voice import kind_in, say_in
from outbound.stages.contribute import share_mention

log = get_logger(__name__)

HISTORY = 30  # how many earlier searches a run remembers and avoids
MAX_SEARCHES = 4  # article searches per run: enough angles, not a runaway bill
PAGES_PER_SEARCH = 3  # the best list pages a search finds; one extract credit reads five
PAGE_CHARS = 12_000  # of each page the model reads
# No model reply here is capped below the configured limit: a reasoning model thinks before it
# answers, and a cap sized for the answer cut screening off in production (R-34).
PER_SOURCE = 25  # companies asked of each directory, before weighting by its record
EXAMPLES = 3  # qualified leads given to lookalike sources as examples
SCREEN_BATCH = 10  # companies screened per model call
SCREEN_TOGETHER = 3  # screening calls in flight at once
SCREEN_CARRIED = 40  # earlier, unscreened companies judged per run (a few model calls)
SCREEN_MIN = 50  # below this a company does not fit
UNCLEAR_MIN = 60  # a company the text does not place needs more than the pass mark
# What a company is to the seller; only a buyer fits. Anything else the model says is unclear.
BUYER = "buyer"
ROLES = frozenset({BUYER, "vendor", "competitor", "investor", "adviser_or_media", "unclear"})
# Whether the description shows what the company does and that it is what the brief describes.
# Only "shown" can fit: a thin or off-topic description (a games studio on a grid brief) is not
# let in on a middling score. Anything else the model says counts as not shown.
CORE_SHOWN = "shown"
CORES = frozenset({CORE_SHOWN, "not_shown", "opposite"})
CORE_REASONS = {
    "not_shown": "the description does not show what they do",
    "opposite": "what they do is not what the brief describes",
}
WEBSITE_CHOICES = 5  # likeliest sites shown to the model when none is an exact match
# A website found by search is trusted only when its domain *is* the company's name (0.95).
# Operator imports accept 0.8, where a name merely inside the domain passes ("acme" at
# acmeenergy.com) because a person is asked below that; discovery has nobody to ask, and the
# looser tier gave SONI soniassociates.net and Terna ternaofficial.com. A page that merely
# mentions the name scores 0.65 and would send research to the wrong company.
MIN_CONFIDENCE = 0.9
ENOUGH = 4  # stop searching for articles once this many fresh companies per wanted lead exist
CORROBORATION_BONUS = 5  # per extra source that named the same company, up to three
OPEN_ROLE_BONUS = 10  # a confirmed open role that suits the job seeker


@dataclass(frozen=True)
class PlannedQuery:
    q: str
    angle: str = ""


@dataclass(frozen=True)
class Screening:
    score: int | None
    reason: str
    fits: bool
    # False when the model gave no judgement (its reply failed): the company is kept to be
    # screened again, not rejected on words.
    judged: bool = True


UNJUDGED = Screening(None, "the model could not judge it; it will be screened again", False, False)


@dataclass(frozen=True)
class Avoided:
    """Companies a job seeker said never to contact (``avoid_companies``, ticked): left out
    before anything is screened or paid for."""

    domains: frozenset[str] = frozenset()
    names: frozenset[str] = frozenset()

    @classmethod
    def from_profile(cls, profile: Mapping[str, Any]) -> Avoided:
        stored = profile.get(AVOID_COMPANIES)
        rows = [
            r
            for r in (stored if isinstance(stored, list) else [])
            if isinstance(r, Mapping) and r.get("avoid") is True
        ]
        domains = (registrable_domain(str(r.get("domain") or "")) for r in rows)
        names = (normalise_name(str(r.get("name") or "")) for r in rows)
        return cls(frozenset(d for d in domains if d), frozenset(n for n in names if n))

    def has(self, name: str, domain: str | None) -> bool:
        if not (self.domains or self.names):
            return False
        site = registrable_domain(domain or "")
        if site and site in self.domains:
            return True
        if normalise_name(name) in self.names:
            return True
        # another company of a group they named ("Walmart Global Tech" with no website)
        return not site and any(p.domain in self.domains for p in group_for(name))


@dataclass
class Found:
    """One company, merged from every source that named it."""

    key: str
    name: str
    domain: str | None = None
    description: str = ""
    evidence: list[str] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)
    source_urls: list[str] = field(default_factory=list)
    candidate_id: str | None = None  # the stored candidate, when an earlier run found it
    # Open roles a source confirmed at the company (role-first discovery, job seekers only).
    roles: list[dict[str, Any]] = field(default_factory=list)
    # What the sources said about it (tags, founded, size, stage), kept by the directory.
    facts: dict[str, Any] = field(default_factory=dict)

    @property
    def corroboration(self) -> int:
        return len(self.sources)


@dataclass(frozen=True)
class Discovery:
    added: int = 0
    already_leads: int = 0
    searches: int = 0
    found: int = 0
    rejected: int = 0
    unscreened: int = 0  # kept for a later run: the model could not judge them
    # Of ``added``, the fits an earlier run screened and had no room for: no search needed.
    from_earlier: int = 0
    # Why it stopped before asking every source: "cancelled" (a person stopped the run) or
    # "credits" (AI credits, or a vendor's limit, ran out). Empty when it ran its course or
    # found enough.
    stopped: str = ""

    @property
    def cancelled(self) -> bool:
        return self.stopped == CANCELLED


CANCELLED = "cancelled"
OUT_OF_CREDITS = "credits"


class _Tally:
    """What one run has done so far, shared by every group it settles."""

    def __init__(self) -> None:
        self.added = self.taken = self.rejected = self.already = 0
        self.unscreened = self.found = self.calls = 0
        self.stopped = ""
        self.settled: set[str] = set()  # keys and name keys of the companies this run settled


# --------------------------------------------------------------------------- planning


def plan_queries(
    *,
    llm: LlmClient | None,
    brief: Brief,
    used: Sequence[str],
    count: int,
    kind: WorkspaceKind = WorkspaceKind.SELLER,
    track: Track = Track.ENGINEERING,
) -> list[PlannedQuery]:
    """Up to ``count`` new searches for pages that list companies like the ones wanted. The
    model writes them from the brief; the brief's own words fill any gap (no model, or an
    unusable answer)."""
    planned: list[PlannedQuery] = []
    if llm is not None:
        try:
            seeker = kind is WorkspaceKind.JOB_SEEKER
            seeker_prompts = seeker_for(track)
            reply = ask_object(
                llm,
                seeker_prompts.SEEKER_PLAN_SYSTEM_PROMPT if seeker else SYSTEM_PROMPT,
                (seeker_prompts.seeker_plan_user_prompt if seeker else user_prompt)(
                    brief, used, count
                ),
                temperature=0.9,  # new angles, not the same ones again
            )
            raw = reply.get("queries", [])
            planned = _planned(raw if isinstance(raw, list) else [], used=used, limit=count)
        except ProviderError as error:
            log.warning("discovery_planning_failed", reason=str(error)[:200])
    if len(planned) < count:
        taken = [*used, *(p.q for p in planned)]
        planned += [
            PlannedQuery(q, "from the brief")
            for q in article_queries(brief, used=taken, limit=count - len(planned))
        ]
    # Every region of the brief gets a search aimed at it (a US and India brief never searches
    # the US alone): a list search per missing region takes the place of a later one.
    angles = {p.q: p.angle for p in planned}
    covered = cover_regions(brief, [p.q for p in planned], used=used, limit=count)
    if kind is WorkspaceKind.JOB_SEEKER:  # and the lists India and Europe publish for engineers
        covered = with_required_regional(brief, covered, used=used, limit=count, track=track)
    return [
        PlannedQuery(q, angles.get(q, "a list for one of the brief's regions")) for q in covered
    ]


def _planned(raw: Iterable[object], *, used: Sequence[str], limit: int) -> list[PlannedQuery]:
    angles: dict[str, str] = {}
    texts: list[object] = []
    for item in raw:
        q = item.get("q") if isinstance(item, Mapping) else item
        if isinstance(q, str):
            texts.append(q)
            angle = item.get("angle") if isinstance(item, Mapping) else ""
            angles[" ".join(q.split())] = str(angle or "")[:80]
    return [PlannedQuery(q, angles.get(q, "")) for q in clean(texts, used=used, limit=limit)]


def source_query(
    brief: Brief,
    *,
    examples: Sequence[str] = (),
    known: Iterable[str] = (),
    hiring_only: bool = False,
    track: Track = Track.ENGINEERING,
) -> SourceQuery:
    """What a directory is asked, from the brief; ``examples`` are the websites of leads that
    qualified, which lookalike sources find more like, after the brief's own examples, and
    ``known`` the websites to leave out because they were found before; ``hiring_only`` asks
    for companies the source says are hiring (a job seeker's)."""
    return SourceQuery(
        keywords=search_terms(brief),
        segments=brief.segments,
        regions=brief.regions,
        founded_after=brief.founded_after,
        industry_codes=brief.industry_codes,
        text=brief.summary,
        seed_domains=tuple(dict.fromkeys([*brief.seed_companies, *examples])),
        exclude_domains=tuple(sorted(set(known))),
        hiring_only=hiring_only,
        sizes=tuple(size_classes(brief)) if hiring_only else (),
        remote=brief.remote and hiring_only,
        track=track,
    )


# --------------------------------------------------------------------------- articles


class ArticleSource:
    """Pages that list companies, found by web search and read by a model. ``query.text`` is
    the search. Pages in ``skip`` (read by an earlier run) are not read again; every page read
    is added to it and listed in ``read``."""

    name = ARTICLES

    def __init__(
        self,
        search: SearchProvider,
        llm: LlmClient,
        *,
        skip: set[str],
        kind: WorkspaceKind = WorkspaceKind.SELLER,
        track: Track = Track.ENGINEERING,
    ) -> None:
        self._track = track
        self._search = search
        self._llm = llm
        self._skip = skip
        self._kind = kind
        self.read: list[str] = []

    def find(self, query: SourceQuery, *, limit: int) -> list[CompanyMention]:
        self.read = []
        urls: list[str] = []
        for hit in self._search.search(query.text, max_results=8):
            if hit.url in self._skip or hit.url in urls or hit.url.lower().endswith(".pdf"):
                continue
            urls.append(hit.url)
            if len(urls) >= PAGES_PER_SEARCH:
                break
        if not urls:
            return []
        # What was asked for is what counts as read: a page that could not be fetched is not
        # tried again either, and a vendor may return a page under a slightly different address.
        self.read = urls
        self._skip.update(urls)
        mentions: list[CompanyMention] = []
        # With links: the page names the companies and often links to each one's own site.
        for page in self._search.extract(urls, links=True):
            mentions += self._read(
                page.url, page.text[:PAGE_CHARS], [(link.text, link.url) for link in page.links]
            )
        return mentions[:limit]

    def _read(
        self, url: str, text: str, links: Sequence[tuple[str, str]] = ()
    ) -> list[CompanyMention]:
        try:
            reply = ask_object(
                self._llm,
                (
                    seeker_for(self._track).SEEKER_EXTRACT_SYSTEM_PROMPT
                    if self._kind is WorkspaceKind.JOB_SEEKER
                    else EXTRACT_SYSTEM_PROMPT
                ),
                extract_user_prompt(url, text),
                temperature=0.1,
            )
            companies = reply.get("companies", [])
        except ProviderError as error:
            log.warning("discovery_page_unread", reason=str(error)[:200])
            return []
        out: list[CompanyMention] = []
        for item in companies if isinstance(companies, list) else []:
            if not isinstance(item, Mapping):
                continue
            name = " ".join(str(item.get("name") or "").split())[:200]
            if not name_key(name):
                continue
            said = " ".join(str(item.get("what_it_says") or "").split())[:500]
            out.append(
                CompanyMention(
                    name=name,
                    # The website the page states, else one it links to that is clearly theirs.
                    domain=_usable_domain(str(item.get("website") or ""))
                    or website_from_links(name, url, links),
                    description=said,
                    source=ARTICLES,
                    source_url=url,
                    evidence=said,
                )
            )
        return out


def _usable_domain(value: str) -> str | None:
    domain = registrable_domain(value) if value.strip() else None
    if not domain or is_platform(domain) or is_free_mail(domain) or is_reserved(domain):
        return None
    return domain


# --------------------------------------------------------------------------- merging, screening


def merge(mentions: Iterable[CompanyMention]) -> list[Found]:
    """One entry per company. The same website is the same company, and two websites are two
    companies even with the same name ("Home", "Nova"). A mention without a website joins the
    company of that name when there is just one, else it stands alone under its name. The key
    is the website when known (it has a dot, which a name key never has), else the name key.
    The longest description is kept; every source, page and piece of evidence too."""
    found_all: list[Found] = []
    by_domain: dict[str, Found] = {}
    by_name: dict[str, list[Found]] = {}
    for m in mentions:
        name = name_key(m.name)
        domain = _usable_domain(m.domain or "")
        named = by_name.get(name, []) if name else []
        if domain:
            found = by_domain.get(domain) or next((f for f in named if not f.domain), None)
            if found is None:
                found = Found(key=domain, name=m.name)
                found_all.append(found)
            if not found.domain:  # a name found earlier without a website: now it has one
                found.domain, found.key = domain, domain
            by_domain[domain] = found
        elif not name:
            continue  # no name to compare and no website
        elif len(named) == 1:
            found = named[0]
        else:
            found = next((f for f in named if not f.domain), None) or Found(key=name, name=m.name)
            if found not in found_all:
                found_all.append(found)
        if name and found not in by_name.setdefault(name, []):
            by_name[name].append(found)
        if len(m.description) > len(found.description):
            found.description = m.description
        for key, value in (("tags", list(m.tags)), ("founded", m.founded), ("size", m.size),
                           ("stage", m.stage)):  # fmt: skip
            if value and key not in found.facts:
                found.facts[key] = value
        if m.evidence and m.evidence not in found.evidence:
            found.evidence.append(m.evidence)
        if m.source not in found.sources:
            found.sources.append(m.source)
        if m.source_url and m.source_url not in found.source_urls:
            found.source_urls.append(m.source_url)
        links = {str(r.get("url") or "") for r in found.roles}
        for role in m.roles:
            if not role.get("url") or role.get("url") not in links:
                found.roles.append(dict(role))
                links.add(str(role.get("url") or ""))
    return found_all


def screen_batches(
    llm: LlmClient | None,
    brief: Brief,
    found: Sequence[Found],
    kind: WorkspaceKind = WorkspaceKind.SELLER,
    track: Track = Track.ENGINEERING,
) -> Generator[dict[str, Screening], None, None]:
    """Each company's fit with the brief, by key, one batch of ``SCREEN_BATCH`` at a time: a
    batch is judged only when the caller asks for it, so a run can stop between batches. With
    no model a company fits when its description uses the brief's own words. When the model's
    reply fails, or leaves a company out, that company is ``UNJUDGED``: kept and screened again
    by a later run, never rejected on words alone (a failed batch once rejected 334 companies
    that were never read)."""
    batches = [found[i : i + SCREEN_BATCH] for i in range(0, len(found), SCREEN_BATCH)]
    if llm is None:
        judgements: Iterator[dict[int, Screening]] = iter([{} for _ in batches])
    else:
        judgements = _judged_ahead(llm, brief, batches, kind, track)
    for batch, judged in zip(batches, judgements, strict=False):
        out: dict[str, Screening] = {}
        for n, item in enumerate(batch, start=1):
            if llm is None:
                out[item.key] = _by_words(brief, item)
            else:
                out[item.key] = judged.get(n) or UNJUDGED
        yield out


def _judged_ahead(
    llm: LlmClient,
    brief: Brief,
    batches: Sequence[Sequence[Found]],
    kind: WorkspaceKind,
    track: Track = Track.ENGINEERING,
) -> Iterator[dict[int, Screening]]:
    """Each batch's verdicts in order, with up to ``SCREEN_TOGETHER`` batches asked side by side
    (each in a copy of the caller's context, so the ledger attributes it to the run). A caller
    that stops early leaves at most that many batches asked for nothing."""
    with ThreadPoolExecutor(max_workers=SCREEN_TOGETHER, thread_name_prefix="screen") as pool:
        pending: deque[Future[dict[int, Screening]]] = deque()
        queue = iter(batches)
        try:
            while True:
                while len(pending) < SCREEN_TOGETHER and (batch := next(queue, None)) is not None:
                    call = partial(_judge, llm, brief, batch, kind, track)
                    pending.append(pool.submit(contextvars.copy_context().run, call))
                if not pending:
                    return
                yield pending.popleft().result()
        finally:
            for future in pending:
                future.cancel()


def screen(
    llm: LlmClient | None,
    brief: Brief,
    found: Sequence[Found],
    kind: WorkspaceKind = WorkspaceKind.SELLER,
    track: Track = Track.ENGINEERING,
) -> dict[str, Screening]:
    """Every batch of ``screen_batches`` at once."""
    out: dict[str, Screening] = {}
    for batch in screen_batches(llm, brief, found, kind, track):
        out.update(batch)
    return out


def _judge(
    llm: LlmClient,
    brief: Brief,
    batch: Sequence[Found],
    kind: WorkspaceKind = WorkspaceKind.SELLER,
    track: Track = Track.ENGINEERING,
) -> dict[int, Screening]:
    listed = [(f.name, f.domain or "", f.description, " / ".join(f.evidence)) for f in batch]
    seeker = kind is WorkspaceKind.JOB_SEEKER
    seeker_prompts = seeker_for(track)
    try:
        reply = ask_object(
            llm,
            seeker_prompts.SEEKER_SCREEN_SYSTEM_PROMPT if seeker else SCREEN_SYSTEM_PROMPT,
            (seeker_prompts.seeker_screen_user_prompt if seeker else screen_user_prompt)(
                brief, listed
            ),
            temperature=0.1,
        )
        companies = reply.get("companies", [])
    except BudgetExceeded:
        raise  # a spend or vendor limit: the run stops screening rather than guess
    except ProviderError as error:
        log.warning("discovery_screening_failed", companies=len(batch), reason=str(error)[:200])
        return {}
    judged: dict[int, Screening] = {}
    for item in companies if isinstance(companies, list) else []:
        if not isinstance(item, Mapping) or not isinstance(item.get("n"), int):
            continue
        score = item.get("score")
        score = min(max(score, 0), 100) if isinstance(score, int) else 0
        out_by = [str(d) for d in item.get("disqualified_by") or [] if str(d).strip()]
        reason = " ".join(str(item.get("reason") or "").split())[:300]
        role = str(item.get("role") or "").strip().lower()
        role = role if role in ROLES else "unclear"
        core = str(item.get("core") or "").strip().lower()
        core = core if core in CORES else "not_shown"
        # Only a buyer fits. Text that does not place the company passes only on a higher
        # score: "unknown" sits at 40-60, and a vendor the model called a vendor must not
        # get in on a 55. And the description must show what the company does (``core``): a
        # score alone let a games studio and a materials-engine firm in on a grid brief.
        fits = (
            not out_by
            and core == CORE_SHOWN
            and (
                (role == BUYER and score >= SCREEN_MIN)
                or (role == "unclear" and score >= UNCLEAR_MIN)
            )
        )
        if not out_by and role not in {BUYER, "unclear"}:
            reason = f"{role.replace('_', ' ')}: {reason}".strip(": ")
        elif not out_by and core != CORE_SHOWN:
            reason = f"{CORE_REASONS[core]}: {reason}".strip(": ")
        judged[item["n"]] = Screening(score, reason or "; ".join(out_by), fits)
    return judged


def _by_words(brief: Brief, item: Found) -> Screening:
    words = [w.lower() for w in (*brief.keywords, *brief.segments) if w.strip()]
    if not words:
        return Screening(None, "no brief to screen against", True)
    text = f"{item.name} {item.description} {' '.join(item.evidence)}".lower()
    hit = next((w for w in words if w in text), None)
    if hit:
        return Screening(None, f"its description mentions {hit!r}", True)
    return Screening(None, "nothing it says matches the brief", False)


def rank_score(item: Found, screening: Screening) -> int:
    """The screen's score, more for each further source that named the company, and more for a
    confirmed open role that suits the person (the most direct sign a company is hiring them)."""
    bonus = CORROBORATION_BONUS * min(item.corroboration - 1, 3)
    bonus += OPEN_ROLE_BONUS if item.roles else 0
    return (screening.score if screening.score is not None else SCREEN_MIN) + bonus


# --------------------------------------------------------------------------- a run


@dataclass
class Discoverer:
    """One discovery run for one workspace. Everything paid arrives metered."""

    uow: UnitOfWorkFactory
    workspace_id: str
    intake: IntakeService
    search: SearchProvider
    llm: LlmClient | None
    # Faster models for simple steps (None: ``llm``).
    screen_llm: LlmClient | None = None
    plan_llm: LlmClient | None = None
    brief_llm: LlmClient | None = None
    sources: Sequence[LeadSource] = ()
    resolve: Callable[[str], list[SiteCandidate]] | None = None
    # Asked between sources and batches: ``beat`` shows the run is alive, ``should_stop`` says
    # whether a person cancelled it, ``has_credits`` whether AI credits are left. Without them
    # (tests, scripts) the run simply goes on.
    beat: Callable[[RunPhase], None] | None = None
    should_stop: Callable[[], bool] | None = None
    has_credits: Callable[[], bool] | None = None
    avoided: Avoided = Avoided()  # set by ``run`` from the person's profile

    def _keep_track(self, profile: Mapping[str, Any]) -> Track:
        """An older profile has no stored track: judge it once, store it (never over a stored
        one) so every stage reads the same value."""
        with self.uow(self.workspace_id) as uow:
            workspace = uow.workspace()
            resume = uow.candidate_sources.resume_text()
            stored = workspace.sender_profile if workspace else profile
            if TRACK_KEY in stored:
                return track_of(stored)
            kept = with_track(stored, resume)
            known = resume or stored.get("roles_sought") or stored.get("signature_title")
            if workspace is not None and known:  # nothing to judge from: leave it unstored
                uow.own_workspace.set_sender_profile(kept)
                uow.commit()
            return track_of(kept)

    def run(
        self,
        campaign: Campaign,
        profile: Mapping[str, Any],
        count: int,
        run_id: str | None,
        kind: WorkspaceKind = WorkspaceKind.SELLER,
        *,
        places: Sequence[str] = (),
    ) -> Discovery:
        seeker = kind is WorkspaceKind.JOB_SEEKER
        track = Track.ENGINEERING
        if seeker:  # an older profile has no stored track: judge it from the roles and headline
            track = track_of(profile) if TRACK_KEY in profile else self._keep_track(profile)
        # Places a person chose for this run replace the brief's for this run only.
        brief = for_places(self._brief(campaign, profile, kind), places)
        if seeker:  # a city in India is searched as India too
            brief = replace(brief, regions=with_india(brief.regions))
        private = terms_of(profile)
        if private:  # a brief a person wrote is searched for too
            brief = Brief.from_json(scrubbed(brief.to_json(), private))
        with self.uow(self.workspace_id) as uow:
            known_domains = uow.companies.known_domains()
            known_keys = uow.candidates.known_keys(campaign.id)
            read = uow.candidates.read_urls(campaign.id)
            yields = uow.candidates.source_yield(since=utcnow() - timedelta(days=YIELD_DAYS))
            examples = uow.companies.qualified_domains(campaign.id, EXAMPLES)
            earlier = uow.events.latest(
                EntityType.WORKSPACE, self.workspace_id, "discovery_query", HISTORY * 4
            )
        self.avoided = Avoided.from_profile(profile)
        # Websites seen before, as leads or as candidates (a key with a dot is a website).
        known_sites = known_domains | {k for k in known_keys if "." in k} | self.avoided.domains

        # By id (a campaign may be renamed), or by name for searches remembered before ids were.
        def ours(d: dict[str, Any]) -> bool:
            if "campaign_id" in d:
                return bool(d["campaign_id"] == campaign.id)
            return bool(d.get("campaign") == campaign.name)

        mine = [e.data for e in reversed(earlier) if ours(e.data)]
        # Article searches already run, oldest first, and every page they read.
        used = [str(d.get("query", "")) for d in mine if d.get("source", ARTICLES) == ARTICLES]
        used = used[-HISTORY:]
        read |= {str(url) for d in mine for url in d.get("pages") or []}

        # Fits an earlier run had no room for go first: already screened, so free to add.
        tally = _Tally()
        tally.added = tally.taken = self._take_waiting(campaign, run_id, count, known_domains)
        if tally.added >= count:
            log.info("discovery_done", asked=count, calls=0, found=0, added=tally.added)
            return Discovery(added=tally.added, from_earlier=tally.taken)

        def settle(group: Sequence[Found]) -> None:
            self._settle(campaign, run_id, brief, group, count, tally, known_domains, kind, track)

        corporate = seeker and track is Track.CORPORATE
        sought = profile.get("roles_sought") or []
        if isinstance(sought, str):
            sought = re.split(r"[;,\n]", sought)
        senior = corporate and seeks_seniority(str(r) for r in sought)

        def take(mentions: Iterable[CompanyMention]) -> None:
            """Settle what a source has just returned, now: merged, less what is known or this
            run has settled already (by website or by name)."""
            group = [
                f
                for f in merge(mentions)
                if f.key not in known_keys
                and f.key not in tally.settled
                and not self.avoided.has(f.name, f.domain)
            ]
            if corporate:
                group = self._role_gate(campaign, run_id, brief, group, senior, tally)
            tally.found += len(group)
            settle(group)

        def done() -> bool:
            """Ask nothing more: enough leads, or the run is cancelled or out of credits."""
            return tally.added >= count or self._paused(tally, RunPhase.LOOKING)

        # Then the companies an earlier run found but the model could not judge: screening
        # them costs a few model calls, where searching for new ones costs searches as well.
        carried = [f for f in self._carried(campaign) if not self.avoided.has(f.name, f.domain)]
        if carried:
            settle(carried)

        available = {s.name for s in self.sources} | ({ARTICLES} if self.llm else set())
        # Sources whose leads qualified most often go first and are asked for more. Each one's
        # companies are screened and saved before the next is asked, and the run stops asking
        # once it has enough: the first good fits, not the best of everything (ADR 0031).
        for name in plan_sources(brief, available=available, yields=yields, kind=kind, track=track):
            if done():
                break
            weight = share(name, yields, track)
            if name == ARTICLES and self.llm is not None:
                searches = max(1, round(MAX_SEARCHES * weight))
                tally.calls += self._articles(
                    self.llm, brief, campaign, used, read, known_keys, count, run_id, searches,
                    take, done, kind, track,
                )  # fmt: skip
                continue
            source = next(s for s in self.sources if s.name == name)
            query = source_query(
                brief, examples=examples, known=known_sites, hiring_only=seeker, track=track
            )
            try:
                got = source.find(query, limit=max(1, int(PER_SOURCE * weight)))
            except ProviderError as error:
                log.warning("discovery_source_failed", source=name, reason=str(error)[:200])
                got = []
            tally.calls += 1
            self._record(campaign, run_id, source=name, query=", ".join(query.keywords),
                         angle="directory", pages=[], found=len(got))  # fmt: skip
            take(got)

        log.info("discovery_done", asked=count, calls=tally.calls, found=tally.found,
                 added=tally.added, rejected=tally.rejected, already_leads=tally.already,
                 unscreened=tally.unscreened, stopped=tally.stopped)  # fmt: skip
        return Discovery(tally.added, tally.already, tally.calls, tally.found, tally.rejected,
                         tally.unscreened, tally.taken, tally.stopped)  # fmt: skip

    def _role_gate(
        self,
        campaign: Campaign,
        run_id: str | None,
        brief: Brief,
        group: list[Found],
        senior: bool,
        tally: _Tally,
    ) -> list[Found]:
        """Corporate seekers only: a company the role search alone named stays only if one of
        its roles suits the place and level; else it is kept as a rejected candidate with the
        reason. Roles that do not suit are dropped from companies other sources also named."""
        kept: list[Found] = []
        for item in group:
            if ROLE_SEARCH not in item.sources or not item.roles:
                kept.append(item)
                continue
            reasons = [
                why
                for role in item.roles
                if (why := role_misfit(role, brief.regions, remote_ok=brief.remote, senior=senior))
            ]
            suited = [r for r in item.roles if not role_misfit(
                r, brief.regions, remote_ok=brief.remote, senior=senior)]  # fmt: skip
            if suited or item.sources != [ROLE_SEARCH]:
                item.roles = suited
                kept.append(item)
                continue
            tally.found += 1
            tally.rejected += 1
            self._settled(tally, item)
            self._keep(campaign, run_id, item, None, CandidateVerdict.REJECTED, reasons[0])
        return kept

    def _paused(self, tally: _Tally, phase: RunPhase) -> bool:
        """Between sources and batches: show the run is alive, and say whether to stop (a
        person cancelled it, or the AI credits are gone; remembered in ``tally.stopped``)."""
        if not tally.stopped:
            if self.should_stop is not None and self.should_stop():
                tally.stopped = CANCELLED
            elif self.has_credits is not None and not self.has_credits():
                tally.stopped = OUT_OF_CREDITS
            elif self.beat is not None:
                self.beat(phase)
        return bool(tally.stopped)

    # ----------------------------------------------------------------------- steps

    def _brief(
        self,
        campaign: Campaign,
        profile: Mapping[str, Any],
        kind: WorkspaceKind = WorkspaceKind.SELLER,
    ) -> Brief:
        brief = Brief.from_json(campaign.icp_brief)
        redraft = False
        if not brief.is_empty:
            if not (lacks_substance(brief) and self._may_redraft(campaign)):
                return brief
            redraft = True  # thin, and not yet tried again: a failed first drafting leaves this
        drafted = draft(self.brief_llm or self.llm, campaign=campaign, profile=profile, kind=kind)
        # A redraft fills what is empty and never replaces what a person wrote.
        brief = fill_gaps(brief, drafted.brief) if redraft else drafted.brief
        with self.uow(self.workspace_id) as uow:
            uow.campaigns.update(
                campaign.id,
                {
                    "icp_brief": brief.to_json(),
                    "brief_profile_stamp": profile_stamp(profile),
                    "brief_refresh_dismissed": None,
                },
            )
            uow.events.append(EntityType.WORKSPACE, self.workspace_id, "campaign_brief_drafted",
                              SYSTEM, {"campaign_id": campaign.id, "redraft": redraft,
                                       "fell_back": drafted.fell_back})  # fmt: skip
            uow.commit()
        return brief

    def _may_redraft(self, campaign: Campaign) -> bool:
        """Once per campaign: a thin brief is drafted again by the next run, not by every run."""
        with self.uow(self.workspace_id) as uow:
            earlier = uow.events.latest(
                EntityType.WORKSPACE, self.workspace_id, "campaign_brief_drafted", 50
            )
        return not any(
            e.data.get("campaign_id") == campaign.id and e.data.get("redraft") for e in earlier
        )

    def _carried(self, campaign: Campaign) -> list[Found]:
        """Companies an earlier run found but could not screen, oldest first, a few per run."""
        with self.uow(self.workspace_id) as uow:
            waiting = uow.candidates.unscreened(campaign.id, SCREEN_CARRIED)
        return [
            Found(
                key=c.name_key,
                name=c.name,
                domain=c.domain,
                description=c.description,
                evidence=[c.evidence] if c.evidence else [],
                sources=list(c.sources),
                source_urls=list(c.source_urls),
                candidate_id=c.id,
            )
            for c in waiting
        ]

    def _settle(
        self,
        campaign: Campaign,
        run_id: str | None,
        brief: Brief,
        merged: Sequence[Found],
        count: int,
        tally: _Tally,
        known_domains: set[str],
        kind: WorkspaceKind = WorkspaceKind.SELLER,
        track: Track = Track.ENGINEERING,
    ) -> None:
        """Screen companies a batch at a time; in each batch add the best fits as leads up to
        ``count`` and keep every company with its verdict at once, so a person sees them arrive.
        Stops between batches when the run is cancelled or out of AI credits: companies not yet
        screened are not saved by this run (an UNSCREENED row means the model failed), so a
        later run finds them again."""
        already = [f for f in merged if f.domain and f.domain in known_domains]
        fresh = [f for f in merged if not (f.domain and f.domain in known_domains)]
        for item in already:
            self._keep(
                campaign,
                run_id,
                item,
                None,
                CandidateVerdict.ALREADY_LEAD,
                self._said("a lead already", "a company already"),
            )
            self._settled(tally, item)
        tally.already += len(already)
        batches = screen_batches(self.screen_llm or self.llm, brief, fresh, kind, track)
        try:
            self._screen_all(campaign, run_id, fresh, batches, count, tally, known_domains)
        finally:
            batches.close()  # batches asked ahead and not needed are dropped

    def _screen_all(
        self,
        campaign: Campaign,
        run_id: str | None,
        fresh: Sequence[Found],
        batches: Iterator[dict[str, Screening]],
        count: int,
        tally: _Tally,
        known_domains: set[str],
    ) -> None:
        # A small run stops screening once it has its leads; the rest are found again later.
        while tally.added < count and not self._paused(tally, RunPhase.SCREENING):
            try:
                screenings = next(batches, None)
            except BudgetExceeded as error:
                log.warning("discovery_limit_reached", reason=str(error)[:200])
                tally.stopped = OUT_OF_CREDITS
                return
            if screenings is None:
                return
            batch = sorted(
                (f for f in fresh if f.key in screenings),
                key=lambda f: -rank_score(f, screenings[f.key]),
            )
            for item in batch:
                self._decide(campaign, run_id, item, screenings[item.key], count, tally,
                             known_domains)  # fmt: skip

    @staticmethod
    def _settled(tally: _Tally, item: Found) -> None:
        """Not screened again by this run, whether a later source names it by website or name."""
        tally.settled |= {item.key, name_key(item.name)}

    def _decide(
        self,
        campaign: Campaign,
        run_id: str | None,
        item: Found,
        screening: Screening,
        count: int,
        tally: _Tally,
        known_domains: set[str],
    ) -> None:
        self._settled(tally, item)
        if not screening.judged:
            tally.unscreened += 1
            self._keep(campaign, run_id, item, None, CandidateVerdict.UNSCREENED, screening.reason)
            return
        if not screening.fits:
            tally.rejected += 1
            self._keep(campaign, run_id, item, screening, CandidateVerdict.REJECTED,
                       screening.reason)  # fmt: skip
            return
        if tally.added >= count:
            self._keep(campaign, run_id, item, screening, CandidateVerdict.OVER_LIMIT,
                       "fits; the run had found enough")  # fmt: skip
            return
        verdict, why, company_id = self._place(campaign, item, known_domains)
        tally.added += verdict is CandidateVerdict.ACCEPTED
        self._keep(campaign, run_id, item, screening, verdict, why or screening.reason,
                   company_id=company_id)  # fmt: skip

    def _articles(
        self,
        llm: LlmClient,
        brief: Brief,
        campaign: Campaign,
        used: list[str],
        read: set[str],
        known_keys: set[str],
        count: int,
        run_id: str | None,
        searches: int,
        take: Callable[[Iterable[CompanyMention]], None],
        done: Callable[[], bool],
        kind: WorkspaceKind = WorkspaceKind.SELLER,
        track: Track = Track.ENGINEERING,
    ) -> int:
        """Up to ``searches`` article searches; each one's companies go to ``take`` (screened
        and saved) before the next search. Returns how many searches were made."""
        source = ArticleSource(self.search, llm, skip=read, kind=kind, track=track)
        made = 0
        named: set[str] = set()
        for planned in plan_queries(
            llm=self.plan_llm or llm, brief=brief, used=used, count=searches, kind=kind, track=track
        ):
            if made and done():
                break
            if len(named - known_keys) >= count * ENOUGH:
                break
            try:
                got = source.find(SourceQuery(text=planned.q), limit=PER_SOURCE * 2)
            except ProviderError as error:
                # A failed or capped web search costs this search only, not the run: the other
                # sources' companies are still screened and the run goes on to existing leads.
                log.warning("discovery_search_failed", source=ARTICLES, reason=str(error)[:200])
                got = []
            made += 1
            named |= {name_key(m.name) for m in got}
            self._record(campaign, run_id, source=ARTICLES, query=planned.q,
                         angle=planned.angle, pages=source.read, found=len(got))  # fmt: skip
            take(got)
        return made

    def _take_waiting(
        self, campaign: Campaign, run_id: str | None, count: int, known_domains: set[str]
    ) -> int:
        with self.uow(self.workspace_id) as uow:
            waiting = uow.candidates.waiting(campaign.id, count)
        added = 0
        for candidate in waiting:
            item = Found(
                key=candidate.name_key,
                name=candidate.name,
                domain=candidate.domain,
                description=candidate.description,
                evidence=[candidate.evidence] if candidate.evidence else [],
                sources=list(candidate.sources),
                source_urls=list(candidate.source_urls),
                roles=list(candidate.roles),
            )
            verdict, why, company_id = self._place(campaign, item, known_domains)
            if verdict is CandidateVerdict.UNRESOLVED and candidate.verdict is verdict:
                # Looked for twice and still no website: not tried again every run.
                verdict, why = CandidateVerdict.REJECTED, "no website found after a second look"
            added += verdict is CandidateVerdict.ACCEPTED
            with self.uow(self.workspace_id) as uow:
                uow.candidates.decide(
                    candidate.id, verdict, reason=why or candidate.reason,
                    company_id=company_id, domain=item.domain, run_id=run_id,
                )  # fmt: skip
                uow.commit()
        return added

    def _place(
        self, campaign: Campaign, item: Found, known_domains: set[str]
    ) -> tuple[CandidateVerdict, str, str | None]:
        """Add a company that fits as a lead: its website from the source, or one search."""
        if not item.domain:
            item.domain = self._website(item)
        if not item.domain:
            return CandidateVerdict.UNRESOLVED, "fits, but its website could not be confirmed", None
        if self.avoided.has(item.name, item.domain):  # a website only now found, or a fit kept
            return CandidateVerdict.REJECTED, "on your do-not-contact list", None
        if item.domain in known_domains:
            return (
                CandidateVerdict.ALREADY_LEAD,
                self._said("a lead already", "a company already"),
                None,
            )
        company_id, why = self._add(campaign, item)
        if company_id is None:
            return CandidateVerdict.REJECTED, why, None
        known_domains.add(item.domain)
        return CandidateVerdict.ACCEPTED, "", company_id

    def _said(self, seller_text: str, seeker_text: str) -> str:
        with self.uow(self.workspace_id) as uow:
            return say_in(uow, seller_text, seeker_text)

    def _website(self, item: Found) -> str | None:
        """The company's own website: the search result whose domain is its name; else the one
        a model picks from the likeliest results by reading them (it may pick none). A name on
        a country's address may be a namesake there ("scaleai.ca" is not Scale AI), so the
        model reads that one too."""
        if self.resolve is None:
            return None
        try:
            found = self.resolve(item.name)
        except ProviderError as error:
            log.warning("discovery_website_failed", reason=str(error)[:200])
            return None
        sure = bool(found) and found[0].confidence >= MIN_CONFIDENCE
        if sure and (self.llm is None or not is_country_site(found[0].domain)):
            return found[0].domain
        return self._picked(item, found[:WEBSITE_CHOICES])

    def _picked(self, item: Found, choices: Sequence[SiteCandidate]) -> str | None:
        if self.llm is None or not choices:
            return None
        try:
            reply = ask_object(
                self.llm,
                WEBSITE_SYSTEM_PROMPT,
                website_user_prompt(
                    item.name,
                    item.description,
                    [(c.domain, c.title, c.snippet) for c in choices],
                ),
                temperature=0.0,
            )
            n = reply.get("n")
        except ProviderError as error:
            log.warning("discovery_website_pick_failed", reason=str(error)[:200])
            return None
        # By number only, from the list that was shown: anything else is no website.
        if isinstance(n, int) and not isinstance(n, bool) and 1 <= n <= len(choices):
            return choices[n - 1].domain
        return None

    def _add(self, campaign: Campaign, item: Found) -> tuple[str | None, str]:
        seen = " | ".join([*item.evidence[:2], *item.source_urls[:2]])
        with self.uow(self.workspace_id) as uow:
            seeker = kind_in(uow) is WorkspaceKind.JOB_SEEKER
        note = (
            f"Found in {sources_found_in(item.sources)}: {seen}"
            if seeker
            else "Found by discovery ({}): {}".format(", ".join(item.sources), seen)
        )
        report = self.intake.run(
            [{"website": item.domain, "company": item.name, "notes": note[:1_000]}],
            source=ImportSource.CLI,
            company_source=CompanySource.DISCOVERY,
            campaign_id=campaign.id,
            actor=SYSTEM if seeker else None,
        )
        [row] = report.rows
        if row.status is not ImportRowStatus.ACCEPTED:
            return None, row.reason or row.status.value
        # No board is carried over: the website was often found by name alone, so only research
        # may attach one, from the company's own pages (a namesake's board looks the same).
        with self.uow(self.workspace_id) as uow:
            company = uow.companies.by_domain(item.domain or "")
        return (company.id if company else None), ""

    def _keep(
        self,
        campaign: Campaign,
        run_id: str | None,
        item: Found,
        screening: Screening | None,
        verdict: CandidateVerdict,
        reason: str,
        *,
        company_id: str | None = None,
    ) -> None:
        scores = {
            "screen_score": screening.score if screening else None,
            "rank_score": rank_score(item, screening) if screening else None,
        }
        with self.uow(self.workspace_id) as uow:
            if item.domain:  # what the sources said about it, fit or not, for every customer
                share_mention(
                    uow, item.domain, item.name,
                    {**item.facts, "description": item.description[:2_000],
                     "source_urls": item.source_urls[:10]},
                    utcnow(),
                )  # fmt: skip
            if item.candidate_id:  # found by an earlier run: its row gets the new verdict
                uow.candidates.decide(
                    item.candidate_id, verdict, reason=reason, company_id=company_id,
                    domain=item.domain, run_id=run_id, roles=item.roles, **scores,
                )  # fmt: skip
                uow.commit()
                return
            uow.candidates.add(
                campaign_id=campaign.id,
                run_id=run_id,
                name=item.name,
                name_key=item.key,
                domain=item.domain,
                sources=item.sources,
                source_urls=item.source_urls,
                description=item.description,
                evidence=" | ".join(item.evidence)[:2_000],
                **scores,
                verdict=verdict,
                reason=reason,
                company_id=company_id,
                roles=item.roles,
            )
            uow.commit()

    def _record(
        self,
        campaign: Campaign,
        run_id: str | None,
        *,
        source: str,
        query: str,
        angle: str,
        pages: Sequence[str],
        found: int,
    ) -> None:
        """Remembered, so the next run takes a different angle; shown on the run's page."""
        with self.uow(self.workspace_id) as uow:
            uow.events.append(
                EntityType.WORKSPACE, self.workspace_id, "discovery_query", SYSTEM,
                {"query": query, "campaign": campaign.name, "campaign_id": campaign.id,
                 "run_id": run_id, "source": source,
                 "angle": angle, "pages": list(pages), "found": found},
            )  # fmt: skip
            uow.commit()


def domain_resolver(search: SearchProvider) -> Callable[[str], list[SiteCandidate]]:
    """The websites a search for a company's name finds, likeliest first
    (``intake.DomainResolver.candidates``)."""
    return DomainResolver(search).candidates
