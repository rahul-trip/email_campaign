"""The platform's own console (Phase 6d): customers, plans, credits, people, settings, audit.

Platform admins and the alpha's superadmin only. Reads need ``admin.read``, changes ``admin.write``;
defining plans and the value of an AI credit needs ``admin.plans`` (superadmins).
Everything here is counts, plans and settings: an admin sees how a customer uses the service,
never the content of its leads. The one exception is a job seeker's search report, which staff
may download read-only; every download is written to the audit log.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict
from datetime import datetime
from typing import Annotated, Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response

from outbound.api.deps import identity, require_platform
from outbound.api.errors import ApiError
from outbound.api.report_pdf import report_response
from outbound.api.routers.conversations import Conv, item_out, thread_out
from outbound.api.schemas import (
    AccessStateOut,
    ActivityFacetsOut,
    ActivityInsightsOut,
    ActivityOut,
    ActivityPageOut,
    AdminConversationOut,
    AdminCreditsOut,
    AdminMailboxOut,
    AdminRoleIn,
    AdminUserOut,
    ApproveConversationIn,
    ApproveWorkspaceIn,
    AttentionOut,
    AuditChangeOut,
    AuditFacetsOut,
    AuditOut,
    AuditPageOut,
    BoardCountsOut,
    ChooseModelsIn,
    ConversationItemOut,
    CountryRulesIn,
    CreditValueIn,
    CustomerDetailOut,
    CustomerIn,
    CustomerOut,
    CustomerProgressOut,
    CustomerRowOut,
    DefaultPlanIn,
    DeleteCustomerIn,
    DirectoryCompaniesOut,
    DirectoryCompanyIn,
    DirectoryCompanyOut,
    DirectoryEntriesOut,
    DirectoryEntryIn,
    DirectoryEntryOut,
    DirectoryEntryPatch,
    DirectoryFiguresOut,
    DirectoryFlagOut,
    DirectoryHistoryOut,
    DirectoryOverviewOut,
    DirectoryResolveIn,
    DirectorySyncIn,
    DirectorySyncOut,
    DirectorySyncRequestOut,
    DirectorySyncResultOut,
    DismissConversationIn,
    EmptyLeadsIn,
    EmptyLeadsOut,
    EngineIn,
    ExtendAccessIn,
    ExtendConversationIn,
    FreeServiceOut,
    GrantConversationIn,
    GrantedOut,
    GrantIn,
    GrantOut,
    InviteRequestDismissIn,
    InviteRequestOut,
    KeyCheckOut,
    KeysAddedOut,
    LlmChargeOut,
    LlmModelIn,
    LlmModelOut,
    LlmProviderOut,
    LlmSettingsIn,
    MemberOut,
    MessageBodyIn,
    NoticeOut,
    OverrideIn,
    OverrideOut,
    OverviewOut,
    PlanChangeIn,
    PlanDefinition,
    PlanSaveIn,
    PlansOut,
    PlatformInvitationOut,
    PlatformInviteIn,
    PlatformRoleIn,
    PlatformSettingsIn,
    PlatformSettingsOut,
    ReopenSetupIn,
    RevealedKeyOut,
    ReviewLimitIn,
    StatusChangeIn,
    TakeDownIn,
    TakenDownOut,
    VendorCapIn,
    VendorKeyIn,
    VendorKeysIn,
    VendorOut,
    VendorPauseIn,
    VendorsOut,
    WorkerOut,
    WorkspaceRequestOut,
    WritingQualityOut,  # noqa: F401
    writing_quality,
)
from outbound.bootstrap import Container
from outbound.db.errors import NotFound
from outbound.db.types import utcnow
from outbound.domain import activity as act
from outbound.domain import audit as audit_catalogue
from outbound.domain.entitlements import Grant, Plan
from outbound.domain.enums import (
    ActivityCategory,
    ActivityChannel,
    InviteRequestStatus,
    MembershipRole,
    PlatformRole,
    UserStatus,
    WorkspaceKind,
    WorkspaceStatus,
)
from outbound.domain.permissions import PLATFORM_PERMISSIONS
from outbound.domain.permissions import Permission as P
from outbound.domain.platform_issues import issue_words
from outbound.domain.platform_settings import LLM_PROVIDERS, LlmModel, PlatformSettings
from outbound.providers.adapters.llm import PRESETS
from outbound.services.activity import ActivityRecorder
from outbound.services.admin import (
    WRITING_DAYS,
    AdminError,
    AdminService,
    CustomerDetail,
    CustomerRow,
)
from outbound.services.autodiscovery import review_limit
from outbound.services.conversations import Thread
from outbound.services.directory import DirectoryService, SyncStatus
from outbound.services.identity import CurrentUser, IdentityError, IdentityService
from outbound.services.vendors import VendorService

router = APIRouter(prefix="/api/admin", tags=["admin"])
Reader = Annotated[CurrentUser, Depends(require_platform(P.ADMIN_READ))]
Writer = Annotated[CurrentUser, Depends(require_platform(P.ADMIN_WRITE))]
KeyHolder = Annotated[CurrentUser, Depends(require_platform(P.ADMIN_KEYS))]
PlanMaker = Annotated[CurrentUser, Depends(require_platform(P.ADMIN_PLANS))]


def admin(request: Request) -> AdminService:
    service: AdminService = request.app.state.admin
    return service


Admin = Annotated[AdminService, Depends(admin)]


def vendor_service(request: Request) -> VendorService:
    service: VendorService = request.app.state.vendors
    return service


Vendors = Annotated[VendorService, Depends(vendor_service)]


# ------------------------------------------------------------------ mapping


def _row(row: CustomerRow) -> CustomerRowOut:
    quota = row.quota
    return CustomerRowOut(
        id=row.workspace.id,
        name=row.workspace.name,
        slug=row.workspace.slug,
        kind=row.workspace.kind,
        status=row.workspace.status.value,
        deletion_due_at=row.workspace.deletion_due_at,
        plan_code=row.plan.code,
        plan_name=row.plan.name,
        access=quota.access.value,
        access_until=quota.access_until,
        period_start=quota.period_start,
        period_end=quota.period_end,
        engine_stop=row.workspace.engine_stop,
        country_rules=row.workspace.country_rules,
        review_limit=review_limit(row.workspace.settings),
        credits=AdminCreditsOut(
            plan_monthly=row.plan.monthly_credits,
            monthly=quota.credits.monthly,
            granted=quota.credits.granted,
            allowance=quota.credits.allowance,
            used_milli=quota.credits.used_milli,
            remaining_milli=quota.credits.remaining_milli,
        ),
        credits_milli=row.credits_milli,
        cost_micro_usd=row.cost_micro_usd,
        leads=row.leads,
        members=row.members,
        mailboxes=row.mailboxes,
        mailbox_problems=row.mailbox_problems,
        waiting=row.waiting,
        last_active=row.last_active,
        open_request=row.open_request,
        near_limit=row.near_limit,
        features=sorted(quota.entitlements.features),
        seats=quota.entitlements.seats,
        mailbox_limit=quota.entitlements.mailboxes,
        active_campaigns=quota.entitlements.active_campaigns,
        max_leads_per_run=quota.entitlements.max_leads_per_run,
        max_prospect_budget_credits=quota.entitlements.max_prospect_budget_credits,
    )


def _audit(entry: dict[str, Any]) -> AuditOut:
    kind = audit_catalogue.entry(entry["action"])
    return AuditOut(
        id=entry["id"],
        at=entry["at"],
        actor=entry.get("actor", ""),
        workspace=entry.get("workspace", ""),
        workspace_id=entry["workspace_id"],
        action=entry["action"],
        target_type=entry["target_type"],
        target_id=entry["target_id"],
        note=entry["note"],
        data=entry["data"] or {},
        category=kind.category.value,
        destructive=kind.destructive,
        summary=audit_catalogue.summary(entry["action"], entry["data"]),
        changes=[
            AuditChangeOut(
                field=c.field,
                label=audit_catalogue.label(c.field),
                before=audit_catalogue.show(c.before),
                after=audit_catalogue.show(c.after),
            )
            for c in audit_catalogue.changes(entry["action"], entry["data"])
        ],
        actor_user_id=entry.get("actor_user_id"),
        actor_name=entry.get("actor_name", ""),
        workspace_slug=entry.get("workspace_slug"),
    )


def _detail(found: CustomerDetail) -> CustomerDetailOut:
    return CustomerDetailOut(
        row=_row(found.row),
        overrides=[
            OverrideOut(
                id=o.id, key=o.key, value=o.value, created_at=o.created_at,
                expires_at=o.expires_at, revoked_at=o.revoked_at, note=o.note,
            )
            for o in found.overrides
        ],
        grants=[_grant(g) for g in found.grants],
        members=[
            MemberOut(
                user_id=u.id, email=u.email, name=u.name, role=m.role.value,
                last_login_at=u.last_login_at,
            )
            for m, u in found.members
        ],
        mailboxes=[
            AdminMailboxOut(
                id=m.id, address=m.address, gateway=m.gateway.value, status=m.status.value,
                last_checked_at=m.last_checked_at,
                dns_ok=bool(m.dns_check.get("ok")) if m.dns_check else None,
            )
            for m in found.mailboxes
        ],
        requests=[_audit(a) for a in found.requests],
        activity=[_audit(a) for a in found.activity],
        plan_started_at=found.assignment.started_at if found.assignment else None,
        plan_note=found.assignment.note if found.assignment else "",
    )  # fmt: skip


def _grant(g: Grant) -> GrantOut:
    return GrantOut(
        id=g.id, step=g.step.value if g.step else None, amount=g.amount,
        created_at=g.created_at, expires_at=g.expires_at, revoked_at=g.revoked_at, note=g.note,
    )  # fmt: skip


def _plan(plan: Plan, customers: int) -> PlanDefinition:
    return PlanDefinition(
        code=plan.code,
        name=plan.name,
        monthly_credits=plan.monthly_credits,
        seats=plan.seats,
        mailboxes=plan.mailboxes,
        active_campaigns=plan.active_campaigns,
        max_leads_per_run=plan.max_leads_per_run,
        max_prospect_budget_credits=plan.max_prospect_budget_credits,
        features=sorted(plan.features),
        access_days=plan.access_days,
        customers=customers,
    )


def _settings(settings: PlatformSettings, version: int) -> PlatformSettingsOut:
    return PlatformSettingsOut(
        kill_runs=settings.kill_runs,
        kill_drafts=settings.kill_drafts,
        superadmin_enabled=settings.superadmin_enabled,
        country_rules_enabled=settings.country_rules_enabled,
        announcement=settings.announcement,
        version=version,
    )


# ------------------------------------------------------------------ overview and customers


@router.get("/overview", response_model=OverviewOut)
def overview(_: Reader, service: Admin) -> OverviewOut:
    found = service.overview()
    return OverviewOut(
        customers=found.customers,
        sellers=found.sellers,
        job_seekers=found.job_seekers,
        expiring=found.expiring,
        leads_added=found.leads_added,
        drafts_made=found.drafts_made,
        credits_milli=found.credits_milli,
        credits_by_provider=found.credits_by_provider,
        cost_micro_usd=found.cost_micro_usd,
        cost_by_provider=found.cost_by_provider,
        waiting=found.waiting,
        waiting_customers=found.waiting_customers,
        writing=writing_quality(found.writing, WRITING_DAYS),
        worker=WorkerOut(**found.worker.__dict__),
        attention=[
            AttentionOut(
                kind=a.kind,
                workspace_id=a.workspace_id,
                workspace_name=a.workspace_name,
                detail=a.detail,
                user_id=a.user_id,
            )
            for a in found.attention
        ],
        activity=[_audit(a) for a in found.activity],
    )


@router.get("/notice-board", response_model=list[NoticeOut])
def notice_board(_: Reader, service: Admin) -> list[NoticeOut]:
    """Internal platform issues that need staff, newest first, each with what to do."""
    out = []
    for i in service.notice_board():
        title, advice = issue_words(i.kind, i.model, i.step, i.max_tokens)
        out.append(
            NoticeOut(
                id=i.id,
                kind=i.kind,
                title=title,
                advice=advice,
                model=i.model,
                step=i.step,
                count=i.count,
                first_at=i.first_at,
                last_at=i.last_at,
            )
        )
    return out


@router.post("/notice-board/{notice_id}/dismiss", status_code=204)
def dismiss_notice(notice_id: str, staff: Writer, service: Admin) -> Response:
    service.dismiss_notice(notice_id, by=staff.user.id)
    return Response(status_code=204)


# ------------------------------------------------------------------ the board (0065)


def _admin_thread(found: Thread) -> AdminConversationOut:
    base = thread_out(found)
    c = found.conversation
    return AdminConversationOut(
        **base.model_dump(),
        person=found.person, workspace_slug=found.workspace_slug, data=c.data,
        screenshot_url=(
            f"/api/admin/conversations/{c.id}/screenshot" if found.has_screenshot else None
        ),
        closed_at=c.closed_at, closed_by=c.closed_by, dismiss_reason=c.dismiss_reason,
    )  # fmt: skip


@router.get("/board", response_model=list[ConversationItemOut])
def board(
    _: Reader,
    conversations: Conv,
    filter_: Annotated[
        Literal["all", "people", "requests", "feedback", "platform"], Query(alias="filter")
    ] = "all",
    status: Annotated[Literal["waiting", "answered", "done"] | None, Query()] = None,
) -> list[ConversationItemOut]:
    """One list: conversations, requests for an invitation and open platform issues, newest
    activity first. With no ``status`` it shows what is open (``done`` conversations hide);
    ``status=done`` lists the closed ones, and issues show only with no status."""
    now = utcnow()
    try:
        return [item_out(i, now) for i in conversations.board(filter_, status)]
    except AdminError as error:
        raise ApiError(error.status, error.code, error.detail) from None


@router.get("/board/counts", response_model=BoardCountsOut)
def board_counts(_: Reader, conversations: Conv) -> BoardCountsOut:
    people, platform = conversations.board_counts()
    return BoardCountsOut(people_waiting=people, platform_open=platform)


@router.get("/customers/{workspace_id}/conversations", response_model=list[ConversationItemOut])
def customer_conversations(
    workspace_id: str, _: Reader, conversations: Conv
) -> list[ConversationItemOut]:
    """Everything one customer's people said to the team, all statuses, newest first."""
    now = utcnow()
    return [item_out(i, now) for i in conversations.for_workspace(workspace_id)]


@router.get("/conversations/{conversation_id}", response_model=AdminConversationOut)
def conversation(conversation_id: str, _: Reader, conversations: Conv) -> AdminConversationOut:
    return _admin_thread(conversations.staff_thread(conversation_id))


@router.get("/conversations/{conversation_id}/screenshot")
def conversation_screenshot(conversation_id: str, _: Reader, conversations: Conv) -> Response:
    """The feedback screenshot's bytes, with their content type. Staff only."""
    shot = conversations.screenshot(conversation_id)
    return Response(
        content=shot.content, media_type=shot.mime,
        headers={"Cache-Control": "private, no-store", "Content-Disposition": "inline"},
    )  # fmt: skip


@router.post("/conversations/{conversation_id}/reply", response_model=AdminConversationOut)
def reply_conversation(
    conversation_id: str, body: MessageBodyIn, staff: Writer, conversations: Conv
) -> AdminConversationOut:
    """Answer the person: the conversation becomes ``answered`` and their bell and email hear."""
    return _admin_thread(_run(conversations.reply, conversation_id, body.body, by=staff.user.id))


@router.post("/conversations/{conversation_id}/done", response_model=AdminConversationOut)
def done_conversation(
    conversation_id: str, staff: Writer, conversations: Conv
) -> AdminConversationOut:
    return _admin_thread(_run(conversations.done, conversation_id, by=staff.user.id))


@router.post("/conversations/{conversation_id}/dismiss", response_model=AdminConversationOut)
def dismiss_conversation(
    conversation_id: str, body: DismissConversationIn, staff: Writer, conversations: Conv
) -> AdminConversationOut:
    return _admin_thread(
        _run(conversations.dismiss, conversation_id, by=staff.user.id, reason=body.reason)
    )


@router.post("/conversations/{conversation_id}/grant-credits", response_model=AdminConversationOut)
def grant_conversation_credits(
    conversation_id: str, body: GrantConversationIn, staff: Writer, conversations: Conv
) -> AdminConversationOut:
    """Give the AI credits (the customer grant) and tell the person in the thread."""
    return _admin_thread(
        _run(conversations.grant_credits, conversation_id, body.amount, by=staff.user.id)
    )


@router.post("/conversations/{conversation_id}/extend", response_model=AdminConversationOut)
def extend_conversation(
    conversation_id: str, body: ExtendConversationIn, staff: Writer, conversations: Conv
) -> AdminConversationOut:
    """Give more time (``extend_access`` until a date) and tell the person in the thread."""
    return _admin_thread(_run(conversations.extend, conversation_id, body.until, by=staff.user.id))


@router.post(
    "/conversations/{conversation_id}/approve-workspace", response_model=AdminConversationOut
)
def approve_conversation_workspace(
    conversation_id: str,
    staff: Writer,
    conversations: Conv,
    body: ApproveConversationIn | None = None,
) -> AdminConversationOut:
    """Give the person the new workspace they asked for, then close the conversation."""
    chosen = body or ApproveConversationIn()
    return _admin_thread(
        _run(
            conversations.approve_workspace,
            conversation_id,
            by=staff.user.id,
            name=chosen.name,
            website=chosen.website,
            kind=chosen.kind,
        )
    )


def _run(call: Callable[..., Thread], *args: Any, **kwargs: Any) -> Thread:
    try:
        return call(*args, **kwargs)
    except AdminError as error:
        raise ApiError(error.status, error.code, error.detail) from None


@router.get("/customers", response_model=list[CustomerRowOut])
def customers(
    _: Reader,
    service: Admin,
    q: str = "",
    plan: str | None = None,
    access: str | None = None,
    kind: WorkspaceKind | None = None,
    near_limit: bool = False,
    waiting: bool = False,
    mailbox_problem: bool = False,
) -> list[CustomerRowOut]:
    rows = service.customers(
        search=q, plan=plan, access=access, kind=kind, near_limit=near_limit,
        waiting=waiting, mailbox_problem=mailbox_problem,
    )  # fmt: skip
    return [_row(r) for r in rows]


@router.post("/customers", response_model=CustomerOut, status_code=201)
def create_customer(
    body: CustomerIn, staff: Writer, ids: Annotated[IdentityService, Depends(identity)]
) -> CustomerOut:
    """Create a customer's workspace and invite its first admin."""
    try:
        workspace, invitation = ids.create_customer(
            body.name, body.admin_email, by=staff.user.id, website=body.website, kind=body.kind
        )
    except IdentityError as error:
        raise ApiError(error.status, error.code, error.detail) from None
    return CustomerOut(workspace_id=workspace.id, slug=workspace.slug, invited=invitation.email)


@router.get("/customers/{workspace_id}", response_model=CustomerDetailOut)
def customer(workspace_id: str, _: Reader, service: Admin) -> CustomerDetailOut:
    return _detail(service.customer(workspace_id))


@router.get("/customers/{workspace_id}/progress", response_model=CustomerProgressOut)
def customer_progress(workspace_id: str, _: Reader, service: Admin) -> CustomerProgressOut:
    """How a new customer is getting on, for the console's Getting started card."""
    found = service.progress(workspace_id)
    f = found.figures
    return CustomerProgressOut(
        workspace_id=found.workspace.id,
        slug=found.workspace.slug,
        created_at=found.workspace.created_at,
        setup_done=found.setup_done,
        setup_total=found.setup_total,
        first_run_at=f.first_run_at,
        first_run_status=f.first_run_status.value if f.first_run_status else None,
        candidates=f.candidates,
        leads=f.leads,
        in_review=f.in_review,
        approved=f.approved,
        last_active=f.last_active,
        credits_remaining_milli=found.credits_remaining_milli,
        stage=found.stage,
        pages_live=f.pages_live if found.workspace.kind is WorkspaceKind.JOB_SEEKER else None,
        next_step=found.next_step,
    )


@router.patch("/customers/{workspace_id}/plan", response_model=CustomerDetailOut)
def change_plan(
    workspace_id: str, body: PlanChangeIn, staff: Writer, service: Admin
) -> CustomerDetailOut:
    service.set_plan(workspace_id, body.plan, by=staff.user.id, note=body.note)
    return _detail(service.customer(workspace_id))


@router.post("/customers/{workspace_id}/access", response_model=CustomerDetailOut)
def extend_access(
    workspace_id: str, body: ExtendAccessIn, staff: Writer, service: Admin
) -> CustomerDetailOut:
    service.extend_access(
        workspace_id, by=staff.user.id, days=body.days, until=body.until, note=body.note
    )
    return _detail(service.customer(workspace_id))


@router.patch("/customers/{workspace_id}/status", response_model=CustomerDetailOut)
def change_status(
    workspace_id: str, body: StatusChangeIn, staff: Writer, service: Admin
) -> CustomerDetailOut:
    service.set_status(workspace_id, WorkspaceStatus(body.status), by=staff.user.id, note=body.note)
    return _detail(service.customer(workspace_id))


@router.post("/customers/{workspace_id}/pages/withdraw", response_model=TakenDownOut)
def take_down_page(
    workspace_id: str, body: TakeDownIn, staff: Writer, service: Admin
) -> TakenDownOut:
    """Take one of a job seeker's public pages down: paste its link. For abuse; the person is
    not asked. Safe to repeat."""
    company_id, name, state = service.take_down_page(workspace_id, body.address, by=staff.user.id)
    return TakenDownOut(company_id=company_id, company_name=name, state=state.value)


@router.post("/customers/{workspace_id}/engine", response_model=CustomerDetailOut)
def set_engine(
    workspace_id: str, body: EngineIn, staff: Writer, service: Admin
) -> CustomerDetailOut:
    """Start or stop a customer's automatic work. A stop here can only be lifted here."""
    service.set_engine(workspace_id, running=body.running, by=staff.user.id, note=body.note)
    return _detail(service.customer(workspace_id))


@router.post("/customers/{workspace_id}/reopen-setup", response_model=CustomerDetailOut)
def reopen_setup(
    workspace_id: str, body: ReopenSetupIn, staff: Writer, service: Admin
) -> CustomerDetailOut:
    """Open a customer's guided setup again from step 1 (job seeker or customer search).
    Deletes nothing; the customer sees it next time they open the app."""
    service.reopen_setup(workspace_id, by=staff.user.id, note=body.note)
    return _detail(service.customer(workspace_id))


@router.post("/customers/{workspace_id}/empty-leads", response_model=EmptyLeadsOut)
def empty_leads(
    workspace_id: str, body: EmptyLeadsIn, staff: Writer, service: Admin
) -> EmptyLeadsOut:
    """Delete every lead of a customer and what was found for them, to start fresh from the
    profile they have now. Keeps the profile, campaigns, mailboxes, suppressions and credits.
    ``confirm`` is the workspace's slug; refused while a run is active. Audited."""
    removed = service.empty_leads(
        workspace_id, confirm=body.confirm, by=staff.user.id, note=body.note
    )
    return EmptyLeadsOut(removed=removed, companies=removed.get("companies", 0))


@router.put("/customers/{workspace_id}/review-limit", response_model=CustomerDetailOut)
def set_review_limit(
    workspace_id: str, body: ReviewLimitIn, staff: Writer, service: Admin
) -> CustomerDetailOut:
    """Change how many drafts may wait in Review before a customer's discovery pauses."""
    service.set_review_limit(workspace_id, body.limit, by=staff.user.id, note=body.note)
    return _detail(service.customer(workspace_id))


@router.put("/customers/{workspace_id}/country-rules", response_model=CustomerDetailOut)
def set_country_rules(
    workspace_id: str, body: CountryRulesIn, staff: Writer, service: Admin
) -> CustomerDetailOut:
    """Switch a customer's country rules on or off; null follows the platform setting."""
    service.set_country_rules(workspace_id, body.choice, by=staff.user.id, note=body.note)
    return _detail(service.customer(workspace_id))


@router.post("/customers/{workspace_id}/delete", response_model=CustomerDetailOut | None)
def delete_customer(
    workspace_id: str, body: DeleteCustomerIn, staff: Writer, service: Admin
) -> CustomerDetailOut | None:
    """Close a customer and delete it after the grace period, or now. Members keep accounts."""
    found = service.customer(workspace_id)
    if body.confirm.strip() != found.row.workspace.name.strip():
        raise ApiError(422, "confirm_mismatch", "Type the customer's name exactly to confirm.")
    service.schedule_deletion(workspace_id, by=staff.user.id, note=body.note, now_=body.now)
    return _detail(service.customer(workspace_id))


@router.post("/customers/{workspace_id}/restore", response_model=CustomerDetailOut)
def restore_customer(workspace_id: str, staff: Writer, service: Admin) -> CustomerDetailOut:
    """Take back a deletion that is not due yet."""
    service.restore(workspace_id, by=staff.user.id)
    return _detail(service.customer(workspace_id))


@router.get("/workspace-requests", response_model=list[WorkspaceRequestOut])
def workspace_requests(_: Reader, service: Admin) -> list[WorkspaceRequestOut]:
    return [
        WorkspaceRequestOut(
            user_id=r.user_id,
            email=r.email,
            name=r.name,
            website=r.website,
            note=r.note,
            created_at=r.at,
            kind=r.kind,
        )
        for r in service.workspace_requests()
    ]


@router.post("/workspace-requests/{user_id}/approve", response_model=CustomerOut, status_code=201)
def approve_workspace_request(
    user_id: str,
    body: ApproveWorkspaceIn,
    staff: Writer,
    ids: Annotated[IdentityService, Depends(identity)],
    conversations: Conv,
) -> CustomerOut:
    """Give the person a new workspace, with them as its admin."""
    try:
        made = ids.approve_workspace_request(
            user_id, body.name, by=staff.user.id, website=body.website, kind=body.kind
        )
    except NotFound:
        raise ApiError(404, "not_found", "No such user.") from None
    except IdentityError as error:
        raise ApiError(error.status, error.code, error.detail) from None
    conversations.settle_workspace_request(user_id, by=staff.user.id)
    return CustomerOut(workspace_id=made.id, slug=made.slug, invited="")


@router.post("/workspace-requests/{user_id}/dismiss", status_code=204)
def dismiss_workspace_request(
    user_id: str, staff: Writer, service: Admin, conversations: Conv
) -> None:
    service.dismiss_workspace_request(user_id, by=staff.user.id)
    conversations.settle_workspace_request(user_id, by=staff.user.id)


@router.put("/customers/{workspace_id}/overrides", response_model=CustomerDetailOut)
def set_override(
    workspace_id: str, body: OverrideIn, staff: Writer, service: Admin
) -> CustomerDetailOut:
    service.set_override(
        workspace_id, body.key, body.value, by=staff.user.id,
        expires_at=body.expires_at, note=body.note,
    )  # fmt: skip
    return _detail(service.customer(workspace_id))


@router.delete(
    "/customers/{workspace_id}/overrides/{override_id}", response_model=CustomerDetailOut
)
def revoke_override(
    workspace_id: str, override_id: str, staff: Writer, service: Admin
) -> CustomerDetailOut:
    service.revoke_override(workspace_id, override_id, by=staff.user.id)
    return _detail(service.customer(workspace_id))


@router.post("/customers/{workspace_id}/grants", response_model=GrantedOut, status_code=201)
def grant_credits(
    workspace_id: str, body: GrantIn, staff: Writer, service: Admin, conversations: Conv
) -> GrantedOut:
    made, released = service.grant(
        workspace_id, body.amount, by=staff.user.id,
        expires_at=body.expires_at, note=body.note, resume_now=body.resume_now,
    )  # fmt: skip
    conversations.settle_credits(workspace_id, by=staff.user.id)
    return GrantedOut(
        grant=_grant(made),
        resumed_leads=released.leads,
        resumed_rows=released.rows,
    )  # fmt: skip


@router.delete("/customers/{workspace_id}/grants/{grant_id}", response_model=CustomerDetailOut)
def revoke_grant(
    workspace_id: str, grant_id: str, staff: Writer, service: Admin
) -> CustomerDetailOut:
    service.revoke_grant(workspace_id, grant_id, by=staff.user.id)
    return _detail(service.customer(workspace_id))


@router.post("/customers/{workspace_id}/resume", response_model=CustomerDetailOut)
def resume(workspace_id: str, staff: Writer, service: Admin) -> CustomerDetailOut:
    service.resume(workspace_id, by=staff.user.id)
    return _detail(service.customer(workspace_id))


@router.post("/customers/{workspace_id}/dismiss-request", response_model=CustomerDetailOut)
def dismiss_request(workspace_id: str, staff: Writer, service: Admin) -> CustomerDetailOut:
    service.dismiss_request(workspace_id, by=staff.user.id)
    return _detail(service.customer(workspace_id))


# ------------------------------------------------------------------ users


@router.get("/users", response_model=list[AdminUserOut])
def users(_: Reader, service: Admin, q: str = "") -> list[AdminUserOut]:
    return [
        AdminUserOut(
            id=row.user.id,
            email=row.user.email,
            name=row.user.name,
            platform_role=row.user.platform_role.value if row.user.platform_role else None,
            status=row.user.status.value,
            last_login_at=row.user.last_login_at,
            workspaces=[f"{name} ({role})" for name, role in row.workspaces],
            workspace_kinds=[WorkspaceKind(k) for k in row.kinds or []],
        )
        for row in service.users(q)
    ]


@router.post("/users/{user_id}/disable", status_code=204)
def disable_user(user_id: str, staff: Writer, service: Admin) -> None:
    if user_id == staff.user.id:
        raise ApiError(409, "not_yourself", "You cannot disable your own account.")
    service.set_user_status(user_id, UserStatus.DISABLED, by=staff.user.id)


@router.post("/users/{user_id}/enable", status_code=204)
def enable_user(user_id: str, staff: Writer, service: Admin) -> None:
    service.set_user_status(user_id, UserStatus.ACTIVE, by=staff.user.id)


@router.post("/users/{user_id}/sign-out")
def sign_out_user(user_id: str, staff: Writer, service: Admin) -> dict[str, int]:
    return {"signed_out": service.sign_out_everywhere(user_id, by=staff.user.id)}


@router.delete("/users/{user_id}", status_code=204)
def delete_user(
    user_id: str, staff: Writer, ids: Annotated[IdentityService, Depends(identity)]
) -> None:
    """Delete a person for good. Superadmin only; people delete themselves in their settings."""
    if staff.user.platform_role is not PlatformRole.SUPERADMIN:
        raise ApiError(403, "forbidden", "Only a superadmin can delete an account.")
    if user_id == staff.user.id:
        raise ApiError(409, "not_yourself", "Delete your own account from your settings.")
    try:
        ids.delete_account(user_id, by=staff.user.id)
    except NotFound:
        raise ApiError(404, "not_found", "No such user.") from None
    except IdentityError as error:
        raise AdminError(error.status, error.code, error.detail) from None


@router.put("/users/{user_id}/platform-role", status_code=204)
def set_platform_role(user_id: str, body: PlatformRoleIn, staff: Writer, service: Admin) -> None:
    """Make someone platform staff, or take it away. The alpha's superadmin only."""
    if staff.user.platform_role is not PlatformRole.SUPERADMIN:
        raise ApiError(403, "forbidden", "Only a superadmin can change platform roles.")
    service.set_platform_role(
        user_id, PlatformRole(body.role) if body.role else None, by=staff.user.id
    )


# ------------------------------------------------------------------ plans and settings


@router.get("/plans", response_model=PlansOut)
def plans(staff: Reader, service: Admin) -> PlansOut:
    settings, version = service.settings()
    counts = service.plan_customers()
    role = staff.user.platform_role
    return PlansOut(
        plans=[_plan(p, counts.get(p.code, 0)) for p in settings.plans.values()],
        default_plan=settings.default_plan,
        credit_value_micro_usd=settings.credit_value_micro_usd,
        can_edit=role is not None and P.ADMIN_PLANS in PLATFORM_PERMISSIONS[role],
        version=version,
    )


@router.put("/plans/default", response_model=PlansOut)
def default_plan(body: DefaultPlanIn, staff: PlanMaker, service: Admin) -> PlansOut:
    service.set_default_plan(body.plan, by=staff.user.id, version=body.version)
    return plans(staff, service)


@router.put("/plans/credit-value", response_model=PlansOut)
def credit_value(body: CreditValueIn, staff: PlanMaker, service: Admin) -> PlansOut:
    """How much vendor and model cost one AI credit stands for, from the next call on."""
    service.set_credit_value(body.credit_value_micro_usd, by=staff.user.id, version=body.version)
    return plans(staff, service)


@router.put("/plans/{code}", response_model=PlansOut)
def save_plan(code: str, body: PlanSaveIn, staff: PlanMaker, service: Admin) -> PlansOut:
    plan = Plan(
        code=code,
        name=body.name.strip(),
        monthly_credits=body.monthly_credits,
        seats=body.seats,
        mailboxes=body.mailboxes,
        active_campaigns=body.active_campaigns,
        max_leads_per_run=body.max_leads_per_run,
        max_prospect_budget_credits=body.max_prospect_budget_credits,
        features=frozenset(body.features),
        access_days=body.access_days,
    )
    service.save_plan(plan, by=staff.user.id, version=body.version)
    return plans(staff, service)


@router.get("/settings", response_model=PlatformSettingsOut)
def platform_settings(_: Reader, service: Admin) -> PlatformSettingsOut:
    return _settings(*service.settings())


@router.patch("/settings", response_model=PlatformSettingsOut)
def update_settings(body: PlatformSettingsIn, staff: Writer, service: Admin) -> PlatformSettingsOut:
    changes = body.model_dump(exclude={"version"}, exclude_none=True)
    return _settings(
        *service.update_settings(by=staff.user.id, version=body.version, changes=changes)
    )


# ------------------------------------------------------------------ audit


@router.get("/audit", response_model=list[AuditOut])
def audit(
    _: Reader,
    service: Admin,
    workspace_id: str | None = None,
    actor: str | None = None,
    action: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    limit: Annotated[int, Query(ge=1, le=1000)] = 200,
) -> list[AuditOut]:
    rows = service.audit(
        workspace_id=workspace_id, actor_user_id=actor, action=action,
        since=since, until=until, limit=limit,
    )  # fmt: skip
    return [_audit(r) for r in rows]


@router.get("/audit/page", response_model=AuditPageOut)
def audit_page(
    _: Reader,
    service: Admin,
    q: str | None = None,
    category: str | None = None,
    workspace_id: str | None = None,
    actor: str | None = None,
    since: datetime | None = None,
    until: str | None = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> AuditPageOut:
    """The staff audit page: a page of entries, the total, and a count per chip. A date-only
    ``until`` is inclusive."""
    found = service.audit_page(
        q=q, category=category, workspace_id=workspace_id, actor_user_id=actor,
        since=since, until=until, offset=offset, limit=limit,
    )  # fmt: skip
    return AuditPageOut(
        items=[_audit(r) for r in found["items"]], total=found["total"],
        offset=offset, limit=limit, counts=found["counts"],
    )  # fmt: skip


@router.get("/audit/facets", response_model=AuditFacetsOut)
def audit_facets(_: Reader, service: Admin) -> AuditFacetsOut:
    found = service.audit_facets()
    return AuditFacetsOut(
        actors=found["actors"], customers=found["customers"],
        categories=[[k, label] for k, label in audit_catalogue.CATEGORIES],
    )  # fmt: skip


@router.get("/audit.csv")
def audit_csv(
    _: Reader,
    service: Admin,
    q: str | None = None,
    category: str | None = None,
    workspace_id: str | None = None,
    actor: str | None = None,
    since: datetime | None = None,
    until: str | None = None,
) -> Response:
    text = service.audit_csv(
        q=q, category=category, workspace_id=workspace_id, actor_user_id=actor,
        since=since, until=until,
    )  # fmt: skip
    return Response(
        text,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="audit.csv"'},
    )


# ------------------------------------------------------------------ user activity


def _activity_filters(
    workspace_id: str | None = None,
    user_id: str | None = None,
    kind: WorkspaceKind | None = None,
    category: ActivityCategory | None = None,
    event: str | None = Query(default=None, max_length=80),
    channel: ActivityChannel | None = None,
    q: str | None = Query(default=None, max_length=200),
    since: datetime | None = None,
    until: datetime | None = None,
    include_staff: bool = False,
) -> dict[str, Any]:
    return {
        "workspace_id": workspace_id, "user_id": user_id, "kind": kind, "category": category,
        "event": event, "channel": channel, "q": q, "since": since, "until": until,
        "exclude_staff": not include_staff,
    }  # fmt: skip


ActivityFilters = Annotated[dict[str, Any], Depends(_activity_filters)]


def _csv(text: str, name: str) -> Response:
    return Response(
        text,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@router.get("/activity", response_model=list[ActivityOut])
def activity(
    _: Reader,
    service: Admin,
    filters: ActivityFilters,
    limit: Annotated[int, Query(ge=1, le=1000)] = 200,
) -> list[ActivityOut]:
    """What people did across every workspace, newest first (staff are left out unless asked)."""
    return [ActivityOut.model_validate(r) for r in service.activity(limit=limit, **filters)]


@router.get("/activity/page", response_model=ActivityPageOut)
def activity_page(
    _: Reader,
    service: Admin,
    filters: ActivityFilters,
    group: str | None = Query(default=None, max_length=40),
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> ActivityPageOut:
    """A page of the activity log, the total, and a count per group chip (the counts leave out
    the group filter itself). Search runs in the database."""
    found = service.activity_page(group=group, offset=offset, limit=limit, **filters)
    return ActivityPageOut.model_validate(found)


@router.get("/activity/facets", response_model=ActivityFacetsOut)
def activity_facets(_: Reader, service: Admin) -> ActivityFacetsOut:
    return ActivityFacetsOut.model_validate(service.activity_facets())


@router.get("/activity/insights", response_model=ActivityInsightsOut)
def activity_insights(
    _: Reader,
    service: Admin,
    days: int = 30,
    kind: WorkspaceKind | None = None,
    tz: Annotated[str, Query(max_length=64)] = "UTC",
) -> ActivityInsightsOut:
    """The Activity page's figures: KPIs against the previous window, trend, heatmap, adoption,
    retention, time to first value, channels, engaged people and quiet customers. Staff are
    left out; days and hours are in ``tz`` (an IANA zone name)."""
    if days not in (7, 30, 90):
        raise ApiError(422, "invalid_days", "Choose 7, 30 or 90 days.")
    try:
        ZoneInfo(tz)
    except (ZoneInfoNotFoundError, ValueError, OSError):
        raise ApiError(422, "unknown_time_zone", "Unknown time zone") from None
    return ActivityInsightsOut.model_validate(
        service.activity_insights(days=days, kind=kind, tz=tz)
    )


@router.get("/activity.csv")
def activity_csv(
    _: Reader, service: Admin, filters: ActivityFilters, marketing_only: bool = False
) -> Response:
    return _csv(service.activity_csv(marketing_only=marketing_only, **filters), "activity.csv")


@router.get("/activity/audience.csv")
def audience_csv(
    _: Reader,
    service: Admin,
    kind: WorkspaceKind | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    marketing_only: bool = True,
) -> Response:
    """One row per person for a marketing list: by default only those who opted in."""
    text = service.marketing_audience_csv(
        kind=kind, since=since, until=until, marketing_only=marketing_only
    )
    return _csv(text, "audience.csv")


# ------------------------------------------------------------------ vendors and keys


def _vendors(service: VendorService) -> VendorsOut:
    catalog, keys = service.models()
    return VendorsOut(
        models=[
            LlmModelOut(
                **{k: v for k, v in asdict(m).items() if not k.endswith("_micro_usd")},
                input_usd=m.input_micro_usd / 1_000_000,
                output_usd=m.output_micro_usd / 1_000_000,
                key=keys.get(m.code, ""),
            )
            for m in catalog.models.values()
        ],
        default_model=catalog.default_model,
        writer_model=catalog.writer_model,
        extract_model=catalog.extract_model,
        draft_model=catalog.draft_model,
        screening_model=catalog.screening_model,
        planning_model=catalog.planning_model,
        brief_model=catalog.brief_model,
        providers=[
            LlmProviderOut(
                code=code,
                needs_key=PRESETS[code].needs_key,
                needs_base_url=not PRESETS[code].base_url,
                default_base_url=PRESETS[code].base_url,
            )
            for code in LLM_PROVIDERS
        ],
        vendors=[VendorOut.model_validate(v) for v in service.statuses()],
        free_services=[
            FreeServiceOut(name=name, calls_24h=calls, errors_24h=errors)
            for name, calls, errors in service.free_services()
        ],
        llm=service.llm_settings(),
        llm_charges=[
            LlmChargeOut(model=model, per_million_input=rate[0], per_million_output=rate[1])
            for model, rate in sorted(service.llm_charges().items())
        ],
    )


@router.get("/vendors", response_model=VendorsOut)
def vendors(_: Reader, service: Vendors) -> VendorsOut:
    return _vendors(service)


# Which of a vendor's keys (1 or more); calls use one at a time, the next when it fails.
Slot = Annotated[int, Query(ge=1)]


@router.put("/vendors/{vendor}/key", response_model=VendorsOut)
def replace_vendor_key(
    vendor: str, body: VendorKeyIn, staff: KeyHolder, service: Vendors, slot: Slot = 1
) -> VendorsOut:
    service.replace_key(vendor, body.key, by=staff.user.id, slot=slot)
    return _vendors(service)


@router.post("/vendors/{vendor}/keys", response_model=KeysAddedOut)
def add_vendor_keys(
    vendor: str, body: VendorKeysIn, staff: KeyHolder, service: Vendors
) -> KeysAddedOut:
    """Add any number of keys, each in a new slot."""
    added = service.add_keys(vendor, body.keys, by=staff.user.id)
    return KeysAddedOut(
        **_vendors(service).model_dump(), added=added.added, already_there=added.already_there
    )


@router.delete("/vendors/{vendor}/key", response_model=VendorsOut)
def remove_vendor_key(vendor: str, staff: KeyHolder, service: Vendors, slot: Slot) -> VendorsOut:
    service.remove_key(vendor, slot, by=staff.user.id)
    return _vendors(service)


@router.post("/vendors/{vendor}/reveal", response_model=RevealedKeyOut)
def reveal_vendor_key(
    vendor: str, staff: KeyHolder, service: Vendors, slot: Slot = 1
) -> RevealedKeyOut:
    return RevealedKeyOut(key=service.reveal(vendor, by=staff.user.id, slot=slot))


@router.put("/vendors/{vendor}/paused", response_model=VendorsOut)
def pause_vendor(
    vendor: str, body: VendorPauseIn, staff: KeyHolder, service: Vendors
) -> VendorsOut:
    service.pause(vendor, body.paused, by=staff.user.id)
    return _vendors(service)


@router.patch("/vendors/llm", response_model=VendorsOut)
def update_llm(body: LlmSettingsIn, staff: KeyHolder, service: Vendors) -> VendorsOut:
    changes = body.model_dump(exclude_none=True, exclude={"charges"})
    if changes:
        service.update_llm(changes, by=staff.user.id)
    if body.charges is not None:
        service.set_llm_charges(
            {c.model: (c.per_million_input, c.per_million_output) for c in body.charges},
            by=staff.user.id,
        )
    return _vendors(service)


@router.put("/models/default", response_model=VendorsOut)
def choose_models(body: ChooseModelsIn, staff: KeyHolder, service: Vendors) -> VendorsOut:
    """The model every call uses, the one that writes emails and the one that reads sites."""
    service.choose_models(
        body.default_model,
        body.writer_model,
        body.extract_model,
        body.draft_model,
        screening=body.screening_model,
        planning=body.planning_model,
        brief=body.brief_model,
        by=staff.user.id,
    )
    return _vendors(service)


@router.put("/models/{code}", response_model=VendorsOut)
def save_model(code: str, body: LlmModelIn, staff: KeyHolder, service: Vendors) -> VendorsOut:
    """Add a model, or change one; the key is kept unless a new one (or "") is sent. A copy
    names the model whose stored key it uses (`key_from`)."""
    fields = body.model_dump(exclude={"api_key", "key_from", "input_usd", "output_usd"})
    model = LlmModel(
        code=code.strip(),
        **{**fields, "base_url": body.base_url.strip()},
        input_micro_usd=round(body.input_usd * 1_000_000),
        output_micro_usd=round(body.output_usd * 1_000_000),
    )
    service.save_model(model, api_key=body.api_key, key_from=body.key_from, by=staff.user.id)
    return _vendors(service)


@router.delete("/models/{code}", response_model=VendorsOut)
def remove_model(code: str, staff: KeyHolder, service: Vendors) -> VendorsOut:
    service.remove_model(code, by=staff.user.id)
    return _vendors(service)


@router.post("/models/{code}/test", response_model=KeyCheckOut)
def test_model(code: str, staff: KeyHolder, service: Vendors) -> KeyCheckOut:
    """One tiny real call to the model, with its own settings and key."""
    result = service.test_model(code, by=staff.user.id)
    return KeyCheckOut(ok=result.ok, message=result.message)


@router.put("/vendors/{vendor}/cap", response_model=VendorsOut)
def set_vendor_cap(
    vendor: str, body: VendorCapIn, staff: KeyHolder, service: Vendors
) -> VendorsOut:
    service.set_cap(vendor, body.cap_credits, by=staff.user.id)
    return _vendors(service)


# ------------------------------------------------------------------ the lead directory


def directory_service(request: Request) -> DirectoryService:
    service: DirectoryService = request.app.state.directory
    return service


Directory = Annotated[DirectoryService, Depends(directory_service)]


def _directory(service: DirectoryService) -> DirectoryOverviewOut:
    found = service.overview()
    return DirectoryOverviewOut(
        figures=DirectoryFiguresOut(**found.figures.__dict__),
        flags=[DirectoryFlagOut(**f.__dict__) for f in found.flags],
    )


@router.get("/directory", response_model=DirectoryOverviewOut)
def directory(_: Reader, service: Directory) -> DirectoryOverviewOut:
    return _directory(service)


@router.post("/directory/flags/{flag_id}/resolve", response_model=DirectoryOverviewOut)
def resolve_directory_flag(
    flag_id: str, body: DirectoryResolveIn, staff: Writer, service: Directory
) -> DirectoryOverviewOut:
    service.resolve(flag_id, accept=body.accept, note=body.note, by=staff.user.id)
    return _directory(service)


def _sync(status: SyncStatus) -> DirectorySyncOut:
    last = status.last
    return DirectorySyncOut(
        pending=[DirectorySyncRequestOut(workspace_id=r.workspace_id, full=r.full, at=r.at)
                 for r in status.pending],
        last=DirectorySyncResultOut(
            workspace_id=last.workspace_id, full=last.full, finished_at=last.finished_at,
            workspaces=last.workspaces, failed=len(last.failed), **last.counts,
        ) if last else None,
    )  # fmt: skip


@router.get("/directory/sync", response_model=DirectorySyncOut)
def directory_sync(_: Reader, service: Directory) -> DirectorySyncOut:
    """The sync staff asked for and the last one that ran (ADR 0056)."""
    return _sync(service.sync_status())


@router.post("/directory/sync", response_model=DirectorySyncOut, status_code=202)
def request_directory_sync(
    body: DirectorySyncIn, staff: Writer, service: Directory
) -> DirectorySyncOut:
    """Share everything one customer, or every customer, already holds with the directory. The
    worker runs it on its next directory pass."""
    return _sync(service.request_sync(body.workspace_id, full=body.full, by=staff.user.id))


@router.get("/directory/history", response_model=list[DirectoryHistoryOut])
def directory_history(
    key: Annotated[str, Query(min_length=3)], _: Reader, service: Directory
) -> list[DirectoryHistoryOut]:
    return [DirectoryHistoryOut(**row) for row in service.history(key)]


# ---- a customer's people and mailboxes


@router.patch("/customers/{workspace_id}/members/{user_id}", status_code=204)
def set_member_role(
    workspace_id: str,
    user_id: str,
    body: AdminRoleIn,
    staff: Writer,
    ids: Annotated[IdentityService, Depends(identity)],
) -> None:
    try:
        ids.set_role(workspace_id, user_id, MembershipRole(body.role), by=staff.user.id)
    except IdentityError as error:
        raise AdminError(error.status, error.code, error.detail) from None


@router.delete("/customers/{workspace_id}/members/{user_id}", status_code=204)
def remove_member(
    workspace_id: str,
    user_id: str,
    staff: Writer,
    ids: Annotated[IdentityService, Depends(identity)],
) -> None:
    try:
        ids.remove(workspace_id, user_id, by=staff.user.id)
    except IdentityError as error:
        raise AdminError(error.status, error.code, error.detail) from None


@router.get("/customers/{workspace_id}/access-states", response_model=list[AccessStateOut])
def access_states(
    workspace_id: str, _: Reader, ids: Annotated[IdentityService, Depends(identity)]
) -> list[AccessStateOut]:
    return [AccessStateOut(**row) for row in ids.access_states(workspace_id)]


@router.post("/customers/{workspace_id}/invitations/{invitation_id}/resend", status_code=204)
def staff_resend_invitation(
    workspace_id: str,
    invitation_id: str,
    staff: Writer,
    ids: Annotated[IdentityService, Depends(identity)],
) -> None:
    """Send a customer admin's unaccepted invitation again with a fresh link."""
    try:
        ids.staff_resend_invitation(workspace_id, invitation_id, by=staff.user.id)
    except NotFound:
        raise ApiError(404, "not_found", "That invitation is no longer waiting.") from None
    except IdentityError as error:
        raise AdminError(error.status, error.code, error.detail) from None


@router.post("/customers/{workspace_id}/members/{user_id}/password-reset", status_code=204)
def staff_send_reset(
    workspace_id: str,
    user_id: str,
    staff: Writer,
    ids: Annotated[IdentityService, Depends(identity)],
) -> None:
    """Email a member a password reset link. Never to platform staff."""
    try:
        ids.staff_send_reset(workspace_id, user_id, by=staff.user.id)
    except NotFound:
        raise ApiError(404, "not_found", "That person is not in this workspace.") from None
    except IdentityError as error:
        raise AdminError(error.status, error.code, error.detail) from None


@router.post("/customers/{workspace_id}/mailboxes/{mailbox_id}/reconnect", status_code=204)
def force_reconnect(workspace_id: str, mailbox_id: str, staff: Writer, service: Admin) -> None:
    service.force_reconnect(workspace_id, mailbox_id, by=staff.user.id)


@router.get("/directory/entries", response_model=DirectoryEntriesOut)
def directory_entries(
    _: Reader, service: Directory, q: str = "", page: int = Query(0, ge=0)
) -> DirectoryEntriesOut:
    found, total = service.entries(q, page)
    return DirectoryEntriesOut(
        entries=[DirectoryEntryOut(**e.__dict__) for e in found], total=total
    )


@router.post("/directory/entries", response_model=DirectoryEntryOut, status_code=201)
def add_directory_entry(
    body: DirectoryEntryIn, staff: Writer, service: Directory
) -> DirectoryEntryOut:
    made = service.add_entry(by=staff.user.id, **body.model_dump())
    return DirectoryEntryOut(**made.__dict__)


@router.patch("/directory/entries/{entry_id}", response_model=DirectoryEntryOut)
def change_directory_entry(
    entry_id: str, body: DirectoryEntryPatch, staff: Writer, service: Directory
) -> DirectoryEntryOut:
    made = service.update_entry(entry_id, body.model_dump(exclude_unset=True), by=staff.user.id)
    return DirectoryEntryOut(**made.__dict__)


@router.delete("/directory/entries/{entry_id}", status_code=204)
def remove_directory_entry(
    entry_id: str, staff: Writer, service: Directory, block: bool = False
) -> None:
    service.delete_entry(entry_id, block=block, by=staff.user.id)


@router.get("/directory/companies", response_model=DirectoryCompaniesOut)
def directory_companies(
    _: Reader, service: Directory, q: str = "", page: int = Query(0, ge=0)
) -> DirectoryCompaniesOut:
    found, total = service.companies(q, page)
    return DirectoryCompaniesOut(
        companies=[DirectoryCompanyOut(**c.__dict__) for c in found], total=total
    )


@router.put("/directory/companies/{domain}", response_model=DirectoryCompanyOut)
def save_directory_company(
    domain: str, body: DirectoryCompanyIn, staff: Writer, service: Directory
) -> DirectoryCompanyOut:
    made = service.save_company(domain, by=staff.user.id, **body.model_dump())
    return DirectoryCompanyOut(**made.__dict__)


@router.delete("/directory/companies/{domain}", status_code=204)
def remove_directory_company(domain: str, staff: Writer, service: Directory) -> None:
    service.delete_company(domain, by=staff.user.id)


@router.post("/vendors/{vendor}/test", response_model=KeyCheckOut)
def test_vendor_key(vendor: str, staff: KeyHolder, service: Vendors, slot: Slot = 1) -> KeyCheckOut:
    """One small real call with the slot's stored key, to show whether it works."""
    result = service.test_key(vendor, by=staff.user.id, slot=slot)
    return KeyCheckOut(ok=result.ok, message=result.message)


# ---- invitations to Outbound itself (no workspace): the person makes or asks to join one


@router.get("/invitations", response_model=list[PlatformInvitationOut])
def platform_invitations(
    _: Reader, ids: Annotated[IdentityService, Depends(identity)]
) -> list[PlatformInvitationOut]:
    return [
        PlatformInvitationOut(id=i.id, email=i.email, expires_at=i.expires_at)
        for i in ids.platform_invitations()
    ]


@router.post("/invitations", response_model=list[PlatformInvitationOut], status_code=201)
def invite_to_platform(
    body: PlatformInviteIn, staff: Writer, ids: Annotated[IdentityService, Depends(identity)]
) -> list[PlatformInvitationOut]:
    try:
        ids.invite_to_platform(body.email, by=staff.user.id)
    except IdentityError as error:
        raise AdminError(error.status, error.code, error.detail) from None
    return platform_invitations(staff, ids)


@router.delete("/invitations/{invitation_id}", response_model=list[PlatformInvitationOut])
def revoke_platform_invitation(
    invitation_id: str, staff: Writer, ids: Annotated[IdentityService, Depends(identity)]
) -> list[PlatformInvitationOut]:
    ids.revoke_platform_invite(invitation_id, by=staff.user.id)
    return platform_invitations(staff, ids)


# ---- requests for an invitation, made on the public page


@router.get("/invite-requests", response_model=list[InviteRequestOut])
def invite_requests(
    _: Reader,
    ids: Annotated[IdentityService, Depends(identity)],
    status: str | None = "open",
) -> list[InviteRequestOut]:
    try:
        wanted = InviteRequestStatus(status) if status else None
    except ValueError:
        raise AdminError(422, "invalid_status", "Status is open, approved or dismissed.") from None
    return [
        InviteRequestOut(
            id=r.id, email=r.email, name=r.name, kind=r.kind.value, website=r.website,
            note=r.note, status=r.status.value, dismiss_reason=r.dismiss_reason,
            created_at=r.created_at, decided_at=r.decided_at,
            already_user=user, already_invited=invited,
        )
        for r, user, invited in ids.invite_requests(wanted)
    ]  # fmt: skip


@router.post("/invite-requests/{request_id}/approve", status_code=204)
def approve_invite_request(
    request_id: str, staff: Writer, ids: Annotated[IdentityService, Depends(identity)]
) -> None:
    """Only sends the normal platform invitation; it makes no workspace."""
    try:
        ids.approve_invite_request(request_id, by=staff.user.id)
    except IdentityError as error:
        raise AdminError(error.status, error.code, error.detail) from None


@router.post("/invite-requests/{request_id}/dismiss", status_code=204)
def dismiss_invite_request(
    request_id: str,
    body: InviteRequestDismissIn,
    staff: Writer,
    ids: Annotated[IdentityService, Depends(identity)],
) -> None:
    """Closes the request. Nothing is sent."""
    reason = (body.reason or "").strip() or None
    try:
        ids.dismiss_invite_request(request_id, by=staff.user.id, reason=reason)
    except IdentityError as error:
        raise AdminError(error.status, error.code, error.detail) from None


@router.get(
    "/workspaces/{workspace_id}/report/job-search.pdf",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}},
)
def job_search_report(workspace_id: str, staff: Reader, request: Request) -> Response:
    """The same PDF a job seeker downloads, for staff: read-only, and written to the audit log
    (who and which workspace; nothing of the content)."""
    container: Container = request.app.state.container
    response = report_response(container, workspace_id, read_only=True)
    with container.identity() as ids:
        ids.audit.record(
            "job_search_report_downloaded_by_staff",
            actor_user_id=staff.user.id,
            workspace_id=workspace_id,
            target_type="workspace",
            target_id=workspace_id,
        )
        ids.commit()
    role = staff.user.platform_role
    ActivityRecorder(container.identity).record(
        act.JOB_SEARCH_REPORT_DOWNLOADED,
        ActivityCategory.ADMIN,
        user_id=staff.user.id,
        workspace_id=workspace_id,
        actor_role=role.value if role else None,
        properties={"by_staff": True},
    )
    return response
