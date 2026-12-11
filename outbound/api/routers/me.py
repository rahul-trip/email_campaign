"""What a signed-in person does before, or beside, any workspace: make one, ask to join one, and
read their notifications (Phase 6h). None of it names a workspace, so none of it is a tenant
route; each call acts only on the caller's own account."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from outbound.api.deps import current_user, identity
from outbound.api.errors import ApiError
from outbound.api.schemas import (
    CreateWorkspaceIn,
    JoinIn,
    MarketingPreferenceIn,
    MyJoinRequestOut,
    MyWorkspace,
    MyWorkspaceRequestOut,
    NotificationOut,
    NotificationsOut,
    ReadIn,
    UserOut,
    WorkspaceRequestIn,
)
from outbound.db.types import utcnow
from outbound.logging import get_logger
from outbound.services.identity import CurrentUser, IdentityError, IdentityService, MyJoinRequest

log = get_logger(__name__)
router = APIRouter(prefix="/api/me", tags=["me"])
Ids = Annotated[IdentityService, Depends(identity)]
User = Annotated[CurrentUser, Depends(current_user)]


def _request(found: MyJoinRequest) -> MyJoinRequestOut:
    return MyJoinRequestOut(
        id=found.request.id,
        workspace_name=found.workspace_name,
        status=found.request.status.value,
        created_at=found.request.created_at,
    )


@router.post("/workspaces", response_model=MyWorkspace, status_code=201)
def create_workspace(body: CreateWorkspaceIn, user: User, ids: Ids) -> MyWorkspace:
    """Make a workspace; the caller becomes its admin."""
    try:
        made = ids.create_my_workspace(user, body.name, website=body.website, kind=body.kind)
    except IdentityError as error:
        raise ApiError(error.status, error.code, error.detail) from None
    return MyWorkspace(
        id=made.id,
        slug=made.slug,
        name=made.name,
        status=made.status.value,
        role="admin",
        kind=made.kind,
    )


@router.get("/workspace-request", response_model=MyWorkspaceRequestOut | None)
def my_workspace_request(user: User, ids: Ids) -> MyWorkspaceRequestOut | None:
    """The open request for a new workspace, if this person made one."""
    found = ids.my_workspace_request(user)
    if found is None:
        return None
    data = found["data"] or {}
    return MyWorkspaceRequestOut(
        name=data.get("name", ""), created_at=found["at"], kind=data.get("kind") or None
    )


@router.post("/workspace-request", response_model=MyWorkspaceRequestOut, status_code=201)
def request_workspace(
    body: WorkspaceRequestIn, user: User, ids: Ids, request: Request
) -> MyWorkspaceRequestOut:
    """Ask the platform staff for a new workspace, after one was deleted."""
    try:
        ids.request_workspace(user, body.name, website=body.website, note=body.note, kind=body.kind)
    except IdentityError as error:
        raise ApiError(error.status, error.code, error.detail) from None
    try:  # the same ask as a conversation on the notice board
        request.app.state.conversations.send_workspace_request(
            user.user.id, name=body.name, website=body.website, note=body.note, kind=body.kind
        )
    except Exception:
        log.warning("workspace_request_conversation_failed", exc_info=True)
    return my_workspace_request(user, ids) or MyWorkspaceRequestOut(
        name=body.name, created_at=utcnow(), kind=body.kind
    )


@router.get("/join-requests", response_model=list[MyJoinRequestOut])
def join_requests(user: User, ids: Ids) -> list[MyJoinRequestOut]:
    return [_request(found) for found in ids.my_join_requests(user)]


@router.post("/join-requests", response_model=MyJoinRequestOut, status_code=201)
def request_to_join(body: JoinIn, user: User, ids: Ids) -> MyJoinRequestOut:
    """Ask to join the workspace with this code; its admins are told and decide."""
    try:
        return _request(ids.request_to_join(user, body.code))
    except IdentityError as error:
        raise ApiError(error.status, error.code, error.detail) from None


@router.get("/notifications", response_model=NotificationsOut)
def notifications(user: User, ids: Ids, workspace_id: str | None = None) -> NotificationsOut:
    """The person's notices. With ``workspace_id``, only that workspace's (it only ever filters
    their own notices), and ``unread`` counts the same set."""
    items, unread = ids.notifications(user, workspace_id)
    return NotificationsOut(
        items=[
            NotificationOut(
                id=n.id,
                kind=n.kind.value,
                workspace_id=n.workspace_id,
                data=n.data,
                read=n.read_at is not None,
                created_at=n.created_at,
            )
            for n in items
        ],
        unread=unread,
    )


@router.post("/notifications/read", status_code=204)
def mark_read(body: ReadIn, user: User, ids: Ids) -> None:
    ids.mark_notifications_read(user, body.id)


@router.patch("/marketing", response_model=UserOut)
def set_marketing(body: MarketingPreferenceIn, user: User, ids: Ids) -> UserOut:
    """Opt in to, or out of, marketing email. Acts only on the caller's own account."""
    found = ids.set_marketing_preference(user.user.id, body.marketing_opt_in)
    return UserOut(
        id=found.id,
        email=found.email,
        name=found.name,
        platform_role=found.platform_role.value if found.platform_role else None,
        marketing_opt_in=found.marketing_opt_in,
    )
