"""How big a company is, in three classes, and which classes a brief accepts. No I/O."""

from __future__ import annotations

import re
from collections.abc import Iterable
from enum import StrEnum
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # brief.py imports SizeClass from here
    from outbound.domain.brief import Brief


class SizeClass(StrEnum):
    STARTUP = "startup"  # fewer than about 200 people, usually up to Series B
    SCALEUP = "scaleup"  # about 200 to 2,000 people, private
    LARGE = "large"  # more than about 2,000 people, or listed, or part of such a group


LABELS = {
    SizeClass.STARTUP: "Start-up",
    SizeClass.SCALEUP: "Scale-up",
    SizeClass.LARGE: "Large company",
}
DESCRIPTIONS = {
    SizeClass.STARTUP: "fewer than 200 people",
    SizeClass.SCALEUP: "200 to 2,000 people",
    SizeClass.LARGE: "more than 2,000 people",
}

_BY_TYPE = {  # keyed by the values of brief.CompanyType
    "startup": (SizeClass.STARTUP, SizeClass.SCALEUP),
    "sme": (SizeClass.STARTUP, SizeClass.SCALEUP),
    "enterprise": (SizeClass.LARGE,),
    "public_sector": (SizeClass.LARGE,),
}
_NUMBER = re.compile(r"\d[\d,]*")
_MINIMUM_BEFORE = re.compile(r"(?:more\s+than|over|at\s+least)\s*$", re.IGNORECASE)


def _ordered(classes: set[SizeClass]) -> tuple[SizeClass, ...]:
    return tuple(c for c in SizeClass if c in classes)


def _from_range(text: str) -> tuple[SizeClass, ...]:
    maximum: list[int] = []
    minimum: list[int] = []
    for found in _NUMBER.finditer(text):
        digits = found.group().replace(",", "")
        value = int(digits) if digits else 0
        if text[found.end() : found.end() + 1] == "+" or _MINIMUM_BEFORE.search(
            text[: found.start()]
        ):
            minimum.append(value)
        else:
            maximum.append(value)
    if maximum:
        top = max(maximum)
        if top <= 200:
            return (SizeClass.STARTUP,)
        if top <= 2000:
            return (SizeClass.STARTUP, SizeClass.SCALEUP)
        return ()
    if minimum:
        low = min(minimum)
        if low >= 2000:
            return (SizeClass.LARGE,)
        if low >= 200:
            return (SizeClass.SCALEUP, SizeClass.LARGE)
    return ()


def size_classes(brief: Brief) -> tuple[SizeClass, ...]:
    """The classes a brief accepts; empty means any. A choice the person made wins outright
    (all three is any size); otherwise the company type and the size range decide."""
    if brief.size_classes:
        chosen = set(brief.size_classes)
        return () if chosen == set(SizeClass) else _ordered({SizeClass(c) for c in chosen})
    by_type = set(_BY_TYPE.get(brief.company_type.value, ()))
    by_range = set(_from_range(brief.size_range))
    if by_type and by_range:
        return _ordered(by_type & by_range or by_range)
    return _ordered(by_type or by_range)


def classes_from_text(texts: Iterable[str]) -> tuple[str, ...]:
    """The size classes a person's own words name ("50-500 staff", "1,000+"), as ``SizeClass``
    values in enum order; empty when the words name none, or all three (any size)."""
    found: set[SizeClass] = set()
    for text in texts:
        found.update(_from_range(text))
    return () if found == set(SizeClass) else tuple(c.value for c in _ordered(found))


_STAGES = (
    (SizeClass.LARGE, r"public|ipo|listed|nasdaq|nyse|nse|bse"),
    (SizeClass.SCALEUP, r"series\s+[c-z]|growth"),
    (SizeClass.STARTUP, r"pre-?seed|seed|series\s+[ab]|yc\s*[swfx]?\d{2}|yc"),
)


def class_of_stage(stage: str) -> SizeClass | None:
    """The class a stage word names ("Series A", "YC W24", "public"), if any."""
    text = stage.lower()
    for size, words in _STAGES:
        if re.search(rf"(?<![a-z0-9])(?:{words})(?![a-z0-9])", text):
            return size
    return None
