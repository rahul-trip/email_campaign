"""A job seeker's search report (PDF): the data read from a seeded workspace, the download route,
who may use it, and the staff route with its audit row. Every person and company is invented."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi import FastAPI

from outbound.api.app import create_app
from outbound.api.deps import ServicesFactory
from outbound.bootstrap import Container
from outbound.db.errors import NotFound
from outbound.domain.actors import SYSTEM
from outbound.domain.enums import (
    CandidateVerdict,
    CompanySource,
    ContactSource,
    ContactStatus,
    EmailStatus,
    MembershipRole,
    PlatformRole,
    Provenance,
    WorkspaceKind,
)
from outbound.domain.enums import (
    CompanyStatus as C,
)
from outbound.providers.adapters.transactional_email import LogEmail
from outbound.services.seeker_report import ReportData, SeekerReport
from outbound.services.seeker_report_pdf import render_pdf, report_html
from outbound.services.workspaces import create_workspace
from tests.api.conftest import Api, add_user, sign_in
from tests.stages.fakes import FakeLlm

PROFILE: dict[str, Any] = {
    "signature_name": "Riya Example",
    "signature_title": "Total Rewards Lead",
    "roles_sought": ["Total Rewards Manager", "Compensation Manager"],
    "technologies": ["Workday", "Excel"],
    "location": "Pune, India",
    "geographic_focus": ["Pune", "India"],
    "notice_period": "60 days",
    "narrative": "I run pay and benefits programs and want a larger team.",
    "value_propositions": ["Cut payroll errors by 40%"],
    "track": "corporate",
}
BODY = (
    "Hi Sam, I saw the Total Rewards Manager role in Pune and I have run pay programs for"
    " 9 years. Is your team the right place to ask?\n\nBest,\nRiya"
)


def role(title: str, place: str, **more: Any) -> dict[str, Any]:
    return {
        "title": title,
        "place": place,
        "remote": "yes" if place == "Remote" else "no",
        "team": "",
        "published": "2026-12-01",
        "url": f"https://jobs.example/{title.replace(' ', '-')}",
        "source": "board",
        "match": False,  # stored flags are stale: the report scores again
        **more,
    }


def seed(container: Container, workspace_id: str) -> None:
    """A job seeker's workspace with a good lead holding an email and a LinkedIn note, a lead
    screened out, an archived lead, and a company discovery passed on."""
    c = container.uow
    with c(workspace_id) as uow:
        uow.own_workspace.set_sender_profile(PROFILE)
        campaign = uow.campaigns.active()
        assert campaign is not None
        good = uow.companies.create(
            domain="northwind.example", source=CompanySource.MANUAL, name="Northwind"
        )
        version = good.row_version
        for step in (C.RESEARCHED, C.QUALIFIED, C.CONTACTS_FOUND, C.EMAIL_READY, C.COPY_READY):
            version = uow.companies.transition(good.id, step, expected_version=version).row_version
        uow.companies.update_fields(
            good.id,
            {
                "fit_score": 82,
                "research": {
                    "summary": "Northwind makes payroll software for mid-size firms.",
                    "hooks": ["It opened a Pune office in 2026."],
                    "news_items": [
                        {
                            "headline": "Northwind opens Pune office",
                            "url": "https://news.example/northwind",
                            "date": "2026-11-20",
                        }
                    ],
                    "qualification": {
                        "criteria": [
                            {"criterion": "Has an HR team", "verdict": "met", "kind": "must_have"},
                            {"criterion": "Hires in India", "verdict": "unknown", "kind": "signal"},
                        ]
                    },
                    "open_roles": [
                        role("Total Rewards Manager", "Pune"),
                        role("Compensation Manager", "Remote"),
                        role("Sales Executive", "Pune"),
                        role("Total Rewards Director", "Berlin, Germany"),
                    ],
                },
            },
            actor=SYSTEM,
            expected_version=version,
        )
        hr = uow.contacts.add(
            good.id,
            rank=1,
            source=ContactSource.SITE,
            full_name="Sam Sample",
            title="Head of People",
            linkedin_url="https://www.linkedin.com/in/sam-sample-example",
            status=ContactStatus.ACTIVE,
        )
        cto = uow.contacts.add(
            good.id,
            rank=2,
            source=ContactSource.SITE,
            full_name="Tia Tester",
            title="Chief Technology Officer",
            status=ContactStatus.ACTIVE,
        )
        address = uow.emails.add(
            cto.id,
            "tia@northwind.example",
            Provenance.API_DATABASE,
            status=EmailStatus.VALID,
            is_primary=True,
        )
        uow.messages.create(
            company_id=good.id,
            contact_id=cto.id,
            contact_email_id=address.id,
            step=0,
            subject="Total Rewards Manager role",
            generated_body=BODY,
            lint_report={"flagged": False},
        )
        uow.linkedin.create(
            company_id=good.id,
            contact_id=hr.id,
            note="Hi Sam, I applied to your Pune role. Happy to connect.",
            message="Thanks for connecting. Could we talk for ten minutes?",
            issues=[],
        )
        out = uow.companies.create(
            domain="contoso.example", source=CompanySource.MANUAL, name="Contoso"
        )
        uow.companies.update_fields(
            out.id,
            {"fit_reason": "A staffing agency, not an employer.", "fit_score": 12},
            actor=SYSTEM,
            expected_version=out.row_version,
        )
        v = uow.companies.get(out.id).row_version
        uow.companies.transition(out.id, C.RESEARCHED, expected_version=v)
        v = uow.companies.get(out.id).row_version
        uow.companies.transition(out.id, C.DISQUALIFIED, expected_version=v)
        gone = uow.companies.create(
            domain="hidden.example", source=CompanySource.MANUAL, name="Hidden Co"
        )
        uow.companies.set_archived(gone.id, True, actor=SYSTEM)
        uow.candidates.add(
            campaign_id=campaign.id,
            run_id=None,
            name="Fabrikam",
            name_key="fabrikam",
            verdict=CandidateVerdict.REJECTED,
            domain="fabrikam.example",
            screen_score=20,
            reason="Builds hardware, no HR team.",
        )
        uow.commit()


@pytest.fixture
def seeker_ws(container: Container) -> Any:
    made = create_workspace(
        container.uow, container.platform, "Riya Example", kind=WorkspaceKind.JOB_SEEKER
    )
    seed(container, made.id)
    return made


def build(container: Container, workspace_id: str) -> ReportData:
    return SeekerReport(container.uow, workspace_id).build()


def test_the_data_scores_roles_again_and_ranks_them(container: Container, seeker_ws: Any) -> None:
    data = build(container, seeker_ws.id)
    titles = [r.title for r in data.roles]
    assert "Sales Executive" not in titles  # not in her field, whatever was stored
    assert titles[0] == "Total Rewards Manager"  # same line of work, in Pune
    assert data.cards and data.cards[0].contact is not None
    assert data.cards[0].contact.name == "Sam Sample"
    assert data.name == "Riya Example" and data.notice == "60 days"


def test_emails_carry_a_badge_and_a_plain_reason(container: Container, seeker_ws: Any) -> None:
    data = build(container, seeker_ws.id)
    assert len(data.emails) == 1
    mail = data.emails[0]
    assert mail.badge == "Check first"  # a CTO, for a corporate-track seeker
    assert "not to HR" in mail.reasons[0]
    assert mail.body == BODY and mail.to_address == "tia@northwind.example"


def test_notes_files_and_lists(container: Container, seeker_ws: Any) -> None:
    data = build(container, seeker_ws.id)
    assert [g.company for g in data.notes] == ["Northwind"]
    assert data.notes[0].notes[0].person.linkedin.startswith("https://www.linkedin.com/")
    assert [f.name for f in data.files] == ["Northwind"]
    f = data.files[0]
    assert f.news[0].url == "https://news.example/northwind"
    assert [c.verdict for c in f.criteria] == ["met", "unknown"]
    assert [s.name for s in data.screened_out] == ["Contoso"]
    assert [p.name for p in data.passed_on] == ["Fabrikam"]
    everything = report_html(data)
    assert "Hidden Co" not in everything  # archived leads are left out
    assert data.tiles[1][0] == 0  # the one email is "Check first", not ready
    assert data.steps


def test_the_html_has_no_outside_address_but_links(container: Container, seeker_ws: Any) -> None:
    html = report_html(build(container, seeker_ws.id))
    assert "<img" not in html and "@import" not in html and "url(" not in html
    assert 'href="https://news.example/northwind"' in html


def test_a_seller_has_no_report(container: Container) -> None:
    seller = create_workspace(container.uow, container.platform, "Seller Co")
    with pytest.raises(NotFound):
        build(container, seller.id)


def test_the_pdf_is_made(container: Container, seeker_ws: Any) -> None:
    pdf = render_pdf(build(container, seeker_ws.id))
    assert pdf.startswith(b"%PDF") and len(pdf) > 3000


# ------------------------------------------------------------------ the routes


@pytest.fixture
def app(container: Container, outbox: LogEmail) -> FastAPI:
    """An app whose tenant routes serve any workspace."""
    return create_app(ServicesFactory(container, writer=FakeLlm()), web_dist=None, email=outbox)


@pytest.fixture
def riya(app: FastAPI, seeker_ws: Any) -> Api:
    add_user(app, "riya@jobs.example", seeker_ws.id, MembershipRole.ADMIN)
    return sign_in(app, "riya@jobs.example", seeker_ws.id)


def test_a_job_seeker_downloads_the_pdf(riya: Api) -> None:
    response = riya.get("/api/report/job-search.pdf")
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"].startswith(
        'attachment; filename="job-search-report-'
    )
    assert response.content.startswith(b"%PDF")


def test_a_seller_is_told_plainly_it_is_not_available(app: FastAPI, container: Container) -> None:
    seller = create_workspace(container.uow, container.platform, "Seller Co")
    add_user(app, "boss@seller.example", seller.id, MembershipRole.ADMIN)
    response = sign_in(app, "boss@seller.example", seller.id).get("/api/report/job-search.pdf")
    assert response.status_code == 404
    assert "job search workspaces" in response.json()["detail"]


def test_someone_in_another_workspace_cannot_read_it(
    app: FastAPI, container: Container, seeker_ws: Any
) -> None:
    other = create_workspace(container.uow, container.platform, "Other Co")
    add_user(app, "stranger@elsewhere.example", other.id, MembershipRole.ADMIN)
    stranger = sign_in(app, "stranger@elsewhere.example", seeker_ws.id)  # not their workspace
    assert stranger.get("/api/report/job-search.pdf").status_code in (403, 404)


def test_staff_download_any_report_and_it_is_audited(
    app: FastAPI, container: Container, seeker_ws: Any
) -> None:
    add_user(app, "ops@platform.example", platform_role=PlatformRole.ADMIN)
    staff = sign_in(app, "ops@platform.example")
    response = staff.get(f"/api/admin/workspaces/{seeker_ws.id}/report/job-search.pdf")
    assert response.status_code == 200, response.text
    assert response.content.startswith(b"%PDF")
    with container.identity() as ids:
        rows = [
            e
            for e in ids.audit.recent(workspace_id=seeker_ws.id, limit=50)
            if e["action"] == "job_search_report_downloaded_by_staff"
        ]
    assert len(rows) == 1
    assert "Riya" not in str(rows[0]["data"])  # who and where, never the content


def test_the_staff_route_needs_the_admin_permission(riya: Api, seeker_ws: Any) -> None:
    assert riya.get(f"/api/admin/workspaces/{seeker_ws.id}/report/job-search.pdf").status_code in (
        401,
        403,
    )
