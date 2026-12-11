"""Settings → Integrations: the workspace's intake webhook (Phase 6c) and the MCP server's
personal tokens.

A personal token belongs to the person who made it, not to the workspace: it reaches every
workspace they are an admin of, and only while they are. Only admins see this card
(``INTEGRATIONS_MANAGE``), which matches who the MCP server lets in.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from outbound.api.deps import (
    Services,
    Tenant,
    identity,
    record_activity,
    record_audit,
    require,
    services,
)
from outbound.api.errors import ApiError
from outbound.api.schemas import (
    McpAppOut,
    McpOut,
    McpTokenIn,
    McpTokenMadeOut,
    McpTokenOut,
    WebhookInfoOut,
    WebhookSecretOut,
)
from outbound.domain import activity as act
from outbound.domain.enums import ActivityCategory
from outbound.domain.permissions import Permission as P
from outbound.services.identity import IdentityError, IdentityService
from outbound.services.oauth import OAuthService

router = APIRouter(prefix="/api/integrations", tags=["integrations"])
Svc = Annotated[Services, Depends(services)]
Ids = Annotated[IdentityService, Depends(identity)]
Admin = Annotated[Tenant, Depends(require(P.INTEGRATIONS_MANAGE))]


def _path(svc: Services) -> str:
    return f"/api/intake/webhook/{svc.workspace_id}"


MANAGE = [Depends(require(P.INTEGRATIONS_MANAGE))]


@router.get("/webhook", response_model=WebhookInfoOut, dependencies=MANAGE)
def webhook_info(svc: Svc) -> WebhookInfoOut:
    return WebhookInfoOut(path=_path(svc), configured=svc.webhook.configured())


@router.post("/webhook/rotate", response_model=WebhookSecretOut, dependencies=MANAGE)
def rotate_webhook_secret(svc: Svc) -> WebhookSecretOut:
    """A new secret, shown this once. Senders using the old one are refused from now on."""
    secret = svc.webhook.rotate_secret()
    record_activity(svc, act.WEBHOOK_SECRET_ROTATED, ActivityCategory.INTEGRATIONS)
    record_audit(svc, "webhook_secret_rotated")
    return WebhookSecretOut(path=_path(svc), secret=secret)


def _mcp(request: Request, ids: IdentityService, ctx: Tenant) -> McpOut:
    config = request.app.state.container.settings
    oauth: OAuthService | None = getattr(request.app.state, "oauth", None)
    return McpOut(
        enabled=config.mcp_enabled,
        url=f"{config.app_base_url.rstrip('/')}/mcp",
        oauth=oauth is not None,
        tokens=[McpTokenOut.model_validate(t) for t in ids.api_tokens(ctx.user)],
        apps=[McpAppOut.model_validate(a) for a in oauth.apps(ctx.user)] if oauth else [],
    )


@router.get("/mcp", response_model=McpOut)
def mcp(request: Request, ctx: Admin, ids: Ids) -> McpOut:
    """The MCP server's address and your personal tokens for it."""
    return _mcp(request, ids, ctx)


@router.post("/mcp/tokens", response_model=McpTokenMadeOut, status_code=201)
def create_mcp_token(body: McpTokenIn, ctx: Admin, ids: Ids) -> McpTokenMadeOut:
    """A new personal token, shown this once."""
    try:
        token, made = ids.create_api_token(
            ctx.user, body.name, expires_in_days=body.expires_in_days, read_only=body.read_only
        )
    except IdentityError as error:
        raise ApiError(error.status, error.code, error.detail) from None
    return McpTokenMadeOut(token=token, item=McpTokenOut.model_validate(made))


@router.delete("/mcp/tokens/{token_id}", response_model=McpOut)
def revoke_mcp_token(token_id: str, request: Request, ctx: Admin, ids: Ids) -> McpOut:
    """Revoke one of your tokens; a chat app using it is refused from its next call."""
    ids.revoke_api_token(ctx.user, token_id)
    return _mcp(request, ids, ctx)


@router.delete("/mcp/apps/{client_id}", response_model=McpOut)
def disconnect_mcp_app(client_id: str, request: Request, ctx: Admin, ids: Ids) -> McpOut:
    """Sign a chat app out: every token it holds for you stops working."""
    oauth: OAuthService | None = getattr(request.app.state, "oauth", None)
    if oauth is None:
        raise ApiError(404, "not_found", "That app is not connected.")
    try:
        oauth.disconnect(ctx.user, client_id)
    except IdentityError as error:
        raise ApiError(error.status, error.code, error.detail) from None
    return _mcp(request, ids, ctx)
