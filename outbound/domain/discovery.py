"""Where to look for new companies, and how to tell what was found before (no I/O).

Discovery asks several sources (``plan_sources``): start-up directories when the brief is
after start-ups, the UK register for a UK brief with industry codes, lookalike search, and
pages that list many companies, found by web search. Sources whose leads qualify more often
are asked first and for more (``share``). When no model plans
the searches for such pages, they come from the brief's own words (``article_queries``). They
are compared by their words (``normal``, ``clean``) so no run repeats an earlier one, and a
company is recognised across sources by its name without its legal suffix (``name_key``).
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from outbound.domain.brief import Brief, CompanyType
from outbound.domain.domains import is_free_mail, is_platform, registrable_domain
from outbound.domain.enums import CompanyStatus, Track, WorkspaceKind
from outbound.domain.names import company_tokens, domain_label
from outbound.domain.ranking import seniority_of

MAX_QUERY_WORDS = 30
MIN_NAME_LETTERS = 3  # a shorter name is too common to match a domain by


def normal(query: str) -> str:
    """A query as compared: lower case, words only, so spacing and punctuation do not matter."""
    return " ".join(re.findall(r"[a-z0-9]+", query.lower()))


def clean(queries: Iterable[object], *, used: Iterable[str], limit: int) -> list[str]:
    """The usable, new queries from a list a model wrote: strings, not empty, not too long, not
    one already run (or repeated within the list), at most ``limit`` of them."""
    seen = {normal(q) for q in used}
    out: list[str] = []
    for item in queries:
        if not isinstance(item, str):
            continue
        text = " ".join(item.split())
        key = normal(text)
        if not key or len(key.split()) > MAX_QUERY_WORDS or key in seen:
            continue
        seen.add(key)
        out.append(text)
        if len(out) >= limit:
            break
    return out


def regions(profile: Mapping[str, Any]) -> list[str]:
    """Where the sender says it sells, as separate places (``"UK, US and Germany"``)."""
    raw = str(profile.get("geographic_focus") or "")
    return [p.strip(" .") for p in re.split(r",|;|/|\band\b", raw) if p.strip(" .")]


# --------------------------------------------------------------------------- sources

YC = "yc_directory"  # the public Y Combinator company directory
TECHEU = "techeu"  # the Tech.eu Funding Explorer: European start-ups by funding round
ROLE_SEARCH = "role_search"  # open roles found by web search, confirmed on the board (job seekers)
HN_HIRING = "hn_hiring"  # the monthly Hacker News "Who is hiring?" thread (job seekers only)
HIRING_BOARDS = "hiring_boards"  # a curated list of companies' public job boards (job seekers only)
CH = "companies_house"  # the UK register, searched by industry (SIC) code
EXA = "exa"  # neural company search and lookalikes of example customers
ARTICLES = "articles"  # lists, rankings and round-ups found by web search, read by a model
# Structured indexes first: cheaper, and their data is cleaner.
SOURCE_ORDER = (ROLE_SEARCH, YC, HN_HIRING, HIRING_BOARDS, TECHEU, CH, EXA, ARTICLES)
# A source as a customer reads it: never its name (ADR 0057), only what kind of place it was.
SOURCE_NAMES = {
    YC: "a list of startups",
    ROLE_SEARCH: "a search of open roles",
    HN_HIRING: "a list of companies hiring",
    HIRING_BOARDS: "a company job board",
    TECHEU: "a list of funded startups",
    CH: "a company register",
    EXA: "a web search",
    ARTICLES: "a list found on the web",
}


def sources_found_in(sources: Sequence[str]) -> str:
    """ "a list of startups and a company register": where a company was found."""
    names = [SOURCE_NAMES.get(s, s) for s in sources] or ["a search"]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


STARTUP_SOURCES = frozenset({YC, TECHEU})
# Not asked on the corporate track: indexes of start-ups (unless chosen) and of engineering jobs.
NOT_CORPORATE_SOURCES = STARTUP_SOURCES | {HN_HIRING}
# Sources of companies that are hiring: asked for a job seeker only, whatever the brief says.
SEEKER_SOURCES = frozenset({ROLE_SEARCH, HN_HIRING, HIRING_BOARDS})
# Asked first for a job seeker and in full, whatever its record: role-first discovery is the
# owner's choice (decision 74), and its record once suffered from a screening fault (R-77).
PINNED = (ROLE_SEARCH,)
UK_PLACES = frozenset(
    {"uk", "gb", "united kingdom", "great britain", "britain", "england", "scotland", "wales",
     "northern ireland"}
)  # fmt: skip
# Europe as a brief may name it: the whole, its parts, and its countries (the UK among them).
EUROPE_PLACES = UK_PLACES | frozenset(
    {"europe", "eu", "european union", "emea", "nordics", "nordic", "scandinavia", "dach",
     "benelux", "baltics", "cee", "central europe", "eastern europe", "western europe",
     "northern europe", "southern europe", "austria", "belgium", "bulgaria", "croatia", "cyprus",
     "czech republic", "czechia", "denmark", "estonia", "finland", "france", "germany", "greece",
     "hungary", "iceland", "ireland", "italy", "latvia", "lithuania", "luxembourg", "malta",
     "netherlands", "holland", "norway", "poland", "portugal", "romania", "serbia", "slovakia",
     "slovenia", "spain", "sweden", "switzerland", "ukraine"}
)  # fmt: skip
# A lead past the fit gate, whatever became of it after.
QUALIFIED = frozenset(
    {CompanyStatus.QUALIFIED, CompanyStatus.CONTACTS_FOUND, CompanyStatus.EMAIL_READY,
     CompanyStatus.COPY_READY, CompanyStatus.APPROVED, CompanyStatus.REJECTED,
     CompanyStatus.IN_SEQUENCE, CompanyStatus.REPLIED, CompanyStatus.COMPLETED}
)  # fmt: skip
YIELD_DAYS = 90  # how far back a source's record counts
MIN_HISTORY = 10  # candidates a source must have found before its yield counts
MIN_SHARE, MAX_SHARE = 0.5, 2.0


@dataclass(frozen=True)
class SourceYield:
    """What one source found for a workspace, and how many of those leads qualified."""

    found: int  # companies it named (screened or not)
    qualified: int  # of those, leads that passed the fit gate
    leads: int = 0  # of those, how many became leads

    @property
    def rate(self) -> float:
        return self.qualified / self.found if self.found else 0.0


INDIA_CITIES = frozenset(
    {"bengaluru", "bangalore", "hyderabad", "pune", "mumbai", "delhi", "chennai", "new delhi",
     "gurugram", "gurgaon", "noida", "kolkata", "ahmedabad", "delhi ncr"}
)  # fmt: skip


def with_india(regions: Iterable[str]) -> tuple[str, ...]:
    """A job seeker's regions with "India" added when one of its main cities is named (the city
    stays), so the sources and searches that know India find the city's employers. Pure: a
    seller's regions are never passed through it."""
    places = tuple(regions)
    named = any(_place(p) in INDIA_CITIES for p in places)
    if named and not any(_place(p) in {"india", "bharat"} for p in places):
        return (*places, "India")
    return places


MAX_RUN_PLACES = 8  # places one run may be pointed at
REMOTE = "Remote"


def run_places(places: Iterable[str]) -> tuple[str, ...]:
    """The places a person chose for one run, tidied: spaces collapsed, each once (case
    ignored), "Remote" spelled one way, at most ``MAX_RUN_PLACES``."""
    out: dict[str, str] = {}
    for place in places:
        tidy = " ".join(str(place).split())[:80]
        if tidy:
            out.setdefault(tidy.casefold(), REMOTE if tidy.casefold() == "remote" else tidy)
    return tuple(out.values())[:MAX_RUN_PLACES]


def for_places(brief: Brief, places: Iterable[str]) -> Brief:
    """The brief as one run looks: only the places a person chose for it ("Remote" among them
    asks for remote roles), else the brief as it is. Only the run changes; the brief is kept."""
    chosen = run_places(places)
    if not chosen:
        return brief
    return replace(brief, regions=chosen, remote=REMOTE in chosen)


def places_to_offer(brief: Brief) -> list[str]:
    """The places a run may be pointed at: the brief's own, and Remote when it wants remote."""
    offered = list(run_places(brief.regions))
    if brief.remote and REMOTE not in offered:
        offered.append(REMOTE)
    return offered


def _place(place: str) -> str:
    return re.sub(r"^the ", "", place.strip().lower())


def is_uk(places: Iterable[str]) -> bool:
    return any(_place(p) in UK_PLACES for p in places)


def is_europe(places: Iterable[str]) -> bool:
    """Whether a brief's regions take in Europe or a European country (the UK included)."""
    return any(_place(p) in EUROPE_PLACES for p in places)


def _rates(yields: Mapping[str, SourceYield]) -> dict[str, float]:
    return {name: y.rate for name, y in yields.items() if y.found >= MIN_HISTORY}


def plan_sources(
    brief: Brief,
    *,
    available: Iterable[str],
    yields: Mapping[str, SourceYield] | None = None,
    kind: WorkspaceKind = WorkspaceKind.SELLER,
    track: Track = Track.ENGINEERING,
) -> list[str]:
    """Where to look this run: the sources that suit the brief, of those that are set up, the
    ones whose leads have qualified most often first. A source with too little history counts
    as average, so a new one is tried without jumping the queue. For a job seeker the UK
    register is never asked: it lists companies, not who is hiring."""
    usable = set(available)
    if kind is WorkspaceKind.JOB_SEEKER:
        usable.discard(CH)
    else:
        usable -= SEEKER_SOURCES
    corporate = track is Track.CORPORATE and kind is WorkspaceKind.JOB_SEEKER
    if track is Track.CORPORATE:
        # Start-up lists are asked only when the person chose start-ups; the engineers' hiring
        # thread never is.
        usable -= (
            NOT_CORPORATE_SOURCES if brief.company_type is not CompanyType.STARTUP else {HN_HIRING}
        )
    if brief.company_type not in {CompanyType.STARTUP, CompanyType.ANY}:
        usable -= STARTUP_SOURCES
    if not (brief.industry_codes and is_uk(brief.regions)):
        usable.discard(CH)
    if not is_europe(brief.regions):
        usable.discard(TECHEU)  # it lists European companies only
    order = [source for source in SOURCE_ORDER if source in usable]
    if corporate:  # employer lists come first; the role search is asked last, not pinned
        order.sort(key=lambda source: source == ROLE_SEARCH)
    pinned = [source for source in order if source in PINNED and not corporate]
    rest = [source for source in order if source not in pinned]
    rates = _rates(yields or {})
    if not rates:
        return pinned + rest
    average = sum(rates.values()) / len(rates)
    ranked = sorted(rest, key=lambda s: -rates.get(s, average))  # stable: ties keep order
    if corporate:
        ranked.sort(key=lambda source: source == ROLE_SEARCH)
    return pinned + ranked


def share(
    source: str, yields: Mapping[str, SourceYield], track: Track = Track.ENGINEERING
) -> float:
    """How much of the usual amount to ask of a source: its qualified rate against the
    average, between half and double; 1 while too little is known, and always 1 for a pinned
    source. A corporate seeker's role search is asked for the least (``MIN_SHARE``): the public
    job boards are used mostly by technology firms, and the employer lists find the rest."""
    if track is Track.CORPORATE and source == ROLE_SEARCH:
        return MIN_SHARE
    rates = _rates(yields)
    if source not in rates or source in PINNED:
        return 1.0
    average = sum(rates.values()) / len(rates)
    if not average:
        return 1.0
    return max(MIN_SHARE, min(MAX_SHARE, rates[source] / average))


# Words that say what kind of company is wanted, not what it does: every start-up is a company
# and a "platform", so they pick none out.
GENERIC_WORDS = frozenset(
    """a an and are as at be by company companies corporate corporation corporations enterprise
    enterprises firm firms for from in industry industries into is it its mid mid-sized
    mid-market of on operator operators or organisation organisations organization
    organizations other others platform platforms player players provider providers sector
    sectors service services size sized small smaller larger large medium solution solutions
    sme smes start-up start-ups startup startups stage stages that the their these this those
    to tool tools up ups vendor vendors well with without who work works""".split()  # noqa: SIM905 - a long word list reads better as text
)
MAX_TERMS = 12


def search_terms(brief: Brief) -> tuple[str, ...]:
    """The words a directory is searched for: the brief's keywords, else the telling words of
    its segments and summary (generic ones such as "start-ups" or "platforms" dropped). A
    keyword phrase stays whole when it is the only thing said, so a source that takes phrases
    still gets them."""
    if brief.keywords:
        return brief.keywords
    words: dict[str, None] = {}
    for text in (*brief.segments, brief.summary):
        for word in re.findall(r"[a-z0-9][a-z0-9-]*[a-z0-9]|[a-z0-9]", text.lower()):
            if word not in GENERIC_WORDS and len(word) > 1:
                words[word] = None
    return tuple(words)[:MAX_TERMS]


def article_queries(brief: Brief, *, used: Iterable[str], limit: int) -> list[str]:
    """Searches for pages that name many companies like the ones wanted, built from the brief:
    what they do, the kind of company and where ("energy forecasting start-ups in Europe"), then
    the same with a kind of list page ("funding round-ups energy forecasting start-ups")."""
    keywords = brief.keywords or brief.segments
    segments = brief.segments if brief.keywords else ()
    kinds = segments or ("companies",)
    places = brief.regions or ("",)
    plain = [
        " ".join(f"{keyword} {kind} {'in ' + place if place else ''}".split())
        for keyword in keywords
        for place in places
        for kind in kinds
    ]
    lists = [f"{hint} {keyword} {kinds[0]}" for hint in brief.source_hints for keyword in keywords]
    regional = [region_query(brief, place) for place in brief.regions]
    return clean([*plain, *regional, *lists], used=used, limit=limit)


# What a brief may call a place, and the words that aim a search there: its adjective and main
# cities, so "Bengaluru SaaS start-ups" counts as a search aimed at India.
_PLACE_ALIASES = {
    "us": "us", "usa": "us", "u.s.": "us", "u.s.a.": "us", "united states": "us",
    "united states of america": "us", "america": "us", "india": "india", "bharat": "india",
    "europe": "europe", "eu": "europe", "european union": "europe",
    **dict.fromkeys(UK_PLACES, "uk"),
}  # fmt: skip
_PLACE_WORDS = {
    "us": ("us", "usa", "u.s.", "united states", "america", "american", "silicon valley",
           "new york", "san francisco"),
    "uk": ("uk", "united kingdom", "britain", "british", "england", "english", "london",
           "scotland", "scottish", "wales", "welsh"),
    "india": ("india", "indian", "bengaluru", "bangalore", "mumbai", "delhi", "ncr", "gurugram",
              "gurgaon", "noida", "hyderabad", "pune", "chennai"),
    "europe": ("europe", "european", "eu"),
}  # fmt: skip
_ADJECTIVES = {
    "india": "Indian", "europe": "European", "us": "US", "uk": "UK", "germany": "German",
    "france": "French", "spain": "Spanish", "italy": "Italian", "netherlands": "Dutch",
    "sweden": "Swedish", "norway": "Norwegian", "denmark": "Danish", "finland": "Finnish",
    "poland": "Polish", "ireland": "Irish", "switzerland": "Swiss", "austria": "Austrian",
    "portugal": "Portuguese", "belgium": "Belgian", "canada": "Canadian",
    "australia": "Australian", "singapore": "Singaporean", "japan": "Japanese",
}  # fmt: skip


def _place_key(region: str) -> str:
    name = _place(region)
    return _PLACE_ALIASES.get(name, name)


def aims_at(query: str, region: str) -> bool:
    """Whether a search names the region, by its name, its adjective or a main city."""
    key = _place_key(region)
    words = {_place(region), key, *_PLACE_WORDS.get(key, ())}
    if key in _ADJECTIVES:
        words.add(_ADJECTIVES[key].lower())
    text = f" {' '.join(re.findall(r'[a-z0-9.]+', query.lower()))} "
    return any(f" {w} " in text or f" {w.rstrip('.')} " in text for w in words if w)


def region_query(brief: Brief, region: str) -> str:
    """A search for a list of the wanted companies in one region ("Indian fintech start-ups
    list"), so a brief for the US and India looks for Indian lists too."""
    key = _place_key(region)
    place = _ADJECTIVES.get(key) or region.strip()
    keyword = next(iter(brief.keywords or brief.segments), "")
    kind = (brief.segments[0] if brief.keywords and brief.segments else "") or (
        "start-ups" if brief.company_type is CompanyType.STARTUP else "companies"
    )
    return " ".join(f"{place} {keyword} {kind} list".split())


def uncovered_regions(brief: Brief, queries: Iterable[str]) -> list[str]:
    """The brief's regions that none of the searches aims at, in the brief's order."""
    planned = list(queries)
    return [r for r in brief.regions if not any(aims_at(q, r) for q in planned)]


def cover_regions(
    brief: Brief, queries: Iterable[str], *, used: Iterable[str], limit: int
) -> list[str]:
    """The searches, changed so every region of the brief has one aimed at it while there is
    room: a list search for each region none names (``region_query``) takes the place of the
    last search that is not alone in aiming at a region of its own."""
    planned = list(queries)
    missing = clean(
        [region_query(brief, r) for r in uncovered_regions(brief, planned)],
        used=[*used, *planned],
        limit=limit,
    )
    if not missing:
        return planned[:limit]
    kept = list(planned)
    for query in reversed(planned):
        if len(kept) + len(missing) <= limit:
            break
        others = [q for q in (*kept, *missing) if q != query]
        if not [
            r for r in brief.regions if aims_at(query, r) and not any(aims_at(o, r) for o in others)
        ]:
            kept.remove(query)
    return [*kept[: max(0, limit - len(missing))], *missing]


# The searches a job seeker's brief must always have: pages that list the employers of a region
# that publishes them (a funding round-up names companies that just raised money and will hire).
# Each is (how a search for it is recognised, the search when none was planned).
_INDIA_FUNDING = re.compile(r"\b(?:funding|raised|round[- ]?ups?|series [a-c]|seed)\b", re.I)
_INDIA_HIRING = re.compile(r"\bhiring\b.*\bengineers?\b|\bengineers?\b.*\bhiring\b", re.I)
_INDIA_QUERIES = {
    "funding": "Indian startups weekly funding round-up raised seed Series A Inc42 Entrackr",
    "hiring": "Indian product companies hiring software engineers YourStory",
}
_EUROPE_QUERY = "Tech.eu European startup funding round-up raised this week"
# The corporate track's lists for India: where large employers set up and grow their teams.
_INDIA_CENTRES = re.compile(r"\b(?:capability|shared services?)\s+cent(?:re|er)s?\b", re.I)
_INDIA_EMPLOYERS = re.compile(r"\b(?:listed|large|largest|top|best)\b", re.I)
_CORPORATE_INDIA_QUERIES = {
    "centres": "global capability centres opening or expanding in India this year",
    "employers": "large listed employers in India expanding their teams",
}


def required_regional(
    brief: Brief, queries: Iterable[str], track: Track = Track.ENGINEERING
) -> list[str]:
    """The searches a job seeker's brief still lacks among ``queries``: where its regions take
    in India, one for recent funding round-ups of Indian start-ups and one for Indian product
    companies hiring engineers; where they take in Europe, one for Tech.eu's funding news. Pure
    code, so a model that proposes none of them does not leave a region without its best lists.
    On the corporate track India's are capability centre news and large listed employers, and
    Europe has none."""
    planned = list(queries)
    missing: list[str] = []
    places = brief.regions
    if track is Track.CORPORATE:
        if any(_place_key(r) == "india" for r in places):
            india = [q for q in planned if aims_at(q, "India")]
            if not any(_INDIA_CENTRES.search(q) for q in india):
                missing.append(_CORPORATE_INDIA_QUERIES["centres"])
            if not any(_INDIA_EMPLOYERS.search(q) for q in india):
                missing.append(_CORPORATE_INDIA_QUERIES["employers"])
        return missing
    if any(_place_key(r) == "india" for r in places):
        india = [q for q in planned if aims_at(q, "India")]
        if not any(_INDIA_FUNDING.search(q) for q in india):
            missing.append(_INDIA_QUERIES["funding"])
        if not any(_INDIA_HIRING.search(q) for q in india):
            missing.append(_INDIA_QUERIES["hiring"])
    if is_europe(places) and not any("tech.eu" in q.lower() for q in planned):
        missing.append(_EUROPE_QUERY)
    return missing


def with_required_regional(
    brief: Brief,
    queries: Iterable[str],
    *,
    used: Iterable[str],
    limit: int,
    track: Track = Track.ENGINEERING,
) -> list[str]:
    """``queries`` with ``required_regional`` ones added while there is room, each taking the
    place of the last search that is not alone in aiming at a region of its own (as
    ``cover_regions`` does). A search already run is not repeated."""
    planned = list(queries)
    missing = clean(required_regional(brief, planned, track), used=[*used, *planned], limit=limit)
    if not missing:
        return planned[:limit]
    kept = list(planned)
    for query in reversed(planned):
        if len(kept) + len(missing) <= limit:
            break
        others = [q for q in (*kept, *missing) if q != query]
        if not [
            r for r in brief.regions if aims_at(query, r) and not any(aims_at(o, r) for o in others)
        ]:
            kept.remove(query)
    return [*kept[: max(0, limit - len(missing))], *missing][:limit]


_SUFFIXES = re.compile(
    r"\b(ltd|limited|inc|incorporated|llc|plc|gmbh|ag|sa|sas|bv|nv|oy|ab|as|co|corp|"
    r"corporation|company|pty|srl|spa)\b\.?$"
)


def name_key(name: str) -> str:
    """A company's name as compared: lower case, accents folded, "&" as "and", no punctuation
    and no legal suffix, so "Acme Energy Ltd." and "ACME energy" are the same company. A name
    in a script without Latin letters gives ""."""
    folded = unicodedata.normalize("NFKD", name.lower()).encode("ascii", "ignore").decode()
    text = " ".join(re.findall(r"[a-z0-9]+", folded.replace("&", " and ")))
    while True:
        shorter = _SUFFIXES.sub("", text).strip()
        if shorter == text or not shorter:
            return text
        text = shorter


def website_from_links(name: str, page_url: str, links: Iterable[tuple[str, str]]) -> str | None:
    """A company's own website, from the links on the page that named it (``(words, address)``
    pairs), when one is clear. A link counts when its domain *is* the company's name
    (``fingrid.fi`` for Fingrid), or when it says the company's name and goes to the site's front
    page (``Austrian Power Grid`` to ``apg.at/``). Links back to the page's own site, to
    platforms and to free mail never count, nor does a name two different sites both claim."""
    wanted = company_tokens(name)
    if not wanted:
        return None
    joined = "".join(wanted)
    if len(joined) < MIN_NAME_LETTERS:
        return None  # "E" is the label of e.org, and of a hundred other things
    own = registrable_domain(page_url)
    exact: dict[str, None] = {}
    front: dict[str, None] = {}
    for words, address in links:
        domain = registrable_domain(address)
        if not domain or domain == own or is_platform(domain) or is_free_mail(domain):
            continue
        if joined in (domain_label(domain), domain.replace(".", "").replace("-", "")):
            exact[domain] = None
            continue
        path = address.split("//", 1)[-1].partition("/")[2].split("?")[0].split("#")[0]
        if not path.strip("/") and name_key(words) == name_key(name):
            front[domain] = None
    for found in (exact, front):
        if len(found) == 1:
            return next(iter(found))
        if len(found) > 1:
            return None  # two sites claim the name: not clear enough to take
    return None


# Titles clearly below a manager-level job seeker, unless a manager-or-higher word is in them.
_BELOW = re.compile(
    r"\b(?:intern(?:ship)?|trainee|apprentice|graduate|fresher|junior|jr|associate|assistant"
    r"|coordinator|specialist|executive|analyst|clerk|officer)\b"
)
_SENIOR_LEVELS = frozenset({"c_level", "vp", "director", "manager"})


def seeks_seniority(roles_sought: Iterable[str]) -> bool:
    """Whether the roles a corporate seeker wants include a manager-level or higher title."""
    return any(seniority_of(r, Track.CORPORATE) in _SENIOR_LEVELS for r in roles_sought)


def role_misfit(
    role: Mapping[str, Any], regions: Iterable[str], *, remote_ok: bool, senior: bool
) -> str:
    """Why a role found by the role search does not suit a corporate seeker, else an empty
    string: it is in another place (and not remote in theirs), or its title is clearly below
    the level they seek. A role with no place given is not judged on place."""
    title = str(role.get("title") or "")
    place = str(role.get("place") or "").strip()
    places = list(regions)
    anywhere = role.get("remote") == "yes" and remote_ok and "remote" in place.lower()
    if place and places and not anywhere and not any(aims_at(place, r) for r in places):
        return f"the role is in {place}, outside the places wanted"
    if (
        senior
        and _BELOW.search(title.lower())
        and seniority_of(title, Track.CORPORATE) not in _SENIOR_LEVELS
    ):
        return f"the role ({title}) is below the level sought"
    return ""
