"""Whether an email's opening sentence is about the lead, or borrows another company's news.

A cold email opens with something that happened. That must be something about the lead (its own
news, or a fact from its own site), never a funding round or product launch of another company
that a sector search happened to turn up, and never a fact lifted from another lead's email.

The check is code, not a model: it finds the names (capitalised words) in the opening sentence,
drops the ones the lead's own notes also contain, and says which are left that belong to the
background items (industry news) or to other leads' emails. No I/O.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

_WORD = re.compile(r"[A-Za-z][A-Za-z0-9&.'\u2019\-]*")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")

# Capitalised words that are not names: sentence openers, months, days and common nouns.
_NOT_NAMES = frozenset(
    {
        "the", "this", "that", "these", "those", "last", "next", "today", "yesterday", "week",
        "month", "year", "when", "while", "after", "before", "just", "recently", "saw", "read",
        "noticed", "heard", "congrats", "congratulations", "your", "you", "our", "we", "they",
        "their", "its", "in", "on", "at", "for", "with", "from", "and", "but", "also", "now",
        "series", "seed", "ai", "new", "first", "second", "third", "q1", "q2", "q3", "q4",
        "january", "february", "march", "april", "may", "june", "july", "august", "september",
        "october", "november", "december", "monday", "tuesday", "wednesday", "thursday",
        "friday", "saturday", "sunday", "inc", "llc", "ltd", "corp", "co", "usd", "eur", "gbp",
    }
)  # fmt: skip
MIN_NAME = 4  # shorter capitalised words ("AWS", "It") are too common to tell a company by


def opening_sentence(body: str) -> str:
    """The first sentence of the first paragraph of an email's own text."""
    paragraph = next((p.strip() for p in body.split("\n\n") if p.strip()), "")
    flat = " ".join(paragraph.split())
    return _SENTENCE_END.split(flat, maxsplit=1)[0] if flat else ""


def _bare(word: str) -> str:
    """A word without its possessive (straight or curly apostrophe) or edge punctuation."""
    return re.sub(r"['\u2019]s$", "", word.strip(".'-&")).strip(".'-&")


def names_in(text: str) -> set[str]:
    """Capitalised words that look like a company or product name, lower-cased."""
    found: set[str] = set()
    for word in _WORD.findall(text):
        clean = _bare(word)
        if len(clean) >= MIN_NAME and clean[0].isupper() and clean.lower() not in _NOT_NAMES:
            found.add(clean.lower())
    return found


def borrowed_names(opener: str, *, own: Iterable[str], elsewhere: Iterable[str]) -> list[str]:
    """Names in ``opener`` that the lead's own texts (``own``) do not contain but the
    background items or other leads' emails (``elsewhere``) do: whose news is this?"""
    mine: set[str] = set()
    for text in own:
        mine |= names_in(text)
        mine |= {_bare(w).lower() for w in _WORD.findall(text) if len(w) >= MIN_NAME}
    theirs: set[str] = set()
    for text in elsewhere:
        theirs |= names_in(text)
    return sorted((names_in(opener) & theirs) - mine)


_TERM = re.compile(r"[a-z0-9][a-z0-9.\-]*")
_COMMON = frozenset(
    {
        "about", "after", "agent", "agents", "been", "before", "company", "companies", "from",
        "have", "into", "its", "last", "like", "looks", "month", "more", "news", "piece", "said",
        "says", "startup", "that", "their", "them", "they", "this", "week", "what", "which",
        "with", "year", "your",
    }
)  # fmt: skip
MIN_SHARED = 3  # words an opening shares with one industry item before it counts as being about it
_TO_THEM = re.compile(r"\b(?:you|your|yours)\b", re.I)


def _terms(text: str) -> set[str]:
    words = (w.strip(".-") for w in _TERM.findall(text.lower().replace("\u2019", "'")))
    return {w for w in words if len(w) >= MIN_NAME and w not in _COMMON and w not in _NOT_NAMES}


def retells(opener: str, *, company: str, own: Iterable[str], items: Iterable[str]) -> bool:
    """Whether ``opener`` retells an industry item although it names no other company ("The
    insurance department opened a review"): it shares more words with one item than with
    anything of the lead's own, and speaks neither of the lead nor to them."""
    if _TO_THEM.search(opener) or (names_in(opener) & names_in(company.title())):
        return False
    theirs, mine = _shared(opener, items), _shared(opener, own)
    return theirs >= MIN_SHARED and theirs > mine


def tells_own_news(opener: str, *, own: Iterable[str], elsewhere: Iterable[str]) -> bool:
    """Whether ``opener`` plainly tells something of the lead's own: it shares more words with one
    of the lead's texts than with any outside one. A capitalised word the outside items also use
    ("eight German batteries pooled through LAYR") then does not make it their news."""
    mine = _shared(opener, own)
    return mine >= MIN_SHARED and mine > _shared(opener, elsewhere)


def _shared(opener: str, texts: Iterable[str]) -> int:
    """The most words ``opener`` shares with any one of ``texts``."""
    said = _terms(opener)
    return max((len(said & _terms(text)) for text in texts), default=0)
