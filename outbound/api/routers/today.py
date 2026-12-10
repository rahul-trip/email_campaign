"""What the desk (Today) shows beyond the lists: what happened while a person was away, a feed of
what was done for each lead, and the outcomes recorded this week. Counts come from the database;
nothing here is an average or a guess."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from outbound.api.deps import Services, require, services
from outbound.api.errors import ApiError
from outbound.api.schemas import (
    AwayHeldOut,
    AwayOut,
    FeedOut,
    OutcomeRecentOut,
    OutcomesWeekOut,
)
from outbound.db.types import utcnow
from outbound.domain.permissions import Permission as P

router = APIRouter(prefix="/api", tags=["today"])

MAX_AWAY = timedelta(days=30)


def _aware_utc(moment: datetime | None) -> datetime | None:
    """A time with no zone is UTC: the database compares only times that carry one."""
    if moment is not None and moment.tzinfo is None:
        return moment.replace(tzinfo=UTC)
    return moment


@router.get("/today/away", response_model=AwayOut, dependencies=[Depends(require(P.REPORTS_READ))])
def away(svc: Annotated[Services, Depends(services)], since: datetime | None = None) -> AwayOut:
    """What the engine did since ``since`` (the last 24 hours when left out; never more than 30
    days back), counted from the history. The server keeps no "last visit": the app sends it."""
    now = utcnow()
    moment = _aware_utc(since)
    if moment is None or moment > now:
        moment = now - timedelta(hours=24)
    moment = max(moment, now - MAX_AWAY)
    report = svc.reports.away(moment)
    return AwayOut(
        since=report.since,
        read=report.read,
        worth_your_time=report.worth_your_time,
        written=report.written,
        held=[AwayHeldOut(reason=h.reason, count=h.count) for h in report.held],
        paused=report.paused,
    )


@router.get(
    "/activity/feed", response_model=list[FeedOut], dependencies=[Depends(require(P.LEADS_READ))]
)
def feed(
    svc: Annotated[Services, Depends(services)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    before: datetime | None = None,
) -> list[FeedOut]:
    """The newest things done for the workspace's leads, newest first; ``before`` pages back."""
    return [
        FeedOut(
            at=line.at,
            action=line.action,
            company_id=line.company_id,
            company_name=line.company_name,
            why_url=f"/leads/{line.company_id}#journey",
            fix=line.fix,
        )
        for line in svc.reports.feed(limit, _aware_utc(before))
    ]


@router.get(
    "/reports/outcomes",
    response_model=OutcomesWeekOut,
    dependencies=[Depends(require(P.REPORTS_READ))],
)
def outcomes(
    svc: Annotated[Services, Depends(services)], days: Annotated[int, Query(ge=1, le=90)] = 7
) -> OutcomesWeekOut:
    """What a job seeker recorded came of their companies in the last ``days`` days, by kind.
    Their own record; the engine never reads it."""
    if not svc.seeker.job_seeker():
        raise ApiError(409, "not_job_seeker", "This is only for a job-seeker workspace.")
    week = svc.reports.week_outcomes(days)
    return OutcomesWeekOut(
        days=week.days,
        counts=week.counts,
        recent=[
            OutcomeRecentOut(company_id=i, name=n, outcome=o, at=a) for i, n, o, a in week.recent
        ],
    )
