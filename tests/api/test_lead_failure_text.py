"""A lead stopped by a bug says "something went wrong on our side" to a customer, never the
exception (an IntegrityError carries its SQL); a reason the code worded on purpose stays, and the
buckets, tries and waits are those of any failure."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any

import pytest
import structlog
import structlog.contextvars
import structlog.testing
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from outbound.api.app import create_app
from outbound.api.deps import Services, ServicesFactory
from outbound.bootstrap import Container
from outbound.db.platform import PlatformUnitOfWorkFactory
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.entities import Company
from outbound.domain.enums import CompanyStatus as C
from outbound.domain.enums import EntityType, FailureKind, MembershipRole, WorkspaceKind
from outbound.domain.errors import ConfigurationError, InvalidInput, UnknownCampaign
from outbound.providers.adapters.transactional_email import LogEmail
from outbound.providers.errors import BudgetExceeded, ProviderError, VendorLimitReached
from outbound.runner.failures import customer_error
from outbound.services.workspaces import create_workspace
from outbound.stages.base import StageContext, StageFailure, StageResult
from outbound.stages.mailboxes import MailboxUnavailable
from tests.api.conftest import ADMIN, add_user, sign_in
from tests.api.test_mcp import call, token_for
from tests.db.test_runner import FakeStage, add_company, company, make_runner

SECRET = "INSERT INTO companies (id, secret_column) VALUES ('x', 'y')"
PRIVATE = ("IntegrityError", "INSERT", "secret_column", "FOREIGN KEY", "RuntimeError", "exploded")
SELLER_LINE = (
    "Something went wrong on our side. We stopped working on this lead; you can try it again."
)
SEEKER_LINE = (
    "Something went wrong on our side. We stopped working on this company; you can try it again."
)
JO = "jo@jobs.example"


def broken() -> IntegrityError:
    return IntegrityError(SECRET, {}, Exception("FOREIGN KEY constraint failed"))


def fail_with(error: Exception) -> Callable[[StageContext], StageResult | None]:
    def action(ctx: StageContext) -> StageResult | None:
        raise error

    return action


def fail_once(
    factory: UnitOfWorkFactory, ws: str, error: Exception, domain: str = "bad.com"
) -> tuple[str, str]:
    """One lead whose research stage raised ``error``: (lead id, run id)."""
    cid = add_company(factory, ws, domain)
    stage = FakeStage("research", C.NEW, C.RESEARCHED, action=fail_with(error))
    report = make_runner(factory, ws, [stage]).run_pipeline()
    return cid, report.run_id


WORDED: list[Exception] = [
    StageFailure("the sender profile needs: legal_name"),
    ProviderError("exa", "the request was refused"),
    BudgetExceeded("exa", "monthly cap reached"),
    VendorLimitReached("exa", "the plan is used up"),
    InvalidInput("Add at least one target."),
    ConfigurationError("Set a sender profile first."),
    UnknownCampaign("no campaign named 'x'"),
    MailboxUnavailable("no mailbox is connected: connect one in Settings"),
]


@pytest.mark.parametrize("error", WORDED, ids=lambda e: type(e).__name__)
def test_a_worded_error_keeps_its_text(
    factory: UnitOfWorkFactory, ws: str, error: Exception
) -> None:
    cid, _ = fail_once(factory, ws, error)
    stored = company(factory, ws, cid).last_error or ""
    plain = isinstance(error, StageFailure)
    assert stored == (str(error) if plain else f"{type(error).__name__}: {error}")[:300]


def test_a_bug_stores_a_plain_line_and_logs_the_real_error_once(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    with structlog.testing.capture_logs(
        processors=[structlog.contextvars.merge_contextvars]
    ) as logs:
        cid, _ = fail_once(factory, ws, broken())
    found = company(factory, ws, cid)
    assert found.last_error == SELLER_LINE
    assert (found.status, found.failed_stage, found.failure_kind) == (
        C.FAILED,
        "research",
        FailureKind.ERROR,
    )
    [entry] = [e for e in logs if e["event"] == "stage_failed"]
    assert entry["log_level"] == "error" and entry["stage"] == "research"
    assert entry["company_id"] == cid
    assert "IntegrityError" in entry["error"] and "INSERT" in entry["error"]
    with factory(ws) as uow:
        [event] = [
            e for e in uow.events.for_entity(EntityType.COMPANY, cid)
            if e.type == "status_changed" and e.data.get("to") == "failed"
        ]  # fmt: skip
    assert event.data["error"] == SELLER_LINE


def test_a_job_seekers_company_says_company(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    seeker = create_workspace(factory, platform, "Jo Jobs", kind=WorkspaceKind.JOB_SEEKER).id
    cid, _ = fail_once(factory, seeker, broken())
    assert company(factory, seeker, cid).last_error == SEEKER_LINE


def test_a_deferred_lead_stores_the_plain_line_too(factory: UnitOfWorkFactory, ws: str) -> None:
    cid = add_company(factory, ws, "later.com")
    stage = FakeStage("other", C.NEW, C.RESEARCHED, action=fail_with(broken()))
    make_runner(factory, ws, [stage]).run_pipeline()
    with factory(ws) as uow:
        reasons = [
            str(e.data.get("reason"))
            for e in uow.events.for_entity(EntityType.COMPANY, cid)
            if e.type == "deferred"
        ]
    assert reasons == [SELLER_LINE]


# ------------------------------------------------------------ old rows


def test_an_old_raw_text_is_recognised_and_a_worded_one_is_not() -> None:
    for raw in (
        f"IntegrityError: ({SECRET})",
        "RuntimeError: vendor exploded",
        "KeyError: 'a'",
    ):
        assert customer_error(raw) == (
            "Something went wrong on our side. We stopped working on this; you can try it again."
        )
    for kept in (
        "the sender profile needs: legal_name",
        "ConfigurationError: Set a sender profile first.",
        "ProviderAuthError: key refused",
        "BudgetExceeded: monthly cap",
        "InvalidInput: Add at least one target.",
        "no decision-maker was found",
        "Error without a colon",
        "",
    ):
        assert customer_error(kept) == kept
    assert customer_error(None) is None
    # a worded text that names a vendor is worded again, without it
    assert "exa" not in str(customer_error("VendorLimitReached: exa: the plan is used up"))


# ------------------------------------------------------------ every customer answer


@pytest.fixture
def app(make_app: Callable[..., tuple[FastAPI, Services]]) -> FastAPI:
    return make_app()[0]


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as client:
        yield client


def customer_answers(
    client: TestClient, app: FastAPI, who: str, ws: str, cid: str, run: str
) -> str:
    api = sign_in(app, who, ws)
    token = token_for(app, who, ws)
    seen: list[Any] = [
        api.get(f"/api/companies/{cid}").json(),
        api.get(f"/api/companies/{cid}/timeline").json(),
        api.get(f"/api/companies/{cid}/journey").json(),
        api.get("/api/companies?status=failed").json(),
        api.get("/api/triage/hot-leads").json(),
        api.get(f"/api/runs/{run}/leads").json(),
        api.get("/api/me/notifications").json(),
        api.get("/api/status").json(),
    ]
    for path in ("quality", "funnel", "cost", "daily", "fit", "sources"):
        seen.append(api.get(f"/api/reports/{path}").json())
    for detail in ("concise", "detailed"):
        for tool, args in (
            ("get_lead", {"company_id": cid}),
            ("get_lead_activity", {"company_id": cid}),
            ("search_leads", {}),
            ("get_briefing", {}),
            ("list_run_leads", {"run_id": run}),
            ("list_notifications", {}),
            ("get_report", {"kind": "funnel"}),
        ):
            seen.append(call(client, token, tool, response_format=detail, **args))
    return repr(seen)


def old_raw_lead(factory: UnitOfWorkFactory, ws: str, run_id: str) -> str:
    """A lead as an earlier version stored a failure: the raw exception text, in the lead and in
    the event that moved it (the repository writes both, as the runner then did)."""
    cid = add_company(factory, ws, "old.com")
    with factory(ws) as uow:
        uow.companies.transition(
            cid,
            C.FAILED,
            expected_version=uow.companies.get(cid).row_version,
            failed_stage="research",
            last_error=f"IntegrityError: ({SECRET})",
            run_id=run_id,
        )
        uow.commit()
    return cid


def test_a_bug_reaches_no_answer_for_a_seller(
    app: FastAPI, client: TestClient, factory: UnitOfWorkFactory, ws: str
) -> None:
    cid, run = fail_once(factory, ws, broken())
    shown = customer_answers(client, app, ADMIN, ws, cid, run)
    assert SELLER_LINE in shown
    for private in PRIVATE:
        assert private not in shown, private


def test_a_bug_reaches_no_answer_for_a_job_seeker(
    container: Container,
    factory: UnitOfWorkFactory,
    platform: PlatformUnitOfWorkFactory,
) -> None:
    seeker = create_workspace(factory, platform, "Jo Jobs", kind=WorkspaceKind.JOB_SEEKER).id
    built = create_app(ServicesFactory(container), web_dist=None, email=LogEmail())
    add_user(built, JO, seeker, MembershipRole.ADMIN)
    cid, run = fail_once(factory, seeker, broken())
    with TestClient(built) as seeker_client:
        shown = customer_answers(seeker_client, built, JO, seeker, cid, run)
    assert SEEKER_LINE in shown
    for private in PRIVATE:
        assert private not in shown, private


def test_an_old_stored_raw_text_is_not_shown_either(
    app: FastAPI, client: TestClient, factory: UnitOfWorkFactory, ws: str
) -> None:
    _, run = fail_once(factory, ws, StageFailure("a reason"))
    cid = old_raw_lead(factory, ws, run)
    assert (company(factory, ws, cid).last_error or "").startswith("IntegrityError")
    shown = customer_answers(client, app, ADMIN, ws, cid, run)
    assert "Something went wrong on our side" in shown
    for private in PRIVATE:
        assert private not in shown, private


def test_a_worded_error_reaches_the_answers(
    app: FastAPI, client: TestClient, factory: UnitOfWorkFactory, ws: str
) -> None:
    cid, run = fail_once(factory, ws, StageFailure("the sender profile needs: legal_name"))
    assert "the sender profile needs: legal_name" in customer_answers(
        client, app, ADMIN, ws, cid, run
    )


# ------------------------------------------------------------ the same tries and buckets


def lead_state(found: Company) -> tuple[Any, ...]:
    return (found.status, found.attempts, found.failure_kind, found.failed_stage)


def test_buckets_and_tries_do_not_depend_on_the_text(factory: UnitOfWorkFactory, ws: str) -> None:
    from outbound.domain.outcomes import bucket_of

    bug, _ = fail_once(factory, ws, broken(), "bug.com")
    nobody, _ = fail_once(
        factory, ws, StageFailure("no decision-maker was found", FailureKind.NO_PERSON), "no.com"
    )
    states = {
        "bug": company(factory, ws, bug),
        "nobody": company(factory, ws, nobody),
    }
    assert lead_state(states["bug"]) == (C.FAILED, 1, FailureKind.ERROR, "research")
    assert lead_state(states["nobody"]) == (C.FAILED, 1, FailureKind.NO_PERSON, "research")
    assert bucket_of(C.FAILED, failure_kind=FailureKind.ERROR, attempts=1).value == "working"
    assert bucket_of(C.FAILED, failure_kind=FailureKind.ERROR, attempts=5).value == "decision"
    assert bucket_of(C.FAILED, failure_kind=FailureKind.NO_PERSON, attempts=3).value in (
        "screened_out",
        "ready",
    )


def test_a_vendors_limit_still_waits_without_a_try(factory: UnitOfWorkFactory, ws: str) -> None:
    cid, _ = fail_once(factory, ws, VendorLimitReached("exa", "the plan is used up"), "v.com")
    found = company(factory, ws, cid)
    assert (found.status, found.attempts) == (C.FAILED, 0)
    assert "VendorLimitReached" in (found.last_error or "")
