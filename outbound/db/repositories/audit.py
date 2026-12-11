"""Runs and the provider-call ledger (response cache, spend, and audit in one table)."""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import case, func, or_, select
from sqlalchemy.exc import IntegrityError

from outbound.db.errors import RunInProgress
from outbound.db.models import LeadChargeRow, ProviderCallRow, RunRow
from outbound.db.repositories.base import ScopedRepository, snapshot
from outbound.db.types import utcnow
from outbound.domain.credits import credits_for
from outbound.domain.entities import ProviderCall
from outbound.domain.enums import CallOutcome, RunKind, RunStatus
from outbound.domain.state_machines import RUN

PHASE = "phase"  # the key in a running run's counts that says what it is doing now
_REUSABLE = (CallOutcome.HIT, CallOutcome.MISS)  # a successful answer, including "nothing found"


@dataclass(frozen=True)
class RunView:
    id: str
    kind: RunKind
    status: RunStatus
    params: dict[str, Any] | None
    counts: dict[str, Any] | None
    credits_milli: int  # AI credits the run used, in thousandths
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime

    @property
    def phase(self) -> str | None:
        """What a running run is doing now: looking, screening or researching; None otherwise."""
        if self.status is not RunStatus.RUNNING:
            return None
        phase = (self.counts or {}).get(PHASE)
        return phase if isinstance(phase, str) else None


class RunRepository(ScopedRepository):
    def queue(self, kind: RunKind, params: dict[str, Any] | None = None) -> str:
        """Record a run for the worker to pick up; nothing is executed here."""
        row = RunRow(
            workspace_id=self._workspace_id, kind=kind, params=params, status=RunStatus.QUEUED
        )
        self._session.add(row)
        self._session.flush()
        return row.id

    def claim_next(self) -> RunView | None:
        """Take the oldest queued run and mark it running. Safe with several workers.

        While a pipeline run is running in this workspace, queued pipeline runs wait: two at
        once would pay twice for the same vendor calls (``ux_runs_one_running_pipeline``).
        """
        stmt = (
            select(RunRow)
            .where(RunRow.workspace_id == self._workspace_id, RunRow.status == RunStatus.QUEUED)
            .order_by(RunRow.created_at, RunRow.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if self.pipeline_running():
            stmt = stmt.where(RunRow.kind != RunKind.PIPELINE)
        row = self._session.scalars(stmt).first()
        if row is None:
            return None
        row.status = RunStatus.RUNNING
        row.started_at = row.heartbeat_at = utcnow()
        self._flush_run()
        return self._view(row)

    def pipeline_running(self) -> bool:
        stmt = select(RunRow.id).where(
            RunRow.workspace_id == self._workspace_id,
            RunRow.status == RunStatus.RUNNING,
            RunRow.kind == RunKind.PIPELINE,
        )
        return self._session.scalars(stmt).first() is not None

    def any_active(self) -> bool:
        """A run of any kind waiting or working in this workspace."""
        stmt = select(RunRow.id).where(
            RunRow.workspace_id == self._workspace_id,
            RunRow.status.in_([RunStatus.QUEUED, RunStatus.RUNNING]),
        )
        return self._session.scalars(stmt).first() is not None

    def mark_running(self, run_id: str) -> None:
        row = self._row(RunRow, run_id)
        if RUN.allows(row.status, RunStatus.RUNNING):
            row.status = RunStatus.RUNNING
            row.started_at = row.heartbeat_at = utcnow()
            self._flush_run()

    def heartbeat(self, run_id: str) -> None:
        """The runner is alive and working on this run."""
        self._row(RunRow, run_id).heartbeat_at = utcnow()
        self._session.flush()

    def set_phase(self, run_id: str, phase: str) -> None:
        """What a running run is doing now (``RunPhase``), kept in its counts until ``finish``
        replaces them; also a heartbeat."""
        row = self._row(RunRow, run_id)
        row.counts = {**(row.counts or {}), PHASE: phase}
        row.heartbeat_at = utcnow()
        self._session.flush()

    def set_progress(self, run_id: str, counts: dict[str, Any]) -> None:
        """A running run's counts so far, keeping its phase; also a heartbeat."""
        row = self._row(RunRow, run_id)
        if row.status is not RunStatus.RUNNING:
            return
        phase = (row.counts or {}).get(PHASE)
        row.counts = {**counts, PHASE: phase} if phase else dict(counts)
        row.heartbeat_at = utcnow()
        self._session.flush()

    def fail_stale(self, cutoff: datetime) -> list[str]:
        """Fail running runs with no heartbeat since ``cutoff``: their worker stopped.

        Without this, a run whose worker died stays ``running`` for ever and blocks the queue.
        """
        stmt = select(RunRow).where(
            RunRow.workspace_id == self._workspace_id,
            RunRow.status == RunStatus.RUNNING,
            or_(
                RunRow.heartbeat_at < cutoff,
                RunRow.heartbeat_at.is_(None) & (RunRow.started_at < cutoff),
                RunRow.heartbeat_at.is_(None) & RunRow.started_at.is_(None),
            ),
        )
        failed = []
        for row in self._session.scalars(stmt):
            row.status = RunStatus.FAILED
            row.finished_at = utcnow()
            row.counts = {**(row.counts or {}), "error": "worker stopped (no heartbeat)"}
            failed.append(row.id)
        self._session.flush()
        return failed

    def _flush_run(self) -> None:
        try:
            self._session.flush()
        except IntegrityError as error:
            raise RunInProgress("another pipeline run is already running here") from error

    def cancel(self, run_id: str) -> RunStatus:
        """Stop a queued run now, or ask a running one to stop between leads."""
        row = self._row(RunRow, run_id)
        if RUN.allows(row.status, RunStatus.CANCELLED):
            if row.status is RunStatus.QUEUED:
                row.finished_at = utcnow()
            row.status = RunStatus.CANCELLED
            self._session.flush()
        return row.status

    def get(self, run_id: str) -> RunView:
        return self._view(self._row(RunRow, run_id))

    def recent(
        self,
        limit: int = 20,
        *,
        kinds: Collection[RunKind] | None = None,
        requested_only: bool = False,
    ) -> list[RunView]:
        """The newest runs first; only these ``kinds`` when given, else every kind.

        ``requested_only`` drops the pipeline runs the worker's timer made on its own: a run
        someone queued (or discovery queued) carries a ``mode`` in its params, a timer's does not.
        """
        stmt = select(RunRow).where(RunRow.workspace_id == self._workspace_id)
        if kinds is not None:
            stmt = stmt.where(RunRow.kind.in_(kinds))
        if requested_only:
            stmt = stmt.where(
                or_(RunRow.kind != RunKind.PIPELINE, RunRow.params["mode"].as_string().is_not(None))
            )
        stmt = stmt.order_by(RunRow.created_at.desc(), RunRow.id.desc()).limit(limit)
        return [self._view(row) for row in self._session.scalars(stmt)]

    @staticmethod
    def _view(row: RunRow) -> RunView:
        return RunView(
            row.id,
            row.kind,
            row.status,
            row.params,
            row.counts,
            row.credits_milli,
            row.started_at,
            row.finished_at,
            row.created_at,
        )

    def start(self, kind: RunKind, params: dict[str, Any] | None = None) -> str:
        row = RunRow(
            workspace_id=self._workspace_id,
            kind=kind,
            params=params,
            status=RunStatus.RUNNING,
            started_at=utcnow(),
            heartbeat_at=utcnow(),
        )
        if kind is RunKind.PIPELINE and self.pipeline_running():
            raise RunInProgress("another pipeline run is already running here")
        self._session.add(row)
        self._flush_run()
        return row.id

    def finish(self, run_id: str, status: RunStatus, counts: dict[str, Any] | None = None) -> None:
        row = self._row(RunRow, run_id)
        # A run that is already over (including one the operator cancelled) keeps its status:
        # "succeeded" never turns into "failed" because a later error was reported.
        if RUN.allows(row.status, status):
            row.status = status
        row.counts = counts
        row.finished_at = utcnow()
        row.cost_micro_usd, row.credits_milli = self._totals(run_id)
        self._session.flush()

    def status(self, run_id: str) -> RunStatus:
        return self._row(RunRow, run_id).status

    def credits_of(self, run_id: str) -> int:
        """The AI credits (thousandths) the run's calls used so far."""
        return self._totals(run_id)[1]

    def _totals(self, run_id: str) -> tuple[int, int]:
        """What the run's calls cost the platform (micro-USD) and used (milli-credits)."""
        stmt = select(
            func.coalesce(func.sum(ProviderCallRow.cost_micro_usd), 0),
            func.coalesce(func.sum(ProviderCallRow.credits_milli), 0),
        ).where(
            ProviderCallRow.workspace_id == self._workspace_id, ProviderCallRow.run_id == run_id
        )
        cost, credits = self._session.execute(stmt).one()
        # Since ADR 0045 the credits are the charges for the leads the run took through research
        # or to an email or LinkedIn message; calls before it carry their own.
        charged = select(func.coalesce(func.sum(LeadChargeRow.credits_milli), 0)).where(
            LeadChargeRow.workspace_id == self._workspace_id, LeadChargeRow.run_id == run_id
        )
        return int(cost or 0), int(credits or 0) + int(self._session.scalar(charged) or 0)


@dataclass(frozen=True)
class RunCallSummary:
    """What one run asked of one vendor operation, added up."""

    provider: str
    operation: str
    calls: int  # every row, including answers reused from the cache
    found: int  # paid calls that returned something
    nothing: int  # paid calls that found nothing
    reused: int  # answered from the cache, at no cost
    errors: int
    blocked: int  # refused by a spending limit
    credits_milli: int
    avg_latency_ms: int | None


class ProviderCallRepository(ScopedRepository):
    def record(
        self,
        *,
        provider: str,
        operation: str,
        request_hash: str,
        outcome: CallOutcome,
        cost_micro_usd: int = 0,
        credits_milli: int = 0,
        response: dict[str, Any] | None = None,
        latency_ms: int | None = None,
        run_id: str | None = None,
        company_id: str | None = None,
        contact_id: str | None = None,
        detail: dict[str, Any] | None = None,
        key_slot: int | None = None,
        key_skipped: str | None = None,
        model: str | None = None,
        tokens_in: int | None = None,
        tokens_out: int | None = None,
    ) -> str:
        row = ProviderCallRow(
            workspace_id=self._workspace_id,
            provider=provider,
            operation=operation,
            request_hash=request_hash,
            outcome=outcome,
            cost_micro_usd=cost_micro_usd,
            credits_milli=credits_milli,
            response=response,
            latency_ms=latency_ms,
            run_id=run_id,
            company_id=company_id,
            contact_id=contact_id,
            detail=detail,
            key_slot=key_slot,
            key_skipped=key_skipped,
            model=model,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
        )
        self._session.add(row)
        self._session.flush()
        return row.id

    def latencies_since(self, since: datetime, limit: int = 50_000) -> list[tuple[str, str, int]]:
        """(vendor, operation, milliseconds) of the calls made since ``since`` that were really
        made (an answer reused from the cache has no latency), newest first. For timing reports."""
        stmt = (
            select(ProviderCallRow.provider, ProviderCallRow.operation, ProviderCallRow.latency_ms)
            .where(
                ProviderCallRow.workspace_id == self._workspace_id,
                ProviderCallRow.created_at >= since,
                ProviderCallRow.latency_ms.is_not(None),
            )
            .order_by(ProviderCallRow.created_at.desc())
            .limit(limit)
        )
        return [(p, o, int(ms)) for p, o, ms in self._session.execute(stmt) if ms is not None]

    def summary_for_run(self, run_id: str) -> list[RunCallSummary]:
        """The run's vendor calls grouped by vendor and operation, the costliest first."""
        stmt = (
            select(
                ProviderCallRow.provider,
                ProviderCallRow.operation,
                ProviderCallRow.outcome,
                func.count(),
                func.coalesce(func.sum(ProviderCallRow.credits_milli), 0),
                func.avg(ProviderCallRow.latency_ms),
            )
            .where(
                ProviderCallRow.workspace_id == self._workspace_id,
                ProviderCallRow.run_id == run_id,
            )
            .group_by(ProviderCallRow.provider, ProviderCallRow.operation, ProviderCallRow.outcome)
        )
        merged: dict[tuple[str, str], dict[str, Any]] = {}
        for provider, operation, outcome, count, cost, latency in self._session.execute(stmt):
            row = merged.setdefault(
                (provider, operation),
                {"found": 0, "nothing": 0, "reused": 0, "errors": 0, "blocked": 0,
                 "calls": 0, "cost": 0, "latency": []},
            )  # fmt: skip
            key = {
                CallOutcome.HIT: "found",
                CallOutcome.MISS: "nothing",
                CallOutcome.CACHE_HIT: "reused",
                CallOutcome.ERROR: "errors",
                CallOutcome.BLOCKED_BY_CAP: "blocked",
            }[outcome]
            row[key] += int(count)
            row["calls"] += int(count)
            row["cost"] += int(cost)
            if latency is not None:
                row["latency"].append(float(latency))
        out = [
            RunCallSummary(
                provider, operation, r["calls"], r["found"], r["nothing"], r["reused"],
                r["errors"], r["blocked"], r["cost"],
                round(sum(r["latency"]) / len(r["latency"])) if r["latency"] else None,
            )
            for (provider, operation), r in merged.items()
        ]  # fmt: skip
        return sorted(out, key=lambda c: (-c.credits_milli, c.provider, c.operation))

    def cached_response(
        self, provider: str, operation: str, request_hash: str, since: datetime
    ) -> dict[str, Any] | None:
        """The newest successful answer to this exact request that is not older than ``since``.

        A miss ("nothing found") is reusable too: asking again would pay for the same nothing.
        """
        stmt = (
            select(ProviderCallRow.response)
            .where(
                ProviderCallRow.workspace_id == self._workspace_id,
                ProviderCallRow.provider == provider,
                ProviderCallRow.operation == operation,
                ProviderCallRow.request_hash == request_hash,
                ProviderCallRow.outcome.in_(_REUSABLE),
                ProviderCallRow.created_at >= since,
            )
            .order_by(ProviderCallRow.created_at.desc())
            .limit(1)
        )
        found = self._session.execute(stmt).first()
        return None if found is None else (found[0] or {})

    def for_company(self, company_id: str) -> list[ProviderCall]:
        """Every provider call about this lead, oldest first (the waterfall inspector)."""
        stmt = (
            select(ProviderCallRow)
            .where(
                ProviderCallRow.workspace_id == self._workspace_id,
                ProviderCallRow.company_id == company_id,
            )
            .order_by(ProviderCallRow.created_at, ProviderCallRow.id)
        )
        return [snapshot(row, ProviderCall) for row in self._session.scalars(stmt)]

    def spend_since(self, provider: str, since: datetime) -> int:
        """What this workspace's calls to ``provider`` cost the platform since then (micro-USD):
        the environment's monthly safety caps, which are the platform's, not the customer's."""
        stmt = select(func.coalesce(func.sum(ProviderCallRow.cost_micro_usd), 0)).where(
            ProviderCallRow.workspace_id == self._workspace_id,
            ProviderCallRow.provider == provider,
            ProviderCallRow.created_at >= since,
        )
        return int(self._session.scalar(stmt) or 0)

    def spent_on_company(self, company_id: str, credit_value_micro_usd: int) -> int:
        """The budget per prospect's measure (milli-credits): what the calls on one lead cost the
        platform, at the credit rate, plus the credits calls before ADR 0045 carried. Since then
        a call uses no credits, so the ceiling guards cost rather than the customer's balance.
        Model calls (which carry a ``model``) are left out: what a model costs us is recorded for
        the staff's costs, and must not stop a lead mid-way (ADR 0065)."""
        uncredited = ProviderCallRow.credits_milli == 0
        stmt = select(
            func.coalesce(func.sum(ProviderCallRow.credits_milli), 0),
            func.coalesce(func.sum(case((uncredited, ProviderCallRow.cost_micro_usd), else_=0)), 0),
        ).where(
            ProviderCallRow.workspace_id == self._workspace_id,
            ProviderCallRow.company_id == company_id,
            ProviderCallRow.model.is_(None),
        )
        credits, cost = self._session.execute(stmt).one()
        return int(credits or 0) + credits_for(int(cost or 0), credit_value_micro_usd)

    def credits_on_company(self, company_id: str) -> int:
        """The AI credits (thousandths) spent on one lead, for its budget per prospect."""
        stmt = select(func.coalesce(func.sum(ProviderCallRow.credits_milli), 0)).where(
            ProviderCallRow.workspace_id == self._workspace_id,
            ProviderCallRow.company_id == company_id,
        )
        return int(self._session.scalar(stmt) or 0)

    def credits_between(self, start: datetime, end: datetime) -> int:
        """The AI credits (thousandths) this workspace's calls used in ``[start, end)``."""
        stmt = select(func.coalesce(func.sum(ProviderCallRow.credits_milli), 0)).where(
            ProviderCallRow.workspace_id == self._workspace_id,
            ProviderCallRow.created_at >= start,
            ProviderCallRow.created_at < end,
        )
        return int(self._session.scalar(stmt) or 0)
