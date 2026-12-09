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


def is_award_opener(sentence: str) -> bool:
    """An opening that is an award, certification or ranking, not a fact about the work."""
    return bool(_AWARD.search(sentence))


def award_opener_issues(body: str) -> list[LintIssue]:
    sentences = sentences_of(body)
    if sentences and is_award_opener(sentences[0]):
        return [
            LintIssue(
                "weak_opener",
                "The opening is an award or certification. Open with a fact about their work (a"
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
    if any(_squash(t) in text for t in titles):
        return []
    return [
        LintIssue(
            "role_match",
            "An open role matched this company: ask for it by the posting's own title"
            f" ({titles[0]!r}), not for a different role title.",
        )
    ]
