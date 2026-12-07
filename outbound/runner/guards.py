"""Checks the runner makes before it hands a company to a stage.

They are the same for every stage, so no stage can forget them: suppression always wins, the
country policy is re-read (it may have changed since the gate), and a company that has used up
its budget gets no more paid work. A lead starts research only while the workspace has its
researched part (4 AI credits) available, and goes past qualification only while it has its
reached part (6) available, unless the lead paid that part before (ADR 0045); once started a
step finishes, even if that takes the balance a little below nothing.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from outbound.db.types import utcnow
from outbound.db.uow import UnitOfWork
from outbound.domain.credits import credits_needed, milli
from outbound.domain.entities import Company
from outbound.domain.entitlements import AccessLevel, Quota
from outbound.domain.enums import HoldReason, UsageStep
from outbound.domain.policies import PolicyOutcome
from outbound.domain.words import say
from outbound.metering.budget import BudgetPolicy
from outbound.metering.quota import WAIT_STEP, quota_in
from outbound.stages.base import Stage
from outbound.stages.policy import policy_decision_for


class RefusalKind(StrEnum):
    SUPPRESSED = "suppressed"  # never contact: the domain is on the suppression list
    HOLD = "hold"  # wait for a person
    BUDGET = "budget"
    CREDITS = "credits"  # no AI credits left: wait in place
    ACCESS = "access"  # the workspace may not run now (paused, past its access date, stopped)


@dataclass(frozen=True)
class Refusal:
    kind: RefusalKind
    reason: str
    hold_reason: HoldReason | None = None
    step: UsageStep | None = None  # for CREDITS: the step the lead waits at


class Guards:
    def __init__(
        self, budget: BudgetPolicy | None = None, *, now: Callable[[], datetime] = utcnow
    ) -> None:
        self._budget = budget or BudgetPolicy()
        self._now = now

    def check(self, uow: UnitOfWork, company: Company, stage: Stage) -> Refusal | None:
        workspace = uow.workspace()
        kind = workspace.kind if workspace else None
        if uow.suppressions.is_domain_suppressed(company.domain):
            return Refusal(
                RefusalKind.SUPPRESSED,
                say(
                    kind,
                    f"{company.domain} is on the suppression list",
                    f"{company.domain} is on your do-not-contact list",
                ),
            )

        quota, _ = quota_in(uow, self._now())
        if not quota.engine:
            return Refusal(RefusalKind.ACCESS, _why_not_running(quota))
        # A lead starts research only with its researched part affordable, and goes past
        # qualification only with its reached part affordable; a part it paid before is
        # included, so that work needs nothing (ADR 0045).
        need = credits_needed(stage.name, uow.lead_charges.parts(company.id))
        if need and not quota.has_credits(need):
            return Refusal(
                RefusalKind.CREDITS,
                f"not enough AI credits left until {quota.period_end:%d %b}"
                f" ({need // 1000} needed for "
                + say(kind, "this lead's next step", "this company's next step")
                + ")",
                step=WAIT_STEP.get(stage.name, UsageStep.RESEARCH),
            )

        if stage.guard_policy:
            decision = policy_decision_for(uow, company, stage=stage.name)
            # A country that blocks contact holds the lead rather than suppressing it: a rule
            # can come back into force (a skip revoked, the workspace switch turned back on),
            # and that must never end a lead for good. Only the suppression list does that.
            if decision.outcome is not PolicyOutcome.ALLOW:
                return Refusal(
                    RefusalKind.HOLD,
                    "; ".join(decision.reasons),
                    decision.hold_reason or HoldReason.NEEDS_OPERATOR,
                )

        # The writer quotes the profile, so no message is written until the person confirms it.
        # That is the workspace's to do, not the lead's fault: the lead waits where it is (nothing
        # written, no attempt used) and goes on by itself once the profile is confirmed.
        if (
            getattr(stage, "needs_profile", False)
            and workspace is not None
            and not workspace.sender_profile.get("reviewed_at")
        ):
            return Refusal(
                RefusalKind.ACCESS,
                say(
                    kind,
                    "waiting for the sender profile to be confirmed",
                    "waiting for your profile to be confirmed",
                ),
            )

        ceiling = self._budget.ceiling(uow)
        if ceiling is not None and stage.spends:
            rate = uow.platform_settings.get()[0].credit_value_micro_usd
            spent = uow.calls.spent_on_company(company.id, rate)
            if spent >= milli(ceiling):
                return Refusal(
                    RefusalKind.BUDGET,
                    say(kind, "budget per prospect", "budget per company")
                    + f" used up ({spent / 1000:g} of {ceiling} AI credits)",
                )
        return None


def _why_not_running(quota: Quota) -> str:
    if quota.access is AccessLevel.READ_ONLY:
        return "access has ended"
    if quota.access is AccessLevel.LOCKED:
        return "the workspace is closed"
    return "the engine is paused"
