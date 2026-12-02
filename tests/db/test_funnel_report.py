"""The funnel report: from a company found to a draft in Review, and which vendors fail."""

from __future__ import annotations

from outbound.db.uow import UnitOfWork, UnitOfWorkFactory
from outbound.domain.enums import (
    CallOutcome,
    CandidateVerdict,
    CompanySource,
    CompanyStatus,
    FailureKind,
    HoldReason,
    RunKind,
)
from outbound.services.reports import ReportService, outcome


def _candidate(
    uow: UnitOfWork,
    campaign_id: str,
    name: str,
    verdict: CandidateVerdict,
    score: int | None,
    company_id: str | None = None,
) -> str:
    return uow.candidates.add(
        campaign_id=campaign_id, run_id=None, name=name, name_key=name.lower(),
        verdict=verdict, screen_score=score, company_id=company_id,
    ).id  # fmt: skip


def test_a_lead_is_described_by_where_it_is() -> None:
    assert outcome(CompanyStatus.NEW, None, None) == "waiting"
    assert outcome(CompanyStatus.FAILED, None, "contacts") == "failed:contacts"
    assert (
        outcome(CompanyStatus.FAILED, None, "contacts", FailureKind.NO_PERSON)
        == "screened:no_person"
    )
    assert outcome(CompanyStatus.FAILED, None, "email", FailureKind.ERROR) == "failed:email"
    assert outcome(CompanyStatus.HELD, HoldReason.CATCH_ALL_UNVERIFIED, None) == (
        "held:catch_all_unverified"
    )
    assert outcome(CompanyStatus.COPY_READY, None, None) == "copy_ready"


def test_the_funnel_counts_what_discovery_named_what_became_leads_and_which_vendors_fail(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    with factory(ws) as uow:
        campaign = uow.campaigns.create("grid", ["CTO"])
        won = uow.companies.create(
            domain="a.io", source=CompanySource.DISCOVERY, campaign_id=campaign.id
        )
        for name, verdict, score in [
            ("A", CandidateVerdict.ACCEPTED, 80),
            ("B", CandidateVerdict.REJECTED, 30),
            ("C", CandidateVerdict.REJECTED, None),  # turned down on words, never judged
            ("D", CandidateVerdict.UNSCREENED, None),
        ]:
            _candidate(uow, campaign.id, name, verdict, score, won.id if name == "A" else None)
        failed = uow.companies.create(
            domain="b.io", source=CompanySource.DISCOVERY, campaign_id=campaign.id
        )
        uow.companies.create(domain="c.io", source=CompanySource.MANUAL, campaign_id=campaign.id)
        uow.companies.transition(
            failed.id, CompanyStatus.FAILED, expected_version=failed.row_version,
            failed_stage="contacts",
        )  # fmt: skip
        for outcome_, provider in [
            (CallOutcome.MISS, "scrubby"), (CallOutcome.ERROR, "scrubby"),
            (CallOutcome.ERROR, "scrubby"), (CallOutcome.HIT, "tavily"),
            (CallOutcome.CACHE_HIT, "tavily"),  # never reached the vendor
        ]:  # fmt: skip
            uow.calls.record(provider=provider, operation="x", request_hash="h", outcome=outcome_)
        uow.commit()
        assert won.id

    report = ReportService(factory, ws).funnel(days=7)
    assert report.named == 4 and report.judged == 2
    assert report.judged_share == 0.5 and report.lead_share == 0.25
    assert report.verdicts[CandidateVerdict.UNSCREENED] == 1
    assert report.leads == 3 and report.became_leads == 1  # 3 by any route, 1 from discovery
    assert report.outcomes == {"waiting": 2, "failed:contacts": 1}
    scrubby = next(v for v in report.vendors if v.provider == "scrubby")
    tavily = next(v for v in report.vendors if v.provider == "tavily")
    assert (scrubby.calls, scrubby.errors) == (3, 2) and round(scrubby.error_rate, 2) == 0.67
    assert (tavily.calls, tavily.errors) == (1, 0)


def test_an_empty_workspace_has_an_empty_funnel(factory: UnitOfWorkFactory, ws: str) -> None:
    report = ReportService(factory, ws).funnel()
    assert report.named == 0 and report.leads == 0 and report.vendors == []
    assert report.judged_share is None and report.lead_share is None


def test_a_deleted_lead_is_not_counted_as_having_become_one(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    """The candidate stays (it was found) but unlinked; the funnel's two counts then agree."""
    with factory(ws) as uow:
        campaign = uow.campaigns.create("grid", ["CTO"])
        kept = uow.companies.create(domain="k.io", source=CompanySource.DISCOVERY)
        gone = uow.companies.create(domain="g.io", source=CompanySource.DISCOVERY)
        _candidate(uow, campaign.id, "K", CandidateVerdict.ACCEPTED, 80, kept.id)
        gone_candidate = _candidate(uow, campaign.id, "G", CandidateVerdict.ACCEPTED, 80, gone.id)
        uow.commit()
    with factory(ws) as uow:
        uow.erasure.delete_company(gone.id, actor="user:ana", note={})
        uow.commit()
    with factory(ws) as uow:
        assert uow.candidates.get(gone_candidate).company_id is None
    report = ReportService(factory, ws).funnel(days=7)
    assert report.verdicts[CandidateVerdict.ACCEPTED] == 2  # both were accepted when found
    assert report.leads == 1 and report.became_leads == 1  # one lead is left, and it is theirs


def test_credits_no_run_made_are_counted_apart(factory: UnitOfWorkFactory, ws: str) -> None:
    from datetime import timedelta

    from outbound.db.types import utcnow

    with factory(ws) as uow:
        run_id = uow.runs.queue(RunKind.PIPELINE, {})
        for credits, run in ((5000, run_id), (2000, None), (300, None)):
            uow.calls.record(
                provider="tavily", operation="x", request_hash="h", outcome=CallOutcome.HIT,
                credits_milli=credits, run_id=run,
            )  # fmt: skip
        uow.commit()
    now = utcnow()
    report = ReportService(factory, ws).cost(now - timedelta(days=1), now + timedelta(seconds=1))
    assert report.total == 7300 and report.outside_runs == 2300
    today = ReportService(factory, ws).daily(1)[-1]
    assert today.credits_milli == 7300 and today.outside_runs_milli == 2300
