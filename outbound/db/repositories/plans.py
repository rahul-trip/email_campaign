"""Plans, overrides, credit grants and usage (Phase 6d).

Two views of the same tables. ``UsageRepository`` is the workspace's own (tenant unit of work):
it reads the plan, overrides and grants, adds up the AI credits this period's calls used
(``provider_calls.credits_milli``), and writes one thing, an activity count (``usage_events``).
``PlanAdminRepository`` is the platform's (platform unit of work): it changes the plan,
overrides, grants and access date of any workspace. The database enforces the split: the app
role may only read the first three tables.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from outbound.db.errors import ConcurrencyConflict, NotFound
from outbound.db.models import (
    CreditGrantRow,
    EntitlementOverrideRow,
    LeadChargeRow,
    PlatformSettingsRow,
    ProviderCallRow,
    UsageEventRow,
    WorkspacePlanRow,
)
from outbound.db.repositories.base import ScopedRepository
from outbound.db.types import utcnow
from outbound.domain.credits import CreditGroup
from outbound.domain.entitlements import Grant, Override, PlanAssignment
from outbound.domain.enums import LeadChargePart, UsageStep
from outbound.domain.platform_settings import PlatformSettings, from_json, to_json

SETTINGS_ID = "platform"
WORKER_ID = "worker"  # a second row: the worker's heartbeat, apart from the versioned settings
DIRECTORY_SYNC_ID = "directory_sync"  # a third: syncs asked for, the last one, how far each went


@dataclass(frozen=True)
class CreditBreakdown:
    group: CreditGroup
    credits_milli: int
    leads: int  # leads in the group (0 for per-call charges)


def _call_credits(session: Session, workspace_id: str, start: datetime, end: datetime) -> int:
    """Per-call credits in ``[start, end)``: only calls from before ADR 0045 carry any."""
    stmt = select(func.coalesce(func.sum(ProviderCallRow.credits_milli), 0)).where(
        ProviderCallRow.workspace_id == workspace_id,
        ProviderCallRow.created_at >= start,
        ProviderCallRow.created_at < end,
    )
    return int(session.scalar(stmt) or 0)


def _credits_used(session: Session, workspace_id: str, start: datetime, end: datetime) -> int:
    stmt = select(func.coalesce(func.sum(LeadChargeRow.credits_milli), 0)).where(
        LeadChargeRow.workspace_id == workspace_id,
        LeadChargeRow.created_at >= start,
        LeadChargeRow.created_at < end,
    )
    return int(session.scalar(stmt) or 0) + _call_credits(session, workspace_id, start, end)


def _assignment(row: WorkspacePlanRow) -> PlanAssignment:
    return PlanAssignment(row.plan_code, row.started_at, row.access_until, row.note)


def _override(row: EntitlementOverrideRow) -> Override:
    return Override(
        key=row.key,
        value=(row.value or {}).get("value"),
        created_at=row.created_at,
        expires_at=row.expires_at,
        revoked_at=row.revoked_at,
        note=row.note,
        id=row.id,
    )


def _grant(row: CreditGrantRow) -> Grant:
    return Grant(
        step=row.step,
        amount=row.amount,
        created_at=row.created_at,
        expires_at=row.expires_at,
        revoked_at=row.revoked_at,
        note=row.note,
        id=row.id,
    )


class PlatformSettingsRepository:
    """The one settings row. Every role may read it; only the platform role may write it."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self) -> tuple[PlatformSettings, int]:
        """The settings and their version (0 when nothing was ever saved: the defaults)."""
        row = self._session.get(PlatformSettingsRow, SETTINGS_ID)
        if row is None:
            return PlatformSettings(), 0
        return from_json(row.data or {}), row.version

    def save(self, settings: PlatformSettings, *, expected_version: int) -> int:
        """Replace the settings if nobody saved since ``expected_version`` was read."""
        row = self._session.get(PlatformSettingsRow, SETTINGS_ID)
        if row is None:
            if expected_version != 0:
                raise ConcurrencyConflict("the settings changed since they were read")
            self._session.add(
                PlatformSettingsRow(id=SETTINGS_ID, data=to_json(settings), version=1)
            )
            self._session.flush()
            return 1
        if row.version != expected_version:
            raise ConcurrencyConflict("the settings changed since they were read")
        row.data = to_json(settings)
        row.version += 1
        row.updated_at = utcnow()
        self._session.flush()
        return row.version

    def beat_worker(self, status: dict[str, Any]) -> None:
        """Record that the worker is alive, with what it is doing. Its own row, so it never
        changes the settings' version (an admin's save would otherwise conflict with it)."""
        row = self._session.get(PlatformSettingsRow, WORKER_ID)
        if row is None:
            self._session.add(PlatformSettingsRow(id=WORKER_ID, data=status, version=1))
        else:
            row.data = status
            row.updated_at = utcnow()
        self._session.flush()

    def directory_sync(self) -> dict[str, Any]:
        """The directory sync's state (ADR 0056): what staff asked for, the last run, and how
        far each workspace was synced. Empty when no sync was ever asked for."""
        row = self._session.get(PlatformSettingsRow, DIRECTORY_SYNC_ID)
        return dict(row.data or {}) if row else {}

    def save_directory_sync(self, state: dict[str, Any]) -> None:
        row = self._session.get(PlatformSettingsRow, DIRECTORY_SYNC_ID)
        if row is None:
            self._session.add(PlatformSettingsRow(id=DIRECTORY_SYNC_ID, data=state, version=1))
        else:
            row.data = dict(state)  # a new dict, so the change is saved
            row.updated_at = utcnow()
        self._session.flush()

    def worker_beat(self) -> tuple[dict[str, Any], datetime] | None:
        """The worker's last status and when it was written; None if it never reported."""
        row = self._session.get(PlatformSettingsRow, WORKER_ID)
        return (dict(row.data or {}), row.updated_at) if row else None


class UsageRepository(ScopedRepository):
    """A workspace's plan, overrides, grants and use. Writes only activity counts."""

    def assignment(self) -> PlanAssignment | None:
        stmt = select(WorkspacePlanRow).where(WorkspacePlanRow.workspace_id == self._workspace_id)
        row = self._session.scalars(stmt).one_or_none()
        return _assignment(row) if row else None

    def overrides(self) -> list[Override]:
        stmt = (
            select(EntitlementOverrideRow)
            .where(EntitlementOverrideRow.workspace_id == self._workspace_id)
            .order_by(EntitlementOverrideRow.created_at)
        )
        return [_override(r) for r in self._session.scalars(stmt)]

    def grants(self) -> list[Grant]:
        stmt = (
            select(CreditGrantRow)
            .where(CreditGrantRow.workspace_id == self._workspace_id)
            .order_by(CreditGrantRow.created_at)
        )
        return [_grant(r) for r in self._session.scalars(stmt)]

    def credits_used(self, start: datetime, end: datetime) -> int:
        """AI credits (thousandths) this workspace used in ``[start, end)``: its leads' charges,
        plus the per-call credits of calls made before ADR 0045."""
        return _credits_used(self._session, self._workspace_id, start, end)

    def credit_breakdown(self, start: datetime, end: datetime) -> list[CreditBreakdown]:
        """Where ``credits_used`` for the same period went, in groups that add up to it exactly:
        leads reached (their charges in the period), leads researched but not reached, and
        earlier per-call charges. Groups with nothing are left out."""
        stmt = select(
            LeadChargeRow.company_id, LeadChargeRow.part, LeadChargeRow.credits_milli
        ).where(
            LeadChargeRow.workspace_id == self._workspace_id,
            LeadChargeRow.created_at >= start,
            LeadChargeRow.created_at < end,
        )
        by_lead: dict[str, tuple[bool, int]] = {}
        for company_id, part, credits in self._session.execute(stmt):
            reached, total = by_lead.get(company_id, (False, 0))
            by_lead[company_id] = (reached or part is LeadChargePart.REACHED, total + int(credits))
        groups = [
            CreditBreakdown(
                CreditGroup.REACHED,
                sum(t for r, t in by_lead.values() if r),
                sum(1 for r, _ in by_lead.values() if r),
            ),
            CreditBreakdown(
                CreditGroup.RESEARCHED,
                sum(t for r, t in by_lead.values() if not r),
                sum(1 for r, _ in by_lead.values() if not r),
            ),
            CreditBreakdown(
                CreditGroup.PER_CALL,
                _call_credits(self._session, self._workspace_id, start, end),
                0,
            ),
        ]
        return [g for g in groups if g.credits_milli]

    def charged(self, step: UsageStep, company_id: str) -> bool:
        stmt = select(func.count()).where(
            UsageEventRow.workspace_id == self._workspace_id,
            UsageEventRow.step == step,
            UsageEventRow.company_id == company_id,
        )
        return bool(self._session.scalar(stmt))

    def charge(self, step: UsageStep, company_id: str) -> bool:
        """Count ``step`` done on a lead, for reports. False if it was counted already (a retry,
        a rerun or "research again"). ``rewrite`` is counted every time. Credits are not
        charged here: every call charges its own (``Meter.record``)."""
        try:
            with self._session.begin_nested():
                self._session.add(
                    UsageEventRow(workspace_id=self._workspace_id, step=step, company_id=company_id)
                )
        except IntegrityError:
            return False
        return True


class PlanAdminRepository:
    """The platform's side: any workspace's plan, overrides, grants and access date."""

    def __init__(self, session: Session) -> None:
        self._session = session

    # reads
    def assignment(self, workspace_id: str) -> PlanAssignment | None:
        row = self._plan_row(workspace_id)
        return _assignment(row) if row else None

    def overrides(self, workspace_id: str) -> list[Override]:
        stmt = (
            select(EntitlementOverrideRow)
            .where(EntitlementOverrideRow.workspace_id == workspace_id)
            .order_by(EntitlementOverrideRow.created_at)
        )
        return [_override(r) for r in self._session.scalars(stmt)]

    def grants(self, workspace_id: str) -> list[Grant]:
        stmt = (
            select(CreditGrantRow)
            .where(CreditGrantRow.workspace_id == workspace_id)
            .order_by(CreditGrantRow.created_at)
        )
        return [_grant(r) for r in self._session.scalars(stmt)]

    def credits_used(self, workspace_id: str, start: datetime, end: datetime) -> int:
        """AI credits (thousandths) a workspace used in ``[start, end)``: lead charges plus
        earlier per-call credits."""
        return _credits_used(self._session, workspace_id, start, end)

    # the same reads for every workspace at once (the admin console's list, no N+1)
    def all_assignments(self) -> dict[str, PlanAssignment]:
        return {
            r.workspace_id: _assignment(r) for r in self._session.scalars(select(WorkspacePlanRow))
        }

    def all_overrides(self) -> dict[str, list[Override]]:
        found: dict[str, list[Override]] = {}
        stmt = select(EntitlementOverrideRow).order_by(EntitlementOverrideRow.created_at)
        for r in self._session.scalars(stmt):
            found.setdefault(r.workspace_id, []).append(_override(r))
        return found

    def all_grants(self) -> dict[str, list[Grant]]:
        found: dict[str, list[Grant]] = {}
        for r in self._session.scalars(select(CreditGrantRow).order_by(CreditGrantRow.created_at)):
            found.setdefault(r.workspace_id, []).append(_grant(r))
        return found

    def credits_used_many(self, windows: dict[str, tuple[datetime, datetime]]) -> dict[str, int]:
        """``credits_used`` for each workspace's own ``[start, end)``, two queries in all."""
        used = dict.fromkeys(windows, 0)
        if not windows:
            return used
        for table in (LeadChargeRow, ProviderCallRow):
            within = or_(
                *(
                    and_(table.workspace_id == w, table.created_at >= s, table.created_at < e)
                    for w, (s, e) in windows.items()
                )
            )
            stmt = (
                select(table.workspace_id, func.coalesce(func.sum(table.credits_milli), 0))
                .where(within)
                .group_by(table.workspace_id)
            )
            for workspace_id, total in self._session.execute(stmt):
                used[workspace_id] += int(total or 0)
        return used

    # writes
    def set_plan(
        self,
        workspace_id: str,
        plan_code: str,
        *,
        started_at: datetime | None = None,
        access_until: datetime | None = None,
        note: str = "",
    ) -> PlanAssignment:
        """Put the workspace on a plan. Changing plan keeps the period anchor and the access
        date unless new ones are given."""
        row = self._plan_row(workspace_id)
        if row is None:
            row = WorkspacePlanRow(
                workspace_id=workspace_id,
                plan_code=plan_code,
                started_at=started_at or utcnow(),
                access_until=access_until,
                note=note,
            )
            self._session.add(row)
        else:
            row.plan_code = plan_code
            if started_at is not None:
                row.started_at = started_at
            if access_until is not None:
                row.access_until = access_until
            if note:
                row.note = note
        self._session.flush()
        return _assignment(row)

    def set_access_until(self, workspace_id: str, until: datetime | None) -> PlanAssignment:
        row = self._plan_row(workspace_id)
        if row is None:
            raise NotFound(f"plan of workspace {workspace_id}")
        row.access_until = until
        self._session.flush()
        return _assignment(row)

    def add_override(
        self,
        workspace_id: str,
        key: str,
        value: int | bool | None,
        *,
        expires_at: datetime | None = None,
        note: str = "",
        set_by: str | None = None,
    ) -> Override:
        row = EntitlementOverrideRow(
            workspace_id=workspace_id, key=key, value={"value": value},
            expires_at=expires_at, note=note, set_by=set_by,
        )  # fmt: skip
        self._session.add(row)
        self._session.flush()
        return _override(row)

    def revoke_override(self, workspace_id: str, override_id: str) -> Override:
        row = self._session.get(EntitlementOverrideRow, override_id)
        if row is None or row.workspace_id != workspace_id:
            raise NotFound(f"override {override_id}")
        row.revoked_at = row.revoked_at or utcnow()
        self._session.flush()
        return _override(row)

    def add_grant(
        self,
        workspace_id: str,
        amount: int,
        *,
        expires_at: datetime | None = None,
        note: str = "",
        granted_by: str | None = None,
    ) -> Grant:
        row = CreditGrantRow(
            workspace_id=workspace_id, step=None, amount=amount,
            expires_at=expires_at, note=note, granted_by=granted_by,
        )  # fmt: skip
        self._session.add(row)
        self._session.flush()
        return _grant(row)

    def revoke_grant(self, workspace_id: str, grant_id: str) -> Grant:
        row = self._session.get(CreditGrantRow, grant_id)
        if row is None or row.workspace_id != workspace_id:
            raise NotFound(f"grant {grant_id}")
        row.revoked_at = row.revoked_at or utcnow()
        self._session.flush()
        return _grant(row)

    def _plan_row(self, workspace_id: str) -> WorkspacePlanRow | None:
        stmt = select(WorkspacePlanRow).where(WorkspacePlanRow.workspace_id == workspace_id)
        return self._session.scalars(stmt).one_or_none()


__all__ = ["SETTINGS_ID", "PlanAdminRepository", "PlatformSettingsRepository", "UsageRepository"]
