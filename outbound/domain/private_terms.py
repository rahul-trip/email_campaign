"""Words from a person's employer that must not reach a prompt, a note or a public page.

Each has a safe phrase to say instead and the résumé line it came from."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from dataclasses import replace as _with
from typing import Any

from outbound.domain.entities import CandidateSource
from outbound.domain.findings import quote_in

PRIVATE_TERMS_KEY = "private_terms"  # in the sender profile
AVOID_COMPANIES_KEY = "avoid_companies"  # there too: employers never to contact

MAX_TERMS = 50
MIN_TERM_CHARS = 2
MAX_TERM_CHARS = 80
MAX_PHRASE_CHARS = 160
MAX_QUOTE_CHARS = 300


@dataclass(frozen=True)
class PrivateTerm:
    term: str
    safe_phrase: str
    quote: str = ""


def _line(value: object) -> str:
    return " ".join(value.split()) if isinstance(value, str) else ""


def _pattern(terms: Iterable[str]) -> re.Pattern[str]:
    """Whole words, any case, any run of spaces; the longest term is tried first."""
    parts = [
        rf"({r'\s+'.join(re.escape(word) for word in term.split())})"
        for term in sorted(terms, key=len, reverse=True)
    ]
    return re.compile(rf"(?<!\w)(?:{'|'.join(parts)})(?!\w)", re.IGNORECASE)


def parse_terms(stored: object) -> list[PrivateTerm]:
    """The terms in stored JSON (text or already decoded). A bad row is dropped, never raised.

    A row needs a term and a safe phrase within the length caps, and the phrase must not say
    the term again. The first row for a term wins."""
    if isinstance(stored, str | bytes):
        try:
            stored = json.loads(stored)
        except (ValueError, RecursionError):
            return []
    if not isinstance(stored, list):
        return []
    found: dict[str, PrivateTerm] = {}
    for row in stored:
        if len(found) >= MAX_TERMS:
            break
        if not isinstance(row, dict):
            continue
        term = _line(row.get("term"))
        phrase = _line(row.get("safe_phrase"))
        if not MIN_TERM_CHARS <= len(term) <= MAX_TERM_CHARS:
            continue
        if not phrase or len(phrase) > MAX_PHRASE_CHARS or _pattern([term]).search(phrase):
            continue
        quote = _line(row.get("quote"))[:MAX_QUOTE_CHARS].strip()
        found.setdefault(term.casefold(), PrivateTerm(term, phrase, quote))
    # A phrase that says another term would put that term back.
    if not found:
        return []
    every = _pattern(t.term for t in found.values())
    return [t for t in found.values() if not every.search(t.safe_phrase)]


def verified_terms(proposals: object, resume_text: str) -> list[PrivateTerm]:
    """The proposals whose quote is really in the résumé."""
    return [t for t in parse_terms(proposals) if quote_in(t.quote, resume_text)]


def replace(text: str, terms: Sequence[PrivateTerm]) -> str:
    """The text with each term swapped for its safe phrase, in one pass."""
    if not terms:
        return text
    ordered = sorted(terms, key=lambda t: len(t.term), reverse=True)
    pattern = _pattern(t.term for t in ordered)
    return pattern.sub(lambda m: ordered[(m.lastindex or 1) - 1].safe_phrase, text)


def found_in(text: str, terms: Sequence[PrivateTerm]) -> list[str]:
    """The terms still present in the text, each once, in the order given (a publish check).

    Each is looked for by itself, so a term inside a longer one is reported too."""
    return list(dict.fromkeys(t.term for t in terms if _pattern([t.term]).search(text)))


def terms_of(profile: Mapping[str, Any]) -> list[PrivateTerm]:
    return parse_terms(profile.get(PRIVATE_TERMS_KEY))


def scrubbed(value: Any, terms: Sequence[PrivateTerm]) -> Any:
    """``value`` with every string in it passed through ``replace`` (keys are ours: kept)."""
    if not terms:
        return value
    if isinstance(value, str):
        return replace(value, terms)
    if isinstance(value, Mapping):
        return {k: scrubbed(v, terms) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return type(value)(scrubbed(v, terms) for v in value)
    return value


def for_prompt(profile: Mapping[str, Any]) -> dict[str, Any]:
    """A profile as a prompt or a search may see it: the terms replaced, and neither the list
    of terms nor the list of employers to avoid."""
    terms = terms_of(profile)
    hidden = (PRIVATE_TERMS_KEY, AVOID_COMPANIES_KEY)
    return {k: scrubbed(v, terms) for k, v in profile.items() if k not in hidden}


def scrubbed_sources(
    sources: Iterable[CandidateSource], terms: Sequence[PrivateTerm]
) -> tuple[CandidateSource, ...]:
    """The person's sources with the terms replaced in their text and facts."""
    if not terms:
        return tuple(sources)
    return tuple(
        _with(
            s,
            text=scrubbed(s.text, terms),
            facts=scrubbed(s.facts, terms),
            filename=scrubbed(s.filename, terms),
        )
        for s in sources
    )


def strings_of(value: Any) -> Iterator[str]:
    """Every string in a piece of JSON."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, Mapping):
        for item in value.values():
            yield from strings_of(item)
    elif isinstance(value, list | tuple):
        for item in value:
            yield from strings_of(item)
