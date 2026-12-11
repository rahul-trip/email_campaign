"""Staff analytics over the call ledger and discovery's record, across workspaces.

Platform-level reads for the admin console: counts, sums and latencies per day, never a person's
data (no names, addresses or message text). Reached only through ``PlatformUnitOfWork.analytics``.
Everything is grouped by UTC day; percentiles are worked out here, not in SQL, so SQLite and
PostgreSQL agree.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import and_, case, func, select
from sqlalchemy.orm import Session

from outbound.db.models import (
    CompanyRow,
    DiscoveryCandidateRow,
    LeadChargeRow,
    ProviderCallRow,
    WorkspaceRow,
)
from outbound.domain.discovery import QUALIFIED
from outbound.domain.enums import CallOutcome, CandidateVerdict, LeadChargePart, WorkspaceKind

ROW_LIMIT = 300_000  # a safety net on the rows read back for latency and detail


@dataclass(frozen=True)
class Scope:
    """Which part of the platform a figure covers."""

    since: datetime
    until: datetime
    workspace_id: str | None = None
    kind: WorkspaceKind | None = None


@dataclass
class CallBucket:
    """The calls of one (day, provider, operation, key slot) cell."""

    day: str
    provider: str
    operation: str
    key_slot: int | None = None
    calls: int = 0  # calls really made (not cache hits, not blocked)
    hits: int = 0
    misses: int = 0
    cache_hits: int = 0
    errors: int = 0
    blocked: int = 0
    cost_micro_usd: int = 0
    credits_milli: int = 0
    latencies: list[int] | None = None


@dataclass(frozen=True)
class CostCell:
    """The calls of one (workspace, provider, in-a-lead or not) cell."""

    workspace_id: str
    provider: str
    in_lead: bool
    paid_calls: int  # outcome hit or miss
    cache_hits: int
    cost_micro_usd: int
    unpriced_calls: int  # paid calls with no cost recorded
    unpriced_tokens: int  # tokens of those calls


@dataclass(frozen=True)
class ChargeCell:
    workspace_id: str
    part: LeadChargePart
    leads: int
    credits_milli: int


def percentile(values: list[int], share: float) -> int | None:
    """The value at ``share`` (0..1) of ``values``, by nearest rank; None for no values."""
    if not values:
        return None
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, max(0, round(share * len(ordered) + 0.5) - 1))]


def _day(value: Any) -> str:
    return str(value)[:10]


class AnalyticsRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    # ---------------------------------------------------------------- filters

    def _workspaces(self, column: Any, scope: Scope) -> list[Any]:
        where: list[Any] = []
        if scope.workspace_id:
            where.append(column == scope.workspace_id)
        if scope.kind:
            where.append(column.in_(select(WorkspaceRow.id).where(WorkspaceRow.kind == scope.kind)))
        return where

    def _call_where(self, scope: Scope) -> list[Any]:
        return [
            ProviderCallRow.created_at >= scope.since,
            ProviderCallRow.created_at < scope.until,
            *self._workspaces(ProviderCallRow.workspace_id, scope),
            # Not a call: ``MeteredLlm.discard_last`` writes a marker (a miss with no latency) so
            # an unusable reply is never replayed. Every real model call has a latency.
            ~and_(
                ProviderCallRow.operation == "complete",
                ProviderCallRow.outcome == CallOutcome.MISS,
                ProviderCallRow.latency_ms.is_(None),
            ),
        ]

    # ---------------------------------------------------------------- vendor calls

    def call_buckets(
        self, scope: Scope, *, exclude_operations: tuple[str, ...] = ()
    ) -> list[CallBucket]:
        """Per day, vendor, operation and key slot: outcome counts, cost, credits and latencies."""
        day = func.date(ProviderCallRow.created_at)
        stmt = (
            select(
                day, ProviderCallRow.provider, ProviderCallRow.operation,
                ProviderCallRow.key_slot, ProviderCallRow.outcome,
                func.count(), func.coalesce(func.sum(ProviderCallRow.cost_micro_usd), 0),
                func.coalesce(func.sum(ProviderCallRow.credits_milli), 0),
            )
            .where(*self._call_where(scope))
            .group_by(
                day, ProviderCallRow.provider, ProviderCallRow.operation,
                ProviderCallRow.key_slot, ProviderCallRow.outcome,
            )
        )  # fmt: skip
        if exclude_operations:
            stmt = stmt.where(ProviderCallRow.operation.not_in(exclude_operations))
        cells: dict[tuple[str, str, str, int | None], CallBucket] = {}
        for d, provider, operation, slot, outcome, n, cost, credits in self._session.execute(stmt):
            cell = cells.setdefault(
                (_day(d), provider, operation, slot),
                CallBucket(_day(d), provider, operation, slot, latencies=[]),
            )
            cell.cost_micro_usd += int(cost)
            cell.credits_milli += int(credits)
            if outcome is CallOutcome.CACHE_HIT:
                cell.cache_hits += n
            elif outcome is CallOutcome.BLOCKED_BY_CAP:
                cell.blocked += n
            else:
                cell.calls += n
                cell.hits += n if outcome is CallOutcome.HIT else 0
                cell.misses += n if outcome is CallOutcome.MISS else 0
                cell.errors += n if outcome is CallOutcome.ERROR else 0
        lat = (
            select(
                day, ProviderCallRow.provider, ProviderCallRow.operation,
                ProviderCallRow.key_slot, ProviderCallRow.latency_ms,
            )
            .where(
                *self._call_where(scope),
                ProviderCallRow.latency_ms.is_not(None),
                ProviderCallRow.outcome.in_([CallOutcome.HIT, CallOutcome.MISS, CallOutcome.ERROR]),
            )
            .limit(ROW_LIMIT)
        )  # fmt: skip
        for d, provider, operation, slot, ms in self._session.execute(lat):
            found = cells.get((_day(d), provider, operation, slot))
            if found is not None and found.latencies is not None:
                found.latencies.append(int(ms))
        return sorted(
            cells.values(), key=lambda c: (c.day, c.provider, c.operation, c.key_slot or 0)
        )

    def costs(self, scope: Scope) -> tuple[list[CostCell], list[ChargeCell], dict[str, str]]:
        """What the calls cost and what leads were charged in the period, in three queries:
        calls per workspace, provider and in-a-lead or not; lead charges per workspace and part;
        and the names of the workspaces that appear."""
        paid = ProviderCallRow.outcome.in_((CallOutcome.HIT, CallOutcome.MISS))
        unpriced = and_(paid, func.coalesce(ProviderCallRow.cost_micro_usd, 0) == 0)
        in_lead = ProviderCallRow.company_id.is_not(None)
        tokens = func.coalesce(ProviderCallRow.tokens_in, 0) + func.coalesce(
            ProviderCallRow.tokens_out, 0
        )
        calls = select(
            ProviderCallRow.workspace_id, ProviderCallRow.provider, in_lead,
            func.sum(case((paid, 1), else_=0)),
            func.sum(case((ProviderCallRow.outcome == CallOutcome.CACHE_HIT, 1), else_=0)),
            func.coalesce(func.sum(ProviderCallRow.cost_micro_usd), 0),
            func.sum(case((unpriced, 1), else_=0)),
            func.sum(case((unpriced, tokens), else_=0)),
        ).where(*self._call_where(scope)).group_by(
            ProviderCallRow.workspace_id, ProviderCallRow.provider, in_lead
        )  # fmt: skip
        cells = [
            CostCell(ws, prov, bool(lead), int(n or 0), int(hits or 0), int(cost), int(un or 0),
                     int(tok or 0))
            for ws, prov, lead, n, hits, cost, un, tok in self._session.execute(calls)
        ]  # fmt: skip
        charge_where = [
            LeadChargeRow.created_at >= scope.since,
            LeadChargeRow.created_at < scope.until,
            *self._workspaces(LeadChargeRow.workspace_id, scope),
        ]
        charges = [
            ChargeCell(ws, part, int(n), int(credits))
            for ws, part, n, credits in self._session.execute(
                select(
                    LeadChargeRow.workspace_id, LeadChargeRow.part, func.count(),
                    func.coalesce(func.sum(LeadChargeRow.credits_milli), 0),
                )
                .where(*charge_where)
                .group_by(LeadChargeRow.workspace_id, LeadChargeRow.part)
            )
        ]  # fmt: skip
        ids = {c.workspace_id for c in cells} | {c.workspace_id for c in charges}
        names: dict[str, str] = {}
        if ids:
            rows = self._session.execute(
                select(WorkspaceRow.id, WorkspaceRow.name).where(WorkspaceRow.id.in_(ids))
            )
            names = {i: n for i, n in rows}  # noqa: C416 (rows are not 2-tuples to the checker)
        return cells, charges, names

    def operation_rows(self, scope: Scope, operations: tuple[str, ...]) -> list[tuple[Any, ...]]:
        """(day, provider, operation, outcome, cost, latency, detail) of the calls of these
        operations: the waterfall and the models read the ``detail`` words. Capped."""
        stmt = (
            select(
                func.date(ProviderCallRow.created_at), ProviderCallRow.provider,
                ProviderCallRow.operation, ProviderCallRow.outcome,
                ProviderCallRow.cost_micro_usd, ProviderCallRow.latency_ms, ProviderCallRow.detail,
                ProviderCallRow.model, ProviderCallRow.tokens_in, ProviderCallRow.tokens_out,
            )
            .where(*self._call_where(scope), ProviderCallRow.operation.in_(operations))
            .limit(ROW_LIMIT)
        )  # fmt: skip
        return [
            (_day(d), p, o, out, int(cost), ms, detail, model, t_in, t_out)
            for d, p, o, out, cost, ms, detail, model, t_in, t_out in self._session.execute(stmt)
        ]

    # ---------------------------------------------------------------- discovery

    def discovery_rows(
        self, scope: Scope
    ) -> list[tuple[str, list[str], bool, bool, CandidateVerdict]]:
        """(day, sources, became a lead, passed the fit gate, verdict) per company named."""
        stmt = (
            select(
                func.date(DiscoveryCandidateRow.created_at), DiscoveryCandidateRow.sources,
                DiscoveryCandidateRow.company_id, CompanyRow.status, DiscoveryCandidateRow.verdict,
            )
            .outerjoin(
                CompanyRow,
                (CompanyRow.id == DiscoveryCandidateRow.company_id)
                & (CompanyRow.workspace_id == DiscoveryCandidateRow.workspace_id),
            )
            .where(
                DiscoveryCandidateRow.created_at >= scope.since,
                DiscoveryCandidateRow.created_at < scope.until,
                *self._workspaces(DiscoveryCandidateRow.workspace_id, scope),
            )
            .limit(ROW_LIMIT)
        )  # fmt: skip
        return [
            (_day(d), list(sources or []), company_id is not None, status in QUALIFIED, verdict)
            for d, sources, company_id, status, verdict in self._session.execute(stmt)
        ]

    def last_used(self, scope: Scope) -> dict[tuple[str, int], datetime]:
        """When each (vendor, slot) last made a call, in the scope's period."""
        stmt = (
            select(
                ProviderCallRow.provider,
                ProviderCallRow.key_slot,
                func.max(ProviderCallRow.created_at),
            )
            .where(*self._call_where(scope), ProviderCallRow.key_slot.is_not(None))
            .group_by(ProviderCallRow.provider, ProviderCallRow.key_slot)
        )
        return {(p, int(n or 0)): at for p, n, at in self._session.execute(stmt)}

    def key_days(self, scope: Scope) -> dict[tuple[str, int], dict[str, tuple[int, int]]]:
        """Per (vendor, slot) and day: (answered, refused). A call counts as answered by its key
        unless it failed; each call that skipped a key counts a refusal for that key."""
        day = func.date(ProviderCallRow.created_at)
        out: dict[tuple[str, int], dict[str, list[int]]] = {}
        answered = (
            select(day, ProviderCallRow.provider, ProviderCallRow.key_slot, func.count())
            .where(
                *self._call_where(scope),
                ProviderCallRow.key_slot.is_not(None),
                ProviderCallRow.outcome.in_([CallOutcome.HIT, CallOutcome.MISS]),
            )
            .group_by(day, ProviderCallRow.provider, ProviderCallRow.key_slot)
        )
        for d, provider, slot, n in self._session.execute(answered):
            out.setdefault((provider, int(slot or 0)), {}).setdefault(_day(d), [0, 0])[0] += n
        skipped = (
            select(day, ProviderCallRow.provider, ProviderCallRow.key_skipped)
            .where(*self._call_where(scope), ProviderCallRow.key_skipped.is_not(None))
            .limit(ROW_LIMIT)
        )
        for d, provider, text in self._session.execute(skipped):
            for part in str(text).split(","):
                if part.isdigit():
                    out.setdefault((provider, int(part)), {}).setdefault(_day(d), [0, 0])[1] += 1
        return {k: {d: (a, r) for d, (a, r) in v.items()} for k, v in out.items()}
