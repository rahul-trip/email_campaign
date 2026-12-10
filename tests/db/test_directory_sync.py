"""Syncing what workspaces already hold into the shared directory (ADR 0056): for the whole
platform or one customer, sellers and job seekers alike, and only what changed on a repeat."""

from __future__ import annotations

from datetime import UTC, datetime

from outbound.db.models import DirectoryAnswerRow, DirectoryCompanyRow
from outbound.db.platform import PlatformUnitOfWorkFactory
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.actors import SYSTEM
from outbound.domain.enums import (
    CallOutcome,
    CandidateVerdict,
    CompanySource,
    ContactSource,
    EmailStatus,
    Provenance,
    WorkspaceKind,
)
from outbound.services.directory import DirectoryService


def service(platform: PlatformUnitOfWorkFactory) -> DirectoryService:
    return DirectoryService(platform, finder_price_micro_usd=0)


def seeker(platform: PlatformUnitOfWorkFactory) -> str:
    with platform() as p:
        made = p.workspaces.create("Sam", {}, {}, kind=WorkspaceKind.JOB_SEEKER)
        p.commit()
    return made.id


def holdings(factory: UnitOfWorkFactory, ws: str, domain: str, first: str) -> None:
    """What a past run left behind: a researched company, a verified person, a person known only
    by LinkedIn, a discovered company and two vendor answers (one a model's, never shared)."""
    with factory(ws) as uow:
        company = uow.companies.create(domain=domain, source=CompanySource.MANUAL, name="Acme")
        uow.companies.update_fields(
            company.id,
            {"research": {"summary": f"{domain} makes billing software", "hooks": "private"},
             "email_pattern": "{first}.{last}"},
            actor=SYSTEM, expected_version=company.row_version,
        )  # fmt: skip
        proven = uow.contacts.add(
            company.id, rank=1, source=ContactSource.SITE, full_name=f"{first} Doe",
            first_name=first, last_name="Doe", linkedin_url=f"https://www.linkedin.com/in/{first.lower()}-doe",
        )  # fmt: skip
        uow.emails.add(
            proven.id, f"{first.lower()}.doe@{domain}", Provenance.API_DATABASE,
            status=EmailStatus.VALID, verified_by="zerobounce",
        )  # fmt: skip
        uow.contacts.add(
            company.id, rank=2, source=ContactSource.SEARCH, full_name="Kim Lee",
            first_name="Kim", last_name="Lee", linkedin_url="https://www.linkedin.com/in/kim-lee",
        )  # fmt: skip
        campaign = uow.campaigns.create("grid", ["CTO"])
        uow.candidates.add(
            campaign_id=campaign.id, run_id=None, name="Beta", name_key="beta",
            verdict=CandidateVerdict.REJECTED, domain=f"beta-{domain}",
            description="Grid analytics",
        )  # fmt: skip
        for operation, provider in (("search", "tavily"), ("complete", "deepinfra")):
            uow.calls.record(
                provider=provider, operation=operation, request_hash=f"{operation}-{domain}",
                outcome=CallOutcome.HIT, response={"text": f"about {domain}"},
                company_id=company.id,
            )  # fmt: skip
        uow.commit()


def test_one_sync_shares_everything_every_customer_holds_of_both_kinds(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    job_seeker = seeker(platform)
    holdings(factory, ws, "acme.com", "Jane")
    holdings(factory, job_seeker, "gridco.io", "Ravi")
    result = service(platform).sync()
    assert result.counts == {
        "emails": 2, "profiles": 4, "companies": 2, "candidates": 2, "answers": 2
    }  # fmt: skip
    service(platform).run()
    now = datetime.now(UTC)
    with factory(other_ws) as uow:
        acme = {(p.full_name, p.linkedin_url) for p in uow.directory.people_at("acme.com", now)}
        hit = uow.directory.find_email("gridco.io", "Ravi", "Doe", now)
    assert acme == {
        ("Jane Doe", "https://www.linkedin.com/in/jane-doe"),  # address and profile
        ("Kim Lee", "https://www.linkedin.com/in/kim-lee"),  # a profile, no address
    }
    assert hit is not None and hit.email == "ravi.doe@gridco.io"
    with platform() as p:
        companies = {c.domain: c.details or {} for c in p.session.query(DirectoryCompanyRow)}
        patterns = {c.domain: c.email_pattern for c in p.session.query(DirectoryCompanyRow)}
        answers = [
            (a.operation, a.answers.get("mapped")) for a in p.session.query(DirectoryAnswerRow)
        ]
    assert companies["acme.com"]["description"] == "acme.com makes billing software"
    assert "hooks" not in companies["acme.com"]  # written for one workspace's brief
    assert patterns["acme.com"] == "{first}.{last}"
    assert companies["beta-gridco.io"]["description"] == "Grid analytics"
    assert sorted(answers) == [("search", True), ("search", True)]  # no model reply


def test_a_repeat_shares_only_what_changed_and_full_shares_all_again(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str
) -> None:
    holdings(factory, ws, "acme.com", "Jane")
    svc = service(platform)
    svc.sync()
    assert sum(svc.sync().counts.values()) == 0
    assert svc.sync(full=True).counts["emails"] == 1


def test_staff_ask_for_one_customer_and_the_worker_pass_runs_it(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    holdings(factory, ws, "acme.com", "Jane")
    holdings(factory, other_ws, "gridco.io", "Ravi")
    svc = service(platform)
    status = svc.request_sync(ws, full=False, by="staff-1")
    assert [(r.workspace_id, r.full) for r in status.pending] == [(ws, False)]
    svc.run()
    status = svc.sync_status()
    assert status.pending == []
    assert status.last is not None
    assert (status.last.workspace_id, status.last.workspaces) == (ws, 1)
    assert status.last.counts["emails"] == 1
    with factory(ws) as uow:  # the other customer was not read
        assert uow.directory.find_email("gridco.io", "Ravi", "Doe", datetime.now(UTC)) is None
