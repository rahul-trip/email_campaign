"""The customer's reports count AI credits as usage counts them (ADR 0045): since per-lead
pricing a call carries no credits, so every figure for a period is the period's lead charges
plus the per-call credits of calls made before them, and a lead charge falls on the day it was
charged."""

from __future__ import annotations

from datetime import timedelta

from outbound.db.models import LeadChargeRow
from outbound.db.types import utcnow
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.enums import CallOutcome, CompanySource, LeadChargePart, RunKind
from outbound.services.reports import ReportService


def _lead(factory: UnitOfWorkFactory, ws: str, domain: str) -> str:
    with factory(ws) as uow:
        company = uow.companies.create(domain=domain, source=CompanySource.MANUAL)
        uow.commit()
    return company.id


def _seed(factory: UnitOfWorkFactory, ws: str) -> tuple[str, str]:
    """One lead reached in a run (4 + 6), one researched with no run (4), and an old per-call
    charge of 0.5 on a third lead, all today; plus a charge three days ago."""
    reached, researched, old, earlier = (
        _lead(factory, ws, d) for d in ("a.io", "b.io", "c.io", "d.io")
    )
    with factory(ws) as uow:
        run_id = uow.runs.queue(RunKind.PIPELINE, {})
        uow.lead_charges.charge(reached, LeadChargePart.RESEARCHED, run_id)
        uow.lead_charges.charge(reached, LeadChargePart.REACHED, run_id)
        uow.lead_charges.charge(researched, LeadChargePart.RESEARCHED)
        uow.calls.record(
            provider="tavily", operation="search", request_hash="h", outcome=CallOutcome.HIT,
            credits_milli=500, company_id=old, run_id=run_id,
        )  # fmt: skip
        uow.calls.record(
            provider="tavily", operation="search", request_hash="i", outcome=CallOutcome.HIT,
            credits_milli=0, company_id=reached, run_id=run_id,
        )  # fmt: skip
        uow.session.add(
            LeadChargeRow(
                workspace_id=ws, company_id=earlier,
                part=LeadChargePart.RESEARCHED, credits_milli=4000,
                created_at=utcnow() - timedelta(days=3),
            )
        )  # fmt: skip
        uow.commit()
    return reached, researched


def test_the_cost_report_counts_lead_charges_as_usage_does(
    factory: UnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    _seed(factory, ws)
    _seed(factory, other_ws)  # another workspace's charges never count
    now = utcnow()
    since, until = now - timedelta(days=1), now + timedelta(seconds=1)
    report = ReportService(factory, ws).cost(since, until)
    assert report.lead_charges == 14_000  # 10 for the lead reached, 4 for the one researched
    assert report.by_provider == {"tavily": 500}  # only the old per-call credits
    assert report.total == 14_500
    assert report.prospects == 3  # leads with credits: two charged, one by an old call
    assert report.per_prospect == 14_500 // 3
    assert report.outside_runs == 4_000  # the researched lead was charged with no run
    with factory(ws) as uow:
        assert report.total == uow.usage.credits_used(since, until)


def test_the_daily_report_puts_each_lead_charge_on_its_day(
    factory: UnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    _seed(factory, ws)
    _seed(factory, other_ws)
    days = ReportService(factory, ws).daily(5)
    assert [d.credits_milli for d in days] == [0, 4_000, 0, 0, 14_500]
    assert days[-1].outside_runs_milli == 4_000
    with factory(ws) as uow:
        start = utcnow().replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=4)
        used = uow.usage.credits_used(start, utcnow() + timedelta(seconds=1))
    assert sum(d.credits_milli for d in days) == used


def test_a_leads_summary_counts_its_charges(factory: UnitOfWorkFactory, ws: str) -> None:
    reached, researched = _seed(factory, ws)
    found = ReportService(factory, ws).lead_summaries([reached, researched])
    assert found[reached].credits_milli == 10_000
    assert found[researched].credits_milli == 4_000
