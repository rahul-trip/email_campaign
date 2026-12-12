"""The FastAPI application: thin routers over the services, people signed in by email.

The API never runs the pipeline inside a request. Runs are queued and the ``outbound worker``
process executes them, so the app stays responsive and a long run survives a page refresh.
"""

from __future__ import annotations

import os
import threading
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from outbound.api import errors
from outbound.api.auth import LoginThrottle, require_csrf_header
from outbound.api.deps import (
    FixedServices,
    Services,
    ServicesFactory,
    ServicesSource,
    current_user,
)
from outbound.api.errors import ApiError
from outbound.api.mcp import server as mcp_server
from outbound.api.request_log import log_requests
from outbound.api.routers import (
    activity,
    admin,
    analytics,
    auth,
    candidate,
    conversations,
    integrations,
    invite_requests,
    leads,
    linkedin,
    mailboxes,
    me,
    oauth,
    privacy,
    proof,
    public,
    review,
    runs,
    seeker_report,
    settings,
    setup,
    targets,
    team,
    triage,
    usage,
    webhook,
)
from outbound.bootstrap import Container
from outbound.logging import get_logger
from outbound.providers.ports import TransactionalEmail
from outbound.services.admin import AdminService
from outbound.services.analytics import AnalyticsService
from outbound.services.conversations import ConversationService
from outbound.services.directory import DirectoryService, finder_price
from outbound.services.email_layout import EmailLayout
from outbound.services.identity import IdentityService
from outbound.services.public_pages import PublicProofPages
from outbound.services.staff_alerts import StaffAlerts
from outbound.services.vendors import LiveProviders, VendorService

log = get_logger(__name__)

# The built web app (web4/, ADR 0051). It is a single-page app that reads its route from the
# address, so the page route below hands it every path. web3/ and web2/ stay in the repository but
# are not built or served, so there is no setting to choose between them.
ROOT = Path(__file__).resolve().parents[2]
WEB_DIST = ROOT / "web4" / "dist"


SECURITY_HEADERS = {
    # Everything the page loads comes from this server, except company logos from DuckDuckGo's
    # icon service (web4's LeadIcon); nothing may frame it (an invisible frame over the Approve
    # button would be click-jacking); nothing is guessed from content.
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data: https://icons.duckduckgo.com; "
        "frame-ancestors 'none'; "
        "object-src 'none'; base-uri 'none'; form-action 'self'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


def create_app(
    services: Services | ServicesFactory,
    *,
    web_dist: Path | None = WEB_DIST,
    email: TransactionalEmail | None = None,
) -> FastAPI:
    """The app over prebuilt services (tests, scripts) or a factory that builds them per
    request (a real run). ``email`` sends invitations and resets (default: built from the
    settings)."""
    source: ServicesSource = FixedServices(services) if isinstance(services, Services) else services
    container = services.container
    config = container.settings
    if email is None:
        from outbound.providers.registry import build_transactional_email

        email = build_transactional_email(config)
    # The built-in docs page loads scripts from a CDN, which the content policy forbids, and
    # the API document is served below behind the login instead.
    app = FastAPI(
        title="Outbound",
        version="0.3.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=mcp_server.lifespan,
    )
    app.state.services_source = source
    app.state.container = container
    app.state.public_pages = PublicProofPages(container.platform, container.uow)
    app.state.admin = AdminService(container.platform, container.identity, container.uow)
    app.state.vendors = VendorService(container.platform, container.settings)
    app.state.analytics = AnalyticsService(container.platform, app.state.vendors)
    app.state.directory = DirectoryService(
        container.platform, finder_price_micro_usd=finder_price(container.settings)
    )
    app.state.identity = IdentityService(
        container.identity,
        container.platform,
        container.uow,
        email,
        base_url=config.app_base_url,
        terms_version=config.terms_version,
        layout=EmailLayout(
            base_url=config.app_base_url,
            support_email=config.support_email,
            company_address=config.company_address,
        ),
        disconnect_mailbox=lambda workspace_id, mailbox_id: source.for_tenant(
            workspace_id
        ).mailboxes.disconnect(mailbox_id),
    )
    app.state.superadmin_enabled = config.superadmin_enabled
    app.state.superadmin_views = set()
    app.state.throttle = LoginThrottle()
    app.state.cookie_secure = config.cookie_secure
    app.state.alerts = StaffAlerts(container.identity)
    app.state.conversation_throttle = LoginThrottle(attempts=10, window=600.0)
    app.state.conversations = ConversationService(
        container.identity,
        container.platform,
        app.state.admin,
        app.state.identity,
        email,
        EmailLayout(
            base_url=config.app_base_url,
            support_email=config.support_email,
            company_address=config.company_address,
        ),
        app.state.alerts,
    )
    errors.install(app)

    @app.middleware("http")
    async def secure_headers(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        path = request.url.path
        if path.startswith("/api/") or path == mcp_server.PATH:
            response.headers["Cache-Control"] = "no-store"
        elif path.startswith("/assets/") and response.status_code == 200:
            # File names carry a content hash, so a changed file has a new name: cache for good.
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        elif response.status_code == 200 and "Cache-Control" not in response.headers:
            # The page itself names the current hashed files, so it is always revalidated.
            response.headers["Cache-Control"] = "no-cache"
        return response

    # Added last, so it is outermost: the request id exists before anything else runs.
    app.middleware("http")(log_requests)

    # Each route checks its own permission (``require`` in deps); this adds the write header.
    csrf = [Depends(require_csrf_header)]
    app.include_router(webhook.router)  # signed, so no sign-in
    app.include_router(public.router)  # a secret address, so no sign-in; before the page route
    for router in (
        auth,
        invite_requests,
        me,
        oauth,
        team,
        admin,
        analytics,
        mailboxes,
        integrations,
        setup,
        candidate,
        usage,
        targets,
        review,
        leads,
        linkedin,
        triage,
        runs,
        settings,
        privacy,
        proof,
        activity,
        conversations,
        seeker_report,
    ):
        app.include_router(router.router, dependencies=csrf)

    if config.mcp_enabled:  # before the page route below, which would claim /mcp
        mcp_server.mount(app, mcp_server.build(app, config.app_base_url))

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/openapi.json", include_in_schema=False, dependencies=[Depends(current_user)])
    def api_document() -> dict[str, Any]:
        return app.openapi()

    @app.api_route(
        "/api/{path:path}",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        include_in_schema=False,
    )
    def no_such_endpoint(path: str) -> None:
        # Last in line, so only paths no router claimed get here. The usual cause is a page newer
        # than the running server (the app was updated but the server was not restarted); without
        # this, a POST would fall through to the page route and answer "Method Not Allowed".
        raise ApiError(
            404,
            "no_such_endpoint",
            "The server has no such endpoint. If the app was just updated, restart it: stop "
            "`uv run outbound serve` and `uv run outbound worker` and start them again.",
        )

    if web_dist is not None and (web_dist / "index.html").exists():
        root = web_dist.resolve()
        app.mount("/assets", StaticFiles(directory=root / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str) -> FileResponse:
            if path == "api" or path.startswith("api/"):
                raise ApiError(404, "not_found", "No such endpoint.")
            found = _file_inside(root, path)
            if found is None:
                return FileResponse(root / "index.html", headers={"Cache-Control": "no-cache"})
            # The service worker, the manifest and the page are always revalidated.
            if found.name in ("sw.js", "manifest.webmanifest"):
                kind = "application/manifest+json" if found.suffix == ".webmanifest" else None
                return FileResponse(found, media_type=kind, headers={"Cache-Control": "no-cache"})
            return FileResponse(found)

    return app


def _file_inside(root: Path, requested: str) -> Path | None:
    """The file at ``requested`` under ``root``, or None.

    The path comes from the URL and may contain ``..`` or encoded separators, so it is resolved
    and must still be inside ``root``. Hidden files (``.env`` and the like) are never served.
    """
    try:
        candidate = (root / requested).resolve()
        relative = candidate.relative_to(root)
    except (ValueError, OSError):  # outside the root, or an invalid name such as a NUL byte
        return None
    if any(part.startswith(".") for part in relative.parts) or not candidate.is_file():
        return None
    return candidate


def checked_every[T](
    seconds: float, get: Callable[[], T], fallback: Callable[[], T]
) -> Callable[[], T]:
    """``get``, asked at most once every ``seconds``; between times its last answer. If it
    fails, its last answer (or ``fallback``'s, the first time) serves, and it is asked again next
    time."""
    lock = threading.Lock()
    state: dict[str, Any] = {"at": float("-inf"), "value": None}

    def current() -> T:
        with lock:
            if time.monotonic() - state["at"] < seconds and state["value"] is not None:
                return state["value"]  # type: ignore[no-any-return]
            try:
                state["value"] = get()
                state["at"] = time.monotonic()
            # Any failure to read the console's keys (the database away, a bad row) must not
            # stop every request: keep serving with what was read last.
            except Exception as error:  # noqa: BLE001
                log.warning("vendors_unreadable", error_type=type(error).__name__)
                if state["value"] is None:
                    state["value"] = fallback()
            return state["value"]  # type: ignore[no-any-return]

    return current


def create_app_from_container(container: Container) -> FastAPI:
    """Build the app for a real run. Search and the writer model use the keys and model
    settings an admin manages in the console, as the worker does (the environment's when the
    console has none), checked for a change at most every 30 seconds."""
    from outbound.pipeline import api_vendors, group_registry

    config = container.settings
    container.require_database()
    live = LiveProviders(VendorService(container.platform, config), api_vendors)
    factory = ServicesFactory(
        container,
        live=checked_every(30, live.get, lambda: api_vendors(config)),
        groups=group_registry(),
    )
    # WEB_APP chose the app until web3 was retired. A value left in Doppler or .env is not an
    # error (settings ignore unknown names); say once that it does nothing.
    if (stale := os.environ.get("WEB_APP")) and stale != "web4":
        log.warning("web_app_setting_ignored", web_app=stale, serving="web4")
    if not (WEB_DIST / "index.html").exists():
        # The API still runs, but every page answers 404: say why once, at start.
        log.warning("web_app_not_built", web_dist=str(WEB_DIST))
    return create_app(factory, web_dist=WEB_DIST)
