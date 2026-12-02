"""A person's own next step for a lead (``lead_plans``, ADR 0041): set, replaced, cleared,
kept apart from the lead's version, scoped to its workspace and deleted with the lead."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from outbound.db.errors import NotFound
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.enums import CompanySource, PlanChoice
from outbound.services.leads import LeadService


def lead(factory: UnitOfWorkFactory, ws: str, domain: str = "acme.com") -> str:
    with factory(ws) as uow:
        company = uow.companies.create(domain=domain, source=CompanySource.MANUAL)
        uow.commit()
        return company.id


def test_a_plan_is_set_replaced_and_cleared_with_events(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    company_id = lead(factory, ws)
    leads = LeadService(factory, ws, actor="user:ana")
    until = datetime(2027, 3, 1, tzinfo=UTC)
    plan = leads.set_plan(company_id, PlanChoice.SKIP, note="  call back\n in March ", until=until)
    assert plan is not None and plan.choice is PlanChoice.SKIP and plan.note == "call back in March"
    assert plan.until == until and plan.set_by == "user:ana"
    again = leads.set_plan(company_id, PlanChoice.APPROVE)
    assert again is not None and again.choice is PlanChoice.APPROVE and again.until is None
    assert leads.plans([company_id])[company_id].choice is PlanChoice.APPROVE
    assert leads.detail(company_id).plan == again
    assert leads.set_plan(company_id, None) is None
    assert leads.plans([company_id]) == {} and leads.detail(company_id).plan is None
    kinds = [e.type for e in leads.timeline(company_id) if e.type.startswith("lead_plan")]
    assert kinds.count("lead_plan_set") == 2 and "lead_plan_cleared" in kinds


def test_setting_a_plan_does_not_touch_the_leads_version(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    company_id = lead(factory, ws)
    with factory(ws) as uow:
        before = uow.companies.get(company_id).row_version
    LeadService(factory, ws).set_plan(company_id, PlanChoice.WAIT, note="after the call")
    with factory(ws) as uow:
        assert uow.companies.get(company_id).row_version == before  # the engine is not disturbed


def test_a_plan_belongs_to_its_workspace(
    factory: UnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    company_id = lead(factory, ws)
    LeadService(factory, ws).set_plan(company_id, PlanChoice.SKIP)
    assert LeadService(factory, other_ws).plans() == {}
    with pytest.raises(NotFound):  # another workspace cannot plan this lead
        LeadService(factory, other_ws).set_plan(company_id, PlanChoice.SKIP)


def test_a_plan_goes_with_its_lead_and_its_workspace(factory: UnitOfWorkFactory, ws: str) -> None:
    gone, kept = lead(factory, ws, "gone.com"), lead(factory, ws, "kept.com")
    leads = LeadService(factory, ws)
    leads.set_plan(gone, PlanChoice.SKIP)
    leads.set_plan(kept, PlanChoice.APPROVE)
    with factory(ws) as uow:
        uow.erasure.delete_company(gone, actor="user:ana", note={})
        uow.commit()
    assert set(leads.plans()) == {kept}
    with factory(ws) as uow:
        counts = uow.erasure.purge_workspace()
        uow.commit()
    assert counts["lead_plans"] == 1 and leads.plans() == {}
