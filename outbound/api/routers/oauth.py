"""The consent page behind OAuth sign-in for chat apps (``/connect`` in the web app).

A chat app's ``/authorize`` sends the browser to ``/connect?request=…``. The page reads the
sign-in here and posts the person's answer; approving mints the single-use code and returns the
chat app's address to send the browser to. Both routes act on the signed-in person's own
account, not on a workspace: the app will reach every workspace they are an admin of, which the
page lists before they approve.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from outbound.api.deps import current_user
from outbound.api.errors import ApiError
from outbound.api.schemas import SignInAnswerIn, SignInDoneOut, SignInOut, SignInWorkspaceOut
from outbound.services.identity import CurrentUser, IdentityError
from outbound.services.oauth import OAuthService

router = APIRouter(prefix="/api/oauth", tags=["oauth"])
User = Annotated[CurrentUser, Depends(current_user)]


def _oauth(request: Request) -> OAuthService:
    found: OAuthService | None = getattr(request.app.state, "oauth", None)
    if found is None:
        raise ApiError(404, "oauth_off", "Signing chat apps in is not switched on here.")
    return found


OAuth = Annotated[OAuthService, Depends(_oauth)]


@router.get("/sign-ins/{request_id}", response_model=SignInOut)
def sign_in(request_id: str, user: User, oauth: OAuth) -> SignInOut:
    """Which app asks, where it sends you back, and the workspaces it will reach."""
    try:
        found = oauth.sign_in(user, request_id)
    except IdentityError as error:
        raise ApiError(error.status, error.code, error.detail) from None
    return SignInOut(
        client_name=found.client_name,
        redirect_host=found.redirect_host,
        workspaces=[SignInWorkspaceOut(slug=w.slug, name=w.name) for w in found.workspaces],
        read_only_requested=found.read_only_requested,
        verified_host=found.verified_host,
    )


@router.post("/sign-ins/{request_id}", response_model=SignInDoneOut)
def answer(request_id: str, body: SignInAnswerIn, user: User, oauth: OAuth) -> SignInDoneOut:
    """Approve (a code for the app) or refuse (``access_denied``); either way, where to go."""
    try:
        url = (
            oauth.approve(user, request_id, read_only=body.read_only)
            if body.approve
            else oauth.refuse(user, request_id)
        )
    except IdentityError as error:
        raise ApiError(error.status, error.code, error.detail) from None
    return SignInDoneOut(redirect_url=url)
