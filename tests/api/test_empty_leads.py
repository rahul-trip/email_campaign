"""Staff empty a workspace's leads to start fresh: every lead and what was found for it goes; the
profile, campaigns and suppressions stay. Never a customer's button."""

from __future__ import annotations

from fastapi import FastAPI

from outbound.api.deps import Services
from outbound.domain.enums import PlatformRole
from tests.api.conftest import Api, add_user, sign_in


def _staff(app: FastAPI) -> Api:
    add_user(app, "staff@outbound.example", platform_role=PlatformRole.ADMIN)
    return sign_in(app, "staff@outbound.example")


def _stop(staff: Api, services: Services) -> str:
    """Stop the workspace's automatic work (emptying requires it); returns its slug."""
    base = f"/api/admin/customers/{services.workspace_id}"
    assert staff.post(f"{base}/engine", json={"running": False}).status_code == 200
    return str(staff.get(base).json()["row"]["slug"])


def test_staff_empty_every_lead_and_keep_profile_campaign_and_suppressions(
    api: Api, app_and_services: tuple[FastAPI, Services]
) -> None:
    app, services = app_and_services
    for site in ("acme.com", "globex.com"):
        assert api.post("/api/targets", json={"website": site}).status_code < 300
    api.put("/api/settings/sender-profile", json={"legal_name": "Kept Ltd"})
    api.post("/api/settings/suppressions", json={"kind": "domain", "value": "optedout.com"})
    campaigns = api.get("/api/settings/campaigns").json()
    assert api.get("/api/companies").json()["total"] == 2

    staff = _staff(app)
    slug = _stop(staff, services)
    url = f"/api/admin/customers/{services.workspace_id}/empty-leads"
    assert staff.post(url, json={"confirm": "wrong"}).status_code == 422
    assert api.get("/api/companies").json()["total"] == 2  # nothing happened

    done = staff.post(url, json={"confirm": slug, "note": "fresh start after a new profile"})
    assert done.status_code == 200 and done.json()["companies"] == 2
    assert api.get("/api/companies").json()["total"] == 0
    assert api.get("/api/settings/sender-profile").json()["legal_name"] == "Kept Ltd"
    assert api.get("/api/settings/campaigns").json() == campaigns
    # the opt-out list stays (it keeps only fingerprints, so count it)
    assert len(api.get("/api/settings/suppressions").json()) == 1
    # a lead can be added again afterwards
    assert api.post("/api/targets", json={"website": "acme.com"}).status_code < 300


def test_a_customer_cannot_empty_their_leads(
    api: Api, app_and_services: tuple[FastAPI, Services]
) -> None:
    _, services = app_and_services
    url = f"/api/admin/customers/{services.workspace_id}/empty-leads"
    assert api.post(url, json={"confirm": "x"}).status_code in (401, 403)


def test_it_waits_while_a_run_is_active(
    api: Api, app_and_services: tuple[FastAPI, Services]
) -> None:
    app, services = app_and_services
    api.post("/api/targets", json={"website": "acme.com"})
    assert api.post("/api/runs", json={"limit": 5}).status_code == 202  # queued
    staff = _staff(app)
    slug = _stop(staff, services)
    refused = staff.post(
        f"/api/admin/customers/{services.workspace_id}/empty-leads", json={"confirm": slug}
    )
    assert refused.status_code == 409 and refused.json()["code"] == "run_active"


def test_what_was_found_for_the_leads_is_kept_by_the_directory_first(
    api: Api, app_and_services: tuple[FastAPI, Services]
) -> None:
    """Emptying is not saying what vendors proved is wrong (ADR 0056): a verified address, a
    LinkedIn-only person and the company's facts reach the shared directory before they go."""
    from datetime import UTC, datetime

    from outbound.domain.enums import CompanySource, ContactSource, EmailStatus, Provenance
    from outbound.services.directory import DirectoryService

    app, services = app_and_services
    with services.container.uow(services.workspace_id) as uow:
        company = uow.companies.create(domain="acme.com", source=CompanySource.MANUAL, name="Acme")
        jane = uow.contacts.add(
            company.id, rank=1, source=ContactSource.SITE, full_name="Jane Doe",
            first_name="Jane", last_name="Doe", linkedin_url="https://www.linkedin.com/in/jane-doe",
        )  # fmt: skip
        uow.emails.add(
            jane.id, "jane.doe@acme.com", Provenance.API_DATABASE,
            status=EmailStatus.VALID, verified_by="zerobounce",
        )  # fmt: skip
        uow.contacts.add(
            company.id, rank=2, source=ContactSource.SEARCH, full_name="Kim Lee",
            first_name="Kim", last_name="Lee", linkedin_url="https://www.linkedin.com/in/kim-lee",
        )  # fmt: skip
        uow.commit()
    staff = _staff(app)
    slug = _stop(staff, services)
    url = f"/api/admin/customers/{services.workspace_id}/empty-leads"
    assert staff.post(url, json={"confirm": slug}).status_code == 200
    DirectoryService(services.container.platform, finder_price_micro_usd=0).run()
    now = datetime.now(UTC)
    with services.container.uow(services.workspace_id) as uow:
        assert uow.companies.by_domain("acme.com") is None  # the workspace keeps nothing
        people = {p.full_name for p in uow.directory.people_at("acme.com", now)}
        hit = uow.directory.find_email("acme.com", "Jane", "Doe", now)
    assert people == {"Jane Doe", "Kim Lee"}
    assert hit is not None and hit.email == "jane.doe@acme.com"


def test_it_needs_automatic_work_stopped_first(
    api: Api, app_and_services: tuple[FastAPI, Services]
) -> None:
    app, services = app_and_services
    api.post("/api/targets", json={"website": "acme.com"})
    staff = _staff(app)
    slug = staff.get(f"/api/admin/customers/{services.workspace_id}").json()["row"]["slug"]
    url = f"/api/admin/customers/{services.workspace_id}/empty-leads"
    refused = staff.post(url, json={"confirm": slug})
    assert refused.status_code == 409 and refused.json()["code"] == "engine_running"
    assert api.get("/api/companies").json()["total"] == 1


def test_an_opt_out_with_no_address_stays_suppressed_and_is_never_added_again(
    api: Api, app_and_services: tuple[FastAPI, Services]
) -> None:
    from outbound.domain.enums import CompanySource, ContactSource, ContactStatus

    app, services = app_and_services
    link = "https://www.linkedin.com/in/opted-out-person"
    with services.container.uow(services.workspace_id) as uow:
        company = uow.companies.create(domain="acme.com", source=CompanySource.MANUAL, name="Acme")
        person = uow.contacts.add(
            company.id, rank=1, source=ContactSource.SEARCH, full_name="Opted Out",
            linkedin_url=link,
        )  # fmt: skip
        # opted out before LinkedIn suppressions existed: only the contact row remembered it
        uow.contacts.transition(person.id, ContactStatus.OPTED_OUT, actor="test", reason="t")
        uow.commit()
    staff = _staff(app)
    slug = _stop(staff, services)
    url = f"/api/admin/customers/{services.workspace_id}/empty-leads"
    assert staff.post(url, json={"confirm": slug}).status_code == 200
    with services.container.uow(services.workspace_id) as uow:
        assert uow.suppressions.is_linkedin_suppressed(link)
        assert uow.suppressions.is_linkedin_suppressed("linkedin.com/in/Opted-Out-Person/")
        # research would skip them: save_people never adds a suppressed profile
        from outbound.stages.research.graph import Person
        from outbound.stages.research.stage import save_people

        again = uow.companies.create(domain="acme.com", source=CompanySource.MANUAL, name="Acme")
        assert save_people(uow, again.id, (Person(name="Opted Out", linkedin_url=link),)) == 0


def test_a_vendor_call_about_no_lead_keeps_its_answer_and_the_purge_is_audited_first(
    api: Api, app_and_services: tuple[FastAPI, Services]
) -> None:
    from sqlalchemy import text

    app, services = app_and_services
    api.post("/api/targets", json={"website": "acme.com"})
    with services.container.uow(services.workspace_id) as uow:
        uow.session.execute(
            text(
                "INSERT INTO provider_calls (id, workspace_id, provider, operation, request_hash, "
                "outcome, cost_micro_usd, credits_milli, response, created_at) VALUES "
                "('call-brief', :w, 'llm', 'chat', 'h1', 'hit', 10, 0, '{\"brief\": 1}', "
                "CURRENT_TIMESTAMP)"
            ),
            {"w": services.workspace_id},
        )
        uow.commit()
    staff = _staff(app)
    slug = _stop(staff, services)
    url = f"/api/admin/customers/{services.workspace_id}/empty-leads"
    assert staff.post(url, json={"confirm": slug}).status_code == 200
    with services.container.uow(services.workspace_id) as uow:
        kept = uow.session.execute(
            text("SELECT response FROM provider_calls WHERE id = 'call-brief'")
        ).scalar_one()
    assert kept is not None  # not paid for again
    audit = staff.get(f"/api/admin/customers/{services.workspace_id}").json()["activity"]
    assert any(a["action"] == "leads_emptied" for a in audit)


def test_an_opt_out_suppresses_the_linkedin_profile_too(
    api: Api, app_and_services: tuple[FastAPI, Services]
) -> None:
    from outbound.domain.enums import CompanySource, ContactSource

    _, services = app_and_services
    link = "https://www.linkedin.com/in/no-address-person"
    with services.container.uow(services.workspace_id) as uow:
        company = uow.companies.create(domain="acme.com", source=CompanySource.MANUAL, name="Acme")
        person = uow.contacts.add(
            company.id, rank=1, source=ContactSource.SEARCH, full_name="No Address",
            linkedin_url=link,
        )  # fmt: skip
        uow.commit()
    assert api.post(f"/api/contacts/{person.id}/suppress").status_code == 200
    with services.container.uow(services.workspace_id) as uow:
        assert uow.suppressions.is_linkedin_suppressed(link)
