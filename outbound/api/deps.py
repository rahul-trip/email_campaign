"""What a request works with: who is asking, in which workspace, and the services for it.

- ``current_user``: the signed-in person behind the session cookie, or 401.
- ``tenant``: the workspace the request acts in (the ``X-Workspace-Id`` header; the person's
  only workspace when they have one and send none). A member gets their role there; a
  superadmin who is not a member gets a read-only view (Phase 6b, alpha only). Anyone else
  gets 403, so a forged header reaches nothing.
- ``require(permission)``: a route's one permission check. Every tenant route declares one.
- ``services``: that workspace's services, acting as the signed-in person. Vendor clients are
  built once per process; each request wraps them in its own workspace's meters.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Annotated, Any, Protocol

from fastapi import Depends, Request

from outbound.api.auth import session_token
from outbound.api.errors import ApiError
from outbound.api.last_used import note_use, stale
from outbound.bootstrap import Container
from outbound.db.types import utcnow
from outbound.domain.actors import OPERATOR
from outbound.domain.entitlements import AccessLevel
from outbound.domain.enums import (
    ActivityCategory,
    ActivityChannel,
    PlatformRole,
    WorkspaceKind,
    WorkspaceStatus,
)
from outbound.domain.permissions import READ, Permission, Principal, can
from outbound.logging import bind, get_logger
from outbound.metering.quota import access_in
from outbound.providers.ports import CodeHost, GroupRegistry, JobBoard, LlmClient, SearchProvider
from outbound.providers.registry import build_oauth_apps
from outbound.services.activity import ActivityRecorder
from outbound.services.autodiscovery import AutoDiscovery
from outbound.services.candidate import CandidateProfile
from outbound.services.candidates import CandidateService
from outbound.services.directory import LeadDirectory
from outbound.services.engine import EngineService
from outbound.services.identity import CurrentUser, IdentityService
from outbound.services.intake import IntakeService
from outbound.services.leads import LeadService
from outbound.services.linkedin import LinkedInService
from outbound.services.mailboxes import MailboxService
from outbound.services.open_roles import OpenRoles
from outbound.services.people import PeopleSearch
from outbound.services.privacy import PrivacyService
from outbound.services.quota import QuotaService
from outbound.services.reports import ReportService
from outbound.services.resume import ResumeService
from outbound.services.review import ReviewService
from outbound.services.roles import RolesList
from outbound.services.runs import RunService
from outbound.services.settings import SettingsService
from outbound.services.setup import SetupService
from outbound.services.setup_draft import SetupDrafts
from outbound.services.signals import Signals
from outbound.services.usage import UsageService
from outbound.services.webhook import WebhookService
from outbound.stages.mailboxes import Mailboxes

log = get_logger(__name__)
WORKSPACE_HEADER = "x-workspace-id"


@dataclass(frozen=True)
class Services:
    container: Container
    workspace_id: str
    intake: IntakeService
    review: ReviewService
    leads: LeadService
    linkedin: LinkedInService
    people: PeopleSearch
    runs: RunService
    candidates: CandidateService
    settings: SettingsService
    reports: ReportService
    webhook: WebhookService
    privacy: PrivacyService
    mailboxes: MailboxService
    setup: SetupService
    drafts: SetupDrafts
    seeker: CandidateProfile
    quota: QuotaService
    resume: ResumeService
    usage: UsageService
    directory: LeadDirectory
    discovery: AutoDiscovery
    engine: EngineService
    open_roles: OpenRoles
    roles: RolesList
    signals: Signals
    activity: ActivityRecorder
    # Who acts, for the activity log; set per request by ``services`` and by the MCP server.
    user_id: str | None = None
    actor_role: str | None = None
    workspace_kind: WorkspaceKind | None = None
    channel: ActivityChannel = ActivityChannel.WEB
    # Platform staff looking into a workspace may see the vendors behind it (``api/disclosure.py``).
    # False unless ``services`` sets it from the principal, so MCP and direct calls fail closed.
    staff: bool = False


def record_activity(
    svc: Services, event: str, category: ActivityCategory, **properties: Any
) -> None:
    """Note what the person did in this workspace (best-effort; never raises). Pass no
    personal data in ``properties``: no emails, names, message text or secrets."""
    svc.activity.record(
        event, category, channel=svc.channel, user_id=svc.user_id,
        workspace_id=svc.workspace_id, workspace_kind=svc.workspace_kind,
        actor_role=svc.actor_role, properties=properties,
    )  # fmt: skip


def record_audit(
    svc: Services,
    action: str,
    *,
    target_type: str | None = None,
    target_id: str | None = None,
    **data: Any,
) -> None:
    """Write one audit row for a workspace action that has already committed (best-effort;
    never raises). Pass ids, counts and field names only: no emails, names, domains or text."""
    try:
        with svc.container.identity() as ids:
            ids.audit.record(
                action,
                actor_user_id=svc.user_id,
                workspace_id=svc.workspace_id,
                target_type=target_type,
                target_id=target_id,
                data={**data, "channel": str(svc.channel)},
            )
            ids.commit()
    except Exception:
        log.exception("audit_record_failed", action=action)


def build_services(
    container: Container,
    workspace_id: str,
    *,
    search: SearchProvider | None = None,
    mailboxes: Mailboxes | None = None,
    writer: LlmClient | None = None,
    drafter: LlmClient | None = None,
    briefer: LlmClient | None = None,
    code_host: CodeHost | None = None,
    job_board: JobBoard | None = None,
    groups: GroupRegistry | None = None,
    settings_service: SettingsService | None = None,
    actor: str = OPERATOR,
    read_only: bool = False,
) -> Services:
    uow = container.uow.reading_only() if read_only else container.uow
    intake = IntakeService(uow, workspace_id, search, actor=actor)
    quota = QuotaService(uow, workspace_id)
    resume = ResumeService(uow, workspace_id, intake)
    leads = LeadService(uow, workspace_id, actor=actor, search=search, llm=writer)
    linkedin = LinkedInService(uow, workspace_id, llm=writer, actor=actor)
    return Services(
        container=container,
        workspace_id=workspace_id,
        intake=intake,
        review=ReviewService(
            uow,
            workspace_id,
            writer,
            actor=actor,
            public_base_url=container.settings.app_base_url,
        ),
        leads=leads,
        linkedin=linkedin,
        people=PeopleSearch(leads, linkedin),
        runs=RunService(uow, workspace_id),
        candidates=CandidateService(uow, workspace_id, intake, actor=actor),
        settings=settings_service
        or SettingsService(uow, workspace_id, actor=actor, llm=briefer or writer),
        reports=ReportService(uow, workspace_id),
        webhook=WebhookService(uow, workspace_id, intake),
        privacy=PrivacyService(uow, workspace_id, mailboxes, actor=actor),
        setup=SetupService(uow, workspace_id),
        drafts=SetupDrafts(
            uow, workspace_id, search=search, llm=drafter or writer, groups=groups, actor=actor
        ),
        seeker=CandidateProfile(uow, workspace_id, search=search, code_host=code_host, actor=actor),
        quota=quota,
        resume=resume,
        usage=UsageService(uow, container.identity, workspace_id, quota, resume),
        directory=LeadDirectory(uow, workspace_id),
        discovery=AutoDiscovery(uow, workspace_id, RunService(uow, workspace_id)),
        engine=EngineService(uow, workspace_id),
        open_roles=OpenRoles(uow, workspace_id, job_board),
        roles=RolesList(uow, workspace_id),
        signals=Signals(uow, workspace_id),
        activity=ActivityRecorder(container.identity),
        user_id=actor.removeprefix("user:") if actor.startswith("user:") else None,
        mailboxes=MailboxService(
            uow, container.identity, workspace_id,
            apps=build_oauth_apps(container.settings), base_url=container.settings.app_base_url,
        ),
    )  # fmt: skip


class ServicesSource(Protocol):
    def for_tenant(
        self, workspace_id: str, *, actor: str = OPERATOR, read_only: bool = False
    ) -> Services: ...


LiveVendors = Callable[
    [],
    tuple[
        SearchProvider | None,
        LlmClient | None,
        LlmClient | None,
        LlmClient | None,
        dict[str, tuple[int, int]],  # what each model costs us (ADR 0065)
    ],
]


@dataclass(frozen=True)
class ServicesFactory:
    """Builds a request's services: shared vendor clients, this workspace's meters.

    ``live`` gives the clients built from the keys an admin manages in the console (the ones the
    worker uses), rebuilt when they change; without it, the fixed ``search`` and ``writer``.

    ``groups`` is the legal-group register, set for a real run only, so a test never calls it."""

    container: Container
    search: SearchProvider | None = None  # raw; metered per workspace
    writer: LlmClient | None = None  # raw; metered per workspace
    live: LiveVendors | None = None
    groups: GroupRegistry | None = None  # raw; metered per workspace

    def for_tenant(
        self, workspace_id: str, *, actor: str = OPERATOR, read_only: bool = False
    ) -> Services:
        from outbound.pipeline import (
            build_meter,
            mailboxes_for,
            meter_code_host,
            meter_groups,
            meter_job_board,
            meter_search,
            meter_writer,
        )

        container = self.container
        search, writer, drafter, briefer, prices = (
            self.live() if self.live else (self.search, self.writer, None, None, {})
        )
        # One meter for all four vendors, and no read to prove the workspace exists: the
        # request's sign-in (``tenant``) has just proved it. Each meter used to read the
        # workspace row in a transaction of its own.
        meter = build_meter(container, workspace_id, check=False)
        return build_services(
            container,
            workspace_id,
            search=meter_search(container, workspace_id, search, meter=meter) if search else None,
            mailboxes=mailboxes_for(container, workspace_id),
            writer=meter_writer(container, workspace_id, writer, meter=meter, prices=prices)
            if writer
            else None,
            drafter=meter_writer(container, workspace_id, drafter, meter=meter, prices=prices)
            if drafter
            else None,
            briefer=meter_writer(container, workspace_id, briefer, meter=meter, prices=prices)
            if briefer
            else None,
            code_host=meter_code_host(container, workspace_id, meter=meter),
            job_board=meter_job_board(container, workspace_id, meter=meter),
            groups=meter_groups(container, workspace_id, self.groups, meter=meter)
            if self.groups
            else None,
            actor=actor,
            read_only=read_only,
        )


@dataclass(frozen=True)
class FixedServices:
    """Services built in advance for one workspace (tests and scripts)."""

    services: Services

    def for_tenant(
        self, workspace_id: str, *, actor: str = OPERATOR, read_only: bool = False
    ) -> Services:
        if workspace_id != self.services.workspace_id:
            raise ApiError(404, "not_found", "No such workspace.")
        return self.services


# ------------------------------------------------------------------ who and where


def identity(request: Request) -> IdentityService:
    service: IdentityService = request.app.state.identity
    return service


def _signed_in(
    request: Request,
    ids: IdentityService,
    *,
    workspace_id: str | None = None,
    for_tenant: bool = False,
) -> CurrentUser:
    """Sign the person in once per request, whichever dependency asks first.

    A route can need both ``current_user`` and a tenant (the mailbox OAuth route does); the
    second one reuses the first one's answer instead of opening another transaction.
    """
    known: CurrentUser | None = getattr(request.state, "signed_in", None)
    if known is not None:
        return known
    user = ids.authenticate(
        session_token(request), workspace_id=workspace_id, default_to_only=for_tenant
    )
    if user is None:
        raise ApiError(401, "unauthenticated", "Sign in to continue.")
    bind(user_id=user.user.id)
    request.state.signed_in = user
    return user


def current_user(
    request: Request, ids: Annotated[IdentityService, Depends(identity)]
) -> CurrentUser:
    return _signed_in(request, ids)


def workspace_user(
    request: Request, ids: Annotated[IdentityService, Depends(identity)]
) -> CurrentUser:
    """The signed-in person, with the status of the workspace the request names read in the same
    transaction (see ``IdentityService.authenticate``)."""
    named = request.headers.get(WORKSPACE_HEADER, "").strip()
    return _signed_in(request, ids, workspace_id=named or None, for_tenant=True)


@dataclass(frozen=True)
class Tenant:
    workspace_id: str
    principal: Principal
    user: CurrentUser

    @property
    def actor(self) -> str:
        return f"user:{self.user.user.id}"


def tenant(request: Request, user: Annotated[CurrentUser, Depends(workspace_user)]) -> Tenant:
    workspace_id = request.headers.get(WORKSPACE_HEADER, "").strip()
    if not workspace_id:
        if len(user.memberships) != 1:
            raise ApiError(400, "workspace_required", "Say which workspace (X-Workspace-Id).")
        workspace_id = user.memberships[0].workspace_id
    role = user.role_in(workspace_id)
    superadmin_view = (
        role is None
        and user.user.platform_role is PlatformRole.SUPERADMIN
        and request.app.state.superadmin_enabled
    )
    if role is None and not superadmin_view:
        log.warning("workspace_refused", workspace_id=workspace_id[:64])
        raise ApiError(403, "not_a_member", "You are not a member of that workspace.")
    read = user.workspace
    if read is not None and read.workspace_id == workspace_id:
        status = read.status  # read while signing in: no second transaction
    else:
        status = _workspace_status(request, workspace_id)
    if status is None:
        raise ApiError(404, "not_found", "No such workspace.")
    closed = (WorkspaceStatus.SUSPENDED, WorkspaceStatus.PENDING_DELETION, WorkspaceStatus.DELETED)
    if status in closed and not superadmin_view:
        raise ApiError(403, "workspace_closed", "This workspace is closed. Contact support.")
    principal = Principal(
        user_id=user.user.id,
        role=role,
        platform_role=user.user.platform_role,
        superadmin_view=superadmin_view,
    )
    bind(workspace_id=workspace_id)
    if superadmin_view:
        _audit_view(request, user, workspace_id)
    elif not (read is not None and read.workspace_id == workspace_id and not stale(read)):
        # a member's use (staff looking in is not use); no write when it was stamped lately
        note_use(request.app.state.container, workspace_id)
    return Tenant(workspace_id, principal, user)


def _workspace_status(request: Request, workspace_id: str) -> WorkspaceStatus | None:
    container: Container = request.app.state.container
    with container.uow(workspace_id) as uow:
        found = uow.workspace()
    return found.status if found else None


def _audit_view(request: Request, user: CurrentUser, workspace_id: str) -> None:
    """One audit row per session and workspace a superadmin looks into."""
    seen: set[tuple[str, str]] = request.app.state.superadmin_views
    key = (user.session_id, workspace_id)
    if key in seen:
        return
    container: Container = request.app.state.container
    with container.identity() as ids:
        ids.audit.record(
            "superadmin_viewed_workspace", actor_user_id=user.user.id, workspace_id=workspace_id
        )
        ids.commit()
    seen.add(key)
    log.warning("superadmin_view", workspace_id=workspace_id)


Check = Callable[..., object]


def require(permission: Permission, *, even_when_access_ended: bool = False) -> Check:
    """A route's permission. As a dependency it returns the request's tenant, checked.

    A workspace past its access date is read-only, so a writing route is refused with
    ``access_ended``. ``even_when_access_ended`` is for the one thing a person must always be
    able to do: take their own public page down."""

    def check(request: Request, context: Annotated[Tenant, Depends(tenant)]) -> Tenant:
        if not can(context.principal, permission):
            refusal = (
                "A superadmin view is read-only."
                if context.principal.superadmin_view
                else "Your role does not allow this. Ask a workspace admin."
            )
            raise ApiError(403, "forbidden", refusal)
        if permission not in READ and not even_when_access_ended:
            _refuse_if_access_ended(request, context.workspace_id)
        return context

    check.permission = permission  # type: ignore[attr-defined]  # read by the route-walk test
    return check


def _refuse_if_access_ended(request: Request, workspace_id: str) -> None:
    """Past its access date a workspace is read-only: nothing is lost, and nothing changes until
    a platform admin extends it. Reads, and asking for more, stay open."""
    refusal = access_ended(request.app.state.container, workspace_id)
    if refusal:
        raise ApiError(403, "access_ended", refusal)


def access_ended(container: Container, workspace_id: str) -> str | None:
    """Why the workspace is read-only now that its access date has passed, or None."""
    with container.uow(workspace_id) as uow:
        level, until = access_in(uow, utcnow())
    if level is not AccessLevel.READ_ONLY:
        return None
    ended = f"{until:%d %b %Y}" if until else "recently"
    return (
        f"Access to this workspace ended on {ended}, so it is read-only. Everything is kept; "
        "ask your admin for an extension."
    )


def require_platform(permission: Permission) -> Check:
    """A platform-console route: the platform's own staff only, whatever their workspaces."""

    def check(user: Annotated[CurrentUser, Depends(current_user)]) -> CurrentUser:
        if not can(Principal(user.user.id, platform_role=user.user.platform_role), permission):
            raise ApiError(403, "forbidden", "This is for the platform's own staff.")
        return user

    check.permission = permission  # type: ignore[attr-defined]
    return check


def services(request: Request, context: Annotated[Tenant, Depends(tenant)]) -> Services:
    source: ServicesSource = request.app.state.services_source
    svc = source.for_tenant(
        context.workspace_id,
        actor=context.actor,
        read_only=context.principal.superadmin_view,
    )
    principal = context.principal
    role = principal.role or principal.platform_role
    return replace(
        svc,
        user_id=principal.user_id,
        actor_role=role.value if role else None,
        staff=principal.platform_role is not None,
    )
