"""Open roles found by web search (a job seeker's role-first discovery).

The search finds postings, the boards confirm them. From the person's wanted roles and places a
few searches are made (``MAX_SEARCHES`` at most, through the metered search, so each is counted
and cached): one aimed at the public job boards (Ashby, Greenhouse, Lever, Workable, Keka) and one
at companies' own careers pages. Each hit is then read once through the metered job board (the
public feed, or the careers page's links), and a role is kept only when the page or feed itself
lists it and it suits the person (``match_strength``). Nothing a search snippet says is believed.

- A board posting link names its board exactly (``job_boards.board_of``, never guessed from a
  name). The company is the board's: its name from the page title when that plausibly is the
  board's name, else the board's name spelled out; its website is found later, as for any company
  discovery names without one.
- A careers page link names the company by its own domain (job aggregators, social networks and
  platforms never count). The page's links give each role its own posting link.
- A hit whose role the feed or page does not list is dropped, as is a role that does not suit.
- Corporate track only: job sites we may not read (``job_boards.link_only_host``) are searched
  too. Nothing there is ever requested: the role is the search hit's title, linked to the hit,
  for the employers ``career_hosts.json`` names. Any other tenant is dropped.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import lru_cache
from itertools import zip_longest
from pathlib import Path
from urllib.parse import urlsplit

from outbound.domain.discovery import ROLE_SEARCH
from outbound.domain.domains import is_free_mail, is_platform, is_reserved, registrable_domain
from outbound.domain.enums import Track
from outbound.domain.job_boards import BoardRef, board_of, link_only_host, plausibly_theirs
from outbound.domain.job_roles import (
    Posting,
    Wish,
    build_roles,
    is_listing_title,
    match_strength,
    posting_link,
)
from outbound.logging import get_logger
from outbound.providers.adapters.hiring_boards import domain_for_board
from outbound.providers.errors import BudgetExceeded, ProviderError, VendorLimitReached
from outbound.providers.ports import (
    CompanyMention,
    JobBoard,
    JobPosting,
    SearchHit,
    SearchProvider,
    SourceQuery,
)

log = get_logger(__name__)

MAX_SEARCHES = 6  # web searches per run
MAX_ROLES_WANTED = 2  # wanted roles searched for
MAX_PLACES = 2  # places searched for (and "Remote" when wanted)
HITS_PER_SEARCH = 10
FEW_HITS = 3  # fewer than this from a search and the backup search is asked too
MAX_COMPANIES = 25  # companies whose board or page is read per run
MAX_KEPT_ROLES = 8  # roles kept per company
BOARD_SITES = (
    "site:jobs.ashbyhq.com",
    "site:boards.greenhouse.io",
    "site:job-boards.greenhouse.io",
    "site:jobs.lever.co",
    "site:apply.workable.com",
    "site:keka.com/careers",
)
# Link-only sites, searched on the corporate track alone and never read.
LINK_SITES = (
    "site:myworkdayjobs.com",
    "site:jobs.smartrecruiters.com",
    "site:oraclecloud.com",
    "site:darwinbox.in",
    "site:zohorecruit.in",
    "site:peoplestrong.com",
    "site:careers.wipro.com",
    "site:careers.hcltech.com",
    "site:careers.ey.com",
)
SEARCH_LINK = "search_link"  # a role's source: a search result, linked and never read
CAREER_HOSTS_FILE = Path(__file__).resolve().parent.parent / "data" / "career_hosts.json"
# Sites that list other companies' jobs: a hit there is not a company's own careers page.
AGGREGATORS = frozenset(
    {
        "linkedin.com", "indeed.com", "glassdoor.com", "glassdoor.co.in", "ziprecruiter.com",
        "monster.com", "naukri.com", "wellfound.com", "angel.co", "simplyhired.com", "dice.com",
        "builtin.com", "otta.com", "welcometothejungle.com", "workatastartup.com",
        "ycombinator.com", "remoteok.com", "remote.co", "weworkremotely.com", "flexjobs.com",
        "jooble.org", "talent.com", "careerbuilder.com", "foundit.in", "instahyre.com",
        "cutshort.io", "hirist.tech", "levels.fyi", "ashbyhq.com", "greenhouse.io", "lever.co",
        "workable.com", "keka.com", "smartrecruiters.com", "bamboohr.com", "recruitee.com",
        "teamtailor.com", "myworkdayjobs.com", "icims.com", "jobvite.com", "github.com",
        "medium.com", "reddit.com", "x.com", "twitter.com", "facebook.com", "youtube.com",
        "wikipedia.org", "news.ycombinator.com", "hnhiring.com",
    }
)  # fmt: skip
_DASHES = "\u2013\u2014\u00b7"  # en dash, em dash, middle dot
_SPLIT = re.compile(rf"\s+[-|{_DASHES}@]\s+|\s+at\s+", re.IGNORECASE)


@dataclass(frozen=True)
class Employer:
    name: str
    website: str


@lru_cache
def career_hosts(path: Path = CAREER_HOSTS_FILE) -> dict[str, Employer]:
    """``career_hosts.json`` by ``link_only_host`` key; a bad row is an error that names it."""
    out: dict[str, Employer] = {}
    for n, row in enumerate(json.loads(path.read_text())):
        host, name, website = (str(row.get(k) or "").strip() for k in ("host", "name", "website"))
        key = link_only_host(f"https://{host}")
        if key != host.lower() or key in out or not name or not registrable_domain(website):
            raise ValueError(f"career hosts row {n} ({host}) is not valid")
        out[key] = Employer(name, website.lower())
    return out


@dataclass
class _Company:
    """One company's confirmed roles, merged across hits."""

    name: str
    domain: str | None
    board: BoardRef | None
    page: str  # where the roles are listed
    roles: list[dict[str, object]] = field(default_factory=list)
    linked: bool = False  # roles come from search results alone (a link-only job site)
    # What the search results said about the postings: often the company's own "About us". The
    # screen needs it, since roles alone do not say what the company builds.
    said: list[str] = field(default_factory=list)


MAX_SAID = 600  # characters of search snippets kept as a company's description
# Words that say how a role is worked, not what it is: "Remote GenAI Architect" is searched as
# "GenAI Architect", with the place searched beside it.
_WORK_MODE = re.compile(
    r"\b(?:fully\s+)?(?:remote|hybrid|on-?site|in-?office|wfh|work from home)\b[\s,/-]*",
    re.IGNORECASE,
)


def searched_title(role: str) -> str:
    """A wanted role as it is searched: without work-mode words, which postings rarely put in
    the title itself."""
    return " ".join(_WORK_MODE.sub(" ", role).split()).strip(" ,/-") or role.strip()


def queries(wish: Wish, regions: tuple[str, ...], remote: bool) -> list[str]:
    """The searches for a person: each wanted role in each place, one aimed at the job boards
    and one at careers pages, the board searches first, deduped, at most ``MAX_SEARCHES``. The
    corporate track also searches the link-only sites, and takes the three kinds in turn so that
    each is asked within the limit."""
    roles = list(dict.fromkeys(searched_title(r) for r in wish.roles if r.strip()))
    roles = roles[:MAX_ROLES_WANTED]
    if not roles:  # no saved roles: the latest job on the résumé, else what they call themselves
        roles = [t for t in (*(j.title for j in wish.held[:1]), *wish.about[:1]) if t][:1]
    places = list(dict.fromkeys(p.strip() for p in regions if p.strip()))[:MAX_PLACES]
    if remote and "remote" not in {p.lower() for p in places}:
        places.append("Remote")
    places = places or [""]
    board_sites = " OR ".join(BOARD_SITES)
    board_queries: list[str] = []
    page_queries: list[str] = []
    link_queries: list[str] = []
    link_sites = " OR ".join(LINK_SITES)
    for role in roles:
        for place in places:
            where = f" {place}" if place else ""
            board_queries.append(f'"{role}"{where} ({board_sites})')
            page_queries.append(f'"{role}"{where} careers OR jobs "open positions" apply')
            if wish.track is Track.CORPORATE:
                link_queries.append(f'"{role}"{where} ({link_sites})')
    if link_queries:
        turns = zip_longest(board_queries, link_queries, page_queries)
        return list(dict.fromkeys(q for turn in turns for q in turn if q))[:MAX_SEARCHES]
    return list(dict.fromkeys([*board_queries, *page_queries]))[:MAX_SEARCHES]


def _pretty(slug: str) -> str:
    return " ".join(w.capitalize() for w in re.split(r"[-_.\s]+", slug) if w)


def _name_from(hit: SearchHit, board_name: str) -> str:
    """The company named in a posting's page title when it plausibly is the board's name
    ("Role at Acme", "Acme - Role", "Role @ Acme"), else the board's name spelled out."""
    for part in _SPLIT.split(hit.title):
        part = part.strip(" .-|")
        if part and plausibly_theirs(board_name, part, ""):
            return part[:120]
    return _pretty(board_name)


def _path(url: str) -> str:
    return urlsplit(url).path.rstrip("/").lower()


class RoleSearch:
    """``search`` and ``boards`` arrive behind the meter: every web search and every feed or
    page read is a ledger row, cached. ``wish`` is the person's, read when a run asks."""

    name = ROLE_SEARCH

    def __init__(
        self,
        search: SearchProvider,
        boards: JobBoard,
        wish: Callable[[], Wish],
        *,
        backup: SearchProvider | None = None,
    ) -> None:
        self._search = search
        self._backup = backup
        self._boards = boards
        self._wish = wish
        self._feeds: dict[str, list[JobPosting]] = {}

    def find(self, query: SourceQuery, *, limit: int) -> list[CompanyMention]:
        wish = self._wish()
        self._feeds = {}
        skip = {d.lower() for d in query.exclude_domains}
        hits: list[SearchHit] = []
        for text in queries(wish, query.regions, query.remote):
            hits += self._hits(text)
        companies: dict[str, _Company] = {}
        seen: set[str] = set()
        for hit in hits:
            if hit.url in seen:
                continue
            seen.add(hit.url)
            if len(companies) >= MAX_COMPANIES:
                break
            ref = board_of(hit.url)
            try:
                if site := link_only_host(hit.url):  # first: nothing there is ever read
                    if wish.track is Track.CORPORATE:
                        self._from_link(hit, site, wish, companies, skip)
                elif ref is not None:
                    self._from_board(hit, ref, wish, companies)
                else:
                    self._from_page(hit, wish, companies, skip)
            except BudgetExceeded:
                raise
            except ProviderError as error:
                log.info("role_search_unread", reason=str(error)[:200])
        found = [c for c in companies.values() if c.roles and (c.domain or "") not in skip]
        found.sort(key=lambda c: -len(c.roles))
        return [self._mention(c) for c in found[:limit]]

    def _hits(self, text: str) -> list[SearchHit]:
        """The search's hits, and the backup's when the search fails or finds too few."""
        found: list[SearchHit] = []
        try:
            found = self._search.search(text, max_results=HITS_PER_SEARCH)
        except VendorLimitReached:  # the search's account is used up: the run waits, unless
            if not (spare := self._backup_hits(text)):  # the backup answers
                raise
            return spare
        except BudgetExceeded:
            raise
        except ProviderError as error:
            log.warning("role_search_failed", reason=str(error)[:200])
        if len(found) >= FEW_HITS:
            return found
        return [*found, *self._backup_hits(text)]

    def _backup_hits(self, text: str) -> list[SearchHit]:
        if self._backup is None:
            return []
        try:  # an extra: its own failure or cap never stops a run
            return self._backup.search(text, max_results=HITS_PER_SEARCH)
        except ProviderError as error:
            log.warning("role_search_backup_failed", reason=str(error)[:200])
            return []

    # ----------------------------------------------------------------------- a board posting

    def _from_board(
        self, hit: SearchHit, ref: BoardRef, wish: Wish, companies: dict[str, _Company]
    ) -> None:
        key = f"{ref.vendor}:{ref.name.lower()}"
        known = companies.get(key)
        if known is not None and any(r["url"] == hit.url for r in known.roles):
            return
        if key not in self._feeds:  # each board once per run (and cached by the meter)
            self._feeds[key] = self._boards.postings(ref)
        postings = self._feeds[key]
        host = urlsplit(hit.url).hostname or ref.page_host
        roles = build_roles(
            [Posting(**p.model_dump()) for p in postings],
            wish,
            source="board",
            hosts=[ref.page_host, host],
            company_domain="",
        )
        roles = [r for r in roles if r["match"]]
        posting_hit = (
            len([s for s in urlsplit(hit.url).path.split("/") if s]) > 1 or "gh_jid" in hit.url
        )
        if posting_hit:  # the posting the search found must be in the feed
            listed = {_path(p.url) for p in postings if p.url}
            title = hit.title.casefold()
            if _path(hit.url) not in listed and not any(
                p.title.casefold() in title for p in postings if len(p.title) > 6
            ):
                return
        if not roles:
            return
        company = known or _Company(
            _name_from(hit, ref.name), domain_for_board(ref), ref, ref.page_url
        )
        company.roles = _merge(company.roles, roles)
        _note(company, hit)
        companies[key] = company

    # ----------------------------------------------------------------------- a link-only site

    def _from_link(
        self,
        hit: SearchHit,
        site: str,
        wish: Wish,
        companies: dict[str, _Company],
        skip: set[str],
    ) -> None:
        """A role from the hit's title alone. No request is made."""
        employer = career_hosts().get(site)
        if employer is None:
            return
        domain = registrable_domain(employer.website)
        if not domain or domain in skip or not _is_posting(hit.url):
            return
        title = next(
            (
                part
                for part in (p.strip(" .-|") for p in _SPLIT.split(hit.title))
                if 3 <= len(part) <= 120
                and not is_listing_title(part)
                and match_strength(part, wish) > 0
            ),
            "",
        )
        if not title:
            return
        built = [
            r
            for r in build_roles(
                [Posting(title, url=hit.url)],
                wish,
                source=SEARCH_LINK,
                hosts=[urlsplit(hit.url).hostname or ""],
                company_domain=domain,
            )
            if r["match"] and r["url"]
        ]
        if not built:
            return
        company = companies.get(domain) or _Company(
            employer.name, domain, None, hit.url, linked=True
        )
        company.roles = _merge(company.roles, built)
        _note(company, hit)
        companies[domain] = company

    # ----------------------------------------------------------------------- a careers page

    def _from_page(
        self, hit: SearchHit, wish: Wish, companies: dict[str, _Company], skip: set[str]
    ) -> None:
        host = urlsplit(hit.url).hostname or ""
        domain = registrable_domain(host)
        if (
            not domain
            or domain in AGGREGATORS
            or is_platform(domain)
            or is_free_mail(domain)
            or is_reserved(domain)
            or domain in skip
        ):
            return
        known = companies.get(domain)
        links = self._boards.careers_links(hit.url)  # metered and cached; guarded against SSRF
        pairs = [(link.text, link.url) for link in links]
        roles: list[Posting] = []
        for text, _url in pairs:
            title = " ".join(text.split())
            if not 3 <= len(title) <= 120 or match_strength(title, wish) == 0:
                continue
            link = posting_link(title, "", pairs, domain)
            if link:
                roles.append(Posting(title, url=link))
        if not roles:  # the page may itself be one posting: its title names the role
            for part in _SPLIT.split(hit.title):
                title = part.strip(" .-|")
                if 3 <= len(title) <= 120 and match_strength(title, wish) > 0:
                    own = urlsplit(hit.url).path.strip("/").lower()
                    if own not in {"", "jobs", "careers", "career"}:
                        roles.append(Posting(title, url=hit.url))
                    break
        built = [
            r
            for r in build_roles(roles, wish, source="page", hosts=[host], company_domain=domain)
            if r["match"] and r["url"]
        ]
        if not built:
            return
        company = known or _Company(_pretty(domain.split(".")[0]), domain, None, hit.url)
        company.roles = _merge(company.roles, built)
        company.linked = False
        _note(company, hit)
        companies[domain] = company

    @staticmethod
    def _mention(company: _Company) -> CompanyMention:
        roles = company.roles[:MAX_KEPT_ROLES]
        shown = "; ".join(str(r["title"]) for r in roles[:3])
        count = f"{len(roles)} matching open role{'s' if len(roles) != 1 else ''}, "
        if company.linked:
            how = "found by web search on the employer's job site (not read or confirmed)"
        else:
            how = f"confirmed on the company's own {'job board' if company.board else 'page'}"
        return CompanyMention(
            name=company.name,
            domain=company.domain,
            description=" … ".join(company.said)[:MAX_SAID],
            source=ROLE_SEARCH,
            source_url=company.page,
            evidence=f"{count}{how}, e.g. {shown}",
            roles=tuple(
                {**r, "board": company.board.to_json() if company.board else None} for r in roles
            ),
        )


def _is_posting(url: str) -> bool:
    """Whether a link-only address is one posting, not a site's list of them (by its path)."""
    parts = urlsplit(url)
    segments = [s.lower() for s in parts.path.split("/") if s]
    host = parts.hostname or ""
    if parts.scheme != "https" or not segments:
        return False
    if host.endswith(("myworkdayjobs.com", "myworkdaysite.com")):
        return "job" in segments[:-1] or "details" in segments[:-1]
    if host.endswith("smartrecruiters.com"):
        return len(segments) > 1
    return segments[-1] not in {"jobs", "careers", "career", "search", "openings", "home"}


def _note(company: _Company, hit: SearchHit) -> None:
    """Keep what a search result said, once, until there is enough to describe the company."""
    said = " ".join(hit.snippet.split())
    if said and said not in company.said and sum(map(len, company.said)) < MAX_SAID:
        company.said.append(said)


def _merge(old: list[dict[str, object]], new: list[dict[str, object]]) -> list[dict[str, object]]:
    """The roles of two hits at one company, once each (by posting link, else title and place)."""
    out = list(old)
    # A role kept without a link takes the posting link of the same title from the other hit.
    for i, kept in enumerate(out):
        if not kept.get("url"):
            title = str(kept.get("title") or "").casefold()
            twin = next(
                (r for r in new if r.get("url") and str(r.get("title") or "").casefold() == title),
                None,
            )
            if twin is not None:
                out[i] = {**kept, "url": twin["url"]}
    keys = {_role_key(r) for r in out}
    for role in new:
        if _role_key(role) not in keys:
            keys.add(_role_key(role))
            out.append(role)
    return out


def _role_key(role: dict[str, object]) -> str:
    return str(role.get("url") or f"{role.get('title')}|{role.get('place')}").lower()
