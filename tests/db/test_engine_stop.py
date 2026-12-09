"""A stopped engine: the worker does no automatic work for the workspace, upkeep goes on, and a
run a person starts still runs."""

from __future__ import annotations

from datetime import timedelta
from typing import Any, cast

import pytest
from sqlalchemy import Engine

from outbound.bootstrap import Container, container_for
from outbound.config import Settings
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.enums import EngineStop, RunStatus
from outbound.pipeline import Pipeline
from outbound.services.autodiscovery import ENGINE_STOPPED, AutoDiscovery
from outbound.services.engine import EngineError, EngineService
from outbound.services.runs import RunService
from outbound.worker import Job, Task, Worker
from tests.db.test_pipeline_e2e import ROWS, build
from tests.db.test_scheduler import Clock, queue, run_status
from tests.stages.world import World


@pytest.fixture
def worker_container(engine: Engine, platform_engine: Engine) -> Container:
    return container_for(Settings(_env_file=None), engine, platform_engine)


def stop(factory: UnitOfWorkFactory, ws: str, by: EngineStop = EngineStop.WORKSPACE) -> None:
    with factory(ws) as uow:
        uow.own_workspace.set_engine(by, by="user-1")
        uow.commit()


def test_a_stopped_workspace_gets_only_the_upkeep_on_its_timer(
    worker_container: Container, factory: UnitOfWorkFactory, ws: str
) -> None:
    done: list[str] = []

    class Ticking:
        def run(self, *, limit: int, skip_idle: bool) -> None:
            done.append("work")

        def upkeep(self) -> None:
            done.append("upkeep")

    class Assembled:
        tick = Ticking()

    stop(factory, ws)
    clock = Clock()
    worker = Worker(
        worker_container, lambda _ws: cast(Pipeline, Assembled()),
        tick_every=timedelta(minutes=15), due_check_every=timedelta(minutes=2), now=clock,
    )  # fmt: skip
    assert worker.plan() == [Job(ws, Task.TICK)]
    worker.run_once()
    assert done == ["upkeep"]
    clock.at += timedelta(minutes=3)
    assert worker.execute(Job(ws, Task.PIPELINE)) is False  # the light check moves nothing


def test_a_run_a_person_starts_still_runs_while_stopped(
    worker_container: Container, engine: Engine, factory: UnitOfWorkFactory, ws: str
) -> None:
    pipeline, _ = build(engine, factory, ws, World())
    pipeline.intake.run(ROWS)
    stop(factory, ws)
    run_id = queue(factory, ws)
    Worker(worker_container, lambda _ws: pipeline, tick_every=None).run_once()
    assert run_status(factory, ws, run_id) is RunStatus.SUCCEEDED


def test_automatic_discovery_waits_while_stopped(factory: UnitOfWorkFactory, ws: str) -> None:
    stop(factory, ws)
    discovery = AutoDiscovery(factory, ws, RunService(factory, ws))
    assert discovery.state().reason == ENGINE_STOPPED
    assert discovery.queue_due() is None


def test_an_admin_stops_and_starts_it_but_not_over_the_staff(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    engine = EngineService(factory, ws)
    assert engine.state().running
    stopped = engine.stop("admin-1")
    assert not stopped.running and stopped.stopped_by is EngineStop.WORKSPACE
    assert engine.start("admin-1").running
    stop(factory, ws, EngineStop.PLATFORM)
    with pytest.raises(EngineError, match="staff"):
        engine.start("admin-1")
    assert engine.stop("admin-1").stopped_by is EngineStop.PLATFORM  # left as the staff set it


def test_upkeep_runs_only_the_mailbox_jobs(factory: UnitOfWorkFactory, ws: str) -> None:
    from outbound.runner.tick import Tick

    ran: list[str] = []

    class Named:
        def __init__(self, name: str) -> None:
            self.name = name

        def run(self) -> dict[str, int]:
            ran.append(self.name)
            return {}

    names = ("catch_all_poll", "sent_sync", "inbox_sync", "mailbox_health", "auto_approve",
             "credit_resume")  # fmt: skip

    class NoRunner:
        def recover_stale_rewrites(self) -> int:
            return 0

    tick = Tick(factory, ws, cast(Any, NoRunner()), [Named(n) for n in names])
    report = tick.upkeep()
    assert ran == ["sent_sync", "inbox_sync", "mailbox_health"]
    assert report.pipeline is None and report.retried == 0
