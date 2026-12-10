"""The platform unit of work: the only way to read across workspaces.

Tenant code works inside one workspace through ``UnitOfWork``. A few jobs must look at every
workspace: resolving a workspace by name or slug, the scheduler's "which workspaces have work
due", and (later) the admin console. They use this, and import-linter keeps stages, the runner,
metering and tenant services from importing it. It writes platform data only: every change to
a workspace's own rows goes through that workspace's ``UnitOfWork``.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from types import TracebackType
from typing import Any, Self

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.sql.elements import ColumnElement

from outbound.db.analytics import AnalyticsRepository
from outbound.db.crypto import Keyring
from outbound.db.identity import AuditRepository, UserActivityRepository
from outbound.db.models import (
    CompanyRow,
    DiscoveryCandidateRow,
    EventRow,
    LeadChargeRow,
    MailboxRow,
    MembershipRow,
    MessageRow,
    PlatformCredentialRow,
    PlatformIssueRow,
    ProofPageRow,
    ProviderCallRow,
    RunRow,
    SessionRow,
    UsageEventRow,
    WorkspacePlanRow,
    WorkspaceRow,
)
from outbound.db.repositories.directory import DirectoryAdminRepository
from outbound.db.repositories.plans import PlanAdminRepository, PlatformSettingsRepository
from outbound.db.repositories.reports import WritingStats, tally_writing
from outbound.db.repositories.vendors import VendorKeyRepository
from outbound.db.repositories.workspaces import WorkspaceRepository
from outbound.db.types import utcnow
from outbound.domain.enums import (
    CallOutcome,
    MailboxStatus,
    MessageState,
    ProofPageState,
    RunStatus,
    UsageStep,
    WorkspaceStatus,
)
from outbound.domain.platform_issues import PlatformIssue, ReplyIssue, issue_key
from outbound.domain.vendors import BY_CODE, FREE_SERVICES


class SchedulerQueries:
    """What the worker needs to know across workspaces: ids only, never anyone's rows."""

    def __init__(self, session: Session) -> None:
        self._session = session

    @staticmethod
    def _may_run(now: datetime) -> ColumnElement[bool]:
        """Active, and not past the access date its plan gives it (no plan row: no end)."""
        return and_(
            WorkspaceRow.status == WorkspaceStatus.ACTIVE,
            or_(WorkspacePlanRow.access_until.is_(None), WorkspacePlanRow.access_until > now),
        )

    def active_workspaces(self, now: datetime | None = None) -> list[str]:
        """Workspaces whose engine may run: active, with access (paused, suspended, deleted and
        expired ones may not)."""
        stmt = (
            select(WorkspaceRow.id)
            .outerjoin(WorkspacePlanRow, WorkspacePlanRow.workspace_id == WorkspaceRow.id)
            .where(self._may_run(now or utcnow()))
            .order_by(WorkspaceRow.id)
        )
        return list(self._session.scalars(stmt))

    def with_queued_runs(self, now: datetime | None = None) -> list[str]:
        """Workspaces that may run and have a queued run, the one waiting longest first."""
        stmt = (
            select(RunRow.workspace_id)
            .join(WorkspaceRow, WorkspaceRow.id == RunRow.workspace_id)
            .outerjoin(WorkspacePlanRow, WorkspacePlanRow.workspace_id == WorkspaceRow.id)
            .where(RunRow.status == RunStatus.QUEUED, self._may_run(now or utcnow()))
            .group_by(RunRow.workspace_id)
            .order_by(func.min(RunRow.created_at))
        )
        return list(self._session.scalars(stmt))

    def queue_lag(self, now: datetime | None = None) -> tuple[int, datetime | None]:
        """How many runs wait for the worker, and since when the oldest has waited."""
        stmt = (
            select(func.count(RunRow.id), func.min(RunRow.created_at))
            .join(WorkspaceRow, WorkspaceRow.id == RunRow.workspace_id)
            .outerjoin(WorkspacePlanRow, WorkspacePlanRow.workspace_id == WorkspaceRow.id)
            .where(RunRow.status == RunStatus.QUEUED, self._may_run(now or utcnow()))
        )
        count, oldest = self._session.execute(stmt).one()
        return int(count or 0), oldest

    def with_stale_runs(self, cutoff: datetime) -> list[str]:
        """Workspaces with a running run and no heartbeat since ``cutoff``."""
        stmt = (
            select(RunRow.workspace_id)
            .where(
                RunRow.status == RunStatus.RUNNING,
                or_(
                    RunRow.heartbeat_at < cutoff,
                    RunRow.heartbeat_at.is_(None)
                    & (RunRow.started_at.is_(None) | (RunRow.started_at < cutoff)),
                ),
            )
            .distinct()
        )
        return list(self._session.scalars(stmt))


# Every message a person approved, wherever it went next.
_APPROVED = (MessageState.APPROVED, MessageState.DRAFTED, MessageState.SENT, MessageState.BOUNCED)


@dataclass(frozen=True)
class WorkspaceProgress:
    """How far one workspace has got: counts and times only, never a lead's content."""

    first_run_at: datetime | None  # when its first run started (or was queued)
    first_run_status: RunStatus | None
    candidates: int  # companies discovery found, kept or not
    leads: int
    in_review: int  # emails written and waiting for a person
    approved: int  # emails a person approved, ever
    last_active: datetime | None  # a member's last request, or the last thing that happened
    pages_live: int = 0  # public proof pages standing now (a job seeker's workspace)


def _spend() -> ColumnElement[int]:
    return func.coalesce(func.sum(ProviderCallRow.credits_milli), 0)


class AdminQueries:
    """Figures across workspaces for the admin console: counts and sums, never anyone's rows
    of content (no names, no addresses, no email text)."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def spend(self, start: datetime, end: datetime) -> dict[str, int]:
        """AI credits used per workspace in ``[start, end)``, in thousandths: lead charges plus
        the per-call credits of calls before ADR 0045."""
        stmt = (
            select(
                ProviderCallRow.workspace_id,
                func.coalesce(func.sum(ProviderCallRow.credits_milli), 0),
            )
            .where(ProviderCallRow.created_at >= start, ProviderCallRow.created_at < end)
            .group_by(ProviderCallRow.workspace_id)
        )
        found = {ws: int(total) for ws, total in self._session.execute(stmt)}
        charged = (
            select(
                LeadChargeRow.workspace_id,
                func.coalesce(func.sum(LeadChargeRow.credits_milli), 0),
            )
            .where(LeadChargeRow.created_at >= start, LeadChargeRow.created_at < end)
            .group_by(LeadChargeRow.workspace_id)
        )
        for ws, total in self._session.execute(charged):
            found[ws] = found.get(ws, 0) + int(total)
        return found

    def cost(self, start: datetime, end: datetime) -> dict[str, int]:
        """What each workspace's calls cost the platform in ``[start, end)``, in micro-USD: for
        staff only, never shown to a customer."""
        stmt = (
            select(
                ProviderCallRow.workspace_id,
                func.coalesce(func.sum(ProviderCallRow.cost_micro_usd), 0),
            )
            .where(ProviderCallRow.created_at >= start, ProviderCallRow.created_at < end)
            .group_by(ProviderCallRow.workspace_id)
        )
        return {ws: int(total) for ws, total in self._session.execute(stmt)}

    def cost_by_provider(self, start: datetime, end: datetime) -> dict[str, int]:
        """What each vendor's calls (all workspaces) cost the platform, in micro-USD."""
        stmt = (
            select(
                ProviderCallRow.provider, func.coalesce(func.sum(ProviderCallRow.cost_micro_usd), 0)
            )
            .where(ProviderCallRow.created_at >= start, ProviderCallRow.created_at < end)
            .group_by(ProviderCallRow.provider)
        )
        return {name: int(total) for name, total in self._session.execute(stmt)}

    def spend_by_provider(self, start: datetime, end: datetime) -> dict[str, int]:
        """AI credits used per vendor (all workspaces) in ``[start, end)``, in thousandths."""
        stmt = (
            select(
                ProviderCallRow.provider, func.coalesce(func.sum(ProviderCallRow.credits_milli), 0)
            )
            .where(ProviderCallRow.created_at >= start, ProviderCallRow.created_at < end)
            .group_by(ProviderCallRow.provider)
        )
        return {name: int(total) for name, total in self._session.execute(stmt)}

    def key_failures(self, since: datetime, error: str = "ProviderAuthError") -> dict[str, int]:
        """How many calls each provider refused our key for since ``since`` (all workspaces).
        ``error="BudgetExceeded"`` counts the vendor saying our account is out of credit instead.

        A refusal made before the vendor's live key was saved was a refusal of the old key, so
        it is not counted: replacing a refused key clears the warning at once. The language
        model's ledger name is its provider preset, so any provider that is not a vendor code
        goes by the ``llm`` key's time."""
        # With several keys, a call is refused only once every key was; any key saved since
        # may be the fix, so the newest one decides.
        live = (
            select(PlatformCredentialRow.vendor, func.max(PlatformCredentialRow.created_at))
            .where(PlatformCredentialRow.active.is_(True))
            .group_by(PlatformCredentialRow.vendor)
        )
        key_set_at: dict[str, datetime] = dict(self._session.execute(live).tuples().all())
        stmt = select(ProviderCallRow.provider, ProviderCallRow.created_at).where(
            ProviderCallRow.created_at >= since,
            ProviderCallRow.outcome == CallOutcome.ERROR,
            ProviderCallRow.response["error"].as_string() == error,
        )
        out: dict[str, int] = {}
        for provider, at in self._session.execute(stmt):
            if provider in FREE_SERVICES and provider != "github":
                continue  # not the model's, and no key of ours to be refused
            set_at = key_set_at.get(provider if provider in BY_CODE else "llm")
            if set_at is not None and at < set_at:
                continue
            out[provider] = out.get(provider, 0) + 1
        return out

    def free_service_calls(self, since: datetime) -> dict[str, tuple[int, int]]:
        """Calls and failed calls of each free service since ``since`` (all workspaces)."""
        failed = func.coalesce(
            func.sum(case((ProviderCallRow.outcome == CallOutcome.ERROR, 1), else_=0)), 0
        )
        stmt = (
            select(ProviderCallRow.provider, func.count(), failed)
            .where(
                ProviderCallRow.created_at >= since,
                ProviderCallRow.provider.in_(FREE_SERVICES),
            )
            .group_by(ProviderCallRow.provider)
        )
        return {name: (int(n), int(bad)) for name, n, bad in self._session.execute(stmt)}

    def leads_added(self, start: datetime, end: datetime) -> int:
        """New leads (manual and discovered) charged in ``[start, end)``, all workspaces."""
        stmt = select(func.count()).where(
            UsageEventRow.step.in_((UsageStep.MANUAL, UsageStep.DISCOVERY)),
            UsageEventRow.created_at >= start,
            UsageEventRow.created_at < end,
        )
        return int(self._session.scalar(stmt) or 0)

    def drafts_made(self, start: datetime, end: datetime) -> int:
        stmt = select(func.count()).where(
            UsageEventRow.step == UsageStep.DELIVER,
            UsageEventRow.created_at >= start,
            UsageEventRow.created_at < end,
        )
        return int(self._session.scalar(stmt) or 0)

    def writing(self, since: datetime) -> WritingStats:
        """First emails written since ``since``, all workspaces."""
        stmt = select(MessageRow.lint_report).where(
            MessageRow.step == 0,
            MessageRow.state != MessageState.CANCELLED,
            MessageRow.created_at >= since,
        )
        return tally_writing(self._session.scalars(stmt))

    def waiting_leads(self) -> dict[str, int]:
        """Leads parked for a credit, per workspace."""
        stmt = (
            select(CompanyRow.workspace_id, func.count())
            .where(CompanyRow.credit_wait_step.is_not(None), CompanyRow.archived_at.is_(None))
            .group_by(CompanyRow.workspace_id)
        )
        return {ws: int(n) for ws, n in self._session.execute(stmt)}

    def mailboxes(self) -> dict[str, tuple[int, int]]:
        """(mailboxes, mailboxes needing attention) per workspace."""
        stmt = select(MailboxRow.workspace_id, MailboxRow.status)
        found: dict[str, tuple[int, int]] = {}
        for ws, status in self._session.execute(stmt):
            total, bad = found.get(ws, (0, 0))
            found[ws] = (
                total + 1,
                bad + (status in (MailboxStatus.ERROR, MailboxStatus.NEEDS_RECONNECT)),
            )
        return found

    def mailboxes_owned_by(self, user_id: str) -> list[tuple[str, str]]:
        """(workspace id, mailbox id) of every mailbox this person connected, in any workspace."""
        stmt = select(MailboxRow.workspace_id, MailboxRow.id).where(
            MailboxRow.owner_user_id == user_id
        )
        return [(ws, mailbox) for ws, mailbox in self._session.execute(stmt)]

    def last_activity(self) -> dict[str, datetime]:
        stmt = select(CompanyRow.workspace_id, func.max(CompanyRow.updated_at)).group_by(
            CompanyRow.workspace_id
        )
        return {ws: when for ws, when in self._session.execute(stmt) if when is not None}

    def lead_counts(self) -> dict[str, int]:
        stmt = select(CompanyRow.workspace_id, func.count()).group_by(CompanyRow.workspace_id)
        return {ws: int(n) for ws, n in self._session.execute(stmt)}

    def progress(self, workspace_id: str) -> WorkspaceProgress:
        """One workspace's first steps, for staff helping a new customer along."""
        s = self._session

        def count(column: Any, *where: ColumnElement[bool]) -> int:
            return int(s.scalar(select(func.count()).select_from(column).where(*where)) or 0)

        first = s.execute(
            select(func.coalesce(RunRow.started_at, RunRow.created_at), RunRow.status)
            .where(RunRow.workspace_id == workspace_id)
            .order_by(RunRow.created_at, RunRow.id)
            .limit(1)
        ).first()
        members = select(MembershipRow.user_id).where(MembershipRow.workspace_id == workspace_id)
        seen = s.scalar(
            select(func.max(SessionRow.last_seen_at)).where(SessionRow.user_id.in_(members))
        )
        happened = s.scalar(
            select(func.max(EventRow.created_at)).where(EventRow.workspace_id == workspace_id)
        )
        times = [t for t in (seen, happened) if t is not None]
        return WorkspaceProgress(
            first_run_at=first[0] if first else None,
            first_run_status=first[1] if first else None,
            candidates=count(
                DiscoveryCandidateRow, DiscoveryCandidateRow.workspace_id == workspace_id
            ),
            leads=count(CompanyRow, CompanyRow.workspace_id == workspace_id),
            in_review=count(
                MessageRow,
                MessageRow.workspace_id == workspace_id,
                MessageRow.state == MessageState.GENERATED,
            ),
            approved=count(
                MessageRow,
                MessageRow.workspace_id == workspace_id,
                MessageRow.state.in_(_APPROVED),
            ),
            last_active=max(times) if times else None,
            pages_live=count(
                ProofPageRow,
                ProofPageRow.workspace_id == workspace_id,
                ProofPageRow.state == ProofPageState.PUBLISHED,
            ),
        )


class PlatformIssueRepository:
    """Grouped internal issues for the admin notice board. Holds names and counts only."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def record(self, issue: ReplyIssue, now: datetime) -> None:
        row = self._session.scalar(
            select(PlatformIssueRow).where(PlatformIssueRow.issue_key == issue_key(issue))
        )
        if row is None:
            self._session.add(
                PlatformIssueRow(
                    issue_key=issue_key(issue), kind=issue.kind, model=issue.model,
                    step=issue.step, max_tokens=issue.max_tokens,
                    workspace_id=issue.workspace_id, count=1, first_at=now, last_at=now,
                )
            )  # fmt: skip
        else:
            if row.dismissed_at is not None:  # it came back: show it again from a clean count
                row.dismissed_at, row.dismissed_by = None, None
                row.count, row.first_at = 0, now
            row.count += 1
            row.last_at = now
            row.max_tokens = issue.max_tokens
            row.workspace_id = issue.workspace_id
        self._session.flush()

    def open(self, limit: int = 50) -> list[PlatformIssue]:
        rows = self._session.scalars(
            select(PlatformIssueRow)
            .where(PlatformIssueRow.dismissed_at.is_(None))
            .order_by(PlatformIssueRow.last_at.desc())
            .limit(limit)
        ).all()
        return [
            PlatformIssue(
                id=r.id, kind=r.kind, model=r.model, step=r.step, max_tokens=r.max_tokens,
                workspace_id=r.workspace_id, count=r.count, first_at=r.first_at,
                last_at=r.last_at, dismissed_at=r.dismissed_at,
            )
            for r in rows
        ]  # fmt: skip

    def dismiss(self, issue_id: str, by: str, now: datetime) -> bool:
        row = self._session.get(PlatformIssueRow, issue_id)
        if row is None:
            return False
        row.dismissed_at, row.dismissed_by = now, by
        self._session.flush()
        return True


class PlatformUnitOfWork:
    session: Session

    def __init__(
        self, session_factory: sessionmaker[Session], keyring: Keyring | None = None
    ) -> None:
        self._factory = session_factory
        self._keyring = keyring or Keyring({})

    def __enter__(self) -> Self:
        self.session = self._factory()
        self.vendor_keys = VendorKeyRepository(self.session, self._keyring)
        self.directory = DirectoryAdminRepository(self.session)
        self.workspaces = WorkspaceRepository(self.session)
        self.scheduler = SchedulerQueries(self.session)
        self.figures = AdminQueries(self.session)
        self.analytics = AnalyticsRepository(self.session)
        self.audit = AuditRepository(self.session)
        self.activity = UserActivityRepository(self.session)
        self.issues = PlatformIssueRepository(self.session)
        self.plans = PlanAdminRepository(self.session)
        self.settings = PlatformSettingsRepository(self.session)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        try:
            if exc_type is not None:
                self.session.rollback()
        finally:
            self.session.close()

    def commit(self) -> None:
        self.session.commit()


class PlatformUnitOfWorkFactory:
    def __init__(
        self, session_factory: sessionmaker[Session], keyring: Keyring | None = None
    ) -> None:
        self._factory = session_factory
        self._keyring = keyring

    def __call__(self) -> PlatformUnitOfWork:
        return PlatformUnitOfWork(self._factory, self._keyring)
