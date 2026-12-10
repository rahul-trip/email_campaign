"""Stage 2: research one company and move it from ``new`` to ``researched``."""

from __future__ import annotations

from typing import Any

from outbound.db.uow import UnitOfWork
from outbound.domain.actors import SYSTEM
from outbound.domain.brief import Brief
from outbound.domain.entities import Contact
from outbound.domain.enums import (
    CompanyStatus,
    ContactSource,
    ContactStatus,
    LeadChargePart,
    LegalEntityType,
    WorkspaceKind,
)
from outbound.domain.job_boards import BoardRef
from outbound.domain.job_roles import Wish
from outbound.domain.names import display_name, same_person
from outbound.domain.placement import Placement
from outbound.domain.policies import OPERATOR_CHOSEN
from outbound.domain.private_terms import scrubbed
from outbound.domain.profile_lists import terms_of
from outbound.logging import get_logger
from outbound.stages.base import StageContext, StageResult
from outbound.stages.contribute import share_company, share_profiles
from outbound.stages.research.graph import (
    Person,
    ResearchDeps,
    ResearchInput,
    build_research_graph,
    run_research,
)

log = get_logger(__name__)


class ResearchStage:
    name = "research"
    input_status = CompanyStatus.NEW
    guard_policy = False
    spends = True

    def __init__(self, deps: ResearchDeps) -> None:
        self._graph = build_research_graph(deps)

    def handle(self, ctx: StageContext) -> StageResult:
        company = ctx.company
        known = ctx.read(
            lambda uow: (uow.contacts.for_company(company.id), uow.notes.for_company(company.id))
        )
        contacts, notes = known
        resume = (
            ctx.read(lambda uow: uow.candidate_sources.resume_text())
            if ctx.workspace.kind is WorkspaceKind.JOB_SEEKER
            else None
        )
        # The shared directory first (unless the lead skips it): what it holds costs nothing.
        # Nothing about who contributed it comes back.
        facts, held = (
            (None, [])
            if company.skip_directory
            else ctx.read(
                lambda uow: (
                    uow.directory.company_facts(company.domain),
                    uow.directory.people_at(company.domain, ctx.now),
                )
            )
        )
        board = (
            BoardRef.from_json(
                {"vendor": facts.board_vendor, "name": facts.board_name, "eu": facts.board_eu}
            )
            if facts and facts.board_vendor
            else None
        )
        campaign = ctx.campaign
        private = terms_of(ctx.workspace.sender_profile)
        icp = scrubbed(
            (campaign.icp_description if campaign else None)
            or str(ctx.workspace.sender_profile.get("narrative") or ""),
            private,
        )
        output = run_research(
            self._graph,
            ResearchInput(
                domain=company.domain,
                company_name=display_name(company.name, company.domain),
                country_code=company.country_code,
                notes="\n".join(n.body for n in notes),
                icp=icp,
                questions=scrubbed(campaign.research_questions, private) if campaign else (),
                target_titles=campaign.target_titles if campaign else (),
                has_operator_contact=any(c.source is ContactSource.OPERATOR for c in contacts),
                brief=Brief.from_json(scrubbed(campaign.icp_brief, private))
                if campaign and campaign.icp_brief
                else None,
                operator_chosen=company.source in OPERATOR_CHOSEN,
                kind=ctx.workspace.kind,
                wish=Wish.from_profile(ctx.workspace.sender_profile, resume)
                if ctx.workspace.kind is WorkspaceKind.JOB_SEEKER
                else Wish(),
                directory_people=tuple(held),
                directory_board=board if ctx.workspace.kind is WorkspaceKind.JOB_SEEKER else None,
            ),
        )

        research = output.research
        if ctx.workspace.kind is WorkspaceKind.JOB_SEEKER and "open_roles" not in research:
            # Nothing was read this time (a feed failed, or the page listed none): keep the list
            # an earlier read left, and its date and board, rather than lose or empty it.
            before = company.research or {}
            kept: dict[str, Any] = {
                k: before[k]
                for k in ("open_roles", "open_roles_read_at", "open_roles_board")
                if k in before and not research.get(k)
            }
            research = {**research, **kept}
        updates: dict[str, Any] = {
            "research": research,
            "research_answers": output.answers,
            "fit_score": output.fit_score,
            "fit_reason": output.fit_reason,
        }
        if output.matching_roles is not None:  # a job seeker's open roles were read
            updates["matching_roles"] = output.matching_roles
        # The name the company's own site uses. A name you typed is kept (manual_fields), and a
        # discovered lead arrives with none, or with an article's headline from older runs.
        if output.company_name and output.company_name != company.name:
            updates["name"] = output.company_name
        if output.country_code and not company.country_code:
            updates["country_code"] = output.country_code
        elif facts and facts.country_code and not (company.country_code or output.country_code):
            updates["country_code"] = facts.country_code  # research could not tell; others did
        if facts and facts.name and not (company.name or output.company_name):
            updates["name"] = facts.name
        if output.legal_entity_type is not LegalEntityType.UNKNOWN:
            updates["legal_entity_type"] = output.legal_entity_type

        def write(uow: UnitOfWork) -> None:
            save_people(uow, company.id, output.people)
            share_profiles(uow, company, ctx.now)  # people with a LinkedIn profile, address or not
            if not output.ruled_out_by_site:
                share_company(
                    uow,
                    company,
                    name=output.company_name,
                    country_code=output.country_code,
                    research=research,
                    now=ctx.now,
                    legal_entity_type=output.legal_entity_type.value,
                )

        reason = "researched"
        if output.people_from_directory:
            log.info(
                "people_from_directory",
                company_id=company.id,
                people=output.people_from_directory,
                search_skipped=output.people_search_skipped,
            )
            if output.people_search_skipped:
                reason += " (people from the shared directory; people search not needed)"
        return StageResult(
            CompanyStatus.RESEARCHED,
            reason=reason,
            company_updates=updates,
            write=write,
            # A discovered lead its own site rules out stops after the site read: no charge.
            charges=() if output.ruled_out_by_site else (LeadChargePart.RESEARCHED,),
        )


_STATUS = {
    Placement.WORKS_HERE: ContactStatus.CANDIDATE,
    Placement.UNSURE: ContactStatus.UNCONFIRMED,
    Placement.NOT_HERE: ContactStatus.NOT_HERE,
}


_SOURCE = {
    "search": ContactSource.SEARCH,
    "directory": ContactSource.DATABASE,
}


def _upgrade(uow: UnitOfWork, existing: Contact, person: Person) -> None:
    """A person a search found before and could not place, now placed as working here, becomes
    a candidate; a missing job title is filled. Never someone the operator gave, confirmed or
    set aside, and never a downgrade."""
    if existing.source is ContactSource.OPERATOR:
        return
    if existing.status is ContactStatus.UNCONFIRMED and person.placement is Placement.WORKS_HERE:
        uow.contacts.transition(
            existing.id,
            ContactStatus.CANDIDATE,
            reason="a later search placed them at this company",
            placement_note=None,
        )
    if person.title and not existing.title and "title" not in existing.manual_fields:
        uow.contacts.update_fields(existing.id, {"title": person.title}, actor=SYSTEM)


def save_people(uow: UnitOfWork, company_id: str, people: tuple[Person, ...]) -> int:
    """Add the people not already at the lead (by name or profile); returns how many."""
    known = uow.contacts.for_company(company_id)
    rank = len(known)
    added = 0
    for person in people:
        existing = next((c for c in known if same_person(c.full_name, person.name)), None)
        if existing is not None:
            _upgrade(uow, existing, person)
            continue
        if person.linkedin_url and (
            uow.contacts.linkedin_taken(person.linkedin_url)
            or uow.suppressions.is_linkedin_suppressed(person.linkedin_url)
        ):
            continue  # already here, or opted out with no address: never added again
        rank += 1
        added += 1
        first, _, last = person.name.partition(" ")
        uow.contacts.add(
            company_id,
            rank=rank,
            source=_SOURCE.get(person.source, ContactSource.SITE),
            full_name=person.name,
            first_name=first or None,
            last_name=last or None,
            title=person.title or None,
            linkedin_url=person.linkedin_url,
            status=_STATUS[person.placement],
            placement_note=person.reason or None,
        )
    return added
