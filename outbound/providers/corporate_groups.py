"""A curated list of large corporate groups and their company domains.

Used to propose which companies a job seeker should not contact. The person confirms each one."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

DATA_FILE = Path(__file__).parent / "data" / "corporate_groups.json"

# Legal forms only, taken off the end of a name. "India" is part of a name ("Coal India").
_SUFFIXES = frozenset(
    [
        "private",
        "pvt",
        "limited",
        "ltd",
        "incorporated",
        "inc",
        "llc",
        "llp",
        "plc",
        "corporation",
        "corp",
        "company",
        "co",
        "gmbh",
    ]
)


@dataclass(frozen=True)
class CorporateGroup:
    name: str
    aliases: tuple[str, ...]
    domains: tuple[str, ...]


@dataclass(frozen=True)
class GroupProposal:
    """One company domain to propose, because the employer belongs to ``group``."""

    group: str
    domain: str


def normalise_name(name: str) -> str:
    """A company name as it is compared: case, punctuation and legal suffixes gone."""
    text = re.sub(r"\(\s*(?:india|i)\s*\)", " ", name.casefold())  # "X (India) Pvt Ltd"
    words = re.sub(r"[^\w&]+", " ", text.replace(".", "")).replace("&", " and ").split()
    while len(words) > 1 and words[-1] in _SUFFIXES:
        words.pop()
        if len(words) > 1 and words[-1] == "and":  # "& Co"
            words.pop()
    return " ".join(words)


@lru_cache(maxsize=1)
def load_groups() -> tuple[CorporateGroup, ...]:
    rows = json.loads(DATA_FILE.read_text(encoding="utf-8"))["groups"]
    return tuple(
        CorporateGroup(row["name"], tuple(row["aliases"]), tuple(row["domains"])) for row in rows
    )


@lru_cache(maxsize=1)
def _by_name() -> Mapping[str, CorporateGroup]:
    return {normalise_name(n): g for g in load_groups() for n in (g.name, *g.aliases)}


def group_for(employer_name: str) -> list[GroupProposal]:
    """The domains of the employer's group, or none. Whole names only, never a part of one."""
    group = _by_name().get(normalise_name(employer_name))
    return [GroupProposal(group.name, d) for d in group.domains] if group else []
