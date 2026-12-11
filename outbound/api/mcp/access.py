"""Who may call an MCP tool, and in which workspace: workspace admins only.

A bearer token names a person, never a workspace. Every call reads that person's memberships
again and opens only a workspace they are an **admin** of: a member, a superadmin looking in
and the platform's own staff get nothing here, whatever they may do in the web app. The
workspace's services are then built exactly as for a web request, so row-level security, the
meter and the state machines all apply as usual.
"""

from __future__ import annotations

import functools
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from typing import Any
from urllib.parse import quote

import anyio.to_thread
from fastapi import FastAPI
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import ValidationError

from outbound.api.deps import Services, ServicesSource, access_ended
from outbound.api.errors import ApiError
from outbound.api.last_used import note_use
from outbound.api.mcp import present
from outbound.bootstrap import Container
from outbound.db.errors import ConcurrencyConflict, NotFound
from outbound.domain.activity import MCP_TOOL_CALLED
from outbound.domain.entities import Workspace
from outbound.domain.enums import (
    ActivityCategory,
    ActivityChannel,
    MembershipRole,
    WorkspaceKind,
    WorkspaceStatus,
)
from outbound.domain.errors import InvalidInput
from outbound.domain.permissions import READ, Permission, Principal, can
from outbound.domain.state_machines import IllegalTransition
from outbound.logging import bind, get_logger
from outbound.services.identity import CurrentUser, IdentityService
from outbound.services.leads import LeadError
from outbound.services.oauth import OAuthService
from outbound.services.resume import NoCredits
from outbound.services.review import ReviewError
from outbound.services.settings import SettingsError

log = get_logger(__name__)

CALLER = "outbound_caller"  # where the verified person rides on the SDK's access token
READ_ONLY = "outbound_read_only"  # whether that token may only read
PREFIX = "outbound_"  # every tool's public name starts with it, apart from other servers' tools

# What each tool is called in a chat app's interface.
TITLES: dict[str, str] = {
    "add_targets": "Add companies as leads",
    "retry_lead": "Retry a failed lead",
    "mark_linkedin_sent": "Mark a LinkedIn message sent",
    "set_lead_plan": "Save my plan for a lead",
    "update_sender_profile": "Edit the sender profile",
    "update_campaign": "Edit a campaign and its brief",
    "create_campaign": "Create a campaign",
    "list_workspaces": "List my workspaces",
    "get_overview": "Workspace overview",
    "get_briefing": "Today's briefing",
    "search_leads": "Search leads",
    "triage_hot_leads": "Triage hot leads",
    "get_lead": "Get a lead",
    "get_lead_activity": "Get a lead's activity",
    "list_review_queue": "List emails waiting for review",
    "get_draft": "Get an email draft",
    "list_linkedin_messages": "List LinkedIn messages",
    "list_runs": "List runs",
    "get_run": "Get a run",
    "list_run_leads": "List a run's leads",
    "list_run_candidates": "List a discovery run's candidates",
    "get_report": "Get a report",
    "get_usage": "Get AI credits and plan",
    "list_campaigns": "List campaigns",
    "get_sender_profile": "Get the sender profile",
    "get_workspace_settings": "Get workspace settings",
    "list_mailboxes": "List mailboxes",
    "get_team": "Get the team",
    "list_notifications": "List notifications",
    "list_suppressions": "List the do-not-contact list",
    "get_integrations": "Get integrations",
    "get_guide": "Read the Outbound guide",
    "web_app_only": "Find where to do it in the web app",
}


APP_URI = "ui://outbound/app.html"  # the MCP App page that shows some tools' answers


def tool(
    server: MCPServer, annotations: ToolAnnotations, *, app: bool = False
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Register a tool under its public name (``outbound_`` + the function's name) with its
    title, in the tool and in its annotations, as chat apps show either. With ``app``, a chat
    app that supports MCP Apps shows the answer in Outbound's page (``APP_URI``); others use the
    same answer as data."""

    def register(function: Callable[..., Any]) -> Callable[..., Any]:
        title = TITLES[function.__name__]
        marked = annotations.model_copy(update={"title": title})
        meta = {"ui": {"resourceUri": APP_URI, "visibility": ["model", "app"]}} if app else None
        name = function.__name__

        @functools.wraps(function)
        def answered(*args: Any, **kwargs: Any) -> Any:
            return suggest(name, function(*args, **kwargs), kwargs)

        return server.tool(name=PREFIX + name, title=title, annotations=marked, meta=meta)(answered)

    return register


def suggest(name: str, answer: Any, asked: dict[str, Any]) -> Any:
    """``answer`` with ``follow_ups``: what the person may ask next (``present.follow_ups``)."""
    if isinstance(answer, dict):
        ideas = present.follow_ups(name, answer, asked)
        return {**answer, "follow_ups": ideas} if ideas else answer
    if hasattr(answer, "follow_ups") and hasattr(answer, "model_dump"):
        answer.follow_ups = present.follow_ups(name, answer.model_dump(), asked) or None
    return answer


class TokenCheck:
    """The SDK's token verifier: a bearer token is good if it names an active person."""

    def __init__(self, identity: IdentityService) -> None:
        self._identity = identity

    async def verify_token(self, token: str) -> AccessToken | None:
        found = await anyio.to_thread.run_sync(self._identity.bearer, token)
        if found is None:
            log.info("mcp_token_refused")
            return None
        user, made = found
        return AccessToken(
            token=token,
            client_id=user.session_id,
            scopes=[],
            subject=user.user.id,
            claims={CALLER: user, READ_ONLY: made.read_only},
        )


@dataclass(frozen=True)
class Opened:
    """A workspace opened for one tool call: its services, and links to its web pages."""

    svc: Services
    workspace: Workspace
    base_url: str

    def link(self, path: str = "/") -> str:
        """The web app's page at ``path`` inside this workspace (``/review``, ``/leads/<id>``)."""
        return f"{self.base_url}/w/{quote(self.workspace.slug)}{path}"


class Access:
    """Opens a workspace for one tool call, or refuses with a reason the model can relay."""

    def __init__(
        self, app: FastAPI, permissions: dict[str, Permission | None], base_url: str
    ) -> None:
        self._app = app
        self._permissions = permissions
        self._base_url = base_url.rstrip("/")

    @property
    def identity(self) -> IdentityService:
        service: IdentityService = self._app.state.identity
        return service

    @property
    def oauth(self) -> OAuthService | None:
        """OAuth sign-in, when it is on (an https address)."""
        found: OAuthService | None = getattr(self._app.state, "oauth", None)
        return found

    def caller(self) -> CurrentUser:
        token = get_access_token()
        user = (token.claims or {}).get(CALLER) if token else None
        if not isinstance(user, CurrentUser):
            raise ToolError("Not signed in. Connect the Outbound MCP server again.")
        bind(user_id=user.user.id)
        return user

    def read_only(self) -> bool:
        """Whether the token of this call may only read."""
        token = get_access_token()
        return bool((token.claims or {}).get(READ_ONLY)) if token else True

    def admin_workspaces(self, user: CurrentUser) -> list[Workspace]:
        """The workspaces this person is an admin of, open or suspended."""
        return [w for w, role in self.identity.workspaces_of(user) if role is MembershipRole.ADMIN]

    def workspace(self, user: CurrentUser, named: str | None) -> Workspace:
        places = self.admin_workspaces(user)
        if named and named.strip():
            key = named.strip().lower()
            found = next((w for w in places if key in (w.id, w.slug)), None)
            if found is None:
                # The same answer whether it exists or not, and whatever their role in it.
                raise ToolError(
                    "You are not an admin of a workspace with that id or slug. "
                    "Call list_workspaces to see the ones you can use."
                )
        elif len(places) == 1:
            found = places[0]
        elif not places:
            raise ToolError(
                "You are not an admin of any workspace, and the MCP server is for workspace "
                "admins only. Ask an admin of your workspace to make you one."
            )
        else:
            slugs = ", ".join(w.slug for w in places)
            raise ToolError(f"Say which workspace in `workspace`: one of {slugs}.")
        if found.status is WorkspaceStatus.SUSPENDED:
            raise ToolError("This workspace is closed. Contact support.")
        return found

    @contextmanager
    def call(self, tool: str, workspace: str | None) -> Iterator[Services]:
        """The services of the workspace a tool acts in, checked; logs the call's outcome."""
        with self.open(tool, workspace) as opened:
            yield opened.svc

    @contextmanager
    def open(self, tool: str, workspace: str | None) -> Iterator[Opened]:
        """As ``call``, with the workspace itself and links to its pages."""
        permission = self._permissions[tool]
        if permission is None:  # an account tool: it names no workspace
            raise RuntimeError(f"{tool} acts on the account, not a workspace")
        started = time.monotonic()
        outcome, workspace_id, user_id, kind = "ok", None, None, None
        try:
            user = self.caller()
            user_id = user.user.id
            place = self.workspace(user, workspace)
            workspace_id, kind = place.id, place.kind
            bind(workspace_id=place.id)
            note_use(self._app.state.container, place.id)
            if not can(Principal(user.user.id, role=MembershipRole.ADMIN), permission):
                raise ToolError(
                    "Workspace admins cannot do this through a chat app. "
                    "Do it in the web app instead."
                )
            reading = permission in READ
            if not reading and self.read_only():
                raise ToolError(
                    "This connection is read-only, so it cannot change anything. To let it act, "
                    "make a token that can act in Settings → Integrations, or disconnect this "
                    "app and approve it again without *Read only*."
                )
            if not reading:
                refusal = access_ended(self._container, place.id)
                if refusal:
                    raise ToolError(refusal)
            source: ServicesSource = self._app.state.services_source
            svc = source.for_tenant(place.id, actor=f"user:{user.user.id}", read_only=reading)
            svc = replace(
                svc, user_id=user.user.id, actor_role=MembershipRole.ADMIN.value,
                workspace_kind=place.kind, channel=ActivityChannel.MCP,
            )  # fmt: skip
            yield Opened(svc, place, self._base_url)
        except ToolError:
            outcome = "refused"
            raise
        # Any failure becomes a message the model can relay; a bug is logged in _explain.
        except Exception as error:  # noqa: BLE001
            outcome = "failed"
            raise ToolError(_explain(error, tool)) from None
        finally:
            log.info(
                "mcp_tool_called",
                tool=tool,
                workspace_id=workspace_id,
                outcome=outcome,
                duration_ms=round((time.monotonic() - started) * 1000),
            )
            self._record(tool, outcome, user_id, workspace_id, kind)

    @contextmanager
    def account(self, tool: str) -> Iterator[CurrentUser]:
        """The signed-in person, for a tool that names no workspace."""
        started, outcome, user_id = time.monotonic(), "ok", None
        try:
            user = self.caller()
            user_id = user.user.id
            yield user
        except ToolError:
            outcome = "refused"
            raise
        # Any failure becomes a message the model can relay; a bug is logged in _explain.
        except Exception as error:  # noqa: BLE001
            outcome = "failed"
            raise ToolError(_explain(error, tool)) from None
        finally:
            log.info(
                "mcp_tool_called",
                tool=tool,
                outcome=outcome,
                duration_ms=round((time.monotonic() - started) * 1000),
            )
            self._record(tool, outcome, user_id, None, None)

    def _record(
        self,
        tool: str,
        outcome: str,
        user_id: str | None,
        workspace_id: str | None,
        kind: WorkspaceKind | None,
    ) -> None:
        """Note the call in the staff's activity log (best-effort), once the caller is known."""
        if user_id is None:
            return
        self.identity.activity.record(
            MCP_TOOL_CALLED, ActivityCategory.MCP, channel=ActivityChannel.MCP, user_id=user_id,
            workspace_id=workspace_id, workspace_kind=kind,
            actor_role=MembershipRole.ADMIN.value if workspace_id else None,
            properties={"tool": tool, "outcome": outcome, "read_only": self.read_only()},
        )  # fmt: skip

    @property
    def _container(self) -> Container:
        container: Container = self._app.state.container
        return container


def _explain(error: Exception, tool: str) -> str:
    """What the model is told when a tool fails: the same words the web app shows."""
    if isinstance(error, NotFound):
        return "That does not exist in this workspace."
    if isinstance(error, ApiError):
        return error.detail
    if isinstance(error, ConcurrencyConflict):
        return "It changed while you were working on it. Read it again and retry."
    refusals = (LeadError, ReviewError, IllegalTransition, SettingsError, InvalidInput)
    if isinstance(error, refusals):
        return str(error)
    if isinstance(error, ValidationError):  # a value the web app's form would refuse too
        first = error.errors()[0]
        where = ".".join(str(p) for p in first.get("loc", ()))
        return f"{where or 'A value'}: {first.get('msg', 'not allowed')}."
    if isinstance(error, NoCredits):
        return f"{error.reason.capitalize()}. Credits renew on {error.renews:%d %b %Y}."
    log.exception("mcp_tool_error", tool=tool, error_type=type(error).__name__)
    return "Something went wrong on the Outbound server. Try again later."


def dump(model: Any) -> Any:
    """A response model (or a list of them) as plain JSON values."""
    if isinstance(model, list):
        return [dump(item) for item in model]
    return model.model_dump(mode="json")
