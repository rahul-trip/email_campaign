"""A job seeker's two sensitive lists in the sender profile: employers not to contact and
words to keep private. No I/O.

Both say who the person works for, and that they are looking: they are saved and shown to the
person in the web app only, never in the profile file or to a chat app."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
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
)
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


def shown_profile(profile: Mapping[str, Any]) -> dict[str, Any]:
    """The profile as the person's web app gets it: none of the server's own keys."""
    out = public_profile(profile)
    if AVOID_COMPANIES in out:
        out[AVOID_COMPANIES] = [
            {k: v for k, v in row.items() if k != OURS} for row in out[AVOID_COMPANIES]
        ]
    return out


def without_sensitive(profile: Mapping[str, Any]) -> dict[str, Any]:
    """The profile without the two lists."""
    return {k: v for k, v in profile.items() if k not in SENSITIVE_KEYS}


def terms_of(profile: Mapping[str, Any]) -> list[PrivateTerm]:
    return parse_terms(profile.get(PRIVATE_TERMS))


def for_prompt(profile: Mapping[str, Any]) -> dict[str, Any]:
    """A profile as a model, a search or a claim check may see it: without the two lists, and
    then with the private terms replaced in everything else."""
    terms = terms_of(profile)
    if track_of(profile) is Track.CORPORATE:  # a corporate seeker's employers are not named either
        terms = [*terms, *_employer_terms(profile, terms)]
    return dict(scrubbed(without_sensitive(profile), terms))


def _employer_terms(profile: Mapping[str, Any], known: Sequence[PrivateTerm]) -> list[PrivateTerm]:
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
    return sorted(out, key=lambda t: -len(t.term))
