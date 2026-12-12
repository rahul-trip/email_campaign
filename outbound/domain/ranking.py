"""Ordering a company's candidate contacts against the campaign's wanted job titles.

Simple on purpose: abbreviations are spelled out, a wanted title matches when all its words
appear in the person's title, and ties fall back to seniority. An operator-given person always
comes first, because the operator chose them.

A job seeker on the corporate track writes to HR, operations and talent leaders, so for them
"people", "talent" and "partner" are not marks against a title, and the titles that never hire
(``role_families.NEVER_TARGET``) are.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Sequence
from dataclasses import dataclass

from outbound.domain.entities import Contact
from outbound.domain.enums import ContactSource, Track
from outbound.domain.role_families import NEVER_TARGET
from outbound.domain.title_match import match_title

_ABBREVIATIONS = {
    "ceo": "chief executive officer",
    "cto": "chief technology officer",
    "cfo": "chief financial officer",
    "coo": "chief operating officer",
    "cio": "chief information officer",
    "cmo": "chief marketing officer",
    "cpo": "chief product officer",
    "cro": "chief revenue officer",
    "svp": "senior vice president",
    "evp": "executive vice president",
    "vp": "vice president",
    "md": "managing director",
}

# Lower is more senior. The label is stored on the contact as ``seniority``.
# C-level comes before vice president (a "vice president" is not a "president").
_LEVELS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "c_level",
        re.compile(
            r"\bchief\b|\b(?:co ?)?founders?\b|\bowner\b|(?<!vice )\bpresident\b"
            r"|managing director|\bpartner\b"
            # Founder and managing director in other languages: Gründer, fondateur, fundador,
            # Geschäftsführer.
            r"|\bgr[uü]nder(?:in)?\b|\b(?:co ?)?fondat(?:eur|rice)\b|\b(?:co ?)?fundador(?:a)?\b"
            r"|\bgesch[aä]ftsf[uü]hrer(?:in)?\b"
        ),
    ),
    ("vp", re.compile(r"\bvice president\b")),
    ("director", re.compile(r"\bdirector\b|\bhead of\b")),
    ("manager", re.compile(r"\bmanager\b|\blead\b")),
)
_FILLER = frozenset({"of", "the", "and", "for", "&", "at", "in"})
OTHER = "other"


# The corporate track's: CPO is the people officer there, and HR is spelled one way.
_CORPORATE_ABBREVIATIONS = {
    **_ABBREVIATIONS,
    "chro": "chief human resources officer",
    "cpo": "chief people officer",
    "hr": "human resources",
    "hrbp": "human resources business partner",
    "ta": "talent acquisition",
    "gbs": "global business services",
}
_CORPORATE_PHRASES = (
    (re.compile(r"\bl ?& ?d\b"), "learning and development"),
    (re.compile(r"\bc ?& ?b\b"), "compensation and benefits"),
)


def normalise_title(title: str, track: Track = Track.ENGINEERING) -> str:
    text, abbreviations = title.lower(), _ABBREVIATIONS
    if track is Track.CORPORATE:
        abbreviations = _CORPORATE_ABBREVIATIONS
        for pattern, spelled in _CORPORATE_PHRASES:
            text = pattern.sub(spelled, text)
    words = re.findall(r"[^\W_]+|&", text)  # unicode letters: "Gründer" stays one word
    return " ".join(abbreviations.get(word, word) for word in words)


# Nouns that make a phrase a job and not a kind of company ("BESS integrators", "VPP platforms").
_ROLE_NOUNS = frozenset(
    """chief officer president founder cofounder owner partner director head manager lead
    principal engineer developer analyst scientist architect consultant specialist trader
    strategist advisor adviser executive coordinator administrator controller planner buyer
    procurement recruiter recruiting recruitment talent hr sourcer staffing""".split()  # noqa: SIM905 - a long word list reads better as text
)


def is_role(title: str, track: Track = Track.ENGINEERING) -> bool:
    """Whether a wanted "job title" names a job. A search for people titled "BESS
    integrators" finds nobody, so such an entry is flagged when a campaign is saved and left
    out of the people search."""
    words = normalise_title(title, track).split()
    return any(w in _ROLE_NOUNS or w.removesuffix("s") in _ROLE_NOUNS for w in words)


# Words of a wanted title that find recruiting and people staff: they rarely buy, and the
# drafts go to them.
_HIRING = re.compile(
    r"\b(?:recruit\w*|talent|sourc(?:er|ing)|hr|human resources|people (?:partner|ops|operations)|"
    r"staffing)\b"
)


def is_hiring_role(title: str) -> bool:
    """Whether a wanted job title finds recruiters, talent or HR staff."""
    return bool(_HIRING.search(title.lower()))


def _words(title: str, track: Track = Track.ENGINEERING) -> set[str]:
    return set(normalise_title(title, track).split()) - _FILLER


# A job seeker writes to whoever hires engineers. A title with one of these words works on the
# customer side of a company, not on its engineers ("Head of Solutions Engineering" sells), and
# does not match an engineering title however many of its words agree.
_COMMERCIAL = re.compile(
    r"\b(?:solutions?|sales|support|customers?|success|field|pre sales|presales|partners?|people|"
    r"talent|marketing)\b"
)
_FOUNDER = re.compile(
    r"\b(?:co ?)?founders?\b|\bowner\b|\bgr[uü]nder(?:in)?\b|\b(?:co ?)?fondat(?:eur|rice)\b"
    r"|\b(?:co ?)?fundador(?:a)?\b"
)


def is_commercial(title: str | None) -> bool:
    """Whether a title has a commercial or customer-side word (solutions, sales, support,
    customer, success, field, pre-sales, partner, people, talent, marketing)."""
    return bool(_COMMERCIAL.search(normalise_title(title or "")))


# The corporate track: only selling is the customer side.
_CORPORATE_COMMERCIAL = re.compile(r"\b(?:sales|presales|pre sales|marketing|customer success)\b")
_NEVER = re.compile(rf"\b(?:{'|'.join(NEVER_TARGET)})\b")
# Never-target words other than the chief executive's own title.
_NEVER_OTHER = re.compile(
    rf"\b(?:{'|'.join(w for w in NEVER_TARGET if w != 'chief executive officer')})\b"
)
_PEOPLE_WORK = re.compile(r"\b(?:human resources|people|talent|rewards|compensation|learning)\b")
_PEOPLE_FUNCTION = re.compile(
    r"\b(?:human resources|hr|people|talent|rewards|compensation|benefits|recruiter|recruiting|"
    r"recruitment|learning)\b"
)
# Titles with "partner" or "owner" that are not a firm's partner or owner.
_NOT_AN_OWNER = re.compile(
    r"\b(?:business|human resources|people|talent) partner\b|\bprocess owner\b"
)


# The chief executive, who hires in a small company: allowed when the seeker chose start-ups.
_CHIEF_EXECUTIVE = re.compile(r"\bchief executive officer\b")


def asks_for_executives(wanted_titles: Sequence[str]) -> bool:
    """Whether a corporate seeker's titles to write to name the chief executive (they are added
    when the seeker chooses start-ups, where the CEO or a founder hires)."""
    return any(_CHIEF_EXECUTIVE.search(normalise_title(t, Track.CORPORATE)) for t in wanted_titles)


def never_target(title: str | None, executives: bool = False) -> bool:
    """For a corporate job seeker: a title that never hires for HR, operations or learning
    (sales, software, legal, the chiefs of other functions). A founder, and anyone whose title
    names people work, is not one; nor is the chief executive when ``executives`` (start-ups)."""
    text = normalise_title(title or "", Track.CORPORATE)
    if executives and _CHIEF_EXECUTIVE.search(text) and not _NEVER_OTHER.search(text):
        return False
    return bool(_NEVER.search(text) and not _PEOPLE_WORK.search(text) and not _FOUNDER.search(text))


def _off_side(title: str, target: str, corporate: bool = False) -> bool:
    """For a job seeker: the person's title is commercial, or a recruiter's, and the wanted title
    is not. Such a person matches only a title the seeker asked for in those words."""
    if corporate:  # HR and talent people are who hire there
        return never_target(title) and not never_target(target)
    return (is_commercial(title) and not is_commercial(target)) or (
        is_hiring_role(title) and not is_hiring_role(target)
    )


def _outranked(title: str | None, corporate: bool = False, executives: bool = False) -> bool:
    """For a job seeker: a title that does not hire for their work, below founders and CTOs."""
    if corporate:
        text = normalise_title(title or "", Track.CORPORATE)
        return never_target(title, executives) or bool(_CORPORATE_COMMERCIAL.search(text))
    text = normalise_title(title or "")
    return (is_commercial(title) or is_hiring_role(text)) and not _FOUNDER.search(text)


def seniority_of(title: str | None, track: Track = Track.ENGINEERING) -> str:
    text = normalise_title(title or "", track)
    if track is Track.CORPORATE:
        text = _NOT_AN_OWNER.sub("manager", text)
    for label, pattern in _LEVELS:
        if pattern.search(text):
            return label
    return OTHER


def _level_index(label: str) -> int:
    labels = [name for name, _ in _LEVELS]
    return labels.index(label) if label in labels else len(labels)


# A seller writes to whoever buys. A title with one of these back-office function words ("Head
# of IT Operations", "Director of Finance") is not the buyer of a trading or operations pitch,
# and does not match a wanted title that lacks the word, though all that title's words appear.
_BACK_OFFICE = re.compile(
    r"\b(?:it|information|technology|hr|human|people|talent|recruitment|finance|financial|"
    r"accounting|legal|counsel|compliance|audit|procurement|purchasing|marketing|"
    r"communications|facilities|payroll)\b"
)


def _back_office(title: str | None) -> frozenset[str]:
    return frozenset(_BACK_OFFICE.findall(normalise_title(title or "")))


def wanted_index(
    title: str | None,
    wanted: Sequence[str],
    *,
    seeker: bool = False,
    track: Track = Track.ENGINEERING,
) -> int:
    """Position of the first wanted title the person's title satisfies; ``len(wanted)`` if none.
    For a job seeker, a commercial or recruiting title satisfies only a wanted title of that
    kind (``_off_side``); for anyone else, a back-office function the wanted title does not
    name ("IT" in "Head of IT Operations" for "Head of Operations") does not satisfy it."""
    corporate = seeker and track is Track.CORPORATE
    reading = Track.CORPORATE if corporate else Track.ENGINEERING
    text = _words(title or "", reading)
    for index, target in enumerate(wanted):
        words = _words(target, reading)
        if not words or not words <= text:
            continue
        if seeker and _off_side(title or "", target, corporate):
            continue
        if not seeker and not _back_office(title) <= _back_office(target):
            continue
        return index
    return len(wanted)


DECISION_LEVELS = frozenset({"c_level", "vp", "director"})


def is_decision_maker(
    title: str | None,
    wanted: Sequence[str] = (),
    *,
    seeker: bool = False,
    track: Track = Track.ENGINEERING,
) -> bool:
    """Whether a person can decide to buy: they hold one of the campaign's wanted titles, or are
    a founder, owner, C-level, vice president, director or head of. An engineer or a manager
    is not, and nobody without a title can be known to be."""
    if not (title or "").strip():
        return False
    if wanted_index(title, wanted, seeker=seeker, track=track) < len(wanted):
        return True
    # Synonyms, abbreviations and word order count too (``title_match``).
    if seeker and any(match_title(t, title).matches for t in wanted):
        return True
    # A job seeker's commercial or recruiting title decides nothing about engineers.
    corporate = seeker and track is Track.CORPORATE
    level = seniority_of(title, track if corporate else Track.ENGINEERING)
    if (
        corporate
        and _PEOPLE_FUNCTION.search(normalise_title(title or "", Track.CORPORATE))
        and "business partner" not in (title or "").lower()
    ):
        # HR, talent, rewards and people-operations staff (a manager, a lead, a recruiter) are
        # who a corporate seeker writes to, whatever their level.
        return not never_target(title)
    return level in DECISION_LEVELS and not (seeker and _outranked(title, corporate))


def can_be_written_to(
    contact: Contact,
    wanted: Sequence[str],
    chosen_ids: Collection[str] = (),
    *,
    first_counts: bool = False,
    seeker: bool = False,
    track: Track = Track.ENGINEERING,
) -> bool:
    """Whether an email may be written to this person: a decision-maker, or someone the operator
    chose (added, gave an address or a consent for). With ``first_counts`` the person ranked
    first also counts: once a lead has been ranked, that is a decision-maker or a person the
    operator moved to the front ("write to someone else")."""
    return (
        contact.source is ContactSource.OPERATOR
        or contact.id in chosen_ids
        or (first_counts and contact.rank == 1)
        or is_decision_maker(contact.title, wanted, seeker=seeker, track=track)
    )


def is_people_function(title: str | None) -> bool:
    """Whether a title is HR, people, talent, rewards or recruiting work."""
    text = normalise_title(title or "", Track.CORPORATE)
    return bool(_PEOPLE_FUNCTION.search(text)) and not never_target(title)


_COUNTRY_CODES = {
    "india": "in", "united kingdom": "uk", "uk": "uk", "britain": "uk", "england": "uk",
    "united states": "us", "usa": "us", "us": "us", "canada": "ca", "australia": "au",
    "germany": "de", "france": "fr", "ireland": "ie", "singapore": "sg", "chile": "cl",
    "netherlands": "nl", "spain": "es", "italy": "it", "brazil": "br", "uae": "ae",
    "united arab emirates": "ae", "south africa": "za", "japan": "jp", "china": "cn",
    "delhi": "in", "mumbai": "in", "bangalore": "in", "bengaluru": "in", "gurgaon": "in",
    "gurugram": "in", "noida": "in", "hyderabad": "in", "pune": "in", "chennai": "in",
    "london": "uk", "dublin": "ie",
}  # fmt: skip


def focus_codes(region: str) -> frozenset[str]:
    """Country subdomain codes a seeker's geographic focus names ("Delhi NCR, India" gives in)."""
    text = f" {re.sub(r'[^a-z ]+', ' ', region.lower())} "
    return frozenset(c for name, c in _COUNTRY_CODES.items() if f" {name} " in text)


def is_abroad(url: str | None, region: str) -> bool:
    """Whether a LinkedIn address's country subdomain is outside the focus. No focus, no
    subdomain or ``www`` is unknown, never abroad."""
    focus = focus_codes(region)
    match = re.match(r"https?://([a-z]{2})\.linkedin\.com/", (url or "").lower())
    return bool(focus and match and match.group(1) not in focus and match.group(1) != "ww")


@dataclass(frozen=True)
class RankedContact:
    contact: Contact
    rank: int
    seniority: str


_HIRER_LEVELS = frozenset({"c_level", "vp", "director", "manager"})


def _hirer_tier(title: str | None, corporate: bool = False, executives: bool = False) -> int:
    """For a job seeker: 0 for who can answer about a role (managers, heads, directors, vice
    presidents, CTOs and founders, recruiters and talent staff), 1 for everyone else, such as an
    individual contributor, a title on the customer side or no title."""
    if is_hiring_role(normalise_title(title or "")):
        return 0
    level = seniority_of(title, Track.CORPORATE if corporate else Track.ENGINEERING)
    if level in _HIRER_LEVELS and not _outranked(title, corporate, executives):
        return 0
    return 1


def rank_contacts(
    contacts: Sequence[Contact],
    wanted_titles: Sequence[str],
    chosen_ids: Collection[str] = (),
    *,
    seeker: bool = False,
    track: Track = Track.ENGINEERING,
    region: str = "",
) -> list[RankedContact]:
    """Best first. Ranks are consecutive from 1.

    ``chosen_ids`` are people the operator picked without adding them: they gave an address
    or recorded a consent. Like a person the operator added, they come first, in the order the
    operator left them, so the email goes to the person whose consent or address it relies on.
    """

    corporate = seeker and track is Track.CORPORATE
    reading = Track.CORPORATE if corporate else Track.ENGINEERING
    executives = corporate and asks_for_executives(wanted_titles)
    asked = frozenset().union(*(_back_office(t) for t in wanted_titles))

    def key(contact: Contact) -> tuple[int, ...]:
        chosen = contact.source is ContactSource.OPERATOR or contact.id in chosen_ids
        if chosen:
            return (0, 0, 0, 0, 0, contact.rank, 0, 0, 0, 0)
        level = _level_index(seniority_of(contact.title, reading))
        if seeker and _outranked(contact.title, corporate, executives):
            level = _level_index(OTHER)  # founders and CTOs come first, whoever else was found
        tier = _hirer_tier(contact.title, corporate, executives) if seeker else 0
        wanted = wanted_index(contact.title, wanted_titles, seeker=seeker, track=track)
        # A seller's order: a wanted title first, then the buying functions before back-office
        # ones nobody asked for (IT, HR, finance, legal ...), then seniority.
        matched = 0 if wanted < len(wanted_titles) else 1
        off = 0 if seeker else int(bool(_back_office(contact.title) - asked))
        # A founder is a full match for any wish, so founders still lead the other chiefs.
        close = (
            -100
            if seeker and _FOUNDER.search(normalise_title(contact.title or ""))
            else (
                -max((match_title(t, contact.title).score for t in wanted_titles), default=0)
                if seeker
                else 0
            )
        )
        # A corporate seeker writes to HR, people and talent staff first, and to those in their
        # own country first (a profile address "in." or "uk." says where; "www." says nothing).
        hr = int(corporate and not is_people_function(contact.title))
        abroad = int(corporate and is_abroad(contact.linkedin_url, region))
        return (
            1,
            hr,
            abroad,
            tier,
            matched if not seeker else 0,
            off,
            wanted,
            level,
            close,
            contact.rank,
        )

    ordered = sorted(contacts, key=key)
    return [
        RankedContact(contact, position, seniority_of(contact.title, reading))
        for position, contact in enumerate(ordered, start=1)
    ]
