"""The two reports that tell you whether to trust the engine and what it costs."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta

from outbound.db.repositories.reports import DayRow, FeedRow, LeadSummary, WritingStats
from outbound.db.types import utcnow
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.brief import Brief, CompanyType
from outbound.domain.discovery import (
    CH,
    NOT_CORPORATE_SOURCES,
    SEEKER_SOURCES,
    SOURCE_ORDER,
    STARTUP_SOURCES,
    TECHEU,
    YIELD_DAYS,
    SourceYield,
    for_places,
    places_to_offer,
    plan_sources,
    share,
    with_india,
)
from outbound.domain.enums import (
    CallOutcome,
    CandidateVerdict,
    CompanyStatus,
    FailureKind,
    HoldReason,
    LeadOutcome,
    MessageState,
    Track,
    WorkspaceKind,
)
from outbound.domain.outcomes import Bucket
from outbound.domain.track import track_of
from outbound.domain.words import hold_words, say

CATCH_ALL_HOLDS = (HoldReason.CATCH_ALL_RESOLVING, HoldReason.CATCH_ALL_UNVERIFIED)
QUALITY_TARGET = 0.8  # the Phase 2 gate: 8 of the first 10 sent without edits


@dataclass(frozen=True)
class QualityReport:
    written: int
    flagged: int
    sent: int
    unedited: int
    companies: int
    holds: dict[HoldReason, int]
    outcomes: dict[str, int] | None = None  # a job seeker's: contacted, waiting, each outcome

    @property
    def unedited_share(self) -> float | None:
        return self.unedited / self.sent if self.sent else None

    @property
    def flag_rate(self) -> float | None:
        return self.flagged / self.written if self.written else None

    def held_share(self, reason: HoldReason) -> float | None:
        return self.holds.get(reason, 0) / self.companies if self.companies else None

    @property
    def catch_all_share(self) -> float | None:
        held = sum(self.holds.get(reason, 0) for reason in CATCH_ALL_HOLDS)
        return held / self.companies if self.companies else None


@dataclass(frozen=True)
class CostReport:
    since: datetime
    until: datetime
    # Per-call AI credits by provider, in thousandths: only calls before ADR 0045 carry any.
    by_provider: dict[str, int] = field(default_factory=dict)
    calls_by_provider: dict[str, int] = field(default_factory=dict)
    prospects: int = 0
    outcomes: dict[CallOutcome, int] = field(default_factory=dict)
    outside_runs: int = 0  # of the total, credits no run made (thousandths)
    lead_charges: int = 0  # credits charged per lead (ADR 0045), which no provider carries

    @property
    def total(self) -> int:
        """Credits used in the period, as ``UsageRepository.credits_used`` counts them."""
        return sum(self.by_provider.values()) + self.lead_charges

    @property
    def paid_calls(self) -> int:
        return self.outcomes.get(CallOutcome.HIT, 0) + self.outcomes.get(CallOutcome.MISS, 0)

    @property
    def per_prospect(self) -> int | None:
        return self.total // self.prospects if self.prospects else None


@dataclass(frozen=True)
class StatusReport:
    by_status: dict[CompanyStatus, int]
    held: dict[HoldReason, int]
    waiting_for_review: int
    waiting_hot: int  # of those, the ones whose lead scores above 75
    buckets: dict[Bucket, int]


@dataclass(frozen=True)
class VendorErrors:
    provider: str
    calls: int  # calls that reached the vendor (cache hits are not counted)
    errors: int

    @property
    def error_rate(self) -> float:
        return self.errors / self.calls if self.calls else 0.0


@dataclass(frozen=True)
class FunnelReport:
    """From a company found to a draft waiting in Review, over the last ``days``: what
    discovery named and what became of it, where the leads added are now, and which vendors
    are failing. The baseline each change to lead quality is measured against."""

    days: int
    named: int  # companies discovery named
    judged: int  # of those, scored by the model (the rest never were)
    verdicts: dict[CandidateVerdict, int]
    leads: int  # companies added in the period, by any route (a hand-added one too)
    outcomes: dict[str, int]  # where they are now, see ``outcome``
    vendors: list[VendorErrors]
    became_leads: int = 0  # of those named, accepted and still a lead (deleted ones are not)

    @property
    def judged_share(self) -> float | None:
        return self.judged / self.named if self.named else None

    @property
    def lead_share(self) -> float | None:
        """Leads per company named: what screening lets through."""
        return self.became_leads / self.named if self.named else None


@dataclass(frozen=True)
class FitReport:
    """How the active campaign's companies spread over fit scores, in bands of ten."""

    campaign_id: str | None
    campaign: str | None
    min_fit_score: int | None
    bands: list[tuple[int, int]]  # (band start 0, 10, ... 90, count); 90 holds 90 to 100
    unscored: int

    @property
    def scored(self) -> int:
        return sum(n for _, n in self.bands)


@dataclass(frozen=True)
class PlannedSource:
    source: str
    suited: bool  # the brief allows it; whether its vendor key is set is known only at run time
    why_not: str | None
    share: float  # how much of the usual amount it would be asked for (0.5 to 2)
    record: SourceYield | None


@dataclass(frozen=True)
class DiscoveryPlan:
    campaign: str | None
    sources: list[PlannedSource]  # suited ones in the order discovery would ask them, then the rest
    places: list[str] = field(default_factory=list)  # where a run may be pointed
    looking_in: list[str] = field(default_factory=list)  # where this plan looks


def review_streak(days: list[DayRow]) -> int:
    """Consecutive days with a review by a person, counting back from today; a day not yet
    reviewed today does not break a streak that ran to yesterday."""
    streak = 0
    for n, row in enumerate(reversed(days)):
        if row.reviewed:
            streak += 1
        elif n > 0:
            break
    return streak


def outcome(
    status: CompanyStatus,
    hold_reason: HoldReason | None,
    failed_stage: str | None,
    failure_kind: FailureKind | None = None,
) -> str:
    """Where a lead is, as one key: ``waiting``, ``failed:<stage>`` (a step broke),
    ``screened:no_person`` or ``screened:no_email`` (nobody to write to), ``held:<reason>``, or
    its status (``disqualified``, ``email_ready``, ``copy_ready``...)."""
    if status is CompanyStatus.NEW:
        return "waiting"
    if status is CompanyStatus.FAILED:
        if failure_kind in (FailureKind.NO_PERSON, FailureKind.NO_EMAIL):
            return f"screened:{failure_kind.value}"
        return f"failed:{failed_stage or 'unknown'}"
    if status is CompanyStatus.HELD:
        return f"held:{hold_reason.value if hold_reason else 'unknown'}"
    return status.value


@dataclass(frozen=True)
class HeldReason:
    reason: str  # in plain words
    count: int


@dataclass(frozen=True)
class AwayReport:
    since: datetime
    read: int
    worth_your_time: int
    written: int
    held: list[HeldReason]
    paused: bool


@dataclass(frozen=True)
class FeedLine:
    at: datetime
    action: str
    company_id: str
    company_name: str
    fix: str | None  # "edit", "retry", "find_email" or None


@dataclass(frozen=True)
class OutcomesWeek:
    days: int
    counts: dict[str, int]
    recent: list[tuple[str, str, LeadOutcome, datetime]]  # company id, name, outcome, when


_FEED_COMPANY = {
    CompanyStatus.RESEARCHED.value: ("Read the company's site", "Read the company's site"),
    CompanyStatus.QUALIFIED.value: ("Passed the fit check", "Judged it worth your time"),
    CompanyStatus.DISQUALIFIED.value: ("Did not pass the fit check", "Left it out: not a fit"),
    CompanyStatus.CONTACTS_FOUND.value: (
        "Found a person to write to",
        "Found a person to write to",
    ),
    CompanyStatus.COPY_READY.value: (
        "Wrote an email for review",
        "Wrote a note for you to approve",
    ),
    CompanyStatus.APPROVED.value: ("Email approved", "Note approved"),
}


def _feed_line(row: FeedRow, kind: WorkspaceKind | None) -> FeedLine | None:
    """One event as a sentence a person reads. Only what the event records; None to leave it out."""
    action: str | None = None
    fix: str | None = None
    if row.type == "status_changed":
        to = str(row.data.get("to") or "")
        if to in _FEED_COMPANY:
            action = say(kind, *_FEED_COMPANY[to])
        elif to == CompanyStatus.HELD.value and row.data.get("hold_reason"):
            action = "Held back: " + hold_words(str(row.data["hold_reason"]), kind)
        elif to == CompanyStatus.FAILED.value:
            action = "Could not finish this one"
            fix = "find_email" if row.data.get("kind") == FailureKind.NO_EMAIL.value else "retry"
            if row.data.get("kind") == FailureKind.NO_PERSON.value:
                action, fix = "Found nobody to write to", None
    elif row.type == "created" and "step" in row.data:
        action = say(kind, "Wrote an email", "Wrote a note")
    elif row.type == "edited" and "edit_distance" in row.data:
        action = "You edited the text"
    elif row.type in ("flagged_by_recheck", "approved_with_flag"):
        action = say(kind, "Held an email for your check", "Held a note for your check")
        fix = "edit" if row.type == "flagged_by_recheck" else None
    if action is None:
        return None
    return FeedLine(row.at, action, row.company_id, row.company_name, fix)


class ReportService:
    def __init__(self, uow_factory: UnitOfWorkFactory, workspace_id: str) -> None:
        self._uow = uow_factory
        self._workspace_id = workspace_id

    def status(self) -> StatusReport:
        """Where every lead is, why some are held, and how many emails await review."""
        with self._uow(self._workspace_id) as uow:
            return StatusReport(
                by_status=uow.companies.count_by_status(),
                held=uow.reports.company_counts()[1],
                waiting_for_review=uow.messages.count_in_state(MessageState.GENERATED),
                waiting_hot=uow.messages.count_waiting_hot(),
                buckets=uow.companies.count_buckets(),
            )

    def quality(self) -> QualityReport:
        with self._uow(self._workspace_id) as uow:
            touch = uow.reports.touch_one()
            companies, holds = uow.reports.company_counts()
            workspace = uow.workspace()
            seeker = workspace is not None and workspace.kind is WorkspaceKind.JOB_SEEKER
            outcomes = uow.lead_outcomes.counts() if seeker else None
        return QualityReport(
            touch.written, touch.flagged, touch.sent, touch.unedited, companies, holds, outcomes
        )

    def writing(self, days: int = 30) -> WritingStats:
        """First emails written in the last ``days`` days, and how they fared (see
        ``tally_writing``)."""
        since = utcnow() - timedelta(days=days)
        with self._uow(self._workspace_id) as uow:
            return uow.reports.writing(since)

    def funnel(self, days: int = 30) -> FunnelReport:
        since = utcnow() - timedelta(days=days)
        with self._uow(self._workspace_id) as uow:
            candidates = uow.reports.candidate_counts(since)
            leads = uow.reports.lead_outcomes(since)
            errors = uow.reports.errors_by_provider(since, utcnow() + timedelta(seconds=1))
        outcomes: dict[str, int] = {}
        for lead in leads:
            key = outcome(lead.status, lead.hold_reason, lead.failed_stage, lead.failure_kind)
            outcomes[key] = outcomes.get(key, 0) + lead.count
        return FunnelReport(
            days=days,
            named=sum(candidates.by_verdict.values()),
            judged=candidates.judged,
            verdicts=candidates.by_verdict,
            leads=sum(outcomes.values()),
            outcomes=dict(sorted(outcomes.items(), key=lambda item: -item[1])),
            vendors=[VendorErrors(e.provider, e.calls, e.errors) for e in errors],
            became_leads=candidates.became_leads,
        )

    def sources(self, days: int = YIELD_DAYS) -> list[tuple[str, SourceYield]]:
        """Where discovery's companies came from in the last ``days``, and how many of each
        source's leads passed the fit gate: the record discovery weighs its sources by. Best
        first."""
        with self._uow(self._workspace_id) as uow:
            found = uow.candidates.source_yield(since=utcnow() - timedelta(days=days))
        return sorted(found.items(), key=lambda item: (-item[1].rate, -item[1].found, item[0]))

    def cost(self, since: datetime, until: datetime) -> CostReport:
        with self._uow(self._workspace_id) as uow:
            providers = uow.reports.spend_by_provider(since, until)
            prospects = [
                row for row in uow.reports.spend_by_company(since, until) if row.credits_milli
            ]
            outcomes = uow.reports.call_outcomes(since, until)
            outside = uow.reports.credits_outside_runs(since, until)
            charged = uow.reports.lead_charges(since, until)
        return CostReport(
            since,
            until,
            {row.key: row.credits_milli for row in providers},
            {row.key: row.calls for row in providers},
            len(prospects),
            outcomes,
            outside,
            charged,
        )

    # ---------------------------------------------------------------- read models for the web app

    def daily(self, days: int = 14) -> list[DayRow]:
        """Per-day counts for the last ``days`` days, today included, oldest first."""
        now = utcnow()
        since = (now - timedelta(days=days - 1)).replace(hour=0, minute=0, second=0, microsecond=0)
        with self._uow(self._workspace_id) as uow:
            return uow.reports.daily(since, now + timedelta(seconds=1))

    def away(self, since: datetime) -> AwayReport:
        """What the engine did since ``since``, counted from the history: no averages."""
        with self._uow(self._workspace_id) as uow:
            counts = uow.reports.away(since)
            workspace = uow.workspace()
        kind = workspace.kind if workspace else None
        held = sorted(
            (HeldReason(hold_words(reason, kind), n) for reason, n in counts.held.items()),
            key=lambda h: (-h.count, h.reason),
        )
        paused = workspace is not None and workspace.engine_stop is not None
        return AwayReport(since, counts.read, counts.worth_your_time, counts.written, held, paused)

    def feed(self, limit: int = 20, before: datetime | None = None) -> list[FeedLine]:
        """The newest things done for the workspace's leads, in plain words, newest first."""
        with self._uow(self._workspace_id) as uow:
            rows = uow.reports.feed(before, limit)
            workspace = uow.workspace()
        kind = workspace.kind if workspace else None
        lines = [_feed_line(r, kind) for r in rows]
        return [line for line in lines if line is not None]

    def week_outcomes(self, days: int = 7) -> OutcomesWeek:
        """The outcomes a person recorded in the last ``days`` days, counted by kind."""
        since = utcnow() - timedelta(days=days)
        with self._uow(self._workspace_id) as uow:
            rows = uow.reports.outcomes_since(since)
        counts = {o.value: 0 for o in LeadOutcome}
        for _, _, outcome, _ in rows:
            counts[outcome.value] += 1
        return OutcomesWeek(days, counts, rows[:10])

    def fit(self) -> FitReport:
        """Fit-score bands for the active campaign (every company when none is active)."""
        with self._uow(self._workspace_id) as uow:
            campaign = uow.campaigns.active()
            scores, unscored = uow.reports.fit_scores(campaign.id if campaign else None)
        bands = dict.fromkeys(range(0, 100, 10), 0)
        for score, n in scores.items():
            bands[min(max(score, 0), 99) // 10 * 10] += n
        return FitReport(
            campaign.id if campaign else None,
            campaign.name if campaign else None,
            campaign.min_fit_score if campaign else None,
            sorted(bands.items()),
            unscored,
        )

    def lead_summaries(self, company_ids: list[str]) -> dict[str, LeadSummary]:
        with self._uow(self._workspace_id) as uow:
            return uow.reports.lead_summaries(company_ids)

    def discovery_plan(self, places: Sequence[str] = ()) -> DiscoveryPlan:
        """Which sources the next discovery run would ask for the active campaign, best record
        first, and why the others would be skipped; for the ``places`` a person chose for the
        run, else the brief's own. Read-only: nothing is searched."""
        with self._uow(self._workspace_id) as uow:
            campaign = uow.campaigns.active()
            yields = uow.candidates.source_yield(since=utcnow() - timedelta(days=YIELD_DAYS))
            workspace = uow.workspace()
        whole = Brief.from_json(campaign.icp_brief) if campaign else Brief()
        brief = for_places(whole, places)
        kind = workspace.kind if workspace else WorkspaceKind.SELLER
        if kind is WorkspaceKind.JOB_SEEKER:
            brief = replace(brief, regions=with_india(brief.regions))
        seeker = kind is WorkspaceKind.JOB_SEEKER
        track = track_of(workspace.sender_profile) if workspace and seeker else Track.ENGINEERING
        order = plan_sources(brief, available=SOURCE_ORDER, yields=yields, kind=kind, track=track)
        planned = [
            PlannedSource(name, True, None, round(share(name, yields), 2), yields.get(name))
            for name in order
        ]
        for name in SOURCE_ORDER:
            if name in SEEKER_SOURCES and kind is not WorkspaceKind.JOB_SEEKER:
                continue  # a seller's plan never mentions them
            if name not in order:
                why = (
                    "left out for your kind of role: it lists mostly start-ups and engineering jobs"
                    if track is Track.CORPORATE and name in NOT_CORPORATE_SOURCES
                    else "only for a brief whose regions include Europe or a European country"
                    if name == TECHEU
                    and brief.company_type in {CompanyType.STARTUP, CompanyType.ANY}
                    else "only for a brief that looks for start-ups"
                    if name in STARTUP_SOURCES
                    else "only for a UK brief with industry (SIC) codes"
                    if name == CH
                    else "only for a job seeker's search for companies that are hiring"
                    if name in SEEKER_SOURCES
                    else "not suited to this brief"
                )
                planned.append(PlannedSource(name, False, why, 0.0, yields.get(name)))
        return DiscoveryPlan(
            campaign.name if campaign else None,
            planned,
            # A job seeker chooses where each run looks; a seller's plan is what it was.
            places=places_to_offer(whole) if kind is WorkspaceKind.JOB_SEEKER else [],
            looking_in=places_to_offer(brief) if kind is WorkspaceKind.JOB_SEEKER else [],
        )
