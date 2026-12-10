"""What came of a company, for a job seeker (``lead_outcomes``, migration 0049): set, changed,
cleared, kept apart from the lead's version, scoped to its workspace and deleted with the lead.
Also the one definition of "contacted" the filter and the report share."""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine, inspect

from outbound.db import migrate
from outbound.db.errors import NotFound
from outbound.db.platform import PlatformUnitOfWorkFactory
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.enums import (
    SEEKER_OUTCOMES,
    SELLER_OUTCOMES,
    CompanySource,
    ContactSource,
    LeadOutcome,
    LinkedInState,
    MessageState,
    Provenance,
    WorkspaceKind,
)
from outbound.services.leads import LeadService, OutcomeNotForWorkspace
from outbound.services.workspaces import create_workspace
from tests.db.conftest import make_workspace


@pytest.fixture
def ws(factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory) -> str:
    """A job seeker's workspace: most of these tests record the job seeker's four outcomes."""
    return create_workspace(factory, platform, "Jo Jobs", kind=WorkspaceKind.JOB_SEEKER).id


@pytest.fixture
def seller_ws(platform: PlatformUnitOfWorkFactory) -> str:
    return make_workspace(platform, "sellers")


def lead(factory: UnitOfWorkFactory, ws: str, domain: str = "acme.com") -> str:
    with factory(ws) as uow:
        company = uow.companies.create(domain=domain, source=CompanySource.MANUAL)
        uow.commit()
        return company.id


def reach(
    factory: UnitOfWorkFactory,
    ws: str,
    company_id: str,
    *,
    email: MessageState | None = None,
    linkedin: LinkedInState | None = None,
) -> None:
    """Write an email in this state, and a LinkedIn message in that one, at the company."""
    with factory(ws) as uow:
        contact = uow.contacts.add(
            company_id, rank=1, source=ContactSource.OPERATOR, full_name="Sam"
        )
        if email is not None:
            address = uow.emails.add(
                contact.id, f"sam@{company_id[-8:]}.example", Provenance.API_DATABASE
            )
            uow.messages.create(
                company_id=company_id, contact_id=contact.id, contact_email_id=address.id,
                step=0, subject="Hello", generated_body="Hi", state=email,
            )  # fmt: skip
        if linkedin is not None:
            written = uow.linkedin.create(
                company_id=company_id, contact_id=contact.id, note="n", message="m", issues=[]
            )
            if linkedin is LinkedInState.SENT:
                uow.linkedin.transition(written.id, LinkedInState.SENT, actor="user:ana")
        uow.commit()


def events(leads: LeadService, company_id: str) -> list[tuple[str, dict[str, object]]]:
    return [
        (e.type, e.data) for e in leads.timeline(company_id) if e.type.startswith("lead_outcome")
    ]


def test_an_outcome_is_set_changed_cleared_and_set_again_with_the_events_each_writes(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    company_id = lead(factory, ws)
    leads = LeadService(factory, ws, actor="user:ana")
    first = leads.set_outcome(company_id, LeadOutcome.REPLIED)
    assert first is not None and first.outcome is LeadOutcome.REPLIED and first.set_by == "user:ana"
    changed = leads.set_outcome(company_id, LeadOutcome.INTERVIEW)
    assert changed is not None and changed.outcome is LeadOutcome.INTERVIEW
    assert leads.detail(company_id).outcome == changed
    assert leads.outcomes([company_id])[company_id].outcome is LeadOutcome.INTERVIEW
    assert leads.set_outcome(company_id, None) is None
    assert leads.outcomes() == {} and leads.detail(company_id).outcome is None
    assert leads.set_outcome(company_id, None) is None  # clearing nothing writes nothing
    leads.set_outcome(company_id, LeadOutcome.NO)
    assert events(leads, company_id) == [
        ("lead_outcome_set", {"outcome": "replied", "from": None}),
        ("lead_outcome_set", {"outcome": "interview", "from": "replied"}),
        ("lead_outcome_cleared", {"from": "interview"}),
        ("lead_outcome_set", {"outcome": "no", "from": None}),
    ]


def test_the_same_value_again_writes_nothing(factory: UnitOfWorkFactory, ws: str) -> None:
    company_id = lead(factory, ws)
    leads = LeadService(factory, ws)
    before = leads.set_outcome(company_id, LeadOutcome.NOT_HERE)
    again = leads.set_outcome(company_id, LeadOutcome.NOT_HERE)
    assert again == before  # not even the time moved
    assert len(events(leads, company_id)) == 1


@pytest.mark.parametrize("outcome", SEEKER_OUTCOMES, ids=lambda o: o.value)
def test_each_of_the_job_seekers_four_values_is_kept(
    factory: UnitOfWorkFactory, ws: str, outcome: LeadOutcome
) -> None:
    company_id = lead(factory, ws)
    leads = LeadService(factory, ws)
    leads.set_outcome(company_id, outcome)
    assert leads.outcomes([company_id])[company_id].outcome is outcome
    with factory(ws) as uow:
        assert uow.lead_outcomes.counts()[outcome.value] == 1


@pytest.mark.parametrize("outcome", SELLER_OUTCOMES, ids=lambda o: o.value)
def test_each_of_the_sellers_four_values_is_kept(
    factory: UnitOfWorkFactory, seller_ws: str, outcome: LeadOutcome
) -> None:
    company_id = lead(factory, seller_ws)
    leads = LeadService(factory, seller_ws)
    leads.set_outcome(company_id, outcome)
    assert leads.outcomes([company_id])[company_id].outcome is outcome
    with factory(seller_ws) as uow:
        assert uow.lead_outcomes.counts(SELLER_OUTCOMES)[outcome.value] == 1


def test_each_kind_refuses_the_others_values_and_writes_nothing(
    factory: UnitOfWorkFactory, ws: str, seller_ws: str
) -> None:
    assert set(SEEKER_OUTCOMES) | set(SELLER_OUTCOMES) == set(LeadOutcome)  # six in all
    seeker_lead, seller_lead = lead(factory, ws), lead(factory, seller_ws)
    for outcome in (LeadOutcome.MEETING, LeadOutcome.NOT_NOW):
        with pytest.raises(OutcomeNotForWorkspace):
            LeadService(factory, ws).set_outcome(seeker_lead, outcome)
    for outcome in (LeadOutcome.INTERVIEW, LeadOutcome.NOT_HERE):
        with pytest.raises(OutcomeNotForWorkspace):
            LeadService(factory, seller_ws).set_outcome(seller_lead, outcome)
    assert LeadService(factory, ws).outcomes() == {}
    assert LeadService(factory, seller_ws).outcomes() == {}


def test_an_unknown_company_is_not_found(factory: UnitOfWorkFactory, ws: str) -> None:
    with pytest.raises(NotFound):
        LeadService(factory, ws).set_outcome("nope", LeadOutcome.NO)


def test_setting_an_outcome_does_not_touch_the_leads_version(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    company_id = lead(factory, ws)
    with factory(ws) as uow:
        before = uow.companies.get(company_id).row_version
    leads = LeadService(factory, ws)
    leads.set_outcome(company_id, LeadOutcome.REPLIED)
    leads.set_outcome(company_id, None)
    leads.set_outcome(company_id, LeadOutcome.NO)
    with factory(ws) as uow:
        assert uow.companies.get(company_id).row_version == before  # the engine is not disturbed


def test_an_outcome_belongs_to_its_workspace(
    factory: UnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    company_id = lead(factory, ws)
    LeadService(factory, ws).set_outcome(company_id, LeadOutcome.INTERVIEW)
    other = LeadService(factory, other_ws)
    assert other.outcomes() == {}
    assert other.outcomes([company_id]) == {}
    with factory(other_ws) as uow:
        assert uow.lead_outcomes.counts()["contacted"] == 0
    with pytest.raises(NotFound):  # another workspace cannot record on this company
        other.set_outcome(company_id, LeadOutcome.NO)


def test_an_outcome_goes_with_its_lead_and_its_workspace(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    gone, kept = lead(factory, ws, "gone.com"), lead(factory, ws, "kept.com")
    leads = LeadService(factory, ws)
    leads.set_outcome(gone, LeadOutcome.NO)
    leads.set_outcome(kept, LeadOutcome.REPLIED)
    with factory(ws) as uow:
        uow.erasure.delete_company(gone, actor="user:ana", note={})
        uow.commit()
    assert set(leads.outcomes()) == {kept}
    with factory(ws) as uow:
        counts = uow.erasure.purge_workspace()
        uow.commit()
    assert counts["lead_outcomes"] == 1 and leads.outcomes() == {}


# ------------------------------------------------------------------------------- contacted


def shown(leads: LeadService, outcome: str) -> set[str]:
    items, total = leads.search(outcome=outcome, limit=200)
    assert total == len(items)
    return {c.id for c in items}


def test_contacted_counts_a_sent_email_and_a_sent_linkedin_message_but_not_a_draft(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    emailed, messaged, both = (lead(factory, ws, f"{n}.com") for n in ("emailed", "li", "both"))
    draft, in_mailbox, written, untouched = (
        lead(factory, ws, f"{n}.com") for n in ("draft", "mailbox", "written", "untouched")
    )
    reach(factory, ws, emailed, email=MessageState.SENT)
    reach(factory, ws, messaged, linkedin=LinkedInState.SENT)
    reach(factory, ws, both, email=MessageState.SENT, linkedin=LinkedInState.SENT)
    reach(factory, ws, draft, email=MessageState.GENERATED)
    reach(factory, ws, in_mailbox, email=MessageState.DRAFTED)  # a draft in the mailbox
    reach(factory, ws, written, linkedin=LinkedInState.DRAFTED)
    leads = LeadService(factory, ws)
    assert shown(leads, "none") == {emailed, messaged, both}  # a company with both counts once
    with factory(ws) as uow:
        counts = uow.lead_outcomes.counts()
    assert counts["contacted"] == 3 and counts["waiting"] == 3
    assert untouched not in shown(leads, "none")


def test_an_outcome_alone_makes_a_company_contacted_and_the_figures_add_up(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    names = ["a", "b", "c", "d", "e", "f"]
    ids = {n: lead(factory, ws, f"{n}.com") for n in names}
    leads = LeadService(factory, ws)
    leads.set_outcome(ids["a"], LeadOutcome.REPLIED)  # never emailed: the outcome counts
    reach(factory, ws, ids["b"], email=MessageState.SENT)
    leads.set_outcome(ids["b"], LeadOutcome.INTERVIEW)  # counted once, under interview only
    leads.set_outcome(ids["c"], LeadOutcome.NOT_HERE)
    leads.set_outcome(ids["d"], LeadOutcome.NO)
    reach(factory, ws, ids["e"], linkedin=LinkedInState.SENT)  # waiting
    with factory(ws) as uow:
        counts = uow.lead_outcomes.counts(SEEKER_OUTCOMES)
    assert counts == {
        "contacted": 5, "waiting": 1, "replied": 1, "interview": 1, "not_here": 1, "no": 1,
    }  # fmt: skip
    assert counts["contacted"] == counts["waiting"] + sum(counts[o.value] for o in SEEKER_OUTCOMES)


def test_the_list_filter_for_each_value_any_and_none(factory: UnitOfWorkFactory, ws: str) -> None:
    ids = {o: lead(factory, ws, f"{o.value}.com") for o in SEEKER_OUTCOMES}
    waiting, never = lead(factory, ws, "waiting.com"), lead(factory, ws, "never.com")
    reach(factory, ws, waiting, email=MessageState.SENT)
    leads = LeadService(factory, ws)
    for outcome, company_id in ids.items():
        leads.set_outcome(company_id, outcome)
    for outcome, company_id in ids.items():
        assert shown(leads, outcome.value) == {company_id}
    assert shown(leads, "any") == set(ids.values())
    assert shown(leads, "none") == {waiting}  # contacted, nothing recorded; never is neither
    assert never not in shown(leads, "any") | shown(leads, "none")


def test_the_filter_sees_only_its_own_workspace(
    factory: UnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    company_id = lead(factory, ws)
    LeadService(factory, ws).set_outcome(company_id, LeadOutcome.REPLIED)
    other = LeadService(factory, other_ws)
    assert shown(other, "any") == set() and shown(other, "none") == set()


# ------------------------------------------------------------------------------- migration


def test_migration_0049_goes_up_and_down(fresh_url: str) -> None:
    def tables() -> set[str]:
        engine = create_engine(fresh_url)
        try:
            return set(inspect(engine).get_table_names())
        finally:
            engine.dispose()

    migrate.upgrade(fresh_url, "0048")
    assert "lead_outcomes" not in tables()
    migrate.upgrade(fresh_url)
    assert "lead_outcomes" in tables()
    migrate.downgrade(fresh_url, "0048")
    assert "lead_outcomes" not in tables()
    migrate.upgrade(fresh_url)
    assert "lead_outcomes" in tables()


def test_migration_0058_widens_the_outcome_check_to_six_values_and_back(fresh_url: str) -> None:
    def allowed() -> str:
        engine = create_engine(fresh_url)
        try:
            checks = inspect(engine).get_check_constraints("lead_outcomes")
            return " ".join(str(c["sqltext"]) for c in checks)
        finally:
            engine.dispose()

    migrate.upgrade(fresh_url)
    assert all(f"'{o.value}'" in allowed() for o in LeadOutcome)
    migrate.downgrade(fresh_url, "0057")
    assert "'meeting'" not in allowed() and "'not_now'" not in allowed()
    assert "'interview'" in allowed()
    migrate.upgrade(fresh_url)
    assert "'not_now'" in allowed()
