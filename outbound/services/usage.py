"""A workspace's plan and AI credits, as the Plan & usage page shows it (Phase 6d)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from outbound.db.identity import IdentityUnitOfWorkFactory
from outbound.db.repositories.plans import CreditBreakdown
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.activity import CREDITS_REQUESTED
from outbound.domain.entitlements import Grant, Quota
from outbound.domain.enums import ActivityCategory
from outbound.domain.errors import InvalidInput
from outbound.services.activity import ActivityRecorder
from outbound.services.quota import QuotaService
from outbound.services.resume import ResumeService


@dataclass(frozen=True)
class UsageReport:
    quota: Quota
    grants: list[Grant]
    waiting_by_step: dict[str, int]
    waiting_rows: int
    announcement: str
    requested_at: datetime | None  # the latest "ask for more credits" still open
    # Where this period's credits went; read with the quota, so the groups add up to its Used.
    breakdown: list[CreditBreakdown] = field(default_factory=list)


class UsageService:
    def __init__(
        self,
        uow_factory: UnitOfWorkFactory,
        identity: IdentityUnitOfWorkFactory,
        workspace_id: str,
        quota: QuotaService,
        resume: ResumeService,
    ) -> None:
        self._uow = uow_factory
        self._identity = identity
        self._workspace_id = workspace_id
        self._quota = quota
        self._resume = resume

    def report(self) -> UsageReport:
        with self._uow(self._workspace_id) as uow:
            quota, settings = self._quota.read(uow)
            grants = uow.usage.grants()
            breakdown = uow.usage.credit_breakdown(quota.period_start, quota.period_end)
            by_step, rows = self._resume.waiting_in(uow)
        return UsageReport(
            quota, grants, dict(by_step), rows, settings.announcement, None, breakdown
        )

    def request_credits(self, user_id: str, amount: int | None, note: str) -> None:
        """Ask the platform's admins for more AI credits. Recorded in the audit log, where the
        admin console's Overview finds it until it is answered."""
        text = " ".join(note.split())[:500]
        if not amount and not text:
            raise InvalidInput("say how many AI credits you need, or write a short note")
        with self._identity() as ids:
            ids.audit.record(
                "credits_requested",
                actor_user_id=user_id,
                workspace_id=self._workspace_id,
                target_type="workspace",
                target_id=self._workspace_id,
                note=text,
                data={"amount": amount},
            )
            ids.commit()
        ActivityRecorder(self._identity).record(
            CREDITS_REQUESTED, ActivityCategory.BILLING, user_id=user_id,
            workspace_id=self._workspace_id, properties={"amount": amount},
        )  # fmt: skip
