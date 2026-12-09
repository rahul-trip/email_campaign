"""The platform cache of public vendor answers (ADR 0055)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from outbound.db.models import ProviderCallRow, SharedCallCacheRow
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.enums import CallOutcome
from outbound.metering.metered import MeteredSearch, call_scope, public_data
from tests.db.test_metered import FakeSearch, meter


def ledger(factory: UnitOfWorkFactory, ws: str) -> list[tuple[str, CallOutcome, int]]:
    with factory(ws) as uow:
        rows = uow.session.scalars(
            select(ProviderCallRow).where(ProviderCallRow.workspace_id == ws)
        )
        return [(r.operation, r.outcome, r.cost_micro_usd) for r in rows]


def test_a_public_search_is_paid_once_for_every_workspace(
    factory: UnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    inner = FakeSearch()
    with public_data():
        MeteredSearch(inner, meter(factory, ws), shared=True).search("Acme news")
        MeteredSearch(inner, meter(factory, other_ws), shared=True).search("Acme news")
    assert inner.searches == 1
    first, second = ledger(factory, ws), ledger(factory, other_ws)
    assert [(o, c) for _, o, c in first] == [(CallOutcome.HIT, 50)]
    assert [(o, c) for _, o, c in second] == [(CallOutcome.CACHE_HIT, 0)]


def test_nothing_is_shared_outside_public_data_or_by_default(
    factory: UnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    inner = FakeSearch()
    MeteredSearch(inner, meter(factory, ws), shared=True).search("Jane Doe linkedin")
    MeteredSearch(inner, meter(factory, other_ws), shared=True).search("Jane Doe linkedin")
    with public_data():
        MeteredSearch(inner, meter(factory, ws)).search("Acme only")
        MeteredSearch(inner, meter(factory, other_ws)).search("Acme only")
    assert inner.searches == 4
    with factory(ws) as uow:
        assert uow.session.query(SharedCallCacheRow).count() == 0


def test_page_extracts_are_never_shared(factory: UnitOfWorkFactory, ws: str, other_ws: str) -> None:
    inner = FakeSearch()
    with public_data():
        MeteredSearch(inner, meter(factory, ws), shared=True).extract(["https://a.com/team"])
        MeteredSearch(inner, meter(factory, other_ws), shared=True).extract(["https://a.com/team"])
    assert inner.extracts == 2


def test_fresh_bypasses_and_an_old_answer_is_asked_again(
    factory: UnitOfWorkFactory, ws: str, other_ws: str
) -> None:
    inner = FakeSearch()
    with public_data():
        MeteredSearch(inner, meter(factory, ws), shared=True).search("Acme")
        with call_scope(fresh=True):
            MeteredSearch(inner, meter(factory, other_ws), shared=True).search("Acme")
        assert inner.searches == 2
        later = datetime.now(UTC) + timedelta(days=31)
        MeteredSearch(inner, meter(factory, ws, clock=later), shared=True).search("Acme")
    assert inner.searches == 3


def test_the_shared_table_cannot_say_which_workspace_asked() -> None:
    assert "workspace_id" not in SharedCallCacheRow.__table__.columns
    assert not any(c.name == "request" for c in SharedCallCacheRow.__table__.columns)
