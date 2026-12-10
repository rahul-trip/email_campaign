"""Automatic discovery pauses for a workspace nobody has used for six days (decision 105)."""

from __future__ import annotations

from datetime import timedelta

from outbound.db.types import utcnow
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.enums import EngineStop
from outbound.services.autodiscovery import ENGINE_STOPPED, IDLE, IDLE_DAYS, AutoDiscovery
from outbound.services.runs import RunMode, RunRequest, RunService
from tests.db.test_autodiscovery import Clock, auto, campaign


def test_six_days_without_use_pauses_the_automatic_search(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    campaign(factory, ws)
    clock = Clock()
    service = auto(factory, ws, clock)
    clock.at += timedelta(days=IDLE_DAYS, minutes=1)
    assert service.state().reason == IDLE
    assert service.queue_due() is None


def test_five_days_without_use_does_not(factory: UnitOfWorkFactory, ws: str) -> None:
    campaign(factory, ws)
    clock = Clock()
    clock.at += timedelta(days=IDLE_DAYS - 1)
    assert auto(factory, ws, clock).state().reason != IDLE


def test_a_fresh_workspace_is_not_idle(factory: UnitOfWorkFactory, ws: str) -> None:
    campaign(factory, ws)
    with factory(ws) as uow:
        workspace = uow.workspace()
    assert workspace is not None and workspace.last_used_at is not None
    assert auto(factory, ws).state().reason != IDLE


def test_use_brings_the_search_back(factory: UnitOfWorkFactory, ws: str) -> None:
    campaign(factory, ws)
    clock = Clock()
    service = auto(factory, ws, clock)
    clock.at += timedelta(days=IDLE_DAYS + 1)
    assert service.state().reason == IDLE
    with factory(ws) as uow:
        assert uow.own_workspace.touch_used(clock.at, timedelta(hours=1))
        uow.commit()
    assert service.state().reason != IDLE


def test_the_stamp_is_written_at_most_once_an_hour(factory: UnitOfWorkFactory, ws: str) -> None:
    now = utcnow() + timedelta(hours=2)
    hour = timedelta(hours=1)
    with factory(ws) as uow:
        assert uow.own_workspace.touch_used(now, hour) is True
        uow.commit()
    with factory(ws) as uow:
        assert uow.own_workspace.touch_used(now + timedelta(minutes=59), hour) is False
        assert uow.own_workspace.touch_used(now + hour, hour) is True
        uow.commit()


def test_engine_stop_still_wins_over_idle(factory: UnitOfWorkFactory, ws: str) -> None:
    campaign(factory, ws)
    with factory(ws) as uow:
        uow.own_workspace.set_engine(EngineStop.WORKSPACE, by=None)
        uow.commit()
    clock = Clock()
    clock.at += timedelta(days=IDLE_DAYS + 1)
    assert auto(factory, ws, clock).state().reason == ENGINE_STOPPED


def test_a_run_started_by_hand_still_runs_when_idle(factory: UnitOfWorkFactory, ws: str) -> None:
    campaign(factory, ws)
    clock = Clock()
    clock.at += timedelta(days=IDLE_DAYS + 1)
    assert AutoDiscovery(factory, ws, RunService(factory, ws), clock).queue_due() is None
    run = RunService(factory, ws).queue(RunRequest(mode=RunMode.DISCOVERY, campaign="grids"))
    assert run.id
