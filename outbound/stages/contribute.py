"""What a workspace's runs teach the shared verified lead directory (Phase 6g).

Every function writes observation rows in the caller's transaction: cheap, no network, folded
later by the platform. None of them records who contributed anything beyond the workspace the
row is stamped with, and that stamp is readable by the platform role only."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from outbound.db.uow import UnitOfWork
from outbound.domain.directory import CONTRIBUTABLE
from outbound.domain.entities import Company, Contact
from outbound.domain.enums import (
    WORKABLE_CONTACT_STATUSES,
    ContactSource,
    EmailStatus,
    EmploymentStatus,
    Provenance,
)
from outbound.domain.job_boards import BoardRef

_PLACED_SOURCES = (ContactSource.SITE, ContactSource.SEARCH, ContactSource.DATABASE)


def employment_of(contact: Contact) -> EmploymentStatus | None:
    """What the employment check says: a person the site names, or a search placed (by rules or
    a model) at the company, and not set aside since, works there. Otherwise nothing is said."""
    if contact.source in _PLACED_SOURCES and contact.status in WORKABLE_CONTACT_STATUSES:
        return EmploymentStatus.CURRENT
    return None


def share_typed(uow: UnitOfWork) -> bool:
    """Whether the workspace opted in to sharing addresses its people typed in."""
    return bool(uow.workspace_settings().get("directory_share_operator_contacts", False))


def share_person(
    uow: UnitOfWork,
    company: Company,
    contact: Contact,
    *,
    email: str,
    status: EmailStatus,
    provenance: Provenance,
    source: str,
    verified_by: str | None,
    now: datetime,
    employment: EmploymentStatus | None = None,
) -> bool:
    """Share a verified address and what is known of its person: name, title, LinkedIn profile
    and employment. An address the operator typed in is not shared unless the workspace opted
    in. Returns whether an observation was written."""
    if status not in CONTRIBUTABLE or not (contact.first_name and contact.last_name):
        return False
    if provenance is Provenance.OPERATOR_GIVEN and not share_typed(uow):
        return False
    uow.directory.observe_email(
        email=email,
        domain=company.domain,
        first_name=contact.first_name,
        last_name=contact.last_name,
        full_name=contact.full_name or f"{contact.first_name} {contact.last_name}",
        title=contact.title,
        provenance=provenance.value,
        source=source,
        verified_by=verified_by,
        observed_at=now,
        linkedin_url=contact.linkedin_url,
        employment=employment or employment_of(contact),
    )
    return True


def share_profiles(uow: UnitOfWork, company: Company, now: datetime) -> int:
    """Share every person placed at the company (not set aside) whose LinkedIn profile is known,
    with no proven address needed: the profile alone saves another customer a people search.
    A person with a proven address is shared with it too (``share_person``). Returns how many."""
    shared = 0
    for contact in uow.contacts.for_company(company.id):
        if not (contact.linkedin_url and contact.first_name and contact.last_name):
            continue
        if contact.status not in WORKABLE_CONTACT_STATUSES:
            continue
        uow.directory.observe_person(
            linkedin_url=contact.linkedin_url,
            domain=company.domain,
            first_name=contact.first_name,
            last_name=contact.last_name,
            full_name=contact.full_name or f"{contact.first_name} {contact.last_name}",
            title=contact.title,
            source=contact.source.value,
            observed_at=now,
            employment=employment_of(contact),
        )
        shared += 1
    return shared


def research_facts(research: dict[str, Any], legal_entity_type: str | None) -> dict[str, Any]:
    """What research read about the company that holds true for every customer: never the
    hooks, fit or answers, which are written for one workspace's brief."""
    return {
        "description": str(research.get("summary") or "")[:2_000],
        "sector": research.get("sector"),
        "products": research.get("products"),
        "tech": research.get("tech"),
        "legal_entity_type": legal_entity_type if legal_entity_type != "unknown" else None,
    }


def share_company(
    uow: UnitOfWork,
    company: Company,
    *,
    name: str | None,
    country_code: str | None,
    research: dict[str, Any],
    now: datetime,
    legal_entity_type: str | None = None,
) -> None:
    """Share what research found about the company itself: its own name, country, the job
    board and careers page, and the facts every customer can use (``research_facts``). A name
    or country the operator typed is not shared as found."""
    board = BoardRef.from_json(research.get("open_roles_board"))
    uow.directory.observe_company(
        company.domain,
        name=name if "name" not in company.manual_fields else None,
        country_code=country_code if "country_code" not in company.manual_fields else None,
        board=board.to_json() if board else None,
        careers_url=board.page_url if board else None,
        source="research",
        observed_at=now,
        facts=research_facts(research, legal_entity_type),
    )


def share_mention(
    uow: UnitOfWork, domain: str, name: str, facts: dict[str, Any], now: datetime
) -> None:
    """Share what a lead source said about a company discovery found, fit or not."""
    uow.directory.observe_company(
        domain,
        name=name or None,
        country_code=None,
        board=None,
        careers_url=None,
        source="discovery",
        observed_at=now,
        facts=facts,
    )


def share_catch_all(uow: UnitOfWork, company: Company, catch_all: bool, now: datetime) -> None:
    """Share what a verifier said about the whole domain: it accepts every address, or it does
    not. No person or address is part of it."""
    uow.directory.observe_company(
        company.domain,
        name=None,
        country_code=None,
        board=None,
        careers_url=None,
        source="verifier",
        observed_at=now,
        catch_all=catch_all,
    )
