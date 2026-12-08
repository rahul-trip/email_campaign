"""What a job seeker's words say about the sender, checked against their profile (no I/O).

A model that writes for a person must never state a fact about them that their profile does not
give: where they are, which time zone they work in, a language they speak, a work permit, their
age, gender or nationality. A name, a college or a company says nothing about any of them, and
a model guesses anyway. So this is checked in code, on the note, a revised note, the LinkedIn
texts, the proof page and a drafted profile:

- ``unsupported_claims`` finds each statement about the sender that nothing supports. A place is
  supported only by the profile's ``location`` (a time zone by ``location`` or
  ``overlap_hours``); the rest by the profile's own words. What the person typed as an
  instruction (``stated``) supports anything, because it is theirs.
- ``claim_issues`` words them for a rewrite, ``remove_claims`` cuts the sentences that hold them
  when that leaves a sound text, and ``None`` otherwise.

Places that belong to the company or a project ("your Berlin office", "for a client in
Norway") are not about the sender and are never matched.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from outbound.domain.enums import Track
from outbound.domain.places import (
    COUNTRIES,
    DEMONYMS,
    Mention,
    country_of,
    locative_before,
    mentions,
)
from outbound.domain.track import track_of

_P = r"['\u2019]"
_PLACE = (
    r"(?:the\s+)?[A-Z][\w'\u2019.]*(?:-[A-Z]\w*)?"
    r"(?:\s+(?:of\s+|de\s+|da\s+|del\s+)?[A-Z][\w'\u2019.]*(?:-[A-Z]\w*)?){0,2}"
)
_ADVERBS = r"(?:(?:currently|now|also|still|just)\s+)?"

# A sentence boundary, not after a one-letter abbreviation ("U.K. Then" stays together).
_BOUNDARY = re.compile(r"(?<!\b[A-Z]\.)(?<=[.!?])\s+|\n+")

# A verb of living or being based is what makes an unknown capitalised word a place ("I'm based
# in Zzyzx"); with a bare "in" or "from" only a listed place counts (``domain.places``), so
# "in GenAI", "in Python" and "at Acme" are never a place.
_I = rf"(?:[Ii]{_P}m|[Ii] am)"
_IN_BASED = re.compile(
    rf"\b(?:{_I}|[Ii]{_P}ve been|am)\s+{_ADVERBS}"
    rf"(?:based|located|living|working|staying)\s+(?:in|from|out of|near)\s+({_PLACE})"
)
_LIVE = re.compile(
    rf"\b[Ii]\s+{_ADVERBS}(?:live|reside|stay|work from|work out of)\s+(?:in\s+|at\s+|near\s+)?"
    rf"({_PLACE})"
)
_LIVED = re.compile(rf"\b[Ii]{_P}ve\s+(?:lived|been living|been based)\s+in\s+({_PLACE})")
# A drafted profile speaks of the person in the third person ("Mira lives in Pune").
_THIRD = re.compile(
    rf"\b(?:[A-Z][\w'\u2019-]*|she|he|they|She|He|They)\s+(?:currently\s+|now\s+)?"
    rf"(?:lives?|resides?|is based|are based|is located|works from|works out of|is from)"
    rf"\s+(?:in\s+|at\s+|near\s+|out of\s+)?({_PLACE})"
    rf"|^(?:Lives|Resides|Based|Located)\s+(?:in\s+|out of\s+)({_PLACE})"
)
_BASED = re.compile(
    rf"\b(?:[Bb]ased|[Ll]ocated)\s+(?:in|out of)\s+({_PLACE})"
    rf"|\b[Ww]orking\s+(?:from|out of)\s+({_PLACE})|\b[Ll]iving\s+in\s+({_PLACE})"
)
# A sentence about the sender with no "I": a participle fragment ("Based in Pune, ...").
_FRAGMENT = re.compile(
    r"^\W*(?:based|working|living|located|writing|calling|born|raised|coming|currently|now)\b",
    re.IGNORECASE,
)
_HERE_IN = re.compile(r"\b[Hh]ere\s+in\b")
# Words before a place that make it the company's, a project's or a wish, not where they are.
_THEIRS_BEFORE = re.compile(
    r"\b(?:you|you're|they|them|your|their|its|our|clients?|customers?|teams?|compan(?:y|ies)|offices?|start-?ups?|"
    r"firms?|employers?|markets?|users|banks?|projects?|products?|platforms?|overlap(?:ping)? "
    r"with|hir(?:e|es|ed|ing) in|roles? in|jobs? in|openings? in|"
    r"(?:to|for|want|like|love|open to|looking for|seeking)\s+(?:remote\s+)?work(?:ing)? in|"
    r"relocat\w* to|mov(?:e|ing) to|visit\w*|travel\w*|work(?:ed|ing)? (?:for|with)|shipped|"
    r"launched|built|builds?|sold to|selling to|serv(?:e|es|ing)|acquired|founded)\b",
    re.IGNORECASE,
)
_COMPANY_AFTER = re.compile(
    r"^\s+(?:\w+\s+){0,2}(?:start-?ups?|compan(?:y|ies)|firms?|teams?|clients?|customers?|"
    r"markets?|business(?:es)?|products?|banks?|fintechs?|brands?|employers?|scene|ecosystem|"
    r"organi[sz]ations?)\b",
    re.IGNORECASE,
)
# The sender reports something they read about the company: the places after the verb are the
# company's, unless a later clause speaks of the sender again.
_REPORTS = re.compile(
    r"\b[Ii]\s+(?:(?:also|just|recently|really)\s+)?"
    r"(?:read|saw|noticed|watched|heard|learned|learnt|follow(?:ed)?|liked|came across)\b"
)
_SELF_AGAIN = re.compile(
    r"\b(?:I|my|me|myself)\b|\bas an?\b|\bworking\s+(?:from|out of)\b", re.IGNORECASE
)
_HOURS_AFTER = re.compile(
    r"^\s+(?:business\s+|working\s+|office\s+)?(?:hours|time|mornings?|afternoons?|evenings?|"
    r"timezone|time zone)\b",
    re.IGNORECASE,
)
# A demonym says what the sender is only in these frames ("I'm Polish", "as an Indian
# engineer", "my Indian background"), not in "the Polish docs".
_SELF_BEFORE = re.compile(
    rf"(?:[Ii]{_P}m|[Ii] am|\bam|\bas an?|\bmy|\ban?|\bbeing|\bborn)\s+(?:an?\s+)?$", re.I
)
_FIRST = re.compile(rf"\b(?:I|I{_P}m|I{_P}ve|I{_P}d|I{_P}ll|my|me|myself)\b", re.IGNORECASE)
_THEIRS = re.compile(
    r"\b(?:you|your|you're|they|their|company|startup|start-up|team|teams|client|clients|"
    r"customer|customers|firm|office|offices|employer|employers|product|platform|studio|agency|"
    r"people|engineers|colleagues)\b",
    re.IGNORECASE,
)
_NOT_PLACES = frozenset(
    """python rust go java javascript typescript kubernetes docker aws gcp azure linux slack
    github gitlab react node postgres postgresql sql ruby scala kotlin swift php django flask
    fastapi rails spring kafka redis terraform""".split()  # noqa: SIM905 - a long word list reads better as text
)

# Availability the profile must give: the hours the person offers ("overlap_hours") and the
# notice they serve ("notice_period"). "I'm in Lisbon, so the hours work fine" says the first
# without a line behind it; "I can start in two weeks" says the second.
_OVERLAP = re.compile(
    r"\b(?:overlap\w*|same\s+time\s*zones?|"
    r"(?:your|their|similar|compatible|close)\s+time\s*zones?|"
    r"(?:hours|time\s*zones?|time difference)\b[^.?!]{0,40}?\b"
    r"(?:work|works|fine|easy|fit|fits|line|lines|match|suit|suits|no problem)|"
    r"(?:work|working|available|online)\s+(?:in\s+)?(?:your|their)\s+"
    r"(?:business\s+)?(?:hours|time)|"
    r"(?:your|their)\s+(?:working|business|office)\s+hours)",
    re.IGNORECASE,
)
_NOTICE = re.compile(
    r"\b(?:notice\s+period|(?:\d+|one|two|three|four|a)[- ](?:day|week|month)s?'?\s+notice|"
    r"serving\s+notice)",
    re.IGNORECASE,
)

_ZONES = re.compile(
    r"\b(IST|CET|CEST|EET|EEST|GMT|UTC|BST|PST|PDT|EST|EDT|CST|CDT|MST|MDT|JST|AEST|AEDT|SGT|"
    r"HKT|PT|ET)\b(?:\s*[+-]\s*\d{1,2}(?::\d\d)?)?"
)

_LANGUAGES = (
    "English",
    "Hindi",
    "German",
    "French",
    "Spanish",
    "Portuguese",
    "Italian",
    "Dutch",
    "Polish",
    "Russian",
    "Mandarin",
    "Chinese",
    "Cantonese",
    "Japanese",
    "Korean",
    "Arabic",
    "Turkish",
    "Swedish",
    "Norwegian",
    "Danish",
    "Finnish",
    "Tamil",
    "Bengali",
    "Telugu",
    "Marathi",
    "Urdu",
    "Punjabi",
    "Gujarati",
    "Kannada",
    "Malayalam",
    "Greek",
    "Czech",
    "Ukrainian",
    "Romanian",
    "Hungarian",
    "Hebrew",
    "Thai",
    "Vietnamese",
    "Indonesian",
    "Swahili",
)
_LANG = "|".join(_LANGUAGES)
_SPEAKS = re.compile(
    rf"\b(?:speak|speaks|fluent in|fluent|native|bilingual in|comfortable in|conversational in)"
    rf"\s+(?:speaker\s+of\s+)?({_LANG})\b"
)
_SPEAKER = re.compile(rf"\b({_LANG})\s+(?:native|speaker|speakers)\b")

_PERMIT_WORDS = (
    "work permit",
    "work authorisation",
    "work authorization",
    "right to work",
    "visa",
    "sponsorship",
    "citizen",
    "citizenship",
    "green card",
    "permanent resident",
    "blue card",
)
_PERMIT = re.compile(
    r"\b(work permit|work authori[sz]ation|right to work|visa|sponsorship|citizenship|citizen|"
    r"green card|permanent resident|blue card)\b",
    re.IGNORECASE,
)

_AGE = re.compile(
    rf"\b{_I}\s+(\d{{2}})(?:\s+years?\s+old|\s*[,.;]|\s+and\b)"
    r"|\b(\d{2})[- ]years?[- ]old\b|\bat the age of (\d{2})\b"
)
_GENDER = re.compile(
    rf"\bas an?\s+(woman|man|female|male|mother|father|mom|dad|husband|wife)\b"
    rf"|\bI{_P}m an?\s+(woman|man|mother|father|mom|dad)\b",
    re.IGNORECASE,
)

# (adjective, the words that also say it: the country and what people call it)
_NATIONS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Indian", ("india",)),
    ("British", ("uk", "u.k.", "united kingdom", "britain", "england", "scotland", "wales")),
    ("American", ("us", "usa", "united states", "america")),
    ("Canadian", ("canada",)),
    ("Australian", ("australia",)),
    ("German", ("germany",)),
    ("French", ("france",)),
    ("Spanish", ("spain",)),
    ("Italian", ("italy",)),
    ("Dutch", ("netherlands", "holland")),
    ("Polish", ("poland",)),
    ("Portuguese", ("portugal",)),
    ("Irish", ("ireland",)),
    ("Swedish", ("sweden",)),
    ("Norwegian", ("norway",)),
    ("Danish", ("denmark",)),
    ("Finnish", ("finland",)),
    ("Swiss", ("switzerland",)),
    ("Austrian", ("austria",)),
    ("Belgian", ("belgium",)),
    ("Russian", ("russia",)),
    ("Ukrainian", ("ukraine",)),
    ("Chinese", ("china",)),
    ("Japanese", ("japan",)),
    ("Korean", ("korea",)),
    ("Brazilian", ("brazil",)),
    ("Mexican", ("mexico",)),
    ("Nigerian", ("nigeria",)),
    ("Kenyan", ("kenya",)),
    ("South African", ("south africa",)),
    ("Pakistani", ("pakistan",)),
    ("Bangladeshi", ("bangladesh",)),
    ("Sri Lankan", ("sri lanka",)),
    ("Nepali", ("nepal",)),
    ("Turkish", ("turkey",)),
    ("Israeli", ("israel",)),
    ("Egyptian", ("egypt",)),
    ("Singaporean", ("singapore",)),
    ("Filipino", ("philippines",)),
    ("Indonesian", ("indonesia",)),
    ("Vietnamese", ("vietnam",)),
    ("Greek", ("greece",)),
    ("Romanian", ("romania",)),
    ("Hungarian", ("hungary",)),
    ("Argentinian", ("argentina",)),
)
_NATION_ADJ = "|".join(sorted((a for a, _ in _NATIONS), key=len, reverse=True))


@dataclass(frozen=True)
class _JobWords:
    """The patterns that name the sender's job, for one track."""

    based_adj: re.Pattern[str]  # "Pune-based engineer"
    self_after: re.Pattern[str]  # "an Indian engineer"
    role_after: re.Pattern[str]  # in a subject: a demonym before a job
    national: re.Pattern[str]


def _job_words(more: str = "") -> _JobWords:
    """``more``: further job nouns, as ``|noun|noun``."""
    return _JobWords(
        re.compile(
            rf"\b{_I}\s+(?:an?\s+)?({_PLACE})-based\b"
            rf"|\b({_PLACE})-based\s+(?:[a-z-]+\s+){{0,3}}"
            rf"(?:engineer|developer|dev|freelancer|contractor|candidate|programmer{more})\b"
        ),
        re.compile(
            r"^\s+(?:citizens?|nationals?|passport|native|background|heritage|origin|roots|engineer|"
            rf"developer|dev|programmer|speaker{more})\b",
            re.IGNORECASE,
        ),
        re.compile(
            rf"^\s+(?:[a-z-]+\s+){{0,2}}(?:engineer|developer|dev|programmer{more})\b", re.I
        ),
        re.compile(
            rf"\b{_I}\s+(?:an?\s+)?({_NATION_ADJ})\b(?!\s+(?:company|team|business|startup))"
            rf"|\b(?i:as)\s+an?\s+({_NATION_ADJ})\s+(?:engineer|developer|citizen|national{more})\b"
            rf"|\b({_NATION_ADJ})\s+(?:citizen|national|passport)\b|\bmy\s+({_NATION_ADJ})\s+passport\b"
        ),
    )


_ENGINEERING_JOBS = _job_words()
_CORPORATE_JOBS = _job_words(
    "|professional|manager|specialist|executive|analyst|consultant|associate|partner|lead"
    "|generalist"
)

# Names for one place, so "the UK" is supported by "Leeds, United Kingdom".
_SAME_PLACE: tuple[frozenset[str], ...] = (
    frozenset({"uk", "u.k.", "united kingdom", "britain", "great britain", "england",
               "scotland", "wales"}),
    frozenset({"us", "u.s.", "usa", "u.s.a.", "united states", "america"}),
    frozenset({"uae", "united arab emirates"}),
    frozenset({"netherlands", "holland", "the netherlands"}),
)  # fmt: skip
_COMMON = frozenset(
    {"north", "south", "east", "west", "great", "united", "states", "kingdom", "saint", "city"}
)


@dataclass(frozen=True)
class Claim:
    kind: str  # place, time zone, overlap, notice, language, permit, age, gender, nationality
    what: str  # the words that say it
    start: int  # where its sentence starts in the text
    end: int  # where it ends (after the last punctuation mark)

    def issue(self) -> str:
        if self.kind in ("overlap", "notice"):
            given = "overlap hours" if self.kind == "overlap" else "notice period"
            return (
                f"It says “{self.what}” about the sender ({self.kind}), but the profile gives no"
                f" {given}. Never claim time-zone overlap, working hours or a notice period"
                " unless the profile gives them: take it out."
            )
        return (
            f"It says “{self.what}” about the sender ({self.kind}), but the profile does"
            " not give that. Never say where the sender is, which time zone, language, permit,"
            " age, gender or nationality they have unless the profile says so: take it out."
        )


def _words(text: str) -> str:
    return " ".join(re.findall(r"[^\W_]+(?:[.'\u2019-][^\W_]+)*", text.lower()))


def _text_of(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, Mapping):
        return " ".join(_text_of(v) for v in value.values())
    if isinstance(value, Iterable):
        return " ".join(_text_of(v) for v in value)
    return "" if value is None else str(value)


def _has(words: str, phrase: str) -> bool:
    return f" {phrase} " in f" {words} "


def _located(place: str, supporting: str) -> bool:
    """Whether ``place`` is named in ``supporting`` (the profile's location, and anything the
    person typed): as a whole phrase, as a name for the same place, as the country of a city
    named there, or by a telling word."""
    name = _words(re.sub(r"^the\s+", "", place.strip(" .,;:"), flags=re.IGNORECASE))
    if not name:
        return True
    have = _words(supporting)
    if _has(have, name):
        return True
    for group in _SAME_PLACE:
        if name in group and any(_has(have, other) for other in group):
            return True
    country = country_of(name)
    is_country = country == name or place.strip() in SHORT_NAMES  # not a city
    if country and is_country and any(country_of(m.name) == country for m in mentions(supporting)):
        return True
    return any(len(w) >= 4 and w not in _COMMON and _has(have, w) for w in name.split())


SHORT_NAMES = frozenset({"UK", "U.K.", "US", "U.S.", "USA", "U.S.A.", "UAE", "KSA", "NCR"})


def _spans(text: str) -> list[tuple[int, int]]:
    """The sentences of ``text`` as (start, end), blank space left out."""
    out: list[tuple[int, int]] = []
    cursor = 0
    for boundary in [*_BOUNDARY.finditer(text), None]:
        end = boundary.start() if boundary else len(text)
        piece = text[cursor:end]
        if piece.strip():
            start = cursor + len(piece) - len(piece.lstrip())
            out.append((start, cursor + len(piece.rstrip())))
        cursor = boundary.end() if boundary else len(text)
    return out


def _place_claims(sentence: str, third: bool, jobs: _JobWords) -> Iterable[tuple[str, str]]:
    """(place, the words) for each statement of where the sender is, by a verb of living or being
    based (so an unknown capitalised word is a place) in one sentence."""
    first = _FIRST.search(sentence)
    for pattern in (_IN_BASED, _LIVE, _LIVED, *((_THIRD,) if third else ())):
        for m in pattern.finditer(sentence):
            yield next(g for g in m.groups() if g), m.group(0)
    for m in _BASED.finditer(sentence):
        before = sentence[: m.start()]
        about_sender = (first is not None and first.start() < m.start()) or not before.strip(
            " ,;\"'\u201c("
        )
        if about_sender and not _THEIRS.search(before) and not _reported(sentence, m.start()):
            yield next(g for g in m.groups() if g), m.group(0)
    for m in jobs.based_adj.finditer(sentence):
        yield (m.group(1) or m.group(2)), m.group(0)


def _reported(sentence: str, position: int) -> bool:
    """Whether ``position`` is inside what the sender says they read, saw or noticed about the
    company: after such a verb, with nothing between that speaks of the sender again."""
    verb = _REPORTS.search(sentence)
    return (
        verb is not None
        and verb.end() <= position
        and not _SELF_AGAIN.search(sentence[verb.end() : position])
    )


def _belongs_to_them(sentence: str, m: Mention, subject: bool, jobs: _JobWords) -> bool:
    """A listed place or demonym that is the company's, a project's or a wish ("your Berlin
    office", "a client in Norway", "teams in Oslo", "roles in Dublin", "Indian start-ups")."""
    if _reported(sentence, m.start):
        return True
    before = re.split(r"[;,:]|\b(?:but|and|while|so)\b", sentence[: m.start])[-1]
    theirs = list(_THEIRS_BEFORE.finditer(before))
    # "your docs from my desk in Pune": once the sender speaks of themselves again, it is theirs.
    if theirs and not re.search(r"\b(?:my|me|I|I'm)\b", before[theirs[-1].end() :]):
        return True
    after = sentence[m.end :]
    if m.kind == "demonym":
        if subject:  # a subject has no frame; a job after it is what ``_mention_claims`` asks
            return bool(_COMPANY_AFTER.match(after))
        framed = _SELF_BEFORE.search(sentence[: m.start]) or jobs.self_after.match(after)
        return not framed or bool(_COMPANY_AFTER.match(after))
    return bool(_HOURS_AFTER.match(after))


def _mention_claims(sentence: str, subject: bool, jobs: _JobWords) -> list[tuple[str, str, str]]:
    """The second net: every listed place or demonym in a sentence about the sender (a first
    person, a participle fragment or "here in"), that is not the company's. In a subject line
    only a locative phrase, "X-based" or "X native" counts, and a demonym only before a job."""
    about = (
        subject or _FIRST.search(sentence) or _FRAGMENT.match(sentence) or _HERE_IN.search(sentence)
    )
    if not about:
        return []
    out: list[tuple[str, str, str]] = []
    for m in mentions(sentence, any_case=subject):
        if _belongs_to_them(sentence, m, subject, jobs):
            continue
        after = sentence[m.end :]
        if subject:
            ok = (
                bool(jobs.role_after.match(after))
                if m.kind == "demonym"
                else locative_before(sentence, m.start)
                or bool(re.match(r"-based|\s+native", after))
            )
            if not ok:
                continue
        kind = "nationality" if m.kind == "demonym" else "mention"
        lead = sentence.rfind(" ", 0, max(0, m.start - 8)) + 1  # whole words, never half of one
        out.append((kind, m.text, sentence[lead : m.end]))
    return out


def _claims_in(
    sentence: str, third: bool, subject: bool = False, jobs: _JobWords = _ENGINEERING_JOBS
) -> list[tuple[str, str, str]]:
    """(kind, detail, the words) for every statement about the sender in one sentence."""
    found: list[tuple[str, str, str]] = []
    for place, words in _place_claims(sentence, third, jobs):
        if _words(place).split()[-1] not in _NOT_PLACES:
            found.append(("place", place, words))
    found += _mention_claims(sentence, subject, jobs)
    if _FIRST.search(sentence):  # the rest is about the sender only where they speak of "I"
        found += [("time zone", m.group(1), m.group(0)) for m in _ZONES.finditer(sentence)]
        found += [("permit", m.group(1).lower(), m.group(0)) for m in _PERMIT.finditer(sentence)]
        for pattern in (_SPEAKS, _SPEAKER):
            found += [("language", m.group(1), m.group(0)) for m in pattern.finditer(sentence)]
        found += [
            ("age", next(g for g in m.groups() if g), m.group(0)) for m in _AGE.finditer(sentence)
        ]
        found += [
            ("gender", next(g for g in m.groups() if g).lower(), m.group(0))
            for m in _GENDER.finditer(sentence)
        ]
        found += [
            ("nationality", next(g for g in m.groups() if g), m.group(0))
            for m in jobs.national.finditer(sentence)
        ]
    found += [("overlap", m.group(0), m.group(0)) for m in _OVERLAP.finditer(sentence)]
    found += [("notice", m.group(0), m.group(0)) for m in _NOTICE.finditer(sentence)]
    return found


def _supported(
    kind: str, detail: str, profile: Mapping[str, Any], stated: str, sources: str = ""
) -> bool:
    typed = _words(stated)
    blob = _words(f"{_text_of(profile)} {sources}")
    if kind == "place":
        return _located(detail, f"{_text_of(profile.get('location'))} {stated}")
    if kind == "mention":  # a listed place in passing: also fine where their own work names it
        done = _words(
            " ".join(
                _text_of(profile.get(k))
                for k in ("case_studies", "narrative", "value_propositions")
            )
        )
        return _located(detail, f"{_text_of(profile.get('location'))} {stated}") or _has(
            done, _words(detail)
        )
    if kind == "overlap":  # only the hours the profile offers, or what the person typed
        return bool(_text_of(profile.get("overlap_hours")).strip()) or bool(
            re.search(r"overlap|hours|time ?zone", typed)
        )
    if kind == "notice":
        return bool(_text_of(profile.get("notice_period")).strip()) or bool(
            re.search(r"notice|start|available", typed)
        )
    if kind == "time zone":
        own = _words(
            f"{_text_of(profile.get('location'))} {_text_of(profile.get('overlap_hours'))}"
        )
        zone = _words(detail)
        return _has(own, zone) or _has(typed, zone)
    if kind == "language":
        return _has(blob, detail.lower()) or _has(typed, detail.lower())
    if kind == "permit":
        have = f"{blob} {typed}"
        return any(word in have for word in _PERMIT_WORDS)
    if kind == "age":
        return bool(re.search(rf"\b{detail}\s*(?:years?[- ]old|yo)\b", f"{blob} {typed}"))
    if kind == "gender":
        return _has(blob, detail) or _has(typed, detail)
    names = next((n for a, n in _NATIONS if a.lower() == detail.lower()), ())
    country = DEMONYMS.get(detail.lower())
    done = _words(
        " ".join(
            _text_of(profile.get(k)) for k in ("case_studies", "narrative", "value_propositions")
        )
    )
    return any(
        _has(f"{blob} {typed}", w)
        for w in (detail.lower(), *names, *((country,) if country else ()))
    ) or (country in COUNTRIES and _has(done, detail.lower()))


def unsupported_claims(
    text: str,
    profile: Mapping[str, Any],
    *,
    stated: str = "",
    sources: str = "",
    third_person: bool = False,
    subject: bool = False,
) -> list[Claim]:
    """Each statement about the sender in ``text`` that the profile does not support.
    ``sources`` is text the person gave (a résumé): it supports a language, permit, age, gender
    or nationality, never a place or a time zone, which only the profile's fields give.
    ``third_person`` also reads "Mira lives in Pune", as a drafted profile says it."""
    out: list[Claim] = []
    jobs = _CORPORATE_JOBS if track_of(profile) is Track.CORPORATE else _ENGINEERING_JOBS
    for start, end in _spans(text):
        for kind, detail, words in _claims_in(text[start:end], third_person, subject, jobs):
            if not _supported(kind, detail, profile, stated, sources):
                out.append(Claim(kind, " ".join(words.split()), start, end))
                break  # one claim is enough to name the sentence
    return out


def claim_issues(
    text: str,
    profile: Mapping[str, Any],
    *,
    stated: str = "",
    sources: str = "",
    subject: bool = False,
) -> list[str]:
    """The same, as reasons a model is given when asked to write the text again. ``subject``
    reads a subject line, where only a locative phrase, "X-based" or "X native" counts."""
    return [
        c.issue()
        for c in unsupported_claims(text, profile, stated=stated, sources=sources, subject=subject)
    ]


def remove_claims(
    text: str,
    profile: Mapping[str, Any],
    *,
    stated: str = "",
    sources: str = "",
    third_person: bool = False,
) -> str | None:
    """``text`` without the sentences that hold an unsupported claim, when that leaves a sound
    text: something is left, and no removed sentence was a question (the ask of a note). Else
    None: the claim stays, flagged, rather than a note with a hole in it."""
    claims = unsupported_claims(
        text, profile, stated=stated, sources=sources, third_person=third_person
    )
    if not claims:
        return text
    if any(text[c.start : c.end].rstrip().endswith("?") for c in claims):
        return None
    out = text
    for claim in sorted(claims, key=lambda c: c.start, reverse=True):
        end = claim.end
        while end < len(out) and out[end] in " \t":
            end += 1
        out = out[: claim.start] + out[end:]
    out = "\n".join(line.rstrip() for line in out.split("\n"))
    out = re.sub(r"\n{3,}", "\n\n", out).strip()
    if not _spans(out) or unsupported_claims(
        out, profile, stated=stated, sources=sources, third_person=third_person
    ):
        return None
    return out
