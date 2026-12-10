"""A job seeker's two sensitive lists in the sender profile: employers not to contact and
words to keep private. No I/O.

Both say who the person works for, and that they are looking: they are saved and shown to the
person in the web app only, never in the profile file or to a chat app."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

from outbound.domain.domains import is_free_mail, is_platform, registrable_domain
from outbound.domain.enums import Track
from outbound.domain.private_terms import (
    MAX_PHRASE_CHARS,
    MAX_QUOTE_CHARS,
    MAX_TERM_CHARS,
    MAX_TERMS,
    MIN_TERM_CHARS,
    PrivateTerm,
    found_in,
    parse_terms,
    scrubbed,
    strings_of,
)
from outbound.domain.resume_glance import employer_name, employers_in, glance, looks_like_title
from outbound.domain.track import public_profile, track_of

PRIVATE_TERMS = "private_terms"
AVOID_COMPANIES = "avoid_companies"
SENSITIVE_KEYS = frozenset({PRIVATE_TERMS, AVOID_COMPANIES})
OURS = "added_here"  # on a stored company: this list made the do-not-contact entry

MAX_COMPANIES = 50
MAX_NAME_CHARS = 120
RELATIONS = ("current", "former")


class ListRefused(ValueError):
    """The list cannot be saved; the message names it and says what to change."""


def _line(value: object) -> str:
    return " ".join(value.split()) if isinstance(value, str) else ""


def private_terms(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, str]]:
    """The terms as stored, or a refusal. Stricter than ``parse_terms``: nothing is dropped
    without the person being told."""
    if len(rows) > MAX_TERMS:
        raise ListRefused(f"Keep private: at most {MAX_TERMS} words or names.")
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for row in rows:
        if looks_like_title(_line(row.get("term"))):
            continue  # an entry saved before titles were filtered: dropped on the next save
        term, phrase = _line(row.get("term")), _line(row.get("safe_phrase"))
        quote = _line(row.get("quote"))
        if not MIN_TERM_CHARS <= len(term) <= MAX_TERM_CHARS:
            raise ListRefused(
                f"Keep private: each word or name has {MIN_TERM_CHARS} to"
                f" {MAX_TERM_CHARS} characters."
            )
        if not phrase or len(phrase) > MAX_PHRASE_CHARS:
            raise ListRefused(
                f"Keep private: say what to write instead of {term!r}, in up to"
                f" {MAX_PHRASE_CHARS} characters."
            )
        if term.casefold() in seen:
            raise ListRefused(f"Keep private: {term!r} is listed twice.")
        seen.add(term.casefold())
        out.append({"term": term, "safe_phrase": phrase, "quote": quote[:MAX_QUOTE_CHARS].strip()})
    terms = [PrivateTerm(t["term"], t["safe_phrase"]) for t in out]
    for row in out:
        if said := found_in(row["safe_phrase"], terms):
            raise ListRefused(
                f"Keep private: the words to write instead of {row['term']!r} still say"
                f" {said[0]!r}."
            )
    return out


def avoid_companies(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """The companies as stored (without the mark of who made the entry), or a refusal."""
    if len(rows) > MAX_COMPANIES:
        raise ListRefused(f"Don't contact: at most {MAX_COMPANIES} companies.")
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in rows:
        name, typed = _line(row.get("name")), _line(row.get("domain"))
        relation, avoid = row.get("relation"), bool(row.get("avoid"))
        if not name or len(name) > MAX_NAME_CHARS:
            raise ListRefused(
                f"Don't contact: give each company a name of up to {MAX_NAME_CHARS} characters."
            )
        if relation not in RELATIONS:
            raise ListRefused(f"Don't contact: say whether {name} is current or former.")
        domain = (registrable_domain(typed) or "") if typed else ""
        if typed and not domain:
            raise ListRefused(
                f"Don't contact: the website of {name} is not a web address, such as example.com."
            )
        if avoid and not domain:
            raise ListRefused(f"Don't contact: add the website of {name}, or untick it.")
        if domain and (is_free_mail(domain) or is_platform(domain)):
            raise ListRefused(
                f"Don't contact: {domain} is a shared service, not the website of {name}."
            )
        if domain:
            if domain in seen:
                raise ListRefused(f"Don't contact: {domain} is listed twice.")
            seen.add(domain)
        out.append({"name": name, "domain": domain, "relation": relation, "avoid": avoid})
    return out


def without_title_terms(terms: Sequence[PrivateTerm]) -> list[PrivateTerm]:
    """The terms that do not read as a job title or function."""
    return [t for t in terms if not looks_like_title(t.term)]


def shown_profile(profile: Mapping[str, Any]) -> dict[str, Any]:
    """The profile as the person's web app gets it: none of the server's own keys."""
    out = public_profile(profile)
    if isinstance(out.get(PRIVATE_TERMS), list):
        out[PRIVATE_TERMS] = [
            r
            for r in out[PRIVATE_TERMS]
            if not (isinstance(r, Mapping) and looks_like_title(_line(r.get("term"))))
        ]
    if AVOID_COMPANIES in out:
        out[AVOID_COMPANIES] = [
            {k: v for k, v in row.items() if k != OURS} for row in out[AVOID_COMPANIES]
        ]
    return out


def without_sensitive(profile: Mapping[str, Any]) -> dict[str, Any]:
    """The profile without the two lists."""
    return {k: v for k, v in profile.items() if k not in SENSITIVE_KEYS}


def terms_of(profile: Mapping[str, Any]) -> list[PrivateTerm]:
    return without_title_terms(parse_terms(profile.get(PRIVATE_TERMS)))


def for_prompt(profile: Mapping[str, Any], extra_texts: Iterable[str] = ()) -> dict[str, Any]:
    """A profile as a model, a search or a claim check may see it: without the two lists, and
    then with the private terms replaced in everything else. A corporate seeker's employers are
    hidden too: those in the Don't contact list, and those the text itself names (an older
    profile has no list); ``extra_texts`` is more of the person's own text to read them from."""
    terms = terms_of(profile)
    if track_of(profile) is Track.CORPORATE:
        terms = [*terms, *_employer_terms(profile, terms, extra_texts)]
    return dict(scrubbed(without_sensitive(profile), terms))


_SAYS_AT = re.compile(
    r"(?:\b(?:I|I['\u2019]m|I am|I['\u2019]ve|I have)|\b(?i:currently|presently))\b[^.\n]{0,100}?"
    r"\b(?:at|for|with|@)\s+((?:[A-Z][\w&'-]*)(?:\s+[A-Z][\w&'-]*){0,3})"
)


def derived_employers(
    profile: Mapping[str, Any], extra_texts: Iterable[str] = ()
) -> list[tuple[str, bool]]:
    """The employers the profile's own text (and ``extra_texts``, such as the résumé) names, as
    ``(name, current)``, read by code: dated jobs, the latest job and "I ... at Name". Only for
    a corporate seeker. A profile confirmed before the list was filled in has this and no list."""
    if track_of(profile) is not Track.CORPORATE:
        return []
    text = "\n".join([*strings_of(without_sensitive(profile)), *extra_texts])
    year = datetime.now(UTC).year
    found = employers_in(text, year)
    if not found:  # no dated job at all: the latest job is the current one
        latest = glance(text, year, track=Track.CORPORATE).employer
        if latest and all(latest.casefold() != n.casefold() for n, _ in found):
            found.insert(0, (latest, True))
    for match in _SAYS_AT.finditer(text):
        name = employer_name(match.group(1), Track.CORPORATE)
        if name and all(name.casefold() != n.casefold() for n, _ in found):
            found.append((name, True))
    return found


def employer_names(profile: Mapping[str, Any], extra_texts: Iterable[str] = ()) -> list[str]:
    """Every employer to keep out of a note: the stored list and the derived ones."""
    if track_of(profile) is not Track.CORPORATE:
        return []
    names: dict[str, str] = {}
    rows = profile.get(AVOID_COMPANIES)
    for row in rows if isinstance(rows, list) else []:
        name = _line(row.get("name")) if isinstance(row, Mapping) else ""
        if len(name) >= MIN_TERM_CHARS:
            names.setdefault(name.casefold(), name)
    for name, _ in derived_employers(profile, extra_texts):
        if len(name) >= MIN_TERM_CHARS:
            names.setdefault(name.casefold(), name)
    return sorted(names.values(), key=lambda n: -len(n))


def proposed_employers(profile: Mapping[str, Any]) -> list[dict[str, Any]]:
    """What to propose for Don't contact when the saved list is empty: the employers the text
    names. Proposals only: nothing is ticked, the person confirms (and gives the website)."""
    rows = profile.get(AVOID_COMPANIES)
    if isinstance(rows, list) and rows:
        return []
    return [
        {"name": name, "domain": "", "relation": "current" if current else "former", "avoid": False}
        for name, current in derived_employers(profile)
    ][:MAX_COMPANIES]


_LEVEL = re.compile(
    r"\b(?:mid[- ]?(?:senior|level)|entry[- ]?level|junior[- ]?level|senior[- ]?level)\b[ -]?"
    r"|\b(?:senior|junior)\s+(?=(?:role|position|work|job)s?\b)",
    re.IGNORECASE,
)


def level_words_in(text: str) -> list[str]:
    """The level phrases ("mid-level", "entry level", "senior role") a text says."""
    return [m.group(0).strip(" -") for m in _LEVEL.finditer(text)]


def without_levels(text: str) -> str:
    """``text`` with its level phrases cut ("mid-level work in X" reads "work in X"): a level a
    person once wrote is not one the writer may repeat."""
    return re.sub(r"\s{2,}", " ", _LEVEL.sub("", text)).strip()


def employer_issues(text: str, names: Sequence[str]) -> list[str]:
    """The employers a finished text still names."""
    return found_in(text, [PrivateTerm(n, "an employer") for n in names])


def without_employer_sentences(text: str, names: Sequence[str]) -> str | None:
    """``text`` without the sentences that name an employer, or None when that leaves nothing
    or would cut a question (the ask of a note)."""
    if not employer_issues(text, names):
        return text
    kept: list[str] = []
    for part in re.split(r"(?<=[.!?])\s+", text):
        if employer_issues(part, names):
            if part.rstrip().endswith("?"):
                return None
            continue
        kept.append(part)
    out = " ".join(kept).strip()
    return out or None


def _employer_terms(
    profile: Mapping[str, Any], known: Sequence[PrivateTerm], extra_texts: Iterable[str] = ()
) -> list[PrivateTerm]:
    """The employers in the Don't contact list as terms, so the About text and everything else
    says "my current employer" or "a former employer" instead. Longest name first."""
    said = {t.term.casefold() for t in known}
    rows = profile.get(AVOID_COMPANIES)
    out: list[PrivateTerm] = []
    for row in rows if isinstance(rows, list) else []:
        name = _line(row.get("name")) if isinstance(row, Mapping) else ""
        if len(name) >= MIN_TERM_CHARS and name.casefold() not in said:
            said.add(name.casefold())
            phrase = (
                "my current employer" if row.get("relation") == "current" else "a former employer"
            )
            out.append(PrivateTerm(name, phrase))
    for name, current in derived_employers(profile, extra_texts):
        if len(name) >= MIN_TERM_CHARS and name.casefold() not in said:
            said.add(name.casefold())
            out.append(PrivateTerm(name, "my current employer" if current else "a former employer"))
    return sorted(out, key=lambda t: -len(t.term))


PROFILE_STAMP = (
    "profile_stamp"  # in a corporate seeker's draft snippets: the profile it was written from
)


def profile_stamp(profile: Mapping[str, Any]) -> str:
    """A short hash of what the writer is told about the person (the profile as a prompt sees it,
    without the time it was last confirmed). Two stamps differ when the profile changed."""
    shaped = {k: v for k, v in for_prompt(profile).items() if k != "reviewed_at"}
    return hashlib.sha256(json.dumps(shaped, sort_keys=True, default=str).encode()).hexdigest()[:16]


def brief_profile_changed(
    drafted_from: str | None, dismissed: str | None, current: str | None
) -> bool:
    """A brief was drafted from a profile that has changed since, and the person has not
    dismissed the suggestion for this version of it. Never true for a brief with no stamp."""
    if not drafted_from or not current:
        return False
    return drafted_from != current and dismissed != current


def written_before_profile_changed(
    profile: Mapping[str, Any], snippets: Mapping[str, Any] | None, written_at: datetime | None
) -> bool:
    """A corporate seeker's draft was written from an older profile: by the stamp kept with it, or
    for an older draft with no stamp, because the profile was confirmed after it was written.
    Never true for a seller or an engineer."""
    if track_of(profile) is not Track.CORPORATE:
        return False
    stamp = (snippets or {}).get(PROFILE_STAMP)
    if stamp:
        return bool(stamp != profile_stamp(profile))
    confirmed = profile.get("reviewed_at")
    if not isinstance(confirmed, str) or written_at is None:
        return False
    try:
        at = datetime.fromisoformat(confirmed)
    except ValueError:
        return False
    if (at.tzinfo is None) != (written_at.tzinfo is None):
        at, written_at = at.replace(tzinfo=None), written_at.replace(tzinfo=None)
    return at > written_at
