"""What platform admins do to customers (Phase 6d): plans, limits, credits, access, status,
people, platform settings and the audit log.

Every change is made through the platform unit of work with its audit row in the *same*
transaction, so a change without a record cannot happen. Figures across customers are counts and
sums only. An admin sees a customer's plan, use and members, never the content of its leads;
only the alpha's superadmin can open a workspace, and then read-only.
"""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import Any, Literal
from zoneinfo import ZoneInfo

from outbound.db.errors import NotFound
from outbound.db.identity import IdentityUnitOfWorkFactory
from outbound.db.platform import PlatformUnitOfWork, PlatformUnitOfWorkFactory, WorkspaceProgress
from outbound.db.repositories.reports import WritingStats
from outbound.db.repositories.workspaces import MailboxView
from outbound.db.types import utcnow
from outbound.db.uow import UnitOfWork, UnitOfWorkFactory
from outbound.domain import activity_catalogue as catalogue
from outbound.domain import activity_insights as ai
from outbound.domain import audit as audit_catalogue
from outbound.domain.activity import (
    AT_RISK_DAYS,
    CAMPAIGN_CREATED,
    CANDIDATE_SOURCE_ADDED,
    DRAFT_APPROVED,
    INVITATION_ACCEPTED,
    MCP_TOOL_CALLED,
    ONBOARDING_COMPLETED,
    PROFILE_DRAFTED,
    PROOF_PAGE_PUBLISHED,
    RUN_STARTED,
    lifecycle_stage,
)
from outbound.domain.actors import STAFF
from outbound.domain.entities import Membership, User, Workspace
from outbound.domain.entitlements import (
    OVERRIDE_KEYS,
    UNLIMITED,
    AccessLevel,
    Grant,
    Override,
    Plan,
    PlanAssignment,
    Quota,
    compute_quota,
    period_bounds,
)
from outbound.domain.enums import (
    ActivityCategory,
    ActivityChannel,
    ContactStatus,
    CountryRulesOverride,
    EngineStop,
    PlatformRole,
    ProofPageState,
    SuppressionKind,
    SuppressionReason,
    UserStatus,
    WorkspaceKind,
    WorkspaceStatus,
)
from outbound.domain.errors import InvalidInput
from outbound.domain.platform_issues import PlatformIssue
from outbound.domain.platform_settings import PlatformSettings
from outbound.domain.profile_versions import REOPENED_KEY
from outbound.logging import get_logger
from outbound.services.autodiscovery import LIMIT_SETTING, review_limit
from outbound.services.intake import IntakeService
from outbound.services.resume import Released, ResumeService
from outbound.services.setup import SetupService
from outbound.stages.contribute import share_typed

log = get_logger(__name__)

SOON = timedelta(days=7)
WRITING_DAYS = 30  # the overview's writing-quality window
DELETION_GRACE = timedelta(days=30)  # a deleted customer can be restored until then
SUPER = PlatformRole.SUPERADMIN
ANSWERED = ("credits_granted", "credits_dismissed")
WORKSPACE_ANSWERED = ("workspace_request_approved", "workspace_request_dismissed")


@dataclass(frozen=True)
class CustomerRow:
    workspace: Workspace
    plan: Plan
    quota: Quota
    credits_milli: int  # AI credits used this calendar month, in thousandths
    cost_micro_usd: int  # what those calls cost the platform; staff only
    leads: int
    members: int
    mailboxes: int
    mailbox_problems: int
    waiting: int
    last_active: datetime | None
    open_request: bool

    @property
    def near_limit(self) -> bool:
        return self.quota.near_limit


@dataclass(frozen=True)
class CustomerDetail:
    row: CustomerRow
    assignment: PlanAssignment | None
    overrides: list[Override]
    grants: list[Grant]
    members: list[tuple[Membership, User]]
    mailboxes: list[MailboxView]
    requests: list[dict[str, Any]]
    activity: list[dict[str, Any]]


PlaybookStage = Literal["day0", "day1", "day3", "day5"]  # day5: no reply yet, offer a call


@dataclass(frozen=True)
class CustomerProgress:
    """How a new customer is getting on, for staff who help it along by hand: counts and times,
    never a lead's content or anyone's name."""

    workspace: Workspace
    setup_done: int
    setup_total: int
    figures: WorkspaceProgress
    credits_remaining_milli: int | None  # None: no limit
    stage: PlaybookStage  # which playbook message fits now
    next_step: str | None = None  # title of the next setup step still missing, or None


def playbook_stage(created_at: datetime | None, now: datetime) -> PlaybookStage:
    """Day 0 on the first day, then day 1, day 3 and from the fifth day a call."""
    days = (now - created_at).days if created_at else 0
    return "day0" if days < 1 else "day1" if days < 3 else "day3" if days < 5 else "day5"


@dataclass(frozen=True)
class UserRow:
    user: User
    workspaces: list[tuple[str, str]]  # (workspace name, role)
    kinds: list[str] | None = None  # each workspace's kind, in the same order


@dataclass(frozen=True)
class Attention:
    kind: str  # credit_request, access_ending, mailbox, deletion_due, workspace_request
    workspace_id: str
    workspace_name: str
    detail: str
    user_id: str | None = None  # a workspace_request comes from a person, not a workspace


@dataclass(frozen=True)
class WorkspaceRequest:
    """Someone whose workspace was deleted asks the staff for a new one."""

    user_id: str
    email: str
    name: str
    website: str
    note: str
    at: datetime
    kind: WorkspaceKind | None = None  # what they chose, else the kind they last had; or None


WORKER_ALIVE_WITHIN = timedelta(minutes=3)  # the worker reports every minute


@dataclass(frozen=True)
class WorkerStatus:
    """How the one worker is keeping up. The queue is read live; the rest is what the worker
    last reported about itself."""

    alive: bool
    last_beat_at: datetime | None
    threads: int | None
    busy: int | None
    overdue_ticks: int | None
    queued: int
    oldest_queued_seconds: int | None


@dataclass(frozen=True)
class Overview:
    customers: int
    sellers: int  # active customers that are sellers
    job_seekers: int  # active customers that are job seekers
    expiring: int
    leads_added: int
    drafts_made: int
    credits_milli: int  # AI credits used this calendar month, all customers
    credits_by_provider: dict[str, int]
    cost_micro_usd: int  # what those calls cost the platform
    cost_by_provider: dict[str, int]
    waiting: int
    waiting_customers: int
    writing: WritingStats  # the last 30 days, all workspaces
    worker: WorkerStatus
    attention: list[Attention]
    activity: list[dict[str, Any]]


def _token_of(address: str) -> str:
    """The token in a page's link (``https://host/p/slug/token?x``), its path, or the token
    itself: the last part of the path. Empty when there is none or it is not plain text."""
    text = address.strip().split("#")[0].split("?")[0].rstrip("/")
    token = text.rsplit("/", 1)[-1]
    return (
        token if token and len(token) <= 100 and token.isprintable() and "\x00" not in token else ""
    )


def _kind_or_none(value: object) -> WorkspaceKind | None:
    try:
        return WorkspaceKind(str(value)) if value else None
    except ValueError:
        return None


RUN_ACTIVE = "A search or run is working in this workspace. Wait for it to end, then try again."


def keep_opt_outs(uow: UnitOfWork) -> int:
    """Before a workspace's leads go: every person who opted out stays suppressed by their
    address and their LinkedIn profile, since their contact row is about to be deleted."""
    kept = 0
    for contact in uow.contacts.with_status(ContactStatus.OPTED_OUT):
        for address in uow.emails.for_contact(contact.id):
            if address.email:
                kept += uow.suppressions.add(
                    SuppressionKind.EMAIL, address.email, SuppressionReason.OPT_OUT
                )
        if contact.linkedin_url:
            kept += uow.suppressions.add(
                SuppressionKind.LINKEDIN, contact.linkedin_url, SuppressionReason.OPT_OUT
            )
    return kept


class AdminError(Exception):
    def __init__(self, status: int, code: str, detail: str) -> None:
        super().__init__(detail)
        self.status, self.code, self.detail = status, code, detail


class AdminService:
    def __init__(
        self,
        platform: PlatformUnitOfWorkFactory,
        identity: IdentityUnitOfWorkFactory,
        uow: UnitOfWorkFactory,
        *,
        now: Callable[[], datetime] = utcnow,
    ) -> None:
        self._platform = platform
        self._identity = identity
        self._uow = uow
        self._now = now

    # ------------------------------------------------------------------ reading

    def overview(self) -> Overview:
        now = self._now()
        month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        with self._platform() as p:
            settings, _ = p.settings.get()
            rows = self._rows(p, settings, now)
            figures = p.figures
            start, end = month, month + timedelta(days=32)
            end = end.replace(day=1)
            by_provider = figures.spend_by_provider(start, end)
            cost_by_provider = figures.cost_by_provider(start, end)
            leads, drafts = figures.leads_added(start, end), figures.drafts_made(start, end)
            activity = p.audit.recent(limit=12)
            beat = p.settings.worker_beat()
            queued, oldest = p.scheduler.queue_lag(now)
            writing = figures.writing(now - timedelta(days=WRITING_DAYS))
        reported = beat[0] if beat else {}
        names = {r.workspace.id: r.workspace.name for r in rows}
        attention = [
            Attention("credit_request", r.workspace.id, r.workspace.name, "asked for more credits")
            for r in rows
            if r.open_request
        ]
        attention += [
            Attention(
                "access_ending", r.workspace.id, r.workspace.name,
                f"access ends {r.quota.access_until:%d %b}",
            )
            for r in rows
            if r.quota.access_until and now < r.quota.access_until <= now + SOON
        ]  # fmt: skip
        attention += [
            Attention("mailbox", r.workspace.id, r.workspace.name, "a mailbox needs attention")
            for r in rows
            if r.mailbox_problems
        ]
        attention += [
            Attention(
                "deletion_due", r.workspace.id, r.workspace.name,
                f"will be deleted {r.workspace.deletion_due_at:%d %b}",
            )
            for r in rows
            if r.workspace.status is WorkspaceStatus.PENDING_DELETION
            and r.workspace.deletion_due_at
        ]  # fmt: skip
        attention += [
            Attention(
                "workspace_request", "", w.name, f"{w.email} asks for a new workspace", w.user_id
            )
            for w in self.workspace_requests()
        ]
        active = [r for r in rows if r.workspace.status is WorkspaceStatus.ACTIVE]
        return Overview(
            customers=len(active),
            sellers=sum(r.workspace.kind is WorkspaceKind.SELLER for r in active),
            job_seekers=sum(r.workspace.kind is WorkspaceKind.JOB_SEEKER for r in active),
            expiring=sum(
                bool(r.quota.access_until and now < r.quota.access_until <= now + SOON)
                for r in rows
            ),
            leads_added=leads,
            drafts_made=drafts,
            credits_milli=sum(by_provider.values()),
            credits_by_provider=by_provider,
            cost_micro_usd=sum(cost_by_provider.values()),
            cost_by_provider=cost_by_provider,
            waiting=sum(r.waiting for r in rows),
            waiting_customers=sum(1 for r in rows if r.waiting),
            writing=writing,
            worker=WorkerStatus(
                alive=bool(beat and now - beat[1] < WORKER_ALIVE_WITHIN),
                last_beat_at=beat[1] if beat else None,
                threads=reported.get("threads"),
                busy=reported.get("busy"),
                overdue_ticks=reported.get("overdue_ticks"),
                queued=queued,
                oldest_queued_seconds=int((now - oldest).total_seconds()) if oldest else None,
            ),
            attention=attention,
            activity=[{**a, "workspace": names.get(a["workspace_id"] or "", "")} for a in activity],
        )

    def customers(
        self,
        *,
        search: str = "",
        plan: str | None = None,
        access: str | None = None,
        kind: WorkspaceKind | None = None,
        near_limit: bool = False,
        waiting: bool = False,
        mailbox_problem: bool = False,
    ) -> list[CustomerRow]:
        now = self._now()
        with self._platform() as p:
            settings, _ = p.settings.get()
            rows = self._rows(p, settings, now)
        needle = search.strip().lower()
        if needle:
            rows = [
                r for r in rows
                if needle in r.workspace.name.lower() or needle in r.workspace.slug
            ]  # fmt: skip
        if plan:
            rows = [r for r in rows if r.plan.code == plan]
        if access:
            rows = [r for r in rows if r.quota.access.value == access]
        if kind:
            rows = [r for r in rows if r.workspace.kind == kind]
        if near_limit:
            rows = [r for r in rows if r.near_limit]
        if waiting:
            rows = [r for r in rows if r.waiting]
        if mailbox_problem:
            rows = [r for r in rows if r.mailbox_problems]
        return sorted(rows, key=lambda r: r.workspace.name.lower())

    def customer(self, workspace_id: str) -> CustomerDetail:
        now = self._now()
        with self._platform() as p:
            settings, _ = p.settings.get()
            row = next(
                (r for r in self._rows(p, settings, now) if r.workspace.id == workspace_id), None
            )
            if row is None:
                raise NotFound(f"workspace {workspace_id}")
            assignment = p.plans.assignment(workspace_id)
            overrides, grants = p.plans.overrides(workspace_id), p.plans.grants(workspace_id)
            activity = p.audit.recent(workspace_id=workspace_id, limit=100)
        with self._identity() as ids:
            members = ids.memberships.members(workspace_id)
        with self._uow(workspace_id) as uow:
            mailboxes = uow.mailboxes.all()
        return CustomerDetail(
            row, assignment, overrides, grants, members, mailboxes,
            [a for a in activity if a["action"] == "credits_requested"][:5], activity,
        )  # fmt: skip

    def progress(self, workspace_id: str) -> CustomerProgress:
        now = self._now()
        with self._platform() as p:
            workspace = p.workspaces.get(workspace_id)
            if workspace is None:
                raise NotFound(f"workspace {workspace_id}")
            settings, _ = p.settings.get()
            quota = self._quota(p, settings, workspace, now)
            figures = p.figures.progress(workspace_id)
        report = SetupService(self._uow, workspace_id).report()
        items = report.items
        return CustomerProgress(
            workspace,
            sum(1 for i in items if i.status == "ok"),
            len(items),
            figures,
            quota.credits.remaining_milli,
            playbook_stage(workspace.created_at, now),
            report.next.title if report.next else None,
        )

    # ------------------------------------------------------------------ plan, access, status

    def set_plan(self, workspace_id: str, code: str, *, by: str, note: str = "") -> None:
        with self._platform() as p:
            settings, _ = p.settings.get()
            if code != UNLIMITED.code and code not in settings.plans:
                raise AdminError(422, "unknown_plan", f"There is no plan {code!r}.")
            before = p.plans.assignment(workspace_id)
            p.plans.set_plan(workspace_id, code)
            p.audit.record(
                "plan_changed", actor_user_id=by, workspace_id=workspace_id,
                target_type="workspace", target_id=workspace_id, note=note or None,
                data={"from": before.plan_code if before else None, "to": code},
            )  # fmt: skip
            p.commit()
        self.resume(workspace_id, by=by, quietly=True)  # a larger plan: waiting work goes on

    def extend_access(
        self,
        workspace_id: str,
        *,
        by: str,
        days: int | None = None,
        until: datetime | None = None,
        note: str = "",
    ) -> datetime | None:
        """Give more time: ``days`` from the later of now and the current end, or an exact date.
        A workspace that was read-only reopens at once."""
        now = self._now()
        with self._platform() as p:
            current = p.plans.assignment(workspace_id)
            if current is None:
                raise AdminError(409, "no_plan", "This workspace has no plan with an end to move.")
            if until is None:
                if not days or days < 1:
                    raise InvalidInput("say how many days, or give a date")
                base = max(now, current.access_until or now)
                until = base + timedelta(days=days)
            if until <= now:
                raise InvalidInput("the new end must be in the future")
            p.plans.set_access_until(workspace_id, until)
            p.audit.record(
                "access_extended", actor_user_id=by, workspace_id=workspace_id,
                target_type="workspace", target_id=workspace_id, note=note or None,
                data={"from": current.access_until.isoformat() if current.access_until else None,
                      "to": until.isoformat()},
            )  # fmt: skip
            p.commit()
        self.resume(workspace_id, by=by, quietly=True)
        return until

    def set_engine(self, workspace_id: str, *, running: bool, by: str, note: str = "") -> None:
        """Start or stop any workspace's automatic work. A stop made here can only be lifted
        here; a start here also lifts a stop the workspace's admins made."""
        with self._platform() as p:
            before = p.workspaces.get(workspace_id)
            if before is None:
                raise NotFound(f"workspace {workspace_id}")
            p.workspaces.set_engine(
                workspace_id, None if running else EngineStop.PLATFORM, by=None if running else by
            )
            p.audit.record(
                "engine_started" if running else "engine_stopped", actor_user_id=by,
                workspace_id=workspace_id, target_type="workspace", target_id=workspace_id,
                note=note or None,
                data={"was": before.engine_stop.value if before.engine_stop else "running"},
            )  # fmt: skip
            p.commit()
        log.info("engine_started" if running else "engine_stopped", by="platform")

    def set_country_rules(
        self, workspace_id: str, choice: CountryRulesOverride | None, *, by: str, note: str = ""
    ) -> None:
        """Switch one workspace's country rules on or off, or (None) follow the platform's."""
        with self._platform() as p:
            before = p.workspaces.get(workspace_id)
            if before is None:
                raise NotFound(f"workspace {workspace_id}")
            p.workspaces.set_country_rules(workspace_id, choice)
            p.audit.record(
                "country_rules_switched", actor_user_id=by, workspace_id=workspace_id,
                target_type="workspace", target_id=workspace_id, note=note or None,
                data={"from": before.country_rules.value if before.country_rules else "platform",
                      "to": choice.value if choice else "platform"},
            )  # fmt: skip
            p.commit()
        log.info("country_rules_switched", to=choice.value if choice else "platform")

    def set_review_limit(self, workspace_id: str, limit: int, *, by: str, note: str = "") -> None:
        """Change a workspace's own "Stop while Review holds" setting. Its admins may still
        change it: there is one value, whoever saved it last."""
        with self._platform() as p:
            before = p.workspaces.get(workspace_id)
            if before is None:
                raise NotFound(f"workspace {workspace_id}")
            p.workspaces.set_settings(workspace_id, {**before.settings, LIMIT_SETTING: limit})
            p.audit.record(
                "review_limit_changed", actor_user_id=by, workspace_id=workspace_id,
                target_type="workspace", target_id=workspace_id, note=note or None,
                data={"from": review_limit(before.settings), "to": limit},
            )  # fmt: skip
            p.commit()
        log.info("review_limit_changed", by="platform", limit=limit)

    def reopen_setup(self, workspace_id: str, *, by: str, note: str = "") -> None:
        """Open a workspace's guided setup again from step 1. Deletes nothing: only the one
        setting changes, exactly as when the customer presses "Set up again"."""
        with self._platform() as p:
            before = p.workspaces.get(workspace_id)
            if before is None:
                raise NotFound(f"workspace {workspace_id}")
            if before.status is WorkspaceStatus.DELETED:
                raise InvalidInput("this customer has been deleted")
            p.workspaces.set_settings(workspace_id, {**before.settings, REOPENED_KEY: True})
            p.audit.record(
                "setup_reopened", actor_user_id=by, workspace_id=workspace_id,
                target_type="workspace", target_id=workspace_id, note=note or None,
                data={"was_reopened": bool(before.settings.get(REOPENED_KEY))},
            )  # fmt: skip
            p.commit()
        log.info("setup_reopened", by="platform")

    def set_status(
        self, workspace_id: str, status: WorkspaceStatus, *, by: str, note: str = ""
    ) -> None:
        if status not in (
            WorkspaceStatus.ACTIVE,
            WorkspaceStatus.PAUSED,
            WorkspaceStatus.SUSPENDED,
        ):
            raise InvalidInput("a workspace is made active, paused or suspended here")
        with self._platform() as p:
            before = p.workspaces.get(workspace_id)
            if before is None:
                raise NotFound(f"workspace {workspace_id}")
            if before.status is not status:
                p.workspaces.set_status(workspace_id, status)
            p.audit.record(
                "status_changed", actor_user_id=by, workspace_id=workspace_id,
                target_type="workspace", target_id=workspace_id, note=note or None,
                data={"from": before.status.value, "to": status.value},
            )  # fmt: skip
            p.commit()
        if status is WorkspaceStatus.SUSPENDED:
            with self._identity() as ids:  # everyone in it is signed out of it
                for member, _ in ids.memberships.members(workspace_id):
                    ids.sessions.revoke_for_user(member.user_id)
                ids.commit()

    # ------------------------------------------------------------------ a public page

    def take_down_page(
        self, workspace_id: str, address: str, *, by: str
    ) -> tuple[str, str | None, ProofPageState]:
        """Take one job seeker's public page down, whatever the workspace's state (paused,
        suspended, access ended). ``address`` is the full link, its path or the bare token; only
        a page of this workspace counts. Returns the company's id, name and the page's state. A
        page already down is answered unchanged. The token is never logged or recorded."""
        token = _token_of(address)
        with self._platform() as p:
            workspace = p.workspaces.get(workspace_id)
        if workspace is None:
            raise NotFound(f"workspace {workspace_id}")
        if workspace.kind is not WorkspaceKind.JOB_SEEKER:
            raise AdminError(409, "no_pages", "Only a job seeker's workspace has public pages.")
        missing = AdminError(
            404, "page_not_found", "This workspace has no public page at that address."
        )
        if not token:
            raise missing
        with self._uow(workspace_id) as uow:
            page = uow.proof_pages.by_token(token)
            if page is None:
                raise missing
            company = uow.companies.get(page.company_id)
            if page.state is ProofPageState.WITHDRAWN:
                return company.id, company.name or company.domain, ProofPageState.WITHDRAWN
            uow.proof_pages.withdraw(company.id, actor=STAFF, reason="taken down by Outbound")
            uow.commit()
        with self._platform() as p:
            p.audit.record(
                "proof_page_taken_down", actor_user_id=by, workspace_id=workspace_id,
                target_type="company", target_id=company.id, data={"company_id": company.id},
            )  # fmt: skip
            p.commit()
        log.info("proof_page_taken_down", workspace_id=workspace_id, company_id=company.id)
        return company.id, company.name or company.domain, ProofPageState.WITHDRAWN

    # ------------------------------------------------------------------ deleting a customer

    def schedule_deletion(
        self, workspace_id: str, *, by: str, note: str = "", now_: bool = False
    ) -> datetime:
        """Close a customer and delete it when the grace period ends (``now_``: right away).
        Everyone in it is signed out; their accounts stay. Returns when it is (or was) deleted."""
        due = self._now() + (timedelta(0) if now_ else DELETION_GRACE)
        with self._platform() as p:
            before = p.workspaces.get(workspace_id)
            if before is None:
                raise NotFound(f"workspace {workspace_id}")
            if before.status not in (
                WorkspaceStatus.ACTIVE, WorkspaceStatus.PAUSED, WorkspaceStatus.SUSPENDED,
                WorkspaceStatus.PENDING_DELETION,
            ):  # fmt: skip
                raise AdminError(409, "already_deleted", "This customer is already deleted.")
            if before.status is WorkspaceStatus.PENDING_DELETION:
                p.workspaces.set_status(workspace_id, WorkspaceStatus.ACTIVE)  # to move the date
            p.workspaces.set_status(
                workspace_id, WorkspaceStatus.PENDING_DELETION, deletion_due_at=due
            )
            p.audit.record(
                "deletion_scheduled", actor_user_id=by, workspace_id=workspace_id,
                target_type="workspace", target_id=workspace_id, note=note or None,
                data={"from": before.status.value, "due": due.isoformat()},
            )  # fmt: skip
            p.commit()
        with self._identity() as ids:
            for member, _ in ids.memberships.members(workspace_id):
                ids.sessions.revoke_for_user(member.user_id)
            ids.commit()
        if now_:
            self.purge(workspace_id, by=by)
        return due

    def restore(self, workspace_id: str, *, by: str, note: str = "") -> None:
        """Take back a deletion before it is due. The customer is active again."""
        with self._platform() as p:
            before = p.workspaces.get(workspace_id)
            if before is None:
                raise NotFound(f"workspace {workspace_id}")
            if before.status is not WorkspaceStatus.PENDING_DELETION:
                raise AdminError(409, "not_pending", "This customer is not waiting to be deleted.")
            p.workspaces.set_status(workspace_id, WorkspaceStatus.ACTIVE)
            p.audit.record(
                "deletion_cancelled", actor_user_id=by, workspace_id=workspace_id,
                target_type="workspace", target_id=workspace_id, note=note or None,
            )  # fmt: skip
            p.commit()

    def empty_leads(
        self, workspace_id: str, *, confirm: str, by: str, note: str = ""
    ) -> dict[str, int]:
        """Delete every lead of a workspace and what was found for them, so it starts fresh from
        the profile it has now. Staff only, never a customer button. The profile, campaigns,
        sources, mailboxes, suppressions (opt-outs stay honoured), credits and the audit log
        stay. Refused while a run is waiting or working; ``confirm`` must be the workspace's
        slug. Returns the rows removed per table."""
        with self._platform() as p:
            found = p.workspaces.get(workspace_id)
            if found is None:
                raise NotFound(f"workspace {workspace_id}")
            if found.status is WorkspaceStatus.DELETED:
                raise InvalidInput("this customer has been deleted")
        if confirm.strip() != found.slug:
            raise AdminError(
                422,
                "confirm_mismatch",
                f"Type the workspace's address name, {found.slug}, to confirm.",
            )
        if found.engine_stop is None:
            raise AdminError(
                409, "engine_running",
                "Stop this customer's automatic work first, so nothing starts while the leads "
                "are emptied. Start it again afterwards.",
            )  # fmt: skip
        with self._uow(workspace_id) as uow:
            if uow.runs.any_active():
                raise AdminError(409, "run_active", RUN_ACTIVE)
            leads = uow.companies.search(archived=None)[1]
        # Written first, in its own commit: a purge never happens without a record of it.
        with self._platform() as p:
            p.audit.record(
                "leads_emptied", actor_user_id=by, workspace_id=workspace_id,
                target_type="workspace", target_id=workspace_id, note=note or None,
                data={"companies": leads},
            )  # fmt: skip
            p.commit()
        try:
            with self._uow(workspace_id) as uow:
                # Everything found for the leads is shared with the directory first (ADR 0056):
                # emptying a workspace is not saying what vendors proved is wrong.
                shared = uow.directory.sync(None)
                kept = keep_opt_outs(uow)
                if uow.runs.any_active():  # checked again, in the purge's own transaction
                    raise AdminError(409, "run_active", RUN_ACTIVE)
                counts = uow.erasure.purge_leads()
                uow.commit()
        except Exception:
            with self._platform() as p:
                p.audit.record(
                    "leads_empty_failed", actor_user_id=by, workspace_id=workspace_id,
                    target_type="workspace", target_id=workspace_id,
                )  # fmt: skip
                p.commit()
            raise
        removed = {table: n for table, n in counts.items() if n}
        log.info(
            "leads_emptied", workspace_id=workspace_id, rows=sum(counts.values()),
            companies=counts.get("companies", 0), opt_outs_kept=kept,
            **{f"directory_{kind}": n for kind, n in shared.items()},
        )  # fmt: skip
        return removed

    def purge(self, workspace_id: str, *, by: str | None = None) -> dict[str, int]:
        """Delete a customer whose deletion is due: its leads, mailboxes, settings, invitations
        and notifications. The workspace row stays as a ``deleted`` tombstone, with its plan,
        credits, usage, vendor-call costs and audit trail, and members keep their accounts."""
        with self._platform() as p:
            found = p.workspaces.get(workspace_id)
            if found is None or found.status is not WorkspaceStatus.PENDING_DELETION:
                raise AdminError(409, "not_pending", "This customer is not waiting to be deleted.")
        with self._uow(workspace_id) as uow:
            # Every address a vendor proved for this customer is shared before it goes, so the
            # platform never pays to find it again. Nothing in it says who contributed it.
            shared = uow.directory.backfill(
                None, dry_run=False, include_operator_given=share_typed(uow)
            )
            counts = uow.erasure.purge_workspace()
            uow.commit()
        with self._identity() as ids:
            ids.forget_workspace(workspace_id)
            ids.commit()
        with self._platform() as p:
            gone = p.workspaces.get(workspace_id)
            p.workspaces.set_status(workspace_id, WorkspaceStatus.DELETED)
            # What the workspace said about itself goes with it. A job seeker's name and address
            # are the person's own name, so they become neutral too. (The audit log is append-only
            # by grant: its rows keep the name they were written with, and are left as they are.)
            p.workspaces.set_sender_profile(workspace_id, {})
            p.workspaces.set_settings(workspace_id, {})
            if gone is not None and gone.kind is WorkspaceKind.JOB_SEEKER:
                p.workspaces.rename(workspace_id, "Deleted workspace", f"deleted-{workspace_id}")
            p.audit.record(
                "customer_deleted", actor_user_id=by, workspace_id=workspace_id,
                target_type="workspace", target_id=workspace_id,
                data={"rows": sum(counts.values())},
            )  # fmt: skip
            p.commit()
        log.info(
            "customer_deleted", workspace_id=workspace_id, rows=sum(counts.values()),
            directory_shared=shared,
        )  # fmt: skip
        return counts

    def purge_due(self) -> list[str]:
        """The worker's job: delete every customer whose grace period is over."""
        with self._platform() as p:
            due = p.workspaces.deletion_due(self._now())
        done = []
        for workspace_id in due:
            try:
                self.purge(workspace_id)
                done.append(workspace_id)
            except Exception as error:  # one failure must not stop the others
                log.exception(
                    "customer_delete_failed", workspace_id=workspace_id,
                    error_type=type(error).__name__,
                )  # fmt: skip
        return done

    # ------------------------------------------------------------------ new-workspace requests

    def workspace_requests(self) -> list[WorkspaceRequest]:
        """Open requests for a new workspace, the newest first."""
        with self._identity() as ids:
            entries = ids.audit.recent(limit=1000)
            answered: set[str] = set()
            found: list[WorkspaceRequest] = []
            for entry in entries:  # newest first
                user_id = entry.get("target_id") or entry.get("actor_user_id")
                if not user_id:
                    continue
                if entry["action"] in WORKSPACE_ANSWERED:
                    answered.add(user_id)
                elif entry["action"] == "workspace_requested" and user_id not in answered:
                    answered.add(user_id)  # only the latest request counts
                    try:
                        user = ids.users.get(user_id)
                    except NotFound:
                        continue  # the account was deleted since
                    data = entry.get("data") or {}
                    found.append(
                        WorkspaceRequest(
                            user_id, user.email, str(data.get("name", "")),
                            str(data.get("website", "")), entry.get("note") or "",
                            entry["at"], _kind_or_none(data.get("kind")),
                        )
                    )  # fmt: skip
        return [w if w.kind else replace(w, kind=self._last_kind(w.user_id)) for w in found]

    def _last_kind(self, user_id: str) -> WorkspaceKind | None:
        """The kind of the person's most recent deleted workspace (a suggestion), or None."""
        gone = (WorkspaceStatus.PENDING_DELETION, WorkspaceStatus.DELETED)
        with self._identity() as ids:
            ids_of = [m.workspace_id for m in ids.memberships.for_user(user_id)]
        with self._platform() as p:
            found = [p.workspaces.get(i) for i in sorted(ids_of)]  # UUIDv7: oldest first
        deleted = [w for w in found if w is not None and w.status in gone]
        return deleted[-1].kind if deleted else None

    def dismiss_workspace_request(self, user_id: str, *, by: str, note: str = "") -> None:
        with self._identity() as ids:
            ids.audit.record(
                "workspace_request_dismissed", actor_user_id=by, target_type="user",
                target_id=user_id, note=note or None,
            )  # fmt: skip
            ids.commit()

    # ------------------------------------------------------------------ overrides and credits

    def set_override(
        self,
        workspace_id: str,
        key: str,
        value: int | bool | None,
        *,
        by: str,
        expires_at: datetime | None = None,
        note: str = "",
    ) -> Override:
        kind, _, name = key.partition(".")
        known_feature = kind == "feature" and bool(name)
        if not (known_feature or key in OVERRIDE_KEYS):
            raise InvalidInput(f"{key!r} is not something that can be overridden")
        if isinstance(value, int) and not isinstance(value, bool) and value < 0:
            raise InvalidInput("a limit cannot be negative")
        with self._platform() as p:
            added = p.plans.add_override(
                workspace_id, key, value, expires_at=expires_at, note=note, set_by=by
            )
            p.audit.record(
                "override_set", actor_user_id=by, workspace_id=workspace_id, target_type="override",
                target_id=added.id, note=note or None,
                data={"key": key, "value": value,
                      "expires_at": expires_at.isoformat() if expires_at else None},
            )  # fmt: skip
            p.commit()
        return added

    def revoke_override(self, workspace_id: str, override_id: str, *, by: str) -> None:
        with self._platform() as p:
            revoked = p.plans.revoke_override(workspace_id, override_id)
            p.audit.record(
                "override_revoked", actor_user_id=by, workspace_id=workspace_id,
                target_type="override", target_id=override_id, data={"key": revoked.key},
            )  # fmt: skip
            p.commit()

    def grant(
        self,
        workspace_id: str,
        amount: int,
        *,
        by: str,
        expires_at: datetime | None = None,
        note: str = "",
        resume_now: bool = True,
    ) -> tuple[Grant, Released]:
        """Give extra AI credits, added to each period's allowance while the grant lasts. With
        ``resume_now`` whatever waited for credits goes on straight away, oldest first."""
        if amount < 1:
            raise InvalidInput("give at least one AI credit")
        now = self._now()
        if expires_at is not None and expires_at <= now:
            raise InvalidInput("the credits would already have expired")
        with self._platform() as p:
            if p.workspaces.get(workspace_id) is None:
                raise NotFound(f"workspace {workspace_id}")
            made = p.plans.add_grant(
                workspace_id, amount, expires_at=expires_at, note=note, granted_by=by
            )
            p.audit.record(
                "credits_granted", actor_user_id=by, workspace_id=workspace_id,
                target_type="grant", target_id=made.id, note=note or None,
                data={"amount": amount,
                      "expires_at": expires_at.isoformat() if expires_at else None},
            )  # fmt: skip
            p.commit()
        released = self.resume(workspace_id, by=by, quietly=True) if resume_now else Released()
        return made, released

    def revoke_grant(self, workspace_id: str, grant_id: str, *, by: str) -> None:
        with self._platform() as p:
            revoked = p.plans.revoke_grant(workspace_id, grant_id)
            p.audit.record(
                "grant_revoked", actor_user_id=by, workspace_id=workspace_id,
                target_type="grant", target_id=grant_id,
                data={"amount": revoked.amount},
            )  # fmt: skip
            p.commit()

    def resume(self, workspace_id: str, *, by: str, quietly: bool = False) -> Released:
        """Let a customer's waiting work go on, as far as its credits reach."""
        service = ResumeService(
            self._uow, workspace_id, IntakeService(self._uow, workspace_id, None), now=self._now
        )
        released = service.release_all(actor=f"user:{by}", quietly=quietly)
        if released.total:
            with self._platform() as p:
                p.audit.record(
                    "work_resumed", actor_user_id=by, workspace_id=workspace_id,
                    target_type="workspace", target_id=workspace_id,
                    data={"leads": released.leads, "rows": released.rows},
                )  # fmt: skip
                p.commit()
        return released

    def dismiss_request(self, workspace_id: str, *, by: str, note: str = "") -> None:
        with self._platform() as p:
            p.audit.record(
                "credits_dismissed", actor_user_id=by, workspace_id=workspace_id,
                target_type="workspace", target_id=workspace_id, note=note or None,
            )  # fmt: skip
            p.commit()

    # ------------------------------------------------------------------ people

    def users(self, search: str = "") -> list[UserRow]:
        needle = search.strip().lower()
        with self._platform() as p:
            every = p.workspaces.all()
            names = {w.id: w.name for w in every}
            kinds = {w.id: w.kind.value for w in every}
        found = []
        with self._identity() as ids:
            for user in ids.users.all():
                if needle and needle not in user.email and needle not in user.name.lower():
                    continue
                places = [
                    (names.get(m.workspace_id, "?"), m.role.value)
                    for m in ids.memberships.for_user(user.id)
                ]
                members = ids.memberships.for_user(user.id)
                found.append(
                    UserRow(user, places, [kinds.get(m.workspace_id, "seller") for m in members])
                )
        return found

    def set_user_status(self, user_id: str, status: UserStatus, *, by: str) -> None:
        with self._identity() as ids:
            ids.users.set_status(user_id, status)
            if status is UserStatus.DISABLED:
                ids.sessions.revoke_for_user(user_id)
                ids.api_tokens.revoke_for_user(user_id)
            ids.audit.record(
                "user_enabled" if status is UserStatus.ACTIVE else "user_disabled",
                actor_user_id=by, target_type="user", target_id=user_id,
            )  # fmt: skip
            ids.commit()

    def sign_out_everywhere(self, user_id: str, *, by: str) -> int:
        with self._identity() as ids:
            count = ids.sessions.revoke_for_user(user_id)
            ids.api_tokens.revoke_for_user(user_id)  # chat apps too
            ids.audit.record(
                "sessions_revoked_by_admin", actor_user_id=by, target_type="user",
                target_id=user_id, data={"n": count},
            )  # fmt: skip
            ids.commit()
        return count

    def set_platform_role(self, user_id: str, role: PlatformRole | None, *, by: str) -> None:
        """Make someone platform staff or take it away. The caller checks the actor is a
        superadmin; the last superadmin cannot be removed."""
        with self._identity() as ids:
            target = ids.users.get(user_id)
            if target.platform_role is SUPER and role is not SUPER:
                supers = [u for u in ids.users.all() if u.platform_role is SUPER]
                if len(supers) <= 1:
                    raise AdminError(
                        409, "last_superadmin", "There must be at least one superadmin."
                    )
            ids.users.set_platform_role(user_id, role)
            if role is None:
                ids.sessions.revoke_for_user(user_id)  # staff sessions end with the role
            ids.audit.record(
                "platform_role_set", actor_user_id=by, target_type="user", target_id=user_id,
                data={"role": role.value if role else None},
            )  # fmt: skip
            ids.commit()

    # ------------------------------------------------------------------ plans and settings

    def settings(self) -> tuple[PlatformSettings, int]:
        with self._platform() as p:
            return p.settings.get()

    def notice_board(self) -> list[PlatformIssue]:
        """Open internal issues, newest first."""
        with self._platform() as p:
            return p.issues.open()

    def dismiss_notice(self, issue_id: str, *, by: str) -> None:
        with self._platform() as p:
            if not p.issues.dismiss(issue_id, by, utcnow()):
                raise NotFound("no such notice")
            p.audit.record(
                "platform_issue_dismissed", actor_user_id=by,
                target_type="platform_issue", target_id=issue_id,
            )  # fmt: skip
            p.commit()

    def plan_customers(self) -> dict[str, int]:
        """How many customers are on each plan."""
        counts: dict[str, int] = {}
        with self._platform() as p:
            for workspace in p.workspaces.all():
                found = p.plans.assignment(workspace.id)
                code = found.plan_code if found else UNLIMITED.code
                counts[code] = counts.get(code, 0) + 1
        return counts

    def save_plan(self, plan: Plan, *, by: str, version: int) -> int:
        if not plan.code.replace("-", "").replace("_", "").isalnum() or plan.code == UNLIMITED.code:
            raise InvalidInput("a plan code is letters, digits, - and _ (and not 'unlimited')")
        with self._platform() as p:
            current, _ = p.settings.get()
            plans = {**current.plans, plan.code: plan}
            saved = p.settings.save(replace(current, plans=plans), expected_version=version)
            p.audit.record(
                "plan_saved", actor_user_id=by, target_type="plan", target_id=plan.code,
                data={"monthly_credits": plan.monthly_credits},
            )  # fmt: skip
            p.commit()
        return saved

    def set_credit_value(self, micro_usd: int, *, by: str, version: int) -> int:
        """How much vendor and model cost one AI credit stands for. Applies to calls made from
        now on; what was used before keeps the credits it was stamped with."""
        if micro_usd < 1:
            raise InvalidInput("one AI credit must stand for at least one micro-dollar")
        with self._platform() as p:
            current, _ = p.settings.get()
            saved = p.settings.save(
                replace(current, credit_value_micro_usd=micro_usd), expected_version=version
            )
            p.audit.record(
                "credit_value_set", actor_user_id=by, target_type="platform",
                data={"from": current.credit_value_micro_usd, "to": micro_usd},
            )  # fmt: skip
            p.commit()
        return saved

    def set_default_plan(self, code: str, *, by: str, version: int) -> int:
        with self._platform() as p:
            current, _ = p.settings.get()
            if code not in current.plans:
                raise AdminError(422, "unknown_plan", f"There is no plan {code!r}.")
            saved = p.settings.save(replace(current, default_plan=code), expected_version=version)
            p.audit.record(
                "default_plan_set", actor_user_id=by, target_type="plan", target_id=code
            )  # fmt: skip
            p.commit()
        return saved

    def update_settings(
        self, *, by: str, version: int, changes: dict[str, Any]
    ) -> tuple[PlatformSettings, int]:
        allowed = {
            "kill_runs", "kill_drafts", "superadmin_enabled", "announcement",
            "country_rules_enabled",
        }  # fmt: skip
        if set(changes) - allowed:
            raise InvalidInput(f"cannot change {sorted(set(changes) - allowed)}")
        with self._platform() as p:
            current, _ = p.settings.get()
            updated = replace(current, **changes)
            saved = p.settings.save(updated, expected_version=version)
            p.audit.record(
                "platform_settings_changed", actor_user_id=by,
                data={k: v for k, v in changes.items() if k != "announcement"}
                | ({"announcement": "set" if changes.get("announcement") else "cleared"}
                   if "announcement" in changes else {}),
            )  # fmt: skip
            p.commit()
        return updated, saved

    def key_refusals(self, since: datetime, error: str = "ProviderAuthError") -> dict[str, int]:
        """Calls each vendor refused our key for since ``since``; the model under its own name.
        ``error="BudgetExceeded"``: calls the vendor refused because our account ran out."""
        from outbound.domain.vendors import BY_CODE, FREE_SERVICES

        with self._platform() as p:
            found = p.figures.key_failures(since, error)
        out = {code: n for code, n in found.items() if code in BY_CODE}
        refused_llm = sum(
            n for name, n in found.items() if name not in BY_CODE and name not in FREE_SERVICES
        )
        if refused_llm:
            out["llm"] = refused_llm
        if found.get("github"):  # the only free service with a token of ours (GitHub's 401)
            out["github"] = found["github"]
        return out

    def force_reconnect(self, workspace_id: str, mailbox_id: str, *, by: str) -> None:
        """Make a customer connect a mailbox again (a leaked or suspect token): its credentials
        stay, but nothing is drafted through it until the customer signs in to it again."""
        from outbound.domain.enums import MailboxStatus
        from outbound.stages.mailboxes import mark

        with self._uow(workspace_id) as uow:
            if not any(m.id == mailbox_id for m in uow.mailboxes.all()):
                raise NotFound(f"mailbox {mailbox_id}")
        mark(self._uow, workspace_id, mailbox_id, MailboxStatus.NEEDS_RECONNECT)
        with self._platform() as p:
            p.audit.record(
                "mailbox_reconnect_forced", actor_user_id=by, workspace_id=workspace_id,
                target_type="mailbox", target_id=mailbox_id,
            )  # fmt: skip
            p.commit()

    # ------------------------------------------------------------------ audit

    def audit(
        self,
        *,
        workspace_id: str | None = None,
        actor_user_id: str | None = None,
        action: str | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        with self._platform() as p:
            rows = p.audit.recent(
                workspace_id=workspace_id, actor_user_id=actor_user_id, action=action,
                since=since, until=until, limit=limit,
            )  # fmt: skip
            names = {w.id: w.name for w in p.workspaces.all()}
        with self._identity() as ids:
            emails = {u.id: u.email for u in ids.users.all()}
        return [
            {**r, "workspace": names.get(r["workspace_id"] or "", ""),
             "actor": emails.get(r["actor_user_id"] or "", "")}
            for r in rows
        ]  # fmt: skip

    def audit_page(
        self,
        *,
        q: str | None = None,
        category: str | None = None,
        workspace_id: str | None = None,
        actor_user_id: str | None = None,
        since: datetime | None = None,
        until: str | datetime | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> dict[str, Any]:
        """One page of the audit log with its total and a count per chip. The counts leave out
        the category filter itself, so every chip shows what it would add."""
        end = _until_exclusive(until)
        actions: frozenset[str] | None = None
        or_unknown: frozenset[str] | None = None
        if category:
            actions = audit_catalogue.categories_of(category)
            if category == "other":
                or_unknown = frozenset(audit_catalogue.CATALOGUE)
        with self._platform() as p:
            rows, total = p.audit.search(
                q=q, actions=actions, or_unknown=or_unknown, actor_user_id=actor_user_id,
                workspace_id=workspace_id, since=since, until=end, offset=offset, limit=limit,
            )  # fmt: skip
            by_action = p.audit.action_counts(
                q=q, actor_user_id=actor_user_id, workspace_id=workspace_id, since=since, until=end
            )
        counts: dict[str, int] = {key: 0 for key, _ in audit_catalogue.CATEGORIES}
        for action, n in by_action.items():
            kind = audit_catalogue.entry(action)
            counts[kind.category.value] += n
            if kind.destructive:
                counts[audit_catalogue.DESTRUCTIVE_KEY] += n
        return {"items": rows, "total": total, "offset": offset, "limit": limit, "counts": counts}

    def audit_facets(self) -> dict[str, list[dict[str, str]]]:
        with self._platform() as p:
            actors, customers = p.audit.facets()
        return {"actors": actors, "customers": customers}

    def audit_csv(self, **filters: Any) -> str:
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(
            [
                "time",
                "who",
                "customer",
                "action",
                "summary",
                "category",
                "target",
                "note",
                "details",
            ]
        )
        rows = self.audit_page(limit=5000, **filters)["items"]
        for r in rows:
            kind = audit_catalogue.entry(r["action"])
            writer.writerow(
                [
                    r["at"].isoformat(), r["actor"], r["workspace"], r["action"],
                    _csv_safe(audit_catalogue.summary(r["action"], r["data"])),
                    kind.category.value,
                    f"{r['target_type'] or ''} {r['target_id'] or ''}".strip(),
                    _csv_safe(r["note"] or ""),
                    _csv_safe(json.dumps(r["data"] or {}, sort_keys=True, default=str)),
                ]
            )  # fmt: skip
        return out.getvalue()

    # ------------------------------------------------------------------ user activity

    def activity(
        self,
        *,
        workspace_id: str | None = None,
        user_id: str | None = None,
        kind: WorkspaceKind | None = None,
        category: ActivityCategory | None = None,
        event: str | None = None,
        channel: ActivityChannel | None = None,
        q: str | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
        exclude_staff: bool = True,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        """What people did, newest first, across every workspace. ``q`` matches the person's
        email or name, the workspace's name or the event."""
        needle = (q or "").strip().lower()
        with self._platform() as p:
            rows = p.activity.recent(
                workspace_id=workspace_id, user_id=user_id, kind=kind, category=category,
                event=event, channel=channel, since=since, until=until,
                exclude_staff=exclude_staff, limit=limit if not needle else 5000,
            )  # fmt: skip
        if needle:
            fields = ("user_email", "user_name", "workspace_name", "event")
            rows = [r for r in rows if any(needle in (r[f] or "").lower() for f in fields)]
        return rows[:limit]

    def activity_csv(self, *, marketing_only: bool = False, **filters: Any) -> str:
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(
            ["time", "email", "name", "marketing_opt_in", "workspace", "workspace_kind",
             "role", "category", "event", "channel", "utm_source", "utm_medium",
             "utm_campaign", "properties"]
        )  # fmt: skip
        for r in self.activity(limit=5000, **filters):
            if marketing_only and not r["marketing_opt_in"]:
                continue
            touch = r["attribution"] or {}
            writer.writerow(
                [
                    r["occurred_at"].isoformat(), _csv_safe(r["user_email"] or ""),
                    _csv_safe(r["user_name"] or ""), r["marketing_opt_in"],
                    _csv_safe(r["workspace_name"] or ""), r["workspace_kind"] or "",
                    r["actor_role"] or "", r["category"], r["event"], r["channel"],
                    _csv_safe(touch.get("utm_source", "")), _csv_safe(touch.get("utm_medium", "")),
                    _csv_safe(touch.get("utm_campaign", "")), _csv_safe(str(r["properties"])),
                ]
            )  # fmt: skip
        return out.getvalue()

    def marketing_audience_csv(
        self,
        *,
        kind: WorkspaceKind | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
        marketing_only: bool = True,
    ) -> str:
        """One row per customer person, with their first workspace, first-touch attribution,
        activity counts and lifecycle stage. ``marketing_only`` keeps only active, non-staff
        people who opted in to marketing."""
        counted = (RUN_STARTED, DRAFT_APPROVED, PROOF_PAGE_PUBLISHED, MCP_TOOL_CALLED)
        now = self._now()
        with self._identity() as ids:
            people = [
                (u, ids.memberships.for_user(u.id))
                for u in ids.users.all()
                if not marketing_only
                or (
                    u.status is UserStatus.ACTIVE and u.platform_role is None and u.marketing_opt_in
                )
            ]
        with self._platform() as p:
            settings, _ = p.settings.get()
            workspaces = {w.id: w for w in p.workspaces.all()}
            stats = p.activity.per_user(counted, since=since, until=until)
            credits: dict[str, int | None] = {}
            for m in {m.workspace_id for _, ms in people for m in ms}:
                if m in workspaces:
                    quota = self._quota(p, settings, workspaces[m], now)
                    credits[m] = quota.credits.remaining_milli
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(
            ["email", "name", "marketing_opt_in", "signed_up_at", "workspace", "workspace_kind",
             "role", "utm_source", "utm_medium", "utm_campaign", "referrer", "intent",
             "runs_started", "drafts_approved", "proof_pages_published", "mcp_calls",
             "onboarding_completed_at", "last_active_at", "lifecycle_stage"]
        )  # fmt: skip
        for user, memberships in people:
            first = min(memberships, key=lambda m: m.created_at, default=None)
            place = workspaces.get(first.workspace_id) if first else None
            if kind is not None and (place is None or place.kind is not kind):
                continue
            seen = stats.get(user.id, {})
            done_at, last_at = seen.get("onboarding_completed_at"), seen.get("last_active_at")
            touch = user.attribution or {}
            stage = lifecycle_stage(
                onboarding_completed_at=done_at,
                runs_started=seen.get(RUN_STARTED, 0),
                drafts_approved=seen.get(DRAFT_APPROVED, 0),
                proof_pages_published=seen.get(PROOF_PAGE_PUBLISHED, 0),
                last_active_at=last_at,
                remaining_credits_milli=credits.get(place.id) if place else None,
                now=now,
            )
            writer.writerow(
                [
                    _csv_safe(user.email), _csv_safe(user.name), user.marketing_opt_in,
                    user.created_at.isoformat(), _csv_safe(place.name if place else ""),
                    place.kind if place else "", first.role if first else "",
                    *(_csv_safe(touch.get(k, "")) for k in
                      ("utm_source", "utm_medium", "utm_campaign", "referrer", "intent")),
                    seen.get(RUN_STARTED, 0), seen.get(DRAFT_APPROVED, 0),
                    seen.get(PROOF_PAGE_PUBLISHED, 0), seen.get(MCP_TOOL_CALLED, 0),
                    done_at.isoformat() if done_at else "", last_at.isoformat() if last_at else "",
                    stage,
                ]
            )  # fmt: skip
        return out.getvalue()

    def activity_page(
        self,
        *,
        group: str | None = None,
        offset: int = 0,
        limit: int = 50,
        q: str | None = None,
        **filters: Any,
    ) -> dict[str, Any]:
        """One page of the activity log with its total and a count per group chip. The counts
        leave out the group filter itself, so every chip shows what it would add."""
        events: frozenset[str] | None = None
        or_unknown: frozenset[str] | None = None
        if group:
            events = catalogue.events_in_group(group)
            if group == "other":
                or_unknown = frozenset(catalogue.CATALOGUE)
        with self._platform() as p:
            rows, total = p.activity.search(
                q=q, events=events, or_unknown=or_unknown, offset=offset, limit=limit, **filters
            )
            by_event = p.activity.group_counts(q=q, **filters)
        counts: dict[str, int] = {key: 0 for key, _ in catalogue.GROUPS}
        for name, n in by_event.items():
            counts[catalogue.entry(name).group] += n
        items = []
        for r in rows:
            kind = catalogue.entry(r["event"])
            labelled = [
                {"key": k, "label": catalogue.prop_label(k), "value": str(v)}
                for k, v in (r["properties"] or {}).items()
            ]
            items.append({**r, "label": kind.label, "group": kind.group,
                          "properties_labelled": labelled})  # fmt: skip
        return {"items": items, "total": total, "offset": offset, "limit": limit, "counts": counts}

    def activity_facets(self) -> dict[str, Any]:
        with self._platform() as p:
            people = p.activity.people_with_activity()
            customers = [
                {"id": w.id, "name": w.name}
                for w in sorted(p.workspaces.all(), key=lambda w: w.name.lower())
                if w.status is not WorkspaceStatus.DELETED
            ]
        return {
            "people": people,
            "customers": customers,
            "groups": [[key, label] for key, label in catalogue.GROUPS],
            "channels": [c.value for c in ActivityChannel],
        }

    def activity_insights(
        self, *, days: int = 30, kind: WorkspaceKind | None = None, tz: str = "UTC"
    ) -> dict[str, Any]:
        """The staff Activity page's figures for the last ``days`` days against the days before.
        Staff are always left out; days, weekdays and hours are in ``tz``."""
        zone = ZoneInfo(tz)
        now = self._now()
        prev_start, start, end = ai.window_bounds(now, days, zone)
        this_week = ai.week_start(ai.local(now, zone).date())
        oldest = this_week - timedelta(weeks=ai.COHORTS - 1)
        cohort_start = datetime(oldest.year, oldest.month, oldest.day, tzinfo=zone).astimezone(UTC)
        read_since = min(prev_start - timedelta(days=6), cohort_start - timedelta(days=1))
        counted = (RUN_STARTED, DRAFT_APPROVED, PROOF_PAGE_PUBLISHED, MCP_TOOL_CALLED)
        with self._identity() as ids:
            users = [u for u in ids.users.all() if u.platform_role is None]
            firsts = {
                u.id: min(ms, key=lambda m: m.created_at, default=None)
                for u in users
                for ms in [ids.memberships.for_user(u.id)]
            }
        with self._platform() as p:
            workspaces = {w.id: w for w in p.workspaces.all()}
            raw = p.activity.hits(read_since, end)
            first_approved = p.activity.first_by_workspace(DRAFT_APPROVED)
            last_now = p.activity.last_by_workspace()
            last_before = p.activity.last_by_workspace(until=start)
            stats = p.activity.per_user(counted, since=start, until=end)

        def kind_of(user_id: str) -> WorkspaceKind | None:
            first = firsts.get(user_id)
            place = workspaces.get(first.workspace_id) if first else None
            return place.kind if place else None

        people = [u for u in users if kind is None or kind_of(u.id) is kind]
        allowed = {u.id for u in people}
        hits = [ai.Hit(at, uid, wid, ev, ch) for at, uid, wid, ev, ch in raw if uid in allowed]
        live = [
            w
            for w in workspaces.values()
            if w.status is not WorkspaceStatus.DELETED and (kind is None or w.kind is kind)
        ]
        sets = ai.day_sets(hits, zone)
        features = {key: catalogue.events_for_feature(key) for key, _ in catalogue.FEATURES}

        def quiet(as_of: datetime, last: dict[str, datetime]) -> int:
            limit = timedelta(days=AT_RISK_DAYS)
            n = 0
            for w in live:
                if w.created_at is None or ai.aware(w.created_at) >= as_of:
                    continue
                seen = last.get(w.id)
                if seen is None:
                    n += as_of - ai.aware(w.created_at) >= limit
                else:
                    n += as_of - ai.aware(seen) >= limit
            return n

        def figures(a: datetime, b: datetime, last: dict[str, datetime]) -> dict[str, Any]:
            rows = ai.trend(ai.days_between(a, b - timedelta(microseconds=1), zone), sets)
            approvals = [
                (ai.aware(at) - ai.aware(w.created_at)).total_seconds()
                for w in live
                if w.created_at is not None and (at := first_approved.get(w.id)) is not None
                and a <= ai.aware(at) < b
            ]  # fmt: skip
            mid = ai.median(approvals)
            return {
                "active_people": len(ai.people_of(ai.in_window(hits, a, b))),
                "new_signups": sum(1 for u in people if a <= ai.aware(u.created_at) < b),
                "stickiness_pct": ai.stickiness_pct(rows),
                "median_seconds_to_first_approval": round(mid) if mid is not None else None,
                "quiet_customers": quiet(b, last),
            }

        here = ai.in_window(hits, start, end)
        before = ai.in_window(hits, prev_start, start)
        days_now = ai.days_between(start, end, zone)
        trend = ai.trend(days_now, sets)
        adoption = [
            {"feature": key, "label": label,
             "pct": ai.adoption_pct(here, features[key]),
             "previous_pct": ai.adoption_pct(before, features[key])}
            for key, label in catalogue.FEATURES
        ]  # fmt: skip
        retention = ai.retention({u.id: u.created_at for u in people}, hits, now, zone)
        joined = [u for u in people if start <= ai.aware(u.created_at) < end]
        signups = []
        for u in joined:
            first = firsts.get(u.id)
            signups.append(
                ai.Signup(
                    u.id, u.created_at,
                    first.workspace_id if first else None,
                    first.created_at if first else None,
                )
            )  # fmt: skip
        steps = ai.time_to_value(signups, hits)
        feature_labels = dict(catalogue.FEATURES)
        by_person = {u.id: u for u in people}
        counts = ai.active_days(here, zone)
        engaged = []
        for uid in sorted(counts, key=lambda i: (-counts[i], by_person[i].email))[:5]:
            top = ai.top_feature([h for h in here if h.user_id == uid], features)
            first = firsts.get(uid)
            place = workspaces.get(first.workspace_id) if first else None
            engaged.append({
                "user_id": uid, "name": by_person[uid].name, "email": by_person[uid].email,
                "workspace_id": place.id if place else None,
                "workspace_name": place.name if place else None,
                "active_days": counts[uid],
                "top_feature_label": feature_labels.get(top) if top else None,
            })  # fmt: skip
        quiet_rows = []
        for w in live:
            seen = last_now.get(w.id)
            if seen is not None and now - ai.aware(seen) >= timedelta(days=7):
                quiet_rows.append((ai.aware(seen), w))
        quiet_rows.sort(key=lambda r: r[0])
        log.info("activity_insights_read", days=days, kind=str(kind), people=len(people))
        return {
            "kpis": figures(start, end, last_now),
            "previous": figures(prev_start, start, last_before),
            "trend": [{"day": r.day, "daily": r.daily, "weekly": r.weekly} for r in trend],
            "heatmap": ai.heatmap(here, zone),
            "adoption": adoption,
            "retention": [
                {"week_start": c.week_start, "users": c.users, "weeks": c.weeks} for c in retention
            ],
            "time_to_value": {
                "steps": [
                    {"step": s.step, "label": s.label, "reached": s.reached, "pct": s.pct,
                     "median_seconds": s.median_seconds}
                    for s in steps
                ],
                "biggest_drop": ai.biggest_drop(steps),
            },
            "channels": [
                {"day": d, "web": web, "chat_apps": chat}
                for d, web, chat in ai.channel_days(days_now, here, zone)
            ],
            "engaged": engaged,
            "going_quiet": [
                {"workspace_id": w.id, "name": w.name, "slug": w.slug, "last_active_at": seen,
                 "days_quiet": (now - seen).days}
                for seen, w in quiet_rows[:10]
            ],
            "sources": _signup_sources(joined, stats, start, end, end),
        }  # fmt: skip

    def activity_summary(
        self,
        *,
        since: datetime | None = None,
        until: datetime | None = None,
        kind: WorkspaceKind | None = None,
        marketing_only: bool = False,
    ) -> dict[str, Any]:
        """The console's activity overview for a window (default the last 30 days), with each
        figure for the previous window of the same length. Staff are always left out."""
        end = until or self._now()
        start = since or end - timedelta(days=30)
        before = start - (end - start)
        counted = (RUN_STARTED, DRAFT_APPROVED, PROOF_PAGE_PUBLISHED, MCP_TOOL_CALLED)
        with self._identity() as ids:
            people = [
                (u, ids.memberships.for_user(u.id))
                for u in ids.users.all()
                if u.platform_role is None and (u.marketing_opt_in or not marketing_only)
            ]
        with self._platform() as p:
            kinds = {w.id: w.kind for w in p.workspaces.all()}
            now_reach = p.activity.reach(start, end, kind=kind, marketing_only=marketing_only)
            then_reach = p.activity.reach(before, start, kind=kind, marketing_only=marketing_only)
            daily = p.activity.daily_active(start, end, kind=kind, marketing_only=marketing_only)
            stats = p.activity.per_user(counted, since=start, until=end)

        def kind_of(ms: list[Membership]) -> WorkspaceKind | None:
            first = min(ms, key=lambda m: m.created_at, default=None)
            return kinds.get(first.workspace_id) if first else None

        people = [(u, ms) for u, ms in people if kind is None or kind_of(ms) is kind]

        def signups(a: datetime, b: datetime) -> int:
            return sum(1 for u, _ in people if a <= u.created_at < b)

        def figure(reach: dict[str, dict[str, int]], event: str, unit: str) -> int:
            return reach.get(event, {}).get(unit, 0)

        def kpis(reach: dict[str, dict[str, int]], a: datetime, b: datetime) -> dict[str, int]:
            return {
                "active_people": figure(reach, "*", "people"),
                "new_signups": signups(a, b),
                "onboarding_finished": figure(reach, ONBOARDING_COMPLETED, "workspaces"),
                "drafts_approved": figure(reach, DRAFT_APPROVED, "count"),
                "mcp_calls": figure(reach, MCP_TOOL_CALLED, "count"),
            }

        joined = signups(start, end)
        first_step = max(joined, figure(now_reach, INVITATION_ACCEPTED, "people"))
        set_up = max(
            figure(now_reach, CANDIDATE_SOURCE_ADDED, "workspaces"),
            figure(now_reach, CAMPAIGN_CREATED, "workspaces"),
        )
        funnel = [
            {"step": "signed_up", "count": first_step, "unit": "people"},
            {"step": "profile_drafted", "count": figure(now_reach, PROFILE_DRAFTED, "workspaces"),
             "unit": "workspaces"},
            {"step": "source_or_campaign", "count": set_up, "unit": "workspaces"},
            {"step": "onboarding_completed",
             "count": figure(now_reach, ONBOARDING_COMPLETED, "workspaces"), "unit": "workspaces"},
            {"step": "first_draft_approved",
             "count": figure(now_reach, DRAFT_APPROVED, "workspaces"), "unit": "workspaces"},
        ]  # fmt: skip
        stages: dict[str, int] = {}
        for user, _ms in people:
            stage = _stage_of(stats.get(user.id, {}), end)
            stages[stage] = stages.get(stage, 0) + 1
        sources = _signup_sources([u for u, _ in people], stats, start, end, end)
        return {
            "since": start,
            "until": end,
            "kpis": kpis(now_reach, start, end),
            "previous": kpis(then_reach, before, start),
            "daily": [{"day": d, "kind": k, "people": n} for d, k, n in sorted(daily, key=str)],
            "funnel": funnel,
            "lifecycle": [{"stage": s, "people": n} for s, n in sorted(stages.items())],
            "sources": sources,
        }

    # ------------------------------------------------------------------ building the rows

    def _rows(
        self, p: PlatformUnitOfWork, settings: PlatformSettings, now: datetime
    ) -> list[CustomerRow]:
        month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        month_end = (month + timedelta(days=32)).replace(day=1)
        figures = p.figures
        spend, waiting = figures.spend(month, month_end), figures.waiting_leads()
        cost = figures.cost(month, month_end)
        mailboxes, active = figures.mailboxes(), figures.last_activity()
        leads = figures.lead_counts()
        with self._identity() as ids:
            members = ids.memberships.counts()
            requested = _open_requests(ids.audit.recent(limit=1000))
        # Every workspace's plan, overrides, grants and credits in a fixed number of queries.
        workspaces = p.workspaces.all()
        assigned = p.plans.all_assignments()
        overrides, grants = p.plans.all_overrides(), p.plans.all_grants()
        assignments = {w.id: _assignment_of(w, assigned, now) for w in workspaces}
        windows = {
            w: period_bounds(a.started_at, now) for w, a in assignments.items()
        }  # fmt: skip
        used = p.plans.credits_used_many(windows)
        rows = []
        for workspace in workspaces:
            assignment = assignments[workspace.id]
            quota = compute_quota(
                assignment, settings.plan(assignment.plan_code),
                overrides.get(workspace.id, []), grants.get(workspace.id, []),
                used[workspace.id], workspace.status, now,
            )  # fmt: skip
            plan = quota.plan
            total, bad = mailboxes.get(workspace.id, (0, 0))
            rows.append(
                CustomerRow(
                    workspace,
                    plan,
                    quota,
                    spend.get(workspace.id, 0),
                    cost.get(workspace.id, 0),
                    leads.get(workspace.id, 0),
                    members.get(workspace.id, 0),
                    total,
                    bad,
                    waiting.get(workspace.id, 0),
                    active.get(workspace.id),
                    workspace.id in requested,
                )
            )
        return rows

    @staticmethod
    def _quota(
        p: PlatformUnitOfWork, settings: PlatformSettings, workspace: Workspace, now: datetime
    ) -> Quota:
        assignment = p.plans.assignment(workspace.id) or PlanAssignment(
            UNLIMITED.code, workspace.created_at or now, None
        )
        plan = settings.plan(assignment.plan_code)
        start, end = period_bounds(assignment.started_at, now)
        return compute_quota(
            assignment, plan, p.plans.overrides(workspace.id), p.plans.grants(workspace.id),
            p.plans.credits_used(workspace.id, start, end), workspace.status, now,
        )  # fmt: skip


def _stage_of(seen: dict[str, Any], now: datetime) -> str:
    """A person's lifecycle stage from their ``per_user`` counts."""
    return lifecycle_stage(
        onboarding_completed_at=seen.get("onboarding_completed_at"),
        runs_started=seen.get(RUN_STARTED, 0),
        drafts_approved=seen.get(DRAFT_APPROVED, 0),
        proof_pages_published=seen.get(PROOF_PAGE_PUBLISHED, 0),
        last_active_at=seen.get("last_active_at"),
        remaining_credits_milli=None,
        now=now,
    )


def _signup_sources(
    users: list[User],
    stats: dict[str, dict[str, Any]],
    start: datetime,
    end: datetime,
    now: datetime,
) -> list[dict[str, Any]]:
    """Where the people who signed up in the window came from, and how many got activated."""
    sources: dict[tuple[str, str, str], list[int]] = {}
    for user in users:
        if not start <= user.created_at < end:
            continue
        touch = user.attribution or {}
        key = (
            touch.get("utm_source") or "direct",
            touch.get("utm_medium") or "",
            touch.get("utm_campaign") or "",
        )
        row = sources.setdefault(key, [0, 0])
        row[0] += 1
        row[1] += _stage_of(stats.get(user.id, {}), now) in ("activated", "power_user")
    return [
        {"source": s, "medium": m, "campaign": c, "signups": n, "activated": a}
        for (s, m, c), (n, a) in sorted(sources.items(), key=lambda i: -i[1][0])[:20]
    ]


def _until_exclusive(until: str | datetime | None) -> datetime | None:
    """A date-only ``until`` (2026-12-01) is inclusive: the query stops before the next day."""
    if until is None or until == "":
        return None
    if isinstance(until, str):
        if len(until) == 10:
            day = datetime.fromisoformat(until).replace(tzinfo=UTC)
            return day + timedelta(days=1)
        until = datetime.fromisoformat(until)
    return until if until.tzinfo else until.replace(tzinfo=UTC)


def _assignment_of(
    workspace: Workspace, assigned: dict[str, PlanAssignment], now: datetime
) -> PlanAssignment:
    """The workspace's plan assignment, or unlimited from its creation when it has none."""
    return assigned.get(workspace.id) or PlanAssignment(
        UNLIMITED.code, workspace.created_at or now, None
    )


def _open_requests(entries: list[dict[str, Any]]) -> set[str]:
    """Workspaces whose latest 'asked for credits' is newer than any answer to it. ``entries``
    are newest first."""
    open_for: set[str] = set()
    answered: set[str] = set()
    for entry in entries:
        ws = entry["workspace_id"]
        if not ws:
            continue
        if entry["action"] in ANSWERED:
            answered.add(ws)
        elif entry["action"] == "credits_requested" and ws not in answered:
            open_for.add(ws)
    return open_for


def _csv_safe(text: str) -> str:
    """A spreadsheet runs a cell that starts with = + - or @ as a formula; make it plain text."""
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


__all__ = ["AccessLevel", "AdminError", "AdminService"]
