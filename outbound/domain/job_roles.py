"""A company's open roles, matched against what a job seeker looks for (no I/O).

Research keeps a list of real open roles (from the company's public job board, else read off
its careers page) so the fit can be judged from them and a note may name one. Everything here is
plain code with tests:

- ``matches`` decides whether one title suits the person: by the words of the roles they look
  for, else the words of what they want, else a skill in the title; a sales, marketing,
  recruiting or customer-side title never suits an engineer. A corporate-track wish is matched
  by that track's families, and HR and talent titles are its own work;
- ``build_roles`` turns what a feed gave into the stored list: matches first, at most
  ``MAX_ROLES``, links only on https and on the board's host or the company's own domain;
- ``page_roles`` keeps a model's reading of a careers page only for titles the page really has,
  linked to the role's own page when the careers page links to one (``posting_link``);
- ``role_issues`` finds a note that names an open role the list does not hold.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from functools import cached_property
from typing import Any
from urllib.parse import urlsplit

from outbound.domain.domains import registrable_domain
from outbound.domain.enums import Track
from outbound.domain.private_terms import scrubbed
from outbound.domain.profile_lists import for_prompt, terms_of
from outbound.domain.ranking import is_commercial, is_hiring_role, normalise_title
from outbound.domain.resume_glance import HeldRole, held_roles
from outbound.domain.role_families import (
    close,
    families_in_text,
    families_of,
    is_false_friend,
    is_work_title,
    label,
    related,
)
from outbound.domain.track import track_of

MAX_ROLES = 50
MAX_NOTE_ROLES = 3  # what the note's writer is shown
MAX_CAREERS_PAGES = 2  # careers pages read directly for each role's own link
MIN_AGAIN_SECONDS = 600  # a re-read within ten minutes of the last is refused
REMOTE = ("yes", "no", "unknown")

_SPELLINGS = (
    (re.compile(r"\bfront end\b"), "frontend"),
    (re.compile(r"\bback end\b"), "backend"),
    (re.compile(r"\bfull stack\b"), "fullstack"),
    (re.compile(r"\bdev ops\b"), "devops"),
    (re.compile(r"\bsite reliability\b"), "sre"),
    (re.compile(r"\bmachine learning\b"), "ml"),
    (re.compile(r"\bgen ai\b|\bgenerative ai\b"), "genai"),
    (re.compile(r"\ba i\b"), "ai"),
    (re.compile(r"\bforward deployed\b"), "fde"),
)
# Words that say a title is an engineering one.
_ENGINEERING = frozenset(
    [
        "engineer",
        "engineers",
        "engineering",
        "developer",
        "developers",
        "programmer",
        "sre",
        "swe",
        "devops",
        "architect",
        "scientist",
    ]
)
# Words that carry no kind of work: seniority, joining words and the engineering nouns above.
_GENERIC = _ENGINEERING | frozenset(
    [
        "senior",
        "sr",
        "staff",
        "principal",
        "junior",
        "jr",
        "lead",
        "i",
        "ii",
        "iii",
        "iv",
        "the",
        "of",
        "and",
        "for",
        "a",
        "an",
        "in",
        "at",
        "to",
        "with",
        "&",
        "software",
        "remote",
    ]
)


def _canon(text: str) -> str:
    out = normalise_title(text)
    for pattern, spelling in _SPELLINGS:
        out = pattern.sub(spelling, out)
    return out


def _stem(word: str) -> str:
    return word[:-1] if len(word) > 3 and word.endswith("s") else word


def _words(text: str) -> set[str]:
    return {_stem(w) for w in _canon(text).split()}


def _distinct(text: str) -> set[str]:
    return {w for w in _words(text) if w not in _GENERIC and w not in {_stem(g) for g in _GENERIC}}


def _is_engineering(words: set[str]) -> bool:
    return bool(words & {_stem(w) for w in _ENGINEERING})


@dataclass(frozen=True)
class Wish:
    """What a job seeker looks for: roles, the words of what they want, their skills, and the
    words they describe their own work in (``about``: signature title and narrative)."""

    roles: tuple[str, ...] = ()
    themes: tuple[str, ...] = ()
    skills: tuple[str, ...] = ()
    about: tuple[str, ...] = ()
    held: tuple[HeldRole, ...] = ()  # the jobs their résumé lists, newest first
    track: Track = Track.ENGINEERING  # which families their history and the titles are read in

    @classmethod
    def from_profile(
        cls, profile: Mapping[str, Any], resume: str | None = None, year: int | None = None
    ) -> Wish:
        def items(value: Any) -> tuple[str, ...]:
            if isinstance(value, str):
                parts: Iterable[Any] = re.split(r"[;,\n]", value)
            elif isinstance(value, (list, tuple)):
                parts = value
            else:
                return ()
            return tuple(t for p in parts if (t := " ".join(str(p).split())))[:30]

        terms = terms_of(profile)  # a person's private words never reach a search
        profile = for_prompt(profile)
        resume = scrubbed(resume, terms)
        track = track_of(profile)
        return cls(
            track=track,
            roles=items(profile.get("roles_sought")),
            themes=items(profile.get("mission")),
            skills=items(profile.get("technologies")),
            about=(
                *items(profile.get("signature_title")),
                *([narrative] if isinstance(narrative := profile.get("narrative"), str) else []),
            ),
            held=tuple(held_roles(resume, year or date.today().year, track)),
        )

    def families(self) -> tuple[set[str], dict[str, str]]:
        """``_families``, worked out once: a list of roles asks for it once a title."""
        return self._families

    @cached_property
    def _families(self) -> tuple[set[str], dict[str, str]]:
        """(their main line of work, the other families they have worked in, each with why).
        The roles they chose win; else their latest jobs on the résumé; else their own title.
        Earlier jobs, their headline and their signature skills are history."""
        main: set[str] = set()
        for role in self.roles:  # what they chose to look for wins
            main |= set(families_of(role, self.track))
        if not main and self.held:  # else their current line of work: the latest jobs
            latest = self.held[0].end
            for job in self.held:
                if job.end >= latest - 1:
                    main |= set(families_of(job.title, self.track))
        if not main:  # no résumé: what they call themselves
            for text in self.about[:1]:
                main |= set(families_of(text, self.track))
        history: dict[str, str] = {}
        for job in self.held:  # earlier lines of work
            for family in families_of(job.title, self.track):
                history.setdefault(family, f"you have worked in {label(family)}")
        for text in (*self.about, *self.skills):
            for family in sorted(families_in_text(text, self.track)):
                history.setdefault(family, f"your experience includes {label(family)}")
        return main, {f: why for f, why in history.items() if not any(close(f, m) for m in main)}


# Jobs that sit beside engineers without being engineering: product, programme and project
# management, analysis and testing. "Forward Deployed Product Manager" is not a forward deployed
# engineer. Each with the family that makes it the person's own work.
_OTHER_JOBS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b(?:product|program|programme|project|delivery) (?:manager|owner|lead)\b"), ""),
    (
        re.compile(r"\b(?:success|account|community|marketing|sales) (?:manager|lead|executive)\b"),
        "",
    ),
    (re.compile(r"\banalyst\b"), "analytics"),
    (re.compile(r"\b(?:qa|quality assurance|tester|sdet)\b"), "qa"),
)


def _another_job(title: str, wish: Wish) -> bool:
    """The title is a job of another kind than the person looks for (or does now)."""
    canon = _canon(title)
    wanted = wish.roles or (*(j.title for j in wish.held[:1]), *wish.about[:1])
    main = wish.families()[0]
    return any(
        pattern.search(canon)
        and family not in main
        and not any(pattern.search(_canon(w)) for w in wanted)
        for pattern, family in _OTHER_JOBS
    )


# Pages that list or sell jobs, read as if each headline were a role.
_NOT_A_ROLE = re.compile(
    r"\bjobs (?:in|near)\b|\bjobs$|\bvacancies\b|\bsalar(?:y|ies)\b|\binterview questions\b"
    r"|\bjob description\b|\b(?:resume|cv) (?:builder|examples?|templates?|samples?)\b"
    r"|^(?:build|create|write) (?:a|an|your)\b|^how to\b",
    re.IGNORECASE,
)


def is_listing_title(title: str) -> bool:
    """An aggregator's or advice page's headline, not a role anyone can apply to."""
    return bool(_NOT_A_ROLE.search(" ".join(title.split())))


@dataclass(frozen=True)
class RoleMatch:
    strength: int  # 0 none, 1 a skill, 2 related, 3 same line of work
    why: str = ""  # one line a person reads


# Words of what someone wants that name no kind of corporate work.
_CORPORATE_THEME_NOISE = frozenset(
    """manager management lead leader head senior director specialist analyst associate executive
    partner team work working role job global company companies business india want with that
    this from more people""".split()  # noqa: SIM905 - a word list reads better as text
)


# Management jobs a corporate seeker who looks for management or operations roles also fits
# (common in small companies, where one person runs operations, people and finance).
_MANAGEMENT_ROLE = re.compile(
    r"\b(?:operations?|management|general manager|chief of staff|programme|program|"
    r"head of|director)\b",
    re.I,
)
_MANAGEMENT_TITLE = re.compile(
    r"\b(?:(?:head|director|vp|vice president|manager|lead) (?:of )?(?:business )?operations?"
    r"|operations? (?:manager|lead|head|director)|chief of staff|chief operating officer"
    r"|head of finance|finance (?:manager|head)|(?:programme|program) (?:manager|lead)"
    r"|general manager|people operations (?:manager|lead|head))\b",
    re.I,
)


def _management_match(title: str, wish: Wish) -> RoleMatch:
    """Only for a person who looks for a generalist management or operations role of their own
    (an Operations Manager, a General Manager): a sought role that names a family of work
    (HR operations, total rewards) does not count, so a specialist's "Manager" roles never open
    this to a programme or operations manager of another line."""
    generalist = any(
        _MANAGEMENT_ROLE.search(r) and not families_of(r, wish.track) for r in wish.roles
    )
    if not generalist:
        return RoleMatch(0)
    if _MANAGEMENT_TITLE.search(title):
        return RoleMatch(2, "A management role close to what you look for")
    return RoleMatch(0)


def _corporate_match(title: str, wish: Wish, team: str) -> RoleMatch:
    """``role_match`` for the corporate track: its families, with HR, talent and analyst titles
    counting as work; selling, recruiting and engineering titles never do, unless the person
    asked for that role by name."""
    words = _words(title)
    for role in wish.roles:
        distinct = _distinct(role)
        if distinct and distinct <= words:
            if is_false_friend(title, wish.track) and not is_false_friend(role, wish.track):
                continue
            return RoleMatch(3, f"A role you look for: {role}")
    if is_false_friend(title, wish.track):
        return RoleMatch(0)
    families = families_of(title, wish.track)
    main, history = wish.families()
    for family in families:
        if family in main:
            return RoleMatch(3, f"Same line of work: {label(family)}")
    for family in families:
        for m in sorted(main):
            if why := related(m).get(family):
                return RoleMatch(2, f"Related to your {label(m)} work: {why}")
    for family in families:  # only jobs they held, never a word in their narrative
        if family in history and history[family].startswith("you have worked"):
            return RoleMatch(2, f"Related: {history[family]}")
    if managed := _management_match(title, wish):
        return managed
    if not is_work_title(title, wish.track):
        return RoleMatch(0)
    themed = {
        w
        for text in wish.themes
        for w in _distinct(text)
        if len(w) >= 4 and w not in _CORPORATE_THEME_NOISE
    }
    if themed & words:
        return RoleMatch(2, f"Close to what you want: {', '.join(sorted(themed & words))}")
    canon = f" {_canon(f'{title} {team}')} "
    for skill in wish.skills:
        tool = _canon(skill)
        if len(tool) >= 2 and f" {tool} " in canon:
            return RoleMatch(1, f"Mentions {skill}, a skill of yours")
    return RoleMatch(0)


def role_match(title: str, wish: Wish, team: str = "") -> RoleMatch:
    """How close a title is to the person's line of work, by code and never a model:
    3 the same role or family as the roles they look for (``role_families``: "Agentic AI
    Engineer" and "Forward Deployed Engineer" for a GenAI engineer), 2 a related family or one
    they have worked in, or a theme they want, 1 a skill of theirs in the title or team, 0
    unrelated, customer-side or not engineering. Seniority words never matter. A corporate-track
    wish is judged by ``_corporate_match``."""
    if wish.track is Track.CORPORATE:
        return RoleMatch(0) if is_listing_title(title) else _corporate_match(title, wish, team)
    if (
        is_listing_title(title)
        or is_hiring_role(normalise_title(title))
        or _another_job(title, wish)
    ):
        return RoleMatch(0)
    families = families_of(title)
    if is_commercial(title) and not {"ai_apps", "fde"} & set(families):
        return RoleMatch(0)
    words = _words(title)
    engineering = _is_engineering(words) or bool(families)
    for role in wish.roles:
        distinct = _distinct(role)
        if distinct and distinct <= words:
            return RoleMatch(3, f"A role you look for: {role}")
        if not distinct and engineering and _is_engineering(_words(role)):
            return RoleMatch(3, f"A role you look for: {role}")
    main, history = wish.families()
    for family in families:
        if any(close(family, m) for m in main):
            return RoleMatch(3, f"Same line of work: {label(family)}")
    for family in families:
        for m in sorted(main):
            why = related(m).get(family)
            if why:
                return RoleMatch(2, f"Related to your {label(m)} work: {why}")
    for family in families:
        if family in history:
            return RoleMatch(2, f"Related: {history[family]}")
    if engineering:
        themed = {w for text in wish.themes for w in _distinct(text) if len(w) >= 4}
        if themed & words:
            return RoleMatch(2, f"Close to what you want: {', '.join(sorted(themed & words))}")
    canon = f" {_canon(f'{title} {team}')} "
    for skill in wish.skills:
        tool = _canon(skill)
        if engineering and len(tool) >= 2 and f" {tool} " in canon:
            return RoleMatch(1, f"Mentions {skill}, a skill of yours")
    return RoleMatch(0)


def match_strength(title: str, wish: Wish, team: str = "") -> int:
    """``role_match``'s strength alone."""
    return role_match(title, wish, team).strength


def matches(title: str, wish: Wish) -> bool:
    return match_strength(title, wish) > 0


@dataclass(frozen=True)
class Posting:
    """One open role as a feed gives it (before matching)."""

    title: str
    place: str = ""
    remote: str = "unknown"
    team: str = ""
    published: str = ""
    url: str = ""


def _clean(text: object, limit: int) -> str:
    return " ".join(str(text or "").split())[:limit]


def iso_date(value: object) -> str:
    """YYYY-MM-DD from an ISO date or time, else an empty string."""
    text = str(value or "").strip()[:10]
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        return ""


def safe_url(url: str, hosts: Iterable[str], company_domain: str) -> str:
    """The link only if it is https and on one of ``hosts`` or the company's own domain."""
    try:
        parts = urlsplit(url.strip())
        host = (parts.hostname or "").lower()
    except ValueError:
        return ""
    if parts.scheme != "https" or not host or parts.username or parts.password:
        return ""
    own = registrable_domain(company_domain)
    if host in {h.lower() for h in hosts} or (own and registrable_domain(host) == own):
        return url.strip()[:500]
    return ""


def build_roles(
    postings: Sequence[Posting],
    wish: Wish,
    *,
    source: str,
    hosts: Iterable[str],
    company_domain: str,
    listed_on: str = "",
) -> list[dict[str, Any]]:
    """The stored list: matches first (the strongest first, a feed's order within a strength),
    at most ``MAX_ROLES``. A title is kept once per place."""
    rows: list[tuple[int, dict[str, Any]]] = []
    seen: set[tuple[str, str]] = set()
    for posting in postings:
        title = _clean(posting.title, 200)
        place = _clean(posting.place, 120)
        key = (title.casefold(), place.casefold())
        if not title or key in seen or is_listing_title(title):
            continue
        seen.add(key)
        matched = role_match(title, wish, _clean(posting.team, 100))
        strength = matched.strength
        rows.append(
            (
                strength,
                {
                    "title": title,
                    "place": place,
                    "remote": posting.remote if posting.remote in REMOTE else "unknown",
                    "team": _clean(posting.team, 100),
                    "published": iso_date(posting.published),
                    # A posting with no link of its own points at the page that listed it.
                    "url": safe_url(posting.url, hosts, company_domain)
                    or safe_url(listed_on, [urlsplit(listed_on).hostname or ""], company_domain),
                    "source": source,
                    "match": strength > 0,
                    "why": matched.why,
                    # The board's public page that listed the role: the link when it has none of
                    # its own. Left out unless set, so older records stay as they were.
                    **({"listed_on": listed_on} if listed_on else {}),
                },
            )
        )
    # Every posting is scored before any is cut: matches (strongest first) stay ahead of the
    # rest, so the cap never drops a match for a non-match. Stable: feed order within a strength.
    rows.sort(key=lambda r: -r[0])
    return [row for _, row in rows[:MAX_ROLES]]


_TOKEN = re.compile(r"[a-z0-9]+")
_LISTING_PATHS = {"", "jobs", "careers", "career", "join", "join-us", "openings", "positions"}


def _tokens(text: str) -> list[str]:
    return _TOKEN.findall(text.casefold())


def _own_page(url: str, company_domain: str) -> list[str] | None:
    """The words of the last part of a link's path when the link is on the company's own site
    and is not just a listing page ("/jobs", "/careers"); else None."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    own = registrable_domain(company_domain)
    if parts.scheme != "https" or not own or registrable_domain(parts.hostname or "") != own:
        return None
    path = parts.path.strip("/")
    if path.casefold() in _LISTING_PATHS:
        return None
    return _tokens(path.rsplit("/", 1)[-1])


def posting_link(
    title: str, place: str, links: Sequence[tuple[str, str]], company_domain: str
) -> str:
    """The role's own page among a careers page's links (words, address), or "" when none is
    clear. A link counts when its words are the title (a place may follow) or the last part of
    its path spells the title. Several such links ("Engineer, France", "Engineer, Spain") are
    told apart by the place; still several and none exact, nothing is guessed."""
    want = _tokens(title)
    if not want:
        return ""
    wanted, near = set(want), place.casefold()
    exact: list[str] = []
    close: list[str] = []
    for words, url in links:
        slug = _own_page(url, company_domain)
        if slug is None:
            continue
        said = _tokens(words)
        if said == want or slug == want:
            exact.append(url)
        elif (said[: len(want)] == want and len(said) - len(want) <= 4) or (
            set(slug) >= wanted and len(slug) - len(want) <= 3
        ):
            close.append(url)
    for found in (exact, close):
        unique = list(dict.fromkeys(found))
        if len(unique) == 1:
            return unique[0]
        if unique and near:
            placed = [u for u in unique if set(_tokens(near)) <= set(_tokens(u))]
            if len(placed) == 1:
                return placed[0]
        if unique:
            return ""  # several look alike: the careers page is safer than a wrong posting
    return ""


def page_roles(
    claimed: Iterable[Mapping[str, Any]],
    pages: Mapping[str, str],
    wish: Wish,
    company_domain: str,
    links: Sequence[tuple[str, str]] = (),
) -> list[dict[str, Any]]:
    """Roles a model read off the careers text, kept only when the title really occurs in a
    page's text (so a made-up role is dropped). The link is the role's own page when the
    careers page links to it (``links``: words and address of each link on the pages read),
    else the page it was found on."""
    flat = {url: _clean(text, 200_000).casefold() for url, text in pages.items()}
    postings: list[Posting] = []
    for item in claimed:
        title = _clean(item.get("title"), 200)
        if len(title) < 3:
            continue
        found = next((u for u, text in flat.items() if title.casefold() in text), None)
        if found is None:
            continue
        place = _clean(item.get("place"), 120)
        remote = str(item.get("remote") or "unknown").lower()
        postings.append(
            Posting(
                title,
                place,
                remote if remote in REMOTE else "unknown",
                url=posting_link(title, place, links, company_domain) or found,
            )
        )
    host = urlsplit(company_domain if "//" in company_domain else f"//{company_domain}").hostname
    # The page a role was read on is a link that was read: allowed whatever its host.
    page_hosts = [urlsplit(u).hostname or "" for u in pages]
    return build_roles(
        postings,
        wish,
        source="page",
        hosts=[host or company_domain, *page_hosts],
        company_domain=company_domain,
    )


def matching(roles: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    return [r for r in roles if r.get("match")]


def roles_for_note(research: Mapping[str, Any]) -> list[Mapping[str, Any]] | None:
    """The matching roles a note's writer is shown (at most three), or None when this company's
    roles were never read (a seller's, or an older lead)."""
    roles = research.get("open_roles")
    if not isinstance(roles, list):
        return None
    return matching([r for r in roles if isinstance(r, Mapping)])[:MAX_NOTE_ROLES]


def best_role(research: Mapping[str, Any] | None, note: str = "") -> dict[str, str] | None:
    """The matching role the note was written for as {title, place, url}, for the Review screen:
    the shown role whose title the note names, else the first."""
    shown = roles_for_note(research or {})
    if not shown:
        return None
    text = note.lower()
    first = next(
        (r for r in shown if str(r.get("title") or "").strip() and str(r["title"]).lower() in text),
        shown[0],
    )
    shown_role = {
        "title": str(first.get("title") or ""),
        "place": str(first.get("place") or ""),
        "url": str(first.get("url") or ""),
    }
    if first.get("listed_on"):
        shown_role["listed_on"] = str(first["listed_on"])
    return shown_role


def roles_evidence(research_roles: object, limit: int = 15) -> str:
    """The roles as the fit judgement reads them: one line each, matches first."""
    if not isinstance(research_roles, list):
        return ""
    lines = []
    for role in research_roles[:limit]:
        if not isinstance(role, Mapping):
            continue
        place = role.get("place") or "place not given"
        remote = role.get("remote") or "unknown"
        mark = "suits the person" if role.get("match") else "does not obviously suit"
        lines.append(f"- {role.get('title', '')} ({place}; remote: {remote}; {mark})")
    return "\n".join(lines)


# A note that calls a role open: "your open Staff Backend role", "the advertised X position".
_NAMED = re.compile(
    r"\b(?:open|advertised|listed|posted|vacant)\s+(?P<a>[A-Z][\w/&+.#-]*(?:\s+[\w/&+.#-]+){0,5}?)"
    r"\s+(?:role|position|opening|vacancy|job)\b"
    r"|\byour\s+(?P<b>[A-Z][\w/&+.#-]*(?:\s+[\w/&+.#-]+){0,5}?)\s+(?:role|position|opening|vacancy)\b"
)


def role_issues(body: str, roles: Sequence[Mapping[str, Any]] | None) -> list[str]:
    """Plain sentences for each open role the note names that is not in ``roles`` (the matching
    roles it was shown). ``roles`` None means the roles were never read: nothing is checked."""
    if roles is None:
        return []
    shown = [_words(str(r.get("title") or "")) for r in roles]
    problems: list[str] = []
    for found in _NAMED.finditer(body):
        named = (found.group("a") or found.group("b") or "").strip()
        words = _words(named)
        if not words or any(words <= title for title in shown):
            continue
        problems.append(
            f'The note names "{named}" as an open role, but that is not in the open roles list. '
            "Name only a listed role, exactly as titled, or none."
        )
    return problems
