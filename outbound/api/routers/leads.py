from __future__ import annotations

from collections.abc import Sequence
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query

from outbound.api.deps import Services, record_activity, record_audit, require, services
from outbound.api.disclosure import company_out, email_out, is_staff, journey_out
from outbound.api.errors import ApiError
from outbound.api.schemas import (
    ArchiveManyIn,
    ArchiveManyOut,
    CompanyOut,
    CompanyPage,
    CompanyRowOut,
    ConnectionCampaignOut,
    ConnectionEmailOut,
    ConnectionLinkedInOut,
    ConnectionPlanOut,
    ConnectionRoleOut,
    ConnectionRunOut,
    ConnectionSignalOut,
    ConnectionsOut,
    ConsentIn,
    ConsentOut,
    ContactOut,
    DirectoryBadgeOut,
    DirectoryReportIn,
    DirectorySkipIn,
    FilterCountsOut,
    FindEmailAgainIn,
    FindEmailAgainOut,
    FindPeopleIn,
    FindPeopleManyIn,
    FindPeopleManyOut,
    FoundForLeadOut,
    JourneyOut,
    LeadOut,
    LeadSummaryOut,
    LinkedInOut,
    MessageOut,
    NoteOut,
    NotHereIn,
    OpenRolesListOut,
    OutcomeAnswer,
    OutcomeIn,
    OutcomeOut,
    PeopleCheckOut,
    PeopleFoundOut,
    PersonConnectionOut,
    PersonIn,
    PersonPatch,
    PlanIn,
    PlanOut,
    PolicySkipIn,
    ReachedPersonOut,
    RecipientIn,
    ReleaseIn,
    RetryEmailOut,
    RetryManyIn,
    RetryManyOut,
    RuleOutIn,
    RuleOutOut,
    RuleOutUndoIn,
    SignalsListOut,
    SkipCheckIn,
    TimelineOut,
    WaterfallOut,
)
from outbound.domain import activity as act
from outbound.domain.enums import (
    ActivityCategory,
    CampaignStatus,
    CompanySource,
    CompanyStatus,
    HoldReason,
    Track,
    WorkspaceKind,
)
from outbound.domain.outcomes import Bucket
from outbound.domain.permissions import Permission as P
from outbound.domain.vendor_words import neutral_event_data, plain_report
from outbound.services.leads import (
    LeadDetail,
    LeadError,
    OutcomeNotForWorkspace,
    PersonConnection,
)
from outbound.services.people import Reach
from outbound.services.runs import RunRequest

router = APIRouter(prefix="/api", tags=["leads"])


def _message(message: object) -> MessageOut:
    out = MessageOut.model_validate(message)
    out.lint_report = plain_report(out.lint_report)
    return out


def _mark_linkedin_first(svc: Services, rows: Sequence[CompanyOut]) -> None:
    """Say on a corporate job seeker's unproven catch-all leads that LinkedIn comes first. The
    track is read only when a lead's bucket depends on it."""
    held = [
        r
        for r in rows
        if r.has_linkedin
        and r.status is CompanyStatus.HELD
        and r.hold_reason is HoldReason.CATCH_ALL_UNVERIFIED
    ]
    if held and svc.settings.track() is Track.CORPORATE:
        for row in held:
            row.linkedin_first = True


# Events about the shared directory: a customer's timeline does not show them.
HIDDEN_EVENTS = frozenset({"skip_directory"})


def _lead(svc: Services, detail: LeadDetail, *, has_linkedin: bool = False) -> LeadOut:
    company = company_out(svc, detail.company)
    company.has_linkedin = has_linkedin
    return LeadOut(
        company=company,
        contacts=[
            ContactOut.model_validate(
                {**c.contact.__dict__, "emails": [email_out(svc, e) for e in c.emails]}
            )
            for c in detail.contacts
        ],
        messages=[_message(m) for m in detail.messages],
        notes=[NoteOut.model_validate(n) for n in detail.notes],
        plan=PlanOut.model_validate(detail.plan) if detail.plan else None,
        outcome=OutcomeOut.model_validate(detail.outcome) if detail.outcome else None,
        held_at=detail.held_at.value if detail.held_at else None,
        yc_jobs_url=detail.yc_jobs_url,
    )


@router.put(
    "/companies/{company_id}/outcome",
    response_model=OutcomeAnswer,
    dependencies=[Depends(require(P.LEADS_WRITE))],
)
def set_outcome(
    company_id: str, body: OutcomeIn, svc: Annotated[Services, Depends(services)]
) -> OutcomeAnswer:
    """Record what came of a company, or clear it with ``outcome`` null. A job seeker records
    replied, interview, not_here or no; a seller replied, meeting, not_now or no (another
    kind's value is 409 ``outcome_not_for_workspace``). The engine does not read it and
    nothing is sent."""
    try:
        record = svc.leads.set_outcome(company_id, body.outcome)
    except OutcomeNotForWorkspace as error:
        raise ApiError(409, "outcome_not_for_workspace", str(error)) from error
    record_activity(svc, act.LEAD_OUTCOME_SET, ActivityCategory.OUTREACH, outcome=body.outcome)
    return OutcomeAnswer(outcome=OutcomeOut.model_validate(record) if record else None)


@router.get("/companies", response_model=CompanyPage, dependencies=[Depends(require(P.LEADS_READ))])
def companies(
    svc: Annotated[Services, Depends(services)],
    status: CompanyStatus | None = None,
    hold_reason: HoldReason | None = None,
    campaign_id: str | None = None,
    q: str | None = None,
    waiting_for_credits: bool | None = None,
    min_fit: Annotated[int | None, Query(ge=0, le=100)] = None,
    hot: bool | None = None,
    source: CompanySource | None = None,
    country: Annotated[str | None, Query(min_length=2, max_length=2)] = None,
    bucket: Bucket | None = None,
    plan: Literal["any", "approve", "linkedin", "add_person", "retry", "wait", "skip"]
    | None = None,
    plan_due: bool | None = None,
    matching_roles: bool | None = None,
    outcome: Literal["any", "none", "replied", "interview", "not_here", "no", "meeting", "not_now"]
    | None = None,
    archived: bool = False,
    added_days: Annotated[int | None, Query(ge=1, le=366)] = None,
    sort: Literal[
        "newest", "fit", "updated", "name", "status", "country", "source", "priority"
    ] = "newest",
    direction: Literal["asc", "desc"] | None = None,
    include: Literal["summary"] | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> CompanyPage:
    items, total = svc.leads.search(
        status=status,
        hold_reason=hold_reason,
        campaign_id=campaign_id,
        text=q,
        waiting_for_credits=waiting_for_credits,
        min_fit=min_fit,
        hot=hot,
        source=source,
        country=country,
        bucket=bucket,
        plan=plan,
        plan_due=plan_due,
        matching_roles=matching_roles,
        outcome=outcome,
        archived=archived,
        added_days=added_days,
        sort=sort,
        direction=direction,
        limit=limit,
        offset=offset,
    )
    summaries = svc.reports.lead_summaries([c.id for c in items]) if include == "summary" else {}
    reachable, plans, outcomes = svc.leads.row_extras([c.id for c in items])
    rows = []
    for company in items:
        row = CompanyRowOut.model_validate(company)
        row.has_linkedin = company.id in reachable
        saved = plans.get(company.id)
        row.plan = PlanOut.model_validate(saved) if saved else None
        recorded = outcomes.get(company.id)
        row.outcome = OutcomeOut.model_validate(recorded) if recorded else None
        found = summaries.get(company.id)
        if found is not None:
            row.summary = LeadSummaryOut.model_validate(found)
        rows.append(row)
    _mark_linkedin_first(svc, rows)
    return CompanyPage(items=rows, total=total)


@router.get(
    "/companies/counts",
    response_model=FilterCountsOut,
    dependencies=[Depends(require(P.LEADS_READ))],
)
def company_counts(
    svc: Annotated[Services, Depends(services)],
    status: CompanyStatus | None = None,
    hold_reason: HoldReason | None = None,
    campaign_id: str | None = None,
    q: str | None = None,
    waiting_for_credits: bool | None = None,
    min_fit: Annotated[int | None, Query(ge=0, le=100)] = None,
    hot: bool | None = None,
    source: CompanySource | None = None,
    country: Annotated[str | None, Query(min_length=2, max_length=2)] = None,
    bucket: Bucket | None = None,
    plan: Literal["any", "approve", "linkedin", "add_person", "retry", "wait", "skip"]
    | None = None,
    plan_due: bool | None = None,
    matching_roles: bool | None = None,
    outcome: Literal["any", "none", "replied", "interview", "not_here", "no", "meeting", "not_now"]
    | None = None,
    archived: bool = False,
    added_days: Annotated[int | None, Query(ge=1, le=366)] = None,
) -> FilterCountsOut:
    """How many leads ``GET /api/companies`` matches with these filters, and how many it would
    with one of the filters the list offers set as well (or instead of its current value)."""
    return FilterCountsOut.model_validate(
        svc.leads.filter_counts(
            status=status,
            hold_reason=hold_reason,
            campaign_id=campaign_id,
            text=q,
            waiting_for_credits=waiting_for_credits,
            min_fit=min_fit,
            hot=hot,
            source=source,
            country=country,
            bucket=bucket,
            plan=plan,
            plan_due=plan_due,
            matching_roles=matching_roles,
            outcome=outcome,
            archived=archived,
            added_days=added_days,
        )
    )


@router.post(
    "/companies/archive",
    response_model=ArchiveManyOut,
    dependencies=[Depends(require(P.LEADS_WRITE))],
)
def archive(body: ArchiveManyIn, svc: Annotated[Services, Depends(services)]) -> ArchiveManyOut:
    """Set leads aside: out of the lists, counts and review queue, and not worked on. Their
    status and everything kept on them stay as they are."""
    changed, skipped = svc.leads.set_archived(body.company_ids, True)
    record_activity(svc, act.LEAD_ARCHIVED, ActivityCategory.OUTREACH, archived=True, count=changed)
    return ArchiveManyOut(changed=changed, skipped=skipped)


@router.post(
    "/companies/unarchive",
    response_model=ArchiveManyOut,
    dependencies=[Depends(require(P.LEADS_WRITE))],
)
def unarchive(body: ArchiveManyIn, svc: Annotated[Services, Depends(services)]) -> ArchiveManyOut:
    """Restore archived leads as they were."""
    changed, skipped = svc.leads.set_archived(body.company_ids, False)
    record_activity(
        svc, act.LEAD_ARCHIVED, ActivityCategory.OUTREACH, archived=False, count=changed
    )
    return ArchiveManyOut(changed=changed, skipped=skipped)


@router.post(
    "/companies/{company_id}/rule-out",
    response_model=RuleOutOut,
    dependencies=[Depends(require(P.CAMPAIGNS_WRITE))],
)
def add_rule_out(
    company_id: str, body: RuleOutIn, svc: Annotated[Services, Depends(services)]
) -> RuleOutOut:
    """Not a fit: add the person's reason to the brief of the lead's campaign as a rule-out.
    The lead and its email are not changed."""
    added = svc.settings.add_rule_out(company_id, body.reason)
    record_activity(svc, act.RULE_OUT_ADDED, ActivityCategory.DISCOVERY)
    return RuleOutOut.model_validate(added)


@router.post(
    "/companies/{company_id}/rule-out/undo",
    response_model=RuleOutOut,
    dependencies=[Depends(require(P.CAMPAIGNS_WRITE))],
)
def undo_rule_out(
    company_id: str, body: RuleOutUndoIn, svc: Annotated[Services, Depends(services)]
) -> RuleOutOut:
    """Remove a rule-out added from this lead."""
    removed = RuleOutOut.model_validate(svc.settings.remove_rule_out(company_id, body.text))
    record_activity(svc, act.RULE_OUT_UNDONE, ActivityCategory.DISCOVERY)
    return removed


@router.put(
    "/companies/{company_id}/plan",
    response_model=PlanOut | None,
    dependencies=[Depends(require(P.LEADS_WRITE))],
)
def set_plan(company_id: str, body: PlanIn, svc: Annotated[Services, Depends(services)]) -> Any:
    """Set a person's own next step for a lead (approve, LinkedIn, add a person, retry, wait,
    skip), with a note and an optional date, or clear it with ``choice`` null. The engine does
    not read it; it changes nothing it does."""
    plan = svc.leads.set_plan(company_id, body.choice, note=body.note, until=body.until)
    record_activity(svc, act.LEAD_PLAN_SET, ActivityCategory.OUTREACH, choice=body.choice)
    return PlanOut.model_validate(plan) if plan else None


@router.get(
    "/companies/{company_id}", response_model=LeadOut, dependencies=[Depends(require(P.LEADS_READ))]
)
def company(company_id: str, svc: Annotated[Services, Depends(services)]) -> LeadOut:
    detail = svc.leads.detail(company_id)
    lead = _lead(
        svc,
        detail,
        has_linkedin=company_id in svc.leads.with_linkedin([company_id]),
    )
    _mark_linkedin_first(svc, [lead.company])
    return lead


CONNECTED = 3  # roles or signals shown with a lead's people: a taste, with the total


def _connected(p: PersonConnection) -> PersonConnectionOut:
    email, note = p.email, p.linkedin
    return PersonConnectionOut(
        contact_id=p.contact.id,
        name=p.contact.full_name or "",
        title=p.contact.title or "",
        status=p.contact.status,
        email=ConnectionEmailOut(
            message_id=email.id, state=email.state, step=email.step, sent_at=email.sent_at
        )
        if email
        else None,
        linkedin=ConnectionLinkedInOut(draft_id=note.id, state=note.state, sent_at=note.sent_at)
        if note
        else None,
    )


@router.get(
    "/companies/{company_id}/connections",
    response_model=ConnectionsOut,
    dependencies=[Depends(require(P.LEADS_READ))],
)
def connections(company_id: str, svc: Annotated[Services, Depends(services)]) -> ConnectionsOut:
    """One lead's people, each with the email and the LinkedIn message written for them, the
    lead's closest open roles (a job seeker's) or newest buying signals (a seller's), the search
    that found it, its campaign and the person's plan for it, so a screen can link from one to
    the other. Read only."""
    found = svc.leads.connections(company_id)
    out = ConnectionsOut(
        company_id=found.company.id,
        company_name=found.company.name or found.company.domain,
        domain=found.company.domain,
        people=[_connected(p) for p in found.people],
    )
    if found.found_by is not None:
        run = found.found_by
        out.found_by = ConnectionRunOut(
            run_id=run.id, kind=run.kind, started_at=run.started_at or run.created_at
        )
    if found.campaign is not None:
        out.campaign = ConnectionCampaignOut(
            id=found.campaign.id,
            name=found.campaign.name,
            active=found.campaign.status is CampaignStatus.ACTIVE,
        )
    if found.plan is not None:
        out.plan = ConnectionPlanOut(choice=found.plan.choice, until=found.plan.until)
    if found.kind is WorkspaceKind.JOB_SEEKER:
        roles = svc.roles.list(company_id=company_id, limit=CONNECTED)
        out.roles = [
            ConnectionRoleOut(title=r.title, url=r.url, closeness=r.closeness) for r in roles.items
        ]
        out.roles_total = roles.total
    else:
        signals = svc.signals.list(company_id=company_id, limit=CONNECTED)
        out.signals = [
            ConnectionSignalOut(kind=s.kind, headline=s.headline, date=s.date)
            for s in signals.items
        ]
        out.signals_total = signals.total
    return out


@router.get(
    "/companies/{company_id}/journey",
    response_model=JourneyOut,
    dependencies=[Depends(require(P.LEADS_READ))],
)
def journey(company_id: str, svc: Annotated[Services, Depends(services)]) -> JourneyOut:
    return journey_out(svc, svc.leads.journey(company_id))


@router.get(
    "/companies/{company_id}/timeline",
    response_model=list[TimelineOut],
    dependencies=[Depends(require(P.LEADS_READ))],
)
def timeline(company_id: str, svc: Annotated[Services, Depends(services)]) -> list[TimelineOut]:
    entries = svc.leads.timeline(company_id)
    if is_staff(svc):
        return [TimelineOut.model_validate(e) for e in entries]
    return [  # customers read no vendor, source or directory (ADR 0057)
        TimelineOut.model_validate({**e.__dict__, "data": neutral_event_data(e.data)})
        for e in entries
        if e.type not in HIDDEN_EVENTS
    ]


@router.get(
    "/companies/{company_id}/waterfall",
    response_model=list[WaterfallOut],
    dependencies=[Depends(require(P.LEADS_READ))],
)
def waterfall(company_id: str, svc: Annotated[Services, Depends(services)]) -> list[WaterfallOut]:
    if not is_staff(svc):
        svc.leads.detail(company_id)  # a lead that is not here is still a 404
        return []
    return [WaterfallOut.model_validate(s) for s in svc.leads.waterfall(company_id)]


@router.post(
    "/companies/{company_id}/retry",
    response_model=CompanyOut,
    dependencies=[Depends(require(P.LEADS_WRITE))],
)
def retry(company_id: str, svc: Annotated[Services, Depends(services)]) -> CompanyOut:
    retried = svc.leads.retry(company_id)
    record_activity(svc, act.LEAD_RETRIED, ActivityCategory.OUTREACH)
    return company_out(svc, retried)


@router.post(
    "/companies/{company_id}/release-hold",
    response_model=CompanyOut,
    dependencies=[Depends(require(P.LEADS_WRITE))],
)
def release_hold(
    company_id: str, body: ReleaseIn, svc: Annotated[Services, Depends(services)]
) -> CompanyOut:
    released = svc.leads.release_hold(company_id, resume_to=body.resume_to)
    record_activity(svc, act.LEAD_HOLD_RELEASED, ActivityCategory.DISCOVERY, count=1)
    return company_out(svc, released)


@router.post(
    "/companies/{company_id}/research-again",
    response_model=CompanyOut,
    dependencies=[Depends(require(P.LEADS_WRITE))],
)
def research_again(company_id: str, svc: Annotated[Services, Depends(services)]) -> CompanyOut:
    again = svc.leads.research_again(company_id)
    record_activity(svc, act.LEAD_RESEARCHED_AGAIN, ActivityCategory.DISCOVERY)
    return company_out(svc, again)


@router.get(
    "/roles", response_model=OpenRolesListOut, dependencies=[Depends(require(P.LEADS_READ))]
)
def open_roles_list(
    svc: Annotated[Services, Depends(services)],
    closeness: Literal["close", "related", "all"] = "all",
    q: Annotated[str | None, Query(max_length=200)] = None,
    remote: Literal["yes", "no", "unknown"] | None = None,
    posted_days: Annotated[int | None, Query(ge=1, le=365)] = None,
    contact: Literal["ready", "searching", "none"] | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> OpenRolesListOut:
    """A job seeker's open roles across every company, the closest to what they look for first.
    Closeness is worked out now from the roles they look for. A seller's workspace is "not
    found"."""
    return OpenRolesListOut.model_validate(
        svc.roles.list(
            closeness=closeness,
            text=q,
            remote=remote,
            posted_days=posted_days,
            contact=contact,
            limit=limit,
            offset=offset,
        )
    )


@router.get(
    "/signals", response_model=SignalsListOut, dependencies=[Depends(require(P.LEADS_READ))]
)
def signals_list(
    svc: Annotated[Services, Depends(services)],
    kind: Literal["news", "trigger", "hiring", "tech", "hook"] | None = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    since_days: Annotated[int | None, Query(ge=1, le=365)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> SignalsListOut:
    """Buying signals across every company: dated news and market triggers, then hiring,
    technology and hooks research noted. Newest first, undated last. Read only."""
    return SignalsListOut.model_validate(
        svc.signals.list(kind=kind, text=q, since_days=since_days, limit=limit, offset=offset)
    )


@router.post(
    "/companies/{company_id}/open-roles",
    response_model=CompanyOut,
    dependencies=[Depends(require(P.LEADS_WRITE))],
)
def read_open_roles(company_id: str, svc: Annotated[Services, Depends(services)]) -> CompanyOut:
    """Read a job seeker's company's open roles again now, from the job board research found
    (refused within ten minutes of the last read). A seller's company is "not found"."""
    refreshed = svc.open_roles.refresh(company_id)
    record_activity(svc, act.OPEN_ROLES_REFRESHED, ActivityCategory.DISCOVERY)
    return company_out(svc, refreshed)


@router.post(
    "/companies/{company_id}/requalify",
    response_model=CompanyOut,
    dependencies=[Depends(require(P.LEADS_WRITE))],
)
def requalify(company_id: str, svc: Annotated[Services, Depends(services)]) -> CompanyOut:
    requalified = svc.leads.requalify(company_id)
    record_activity(svc, act.LEAD_REQUALIFIED, ActivityCategory.DISCOVERY)
    return company_out(svc, requalified)


@router.post(
    "/companies/{company_id}/policy-skip",
    response_model=CompanyOut,
    dependencies=[Depends(require(P.COMPLIANCE_WRITE))],
)
def skip_policy(
    company_id: str, body: PolicySkipIn, svc: Annotated[Services, Depends(services)]
) -> CompanyOut:
    skipped = svc.leads.skip_policy(company_id, body.from_stage, body.reason)
    record_activity(svc, act.POLICY_SKIPPED, ActivityCategory.OUTREACH)
    record_audit(svc, "policy_skipped", target_type="company", target_id=company_id)
    return company_out(svc, skipped)


@router.delete(
    "/companies/{company_id}/policy-skip",
    response_model=CompanyOut,
    dependencies=[Depends(require(P.COMPLIANCE_WRITE))],
)
def revoke_policy_skip(company_id: str, svc: Annotated[Services, Depends(services)]) -> CompanyOut:
    revoked = svc.leads.revoke_policy_skip(company_id)
    record_activity(svc, act.POLICY_SKIP_REVOKED, ActivityCategory.OUTREACH)
    record_audit(svc, "policy_skip_revoked", target_type="company", target_id=company_id)
    return company_out(svc, revoked)


@router.post(
    "/companies/retry",
    response_model=RetryManyOut,
    dependencies=[Depends(require(P.LEADS_WRITE))],
)
def retry_many(body: RetryManyIn, svc: Annotated[Services, Depends(services)]) -> RetryManyOut:
    """Retry every failed lead given, at the stage that failed, in one run started now."""
    retried, skipped = svc.leads.retry_many(body.company_ids)
    record_activity(svc, act.LEADS_RETRIED_BATCH, ActivityCategory.OUTREACH, count=retried)
    run = svc.runs.queue(RunRequest()) if retried else None
    return RetryManyOut(queued_run_id=run.id if run else None, retried=retried, skipped=skipped)


@router.post(
    "/companies/release-holds",
    response_model=RetryManyOut,
    dependencies=[Depends(require(P.LEADS_WRITE))],
)
def release_many(body: RetryManyIn, svc: Annotated[Services, Depends(services)]) -> RetryManyOut:
    """Release leads held only by your own choice (messaged on LinkedIn), in one run now."""
    released, skipped = svc.leads.release_many(body.company_ids)
    record_activity(svc, act.LEAD_HOLD_RELEASED, ActivityCategory.DISCOVERY, count=released)
    run = svc.runs.queue(RunRequest()) if released else None
    return RetryManyOut(queued_run_id=run.id if run else None, retried=released, skipped=skipped)


@router.post(
    "/companies/find-email-again",
    response_model=FindEmailAgainOut,
    dependencies=[Depends(require(P.LEADS_WRITE))],
)
def find_email_again(
    body: FindEmailAgainIn, svc: Annotated[Services, Depends(services)]
) -> FindEmailAgainOut:
    """Look again for the email of each lead held on a catch-all address, in one run."""
    asked, skipped = svc.leads.retry_email_for_companies(body.company_ids)
    record_activity(svc, act.EMAIL_SEARCH_AGAIN, ActivityCategory.DISCOVERY, count=asked)
    run = svc.runs.queue(RunRequest()) if asked else None
    return FindEmailAgainOut(queued_run_id=run.id if run else None, asked=asked, skipped=skipped)


@router.post("/companies/release-policy-holds", dependencies=[Depends(require(P.COMPLIANCE_WRITE))])
def release_policy_holds(svc: Annotated[Services, Depends(services)]) -> dict[str, int]:
    released = svc.leads.release_policy_holds()
    record_activity(svc, act.POLICY_HOLDS_RELEASED, ActivityCategory.OUTREACH, count=released)
    record_audit(svc, "policy_holds_released", count=released)
    return {"released": released}


@router.post(
    "/companies/{company_id}/change-recipient",
    response_model=CompanyOut,
    dependencies=[Depends(require(P.LEADS_WRITE))],
)
def change_recipient(
    company_id: str, body: RecipientIn, svc: Annotated[Services, Depends(services)]
) -> CompanyOut:
    changed = svc.leads.change_recipient(company_id, body.contact_id)
    record_activity(svc, act.RECIPIENT_CHANGED, ActivityCategory.DISCOVERY)
    record_audit(svc, "recipient_changed", target_type="company", target_id=company_id)
    return company_out(svc, changed)


@router.post(
    "/companies/{company_id}/people",
    response_model=ContactOut,
    status_code=201,
    dependencies=[Depends(require(P.LEADS_WRITE))],
)
def add_person(
    company_id: str, body: PersonIn, svc: Annotated[Services, Depends(services)]
) -> ContactOut:
    added = svc.leads.add_person(
        company_id,
        full_name=body.full_name,
        title=body.title,
        email=body.email,
        consent_basis=body.consent_basis,
        consent_evidence=body.consent_evidence,
    )
    record_activity(svc, act.PERSON_ADDED, ActivityCategory.DISCOVERY)
    return ContactOut.model_validate(
        {**added.contact.__dict__, "emails": [email_out(svc, e) for e in added.emails]}
    )


@router.patch(
    "/contacts/{contact_id}",
    response_model=ContactOut,
    dependencies=[Depends(require(P.LEADS_WRITE))],
)
def edit_person(
    contact_id: str, body: PersonPatch, svc: Annotated[Services, Depends(services)]
) -> ContactOut:
    updated = svc.leads.update_person(
        contact_id,
        full_name=body.full_name,
        title=body.title,
        email=body.email,
        linkedin_url=body.linkedin_url,
    )
    record_activity(svc, act.PERSON_EDITED, ActivityCategory.DISCOVERY)
    return ContactOut.model_validate(
        {**updated.contact.__dict__, "emails": [email_out(svc, e) for e in updated.emails]}
    )


@router.post(
    "/contacts/{contact_id}/consents",
    response_model=ConsentOut,
    status_code=201,
    dependencies=[Depends(require(P.LEADS_WRITE))],
)
def consent(
    contact_id: str, body: ConsentIn, svc: Annotated[Services, Depends(services)]
) -> ConsentOut:
    recorded = ConsentOut.model_validate(
        svc.leads.record_consent(contact_id, body.basis, body.evidence)
    )
    record_activity(svc, act.CONSENT_RECORDED, ActivityCategory.OUTREACH, kind=str(body.basis))
    record_audit(
        svc, "consent_recorded", target_type="contact", target_id=contact_id, kind=str(body.basis)
    )
    return recorded


@router.delete(
    "/contacts/{contact_id}", status_code=204, dependencies=[Depends(require(P.LEADS_WRITE))]
)
def remove_person(contact_id: str, svc: Annotated[Services, Depends(services)]) -> None:
    svc.leads.remove_person(contact_id)
    record_activity(svc, act.PERSON_REMOVED, ActivityCategory.DISCOVERY)


@router.post(
    "/contacts/{contact_id}/confirm",
    response_model=ContactOut,
    dependencies=[Depends(require(P.LEADS_WRITE))],
)
def confirm_person(contact_id: str, svc: Annotated[Services, Depends(services)]) -> ContactOut:
    confirmed = svc.leads.confirm_person(contact_id)
    record_activity(svc, act.PERSON_CONFIRMED, ActivityCategory.DISCOVERY)
    return ContactOut.model_validate(
        {
            **confirmed.contact.__dict__,
            "emails": [email_out(svc, e) for e in confirmed.emails],
        }
    )


@router.post(
    "/contact-emails/{email_id}/skip-verification",
    response_model=ContactOut,
    dependencies=[Depends(require(P.LEADS_WRITE))],
)
def skip_email_verification(
    email_id: str, body: SkipCheckIn, svc: Annotated[Services, Depends(services)]
) -> ContactOut:
    person = svc.leads.skip_email_verification(email_id, body.reason)
    record_activity(svc, act.EMAIL_VERIFICATION_SKIPPED, ActivityCategory.OUTREACH)
    record_audit(svc, "email_verification_skipped", target_type="contact_email", target_id=email_id)
    return ContactOut.model_validate(
        {**person.contact.__dict__, "emails": [email_out(svc, e) for e in person.emails]}
    )


@router.delete(
    "/contact-emails/{email_id}/skip-verification",
    response_model=ContactOut,
    dependencies=[Depends(require(P.LEADS_WRITE))],
)
def restore_email_verification(
    email_id: str, svc: Annotated[Services, Depends(services)]
) -> ContactOut:
    person = svc.leads.restore_email_verification(email_id)
    record_activity(svc, act.EMAIL_VERIFICATION_RESTORED, ActivityCategory.OUTREACH)
    record_audit(
        svc, "email_verification_restored", target_type="contact_email", target_id=email_id
    )
    return ContactOut.model_validate(
        {**person.contact.__dict__, "emails": [email_out(svc, e) for e in person.emails]}
    )


def _staff_only(svc: Services) -> None:
    """The directory is not the customer's to see (ADR 0057): for them these routes are not here."""
    if not is_staff(svc):
        raise ApiError(404, "not_found", "No such page.")


@router.get(
    "/companies/{company_id}/directory",
    response_model=DirectoryBadgeOut,
    dependencies=[Depends(require(P.LEADS_READ))],
)
def directory_badge(
    company_id: str, svc: Annotated[Services, Depends(services)]
) -> DirectoryBadgeOut:
    _staff_only(svc)
    badge = svc.directory.badge(company_id)
    return DirectoryBadgeOut(
        in_directory=badge.in_directory,
        verified_month=badge.verified_month,
        can_skip=badge.can_skip,
        skipping=badge.skipping,
    )


@router.post(
    "/companies/{company_id}/directory/report",
    status_code=204,
    dependencies=[Depends(require(P.DIRECTORY_REPORT))],
)
def directory_report(
    company_id: str, body: DirectoryReportIn, svc: Annotated[Services, Depends(services)]
) -> None:
    _staff_only(svc)
    svc.directory.report(company_id, body.field, body.reason)
    record_activity(svc, act.DIRECTORY_REPORTED, ActivityCategory.DISCOVERY)


@router.put(
    "/companies/{company_id}/directory/skip",
    response_model=DirectoryBadgeOut,
    dependencies=[Depends(require(P.DIRECTORY_SKIP))],
)
def directory_skip(
    company_id: str, body: DirectorySkipIn, svc: Annotated[Services, Depends(services)]
) -> DirectoryBadgeOut:
    _staff_only(svc)
    svc.directory.skip(company_id, body.skip)
    record_activity(svc, act.DIRECTORY_SKIPPED, ActivityCategory.DISCOVERY, mode=str(body.skip))
    return directory_badge(company_id, svc)


@router.post(
    "/contacts/{contact_id}/not-here",
    response_model=ContactOut,
    dependencies=[Depends(require(P.LEADS_WRITE))],
)
def not_here(
    contact_id: str, body: NotHereIn, svc: Annotated[Services, Depends(services)]
) -> ContactOut:
    """Say this person does not work at the lead: kept, greyed out, never written to."""
    moved = svc.leads.mark_not_here(contact_id, note=body.note)
    record_activity(svc, act.PERSON_NOT_HERE, ActivityCategory.DISCOVERY)
    return ContactOut.model_validate(
        {**moved.contact.__dict__, "emails": [email_out(svc, e) for e in moved.emails]}
    )


@router.post(
    "/companies/{company_id}/check-people",
    response_model=PeopleCheckOut,
    dependencies=[Depends(require(P.LEADS_WRITE))],
)
def check_people(company_id: str, svc: Annotated[Services, Depends(services)]) -> PeopleCheckOut:
    """Look again at who works here: set aside people whose profile says otherwise."""
    checked = svc.leads.check_people(company_id)
    record_activity(svc, act.PEOPLE_CHECKED, ActivityCategory.DISCOVERY)
    return PeopleCheckOut.model_validate(checked.__dict__)


@router.post(
    "/companies/{company_id}/find-people",
    response_model=PeopleFoundOut,
    dependencies=[Depends(require(P.LEADS_WRITE))],
)
def find_people(
    company_id: str,
    svc: Annotated[Services, Depends(services)],
    body: FindPeopleIn | None = None,
) -> PeopleFoundOut:
    """Search again for people at this lead (up to two searches, one model call): the people who
    decide by default, or the roles asked for. What is done for those found is the caller's
    choice: nothing, find their email, write a LinkedIn message, or both."""
    body = body or FindPeopleIn()
    result = svc.people.find(company_id, body.roles, Reach(body.reach))
    if result.error:
        raise LeadError(result.error)
    record_activity(
        svc, act.PEOPLE_SEARCH_STARTED, ActivityCategory.DISCOVERY, count=1, found=result.found
    )
    run = svc.runs.queue(RunRequest()) if result.email_asked else None
    return PeopleFoundOut(
        found=result.found,
        added=result.added,
        works_here=result.works_here,
        unsure=result.unsure,
        retried=result.retried,
        people=[ReachedPersonOut.model_validate(p) for p in result.people],
        queued_run_id=run.id if run else None,
    )


@router.post(
    "/companies/find-people",
    response_model=FindPeopleManyOut,
    dependencies=[Depends(require(P.LEADS_WRITE))],
)
def find_people_many(
    body: FindPeopleManyIn, svc: Annotated[Services, Depends(services)]
) -> FindPeopleManyOut:
    """The same search for up to 20 leads at once. Each lead costs AI credits; a lead whose
    search fails is reported on its own row and the rest go on."""
    results = svc.people.find_many(body.company_ids, body.roles, Reach(body.reach))
    record_activity(svc, act.PEOPLE_SEARCH_STARTED, ActivityCategory.DISCOVERY, count=len(results))
    run = svc.runs.queue(RunRequest()) if any(r.email_asked for r in results) else None
    return FindPeopleManyOut(
        leads=[
            FoundForLeadOut(
                company_id=r.company_id,
                found=r.found,
                added=r.added,
                people=[ReachedPersonOut.model_validate(p) for p in r.people],
                email_asked=r.email_asked,
                error=r.error,
            )
            for r in results
        ],
        queued_run_id=run.id if run else None,
    )


@router.post(
    "/contacts/{contact_id}/find-linkedin",
    response_model=LinkedInOut,
    dependencies=[Depends(require(P.LEADS_WRITE))],
)
def find_linkedin(contact_id: str, svc: Annotated[Services, Depends(services)]) -> LinkedInOut:
    """One search for this person's LinkedIn profile; saved only when it clearly fits."""
    found = svc.leads.find_linkedin(contact_id)
    record_activity(svc, act.LINKEDIN_LOOKUP_STARTED, ActivityCategory.DISCOVERY)
    return LinkedInOut(url=found)


@router.post(
    "/contacts/{contact_id}/retry-email",
    response_model=RetryEmailOut,
    dependencies=[Depends(require(P.LEADS_WRITE))],
)
def retry_email(contact_id: str, svc: Annotated[Services, Depends(services)]) -> RetryEmailOut:
    """Look for this person's email again, with fresh vendor answers, in a run queued now."""
    svc.leads.retry_email(contact_id)
    record_activity(svc, act.EMAIL_SEARCH_AGAIN, ActivityCategory.DISCOVERY, count=1)
    run = svc.runs.queue(RunRequest())
    return RetryEmailOut(queued_run_id=run.id)
