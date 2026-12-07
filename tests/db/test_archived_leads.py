"""An archived lead is out of the lists, counts and queues, and the engine does not work on it;
restoring it leaves it as it was (ADR 0049)."""

from __future__ import annotations

from datetime import timedelta

import pytest

from outbound.db.errors import NotFound
from outbound.db.types import utcnow
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.enums import (
    CompanyStatus,
    EntityType,
    HoldReason,
    LinkedInState,
    MessageState,
    UsageStep,
)
from outbound.domain.outcomes import Bucket
from outbound.runner.guards import Guards
from outbound.runner.runner import Outcome, Runner
from outbound.services.leads import LeadService
from outbound.services.privacy import PrivacyService
from outbound.services.reports import ReportService
from outbound.services.review import ReviewError, ReviewService
from outbound.stages.base import StageContext, StageResult
from outbound.stages.deliver import DeliverStage
from outbound.stages.mailboxes import one
from tests.db.test_review_and_deliver import FakeMailbox, company, copy_ready, message
from tests.db.test_runner import FakeStage, add_company, make_runner

C = CompanyStatus


def archive(factory: UnitOfWorkFactory, ws: str, *ids: str) -> tuple[int, int]:
    return LeadService(factory, ws).set_archived(list(ids), True)


def restore(factory: UnitOfWorkFactory, ws: str, *ids: str) -> tuple[int, int]:
    return LeadService(factory, ws).set_archived(list(ids), False)


def events(factory: UnitOfWorkFactory, ws: str, company_id: str) -> list[str]:
    with factory(ws) as uow:
        return [e.type for e in uow.events.for_entity(EntityType.COMPANY, company_id)]


def test_archiving_changes_no_status_writes_an_event_and_skips_what_it_cannot_change(
    factory: UnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    mine, _ = copy_ready(factory, ws)
    theirs, _ = copy_ready(factory, other_ws)
    before = company(factory, ws, mine)

    assert archive(factory, ws, mine, mine, theirs, "nope") == (1, 2)
    after = company(factory, ws, mine)
    assert after.archived_at is not None
    assert (after.status, after.next_action_at) == (before.status, before.next_action_at)
    assert company(factory, other_ws, theirs).archived_at is None
    assert archive(factory, ws, mine) == (0, 1)
    assert restore(factory, other_ws, mine) == (0, 1)

    assert restore(factory, ws, mine) == (1, 0)
    assert company(factory, ws, mine).archived_at is None
    assert events(factory, ws, mine)[-2:] == ["archived", "unarchived"]


def test_an_archived_lead_leaves_the_lists_counts_and_review_queue_until_restored(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    company_id, message_id = copy_ready(factory, ws)
    with factory(ws) as uow:
        row = uow.companies.get(company_id)
        uow.companies.update_fields(
            company_id, {"fit_score": 90}, actor="system", expected_version=row.row_version
        )
        contact_id = uow.contacts.for_company(company_id)[0].id
        uow.linkedin.create(
            company_id=company_id, contact_id=contact_id, note="n", message="m", issues=[]
        )
        uow.commit()
    reports = ReportService(factory, ws)
    queue = ReviewService(factory, ws)

    def seen() -> tuple[int, int, int, int, int, int]:
        with factory(ws) as uow:
            listed = uow.companies.search()[1]
            linkedin = uow.linkedin.page(LinkedInState.DRAFTED, limit=10, offset=0)[1]
        status = reports.status()
        return (
            listed,
            status.waiting_for_review,
            status.waiting_hot,
            status.buckets[Bucket.READY],
            len(queue.queue()),
            linkedin,
        )

    assert seen() == (1, 1, 1, 1, 1, 1)
    archive(factory, ws, company_id)
    assert seen() == (0, 0, 0, 0, 0, 0)
    assert reports.quality().companies == 0
    assert reports.fit().scored == 0
    with factory(ws) as uow:
        assert uow.companies.search(archived=True)[1] == 1
        assert uow.companies.search(archived=None)[1] == 1
        assert uow.companies.by_domain("acme.com") is not None  # discovery will not add it again
    with pytest.raises(ReviewError, match="archived"):
        queue.approve(message_id)
    assert message(factory, ws, message_id).state is MessageState.GENERATED

    restore(factory, ws, company_id)
    assert seen() == (1, 1, 1, 1, 1, 1)


def test_no_pick_of_due_work_takes_an_archived_lead(factory: UnitOfWorkFactory, ws: str) -> None:
    new = add_company(factory, ws, "new.com")
    failed = add_company(factory, ws, "failed.com")
    held = add_company(factory, ws, "held.com")
    parked = add_company(factory, ws, "parked.com")
    with factory(ws) as uow:
        row = uow.companies.get(failed)
        uow.companies.transition(
            failed, C.FAILED, expected_version=row.row_version, failed_stage="research"
        )
        row = uow.companies.get(held)
        row = uow.companies.transition(held, C.RESEARCHED, expected_version=row.row_version)
        uow.companies.transition(
            held,
            C.HELD,
            expected_version=row.row_version,
            hold_reason=HoldReason.CATCH_ALL_RESOLVING,
        )
        uow.companies.wait_for_credit(parked, UsageStep.RESEARCH)
        uow.commit()
    assert archive(factory, ws, new, failed, held, parked) == (4, 0)

    stage = FakeStage("research", C.NEW, C.RESEARCHED)
    runner = make_runner(factory, ws, [stage])
    with factory(ws) as uow:
        later = utcnow() + timedelta(days=30)
        for status in C:
            assert uow.companies.due(status, 10, later) == []
        assert not uow.companies.any_due(list(C), later)
        assert uow.companies.due_held(HoldReason.CATCH_ALL_RESOLVING, 10, later) == []
        assert uow.companies.waiting_for_credits() == []
    assert not runner.has_due_work()
    assert runner.retry_failed() == 0
    runner.run_pipeline()
    assert stage.seen == []

    restore(factory, ws, new, parked)
    assert company(factory, ws, parked).credit_wait_step is UsageStep.RESEARCH  # as it was
    runner.run_pipeline()
    assert stage.seen == ["new.com"]


def test_a_lead_archived_after_it_was_listed_is_not_worked_on(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    company_id = add_company(factory, ws, "acme.com")
    archive(factory, ws, company_id)
    stage = FakeStage("research", C.NEW, C.RESEARCHED)
    runner = make_runner(factory, ws, [stage])
    assert runner._process(stage, company_id, "run") is Outcome.SKIPPED
    assert stage.seen == []


@pytest.mark.parametrize("breaks", [False, True])
def test_a_lead_archived_while_a_stage_works_on_it_keeps_its_state(
    factory: UnitOfWorkFactory, ws: str, breaks: bool
) -> None:
    company_id = add_company(factory, ws, "acme.com")

    def archived_meanwhile(ctx: StageContext) -> StageResult | None:
        archive(factory, ws, company_id)
        if breaks:
            raise RuntimeError("boom")
        return None

    stage = FakeStage("research", C.NEW, C.RESEARCHED, action=archived_meanwhile)
    report = make_runner(factory, ws, [stage]).run_pipeline()
    after = company(factory, ws, company_id)
    assert (after.status, after.attempts, after.failed_stage) == (C.NEW, 0, None)
    assert report.count("research", Outcome.SKIPPED) == 1


def test_an_approved_email_of_an_archived_lead_is_not_saved_to_the_mailbox(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    company_id, message_id = copy_ready(factory, ws)
    ReviewService(factory, ws).approve(message_id)
    mailbox = FakeMailbox()
    runner = Runner(factory, ws, [DeliverStage(one(mailbox))], Guards())

    archive(factory, ws, company_id)
    runner.run_pipeline()
    assert mailbox.appends == 0
    assert message(factory, ws, message_id).state is MessageState.APPROVED

    restore(factory, ws, company_id)
    runner.run_pipeline()
    assert mailbox.appends == 1
    assert message(factory, ws, message_id).state is MessageState.DRAFTED


def test_an_archived_lead_can_still_be_deleted(factory: UnitOfWorkFactory, ws: str) -> None:
    company_id, _ = copy_ready(factory, ws)
    archive(factory, ws, company_id)
    PrivacyService(factory, ws, None).delete_lead(company_id, confirm_domain="acme.com")
    with pytest.raises(NotFound):
        company(factory, ws, company_id)


def test_a_person_on_an_archived_lead_can_still_be_forgotten(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    company_id, message_id = copy_ready(factory, ws)
    archive(factory, ws, company_id)
    PrivacyService(factory, ws, None).forget("jane@acme.com")
    assert message(factory, ws, message_id).state is MessageState.CANCELLED
    assert company(factory, ws, company_id).status is C.SUPPRESSED
