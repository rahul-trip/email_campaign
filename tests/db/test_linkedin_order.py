"""The LinkedIn list keeps a company's people together, the first choice (rank 1) first."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import update

from outbound.db.models import LinkedInMessageRow
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.actors import SYSTEM
from outbound.domain.enums import CompanySource, ContactSource, LinkedInState

T0 = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)


def _seed(factory: UnitOfWorkFactory, ws: str) -> None:
    """Alpha (fit 50) has three people; the rank 3 message is the newest of all (re-written
    later). Beta (fit 90) has two, written between Alpha's early and late messages."""
    plan = [
        ("Alpha", 50, [(1, 1), (2, 2), (3, 9)]),
        ("Beta", 90, [(1, 4), (2, 5)]),
    ]
    with factory(ws) as uow:
        for name, fit, people in plan:
            company = uow.companies.create(
                domain=f"{name.lower()}.com", source=CompanySource.MANUAL, name=name
            )
            uow.companies.update_fields(
                company.id, {"fit_score": fit}, actor=SYSTEM, expected_version=company.row_version
            )
            for rank, minute in people:
                contact = uow.contacts.add(
                    company.id, rank=rank, source=ContactSource.OPERATOR, full_name=f"{name}{rank}"
                )
                message = uow.linkedin.create(
                    company_id=company.id, contact_id=contact.id, note="n", message="m", issues=[]
                )
                uow.session.execute(
                    update(LinkedInMessageRow)
                    .where(LinkedInMessageRow.id == message.id)
                    .values(created_at=T0 + timedelta(minutes=minute))
                )
        uow.commit()


def _people(
    factory: UnitOfWorkFactory, ws: str, *, limit: int = 20, offset: int = 0, **kw: Any
) -> list[str]:
    with factory(ws) as uow:
        rows, total = uow.linkedin.page(
            LinkedInState.DRAFTED,
            limit=limit,
            offset=offset,
            **kw,
        )
        assert total == 5
        return [r.person or "" for r in rows]


A = ["Alpha1", "Alpha2", "Alpha3"]
B = ["Beta1", "Beta2"]


@pytest.mark.parametrize(
    ("kw", "expected"),
    [
        ({}, B + A),  # default: best fit first
        ({"sort": "fit"}, B + A),
        ({"sort": "fit", "direction": "asc"}, A + B),
        ({"sort": "company"}, A + B),
        ({"sort": "company", "direction": "desc"}, B + A),
        ({"sort": "newest"}, A + B),  # Alpha's newest message is the latest of all
        ({"sort": "newest", "direction": "desc"}, A + B),
        ({"sort": "newest", "direction": "asc"}, B + A),
    ],
)
def test_companies_follow_the_sort_and_people_follow_rank(
    factory: UnitOfWorkFactory, ws: str, kw: dict[str, Any], expected: list[str]
) -> None:
    _seed(factory, ws)
    assert _people(factory, ws, **kw) == expected


def test_a_page_may_cut_a_company_but_keeps_the_order(factory: UnitOfWorkFactory, ws: str) -> None:
    _seed(factory, ws)
    pages = [_people(factory, ws, limit=2, offset=o, sort="newest") for o in (0, 2, 4)]
    assert pages == [["Alpha1", "Alpha2"], ["Alpha3", "Beta1"], ["Beta2"]]


def test_one_companys_messages_list_the_first_choice_first(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    _seed(factory, ws)
    with factory(ws) as uow:
        company = uow.companies.by_domain("alpha.com")
        assert company is not None
        names = {c.id: c.full_name for c in uow.contacts.for_company(company.id)}
        got = [names[m.contact_id] for m in uow.linkedin.for_company(company.id)]
    assert got == A
