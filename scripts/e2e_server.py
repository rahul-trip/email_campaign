"""A self-contained server for the browser smoke test: real app, real worker, fake vendors.

    uv run python -m scripts.e2e_server

It starts on a throwaway database with a seeded workspace, serves ``web4/dist`` (or the folder
in ``E2E_WEB_DIST``), and runs a worker thread that executes queued runs against fake search,
model, finder and mailbox objects. No network and no keys are used.

Sign in as ``E2E_EMAIL`` with ``E2E_PASSWORD`` (a workspace admin), or as ``E2E_STAFF`` (a
superadmin with no workspace of their own). ``GET /e2e/outbox`` lists the emails the app would
have sent, so a test can follow an invitation or reset link.
"""

from __future__ import annotations

import json
import os
import random
import tempfile
import threading
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import cast

import httpx
import uvicorn
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from pydantic import SecretStr
from sqlalchemy import update

from outbound import pipeline as pipelines
from outbound.api.app import WEB_DIST, create_app
from outbound.api.deps import ServicesFactory
from outbound.bootstrap import container_for
from outbound.config import Settings
from outbound.db import migrate
from outbound.db.crypto import new_key
from outbound.db.models import ProviderCallRow
from outbound.db.platform import PlatformUnitOfWorkFactory
from outbound.db.session import make_engine, make_session_factory
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.enums import (
    ActivityCategory,
    ActivityChannel,
    CallOutcome,
    CountryRulesOverride,
    PlatformRole,
)
from outbound.pipeline import assemble
from outbound.providers.adapters.transactional_email import LogEmail
from outbound.providers.ports import CodeHost, JobBoard
from outbound.services.activity_notices import ActivityNotifier
from outbound.services.seed import seed_defaults
from outbound.worker import Worker, workspace_names
from tests.stages.world import PROFILE, World, seeker_profile_found

E2E_EMAIL = "operator@e2e.example"
E2E_STAFF = "staff@e2e.example"
E2E_PASSWORD = "E2e-password-1234567!"
PORT = int(os.environ.get("E2E_PORT", "8765"))


def platform_default_id(platform: PlatformUnitOfWorkFactory) -> str:
    with platform() as directory:
        found = directory.workspaces.by_name("default")
    assert found is not None
    return found.id


def build() -> tuple[FastAPI, Worker]:
    folder = Path(tempfile.mkdtemp(prefix="outbound-e2e-"))
    url = f"sqlite:///{folder / 'e2e.db'}"
    migrate.upgrade(url)
    engine = make_engine(url)
    factory = UnitOfWorkFactory(make_session_factory(engine))
    platform = PlatformUnitOfWorkFactory(make_session_factory(engine))
    seed_defaults(factory, platform, "default")
    with factory(platform_default_id(platform)) as uow:  # a campaign the fake world can rank for
        [campaign] = uow.campaigns.all()
        uow.campaigns.update(
            campaign.id, {"target_titles": ["CTO"], "icp_description": "Utilities"}
        )
        uow.commit()
    with platform() as directory:
        workspace = directory.workspaces.by_name("default")
        assert workspace is not None
        # The tests add many leads: this workspace is unlimited. A customer made during a test
        # gets the Free plan, which is what the limits tests use.
        directory.plans.set_plan(workspace.id, "unlimited")
        # The platform default is off; the tests of held leads need the rules on.
        directory.workspaces.set_country_rules(workspace.id, CountryRulesOverride.ON)
        directory.commit()
    with factory(workspace.id) as uow:
        uow.own_workspace.set_sender_profile({**workspace.sender_profile, **PROFILE})
        uow.commit()
    settings = Settings(
        _env_file=None,
        database_url=url,
        secrets_keys=SecretStr(json.dumps({"1": new_key()})),  # a throwaway key for this run
        # links, the MCP address and the OAuth issuer; E2E_BASE_URL (an https address, say, for a
        # job seeker's proof page, which only has one under https) replaces the local default
        app_base_url=os.environ.get("E2E_BASE_URL") or f"http://127.0.0.1:{PORT}",
    )
    container = container_for(settings, engine)
    world = World(hiring_companies=True)  # invented hiring companies for a job seeker's search
    # A job seeker's draft names where each fact was read, so What we found has something to show.
    world.llm.replies["seeker_profile"] = seeker_profile_found

    def fake_code_host(settings: Settings) -> CodeHost:
        return cast(CodeHost, world.github)  # GitHub is a fake: no network

    pipelines.code_host = fake_code_host
    pipelines.job_board = lambda: cast(JobBoard, world.job_board)  # the job boards are fakes
    web_dist = Path(os.environ["E2E_WEB_DIST"]) if os.environ.get("E2E_WEB_DIST") else WEB_DIST
    outbox = LogEmail()
    # Like a real run: services are built per request for whichever workspace is asked for, so a
    # workspace made during a test works. Rewrites use the fake world's model, metered as usual.
    app = create_app(
        ServicesFactory(container, search=world.search, writer=world.llm),
        web_dist=web_dist,
        email=outbox,
    )
    _serve_outbox(app, outbox)
    _serve_mailbox(app, factory, platform)
    _serve_calls(app, factory, platform)
    _serve_activity(app, factory, platform)
    app.state.vendors.llm_client = _stand_in_model_provider()
    with factory(workspace.id) as uow:  # a mailbox to look after in the browser (no real server)
        uow.mailboxes.create("sam@quantra-e2e.example", "quantra-e2e.example")
        uow.commit()
    app.state.identity.add_user(E2E_EMAIL, E2E_PASSWORD, name="Sam", workspace_id=workspace.id)
    app.state.identity.add_user(E2E_STAFF, E2E_PASSWORD, platform_role=PlatformRole.SUPERADMIN)
    notifier = ActivityNotifier(container.uow, container.identity, workspace_names(container))
    # As in production, a run is carried out by the pipeline of the workspace it belongs to (a
    # workspace made during a test has its own rows), all of them on the same fake world.
    return app, Worker(
        container,
        lambda workspace_id: assemble(container, workspace_id, world.providers()),
        tick_every=None,
        notifier=notifier,
    )


def _stand_in_model_provider() -> httpx.Client:
    """The provider a model save is checked against: OK, except that a model whose name says
    ``no-temperature`` refuses a temperature, as Anthropic's newer models do."""

    def answer(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if "no-temperature" in body.get("model", "") and "temperature" in body:
            refusal = {"error": {"message": "`temperature` is deprecated for this model."}}
            return httpx.Response(400, json=refusal)
        reply = {"choices": [{"message": {"content": "OK"}, "finish_reason": "stop"}],
                 "usage": {"prompt_tokens": 5, "completion_tokens": 1}}  # fmt: skip
        return httpx.Response(200, json=reply)

    return httpx.Client(transport=httpx.MockTransport(answer))


def _serve_outbox(app: FastAPI, outbox: LogEmail) -> None:
    """``GET /e2e/outbox``: every email the app would have sent, so a browser test can follow an
    invitation or reset link. Test server only; the real app has no such route."""

    @app.middleware("http")
    async def outbox_route(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if request.url.path != "/e2e/outbox":
            return await call_next(request)
        return JSONResponse(
            [{"to": m.to, "subject": m.subject, "text": m.text} for m in outbox.sent]
        )


def _serve_mailbox(
    app: FastAPI, factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    """``POST /e2e/mailbox?name=<workspace name>``: give a workspace made during a run a mailbox to
    look after (no real server), so the screenshot pass can show a workspace with one. Test only."""

    @app.middleware("http")
    async def mailbox_route(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if request.url.path != "/e2e/mailbox":
            return await call_next(request)
        name = request.query_params.get("name", "")
        with platform() as directory:
            found = directory.workspaces.by_name(name)
        if found is None:
            return JSONResponse({"error": "no such workspace"}, status_code=404)
        with factory(found.id) as uow:
            uow.mailboxes.create("sam@quantra-e2e.example", "quantra-e2e.example")
            uow.commit()
        return JSONResponse({"ok": True})


def _serve_calls(
    app: FastAPI, factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    """``POST /e2e/calls``: a fortnight of vendor calls (two vendors, key slot 1 for Hunter, a few
    refusals) for the default workspace, so the staff Analytics pages have something to draw."""

    @app.middleware("http")
    async def calls_route(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if request.url.path != "/e2e/calls":
            return await call_next(request)
        rng = random.Random(7)
        with platform() as directory:
            found = directory.workspaces.by_name("default")
        assert found is not None
        made = 0
        with factory(found.id) as uow:
            for days_ago in range(14):
                for provider, operation, slot, cost in (
                    ("hunter", "find", 1, 24_000),
                    ("anymail", "find", None, 18_000),
                ):
                    for n in range(rng.randint(3, 9)):
                        outcome = (
                            CallOutcome.ERROR
                            if n == 0 and days_ago in (2, 3) and provider == "hunter"
                            else rng.choice([CallOutcome.HIT, CallOutcome.MISS, CallOutcome.HIT])
                        )
                        row = uow.calls.record(
                            provider=provider, operation=operation, request_hash=f"h{days_ago}{n}",
                            outcome=outcome, cost_micro_usd=cost,
                            latency_ms=rng.randint(200, 1800), key_slot=slot, detail=None,
                        )  # fmt: skip
                        uow.session.execute(
                            update(ProviderCallRow)
                            .where(ProviderCallRow.id == row)
                            .values(
                                created_at=datetime.now(UTC) - timedelta(days=days_ago, hours=n)
                            )
                        )
                        made += 1
            uow.commit()
        return JSONResponse({"calls": made})


def _serve_activity(
    app: FastAPI, factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory
) -> None:
    """``POST /e2e/activity``: about 130 product events over ten days by the e2e operator in the
    default workspace (several features, web and chat app), for the staff Activity page."""

    @app.middleware("http")
    async def activity_route(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if request.url.path != "/e2e/activity":
            return await call_next(request)
        user = app.state.identity.add_user(E2E_EMAIL, E2E_PASSWORD)
        with platform() as directory:
            found = directory.workspaces.by_name("default")
            assert found is not None
            plan = (
                ("user_signed_in", ActivityCategory.AUTH, 3, ActivityChannel.WEB),
                ("draft_approved", ActivityCategory.REVIEW, 4, ActivityChannel.WEB),
                ("run_started", ActivityCategory.DISCOVERY, 2, ActivityChannel.WEB),
                ("campaign_created", ActivityCategory.ONBOARDING, 1, ActivityChannel.WEB),
                ("mailbox_connected", ActivityCategory.INTEGRATIONS, 1, ActivityChannel.WEB),
                ("mcp_tool_called", ActivityCategory.MCP, 3, ActivityChannel.MCP),
            )
            made = 0
            now = datetime.now(UTC)
            for days_ago in range(10):
                for event, category, per_day, channel in plan:
                    for n in range(per_day):
                        directory.activity.record(
                            category, event, user_id=user.id, workspace_id=found.id,
                            workspace_kind=found.kind, actor_role="admin", channel=channel,
                            properties={"words": 40 + n} if event == "draft_approved" else None,
                            occurred_at=now - timedelta(days=days_ago, hours=1 + n * 2 + days_ago),
                        )  # fmt: skip
                        made += 1
            directory.commit()
        return JSONResponse({"events": made})


def main() -> None:
    app, worker = build()
    stop = threading.Event()
    threading.Thread(
        target=lambda: worker.run_forever(poll_seconds=0.2, stop=stop.is_set), daemon=True
    ).start()
    try:
        uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")
    finally:
        stop.set()


if __name__ == "__main__":
    main()
