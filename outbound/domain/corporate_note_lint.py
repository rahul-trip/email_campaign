"""Checks only a corporate job seeker's note gets, in code (Phase 6l, live fixes 15).

Pure text checks: a stock "what I do" triad repeated from note to note, an opener that is an
award or certification, "my current employer" phrasing, and an ask that does not use the
matched posting's own role title. Sellers and engineers never come here.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any

from outbound.domain.copy_lint import LintIssue, sentences_of

# The triad every note repeated ("set up and roll out programs, tighten audit controls,
# automate manual workflows"): two of these in one note is the template, not the person.
STOCK_PHRASES = (
    "set up and roll out",
    "roll out programs",
    "roll out programmes",
    "tighten audit controls",
    "tightening audit controls",
    "audit controls",
    "automate manual workflows",
    "automating manual workflows",
    "manual workflows",
)

_AWARD = re.compile(
    r"\b(top employers?|great place to work|best place to work|certified|certification|"
    r"europrivacy|iso\s?\d{3,5}|award(?:s|ed|-winning)?|named (?:a|one of)|ranked)\b",
    re.IGNORECASE,
)

_CURRENT_EMPLOYER = re.compile(
    r"\b(?:my|our)\s+(?:current|present)\s+(?:employer|company|organi[sz]ation|firm)\b"
    r"|\bat\s+my\s+(?:current|present)\s+(?:company|employer|organi[sz]ation|firm|job|role)\b",
    re.IGNORECASE,
)


def stock_phrase_issues(text: str) -> list[LintIssue]:
    """The note repeats the stock triad: two different stock phrases in one note."""
    low = " ".join(text.lower().split())
    found = [p for p in STOCK_PHRASES if p in low]
    # "roll out programs" inside "set up and roll out programs" is one phrase, not two
    distinct = [p for p in found if not any(p != q and p in q for q in found)]
    if len(distinct) < 2:
        return []
    return [
        LintIssue(
            "stock_phrase",
            f"The note repeats a stock line ({distinct[0]!r}, {distinct[1]!r}). Pick the one or two"
            " facts from the résumé that best match THIS posting's words or this company's need,"
            " and say them in your own words.",
        )
    ]


_PRODUCT_LIST = re.compile(
    r"\b(?:platform|suite|portfolio|solutions?|products?)\s+(?:includes?|comprises|spans|covers|"
    r"offers|consists)\b",
    re.IGNORECASE,
)


def is_award_opener(sentence: str) -> bool:
    """An opening that is an award, certification or ranking, or restates their product list,
    not a fact about the work."""
    return bool(_AWARD.search(sentence) or _PRODUCT_LIST.search(sentence))


def award_opener_issues(body: str) -> list[LintIssue]:
    sentences = sentences_of(body)
    if sentences and is_award_opener(sentences[0]):
        return [
            LintIssue(
                "weak_opener",
                "The opening is an award, a certification or a list of their products. Open with a"
                " fact about their work (a"
                " hiring signal, an open role, a product, news, a number from their own pages);"
                " if there is none, skip the opener and open with the open role.",
            )
        ]
    return []


def current_employer_issues(text: str) -> list[LintIssue]:
    if _CURRENT_EMPLOYER.search(text):
        return [
            LintIssue(
                "current_employer",
                "Do not write 'my current employer' or 'at my current company'. Say what the work"
                " was in general words, with no reference to who it was for.",
            )
        ]
    return []


def without_current_employer(body: str) -> str | None:
    """The body without the sentences that say it, when two or more are left and no question
    was cut; else None."""
    sentences = sentences_of(body)
    cut = [s for s in sentences if _CURRENT_EMPLOYER.search(s)]
    if not cut or any(c.rstrip().endswith("?") for c in cut):
        return None
    out = body
    for sentence in cut:
        out = out.replace(sentence, "", 1)
    out = re.sub(r"[ \t]{2,}", " ", out)
    out = "\n".join(line.strip() for line in out.split("\n"))
    out = re.sub(r"\n{3,}", "\n\n", out).strip()
    return out if len(sentences_of(out)) >= 2 else None


def _without_sentences(body: str, cut: Sequence[str]) -> str | None:
    """The body without these sentences, tidied, when two or more are left and no question was
    cut; else None."""
    if not cut or any(c.rstrip().endswith("?") for c in cut):
        return None
    out = body
    for sentence in cut:
        out = out.replace(sentence, "", 1)
    out = re.sub(r"[ \t]{2,}", " ", out)
    out = "\n".join(line.strip() for line in out.split("\n"))
    out = re.sub(r"\n{3,}", "\n\n", out).strip()
    return out if len(sentences_of(out)) >= 2 else None


def without_award_opener(body: str) -> str | None:
    """The body without an award or certification opening sentence; None when it has none or
    cutting it leaves fewer than two sentences."""
    sentences = sentences_of(body)
    if not sentences or not is_award_opener(sentences[0]):
        return None
    return _without_sentences(body, sentences[:1])


def without_stock_phrases(body: str) -> str | None:
    """The body without the sentences that carry the stock triad (only when the note repeats
    it, i.e. ``stock_phrase_issues`` fires); None when nothing can be cut cleanly."""
    if not stock_phrase_issues(body):
        return None
    cut = [s for s in sentences_of(body) if any(p in s.lower() for p in STOCK_PHRASES)]
    return _without_sentences(body, cut)


_DANGLING = {"a", "an", "the", "of", "for", "to", "in", "at", "on", "with", "and", "or", "by"}


def trimmed_subject(subject: str, limit: int = 6) -> str | None:
    """The subject cut to its first ``limit`` words, when it is longer and still ends on a
    meaningful word (not a dangling "for" or "the"); else None."""
    words = subject.split()
    if len(words) <= limit:
        return None
    kept = words[:limit]
    while kept and kept[-1].strip(",;:-").lower() in _DANGLING:
        kept.pop()
    if len(kept) < 2:
        return None
    return " ".join(kept).rstrip(",;:-")


def _squash(text: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text.lower()).split())


def role_match_issues(body: str, roles: Sequence[Mapping[str, Any]] | None) -> list[LintIssue]:
    """When an open role matched the company, the ask uses that posting's own title. ``roles``
    None or empty (none matched, or never read): nothing is checked."""
    titles = [str(r.get("title") or "").strip() for r in roles or []]
    titles = [t for t in titles if t]
    if not titles:
        return []
    text = _squash(body)
    if any(_squash(t) in text or _squash(without_level(t)) in text for t in titles):
        return near_miss_issues(body, titles)
    return [
        LintIssue(
            "role_match",
            "An open role matched this company: ask for it by the posting's own title"
            f" ({titles[0]!r}), not for a different role title.",
        )
    ]


# ---------------------------------------------------------------- posting titles and levels

_LEVEL_WORDS = {
    "i",
    "ii",
    "iii",
    "iv",
    "v",
    "senior",
    "sr",
    "jr",
    "junior",
    "lead",
    "principal",
    "staff",
}
_FILLER = {"a", "an", "the", "your", "our", "this", "that", "open", "new", "current", "posted"}
_NAMED = re.compile(
    r"((?:[A-Z][\w&/'-]*\s+){1,5}[A-Z][\w&/'-]*)\s+(?:posting|opening|vacancy|position|role)\b"
    r"|\b(?:posting|opening|role|position)\s+(?:for|of|as)\s+(?:an?\s+|the\s+)?"
    r"((?:[A-Z][\w&/'-]*\s*){2,6})"
)
_POSTING_WORDS = re.compile(r"\b(?:posting|opening|listing|posted|advert|vacancy)\b", re.I)


def _words(text: str) -> list[str]:
    return _squash(text).split()


def without_level(title: str) -> str:
    """A posting title without its level words ("Compensation Analyst III" -> "Compensation
    Analyst"); the title itself when nothing is left."""
    kept = [w for w in title.split() if re.sub(r"\W", "", w).lower() not in _LEVEL_WORDS]
    return " ".join(kept) or title


def _titles_of(roles: Sequence[Mapping[str, Any]] | None) -> list[str]:
    return [t for t in (str(r.get("title") or "").strip() for r in roles or []) if t]


def _named_titles(text: str) -> list[str]:
    found: list[str] = []
    for m in _NAMED.finditer(text):
        phrase = (m.group(1) or m.group(2) or "").strip()
        words = phrase.split()
        while words and words[0].lower() in _FILLER:
            words = words[1:]
        if len(words) >= 2:
            found.append(" ".join(words))
    return found


def _nearest(phrase: str, titles: Sequence[str]) -> str | None:
    """The posting title ``phrase`` is a near miss of: it shares a word with it, is not the
    title (level words aside) and says some other word."""
    mine = set(_words(without_level(phrase))) - _LEVEL_WORDS
    best: tuple[int, str] | None = None
    for title in titles:
        theirs = set(_words(without_level(title))) - _LEVEL_WORDS
        if mine == theirs:
            return None  # the title itself, perhaps without its level
        shared = len(mine & theirs)
        if shared and (best is None or shared > best[0]):
            best = (shared, title)
    return best[1] if best else None


def near_miss_issues(body: str, titles: Sequence[str]) -> list[LintIssue]:
    for phrase in _named_titles(body):
        if (title := _nearest(phrase, titles)) is not None:
            return [
                LintIssue(
                    "role_match",
                    f"The note calls the posting {phrase!r} but its title is {title!r}. Copy the"
                    " posting's title word for word.",
                )
            ]
    return []


def with_posting_title(text: str, roles: Sequence[Mapping[str, Any]] | None) -> str | None:
    """The text with a near-miss title (named as the posting) replaced by the posting's exact
    title; None when there is none to mend."""
    titles = _titles_of(roles)
    out = text
    for phrase in _named_titles(text):
        title = _nearest(phrase, titles)
        if title is not None:
            out = out.replace(phrase, title)
    return out if out != text else None


def posting_level_issues(
    text: str, roles: Sequence[Mapping[str, Any]] | None, given: str
) -> list[LintIssue]:
    """A posting's level (III, Senior, Lead...) copied into the person's own words when their
    roles never give that level. Sentences that name the posting keep it exact."""
    if without_posting_level(text, roles, given) is None:
        return []
    return [
        LintIssue(
            "posting_level",
            "The note repeats the posting's level (III, Senior, Lead...) as if it were the"
            " sender's. Name the kind of work only; keep the exact title only where the note"
            " names the posting.",
        )
    ]


def without_posting_level(
    text: str, roles: Sequence[Mapping[str, Any]] | None, given: str
) -> str | None:
    """The text with each posting title's level words cut from every sentence that is not
    naming the posting; None when nothing changes."""
    have = set(_words(given))
    out = text
    for title in _titles_of(roles):
        stripped = without_level(title)
        levels = [w for w in _words(title) if w in _LEVEL_WORDS and w not in have]
        if stripped == title or not levels:
            continue
        pattern = re.compile(re.escape(title), re.I)
        pieces = re.split(r"(?<=[.!?])\s+", out)
        fixed = [p if _POSTING_WORDS.search(p) else pattern.sub(stripped, p) for p in pieces]
        out = _rejoin(out, pieces, fixed)
    return out if out != text else None


def _rejoin(original: str, pieces: Sequence[str], fixed: Sequence[str]) -> str:
    out = original
    for before, after in zip(pieces, fixed, strict=True):
        if before != after:
            out = out.replace(before, after, 1)
    return out
