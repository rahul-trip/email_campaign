"""GET /api/review reads a fixed number of statements however many drafts wait, and the slim
list is what the Review page loads first (the research record comes with the chosen draft)."""

from __future__ import annotations

import os
import time

import pytest
from sqlalchemy import Engine, MetaData, Table, select, text

from outbound.db.platform import PlatformUnitOfWorkFactory
from outbound.db.session import WORKSPACE_SETTING
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.enums import WorkspaceKind
from outbound.domain.ids import new_id
from tests.api.seeker_walk import seed
from tests.api.test_request_cost import watch


def _clone_waiting(engine: Engine, ws: str, copies: int) -> None:
    """Copy the first waiting draft, with its lead, person and address, ``copies`` times."""
    meta = MetaData()
    tables = {
        n: Table(n, meta, autoload_with=engine)
        for n in ("companies", "contacts", "contact_emails", "messages")
    }
    with engine.begin() as conn:
        if engine.dialect.name == "postgresql":  # row-level security: say which workspace
            conn.execute(text("SELECT set_config(:n, :v, true)"), {"n": WORKSPACE_SETTING, "v": ws})
        message = conn.execute(
            select(tables["messages"]).where(
                tables["messages"].c.workspace_id == ws, tables["messages"].c.state == "generated"
            )
        ).first()
        assert message is not None
        row = {
            "companies": message.company_id,
            "contacts": message.contact_id,
            "contact_emails": message.contact_email_id,
        }
        found = {
            n: dict(conn.execute(select(t).where(t.c.id == row[n])).one()._mapping)
            for n, t in tables.items()
            if n != "messages"
        }
        base = dict(message._mapping)
        for n in range(copies):
            new = {k: new_id() for k, v in row.items()}
            company = {**found["companies"], "id": new["companies"], "domain": f"bulk{n}.io"}
            contact = {
                **found["contacts"],
                "id": new["contacts"],
                "company_id": new["companies"],
            }
            address = {
                **found["contact_emails"],
                "id": new["contact_emails"],
                "contact_id": new["contacts"],
                "company_id": new["companies"],
                "email": f"bulk{n}@bulk{n}.io",
            }
            conn.execute(tables["companies"].insert().values(**company))
            conn.execute(tables["contacts"].insert().values(**_fit(contact, tables["contacts"])))
            conn.execute(
                tables["contact_emails"].insert().values(**_fit(address, tables["contact_emails"]))
            )
            conn.execute(
                tables["messages"]
                .insert()
                .values(
                    **{
                        **base,
                        "id": new_id(),
                        "company_id": new["companies"],
                        "contact_id": new["contacts"],
                        "contact_email_id": new["contact_emails"],
                        "rfc_message_id": None,
                    }
                )
            )


def _fit(values: dict[str, object], table: Table) -> dict[str, object]:
    return {k: v for k, v in values.items() if k in table.c}


@pytest.mark.parametrize("kind", [WorkspaceKind.SELLER, WorkspaceKind.JOB_SEEKER])
def test_the_queue_costs_the_same_for_three_drafts_or_thirty(
    kind: WorkspaceKind,
    engine: Engine,
    platform_engine: Engine,
    factory: UnitOfWorkFactory,
    platform: PlatformUnitOfWorkFactory,
) -> None:
    seeded = seed(kind, engine, factory, platform)
    seeded.client.get("/api/setup")
    counter = watch(engine, platform_engine)
    path = "/api/review?slim=true"

    def cost() -> tuple[int, int, float]:
        counter.reset()
        began = time.perf_counter()
        body = seeded.client.get(path)
        took = time.perf_counter() - began
        assert body.status_code == 200
        return counter.statements, len(body.json()), took

    cost()  # warm
    few, few_items, few_took = cost()
    _clone_waiting(engine, seeded.ws, 30)
    many, many_items, many_took = cost()
    assert many_items >= few_items + 20
    assert many == few, f"{few} statements for {few_items} items, {many} for {many_items}"
    assert many <= 14
    full = seeded.client.get("/api/review")
    slim = seeded.client.get(path)
    assert len(full.content) >= len(slim.content)
    if target := os.environ.get("PERF_REPORT"):
        with open(target, "a") as out:
            out.write(
                f"| review {kind.value} | {few_items} items {few} stmts {few_took * 1000:.0f} ms"
                f" | {many_items} items {many} stmts {many_took * 1000:.0f} ms"
                f" | bytes full {len(full.content)} slim {len(slim.content)} |\n"
            )
