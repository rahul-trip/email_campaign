"""Qualifying a researched company against the campaign's brief, criterion by criterion (no I/O).

The brief's must-haves, buying signals and disqualifiers become numbered checks (``checks``:
``M1``, ``S1``, ``D1``...) that a model answers one by one with a verdict, its evidence and where
it found it. ``qualify`` turns those answers into the fit score and a reason a person can check:

- a disqualifier that is met rules the company out (score 0), whatever else is true;
- must-haves give up to 80, counted by weight, an unknown one counting half. A brief with no
  must-haves of its own is judged against its summary, company type and size instead
  (``implied_must_haves``), so a company nothing says is a fit no longer scores 60 for nothing.
  Only a brief with none of those (rule-outs only) scores 60 when none is met;
- each buying signal that is met adds 10, up to 20;
- a must-have that is not met or not known costs its share of those points and nothing more: few
  companies match everything, so there is no cap, and the reason names what is missing or unknown
  for a person to decide (ADR 0046);
- a job seeker's open role counts as a buying signal (``OpenRole``): one in their own line of
  work (strength 3) is met and lifts the score to at least ``OPEN_ROLE_FLOOR``, the gate's default
  minimum, so unknown must-haves about the company cannot screen out a company that is hiring for
  them; a related role (strength 2) is a met signal only. A rule-out still gives 0 first;
- a company is **hot** above 75 (``HOT_ABOVE``).

The scale meets the gate's default minimum of 60: every must-have met passes, and a company
nothing is known about fails.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from outbound.domain.brief import Brief, CompanyType, Criterion
from outbound.domain.enums import WorkspaceKind

MUST_HAVE_POINTS = 80
NO_MUST_HAVES = 60
SIGNAL_POINTS = 10
MAX_SIGNAL_POINTS = 20
MAX_TEXT = 300
OPEN_ROLE_FLOOR = 60  # the gate's default minimum fit score
OPEN_ROLE_ID = "R1"
HOT_ABOVE = 75  # a fit score above this is a hot lead; 75 itself and below is cold


def is_hot(score: int | None) -> bool:
    """A hot lead scores above 75. A lead with no score yet is neither hot nor cold."""
    return score is not None and score > HOT_ABOVE


class Verdict(StrEnum):
    MET = "met"
    NOT_MET = "not_met"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Check:
    """One criterion the model answers by its id."""

    id: str
    kind: str  # "must_have", "signal" or "disqualifier"
    text: str
    weight: int


@dataclass(frozen=True)
class Assessed:
    """A check with the model's answer to it."""

    check: Check
    verdict: Verdict
    evidence: str = ""
    source: str = ""
    from_site: bool = False  # evidence read on their homepage: no page to link


@dataclass(frozen=True)
class Qualification:
    score: int
    reason: str
    ruled_out: bool
    items: tuple[Assessed, ...]

    def to_json(self) -> dict[str, Any]:
        return {
            "score": self.score,
            "reason": self.reason,
            "ruled_out": self.ruled_out,
            "criteria": [
                {
                    "id": i.check.id,
                    "kind": i.check.kind,
                    "criterion": i.check.text,
                    "weight": i.check.weight,
                    "verdict": i.verdict.value,
                    "evidence": i.evidence,
                    "source": i.source,
                    **({"from_site": True} if i.from_site else {}),
                }
                for i in self.items
            ],
        }


_TYPE_WORDS = {
    CompanyType.STARTUP: "a start-up or scale-up, not an established firm",
    CompanyType.SME: "a small or mid-sized business",
    CompanyType.ENTERPRISE: "a large enterprise",
    CompanyType.PUBLIC_SECTOR: "a public-sector body",
}


def implied_must_haves(brief: Brief) -> tuple[Criterion, ...]:
    """What a brief with no must-haves still says a customer is: the summary (weight 2), the
    company type and the size. Never added to a brief that has must-haves of its own."""
    implied: list[Criterion] = []
    if brief.summary:
        implied.append(Criterion(f"It is the kind of company described here: {brief.summary}", 2))
    if brief.company_type in _TYPE_WORDS:
        implied.append(Criterion(f"It is {_TYPE_WORDS[brief.company_type]}", 1))
    if brief.size_range:
        implied.append(Criterion(f"Its size is about {brief.size_range}", 1))
    return tuple(implied)


SEGMENT_WEIGHT = 3


def segment_must_have(brief: Brief) -> Criterion | None:
    """What the company IS: the brief's segments, checked on their own whatever the must-haves
    say. A loose sector word ("operates in energy") or a link to the segment (buys from it,
    supplies it, serves it) does not make a company one of them; a household supplier is not
    an energy trader because it buys power from generators."""
    if not brief.segments:
        return None
    kinds = " or ".join(brief.segments)
    return Criterion(
        f"It is itself one of these kinds of company: {kinds}. This is its own business as its"
        " pages state it, not a company that only buys from, sells to, supplies or serves them",
        SEGMENT_WEIGHT,
    )


def checks(brief: Brief) -> list[Check]:
    """The brief's criteria, numbered: must-haves (or, with none, those the brief implies),
    the segment the company must itself be, then signals, then disqualifiers."""
    musts = brief.must_haves or implied_must_haves(brief)
    if (segment := segment_must_have(brief)) is not None:
        musts = (*musts, segment)
    return [
        *(Check(f"M{n}", "must_have", c.text, c.weight) for n, c in enumerate(musts, 1)),
        *(Check(f"S{n}", "signal", t, 1) for n, t in enumerate(brief.buying_signals, 1)),
        *(Check(f"D{n}", "disqualifier", t, 1) for n, t in enumerate(brief.disqualifiers, 1)),
    ]


# Evidence that DENIES something ("We do not sell hours and we do not staff"), and a rule that is
# itself a negative ("no engineering team"), which such words do support.
_NEGATED = re.compile(
    r"\b(?:do not|does not|did not|don['\u2019]t|doesn['\u2019]t|didn['\u2019]t|never|not an?|"
    r"no longer|are not|is not|aren['\u2019]t|isn['\u2019]t|we(?:'re| are) not|cannot|"
    r"can['\u2019]t)\b",
    re.IGNORECASE,
)
_NEGATIVE_RULE = re.compile(
    r"\b(?:no|not|non|without|never|lacks?|lacking|cannot|don['\u2019]t|doesn['\u2019]t|"
    r"isn['\u2019]t)\b",
    re.IGNORECASE,
)


def denies(rule: str, evidence: str) -> bool:
    """Whether the evidence offered for a rule-out says the opposite of it: a negated sentence
    ("we do not sell hours") for a rule that is not itself a negative ("sells developers'
    hours"). Such evidence is no reason to rule a company out, so the rule is unknown."""
    return bool(_NEGATED.search(evidence)) and not _NEGATIVE_RULE.search(rule)


def _text(value: object) -> str:
    return " ".join(str(value).split())[:MAX_TEXT] if isinstance(value, str) else ""


def _assess(check: Check, answer: object) -> Assessed:
    if not isinstance(answer, Mapping):
        return Assessed(check, Verdict.UNKNOWN)
    raw = answer.get("verdict")
    verdict = Verdict(raw) if raw in set(Verdict) else Verdict.UNKNOWN
    return Assessed(
        check,
        verdict,
        _text(answer.get("evidence")),
        _text(answer.get("source")),
        answer.get("from_site") is True,
    )


@dataclass(frozen=True)
class OpenRole:
    strength: int  # 2 related, 3 same line of work
    title: str
    url: str = ""


def qualify(
    brief: Brief,
    answers: Mapping[str, object],
    kind: WorkspaceKind = WorkspaceKind.SELLER,
    open_role: OpenRole | None = None,
) -> Qualification:
    """The fit score and reason from the model's answer to each check; a check it did not
    answer, or answered with nonsense, is unknown."""
    items = tuple(_assess(c, answers.get(c.id)) for c in checks(brief))
    if kind is WorkspaceKind.JOB_SEEKER:  # a rule-out the evidence denies is not met
        items = tuple(
            Assessed(i.check, Verdict.UNKNOWN, i.evidence, i.source, i.from_site)
            if i.check.kind == "disqualifier"
            and i.verdict is Verdict.MET
            and denies(i.check.text, i.evidence)
            else i
            for i in items
        )
    for item in items:
        if item.check.kind == "disqualifier" and item.verdict is Verdict.MET:
            why = f" ({item.evidence})" if item.evidence else ""
            return Qualification(0, f"Ruled out: {item.check.text}{why}", True, items)

    if kind is WorkspaceKind.JOB_SEEKER and open_role is not None:
        kindly = "in your line of work" if open_role.strength >= 3 else "related to your work"
        items = (
            *items,
            Assessed(
                Check(OPEN_ROLE_ID, "signal", f"Has an open role {kindly}", 1),
                Verdict.MET,
                open_role.title,
                open_role.url,
            ),
        )
    musts = [i for i in items if i.check.kind == "must_have"]
    signals = [i.check.text for i in items if i.check.kind == "signal" and i.verdict is Verdict.MET]
    total = sum(i.check.weight for i in musts)
    if total:
        met = sum(i.check.weight for i in musts if i.verdict is Verdict.MET)
        unknown = sum(i.check.weight for i in musts if i.verdict is Verdict.UNKNOWN)
        base = int(MUST_HAVE_POINTS * (met + unknown / 2) / total + 0.5)
    else:
        base = NO_MUST_HAVES
    score = min(100, base + min(MAX_SIGNAL_POINTS, SIGNAL_POINTS * len(signals)))
    if kind is WorkspaceKind.JOB_SEEKER and open_role is not None and open_role.strength >= 3:
        score = max(score, OPEN_ROLE_FLOOR)

    parts: list[str] = []
    if musts:
        count = sum(1 for i in musts if i.verdict is Verdict.MET)
        parts.append(f"Meets {count} of {len(musts)} must-haves")
        missing = [i.check.text for i in musts if i.verdict is Verdict.NOT_MET]
        unknowns = [i.check.text for i in musts if i.verdict is Verdict.UNKNOWN]
        if missing:
            parts.append("missing: " + ", ".join(missing))
        if unknowns:
            parts.append("not known: " + ", ".join(unknowns))
    else:
        parts.append("No must-haves set")
    if signals:
        now = "be hiring" if kind is WorkspaceKind.JOB_SEEKER else "buy now"
        parts.append(f"signs they may {now}: " + ", ".join(signals))
    return Qualification(score, "; ".join(parts), False, items)


def merge_rechecked(
    first: Mapping[str, Any], second: Mapping[str, Any], read: Collection[str]
) -> tuple[dict[str, Any], list[str]]:
    """The first answers, with those a second look at more pages settles. A criterion changes
    only when the second answer is met or not met, has evidence, and names a page that was
    read (its source is one of `read`); an unknown or unsupported answer never replaces the
    first. Returns the merged answers and the ids that changed."""
    merged = dict(first)
    changed: list[str] = []
    for cid, new in second.items():
        if not isinstance(new, Mapping) or cid not in first:
            continue
        if new.get("verdict") not in (Verdict.MET, Verdict.NOT_MET):
            continue
        if not _text(new.get("evidence")) or str(new.get("source") or "") not in read:
            continue
        old = first[cid]
        old_verdict = old.get("verdict") if isinstance(old, Mapping) else None
        old_evidence = _text(old.get("evidence")) if isinstance(old, Mapping) else ""
        old_source = str(old.get("source") or "") if isinstance(old, Mapping) else ""
        if (
            old_verdict == new.get("verdict")
            and old_evidence == _text(new.get("evidence"))
            and old_source == new.get("source")
        ):
            continue
        merged[cid] = dict(new)
        changed.append(cid)
    return merged, changed
