"""Research as a small LangGraph: fetch pages, let a supervisor pick workers, then score fit.

The graph is used as a stateless function: it takes what is known about one company and returns
what research found, with no checkpointer and no database access. Everything it spends goes
through the metered providers handed in, so each search and model call is cached, capped and
costed like any other.

    pages -> site -> (supervisor picks) -> legal | signals | persona -> fit

When the campaign has a brief, the site worker also checks its disqualifiers, and a discovered
lead the pages clearly rule out goes straight to ``fit`` (``after_site``): no news, legal,
signals or people searches are spent on it. ``fit`` then judges the company criterion by
criterion and scores it in plain code (``outbound.domain.qualification``).

The site worker runs first because it reads the company's own name, and the later workers
search with it: a discovered lead arrives with no name, and a search made with a page title
instead finds the wrong people.

The supervisor is plain code (``plan_workers``) so its routing rules are unit-tested.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Hashable, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime
from email.utils import parsedate_to_datetime
from functools import partial
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, ConfigDict, Field, field_validator

from outbound.domain.brief import Brief
from outbound.domain.directory import DirectoryPerson
from outbound.domain.domains import registrable_domain
from outbound.domain.enums import LegalEntityType, Track, WorkspaceKind
from outbound.domain.evidence import evidence_source, from_their_site
from outbound.domain.job_boards import BoardRef, find_board, workday_terms
from outbound.domain.job_roles import (
    MAX_CAREERS_PAGES,
    Posting,
    Wish,
    build_roles,
    match_strength,
    page_roles,
    roles_evidence,
)
from outbound.domain.names import (
    mentions_company,
    merges_another_name,
    read_profile_title,
    split_listed_name,
)
from outbound.domain.placement import (
    Placement,
    clean_title,
    common_word_employers,
    confirm_works_here,
    employer_named,
    is_company_entry,
    place_by_rules,
    profile_matches,
    role_from_snippet,
)
from outbound.domain.qualification import (
    Check,
    OpenRole,
    checks,
    denies,
    merge_rechecked,
    qualify,
)
from outbound.domain.ranking import is_decision_maker, is_role
from outbound.domain.site_pages import SEEKER_LEAD_WORDS, SELLER_LEAD_WORDS, pick_pages
from outbound.domain.vendor_words import source_words_in
from outbound.logging import get_logger
from outbound.metering.metered import public_data
from outbound.prompts import research as prompts
from outbound.prompts.tracks import seeker_for
from outbound.providers.adapters.hiring_boards import curated_boards
from outbound.providers.errors import BudgetExceeded, ProviderError
from outbound.providers.llm_json import ask_json as ask
from outbound.providers.ports import (
    CompanyRegistry,
    JobBoard,
    LlmClient,
    PageText,
    SearchHit,
    SearchProvider,
)
from outbound.stages.research.employment import Candidate, judge_people
from outbound.stages.research.facts import (
    CountryInference,
    best_registry_match,
    classify_legal_entity,
    find_incorporation_markers,
    infer_country,
)
from outbound.stages.research.linkedin import find_linkedin_many
from outbound.stages.together import together, together_tolerant

log = get_logger(__name__)

PAGE_PATHS = ("", "/about", "/team", "/news", "/contact")  # five URLs = one extract credit
# A job seeker reads the pages that say whether and for what an employer hires, not the news and
# contact pages. The home page and the team page stay, so the footer's address and the people
# are still read; the contact page's published address is the one thing not read.
SEEKER_PAGE_PATHS = ("", "/about", "/team", "/careers", "/jobs")
# Generous, so no page is cut short before the model reads it (one extract credit either way).
PAGE_CHARS = 12_000
TOTAL_CHARS = 40_000
TEAM_HINTS = (
    "team", "leadership", "people", "about", "management", "board", "founder", "executive",
)  # fmt: skip
# Links worth following from the front pages to find who runs the company, best first.
TEAM_LINK_WORDS = (
    "leadership", "management", "team", "executive", "board", "founder", "people", "about",
    "who-we-are", "our-story", "company",
)  # fmt: skip
MAX_TEAM_PAGES = 3  # one more extract request at most
# A lead whose fit is at least this (not "hot", which is above 75) has more of its site read:
# one more extract credit, facts for the writer only. The fit is never scored again.
DEEP_READ_MIN_FIT = 75
DEEP_PAGES = 5
MAX_DEEP_FACTS = 6
DEEP_FACT_CHARS = 300
LINKEDIN_LOOKUPS = 10  # one search each; the lead page's button covers the rest
MAX_PEOPLE = 25  # a guard against a page that lists a whole company; nobody real is dropped
# People placed at another company kept on the lead, so the page shows why without being
# crowded by lookalikes (a company called Maritime turns up dozens of Maritime CEOs).
MAX_NOT_HERE = 5
COMPANY_NEWS_DAYS = 180
MARKET_NEWS_DAYS = 90
MARKET_TERMS = "(regulation OR tender OR market OR funding OR acquisition)"
EXTRACTION_TEMPERATURE = 0.2  # reading facts out of text, not writing: no flourishes
MIN_TEAM_TEXT = 100  # less than this is a menu, not a team page


# --------------------------------------------------------------------------- input and output


@dataclass(frozen=True)
class ResearchInput:
    domain: str
    company_name: str
    country_code: str | None = None
    notes: str = ""
    icp: str = ""
    questions: tuple[str, ...] = ()
    target_titles: tuple[str, ...] = ()
    has_operator_contact: bool = False
    brief: Brief | None = None
    operator_chosen: bool = False  # typed, imported or referred: never ruled out early
    kind: WorkspaceKind = WorkspaceKind.SELLER  # a job seeker reads employers, not buyers
    wish: Wish = field(default_factory=Wish)  # a job seeker's roles, wants and skills (matching)
    # What the shared directory already holds (read before research spends anything): verified
    # people at this company, and a job board another run found.
    directory_people: tuple[DirectoryPerson, ...] = ()
    directory_board: BoardRef | None = None


@dataclass(frozen=True)
class Person:
    name: str
    title: str = ""
    linkedin_url: str | None = None
    source: str = "site"  # "site" or "search"
    # Whether they work at the company. A person the site names is placed; a search's find is
    # placed by rules, then by a model (see ``stages/research/employment.py``).
    placement: Placement = Placement.WORKS_HERE
    reason: str = ""
    evidence: str = ""  # what the search showed of them; read once, never saved


@dataclass(frozen=True)
class ResearchOutput:
    research: dict[str, Any]
    answers: dict[str, str]
    country_code: str | None
    legal_entity_type: LegalEntityType
    fit_score: int | None
    fit_reason: str | None
    people: tuple[Person, ...] = field(default=())
    company_name: str | None = None  # as the company's own pages call it
    matching_roles: int | None = None  # a job seeker's open roles that match; None: not read
    # A discovered lead its own pages rule out: research stopped after the site (``after_site``).
    ruled_out_by_site: bool = False
    people_from_directory: int = 0  # people the shared directory supplied
    people_search_skipped: bool = False  # the public search was not made: the directory had one


# --------------------------------------------------------------------------- what a model returns


class _Reply(BaseModel):
    model_config = ConfigDict(extra="ignore")


class _RuledOut(_Reply):
    id: str = ""
    evidence: str = ""


class _TeamMember(_Reply):
    name: str = ""
    title: str = ""
    linkedin_url: str = ""


class SiteFacts(_Reply):
    sector: str = ""
    company_name: str = ""
    summary: str = ""
    products: list[str] = Field(default_factory=list)
    news: list[str] = Field(default_factory=list)
    hooks: list[str] = Field(default_factory=list)
    ruled_out: list[_RuledOut] = Field(default_factory=list)
    people: list[_TeamMember] = Field(default_factory=list)  # from the team pages, same call


class _NewsPick(_Reply):
    n: int = 0
    detail: str = ""
    matters: str = ""


class NewsFacts(_Reply):
    company: list[_NewsPick] = Field(default_factory=list)
    market: list[_NewsPick] = Field(default_factory=list)


class _ClaimedRole(_Reply):
    title: str = ""
    place: str = ""
    remote: str = "unknown"


class SignalFacts(_Reply):
    answers: dict[str, str] = Field(default_factory=dict)
    hiring: str = ""
    tech: list[str] = Field(default_factory=list)
    # A job seeker's: the open roles the careers text lists (checked against the text in code).
    roles: list[_ClaimedRole] = Field(default_factory=list)


class _DeepFact(_Reply):
    fact: str = ""
    url: str = ""


class DeepFacts(_Reply):
    facts: list[_DeepFact] = Field(default_factory=list)


class NewsSignalFacts(NewsFacts, SignalFacts):
    """The news picks and the answers to the campaign's questions, from one call."""


class FitFacts(_Reply):
    score: int = Field(ge=0, le=100)
    reason: str = ""

    @field_validator("score", mode="before")
    @classmethod
    def _clamp(cls, value: object) -> object:
        if isinstance(value, (int, float)):
            return max(0, min(100, round(value)))
        return value


class _Answer(_Reply):
    id: str = ""
    verdict: str = ""
    evidence: str = ""
    source: str = ""


class _RuleAnswer(_Reply):
    id: str = ""
    is_: str = Field(default="", alias="is")

    model_config = ConfigDict(extra="ignore", populate_by_name=True)


class RuleCheckFacts(_Reply):
    answers: list[_RuleAnswer] = Field(default_factory=list)


class QualifyFacts(_Reply):
    criteria: list[_Answer] = Field(default_factory=list)
    why_now: str = ""
    risks: list[str] = Field(default_factory=list)


def confirm_rule_outs(
    llm: LlmClient,
    company: str,
    summary: str,
    rules: Sequence[tuple[str, str, str]],
    track: Track = Track.ENGINEERING,
) -> set[str]:
    """The ids among ``rules`` (id, rule, evidence) that the model confirms the company really
    is, from one short call for all of them. Anything but a clear "yes" is not confirmed, and a
    failed call or an unreadable answer confirms nothing: one unconfirmed answer must not drop a
    company. No rules, no call."""
    if not rules:
        return set()
    seeker_prompts = seeker_for(track)
    user = seeker_prompts.build_seeker_rule_check_user_prompt(company, summary, rules)
    try:
        reply = ask(
            llm,
            seeker_prompts.SEEKER_RULE_CHECK_SYSTEM_PROMPT,
            user,
            RuleCheckFacts,
            temperature=EXTRACTION_TEMPERATURE,
        )
    except BudgetExceeded:
        raise
    except ProviderError as error:
        log.warning("rule_outs_unconfirmed", rules=len(rules), reason=str(error)[:200])
        return set()
    asked = {i for i, _, _ in rules}
    return {a.id for a in reply.answers if a.id in asked and a.is_.strip().lower() == "yes"}


# --------------------------------------------------------------------------- the supervisor

SITE, LEGAL, SIGNALS, PERSONA, NEWS = "site", "legal", "signals", "persona", "news"


def plan_workers(inp: ResearchInput) -> list[str]:
    """Which workers run for this company. Deterministic, so every rule has a test."""
    workers = [SITE, NEWS]
    if inp.country_code in (None, "GB"):
        workers.append(LEGAL)
    if inp.questions:
        workers.append(SIGNALS)
    if not inp.has_operator_contact:
        workers.append(PERSONA)
    return workers


def _criteria(inp: ResearchInput) -> list[Check]:
    return checks(inp.brief) if inp.brief else []


def _rules(inp: ResearchInput) -> list[Check]:
    return [c for c in _criteria(inp) if c.kind == "disqualifier"]


def site_rulings(inp: ResearchInput, site: SiteFacts) -> dict[str, dict[str, str]]:
    """The brief's disqualifiers the site worker found met, as answers ``qualify`` reads;
    an id the brief does not have is ignored."""
    rules = {c.id: c.text for c in _rules(inp)}
    seeker = inp.kind is WorkspaceKind.JOB_SEEKER
    return {
        r.id: {"verdict": "met", "evidence": r.evidence.strip()}
        for r in site.ruled_out
        # A job seeker's evidence that denies the rule ("we do not sell hours") rules nothing out.
        if r.id in rules and not (seeker and denies(rules[r.id], r.evidence))
    }


def after_site(inp: ResearchInput, site: SiteFacts) -> list[str]:
    """The workers after the site: none but ``fit`` for a discovered lead its own pages rule
    out, else the planned ones. A lead the operator chose is always researched in full."""
    if not inp.operator_chosen and site_rulings(inp, site):
        return ["fit"]
    return [w for w in plan_workers(inp) if w != SITE] or ["fit"]


# --------------------------------------------------------------------------- state and helpers


class ResearchState(TypedDict, total=False):
    inp: ResearchInput
    page_text: dict[str, str]
    page_links: list[str]
    page_anchors: list[tuple[str, str]]  # (words, address) of each link, for a role's own page
    open_roles: list[dict[str, Any]]
    open_roles_board: dict[str, object] | None
    thin: bool
    site_facts: SiteFacts
    country_facts: tuple[str | None, str]
    country_suggestion: tuple[str, str]
    legal_facts: tuple[LegalEntityType, str]
    signal_facts: SignalFacts
    news_items: list[dict[str, str]]
    triggers: list[dict[str, str]]
    careers_hits: list[dict[str, str]]  # title, url, snippet of the careers search
    people_found: list[Person]
    people_search_skipped: bool
    fit_facts: FitFacts | None
    qualification: dict[str, Any]
    deep_text: dict[str, str]  # the extra pages of a strong lead, read after its fit is known
    answers: dict[str, Any]  # the linked answers behind `qualification`, for the re-check
    deep_facts: list[dict[str, str]]  # {"fact", "url"}: facts from them, for the writer only


def _joined(pages: dict[str, str], *, only: Sequence[str] = (), without: Sequence[str] = ()) -> str:
    parts: list[str] = []
    used = 0
    for url, text in pages.items():
        if only and not any(hint in url.lower() for hint in only):
            continue
        if without and any(hint in url.lower() for hint in without):
            continue
        chunk = text.strip()[:PAGE_CHARS]
        if used + len(chunk) > TOTAL_CHARS:
            chunk = chunk[: max(0, TOTAL_CHARS - used)]
        if chunk:
            parts.append(f"[{url}]\n{chunk}")
            used += len(chunk)
    return "\n\n".join(parts)


_ADDRESS = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9.-]+\.[A-Za-z]{2,})")


def published_addresses(pages: dict[str, str], domain: str) -> list[str]:
    """Addresses at the company's own domain that appear in the page text."""
    found: list[str] = []
    for text in pages.values():
        for match in _ADDRESS.finditer(text):
            address = match.group(0).lower()
            host = match.group(1).lower()
            own = host == domain or host.endswith("." + domain)  # not "notacme.com" for "acme.com"
            if own and address not in found:
                found.append(address)
    return found


def _company(state: ResearchState) -> str:
    """The name to search with: the one the site gave, else what was known before."""
    site = state.get("site_facts")
    return (site.company_name.strip() if site else "") or state["inp"].company_name


@dataclass(frozen=True)
class ResearchDeps:
    search: SearchProvider
    llm: LlmClient
    registry: CompanyRegistry | None = None
    job_board: JobBoard | None = None  # a job seeker's open roles from a public job board


# --------------------------------------------------------------------------- the graph


def build_research_graph(deps: ResearchDeps):  # type: ignore[no-untyped-def]
    """Compile the graph. Returns a LangGraph runnable taking ``{"inp": ResearchInput}``."""

    def pages_node(state: ResearchState) -> ResearchState:
        inp = state["inp"]
        paths = _fixed_paths(inp)
        urls = [f"https://{inp.domain}{path}" for path in paths]
        pages = deps.search.extract(urls, links=True)
        found = {page.url: page.text for page in pages if page.text.strip()}
        links = [link.url for page in pages for link in page.links]
        anchors = [(link.text, link.url) for page in pages for link in page.links]
        if found:
            # The fixed paths guess where a team page is; the site's own links say. Pages that
            # name who runs the company are read too, so the people are not just whoever the
            # home page mentions.
            more = team_links(pages, inp.domain, read=set(found))
            if more:
                try:
                    found |= {p.url: p.text for p in deps.search.extract(more) if p.text.strip()}
                except BudgetExceeded:
                    raise
                except ProviderError as error:
                    log.warning("team_pages_unread", reason=str(error)[:200])
            return {
                "page_text": found,
                "page_links": links,
                "page_anchors": anchors,
                "thin": False,
            }
        # The site could not be read: fall back to what a search says about the company.
        with public_data():
            hits = deps.search.search(f"{inp.company_name} {inp.domain}", max_results=5)
        snippets = {hit.url: f"{hit.title}. {hit.snippet}" for hit in hits if hit.snippet}
        return {"page_text": snippets, "thin": True}

    def supervisor(state: ResearchState) -> list[Hashable]:
        # The signals are answered inside the news node, in the same model call.
        workers = after_site(state["inp"], state.get("site_facts") or SiteFacts())
        return list[Hashable]([w for w in workers if w != SIGNALS] or ["fit"])

    def site_node(state: ResearchState) -> ResearchState:
        inp = state["inp"]
        # The team pages go in their own block, read in the same call for the people on them
        # (one model call instead of two), with their own length cap so none are cut short.
        # When the site could not be read the text is other sites' snippets: no people from it.
        team = (
            _joined(state["page_text"], only=TEAM_HINTS)
            if not state.get("thin") and not inp.has_operator_contact
            else ""
        )
        team = team if len(team) > MIN_TEAM_TEXT else ""
        site_builder = (
            seeker_for(inp.wish.track).build_seeker_site_user_prompt
            if inp.kind is WorkspaceKind.JOB_SEEKER
            else prompts.build_site_user_prompt
        )
        user = site_builder(
            inp.company_name,
            inp.domain,
            _joined(state["page_text"], without=TEAM_HINTS if team else ()),
            [f"{c.id}. {c.text}" for c in _rules(inp)],
            team=team,
        )
        site = ask(
            deps.llm,
            (
                seeker_for(inp.wish.track).SEEKER_SITE_SYSTEM_PROMPT
                if inp.kind is WorkspaceKind.JOB_SEEKER
                else prompts.SITE_SYSTEM_PROMPT
            ),
            user,
            SiteFacts,
            temperature=EXTRACTION_TEMPERATURE,
        )
        if inp.kind is WorkspaceKind.JOB_SEEKER:
            # The model may read a rule-out the wrong way round: ask once before it counts.
            met = site_rulings(inp, site)
            texts = {c.id: c.text for c in _rules(inp)}
            sure = confirm_rule_outs(
                deps.llm,
                site.company_name.strip() or inp.company_name,
                site.summary,
                [(i, texts[i], a["evidence"]) for i, a in met.items()],
                inp.wish.track,
            )
            site = site.model_copy(
                update={"ruled_out": [r for r in site.ruled_out if r.id in sure]}
            )
        return {"site_facts": site}

    def legal_node(state: ResearchState) -> ResearchState:
        inp = state["inp"]
        text = _joined(state["page_text"])
        if inp.country_code:
            known = CountryInference(inp.country_code, "given by the operator", strong=True)
        else:
            known = infer_country(inp.domain, text)
        update: ResearchState = {
            "country_facts": (known.code if known.strong else None, known.evidence)
        }
        if not known.strong and known.code:
            update["country_suggestion"] = (known.code, known.evidence)
        entity: tuple[LegalEntityType, str] = (LegalEntityType.UNKNOWN, "not checked")
        if known.code == "GB":  # also for a suggestion, so confirming it needs no second hold
            match = None
            name = _company(state)
            if deps.registry is not None:
                entries = deps.registry.search(name)
                match = best_registry_match(name, entries)
            markers = find_incorporation_markers(text, name, inp.domain)
            entity = classify_legal_entity(markers, match)
        update["legal_facts"] = entity
        return update

    def news_node(state: ResearchState) -> ResearchState:
        """Recent news and, when the campaign asks questions, the answers and the hiring and
        technology signals: the searches first, then one model call for all of it."""
        inp = state["inp"]
        name = _company(state)
        site = state.get("site_facts") or SiteFacts()
        seeker = inp.kind is WorkspaceKind.JOB_SEEKER
        # A job seeker always reads what the careers search says about hiring and technology.
        asks = bool(inp.questions) or seeker

        def company_news() -> list[SearchHit]:
            with public_data():
                found_news = deps.search.search(
                    f'"{name}"', max_results=8, topic="news", days=COMPANY_NEWS_DAYS
                )
            hits = _dated(found_news, COMPANY_NEWS_DAYS)
            # A news hit must use the company's whole name. The website's name alone is not enough
            # here: "Acme" matches every Acme in the news, and a wrong story is worse than none.
            return [h for h in hits if mentions_company(f"{h.title} {h.snippet}", name, "")]

        def market_news() -> list[SearchHit]:
            if not site.sector.strip():
                return []
            with public_data():
                market = deps.search.search(
                    f"{site.sector.strip()} {MARKET_TERMS}",
                    max_results=6,
                    topic="news",
                    days=MARKET_NEWS_DAYS,
                )
            return _dated(market, MARKET_NEWS_DAYS)

        def careers() -> list[SearchHit]:
            with public_data():
                return deps.search.search(
                    f"{name} {inp.domain} careers hiring technology", max_results=5
                )

        # The searches do not depend on each other, so they are made together.
        found = together_tolerant([company_news, market_news, *([careers] if asks else [])])
        company_hits: list[SearchHit] = []
        market_hits: list[SearchHit] = []
        if isinstance(found[0], ProviderError) or isinstance(found[1], ProviderError):
            # News makes the email better but is not worth failing the lead for.
            failed = found[0] if isinstance(found[0], ProviderError) else found[1]
            log.warning("news_search_failed", reason=str(failed)[:200])
        else:
            company_hits, market_hits = found[0], found[1]
        careers_hits: list[SearchHit] = []
        if asks:
            if isinstance(found[2], ProviderError):
                if inp.questions:
                    raise found[2]  # as before: the signals need this search
                log.warning("careers_search_failed", reason=str(found[2])[:200])
            else:
                careers_hits = found[2]
        if not asks and not company_hits and not market_hits:
            return {"news_items": [], "triggers": [], "careers_hits": []}
        company_list = _numbered(company_hits)
        market_list = _numbered(market_hits, start=len(company_hits) + 1)
        picked: NewsFacts
        if asks:
            picked = ask(
                deps.llm,
                (
                    seeker_for(inp.wish.track).SEEKER_NEWS_SIGNALS_SYSTEM_PROMPT
                    if seeker
                    else prompts.NEWS_SIGNALS_SYSTEM_PROMPT
                ),
                (
                    seeker_for(inp.wish.track).build_seeker_news_signals_user_prompt
                    if seeker
                    else prompts.build_news_signals_user_prompt
                )(
                    company=name,
                    sector=site.sector,
                    summary=site.summary,
                    company_hits=company_list,
                    market_hits=market_list,
                    questions=inp.questions,
                    pages=_joined(state["page_text"]),
                    search_snippets=_hit_lines(careers_hits),
                ),
                NewsSignalFacts,
                temperature=EXTRACTION_TEMPERATURE,
            )
        else:
            picked = ask(
                deps.llm,
                prompts.NEWS_SYSTEM_PROMPT,
                prompts.build_news_user_prompt(
                    name, site.sector, site.summary, company_list, market_list
                ),
                NewsFacts,
                temperature=EXTRACTION_TEMPERATURE,
            )
        everything = [*company_hits, *market_hits]  # numbering is continuous across both lists

        def items(picks: list[_NewsPick], allowed: range) -> list[dict[str, str]]:
            found: list[dict[str, str]] = []
            for pick in picks:
                if pick.n in allowed and pick.detail.strip():
                    hit = everything[pick.n - 1]
                    found.append(
                        {
                            "date": _iso_date(hit.published_date) or "",
                            "headline": hit.title.strip(),
                            "detail": " ".join(pick.detail.split()),
                            "matters": " ".join(pick.matters.split()),
                            "url": hit.url,
                        }
                    )
            return found

        company_range = range(1, len(company_hits) + 1)
        market_range = range(len(company_hits) + 1, len(everything) + 1)
        update: ResearchState = {
            "news_items": items(picked.company, company_range),
            "triggers": items(picked.market, market_range),
            "careers_hits": [
                {"title": h.title, "url": h.url, "snippet": h.snippet} for h in careers_hits
            ],
        }
        if isinstance(picked, NewsSignalFacts):
            update["signal_facts"] = SignalFacts(
                answers=picked.answers, hiring=picked.hiring, tech=picked.tech, roles=picked.roles
            )
        if seeker:
            update.update(open_roles_of(state, picked))
        return update

    def open_roles_of(state: ResearchState, picked: NewsFacts) -> ResearchState:
        """A job seeker's open roles: the company's own job board when a link names it, else the
        titles read off its careers text. Never a board that is only guessed from the name; the
        curated list (``hiring_boards.json``, ownership proven) is the last resort.
        When nothing was read (a feed that failed and no roles on the careers page, or no board
        and none on the page) there is no ``open_roles`` at all, so that nobody reads "no open
        roles" where the roles were never seen; only a board that was found is kept."""
        inp = state["inp"]
        board = find_board(
            inp.domain,
            page_links=state.get("page_links") or [],
            curated=curated_boards(),  # last: a link on their pages wins
        )
        if board is None and inp.directory_board is not None:
            board = inp.directory_board  # one a run for another customer found and proved
        stored = board.to_json() if board else None
        if board is not None and board.vendor == "workday":  # too big to read whole: search it
            board = replace(board, terms=workday_terms(inp.wish.roles))
        if board is not None and deps.job_board is not None:
            try:
                postings = deps.job_board.postings(board)
            except BudgetExceeded:
                raise
            except ProviderError as error:
                log.warning("open_roles_feed_failed", vendor=board.vendor, reason=str(error)[:200])
            else:
                roles = build_roles(
                    [Posting(**p.model_dump()) for p in postings],
                    inp.wish,
                    source="board",
                    hosts=[board.page_host],
                    company_domain=inp.domain,
                    listed_on=board.page_url,
                )
                log.info("open_roles_read", vendor=board.vendor, roles=len(roles))
                return {"open_roles": roles, "open_roles_board": stored}
        claimed = (
            [r.model_dump() for r in picked.roles] if isinstance(picked, NewsSignalFacts) else []
        )
        pages = {} if state.get("thin") else state.get("page_text") or {}
        links = list(state.get("page_anchors") or [])
        found = page_roles(claimed, pages, inp.wish, inp.domain, links=links)
        # Some careers pages draw their job cards so that the page reader loses the links; the
        # page itself, read directly, still has each role's own address.
        unlinked = list(dict.fromkeys(r["url"] for r in found if r["url"] in pages))
        if unlinked and deps.job_board is not None:
            for url in unlinked[:MAX_CAREERS_PAGES]:
                try:
                    links += [(x.text, x.url) for x in deps.job_board.careers_links(url)]
                except BudgetExceeded:
                    raise
                except ProviderError as error:
                    log.info("careers_links_unread", reason=str(error)[:200])
            found = page_roles(claimed, pages, inp.wish, inp.domain, links=links)
        if not found:
            return {"open_roles_board": stored} if stored else {}
        return {"open_roles": found, "open_roles_board": stored}

    def persona_node(state: ResearchState) -> ResearchState:
        inp = state["inp"]
        name = _company(state)
        people: list[Person] = []
        # The site call already read the team pages for their people (see ``site_node``); when
        # the site could not be read there are none, and only the public search below is used.
        if not state.get("thin"):
            listed = [
                (split_listed_name(m.name), m)
                for m in (state.get("site_facts") or SiteFacts()).people
            ]
            people = [
                Person(
                    who,
                    clean_title(m.title or aside, name, inp.domain) or "",
                    _own_profile(who, m.linkedin_url, m.title),
                )
                for (who, aside), m in listed
                if len(who.split()) >= 2 and not is_company_entry(who, name, inp.domain)
            ]
        seeker = inp.kind is WorkspaceKind.JOB_SEEKER

        def decides(candidates: Sequence[Person]) -> bool:
            return any(
                is_decision_maker(p.title, inp.target_titles, seeker=seeker, track=inp.wish.track)
                for p in candidates
            )

        site_decides = decides(people)
        people = _with_directory(people, inp.directory_people)
        # The directory's people count like the site's: when one of them is a decision-maker
        # (the same test the contacts step applies), the paid public search is not made.
        skipped = bool(inp.target_titles) and not site_decides and decides(people)
        # Nobody on the site or in the directory who can decide (or nobody at all): ask the
        # public search, which finds people by the campaign's job titles, and keep all lists.
        if inp.target_titles and not decides(people):
            people = [
                *people,
                *search_people(
                    deps.search,
                    name,
                    inp.domain,
                    inp.target_titles,
                    "" if state.get("thin") else _joined(state["page_text"]),
                    track=inp.wish.track,
                ),
            ]
        found = _judge(_unique(people)[:MAX_PEOPLE], deps.llm, name, inp.domain, state)
        found = _fewer_elsewhere(_unconfirm_merged_names(found))
        # People with no profile link are looked up a few names per search (a button on the
        # lead page looks again for anyone past the limit, or whose search found nothing).
        wanted = [
            p.name
            for p in found
            if not p.linkedin_url
            and p.placement is not Placement.NOT_HERE
            and p.source != "directory"
        ][:LINKEDIN_LOOKUPS]
        links = find_linkedin_many(deps.search, wanted, name, inp.domain) if wanted else {}
        found = [
            replace(p, linkedin_url=links[p.name]) if not p.linkedin_url and p.name in links else p
            for p in found
        ]
        return {"people_found": found, "people_search_skipped": skipped}

    def linked(state: ResearchState, answers: dict[str, Any]) -> dict[str, Any]:
        """Each answer's source made a real page that holds the evidence, or nothing."""
        pages = state["page_text"]
        domain = state["inp"].domain
        known = [*pages, *(n.get("url", "") for n in state.get("news_items") or [])]
        known += [t.get("url", "") for t in state.get("triggers") or []]
        known += [r.get("url", "") for r in state.get("open_roles") or []]
        known += [h.get("url", "") for h in state.get("careers_hits") or []]
        out: dict[str, Any] = {}
        for cid, a in answers.items():
            if not isinstance(a, dict):
                out[cid] = a
                continue
            ev, src = str(a.get("evidence") or ""), str(a.get("source") or "")
            url = evidence_source(src, ev, pages, known, domain)
            out[cid] = {
                **a,
                "source": url,
                "from_site": from_their_site(src, ev, pages, domain, url),
            }
        return out

    def ask_qualify(
        state: ResearchState,
        criteria: list[Check],
        early: dict[str, dict[str, str]],
        pages: dict[str, str] | None = None,
    ) -> tuple[QualifyFacts, dict[str, Any]]:
        inp = state["inp"]
        brief = inp.brief or Brief()
        signals = state.get("signal_facts") or SignalFacts()
        build_qualify = (
            seeker_for(inp.wish.track).build_seeker_qualify_user_prompt
            if inp.kind is WorkspaceKind.JOB_SEEKER
            else prompts.build_qualify_user_prompt
        )
        user = build_qualify(
            brief=brief.summary or inp.icp,
            criteria=[
                f"{c.id}. {c.text}" + (f" (counts {c.weight})" if c.weight > 1 else "")
                for c in criteria
            ],
            company=_company(state),
            research=_findings(state),
            notes=inp.notes,
            answers="\n".join(f"{q}: {a}" for q, a in signals.answers.items() if a),
            pages=_joined(pages if pages is not None else state["page_text"]),
            results="\n".join(
                f"- {h['title']} ({h['url']}): {h['snippet']}"
                for h in state.get("careers_hits") or []
            ),
        )
        reply = ask(
            deps.llm,
            (
                seeker_for(inp.wish.track).SEEKER_QUALIFY_SYSTEM_PROMPT
                if inp.kind is WorkspaceKind.JOB_SEEKER
                else prompts.QUALIFY_SYSTEM_PROMPT
            ),
            user,
            QualifyFacts,
            temperature=EXTRACTION_TEMPERATURE,
        )
        answers = {a.id: a.model_dump() for a in reply.criteria}
        if inp.kind is WorkspaceKind.JOB_SEEKER:
            answers = self_checked(state, criteria, answers, early)
        # A disqualifier the site saw stands even if this reply forgot it.
        answers.update({k: v for k, v in early.items() if k not in answers})
        return reply, answers

    def role_for(state: ResearchState) -> OpenRole | None:
        """A job seeker's best open role in their line of work (read before the fit)."""
        inp = state["inp"]
        if inp.kind is not WorkspaceKind.JOB_SEEKER:
            return None
        best: OpenRole | None = None
        for r in state.get("open_roles") or []:
            title = str(r.get("title") or "")
            strength = match_strength(title, inp.wish, str(r.get("team") or "")) if title else 0
            if strength >= 2 and (best is None or strength > best.strength):
                best = OpenRole(strength, title[:300], str(r.get("url") or ""))
        return best

    def qualify_node(state: ResearchState, criteria: list[Check]) -> ResearchState:
        inp = state["inp"]
        brief = inp.brief or Brief()
        site = state.get("site_facts") or SiteFacts()
        early = site_rulings(inp, site)
        kept: dict[str, Any] = {}
        if early and not inp.operator_chosen:
            # The pages already rule it out: no model call is worth making.
            result, why_now, risks = (
                qualify(brief, linked(state, early), inp.kind, role_for(state)),
                "",
                [],
            )
        else:
            reply, answers = ask_qualify(state, criteria, early)
            kept = linked(state, answers)
            result = qualify(brief, kept, inp.kind, role_for(state))
            why_now = " ".join(reply.why_now.split())
            risks = [" ".join(r.split()) for r in reply.risks if r.strip()]
        return {
            "answers": kept,
            "fit_facts": FitFacts(score=result.score, reason=result.reason),
            "qualification": source_words_in(
                {**result.to_json(), "why_now": why_now, "risks": risks}
            ),
        }

    def self_checked(
        state: ResearchState,
        criteria: list[Check],
        answers: dict[str, dict[str, Any]],
        early: dict[str, dict[str, str]],
    ) -> dict[str, dict[str, Any]]:
        """A job seeker's rule-outs the reply says are met, each confirmed with one more
        question; one not confirmed becomes unknown. Those the site gave were confirmed there."""
        texts = {c.id: c.text for c in criteria if c.kind == "disqualifier"}
        met = [
            (i, texts[i], str(a.get("evidence", "")))
            for i, a in answers.items()
            if i in texts
            and i not in early
            and a.get("verdict") == "met"
            and not denies(texts[i], str(a.get("evidence", "")))
        ]
        site = state.get("site_facts") or SiteFacts()
        track = state["inp"].wish.track
        sure = confirm_rule_outs(deps.llm, _company(state), site.summary, met, track)
        unsure = {i for i, _, _ in met} - sure
        return {i: {**a, "verdict": "unknown"} if i in unsure else a for i, a in answers.items()}

    def fit_node(state: ResearchState) -> ResearchState:
        inp = state["inp"]
        criteria = _criteria(inp)
        if criteria:
            return qualify_node(state, criteria)
        if not inp.icp:
            return {"fit_facts": None}
        site = state.get("site_facts") or SiteFacts()
        signals = state.get("signal_facts") or SignalFacts()
        answers = "\n".join(f"{q}: {a}" for q, a in signals.answers.items() if a)
        seeker = inp.kind is WorkspaceKind.JOB_SEEKER
        if seeker:  # the open roles are evidence here too, as in the qualification
            user = seeker_for(inp.wish.track).build_seeker_fit_user_prompt(
                inp.icp, _company(state), site.summary, site.products, inp.notes, answers,
                roles_evidence(state.get("open_roles")),
            )  # fmt: skip
        else:
            user = prompts.build_fit_user_prompt(
                inp.icp, _company(state), site.summary, site.products, inp.notes, answers
            )
        return {
            "fit_facts": ask(
                deps.llm,
                seeker_for(inp.wish.track).SEEKER_FIT_SYSTEM_PROMPT
                if seeker
                else prompts.FIT_SYSTEM_PROMPT,
                user,
                FitFacts,
                temperature=EXTRACTION_TEMPERATURE,
            )
        }

    def deep_node(state: ResearchState) -> ResearchState:
        """More of a strong lead's own site (customers, case studies, pricing, product, news; a
        job seeker's careers, engineering, blog), read once the fit is known. The facts join the
        hooks the writer reads; the fit is then checked once more against them (`recheck`)."""
        inp = state["inp"]
        seeker = inp.kind is WorkspaceKind.JOB_SEEKER
        read = state.get("page_text") or {}
        picked = pick_pages(
            state.get("page_anchors") or [],
            inp.domain,
            SEEKER_LEAD_WORDS if seeker else SELLER_LEAD_WORDS,
            DEEP_PAGES,
            exclude=[*read, *(f"https://{inp.domain}{p}" for p in _fixed_paths(inp))],
            allow_careers=seeker,
        )
        if not picked or state.get("thin"):
            return {}
        try:
            extra = {p.url: p.text for p in deps.search.extract(picked) if p.text.strip()}
        except BudgetExceeded:
            raise
        except ProviderError as error:
            log.warning("deep_pages_unread", reason=str(error)[:200])
            return {}
        if not extra:
            return {}
        site = state.get("site_facts") or SiteFacts()
        reply = ask(
            deps.llm,
            prompts.DEEP_SEEKER_SYSTEM_PROMPT if seeker else prompts.DEEP_SYSTEM_PROMPT,
            prompts.build_deep_user_prompt(
                _company(state), inp.domain, [*site.hooks, *site.news], _joined(extra)
            ),
            DeepFacts,
            temperature=EXTRACTION_TEMPERATURE,
        )
        facts = [
            {"fact": f.fact.strip()[:DEEP_FACT_CHARS], "url": f.url.strip()}
            for f in reply.facts
            if f.fact.strip() and f.url.strip() in extra  # only what a page we read says
        ][:MAX_DEEP_FACTS]
        return {"deep_text": extra, "deep_facts": facts, **recheck(state, extra)}

    def recheck(state: ResearchState, extra: dict[str, str]) -> ResearchState:
        """The fit criteria asked once more over every page read, the deep ones first; only an
        answer that cites a page read changes (`merge_rechecked`), then the score is worked out
        again in code. Once per run: nothing here leads back to the deep read."""
        inp = state["inp"]
        criteria = _criteria(inp)
        first = state.get("answers")
        if not criteria or not first or not state.get("qualification"):
            return {}
        pages = {**extra, **state["page_text"]}
        wider: ResearchState = {**state, "page_text": pages}
        try:
            _, answers = ask_qualify(wider, criteria, {}, pages)
        except BudgetExceeded:
            raise
        except ProviderError as error:
            log.warning("recheck_failed", reason=str(error)[:200])
            return {}
        merged, changed = merge_rechecked(first, linked(wider, answers), set(pages))
        before = state["qualification"]
        result = qualify(inp.brief or Brief(), merged, inp.kind, role_for(state))
        qualification = source_words_in(
            {
                **before,
                **result.to_json(),
                "recheck": {
                    "pages": sorted(extra),
                    "score_before": before.get("score"),
                    "changed": changed,
                },
            }
        )
        return {
            "answers": merged,
            "fit_facts": FitFacts(score=result.score, reason=result.reason),
            "qualification": qualification,
        }

    def deepens(state: ResearchState) -> str:
        fit = state.get("fit_facts")
        return "deep" if fit is not None and fit.score >= DEEP_READ_MIN_FIT else END

    graph = StateGraph(ResearchState)
    graph.add_node("pages", pages_node)
    graph.add_node(SITE, site_node)
    graph.add_node(LEGAL, legal_node)
    graph.add_node(NEWS, news_node)
    graph.add_node(PERSONA, persona_node)
    graph.add_node("fit", fit_node)
    graph.add_edge(START, "pages")
    graph.add_edge("pages", SITE)
    graph.add_conditional_edges(
        SITE, supervisor, {name: name for name in (LEGAL, PERSONA, NEWS, "fit")}
    )
    for worker in (LEGAL, PERSONA, NEWS):
        graph.add_edge(worker, "fit")
    graph.add_node("deep", deep_node)
    graph.add_conditional_edges("fit", deepens, {"deep": "deep", END: END})
    graph.add_edge("deep", END)
    return graph.compile()


def _fixed_paths(inp: ResearchInput) -> tuple[str, ...]:
    return SEEKER_PAGE_PATHS if inp.kind is WorkspaceKind.JOB_SEEKER else PAGE_PATHS


def team_links(pages: Sequence[PageText], domain: str, *, read: Collection[str]) -> list[str]:
    """Links on the pages read that lead to the company's own team, leadership or about pages
    and have not been read: same website, a path or words that say so, best match first, at
    most ``MAX_TEAM_PAGES``."""
    own = registrable_domain(domain)
    seen = {u.rstrip("/").lower() for u in read}
    scored: dict[str, int] = {}
    for page in pages:
        for link in page.links:
            url = link.url.split("#")[0].split("?")[0].rstrip("/")
            if not url or url.lower() in seen or registrable_domain(url) != own:
                continue
            path = url.split("://", 1)[-1].partition("/")[2].lower()
            if not path or path.count("/") > 2 or path.rsplit(".", 1)[-1] in _NOT_PAGES:
                continue
            words = f"{path} {link.text.lower()}"
            hits = [i for i, w in enumerate(TEAM_LINK_WORDS) if w in words]
            if hits:
                scored.setdefault(url, min(hits))
    return sorted(scored, key=lambda u: (scored[u], u))[:MAX_TEAM_PAGES]


_NOT_PAGES = frozenset({"pdf", "jpg", "jpeg", "png", "gif", "svg", "zip", "mp4", "xml"})


def search_people(
    search: SearchProvider,
    company_name: str,
    domain: str,
    target_titles: Sequence[str],
    site_text: str = "",
    *,
    track: Track = Track.ENGINEERING,
) -> list[Person]:
    """People found by a public search on LinkedIn profile titles; profiles are never fetched.

    Each is placed by rules (``place_by_rules``): works here, not here, or unsure. A person who
    only shares the company's name, or one word of it ("Grid", "Energy", "Golf"), is not placed
    at the company. Nobody is dropped, so a rerun does not find them again as new.
    """
    roles = [t for t in target_titles if is_role(t, track)][:4]  # "BESS integrators" finds nobody
    queries = []  # two searches at most, two titles each
    for start in range(0, len(roles), 2):
        titles = " OR ".join(f'"{t}"' for t in roles[start : start + 2])
        queries.append(f'site:linkedin.com/in "{company_name}" ({titles})')
    hits: list[SearchHit] = []
    for found in together([partial(search.search, q, max_results=10) for q in queries]):
        hits += found
    people: list[Person] = []
    elsewhere: list[str] = []  # each person's longer employer holding the company's word
    for hit in hits:
        if "linkedin.com/in/" not in hit.url:
            continue
        name, title, employer = read_profile_title(hit.title)
        if len(name.split()) < 2 or is_company_entry(name, company_name, domain):
            continue
        placed = place_by_rules(
            name=name,
            headline=title,
            employer=employer,
            snippet=hit.snippet,
            company=company_name,
            domain=domain,
            site_text=site_text,
        )
        url = hit.url.split("?")[0].split("#")[0].rstrip("/")
        evidence = f"{hit.title.strip()} | {hit.snippet.strip()}"
        elsewhere.append(employer_named(title, employer, company_name, domain))
        tidy = clean_title(title, company_name, domain) or ""
        if not tidy and placed.placement is Placement.WORKS_HERE:
            # A two-part title ("Jane Doe - Rindler") gives no role: take the searched role
            # only where the snippet itself says it for them at this company.
            tidy = role_from_snippet(hit.snippet, name, roles, company_name, domain)
        # A profile whose address is another person's (or an occupation theirs is not) is kept
        # off the lead; the person stays, without a link.
        link = url if profile_matches(name, url, tidy or title) else None
        people.append(Person(name, tidy, link, "search", placed.placement, placed.reason, evidence))
    # Many different companies sharing the word: the word is common, and each of them is
    # another company, whatever the model would say (``common_word_employers``).
    common = common_word_employers(elsewhere)
    return [
        replace(
            person,
            placement=Placement.NOT_HERE,
            reason=f"their profile says they work at {other}: many companies share the name",
        )
        if other in common and person.placement is not Placement.WORKS_HERE
        else person
        for person, other in zip(people, elsewhere, strict=True)
    ]


def _own_profile(name: str, url: str, title: str) -> str | None:
    """A profile address from the site, only when it plausibly is this person's."""
    link = (url or "").strip()
    return link if link and profile_matches(name, link, title) else None


def _unconfirm_merged_names(people: list[Person]) -> list[Person]:
    """A search-found name that runs another found person's name into more words ("Alan West
    Amit Abram" beside "Amit Abram") is not proven to be anyone: it becomes unconfirmed, so no
    address is searched and no note written unless the operator confirms. Not split, not
    dropped, and a person the site lists is left as it is."""
    return [
        replace(
            p,
            placement=Placement.UNSURE,
            reason="the name runs two people's names together, so who this is is not clear",
        )
        if p.source == "search"
        and p.placement is not Placement.NOT_HERE
        and merges_another_name(p.name, (o.name for o in people if o is not p))
        else p
        for p in people
    ]


def _fewer_elsewhere(people: list[Person]) -> list[Person]:
    """Everyone who may work here, and at most ``MAX_NOT_HERE`` of those placed elsewhere."""
    kept: list[Person] = []
    elsewhere = 0
    for person in people:
        if person.placement is Placement.NOT_HERE:
            elsewhere += 1
            if elsewhere > MAX_NOT_HERE:
                continue
        kept.append(person)
    return kept


def _iso_date(value: str | None) -> str | None:
    """A vendor's date ("2026-10-18", "Sun, 18 Oct 2026 09:00:00 GMT", ...) as YYYY-MM-DD."""
    text = (value or "").strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).date().isoformat()
    except ValueError:
        pass
    try:
        return parsedate_to_datetime(text).date().isoformat()
    except (TypeError, ValueError):
        return None


def _dated(hits: Sequence[SearchHit], days: int) -> list[SearchHit]:
    """Only hits with a date that is within the window (not undated, not in the future)."""
    today = datetime.now(UTC).date()
    kept: list[SearchHit] = []
    for hit in hits:
        iso = _iso_date(hit.published_date)
        if iso is None:
            continue
        age = (today - date.fromisoformat(iso)).days
        if 0 <= age <= days + 1:
            kept.append(hit)
    return kept


def _hit_lines(hits: Sequence[SearchHit]) -> str:
    """Search results as the models read them, each with the address it came from."""
    return "\n".join(f"- {h.title} ({h.url}): {h.snippet}" for h in hits)


def _numbered(hits: Sequence[SearchHit], *, start: int = 1) -> str:
    return "\n".join(
        f"{i}. [{_iso_date(h.published_date)}] {h.title.strip()}: {h.snippet.strip()[:300]}"
        for i, h in enumerate(hits, start=start)
    )


def _findings(state: ResearchState) -> str:
    """What the workers found, as the qualifier reads it, with each news item's source."""
    site = state.get("site_facts") or SiteFacts()
    signals = state.get("signal_facts") or SignalFacts()
    lines = [
        f"Sector: {site.sector}",
        f"Summary: {site.summary}",
        "Products: " + "; ".join(site.products),
        "Hiring: " + signals.hiring,
        "Technology: " + "; ".join(signals.tech),
    ]
    roles = state.get("open_roles")
    if roles is not None:  # a job seeker's: real postings are evidence; their absence is not
        listed = roles_evidence(roles)
        lines.append(
            "Open roles the company lists:\n" + listed
            if listed
            else "Open roles the company lists: none found (never a reason to rule it out)"
        )
    for kind, key in (("News", "news_items"), ("Market news", "triggers")):
        for item in state.get(key) or []:  # type: ignore[attr-defined]
            lines.append(f"{kind} ({item['date']}, {item['url']}): {item['detail']}")
    return "\n".join(line for line in lines if not line.endswith(": "))


def _judge(
    people: list[Person], llm: LlmClient, company: str, domain: str, state: ResearchState
) -> list[Person]:
    """Settle the people the rules left unsure, with one model call for all of them."""
    open_ = [i for i, p in enumerate(people) if p.placement is Placement.UNSURE]
    if not open_:
        return people
    site = state.get("site_facts")
    verdicts = judge_people(
        llm,
        company,
        domain,
        site.summary if site else "",
        [Candidate(people[i].name, people[i].evidence) for i in open_],
    )
    settled = list(people)
    for i, (placement, reason) in zip(open_, verdicts, strict=True):
        placement, reason = confirm_works_here(
            placement,
            reason,
            name=people[i].name,
            headline=people[i].title,
            evidence=people[i].evidence,
            company=company,
            domain=domain,
        )
        settled[i] = replace(people[i], placement=placement, reason=reason)
    return settled


def _with_directory(people: list[Person], directory: Sequence[DirectoryPerson]) -> list[Person]:
    """The people the site named, then the directory's. Someone in both stays the site's entry
    (its title is the current one), gaining the directory's profile link if the site gave none."""
    merged = list(people)
    for held in directory:
        at = next(
            (i for i, p in enumerate(merged) if p.name.lower() == held.full_name.lower()), None
        )
        if at is None:
            merged.append(Person(held.full_name, held.title or "", held.linkedin_url, "directory"))
        elif not merged[at].linkedin_url and held.linkedin_url:
            merged[at] = replace(merged[at], linkedin_url=held.linkedin_url)
    return merged


def _unique(people: Sequence[Person]) -> list[Person]:
    seen: set[str] = set()
    unique: list[Person] = []
    for person in people:
        key = person.name.lower()
        if key not in seen:
            seen.add(key)
            unique.append(person)
    return unique


def run_research(graph: Any, inp: ResearchInput) -> ResearchOutput:
    state: ResearchState = graph.invoke({"inp": inp})
    site = state.get("site_facts") or SiteFacts()
    signals = state.get("signal_facts") or SignalFacts()
    country, country_evidence = state.get("country_facts") or (inp.country_code, "")
    entity, entity_evidence = state.get("legal_facts") or (LegalEntityType.UNKNOWN, "not checked")
    fit = state.get("fit_facts")
    suggestion = state.get("country_suggestion")
    seeker_roles = state.get("open_roles") if inp.kind is WorkspaceKind.JOB_SEEKER else None
    people = tuple(state.get("people_found") or ())
    deep_text = state.get("deep_text") or {}
    deep_facts = state.get("deep_facts") or []
    return ResearchOutput(
        research=source_words_in(
            {
                "summary": site.summary,
                "products": site.products,
                "news": site.news,
                "news_items": state.get("news_items") or [],
                "triggers": state.get("triggers") or [],
                "sector": site.sector.strip(),
                "hooks": [*site.hooks, *(f["fact"] for f in deep_facts)],
                "hiring": signals.hiring,
                "tech": signals.tech,
                "pages": sorted({*(state.get("page_text") or {}), *deep_text}),
                **(
                    {"deep_read": {"pages": sorted(deep_text), "facts": deep_facts}}
                    if deep_text
                    else {}
                ),
                "site_emails": published_addresses(state.get("page_text") or {}, inp.domain),
                "thin": bool(state.get("thin")),
                "country_evidence": country_evidence,
                "country_suggestion": (
                    {"code": suggestion[0], "evidence": suggestion[1]} if suggestion else None
                ),
                "legal_evidence": entity_evidence,
                "workers": [SITE, *(w for w in after_site(inp, site) if w != "fit")],
                **({"qualification": q} if (q := state.get("qualification")) else {}),
                **(
                    {
                        "open_roles": seeker_roles,
                        "open_roles_read_at": datetime.now(UTC).isoformat(),
                        "open_roles_board": state.get("open_roles_board"),
                    }
                    if seeker_roles is not None
                    else {"open_roles_board": board}
                    if (board := state.get("open_roles_board"))
                    and inp.kind is WorkspaceKind.JOB_SEEKER
                    else {}
                ),
            }
        ),
        answers=source_words_in(signals.answers),
        country_code=country,
        legal_entity_type=entity,
        fit_score=fit.score if fit else None,
        fit_reason=fit.reason if fit else None,
        people=people,
        company_name=(site.company_name.strip() or None),
        ruled_out_by_site=not inp.operator_chosen and bool(site_rulings(inp, site)),
        people_from_directory=sum(p.source == "directory" for p in people),
        people_search_skipped=bool(state.get("people_search_skipped")),
        matching_roles=(
            sum(1 for r in seeker_roles if r.get("match")) if seeker_roles is not None else None
        ),
    )
