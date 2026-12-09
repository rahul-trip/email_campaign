"""What to suggest a job seeker for every onboarding field, read from their sources (no I/O).

Nothing here is filled in for the person: each value is a *suggestion* they add with one tap.
Every suggestion is one of

- *found*: a value a source gives, with the verified quote that shows it (``domain.findings``
  checked the quote against the source's own text);
- *derived*: a value worked out in code from something found, with a plain ``reason`` ("You live
  in Pune, India"); or
- *missing*: nothing can be said, so the field is a question, with ``quick_answers`` the person
  taps (notice period, overlap hours, years) instead of typing.

The encodings are the ones the profile and the job search already save: places are the names the
job search offers (``PLACES``, as the web app's ``want.ts`` lists them), company sizes are
``SizeClass`` values, the search's text lines are ``Where:``, ``Kind of company:`` and ``Avoid:``.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from typing import Any, Literal
from urllib.parse import parse_qs, urlsplit

from outbound.domain.candidate import (
    github_account_link,
    linkedin_profile_url,
    named_in_text,
    not_a_personal_site,
)
from outbound.domain.company_size import LABELS, SizeClass
from outbound.domain.enums import Track
from outbound.domain.findings import MAX_OPTIONS, Origin, cut, norm, quote_in, title_key
from outbound.domain.ranking import DECISION_LEVELS, seniority_of
from outbound.domain.resume_glance import (
    clean_corporate_title,
    glance,
    held_roles,
    is_resume_junk,
)
from outbound.domain.role_families import (
    HIRERS,
    HIRING_MANAGER,
    HR_TITLES,
    RECRUITING_TITLES,
    close,
    families_for,
    families_in_text,
    families_of,
    related,
    titles_in,
)
from outbound.domain.track import assign_track

# The places the job search offers, in the order it shows them (web4 ``app/gate/want.ts``).
PLACES = (
    "Remote", "India", "United States", "Europe", "Germany", "Netherlands", "Ireland",
    "United Kingdom", "France", "Spain", "Portugal", "Sweden", "Poland", "Switzerland",
)  # fmt: skip
PLACE_LABELS = {"Europe": "Europe (anywhere)"}
# A corporate seeker looks city by city: each offered city and the names people write for it.
CORPORATE_CITIES: dict[str, tuple[str, ...]] = {
    "Delhi NCR": ("delhi ncr", "ncr", "new delhi", "delhi", "gurugram", "gurgaon", "noida"),
    "Bengaluru": ("bengaluru", "bangalore"),
    "Mumbai": ("navi mumbai", "mumbai", "thane"),
    "Hyderabad": ("hyderabad",),
    "Pune": ("pune",),
    "Chennai": ("chennai",),
}
_EUROPE = {"Germany", "Netherlands", "Ireland", "United Kingdom", "France", "Spain", "Portugal",
           "Sweden", "Poland", "Switzerland"}  # fmt: skip

# Words a person writes for where they live, and the place the search offers for each.
_COUNTRY_WORDS: dict[str, str] = {
    "india": "India", "usa": "United States", "united states": "United States",
    "u.s.a": "United States", "us": "United States", "u.s": "United States",
    "united kingdom": "United Kingdom", "uk": "United Kingdom", "u.k": "United Kingdom",
    "england": "United Kingdom", "scotland": "United Kingdom", "wales": "United Kingdom",
    "northern ireland": "United Kingdom", "germany": "Germany", "deutschland": "Germany",
    "netherlands": "Netherlands", "the netherlands": "Netherlands", "holland": "Netherlands",
    "ireland": "Ireland", "france": "France", "spain": "Spain", "portugal": "Portugal",
    "sweden": "Sweden", "poland": "Poland", "switzerland": "Switzerland",
}  # fmt: skip
_CITIES: dict[str, str] = {
    **dict.fromkeys(
        ("bengaluru", "bangalore", "mumbai", "delhi", "new delhi", "hyderabad", "pune", "chennai",
         "gurgaon", "gurugram", "noida", "kolkata", "ahmedabad", "jaipur", "kochi", "indore",
         "delhi ncr", "ncr", "navi mumbai", "thane", "coimbatore", "lucknow", "chandigarh",
         "mohali", "nagpur", "bhubaneswar", "visakhapatnam", "vizag", "vadodara", "surat",
         "mysuru", "mysore", "thiruvananthapuram", "trivandrum", "goa", "kanpur", "bhopal",
         "madurai", "mangaluru", "mangalore", "karnataka", "maharashtra", "tamil nadu",
         "telangana", "kerala", "gujarat", "haryana", "uttar pradesh", "west bengal",
         "rajasthan", "andhra pradesh", "odisha", "punjab", "madhya pradesh"),
        "India",
    ),
    **dict.fromkeys(
        ("san francisco", "new york", "austin", "seattle", "boston", "chicago", "los angeles",
         "denver", "atlanta", "san jose", "palo alto", "washington"),
        "United States",
    ),
    **dict.fromkeys(
        ("london", "manchester", "leeds", "bristol", "edinburgh", "glasgow", "birmingham",
         "cambridge", "oxford", "liverpool", "sheffield", "cardiff", "belfast"),
        "United Kingdom",
    ),
    **dict.fromkeys(("berlin", "munich", "hamburg", "frankfurt", "cologne"), "Germany"),
    **dict.fromkeys(("amsterdam", "rotterdam", "utrecht", "eindhoven"), "Netherlands"),
    **dict.fromkeys(("dublin", "cork", "galway"), "Ireland"),
    **dict.fromkeys(("paris", "lyon"), "France"),
    **dict.fromkeys(("madrid", "barcelona"), "Spain"),
    **dict.fromkeys(("lisbon", "porto"), "Portugal"),
    "stockholm": "Sweden", "warsaw": "Poland", "krakow": "Poland", "zurich": "Switzerland",
    "geneva": "Switzerland",
}  # fmt: skip
_OTHER_EUROPE = {"italy", "austria", "belgium", "denmark", "norway", "finland", "czechia",
                 "czech republic", "romania", "greece", "hungary", "estonia", "lithuania",
                 "latvia", "croatia", "bulgaria", "slovakia", "slovenia", "luxembourg", "europe",
                 "rome", "milan", "vienna", "brussels", "copenhagen", "oslo", "helsinki", "prague",
                 "bucharest", "athens", "budapest", "tallinn", "vilnius", "riga"}  # fmt: skip

# Who to write to, by the kind of job wanted: the first group fits every engineering search.
# The line of work comes from the shared role-family table (``domain.role_families``); product,
# design and sales are not engineering families there, so they are matched by word here.
_ENGINEERING = ("CTO", "VP Engineering", "Head of Engineering", "Engineering Manager")
_DATA_HEADS = ("Head of Data", "Head of AI")
_DATA_FAMILIES = {"ai_apps", "fde", "ml_eng", "data_sci", "data_eng", "analytics"}
_NOT_ENGINEERING = {"data_sci", "analytics"}  # a data scientist or analyst: not an engineering lead
_OTHER_FUNCTIONS: tuple[tuple[re.Pattern[str], tuple[str, ...]], ...] = (
    (re.compile(r"\bproduct\b", re.I), ("Head of Product", "VP Product")),
    (re.compile(r"\bdesign", re.I), ("Head of Design",)),
    (re.compile(r"\b(sales|marketing|growth)\b", re.I), ("Head of Sales", "Head of Marketing")),
)
MAX_PRESELECTED_TITLES = 4
USUAL_MANAGERS = "Usual hiring managers for these roles"

NOTICE_ANSWERS = ("Immediately", "15 days", "30 days", "60 days", "90 days")
OVERLAP_ZONES = ("UK", "EU", "US")
OVERLAP_HOURS = (2, 4, 6)
YEARS_ANSWERS = (1, 2, 3, 5, 8, 10, 15)
KIND_ANSWERS = (
    "Funded startups", "Product companies with their own product", "Companies that hire remotely",
    "Developer tools companies", "AI and data companies",
)  # fmt: skip
AVOID_ANSWERS = (
    "Agencies and consultancies", "Outsourcing and IT services",
    "Staffing and recruitment agencies", "Gambling", "Crypto",
)  # fmt: skip

# The corporate track's: longer careers, other employers.
CORPORATE_YEARS_ANSWERS = (*YEARS_ANSWERS, 20, 25)
CORPORATE_KIND_ANSWERS = (
    "Large multinationals", "Global capability centres", "Product companies with their own product",
    "Companies with employee stock plans", "Companies that hire remotely",
)  # fmt: skip
CORPORATE_AVOID_ANSWERS = (
    "Staffing and recruitment agencies", "BPO and call centres", "Agencies and consultancies",
    "Gambling", "Crypto",
)  # fmt: skip
_CORPORATE_ROLE_NOUNS = {"executive", "coordinator", "generalist", "trainer", "facilitator",
                         "adviser", "advisor", "associate", "assistant", "chro", "hrbp",
                         "controller", "supervisor", "expert", "leader"}  # fmt: skip

_ROLE_NOUNS = {
    "engineer", "developer", "architect", "lead", "manager", "scientist", "head", "director",
    "founder", "cofounder", "co-founder", "cto", "ceo", "coo", "cpo", "cio", "ciso", "vp",
    "president", "officer", "analyst", "designer", "researcher", "consultant", "specialist",
    "administrator", "admin", "programmer", "sre", "devops", "principal", "staff", "intern",
    "owner", "partner", "advocate", "evangelist", "strategist", "technologist", "fellow",
    "chief", "recruiter", "writer", "tester", "qa",
}  # fmt: skip
_SERVICE_WORDS = {"and", "&", "reviews", "review", "advisory", "consulting", "services",
                  "service", "audits", "audit", "training", "workshops", "implementation",
                  "migration", "migrations", "coaching", "mentoring"}  # fmt: skip

# Fields in the order the screen asks them: (section, key, label, required, kind).
SECTIONS = (("you", "About you"), ("work", "Your work"), ("search", "Your job search"))
FIELDS: tuple[tuple[str, str, str, bool, str], ...] = (
    ("you", "signature_name", "Name", True, "text"),
    ("you", "signature_title", "Headline", True, "text"),
    ("you", "years", "Years of experience", False, "text"),
    ("you", "location", "Where you live", False, "text"),
    ("work", "narrative", "What you do", True, "text"),
    ("work", "technologies", "Skills and tools", False, "list"),
    ("work", "case_studies", "Achievements", False, "list"),
    ("work", "contact_info", "Links", False, "list"),
    ("search", "roles_sought", "Roles you want", True, "list"),
    ("search", "target_titles", "Job titles to write to", True, "list"),
    ("search", "regions", "Where to look", False, "choice"),
    ("search", "company_sizes", "Company size", False, "choice"),
    ("search", "kind", "Kind of company", False, "text"),
    ("search", "avoid", "What to avoid", False, "text"),
    ("search", "notice_period", "Notice period", False, "text"),
    ("search", "overlap_hours", "Overlap hours", False, "text"),
)
LIST_MOST = {"technologies": 8, "case_studies": 6, "contact_info": 6, "roles_sought": 12,
             "target_titles": 8, "avoid": 5}  # fmt: skip


# "Headline: Data Engineer", "Kind: Developer tools companies": a label before a résumé's value.
_LABEL = re.compile(r"^[A-Za-z ]{2,20}:\s*")
_LEAD_NOUNS = {"head", "vp", "director", "chief"}
_TITLE_TAIL = re.compile(r"\s+(?:[-\u2013\u2014|@]|at)\s+.*$|[,(]\s.*$|\s+\(.*$|\s+\d{4}.*$", re.I)


def resume_titles(
    text: str, current: str = "", track: Track = Track.ENGINEERING
) -> list[tuple[str, str]]:
    """The job titles a résumé's lines hold, as ``(title, the line it is on)``: the current one
    first, then the others in the order written ("Data Engineer - Contoso 2019-2022"), each once.
    A label before the value is not part of it ("Headline: Data Engineer" holds Data Engineer),
    and a title must name a role (``names_role``): "Kind: Developer tools companies" holds none."""
    found: list[tuple[str, str]] = []
    for raw in text.splitlines():
        line = " ".join(raw.split())
        title = _TITLE_TAIL.sub("", _LABEL.sub("", line)).strip(" -\u2013\u2014|,")
        if track is Track.CORPORATE:
            title = clean_corporate_title(title)
        if title and len(line) <= 160 and names_role(title, track):
            found.append((title, line))
    if current:
        found.sort(key=lambda pair: title_key(pair[0]) != title_key(current))
    once: dict[str, tuple[str, str]] = {}
    for title, line in found:
        once.setdefault(title_key(title), (title, line))
    return list(once.values())


def same_line(title: str, track: Track = Track.ENGINEERING) -> list[str]:
    """Job titles in the same line of work as ``title``: its families and the ones counted as
    the same (``role_families.CLOSE``), from the shared role-family table."""
    return same_line_of(families_of(title, track), track)


def same_line_of(families: Sequence[str], track: Track = Track.ENGINEERING) -> list[str]:
    """Job titles in these families and the ones counted as the same."""
    near = [
        f.code
        for f in families_for(track)
        if f.code not in families and any(close(f.code, c) for c in families)
    ]
    return [t for code in (*families, *near) for t in titles_in(code)]


def related_lines(title: str) -> list[tuple[str, str]]:
    """The first title of each family related to ``title``'s, with the reason they are related."""
    return related_lines_of(families_of(title))


def related_lines_of(families: Sequence[str]) -> list[tuple[str, str]]:
    """The first title of each family related to these, with the reason they are related."""
    out: dict[str, str] = {}
    for code in families:
        for other, why in related(code).items():
            if other not in families and titles_in(other):
                out.setdefault(titles_in(other)[0], why)
    return list(out.items())


def looks_like_job_title(text: str, track: Track = Track.ENGINEERING) -> bool:
    """Whether a phrase reads as a job title rather than a service ("Backend Engineer", not
    "Architecture reviews and advisory"); the same small rule as the web app's ``jobTitle.ts``."""
    words = [w for w in re.split(r"[\s/,()]+", text.strip().lower()) if w]
    if track is Track.CORPORATE:  # "Learning and Development Manager" is a job, not a service
        if is_resume_junk(text):
            return False
        nouns = _ROLE_NOUNS | _CORPORATE_ROLE_NOUNS
        if not words or len(words) > 8:
            return False
        return bool(families_of(text, track)) or words[-1] in nouns or words[0] in _LEAD_NOUNS
    if not words or len(words) > 6 or any(w in _SERVICE_WORDS for w in words):
        return False
    return any(w in _ROLE_NOUNS or w.removesuffix("s") in _ROLE_NOUNS for w in words)


def names_role(text: str, track: Track = Track.ENGINEERING) -> bool:
    """Whether a phrase names a role someone holds, not just a word from one: it reads as a job
    title and either has a line of work in the role-family table or ends in its role ("Product
    Manager") or starts with one ("Head of Product"). "Developer tools companies" does not."""
    if not looks_like_job_title(text, track):
        return False
    if track is Track.CORPORATE:
        return True
    if families_of(text):
        return True
    words = [w for w in re.split(r"[\s/,()]+", text.strip().lower()) if w]
    return (
        words[-1] in _ROLE_NOUNS
        or words[-1].removesuffix("s") in _ROLE_NOUNS
        or (words[0] in _LEAD_NOUNS)
    )


# A grade or rank an employer gives ("Associate Manager GenAI", "Senior Associate", "Consultant",
# "Member of Technical Staff"): nobody searches job boards for it, so it is never a role wanted.
_GRADE = re.compile(
    r"\b(?:manager|associate|analyst|consultant|officer|executive|specialist|vice president"
    r"|avp|member of (?:the )?technical staff)\b",
    re.I,
)
# A noun of a line of work people search for: with one, the title is a role, not a grade.
_SEARCHED = re.compile(
    r"\b(?:engineers?|engineering|developers?|programmers?|architects?|scientists?|designers?"
    r"|testers?|sdet|researchers?|devops|sre|recruiters?|writers?|cto|ceo|cfo|coo|cpo"
    r"|co-?founder|founder|head of|director of)\b",
    re.I,
)
# A function right before the grade noun makes it a searched role ("Product Manager").
_FUNCTION_GRADE = re.compile(
    r"\b(?:product|project|program|programme|delivery|data|business|security|bi|marketing"
    r"|sales|account|operations|qa|test|it|systems|financial|research|quality|hr|people|risk"
    r"|growth|support|customer success)\s+(?:manager|analyst|consultant|officer|specialist"
    r"|executive)s?\b",
    re.I,
)
SuggestionGroup = Literal["current", "same", "related", "resume"]


# Words that are only a corporate grade or its level: a title made of nothing else is a grade
# ("Senior Associate", "Assistant Manager"); with a function beside them it is a role.
_CORPORATE_GRADE_WORDS = frozenset(
    """senior sr junior jr associate assistant deputy general principal lead team manager
    analyst consultant officer executive specialist coordinator vice president avp vp grade band
    level i ii iii iv member of the technical staff""".split()  # noqa: SIM905
)


def is_grade_title(title: str, track: Track = Track.ENGINEERING) -> bool:
    """Whether a held title is an employer's grade or rank rather than a role people search
    for: a grade noun (manager, associate, analyst, consultant, member of technical staff ...)
    with no noun of a line of work ("Engineer", "Architect", "Head of") and no function right
    before it ("Product Manager", "Data Analyst" are roles). On the corporate track any function
    makes it a role ("Total Rewards Manager")."""
    if track is Track.CORPORATE:
        words = re.findall(r"[a-z]+", title.lower())
        return bool(words) and all(w in _CORPORATE_GRADE_WORDS for w in words)
    if _SEARCHED.search(title) or _FUNCTION_GRADE.search(title):
        return False
    return _GRADE.search(title) is not None


def line_of_work(
    title: str, skills: Iterable[str] = (), track: Track = Track.ENGINEERING
) -> tuple[str, ...]:
    """The role families a held title's work is in: the title's own ("Associate Manager GenAI"
    is AI application engineering), else the families the skills name (at most two, in the
    table's order)."""
    found = families_of(title, track)
    if found:
        return found
    named = families_in_text(", ".join(skills), track)
    return tuple(f.code for f in families_for(track) if f.code in named)[:2]


def own_link(url: str, text: str = "", orgs: Iterable[str] = ()) -> str | None:
    """The link as one of the person's own addresses, or None: a GitHub account
    (github.com/{user}, never a repository, a commit or an organisation in ``orgs``), a LinkedIn
    profile (linkedin.com/in/{id}), or a personal website (no platform, course or certificate
    site, and no site named in the résumé's ``text``, which is an employer)."""
    value = url.strip()
    full = value if "//" in value else f"https://{value}"
    host = (urlsplit(full).hostname or "").lower().removeprefix("www.")
    if host == "github.com":
        name = github_account_link(full)
        if not name or name.casefold() in {o.casefold() for o in orgs}:
            return None
        return f"https://github.com/{name}"
    if host == "linkedin.com" or host.endswith(".linkedin.com"):
        return linkedin_profile_url(value)
    if "." not in host or not_a_personal_site(host) or named_in_text(host, text):
        return None
    return value


def github_orgs(links: Iterable[str]) -> set[str]:
    """Owners of the repositories a résumé links to that are not the person: a commit link
    whose ``author`` is someone else names an organisation the person contributed to."""
    orgs: set[str] = set()
    for raw in links:
        parts = urlsplit(raw)
        if (parts.hostname or "").lower().removeprefix("www.") != "github.com":
            continue
        segments = [p for p in parts.path.split("/") if p]
        authors = parse_qs(parts.query).get("author", [])
        if len(segments) >= 2 and authors and authors[0].casefold() != segments[0].casefold():
            orgs.add(segments[0])
    return orgs


def regions_for_location(text: str) -> list[str]:
    """The places to look that suit where a person lives (``PLACES`` values, best first):
    India and Remote for an Indian city, state or "India"; the United Kingdom and Remote for a
    British one; the country, Europe and Remote for one elsewhere in Europe (Europe and Remote
    when the search has no name for the country); the United States and Remote for an American
    one. Empty when the place is not recognised."""
    place = place_for(text) if text.strip() else None
    if place is None:
        return []
    if place in _EUROPE and place != "United Kingdom":
        return [place, "Europe", "Remote"]
    return [place, "Remote"]


def place_for(text: str) -> str | None:
    """The place the job search offers for where a person lives or wants to work: "Pune, India"
    is India, "Leeds" is the United Kingdom; Europe when it is a European country the search has
    no name for. None when nothing is recognised."""
    parts = [p.strip().lower().rstrip(".") for p in re.split(r"[,;/]", text) if p.strip()]
    for part in reversed(parts):  # the country comes last: "Pune, India"
        if part in _COUNTRY_WORDS:
            return _COUNTRY_WORDS[part]
    for part in parts:
        if part in _CITIES:
            return _CITIES[part]
        if part in _OTHER_EUROPE:
            return "Europe"
    return None


def places_in(text: str, track: Track = Track.ENGINEERING) -> list[str]:
    """Every offered place a person's own words name ("Remote, or Bengaluru, India")."""
    words = text.lower()

    def named(name: str) -> bool:
        return re.search(rf"\b{re.escape(name)}\b", words) is not None

    found = [p for p in PLACES if named(p.lower())]
    if track is Track.CORPORATE:
        found = [c for c, names in CORPORATE_CITIES.items() if any(map(named, names))] + found
    return found


MAX_PRESELECTED_ROLES = 5


def mark_preselected_roles(roles: list[dict[str, Any]], track: Track = Track.ENGINEERING) -> None:
    """Tick the roles that best fit, in place (``preselect: True``). The rule, so nothing is
    invented: only roles the résumé itself holds (groups ``current`` and ``resume``, the current
    one first) are ticked, up to ``MAX_PRESELECTED_ROLES``; when the résumé holds fewer than
    three, the titles in the same line of work as the current role (rules in ``role_families``)
    fill up to three. Adjacent and pivot lines (``related``) are only offered, never ticked."""
    held = [r for r in roles if r.get("group") in ("current", "resume")][:MAX_PRESELECTED_ROLES]
    # Corporate: the line of work's own titles (Total Rewards Manager, HRIS...) fill up to five.
    fill = MAX_PRESELECTED_ROLES if track is Track.CORPORATE else 3
    if len(held) < fill:
        held += [r for r in roles if r.get("group") == "same"][: fill - len(held)]
    for r in held:
        r["preselect"] = True


def mark_preselected_titles(
    titles: list[dict[str, Any]], roles: Sequence[str], track: Track = Track.CORPORATE
) -> None:
    """Tick the usual few people to write to, never more than four: the top recruiter title,
    the functional head of the roles' line of work (and, on the corporate track, the India
    head), and one talent leader. Everything else is
    offered, not ticked, and the person edits the list."""
    values = [str(t["value"]) for t in titles]
    if track is Track.CORPORATE:
        families = list(dict.fromkeys(f for r in roles for f in families_of(r, Track.CORPORATE)))
        h = HIRERS[families[0] if families else "hr_ops_hris"]
        head = h.functional_head[0]
        india = h.india_head[0]
    else:
        india = ""
        head = next((v for v in values if v not in RECRUITING_TITLES), "")
    recruiter = next((v for v in values if v in RECRUITING_TITLES[:3]), None)
    leader = next(
        (v for v in values if v in ("Head of Talent Acquisition", "Head of Talent")), None
    )
    wanted = [v for v in (recruiter, head, india, leader) if v]
    for t in titles:
        if t["value"] in wanted[:MAX_PRESELECTED_TITLES]:
            t["preselect"] = True


_STUDY = re.compile(
    r"\b(b\.?sc|m\.?sc|b\.?tech|m\.?tech|b\.?com|m\.?com|mba|ph\.?d|bachelor|master'?s?|"
    r"degree|diploma|university|college|school|graduat\w*)\b",
    re.I,
)


def _without_study(text: str) -> str:
    """The résumé without its education lines, whose dates are not a job."""
    return "\n".join(line for line in text.splitlines() if not _STUDY.search(line))


def years_worked(text: str, year: int, track: Track = Track.ENGINEERING) -> int | None:
    """Years since the earliest dated job on a résumé (education is not a job: ``held_roles``
    reads only lines that name a role). None when no job is dated."""
    jobs = held_roles(_without_study(text), year, track)
    return year - min(j.start for j in jobs) if jobs else None


def _corporate_hirers(roles: Sequence[str]) -> list[str]:
    """For each family of the roles wanted: the functional heads, the India or site head, then
    corporate talent acquisition (``role_families.HIRERS``)."""
    families = list(dict.fromkeys(f for r in roles for f in families_of(r, Track.CORPORATE)))
    hirers = [HIRERS[f] for f in families or ["hr_ops_hris"]]
    heads = 4 if len(hirers) == 1 else 2
    out = [t for h in hirers for t in h.functional_head[:heads]]
    out = list(dict.fromkeys(out))[:5]
    out += [t for h in hirers for t in h.india_head]
    return list(dict.fromkeys([*list(dict.fromkeys(out))[:7], *hirers[0].talent]))


# Who hires in a start-up when a corporate seeker chooses start-ups: the founders and the
# people who run the company, not a corporate HR hierarchy.
STARTUP_HIRERS = (
    "Founder",
    "Co-founder",
    "CEO",
    "COO",
    "Head of People",
    "Chief of Staff",
)


def wants_startups(sizes: Sequence[str], kind: str = "") -> bool:
    """Whether a search chose start-ups (a size class, or the kind of company said so)."""
    return SizeClass.STARTUP.value in sizes or bool(re.search(r"start-?ups?", kind, re.I))


def titles_to_write_to(
    roles: Sequence[str],
    track: Track = Track.ENGINEERING,
    senior: bool = False,
    startups: bool = False,
) -> list[str]:
    """The usual people to write to for the roles wanted, three groups: recruiting and talent,
    HR and people, and the leaders who hire (engineering leaders for an engineering role, the
    heads of a data, product, design or sales function when the role is one, founders; the
    corporate track has its own leaders). Recruiters and talent teams run most hiring, so they
    come first, then the leaders; for a senior seeker (director and above) the leaders come
    first."""
    if track is Track.CORPORATE:
        leaders = _corporate_hirers(roles)
        if startups:  # added after the corporate heads; the defaults do not change
            leaders = list(dict.fromkeys([*leaders, *STARTUP_HIRERS]))
    else:
        joined = " ".join(roles)
        families = {f for role in roles for f in families_of(role)}
        out: list[str] = list(_DATA_HEADS) if families & _DATA_FAMILIES else []
        engineering = not roles or bool(families - _NOT_ENGINEERING)
        for pattern, titles in _OTHER_FUNCTIONS:
            if pattern.search(joined):
                out += titles
        if engineering:
            out = [*_ENGINEERING[:3], *out, _ENGINEERING[3]]
        leaders = [*out, "Founder"]
    leaders.append(HIRING_MANAGER)
    groups = (
        [leaders, [*RECRUITING_TITLES], [*HR_TITLES]]
        if senior
        else [[*RECRUITING_TITLES], leaders, [*HR_TITLES]]
    )
    return list(dict.fromkeys(t for g in groups for t in g))


_STAGE_SCAN: tuple[tuple[SizeClass, re.Pattern[str]], ...] = (
    (SizeClass.LARGE, re.compile(r"\b(fortune\s*500|nasdaq|nyse|multinational)\b", re.I)),
    (SizeClass.SCALEUP, re.compile(r"\bseries\s+[c-f]\b", re.I)),
    (SizeClass.STARTUP, re.compile(r"\b(pre-?seed|seed[- ]stage|series\s+[ab]|start-?up)\b", re.I)),
)
_HEADCOUNT = re.compile(r"\b(\d[\d,]{0,6})\+?\s+(?:employees|people|engineers)\b", re.I)


def _headcount_class(number: int) -> SizeClass:
    return (
        SizeClass.STARTUP
        if number < 200
        else SizeClass.SCALEUP
        if number <= 2000
        else SizeClass.LARGE
    )


def sizes_in_text(text: str) -> list[tuple[SizeClass, str]]:
    """Company sizes a résumé shows for the person's past employers, each with the line that
    shows it: a stage or word ("Series A", "start-up", "Nasdaq") or a headcount ("120 employees").
    A line that names a headcount is judged by it."""
    found: dict[SizeClass, str] = {}
    for raw in text.splitlines():
        line = " ".join(raw.split())
        if not line:
            continue
        head = _HEADCOUNT.search(line)
        if head:
            found.setdefault(_headcount_class(int(head.group(1).replace(",", ""))), line)
            continue
        for size, pattern in _STAGE_SCAN:
            if pattern.search(line):
                found.setdefault(size, line)
                break
    return [(size, found[size]) for size in SizeClass if size in found]


def parse_search(description: str | None) -> dict[str, list[str]]:
    """The lines the job search saves in its text (``Where: Remote, India.``) as lists."""
    labels = {"Where": "regions", "Kind of company": "kind", "Avoid": "avoid",
              "Roles I want": "roles"}  # fmt: skip
    out: dict[str, list[str]] = {}
    for line in (description or "").splitlines():
        for label, key in labels.items():
            if line.startswith(f"{label}: "):
                text = line[len(label) + 2 :].rstrip(".").strip()
                out[key] = (
                    [text] if key in ("kind", "avoid") else [t for t in text.split(", ") if t]
                )
    return out


def _line_with(text: str, needle: str) -> str | None:
    """The first line of ``text`` that holds ``needle`` (case aside), cut to a quote."""
    wanted = needle.casefold()
    for raw in text.splitlines():
        if wanted in raw.casefold():
            quote = cut(raw)
            return quote if quote_in(quote, text) else None
    return None


def _ref(origin: Origin, quote: str) -> dict[str, str]:
    return {"kind": origin.kind, "label": origin.label, "quote": cut(quote)}


def _sug(
    value: Any,
    sources: Iterable[Mapping[str, str]] = (),
    reason: str | None = None,
    group: SuggestionGroup | None = None,
) -> dict[str, Any]:
    out = {"value": value, "sources": [dict(s) for s in sources], "reason": reason}
    if group:
        out["group"] = group
    return out


def _found(body: Mapping[str, Any] | None, *, one_of: bool) -> list[dict[str, Any]]:
    """The suggestions in one finding: an option each when sources disagree (best first), one
    when they agree, an item each for a list."""
    if not body or body.get("status") == "missing":
        return []
    if body.get("status") == "choose":
        return [_sug(o["value"], o["sources"]) for o in body["options"][:MAX_OPTIONS]]
    items = body.get("items")
    if not one_of and isinstance(items, list):
        return [_sug(i["value"], i["sources"]) for i in items]
    value = body.get("value")
    if isinstance(value, list):
        return [_sug(v, body.get("sources", [])) for v in value]
    return [_sug(value, body.get("sources", []))]


def _dedupe(found: list[dict[str, Any]], key: Any = norm) -> list[dict[str, Any]]:
    seen: set[str] = set()
    out = []
    for s in found:
        k = key(s["value"])
        if k and k not in seen:
            seen.add(k)
            out.append(s)
    return out


def quick_years(track: Track = Track.ENGINEERING) -> list[dict[str, Any]]:
    answers = CORPORATE_YEARS_ANSWERS if track is Track.CORPORATE else YEARS_ANSWERS
    return [{"value": n, "label": f"{n} year" if n == 1 else f"{n} years"} for n in answers]


def quick_overlap() -> list[dict[str, Any]]:
    return [
        {
            "value": f"{h} hours with {z} time",
            "label": f"{h} hours with {z} time",
            "group": f"{z} time",
        }
        for z in OVERLAP_ZONES
        for h in OVERLAP_HOURS
    ]


def _quick(texts: Iterable[str]) -> list[dict[str, Any]]:
    return [{"value": t, "label": t} for t in texts]


def _options_places(track: Track = Track.ENGINEERING) -> list[dict[str, str]]:
    places: tuple[str, ...] = PLACES
    if track is Track.CORPORATE:
        places = (*PLACES[:2], *CORPORATE_CITIES, *PLACES[2:])
    return [{"value": p, "label": PLACE_LABELS.get(p, p)} for p in places]


def _options_sizes() -> list[dict[str, str]]:
    return [{"value": c.value, "label": LABELS[c]} for c in SizeClass]


def build_suggestions(
    findings: Mapping[str, Any],
    drafted: Mapping[str, Any],
    origins: Sequence[Origin],
    profile: Mapping[str, Any],
    search: Mapping[str, Any],
    *,
    year: int,
) -> list[dict[str, Any]]:
    """The sections of the suggestions screen. ``findings``: the kept draft's verified facts
    (``domain.findings.build_findings``); ``drafted``: its profile fields; ``origins``: the
    sources it read; ``profile``: the saved sender profile; ``search``: what the active job search
    saves (``target_titles``, ``icp_description``, ``size_classes``), for ``current``."""
    facts: Mapping[str, Any] = findings.get("fields", {})
    resumes = [o for o in origins if o.kind == "resume"]
    texts = [o for o in origins if o.kind != "github"]
    track, _ = assign_track(profile, resumes[0].text if resumes else None, year)
    seen = glance(resumes[0].text, year, track=track) if resumes else None
    saved = parse_search(search.get("icp_description"))
    sizes_now = [str(c) for c in (search.get("size_classes") or [])]
    current: dict[str, Any] = {
        **{k: profile.get(k) for k in (
            "signature_name", "signature_title", "years", "location", "narrative",
            "technologies", "case_studies", "contact_info", "roles_sought", "notice_period",
            "overlap_hours")},
        "target_titles": list(search.get("target_titles") or []),
        "regions": saved.get("regions", []),
        "company_sizes": sizes_now,
        "kind": (saved.get("kind") or [""])[0],
        "avoid": (saved.get("avoid") or [""])[0],
    }  # fmt: skip
    suggestions: dict[str, list[dict[str, Any]]] = {}

    # ---- you
    name = _found(facts.get("signature_name"), one_of=True)
    if not name and seen and seen.name and resumes:
        line = _line_with(resumes[0].text, seen.name)
        if line:
            name = [_sug(seen.name, [_ref(resumes[0], line)])]
    suggestions["signature_name"] = name
    title = _found(facts.get("signature_title"), one_of=True)
    drafted_title = str(drafted.get("signature_title") or "").strip()
    if not title and drafted_title:
        title = [_sug(drafted_title, reason="Written from your sources")]
    if not title and resumes:
        latest = held_roles(resumes[0].text, year, track)
        if latest:
            title = [
                _sug(
                    _TITLE_TAIL.sub("", latest[0].title).strip(" -\u2013\u2014|,"),
                    reason="Your latest role on your résumé",
                )
            ]
    suggestions["signature_title"] = title
    years = _found(facts.get("years"), one_of=True)
    if not years and resumes:
        worked = years_worked(resumes[0].text, year, track)
        if worked is not None:
            years = [_sug(worked, reason="Years since your first dated job")]
    suggestions["years"] = years
    where = _found(facts.get("location"), one_of=True)
    suggestions["location"] = where

    # ---- work
    story = str(drafted.get("narrative") or "").strip()
    suggestions["narrative"] = [_sug(story, reason="Summarised from your sources")] if story else []
    tech = _found(facts.get("technologies"), one_of=False)
    if not tech:
        for skill in seen.skills if seen else []:
            line = _line_with(resumes[0].text, skill)
            if line:
                tech.append(_sug(skill, [_ref(resumes[0], line)]))
    suggestions["technologies"] = tech
    wins = _found(facts.get("case_studies"), one_of=False)
    if not wins:
        wins = [
            _sug(str(c), reason="Taken from your sources")
            for c in drafted.get("case_studies") or []
        ]
    suggestions["case_studies"] = wins
    links = [_sug(r["quote"], [r]) for r in (facts.get("contact_info") or {}).get("sources", [])]
    for origin in resumes:
        # Only the person's own addresses: a repository or commit link stays in the source as
        # evidence of work (the proof page and achievements read the sources, not this list).
        listed = [str(x) for x in origin.facts.get("links") or []]
        orgs = github_orgs(listed)
        for link in listed:
            mine = own_link(link, origin.text, orgs)
            if mine:
                links.append(_sug(mine, reason="A link on your résumé"))
    suggestions["contact_info"] = _dedupe(
        links, lambda v: norm(v).removeprefix("https://").removeprefix("www.").rstrip("/")
    )

    # ---- search
    # Roles wanted: never an employer's grade ("Associate Manager GenAI"); a grade's line of
    # work still drives the titles in the same line of work. Each carries its ``group``.
    roles = [
        {**s, "group": "resume"}
        for s in (
            {**f, "value": clean_corporate_title(str(f["value"]))}
            if track is Track.CORPORATE
            else f
            for f in _found(facts.get("roles_sought"), one_of=False)
        )
        if looks_like_job_title(str(s["value"]), track)
        and not is_grade_title(str(s["value"]), track)
    ]
    held = resume_titles(resumes[0].text, seen.role if seen else "", track) if resumes else []
    skills = [str(s["value"]) for s in tech]
    # A grade with no line of work of its own ("Senior Associate") takes the skills' one.
    now = (
        line_of_work(held[0][0], skills if is_grade_title(held[0][0], track) else (), track)
        if held
        else ()
    )
    for n, (held_title, line) in enumerate(held):
        if not is_grade_title(held_title, track):
            quote = cut(line)
            refs = [_ref(resumes[0], quote)] if quote_in(quote, resumes[0].text) else []
            roles.append(
                _sug(held_title, refs, "Your current role", "current")
                if n == 0
                else _sug(held_title, refs, "A role on your résumé", "resume")
            )
        if n == 0:
            roles += [
                _sug(t, reason="Same line of work as your current role", group="same")
                for t in same_line_of(now, track)
            ]
    for earlier, _ in held[1:]:
        roles += [
            _sug(t, reason="Same line of work as an earlier role", group="same")
            for t in same_line(earlier, track)
        ]
    roles += [
        _sug(t, reason=f"Related to your current role: {why}", group="related")
        for t, why in related_lines_of(now)
    ]
    senior = bool(held) and seniority_of(held[0][0], track) in DECISION_LEVELS
    roles = _dedupe(roles, title_key)
    mark_preselected_roles(roles, track)
    suggestions["roles_sought"] = roles
    want_roles = [str(s["value"]) for s in roles] or list(current["roles_sought"] or [])
    suggestions["target_titles"] = [
        _sug(t, reason=USUAL_MANAGERS)
        for t in titles_to_write_to(
            want_roles, track, senior, startups=wants_startups(sizes_now, current["kind"])
        )
    ]
    mark_preselected_titles(suggestions["target_titles"], want_roles, track)

    places: list[dict[str, Any]] = []
    home = str(where[0]["value"]) if where else str(profile.get("location") or "")
    home_place = place_for(home) if home else None
    if home_place:
        refs = where[0]["sources"] if where else []
        if track is Track.CORPORATE:  # a city the search offers is ticked; Remote only offered
            for city in places_in(home, track):
                if city in CORPORATE_CITIES:
                    places.append({**_sug(city, refs, f"You live in {home}"), "preselect": True})
        places.append(_sug(home_place, refs, f"You live in {home}"))
    wanted = facts.get("geographic_focus") or {}
    wanted_values = (
        [o["value"] for o in wanted.get("options", [])]
        if wanted.get("status") == "choose"
        else [wanted["value"]]
        if wanted.get("value")
        else []
    )
    wanted_refs = [r for o in wanted.get("options", []) for r in o["sources"]] or wanted.get(
        "sources", []
    )
    for place in dict.fromkeys(p for v in wanted_values for p in places_in(str(v), track)):
        places.append(_sug(place, wanted_refs, "Where your sources say you want to work"))
    remote = next(
        (
            (o, m)
            for o in texts
            for m in [re.search(r"[^\n]*\bremote(?:ly)?\b[^\n]*", o.text, re.I)]
            if m
        ),
        None,
    )
    if remote:
        origin, hit = remote
        quote = cut(hit.group(0))
        places.append(_sug("Remote", [_ref(origin, quote)] if quote_in(quote, origin.text) else []))
    elif home_place:
        places.append(_sug("Remote", reason="Many roles are remote; you can look at those too"))
    suggestions["regions"] = _dedupe(places)

    sizes: list[dict[str, Any]] = []
    for item in (facts.get("search:company_sizes") or {}).get("items", []):
        sizes.append(_sug(str(item["value"]).casefold(), item["sources"]))
    for origin in resumes:
        for size, line in sizes_in_text(origin.text):
            quote = cut(line)
            sizes.append(
                _sug(size.value, [_ref(origin, quote)], "Inferred from your past employers")
            )
    suggestions["company_sizes"] = _dedupe(sizes)
    suggestions["kind"] = [
        _sug(i["value"], i["sources"]) for i in (facts.get("search:kind") or {}).get("items", [])
    ]
    suggestions["avoid"] = [
        _sug(i["value"], i["sources"]) for i in (facts.get("search:avoid") or {}).get("items", [])
    ]
    suggestions["notice_period"] = _found(facts.get("notice_period"), one_of=True)
    suggestions["overlap_hours"] = _found(facts.get("overlap_hours"), one_of=True)

    out: list[dict[str, Any]] = []
    for section, label in SECTIONS:
        fields = []
        for sec, key, flabel, required, kind in FIELDS:
            if sec != section:
                continue
            found = suggestions.get(key, [])
            if key in LIST_MOST:
                found = found[: LIST_MOST[key]]
            have = current.get(key)
            missing = not found and not have
            field: dict[str, Any] = {
                "key": key, "label": flabel, "required": required, "kind": kind,
                "suggestions": found, "missing": missing, "current": have,
            }  # fmt: skip
            if key == "regions":
                field["options"] = _options_places(track)
            elif key == "company_sizes":
                field["options"] = _options_sizes()
            quick = _quick_answers(key, track) if missing else []
            if quick:
                field["quick_answers"] = quick
                field["allow_other"] = key in ("notice_period", "overlap_hours", "kind", "avoid")
            fields.append(field)
        out.append({"key": section, "label": label, "fields": fields})
    return out


def quick_answers_for(track: Track) -> dict[str, list[dict[str, Any]]]:
    """The one-tap answers for years, kind and avoid, for a profile with no kept draft."""
    return {k: _quick_answers(k, track) for k in ("years", "kind", "avoid")}


def _quick_answers(key: str, track: Track) -> list[dict[str, Any]]:
    corporate = track is Track.CORPORATE
    if key == "notice_period":
        return _quick(NOTICE_ANSWERS)
    if key == "overlap_hours":
        return quick_overlap()
    if key == "years":
        return quick_years(track)
    if key == "kind":
        return _quick(CORPORATE_KIND_ANSWERS if corporate else KIND_ANSWERS)
    if key == "avoid":
        return _quick(CORPORATE_AVOID_ANSWERS if corporate else AVOID_ANSWERS)
    if key == "regions":
        return [{"value": o["value"], "label": o["label"]} for o in _options_places(track)[:5]]
    if key == "company_sizes":
        return _options_sizes()
    return []
