"""Rules of the verified lead directory (Phase 6g). No I/O.

The directory holds verified business facts shared between customers. What may be served, what
is worth contributing, and how a person is named for matching are decided here; storing them is
``outbound.db.repositories.directory``."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from outbound.domain.candidate import linkedin_profile_url
from outbound.domain.enums import DirectoryStatus, EmailStatus

DIRECTORY = "directory"  # its provider name in the cost ledger, and its finder's name

# Facts not confirmed again within this window are deleted.
RETENTION = timedelta(days=730)
# Only an address a verifier proved is worth sharing.
CONTRIBUTABLE = (EmailStatus.VALID, EmailStatus.CATCH_ALL_RESOLVED)
# A domain's "accepts every address" answer is a property of its mail server, which can change;
# an answer older than this is not used and the verifier is asked again.
CATCH_ALL_TTL = timedelta(days=90)
# Calls whose answers the directory never keeps: a model's reply (prompts hold profiles and
# drafts), a job seeker's own code-host profile, the employer-group lookup (their employer).
PRIVATE_OPERATIONS = ("complete", "profile", "group")
# What the directory keeps about a company beyond its name and country, newest first wins.
COMPANY_FACTS = (
    "description", "sector", "products", "tech", "tags", "founded", "size", "stage",
    "legal_entity_type", "source_urls",
)  # fmt: skip

_EMAIL = re.compile(r"[a-z0-9._%+'-]+@[a-z0-9.-]+\.[a-z]{2,}", re.IGNORECASE)
_LINKEDIN = re.compile(r"(?:https?://)?(?:[a-z]{2,3}\.)?linkedin\.com/in/[^\s\"'<>?#]+", re.I)


def research_facts(research: dict[str, Any], legal_entity_type: str | None) -> dict[str, Any]:
    """What research read about a company that holds true for every customer: never the hooks,
    fit or answers, which are written for one workspace's brief."""
    return {
        "description": str(research.get("summary") or "")[:2_000],
        "sector": research.get("sector"),
        "products": research.get("products"),
        "tech": research.get("tech"),
        "legal_entity_type": legal_entity_type if legal_entity_type != "unknown" else None,
    }


def identifiers(text: str) -> set[str]:
    """Every address and LinkedIn profile a vendor's answer names, as a removal would spell
    them: an address lower-cased, a profile in its canonical form."""
    found = {m.lower() for m in _EMAIL.findall(text)}
    for match in _LINKEDIN.findall(text):
        profile = linkedin_profile_url(match)
        if profile:
            found.add(profile)
    return found


def catch_all_fact(value: bool, observed_at: datetime) -> dict[str, Any]:
    """How a domain's catch-all answer is kept in ``directory_companies.details``."""
    return {"value": value, "at": observed_at.isoformat()}


def _when(fact: dict[str, Any]) -> datetime | None:
    try:
        at = datetime.fromisoformat(str(fact["at"]))
    except (KeyError, ValueError):
        return None
    return at if at.tzinfo else at.replace(tzinfo=UTC)


def newer_catch_all(kept: dict[str, Any] | None, observed_at: datetime) -> bool:
    """Whether an observation replaces the kept answer: the newest wins."""
    at = _when(kept) if kept else None
    return at is None or observed_at.astimezone(UTC) >= at


def catch_all_known(fact: dict[str, Any] | None, now: datetime) -> bool:
    """True only for a fresh answer that the domain accepts every address."""
    if not fact or fact.get("value") is not True:
        return False
    at = _when(fact)
    return at is not None and now.astimezone(UTC) - at <= CATCH_ALL_TTL


def person_key(first_name: str, last_name: str) -> tuple[str, str]:
    """How two customers' spellings of one person meet: trimmed and lower case."""
    return " ".join(first_name.lower().split()), " ".join(last_name.lower().split())


def servable(status: DirectoryStatus, verified_at: datetime, now: datetime) -> bool:
    """Only an undisputed, not-yet-expired fact is served. Every served address is verified once
    more before it is used (the waterfall always does), so how old it is matters little."""
    return status is DirectoryStatus.VERIFIED and now - verified_at <= RETENTION


def month(when: datetime) -> str:
    """The only date a customer sees: the month, so a hit never shows when someone else looked."""
    return f"{when:%Y-%m}"


@dataclass(frozen=True)
class DirectoryHit:
    """A served address, with nothing about who contributed it or when it was looked up."""

    email: str
    source: str
    verified_month: str


@dataclass(frozen=True)
class DirectoryPerson:
    """A person the directory serves for a company: verified, still working there as far as is
    known, with at least one verified address. Never says who contributed it or when."""

    full_name: str
    first_name: str
    last_name: str
    title: str | None
    linkedin_url: str | None


@dataclass(frozen=True)
class DirectoryCompany:
    """What the directory holds about a company itself, for a run to start from."""

    name: str | None
    country_code: str | None
    board_vendor: str | None = None  # the job board found (ashby, greenhouse, lever ...)
    board_name: str | None = None
    board_eu: bool = False
    careers_url: str | None = None
