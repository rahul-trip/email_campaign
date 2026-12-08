"""What each route Today calls costs the database: statements run and connections checked out.

Behind a hosted pooler every statement is a round trip (about 30 ms) and every checkout can
wait for a free connection, so these are the numbers that decide how fast the first screen
appears. The ceilings are generous (a little above what was measured after the changes of
2026-12-04) and exist to stop a new loop or a new transaction per call from creeping in.

Set ``PERF_REPORT=/path/file.md`` to write the table of what was measured.
"""

from __future__ import annotations

import os
import threading
from dataclasses import dataclass, field

import pytest
from sqlalchemy import Engine, event

from outbound.db.platform import PlatformUnitOfWorkFactory
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.enums import MembershipRole, WorkspaceKind
from outbound.services.workspaces import create_workspace
from tests.api.conftest import Api, add_user, sign_in
from tests.api.seeker_walk import _app, seed

# The routes the web app calls when Today opens (the shell, then the page).
TODAY = (
    "/api/auth/me",
    "/api/me/notifications",
    "/api/integrations/mcp",
    "/api/settings/sender-profile",
    "/api/setup",
    "/api/reports/daily?days=14",
    "/api/runs",
    "/api/status",
    "/api/reports/sources",
    "/api/reports/fit",
    "/api/engine",
    "/api/companies?plan=any&plan_due=true&sort=updated&limit=5",
    "/api/review?limit=10&best=true&slim=true",
    "/api/settings/workspace",
    "/api/linkedin?state=drafted&hot=true&limit=10",
    "/api/settings/campaigns",
    "/api/targets/waiting",
    "/api/runs/auto-discovery",
    "/api/usage",
)

# Statements and checkouts allowed per route: (statements, checkouts). Measured on 2026-12-04
# after the changes (see docs/technical/tech-debt-and-risks.md) with 2 to 3 statements of slack,
# which also covers the ``set_config`` Postgres adds to each tenant transaction. Before them a
# route took up to 18 statements and 7 checkouts; a plain read was 7 statements and 5 checkouts.
DEFAULT_CEILING = (8, 3)
CEILINGS: dict[str, tuple[int, int]] = {
    "/api/integrations/mcp": (11, 4),
    "/api/setup": (14, 3),
    "/api/reports/daily": (11, 3),
    "/api/status": (13, 3),
    "/api/review": (14, 3),
    "/api/runs/auto-discovery": (16, 3),
    "/api/usage": (18, 3),
    "/api/companies": (9, 3),
}


@dataclass
class Counter:
    statements: int = 0
    checkouts: int = 0
    sql: list[str] = field(default_factory=list)
    lock: threading.Lock = field(default_factory=threading.Lock)

    def reset(self) -> None:
        with self.lock:
            self.statements = self.checkouts = 0
            self.sql = []


def watch(*engines: Engine) -> Counter:
    """Count every statement and every pool checkout on these engines from now on."""
    counter = Counter()

    def statement(_conn, _cursor, sql, _params, _context, _many) -> None:  # type: ignore[no-untyped-def]
        with counter.lock:
            counter.statements += 1
            counter.sql.append(sql)

    def checkout(*_args) -> None:  # type: ignore[no-untyped-def]
        with counter.lock:
            counter.checkouts += 1

    for engine in {id(e): e for e in engines}.values():
        event.listen(engine, "before_cursor_execute", statement)
        event.listen(engine, "checkout", checkout)
    return counter


def measure(client: Api, counter: Counter, paths: tuple[str, ...]) -> dict[str, tuple[int, int]]:
    found = {}
    for path in paths:
        counter.reset()
        response = client.get(path)
        assert response.status_code == 200, (path, response.text)
        found[path] = (counter.statements, counter.checkouts)
    return found


def _write(title: str, rows: dict[str, tuple[int, int]]) -> None:
    target = os.environ.get("PERF_REPORT")
    if not target:
        return
    with open(target, "a") as out:
        out.write(f"\n### {title}\n\n| route | statements | checkouts |\n|---|---|---|\n")
        for path, (statements, checkouts) in rows.items():
            out.write(f"| {path} | {statements} | {checkouts} |\n")
        out.write(
            f"| **total** | {sum(s for s, _ in rows.values())} "
            f"| {sum(c for _, c in rows.values())} |\n"
        )


def _check(rows: dict[str, tuple[int, int]]) -> None:
    for path, (statements, checkouts) in rows.items():
        top_s, top_c = CEILINGS.get(path.split("?")[0], DEFAULT_CEILING)
        assert statements <= top_s, f"{path}: {statements} statements, ceiling {top_s}"
        assert checkouts <= top_c, f"{path}: {checkouts} checkouts, ceiling {top_c}"


@pytest.fixture
def fresh_seeker(
    engine: Engine,
    platform_engine: Engine,
    factory: UnitOfWorkFactory,
    platform: PlatformUnitOfWorkFactory,
) -> tuple[Api, Counter]:
    ws = create_workspace(factory, platform, "Fresh Jo", kind=WorkspaceKind.JOB_SEEKER).id
    app = _app(engine)
    add_user(app, "fresh@jobs.example", ws, MembershipRole.ADMIN)
    client = sign_in(app, "fresh@jobs.example", ws)
    return client, watch(engine, platform_engine)


def test_a_fresh_job_seekers_first_screen_costs(fresh_seeker: tuple[Api, Counter]) -> None:
    client, counter = fresh_seeker
    rows = measure(client, counter, TODAY)
    _write("fresh job seeker", rows)
    _check(rows)


def test_a_sellers_first_screen_costs(
    engine: Engine,
    platform_engine: Engine,
    factory: UnitOfWorkFactory,
    platform: PlatformUnitOfWorkFactory,
) -> None:
    seeded = seed(WorkspaceKind.SELLER, engine, factory, platform)
    # The first load after setup also records "finished onboarding", once per workspace: the
    # ceiling is for every load after that.
    seeded.client.get("/api/setup")
    counter = watch(engine, platform_engine)
    rows = measure(seeded.client, counter, TODAY)
    _write("seller with data", rows)
    _check(rows)
