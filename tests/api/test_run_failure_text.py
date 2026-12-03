"""A run that dies on a bug says "something went wrong on our side" to a customer, never the
exception (an IntegrityError carries its SQL); a reason the code worded on purpose stays."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from outbound.api.deps import Services
from outbound.bootstrap import Container
from outbound.db.types import utcnow
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.errors import ConfigurationError, InvalidInput, UnknownCampaign
from outbound.pipeline import NotConfigured, Pipeline
from outbound.providers.errors import BudgetExceeded, VendorLimitReached
from outbound.services.activity_notices import ActivityNotifier
from outbound.services.resume import NoCredits
from outbound.services.runs import RunMode, RunRequest, RunService
from outbound.worker import Job, Task, Worker, failure_reason, workspace_names
from tests.api.conftest import ADMIN, Api
from tests.api.test_mcp import call, token_for

SECRET = "INSERT INTO companies (id, secret_column) VALUES ('x', 'y')"
WORDED: list[Exception] = [
    BudgetExceeded("exa", "monthly cap reached"),
    VendorLimitReached("exa", "the plan is used up"),
    InvalidInput("Add at least one target."),
    ConfigurationError("Set a sender profile first."),
    UnknownCampaign("no campaign named 'x'"),
    NotConfigured("no search key is set"),
    NoCredits(None, utcnow(), "no AI credits left"),
]


def broken() -> IntegrityError:
    return IntegrityError(SECRET, {}, Exception("FOREIGN KEY constraint failed"))


@pytest.mark.parametrize("error", WORDED, ids=lambda e: type(e).__name__)
def test_a_reason_the_code_worded_is_kept(error: Exception) -> None:
    assert failure_reason(error) == f"{type(error).__name__}: {error}"


def test_an_unexpected_error_is_replaced_by_a_plain_line() -> None:
    run = failure_reason(broken())
    assert run == ("Something went wrong on our side. The run stopped; you can start it again.")
    search = failure_reason(broken(), {"mode": "discovery"})
    assert search == (
        "Something went wrong on our side. The search stopped; you can start it again."
    )
    assert "IntegrityError" not in run + search and "INSERT" not in run + search


@pytest.fixture
def app(make_app: Callable[..., tuple[FastAPI, Services]]) -> FastAPI:
    return make_app()[0]


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as client:
        yield client


def fail_a_run(
    container: Container,
    factory: UnitOfWorkFactory,
    ws: str,
    error: Exception,
    mode: RunMode = RunMode.MANUAL,
) -> str:
    run_id = RunService(factory, ws).queue(RunRequest(mode=mode)).id

    def assemble(workspace_id: str) -> Pipeline:
        raise error

    notifier = ActivityNotifier(container.uow, container.identity, workspace_names(container))
    Worker(container, assemble, notifier=notifier).execute(Job(ws, Task.RUN))
    return run_id


def everything_a_customer_can_read(
    api: Api, client: TestClient, app: FastAPI, ws: str, run_id: str
) -> str:
    """The run (list and page), the bell and Today's feed, and the chat apps' answers."""
    token = token_for(app, ADMIN, ws)
    seen: list[Any] = [
        api.get(f"/api/runs/{run_id}").json(),
        api.get("/api/runs").json(),
        api.get("/api/me/notifications").json(),
    ]
    for detail in ("concise", "detailed"):
        seen.append(call(client, token, "list_notifications", response_format=detail))
        seen.append(call(client, token, "list_runs", response_format=detail))
        seen.append(call(client, token, "get_run", run_id=run_id, response_format=detail))
    return repr(seen)


def test_an_unexpected_error_reaches_no_customer_answer(
    api: Api, client: TestClient, app: FastAPI, container: Container,
    factory: UnitOfWorkFactory, ws: str,
) -> None:  # fmt: skip
    run_id = fail_a_run(container, factory, ws, broken(), RunMode.DISCOVERY)
    shown = everything_a_customer_can_read(api, client, app, ws, run_id)
    for private in ("IntegrityError", "INSERT", "secret_column", "FOREIGN KEY"):
        assert private not in shown
    assert api.get(f"/api/runs/{run_id}").json()["status"] == "failed"
    assert "The search stopped; you can start it again" in shown
    [notice] = [
        n for n in api.get("/api/me/notifications").json()["items"] if n["kind"] == "run_failed"
    ]
    assert notice["data"]["reason"].startswith("Something went wrong on our side")


def test_a_reason_the_code_worded_still_reaches_the_customer(
    api: Api, client: TestClient, app: FastAPI, container: Container,
    factory: UnitOfWorkFactory, ws: str,
) -> None:  # fmt: skip
    run_id = fail_a_run(container, factory, ws, InvalidInput("Add at least one target."))
    shown = everything_a_customer_can_read(api, client, app, ws, run_id)
    assert "Add at least one target" in shown
    assert "Something went wrong on our side" not in shown
