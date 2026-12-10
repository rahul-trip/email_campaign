"""The ideal-customer brief: who a campaign looks for, in parts the engine can use.

A model drafts it from the campaign's description and the sender profile; the operator can edit
it. Discovery picks its sources and searches from it, screening keeps or drops each company
found against it, and research qualifies a lead criterion by criterion. Stored as JSON on the
campaign (``campaigns.icp_brief``). Parsing is tolerant: what a model or a person wrote is
cleaned rather than refused, so a bad field never stops a run.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, fields, replace
from enum import StrEnum
from typing import Any

from outbound.domain.company_size import SizeClass
from outbound.domain.enums import WorkspaceKind
from outbound.domain.errors import InvalidInput
from outbound.domain.words import say

MAX_ITEMS = 12
MAX_ITEM_CHARS = 120
MAX_SUMMARY_CHARS = 1_000
MAX_WEIGHT = 3
_SIC = re.compile(r"^\d{4,5}$")  # a UK SIC code


class CompanyType(StrEnum):
    STARTUP = "startup"
    SME = "sme"
    ENTERPRISE = "enterprise"
    PUBLIC_SECTOR = "public_sector"
    ANY = "any"


@dataclass(frozen=True)
class Criterion:
    """A must-have, with how much it counts (1 to 3)."""

    text: str
    weight: int = 1


@dataclass(frozen=True)
class Brief:
    summary: str = ""
    company_type: CompanyType = CompanyType.ANY
    keywords: tuple[str, ...] = ()
    segments: tuple[str, ...] = ()
    regions: tuple[str, ...] = ()
    size_range: str = ""
    founded_after: int | None = None
    funding_stages: tuple[str, ...] = ()
    industry_codes: tuple[str, ...] = ()  # UK SIC codes, for the Companies House search
    must_haves: tuple[Criterion, ...] = ()
    disqualifiers: tuple[str, ...] = ()
    buying_signals: tuple[str, ...] = ()
    source_hints: tuple[str, ...] = ()  # kinds of page that list such companies
    seed_companies: tuple[str, ...] = ()  # examples of an ideal customer, for lookalikes
    size_classes: tuple[str, ...] = ()  # SizeClass values a job seeker chose; empty: derived
    remote: bool = False  # a job seeker wants remote roles

    @property
    def is_empty(self) -> bool:
        return self == Brief()

    @classmethod
    def from_json(cls, data: object) -> Brief:
        if not isinstance(data, Mapping):
            return cls()
        try:
            kind = CompanyType(str(data.get("company_type") or "any").strip().lower())
        except ValueError:
            kind = CompanyType.ANY
        founded = data.get("founded_after")
        return cls(
            summary=_text(data.get("summary"), MAX_SUMMARY_CHARS),
            company_type=kind,
            keywords=_texts(data.get("keywords")),
            segments=_texts(data.get("segments")),
            regions=_texts(data.get("regions")),
            size_range=_text(data.get("size_range"), MAX_ITEM_CHARS),
            founded_after=(
                founded if isinstance(founded, int) and 1900 <= founded <= 2100 else None
            ),
            funding_stages=_texts(data.get("funding_stages")),
            industry_codes=tuple(c for c in _texts(data.get("industry_codes")) if _SIC.match(c)),
            must_haves=_criteria(data.get("must_haves")),
            disqualifiers=_texts(data.get("disqualifiers")),
            buying_signals=_texts(data.get("buying_signals")),
            source_hints=_texts(data.get("source_hints")),
            seed_companies=_texts(data.get("seed_companies")),
            size_classes=_sizes(data.get("size_classes")),
            remote=data.get("remote") is True,
        )

    def to_json(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "summary": self.summary,
            "company_type": self.company_type.value,
            "keywords": list(self.keywords),
            "segments": list(self.segments),
            "regions": list(self.regions),
            "size_range": self.size_range,
            "founded_after": self.founded_after,
            "funding_stages": list(self.funding_stages),
            "industry_codes": list(self.industry_codes),
            "must_haves": [{"text": c.text, "weight": c.weight} for c in self.must_haves],
            "disqualifiers": list(self.disqualifiers),
            "buying_signals": list(self.buying_signals),
            "source_hints": list(self.source_hints),
            "seed_companies": list(self.seed_companies),
        }
        if self.size_classes:  # left out while empty: a seller's brief JSON is unchanged
            out["size_classes"] = list(self.size_classes)
        if self.remote:  # likewise
            out["remote"] = True
        return out


def _sizes(value: object) -> tuple[str, ...]:
    """The known size classes in the value, once each, in enum order."""
    given = {str(v).strip().lower() for v in value} if isinstance(value, list | tuple) else set()
    return tuple(c.value for c in SizeClass if c.value in given)


class RuleOutRefused(ValueError):
    """A rule-out could not be added or removed; ``code`` names why for the caller."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(detail)
        self.code = code


@dataclass(frozen=True)
class RuleOut:
    """A change to a campaign's rule-outs: which one, and what the list is now."""

    campaign_id: str
    rule_out: str
    disqualifiers: tuple[str, ...]


def rule_out_text(text: str) -> str:
    """A person's reason as a rule-out is kept: one line. Refused when blank or longer than an
    item of the brief may be, rather than cut short without their knowing."""
    cleaned = " ".join(text.split())
    if not cleaned:
        raise InvalidInput("say what rules a company out")
    if len(cleaned) > MAX_ITEM_CHARS:
        raise InvalidInput(f"a rule-out can be at most {MAX_ITEM_CHARS} characters: shorten it")
    return cleaned


def with_rule_out(brief: Brief, text: str) -> Brief:
    """``brief`` with one more rule-out (``text`` as ``rule_out_text`` gives it)."""
    if text.lower() in {d.lower() for d in brief.disqualifiers}:
        raise RuleOutRefused("rule_out_duplicate", "That is already a rule-out.")
    if len(brief.disqualifiers) >= MAX_ITEMS:
        raise RuleOutRefused(
            "rule_out_full",
            f"There are already {MAX_ITEMS} rule-outs, the most there can be: remove one first.",
        )
    return replace(brief, disqualifiers=(*brief.disqualifiers, text))


def without_rule_out(brief: Brief, text: str) -> Brief:
    """``brief`` without that rule-out, matched ignoring case and extra spaces."""
    wanted = " ".join(text.split()).lower()
    kept = tuple(d for d in brief.disqualifiers if d.lower() != wanted)
    if len(kept) == len(brief.disqualifiers):
        raise RuleOutRefused("rule_out_not_found", "That is not one of the rule-outs.")
    return replace(brief, disqualifiers=kept)


def with_own_answers(
    brief: Brief,
    *,
    seeds: Iterable[str] = (),
    rule_outs: Iterable[str] = (),
    signals: Iterable[str] = (),
) -> Brief:
    """``brief`` with the person's own answers present word for word, ahead of what a model
    wrote: example customers, who they never sell to, and what makes a buyer act now. Repeats
    (ignoring case) are dropped and each list stays within ``MAX_ITEMS``. A rule-out that is too
    long is refused with ``InvalidInput``, as any rule-out is."""
    own_rule_outs = [rule_out_text(r) for r in rule_outs if " ".join(str(r).split())]
    mine = replace(brief, disqualifiers=())
    for text in (*own_rule_outs, *brief.disqualifiers):
        try:
            mine = with_rule_out(mine, text)
        except RuleOutRefused:
            continue  # a repeat, or the list is full
    return replace(
        mine,
        seed_companies=_texts([*seeds, *brief.seed_companies]),
        buying_signals=_texts([*signals, *brief.buying_signals]),
    )


def onboarding_gaps(brief: Brief) -> tuple[str, ...]:
    """What makes a seller's brief too thin to finish setup on: no summary, fewer than two
    must-haves, or no rule-out. Advice, never a block."""
    out: list[str] = []
    if not brief.summary:
        out.append("Say in a sentence who you look for: every company is judged against it.")
    if len(brief.must_haves) < 2:
        out.append("Add at least two must-haves: facts a good match has to meet.")
    if not brief.disqualifiers:
        out.append("Add a rule-out: who you never sell to, such as competitors or vendors.")
    return tuple(out)


def gaps(brief: Brief, kind: WorkspaceKind | None = None) -> tuple[str, ...]:
    """What is missing from a brief that makes discovery and scoring weaker, in plain words
    for the person editing it. Empty when it is well specified."""
    out: list[str] = []
    if not brief.summary:
        out.append(
            say(
                kind,
                "Say in a sentence who you look for: the summary is what a company is judged"
                " against.",
                "Say in a sentence what kind of company you want to work for: the summary is"
                " what a company is judged against.",
            )
        )
    if not brief.must_haves:
        out.append(
            "No must-haves: a company is judged only against the summary"
            + (", the company type and the size." if brief.summary else ".")
            + say(
                kind,
                " Add two or three facts a good customer must have.",
                " Add two or three facts a company you would work for must have.",
            )
        )
    if not brief.disqualifiers:
        out.append(
            say(
                kind,
                "No rule-outs: vendors, competitors and companies that are too big will not be"
                " turned away. Say who you do not want.",
                "No rule-outs: companies you would not work for will not be turned away. Say"
                " which you do not want.",
            )
        )
    if not brief.keywords:
        out.append(
            "No keywords: directories are searched by the words of the summary and segments."
        )
    return tuple(out)


# Places a must-have can pin a company to, and the words that name each.
PLACES: dict[str, tuple[str, ...]] = {
    "US": ("us", "u.s.", "usa", "united states", "america", "american"),
    "UK": ("uk", "u.k.", "united kingdom", "britain", "british", "england"),
    "Europe": ("europe", "european", "eu"),
    "India": ("india", "indian"),
    "Canada": ("canada", "canadian"),
    "Australia": ("australia", "australian"),
    "Germany": ("germany", "german"),
    "France": ("france", "french"),
    "China": ("china", "chinese"),
    "Russia": ("russia", "russian"),
    "Middle East": ("middle east",),
    "Asia": ("asia", "asian", "apac"),
}
_LOCAL = re.compile(r"\b(?:based|headquartered|hq|located|registered|incorporated)\b", re.I)


def _places(text: str) -> set[str]:
    words = f" {re.sub(r'[^a-z. ]+', ' ', text.lower())} "
    return {place for place, names in PLACES.items() if any(f" {n} " in words for n in names)}


def _stem(word: str) -> str:
    word = word.lower().strip()
    for end in ("ies", "es", "s"):
        if word.endswith(end) and len(word) > len(end) + 3:
            return word[: -len(end)] + ("y" if end == "ies" else "")
    return word


# A rule-out that says the company LACKS something ("no engineering team") turns away companies
# without it; it does not conflict with a wanted title that belongs to that very function.
_LACKS = re.compile(
    r"^\W*(?:no|not|without|lacks?|lacking|never|has no|have no|does not have|doesn'?t have)\b",
    re.I,
)


def contradictions(
    brief: Brief, target_titles: Sequence[str] = (), kind: WorkspaceKind | None = None
) -> tuple[str, ...]:
    """Parts of a brief that work against each other, in plain words: regions a must-have
    rules out (those companies are found, researched and then fail), and a wanted job title
    that a rule-out turns away."""
    out: list[str] = []
    pinned: set[str] = set()
    for criterion in brief.must_haves:
        if _LOCAL.search(criterion.text):
            pinned |= _places(criterion.text)
    if pinned:
        outside = [
            r for r in brief.regions if (_places(r) or {r}) - pinned and not _places(r) <= pinned
        ]
        if outside:
            out.append(
                f"Regions include {', '.join(outside)}, but a must-have asks for companies "
                f"based in {', '.join(sorted(pinned))}: companies there are found, researched "
                "and then fail it. Drop those regions, or loosen the must-have."
            )
    for title in target_titles:
        words = {_stem(w) for w in re.findall(r"[A-Za-z]+", title) if len(w) > 3}
        for rule_out in brief.disqualifiers:
            if _LACKS.search(rule_out):
                continue
            if words & {_stem(w) for w in re.findall(r"[A-Za-z]+", rule_out)}:
                out.append(
                    f'"{title}" is a wanted job title, but the rule-out "{rule_out}" turns such '
                    "companies away. Keep one of the two."
                )
                break
    return tuple(out)


MAX_SEEKER_MUST_HAVES = 4
# A condition about where the person lives ("hires remotely from where Jo lives"): nobody can
# judge it, and with no place given it means nothing.
_WHERE_THEY_LIVE = re.compile(
    r"\bwhere\b[^.;]{0,60}\b(?:lives?|living|resides?|is based|are based|based)\b", re.IGNORECASE
)


def for_seeker(brief: Brief, *, location: str = "", name: str = "") -> Brief:
    """A job seeker's drafted brief with the must-haves nobody can judge taken out: one about
    where the person lives when no place was given, and one that names the person; and no more
    than four, the heaviest first kept (in the order written). A model drafted it; a person's own
    edit is never passed through this."""
    musts = brief.must_haves
    if not location.strip():
        musts = tuple(c for c in musts if not _WHERE_THEY_LIVE.search(c.text))
    if name.strip():
        musts = tuple(c for c in musts if name.strip().lower() not in c.text.lower())
    if len(musts) > MAX_SEEKER_MUST_HAVES:
        heaviest = sorted(range(len(musts)), key=lambda i: (-musts[i].weight, i))
        keep = set(heaviest[:MAX_SEEKER_MUST_HAVES])
        musts = tuple(c for i, c in enumerate(musts) if i in keep)
    return replace(brief, must_haves=musts)


def lacks_substance(brief: Brief) -> bool:
    """No keywords and no must-haves: discovery has nothing to search by and scoring nothing
    to judge by, as when a model's drafting failed and a plain fallback was stored."""
    return not brief.keywords and not brief.must_haves


def fill_gaps(brief: Brief, drafted: Brief) -> Brief:
    """``brief`` with every field it leaves empty taken from ``drafted``. What a person
    wrote is never replaced."""
    changes: dict[str, Any] = {}
    empty = Brief()
    for field in fields(Brief):
        if getattr(brief, field.name) == getattr(empty, field.name):
            changes[field.name] = getattr(drafted, field.name)
    return replace(brief, **changes)


def _text(value: object, limit: int) -> str:
    return " ".join(value.split())[:limit] if isinstance(value, str) else ""


def _texts(value: object) -> tuple[str, ...]:
    """Strings only, trimmed and shortened, blanks and repeats (ignoring case) dropped."""
    if not isinstance(value, list | tuple):
        return ()
    out: list[str] = []
    seen: set[str] = set()
    for item in value:
        text = _text(item, MAX_ITEM_CHARS)
        if text and text.lower() not in seen:
            seen.add(text.lower())
            out.append(text)
    return tuple(out[:MAX_ITEMS])


def _criteria(value: object) -> tuple[Criterion, ...]:
    if not isinstance(value, list | tuple):
        return ()
    out: list[Criterion] = []
    for item in value:
        raw = item.get("text") if isinstance(item, Mapping) else item
        text = _text(raw, MAX_ITEM_CHARS)
        if not text:
            continue
        weight = item.get("weight") if isinstance(item, Mapping) else 1
        weight = weight if isinstance(weight, int) and not isinstance(weight, bool) else 1
        out.append(Criterion(text, min(max(weight, 1), MAX_WEIGHT)))
    return tuple(out[:MAX_ITEMS])
