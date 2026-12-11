"""A rewrite that never finishes (the writer fails, the worker restarts) gives the note back."""

from __future__ import annotations

from datetime import timedelta

from outbound.db.types import utcnow
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.enums import CompanyStatus, MessageState
from outbound.runner.guards import Guards
from outbound.runner.runner import Runner
from outbound.services.review import ReviewService
from outbound.stages.base import StageContext, StageResult
from tests.db.test_review_and_deliver import copy_ready


class RaisingCopy:
    name = "copy"
    input_status = CompanyStatus.EMAIL_READY
    guard_policy = False
    spends = False
    needs_profile = False

    def handle(self, ctx: StageContext) -> StageResult:
        raise RuntimeError("the writer model is down")


def _waiting(factory: UnitOfWorkFactory, ws: str, company_id: str) -> list:  # type: ignore[type-arg]
    with factory(ws) as uow:
        return [
            m for m in uow.messages.for_company(company_id) if m.state is MessageState.GENERATED
        ]


def test_a_failed_rewrite_returns_the_earlier_note(factory: UnitOfWorkFactory, ws: str) -> None:
    company_id, message_id = copy_ready(factory, ws)
    ReviewService(factory, ws).rewrite(message_id)
    Runner(factory, ws, [RaisingCopy()], Guards()).run_pipeline()
    with factory(ws) as uow:
        assert uow.companies.get(company_id).status is CompanyStatus.COPY_READY
        old = uow.messages.get(message_id)
    assert old.state is MessageState.CANCELLED  # the earlier draft is never changed
    (back,) = _waiting(factory, ws, company_id)
    assert back.generated_body == old.generated_body
    assert "The rewrite did not finish; your earlier note is kept" in str(back.lint_report)
    assert back.lint_report and back.lint_report["flagged"] is True


def test_a_restart_leaves_a_stale_rewrite_that_is_recovered(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    company_id, message_id = copy_ready(factory, ws)
    ReviewService(factory, ws).rewrite(message_id)
    runner = Runner(factory, ws, [], Guards())
    assert runner.recover_stale_rewrites() == 0  # just asked: still in flight
    later = utcnow() + timedelta(minutes=30)
    runner = Runner(factory, ws, [], Guards(), now=lambda: later)
    assert runner.recover_stale_rewrites() == 1
    with factory(ws) as uow:
        assert uow.companies.get(company_id).status is CompanyStatus.COPY_READY
    assert len(_waiting(factory, ws, company_id)) == 1
    assert runner.recover_stale_rewrites() == 0


def test_a_rewrite_in_flight_is_listed_until_its_note_comes_back(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    """Review reads this after a reload, so the note stays on screen as "Rewriting"."""
    company_id, message_id = copy_ready(factory, ws)
    review = ReviewService(factory, ws)
    assert review.rewriting() == []
    review.rewrite(message_id)
    (item,) = review.rewriting()
    assert item.message.id == message_id
    assert item.company.id == company_id
    assert review.queue() == []  # it is not waiting for review meanwhile
    Runner(factory, ws, [RaisingCopy()], Guards()).run_pipeline()  # the earlier note comes back
    assert review.rewriting() == []
    assert [i.company.id for i in review.queue()] == [company_id]


def test_an_archived_lead_is_not_listed_as_rewriting(factory: UnitOfWorkFactory, ws: str) -> None:
    company_id, message_id = copy_ready(factory, ws)
    ReviewService(factory, ws).rewrite(message_id)
    with factory(ws) as uow:
        uow.companies.set_archived(company_id, True, actor="operator")
        uow.commit()
    assert ReviewService(factory, ws).rewriting() == []
