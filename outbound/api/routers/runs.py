from __future__ import annotations

from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from outbound.api.deps import Services, Tenant, record_activity, record_audit, require, services
from outbound.api.disclosure import (
    candidate_out,
    cost_visible,
    funnel_visible,
    is_staff,
    plan_visible,
)
from outbound.api.errors import ApiError
from outbound.api.schemas import (
    AutoDiscoveryOut,
    CandidateOut,
    CostOut,
    DailyOut,
    DayOut,
    DiscoveryPlanOut,
    DiscoverySearchOut,
    EngineOut,
    FitBandOut,
    FitOut,
    FunnelOut,
    OutcomeCountsOut,
    PlannedSourceOut,
    PromoteIn,
    QualityOut,
    RunCallOut,
    RunExplanationOut,
    RunIn,
    RunLeadOut,
    RunOut,
    RunScreeningOut,
    SearchReasonOut,
    SourceYieldOut,
    StatusOut,
    VendorErrorsOut,
    WritingQualityOut,
    writing_quality,
)
from outbound.db.types import utcnow
from outbound.domain import activity as act
from outbound.domain.discovery import YIELD_DAYS, run_places
from outbound.domain.enums import ActivityCategory, CandidateVerdict
from outbound.domain.errors import InvalidInput
from outbound.domain.permissions import Permission as P
from outbound.domain.vendor_words import neutral_words
from outbound.services.engine import EngineError, EngineState
from outbound.services.reports import review_streak
from outbound.services.runs import RunRequest

router = APIRouter(prefix="/api", tags=["runs"])

UNCONFIRMED = "Confirm your profile first: every note is written from it."


@router.post(
    "/runs", response_model=RunOut, status_code=202, dependencies=[Depends(require(P.RUNS_WRITE))]
)
def start_run(body: RunIn, svc: Annotated[Services, Depends(services)]) -> RunOut:
    """Queue a run; the worker process picks it up. The API never runs the pipeline itself."""
    if svc.settings.is_job_seeker() and not svc.settings.sender_profile().get("reviewed_at"):
        raise ApiError(409, "profile_not_confirmed", UNCONFIRMED)
    if body.skip_directory and not svc.quota.quota().entitlements.has("directory_bypass"):
        raise InvalidInput("your plan does not include skipping the shared directory")
    request = RunRequest(
        limit=body.limit,
        only=tuple(body.only),
        mode=body.mode,
        discover=body.discover,
        campaign=body.campaign,
        skip_directory=body.skip_directory,
        places=run_places(body.places),
    )
    run = svc.runs.queue(request)
    record_activity(
        svc, act.RUN_STARTED, ActivityCategory.DISCOVERY,
        mode=body.mode, limit=body.limit, discover=body.discover,
    )  # fmt: skip
    return RunOut.model_validate(run)


def _engine(state: EngineState) -> EngineOut:
    return EngineOut(
        running=state.running, stopped_by=state.stopped_by, stopped_at=state.stopped_at
    )


@router.get("/engine", response_model=EngineOut, dependencies=[Depends(require(P.RUNS_READ))])
def engine(svc: Annotated[Services, Depends(services)]) -> EngineOut:
    """Whether the engine does the workspace's work by itself, or who stopped it."""
    return _engine(svc.engine.state())


@router.post("/engine/stop", response_model=EngineOut)
def stop_engine(
    ctx: Annotated[Tenant, Depends(require(P.SETTINGS_WRITE))],
    svc: Annotated[Services, Depends(services)],
) -> EngineOut:
    """Stop the automatic work: no lead work, retries or discovery until started again. Runs a
    person starts still run, and the mailbox upkeep goes on."""
    state = svc.engine.stop(ctx.user.user.id)
    record_activity(svc, act.ENGINE_TOGGLED, ActivityCategory.DISCOVERY, running=False)
    record_audit(svc, "engine_stopped")
    return _engine(state)


@router.post("/engine/start", response_model=EngineOut)
def start_engine(
    ctx: Annotated[Tenant, Depends(require(P.SETTINGS_WRITE))],
    svc: Annotated[Services, Depends(services)],
) -> EngineOut:
    """Start the automatic work again; refused while Outbound's staff hold it stopped."""
    try:
        state = svc.engine.start(ctx.user.user.id)
    except EngineError as error:
        raise ApiError(error.status, error.code, error.detail) from None
    record_activity(svc, act.ENGINE_TOGGLED, ActivityCategory.DISCOVERY, running=True)
    record_audit(svc, "engine_started")
    return _engine(state)


@router.get(
    "/runs/auto-discovery",
    response_model=AutoDiscoveryOut,
    dependencies=[Depends(require(P.RUNS_READ))],
)
def auto_discovery(svc: Annotated[Services, Depends(services)]) -> AutoDiscoveryOut:
    """Whether the worker will search for new companies by itself, and when, or why not."""
    return AutoDiscoveryOut.model_validate(svc.discovery.state())


@router.get(
    "/runs/plan", response_model=DiscoveryPlanOut, dependencies=[Depends(require(P.RUNS_READ))]
)
def discovery_plan(
    svc: Annotated[Services, Depends(services)],
    places: Annotated[list[str] | None, Query(max_length=8)] = None,
) -> DiscoveryPlanOut:
    """Which sources the next discovery run would ask for the active campaign, and why the
    others would be skipped; for the ``places`` a person is choosing for the run, else the
    brief's own. Nothing is searched; a source whose key is missing is skipped only when the
    run starts."""
    plan = svc.reports.discovery_plan(run_places(places or []))
    return plan_visible(svc, DiscoveryPlanOut(
        campaign=plan.campaign,
        sources=[
            PlannedSourceOut(
                source=p.source, suited=p.suited, why_not=p.why_not, share=p.share,
                found=p.record.found if p.record else None,
                qualified=p.record.qualified if p.record else None,
                rate=round(p.record.rate, 3) if p.record else None,
            )
            for p in plan.sources
        ],
        places=plan.places,
        looking_in=plan.looking_in,
    ))  # fmt: skip


@router.get("/runs", response_model=list[RunOut], dependencies=[Depends(require(P.RUNS_READ))])
def recent_runs(svc: Annotated[Services, Depends(services)]) -> list[RunOut]:
    return [RunOut.model_validate(r) for r in svc.runs.recent()]


@router.get("/runs/{run_id}", response_model=RunOut, dependencies=[Depends(require(P.RUNS_READ))])
def run(run_id: str, svc: Annotated[Services, Depends(services)]) -> RunOut:
    charged = svc.runs.charges(run_id)
    return RunOut.model_validate(svc.runs.get(run_id)).model_copy(
        update={"leads_reached": charged.reached, "leads_researched": charged.researched}
    )


@router.get(
    "/runs/{run_id}/screening",
    response_model=RunScreeningOut,
    dependencies=[Depends(require(P.RUNS_READ))],
)
def run_screening(run_id: str, svc: Annotated[Services, Depends(services)]) -> RunScreeningOut:
    """Job seekers: how many companies a discovery run screened and why the rest did not become
    leads, so an empty search can say so. A seller's workspace answers 409."""
    if not svc.settings.is_job_seeker():
        raise ApiError(409, "not_job_seeker", "This is only for a job-seeker workspace.")
    found = svc.candidates.for_run(run_id)
    reasons = {
        CandidateVerdict.REJECTED: "not_a_fit",
        CandidateVerdict.ALREADY_LEAD: "already_known",
        CandidateVerdict.UNRESOLVED: "no_website",
        CandidateVerdict.OVER_LIMIT: "over_limit",
        CandidateVerdict.UNSCREENED: "not_judged",
    }
    left_out = dict.fromkeys(reasons.values(), 0)
    for c in found:
        if c.verdict in reasons:
            left_out[reasons[c.verdict]] += 1
    return RunScreeningOut(looked_at=len(found), left_out=left_out)


@router.get(
    "/runs/{run_id}/explanation",
    response_model=RunExplanationOut,
    dependencies=[Depends(require(P.RUNS_READ))],
)
def run_explanation(run_id: str, svc: Annotated[Services, Depends(services)]) -> RunExplanationOut:
    """Sellers: why a search added few or no companies, in the likely reasons (ICP too narrow,
    nothing in the region or sources, all already contacted). Worked out from the run's stored
    candidates, nothing new is read. A job seeker's workspace answers 409 (it has
    ``/screening``)."""
    if svc.settings.is_job_seeker():
        raise ApiError(409, "not_seller", "This is only for a seller workspace.")
    found = svc.candidates.for_run(run_id)
    tally = dict.fromkeys(CandidateVerdict, 0)
    for c in found:
        tally[c.verdict] += 1
    left_out = {
        "not_a_fit": tally[CandidateVerdict.REJECTED],
        "already_known": tally[CandidateVerdict.ALREADY_LEAD],
        "no_website": tally[CandidateVerdict.UNRESOLVED],
        "over_limit": tally[CandidateVerdict.OVER_LIMIT],
        "not_judged": tally[CandidateVerdict.UNSCREENED],
    }
    added = tally[CandidateVerdict.ACCEPTED]
    reasons: list[SearchReasonOut] = []
    if not found:
        reasons.append(
            SearchReasonOut(
                code="none_in_region",
                text="No companies turned up in your regions or sources. Widen the regions or "
                "add sources, then search again.",
            )
        )
    elif not added:
        known, rejected = left_out["already_known"], left_out["not_a_fit"]
        if known == len(found):
            reasons.append(
                SearchReasonOut(
                    code="all_contacted",
                    count=known,
                    text="Every company it found is already in your list.",
                )
            )
        elif rejected * 2 >= len(found):
            reasons.append(
                SearchReasonOut(
                    code="too_narrow",
                    count=rejected,
                    text=f"{rejected} did not fit your ideal customer. It may be too narrow: "
                    "loosen a must-have or a rule-out and search again.",
                )
            )
        else:
            if known:
                reasons.append(
                    SearchReasonOut(
                        code="all_contacted",
                        count=known,
                        text=f"{known} were already in your list.",
                    )
                )
            if rejected:
                reasons.append(
                    SearchReasonOut(
                        code="too_narrow",
                        count=rejected,
                        text=f"{rejected} did not fit your ideal customer.",
                    )
                )
        if left_out["over_limit"]:
            reasons.append(
                SearchReasonOut(
                    code="over_limit",
                    count=left_out["over_limit"],
                    text=f"{left_out['over_limit']} fit but were over this search's limit.",
                )
            )
        if left_out["not_judged"]:
            reasons.append(
                SearchReasonOut(
                    code="not_judged",
                    count=left_out["not_judged"],
                    text=f"{left_out['not_judged']} could not be judged yet; a later search will.",
                )
            )
    return RunExplanationOut(looked_at=len(found), added=added, left_out=left_out, reasons=reasons)


@router.get(
    "/runs/{run_id}/leads",
    response_model=list[RunLeadOut],
    dependencies=[Depends(require(P.RUNS_READ))],
)
def run_leads(run_id: str, svc: Annotated[Services, Depends(services)]) -> list[RunLeadOut]:
    """Every lead the run moved, held, failed or deferred, each with its steps."""
    found = [RunLeadOut.model_validate(lead) for lead in svc.runs.leads(run_id)]
    if not is_staff(svc):  # no vendor or source in a step's words (ADR 0057)
        for lead in found:
            for step in lead.steps:
                step.detail = neutral_words(step.detail) if step.detail else step.detail
    return found


@router.get(
    "/runs/{run_id}/calls",
    response_model=list[RunCallOut],
    dependencies=[Depends(require(P.RUNS_READ))],
)
def run_calls(run_id: str, svc: Annotated[Services, Depends(services)]) -> list[RunCallOut]:
    """What the run asked of each vendor and what it cost, costliest first."""
    found = [RunCallOut.model_validate(c) for c in svc.runs.calls(run_id)]
    return found if is_staff(svc) else []


@router.get(
    "/runs/{run_id}/searches",
    response_model=list[DiscoverySearchOut],
    dependencies=[Depends(require(P.RUNS_READ))],
)
def run_searches(
    run_id: str, svc: Annotated[Services, Depends(services)]
) -> list[DiscoverySearchOut]:
    """The searches a run made to find new companies, and what each found."""
    found = [DiscoverySearchOut.model_validate(x) for x in svc.runs.searches(run_id)]
    return found if is_staff(svc) else []


@router.get(
    "/runs/{run_id}/candidates",
    response_model=list[CandidateOut],
    dependencies=[Depends(require(P.RUNS_READ))],
)
def run_candidates(run_id: str, svc: Annotated[Services, Depends(services)]) -> list[CandidateOut]:
    """Every company the run found, best ranked first, with what it decided about each and,
    for one added as a lead, where that lead stands now and its fit after research."""
    found = svc.candidates.for_run(run_id)
    leads = svc.candidates.leads_of(found)
    out = []
    for candidate in found:
        row = candidate_out(svc, candidate)
        lead = leads.get(candidate.company_id or "")
        if lead is not None:
            row.lead_status, row.lead_fit = lead.status, lead.fit_score
        out.append(row)
    return out


@router.post(
    "/candidates/{candidate_id}/promote",
    response_model=CandidateOut,
    dependencies=[Depends(require(P.LEADS_WRITE))],
)
def promote_candidate(
    candidate_id: str, body: PromoteIn, svc: Annotated[Services, Depends(services)]
) -> CandidateOut:
    """Add a company the run found, but did not add, as a lead."""
    promoted = svc.candidates.promote(candidate_id, body.domain)
    record_activity(svc, act.CANDIDATE_PROMOTED, ActivityCategory.DISCOVERY)
    return candidate_out(svc, promoted)


@router.post(
    "/runs/{run_id}/cancel", response_model=RunOut, dependencies=[Depends(require(P.RUNS_WRITE))]
)
def cancel(run_id: str, svc: Annotated[Services, Depends(services)]) -> RunOut:
    run = svc.runs.cancel(run_id)
    record_activity(svc, act.RUN_CANCELLED, ActivityCategory.DISCOVERY)
    return RunOut.model_validate(run)


@router.get("/status", response_model=StatusOut, dependencies=[Depends(require(P.LEADS_READ))])
def status(svc: Annotated[Services, Depends(services)]) -> StatusOut:
    report = svc.reports.status()
    return StatusOut(
        by_status={s.value: n for s, n in report.by_status.items()},
        held={r.value: n for r, n in report.held.items()},
        waiting_for_review=report.waiting_for_review,
        waiting_hot=report.waiting_hot,
        buckets={b.value: n for b, n in report.buckets.items()},
    )


@router.get(
    "/reports/quality", response_model=QualityOut, dependencies=[Depends(require(P.REPORTS_READ))]
)
def quality(svc: Annotated[Services, Depends(services)]) -> QualityOut:
    report = svc.reports.quality()
    return QualityOut(
        written=report.written,
        flagged=report.flagged,
        sent=report.sent,
        unedited=report.unedited,
        companies=report.companies,
        holds={r.value: n for r, n in report.holds.items()},
        unedited_share=report.unedited_share,
        flag_rate=report.flag_rate,
        catch_all_share=report.catch_all_share,
        outcomes=OutcomeCountsOut(**report.outcomes) if report.outcomes is not None else None,
    )


@router.get(
    "/reports/writing",
    response_model=WritingQualityOut,
    dependencies=[Depends(require(P.REPORTS_READ))],
)
def writing(
    svc: Annotated[Services, Depends(services)], days: Annotated[int, Query(ge=1, le=365)] = 30
) -> WritingQualityOut:
    """How the writer did: drafts right first time, and drafts that reached Review flagged."""
    return writing_quality(svc.reports.writing(days), days)


@router.get(
    "/reports/sources",
    response_model=list[SourceYieldOut],
    dependencies=[Depends(require(P.REPORTS_READ))],
)
def sources(svc: Annotated[Services, Depends(services)]) -> list[SourceYieldOut]:
    """Where discovery's companies came from, and how many of each source's leads qualified."""
    if not is_staff(svc):
        return []
    return [
        SourceYieldOut(source=name, found=y.found, leads=y.leads, qualified=y.qualified,
                       rate=round(y.rate, 3), days=YIELD_DAYS)
        for name, y in svc.reports.sources()
    ]  # fmt: skip


@router.get(
    "/reports/funnel", response_model=FunnelOut, dependencies=[Depends(require(P.REPORTS_READ))]
)
def funnel(
    svc: Annotated[Services, Depends(services)], days: Annotated[int, Query(ge=1, le=365)] = 30
) -> FunnelOut:
    """From a company found to a draft in Review: what became of each, and which vendors fail."""
    report = svc.reports.funnel(days)
    return funnel_visible(svc, FunnelOut(
        days=report.days,
        named=report.named,
        judged=report.judged,
        judged_share=report.judged_share,
        lead_share=report.lead_share,
        verdicts={v.value: n for v, n in report.verdicts.items()},
        leads=report.leads,
        became_leads=report.became_leads,
        outcomes=report.outcomes,
        vendors=[
            VendorErrorsOut(provider=v.provider, calls=v.calls, errors=v.errors,
                            error_rate=round(v.error_rate, 3))
            for v in report.vendors
        ],
    ))  # fmt: skip


@router.get(
    "/reports/cost", response_model=CostOut, dependencies=[Depends(require(P.REPORTS_READ))]
)
def cost(
    svc: Annotated[Services, Depends(services)], days: Annotated[int, Query(ge=1, le=365)] = 30
) -> CostOut:
    now = utcnow()
    report = svc.reports.cost(now - timedelta(days=days), now + timedelta(seconds=1))
    return cost_visible(
        svc,
        CostOut(
            total=report.total,
            per_prospect=report.per_prospect,
            prospects=report.prospects,
            by_provider=report.by_provider,
            calls_by_provider=report.calls_by_provider,
            outcomes={o.value: n for o, n in report.outcomes.items()},
            paid_calls=report.paid_calls,
            outside_runs=report.outside_runs,
            lead_charges=report.lead_charges,
        ),
    )


@router.get(
    "/reports/daily", response_model=DailyOut, dependencies=[Depends(require(P.REPORTS_READ))]
)
def daily(
    svc: Annotated[Services, Depends(services)], days: Annotated[int, Query(ge=1, le=90)] = 14
) -> DailyOut:
    """Per-day counts, oldest first, for sparklines, week-on-week changes and the review streak."""
    rows = svc.reports.daily(days)
    return DailyOut(
        days=[DayOut.model_validate(r) for r in rows],
        review_streak=review_streak(rows),
    )


@router.get("/reports/fit", response_model=FitOut, dependencies=[Depends(require(P.REPORTS_READ))])
def fit(svc: Annotated[Services, Depends(services)]) -> FitOut:
    """How the active campaign's companies spread over fit scores, in bands of ten."""
    report = svc.reports.fit()
    return FitOut(
        campaign_id=report.campaign_id,
        campaign=report.campaign,
        min_fit_score=report.min_fit_score,
        bands=[FitBandOut(start=start, count=n) for start, n in report.bands],
        scored=report.scored,
        unscored=report.unscored,
    )
