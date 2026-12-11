"""Plan, use and AI credits (Phase 6d), and letting waiting work continue."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from outbound.api.deps import Services, Tenant, record_activity, require, services
from outbound.api.disclosure import is_staff
from outbound.api.schemas import (
    CreditGroupOut,
    CreditsOut,
    GrantOut,
    LeadPriceOut,
    RequestCreditsIn,
    ResumedOut,
    UsageOut,
)
from outbound.domain import activity as act
from outbound.domain.credits import lead_price
from outbound.domain.enums import ActivityCategory, ConversationKind
from outbound.domain.permissions import Permission as P
from outbound.logging import get_logger

log = get_logger(__name__)
router = APIRouter(prefix="/api", tags=["usage"])
Svc = Annotated[Services, Depends(services)]
WORK = [Depends(require(P.LEADS_WRITE))]


@router.get("/usage", response_model=UsageOut, dependencies=[Depends(require(P.LEADS_READ))])
def usage(svc: Svc) -> UsageOut:
    report = svc.usage.report()
    quota = report.quota
    researched, reached, total = lead_price()
    return UsageOut(
        plan_code=quota.plan.code,
        plan_name=quota.plan.name,
        period_start=quota.period_start,
        period_end=quota.period_end,
        access=quota.access.value,
        access_until=quota.access_until,
        engine=quota.engine,
        credits=CreditsOut(
            monthly=quota.credits.monthly,
            granted=quota.credits.granted,
            allowance=quota.credits.allowance,
            used_milli=quota.credits.used_milli,
            remaining_milli=quota.credits.remaining_milli,
        ),
        grants=[
            GrantOut(
                id=g.id, step=g.step.value if g.step else None, amount=g.amount,
                created_at=g.created_at,
                expires_at=g.expires_at, revoked_at=g.revoked_at, note=g.note,
            )
            for g in report.grants
        ],
        waiting_leads=report.waiting_by_step,
        waiting_rows=report.waiting_rows,
        seats=quota.entitlements.seats,
        mailboxes=quota.entitlements.mailboxes,
        active_campaigns=quota.entitlements.active_campaigns,
        # The directory is not the customer's to know of (ADR 0057).
        features=sorted(
            f for f in quota.entitlements.features if f != "directory_bypass" or is_staff(svc)
        ),
        announcement=report.announcement,
        lead_price=LeadPriceOut(researched=researched, reached=reached, total=total),
        breakdown=[
            CreditGroupOut(group=g.group.value, credits_milli=g.credits_milli, leads=g.leads)
            for g in report.breakdown
        ],
    )  # fmt: skip


@router.post("/usage/request-credits", status_code=202)
def request_credits(
    # A read permission: asking for more must work when access has ended and writes are refused.
    body: RequestCreditsIn,
    ctx: Annotated[Tenant, Depends(require(P.LEADS_READ))],
    svc: Svc,
    request: Request,
) -> dict[str, str]:
    svc.usage.request_credits(ctx.user.user.id, body.amount, body.note)
    # The same ask as a conversation on the notice board; the notices job already tells staff.
    try:
        request.app.state.conversations.send_request(
            ctx.user.user.id, ctx.workspace_id, ConversationKind.CREDITS,
            text=body.note, credits=body.amount, alert=False,
        )  # fmt: skip
    except Exception:
        log.warning("credit_request_conversation_failed", exc_info=True)
    return {"detail": "Your request was sent to the team."}


@router.post("/companies/resume", response_model=ResumedOut, dependencies=WORK)
def resume_all(ctx: Annotated[Tenant, Depends(require(P.LEADS_WRITE))], svc: Svc) -> ResumedOut:
    """Let every waiting lead and row continue, as far as the credits go."""
    released = svc.resume.release_all(actor=ctx.actor)
    record_activity(
        svc, act.LEADS_RESUMED, ActivityCategory.DISCOVERY, count=released.leads + released.rows
    )
    return ResumedOut(leads=released.leads, rows=released.rows)


@router.post("/companies/{company_id}/resume", response_model=ResumedOut)
def resume_one(
    company_id: str, ctx: Annotated[Tenant, Depends(require(P.LEADS_WRITE))], svc: Svc
) -> ResumedOut:
    svc.resume.resume_lead(company_id, actor=ctx.actor)
    record_activity(svc, act.LEADS_RESUMED, ActivityCategory.DISCOVERY, count=1)
    return ResumedOut(leads=1, rows=0)


@router.post("/targets/resume", response_model=ResumedOut)
def resume_rows(ctx: Annotated[Tenant, Depends(require(P.LEADS_WRITE))], svc: Svc) -> ResumedOut:
    """Add the manual rows that waited for credits."""
    rows = svc.intake.release_waiting(actor=ctx.actor)
    record_activity(svc, act.LEADS_RESUMED, ActivityCategory.DISCOVERY, count=rows)
    return ResumedOut(leads=0, rows=rows)
