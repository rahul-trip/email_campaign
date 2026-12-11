"""A revision asked for on Review is recorded at the live model price (ADR 0065)."""

from __future__ import annotations

from sqlalchemy import select

from outbound.api.deps import ServicesFactory
from outbound.bootstrap import Container
from outbound.db.models import ProviderCallRow
from outbound.db.uow import UnitOfWorkFactory
from tests.api.test_endpoints import seed_review
from tests.stages.fakes import FakeLlm


def test_a_revision_asked_for_on_review_records_its_cost(
    container: Container, factory: UnitOfWorkFactory, ws: str
) -> None:
    _, message_id = seed_review(factory, ws)
    prices = {"fake-model": (3_000_000, 15_000_000)}
    live = ServicesFactory(container, live=lambda: (None, FakeLlm(), None, None, prices))
    live.for_tenant(ws).review.revise(message_id, "More formal, please.")
    rows = _calls(factory, ws)
    assert rows and all(r.cost_micro_usd > 0 and r.tokens_in for r in rows)


def _calls(factory: UnitOfWorkFactory, ws: str) -> list[ProviderCallRow]:
    with factory(ws) as uow:
        return list(
            uow.session.scalars(
                select(ProviderCallRow).where(ProviderCallRow.model == "fake-model")
            )
        )
