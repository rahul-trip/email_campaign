"""Signing in and out, passwords, and accepting an invitation (Phase 6b)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response
from fastapi.concurrency import run_in_threadpool

from outbound.api.auth import LoginThrottle, clear_session, session_token, set_session
from outbound.api.deps import current_user, identity
from outbound.api.errors import ApiError
from outbound.api.schemas import (
    AcceptIn,
    AttributionIn,
    ChangePasswordIn,
    DeleteAccountIn,
    ForgotIn,
    InvitationOut,
    LoginIn,
    Me,
    MyWorkspace,
    RemovalConfirmIn,
    RemovalIn,
    ResetCheckOut,
    ResetIn,
    SignInLinkIn,
    SignInLinkUseIn,
    UserOut,
)
from outbound.logging import bind
from outbound.services.identity import CurrentUser, IdentityError, IdentityService, SignedIn

router = APIRouter(prefix="/api/auth", tags=["auth"])
Ids = Annotated[IdentityService, Depends(identity)]
User = Annotated[CurrentUser, Depends(current_user)]


def _client(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _me(ids: IdentityService, user: CurrentUser) -> Me:
    workspaces, lost = ids.my_workspaces(user)
    return Me(
        user=UserOut(
            id=user.user.id,
            email=user.user.email,
            name=user.user.name,
            platform_role=user.user.platform_role.value if user.user.platform_role else None,
            marketing_opt_in=user.user.marketing_opt_in,
        ),
        workspaces=[
            MyWorkspace(
                id=w.id,
                slug=w.slug,
                name=w.name,
                status=w.status.value,
                role=role.value if role else None,
                kind=w.kind,
            )
            for w, role in workspaces
        ],
        needs_new_workspace=lost,
    )


def _signed_in(request: Request, response: Response, ids: IdentityService, signed: SignedIn) -> Me:
    set_session(request, response, signed.token, signed.max_age)
    return _me(ids, signed.current)


def _touch(attribution: AttributionIn | None) -> dict[str, Any] | None:
    return attribution.model_dump(exclude_none=True) if attribution else None


def _refuse(error: IdentityError) -> ApiError:
    return ApiError(error.status, error.code, error.detail)


@router.post("/login", response_model=Me)
def login(body: LoginIn, request: Request, response: Response, ids: Ids) -> Me:
    throttle: LoginThrottle = request.app.state.throttle
    client = _client(request)
    bind(client_ip=client)
    if throttle.blocked(client):
        raise ApiError(429, "too_many_attempts", "Too many failed sign-ins. Wait a minute.")
    try:
        signed = ids.login(
            body.email, body.password, ip=client, user_agent=request.headers.get("user-agent"),
            attribution=_touch(body.attribution),
        )  # fmt: skip
    except IdentityError as error:
        if error.code == "bad_credentials":
            throttle.failed(client)
        raise _refuse(error) from None
    throttle.succeeded(client)
    return _signed_in(request, response, ids, signed)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, ids: Ids) -> None:
    ids.logout(session_token(request))
    clear_session(request, response)
    # The browser's HTTP cache only: never "storage", the app keeps typed drafts there.
    response.headers["Clear-Site-Data"] = '"cache"'


@router.post("/logout-others")
def logout_others(user: User, ids: Ids) -> dict[str, int]:
    return {"signed_out": ids.logout_everywhere(user)}


@router.get("/me", response_model=Me)
def me(user: User, ids: Ids) -> Me:
    return _me(ids, user)


@router.post("/password/forgot", status_code=202)
async def forgot(body: ForgotIn, request: Request, ids: Ids) -> dict[str, str]:
    # Sending can take a moment; the answer is the same whether or not the account exists.
    await run_in_threadpool(ids.forgot, body.email, client=_client(request))
    return {"detail": "If that address has an account, a reset link is on its way."}


@router.post("/sign-in-link", status_code=202)
def request_sign_in_link(
    body: SignInLinkIn, request: Request, after: BackgroundTasks, ids: Ids
) -> dict[str, str]:
    """Public. Email a sign-in link. The answer is always the same, and is given before anything
    is looked up or sent, so neither its words nor its time say whether an account exists."""
    after.add_task(ids.request_sign_in_link, body.email, client=_client(request))
    return {"detail": "If that address can sign in by email, a link is on its way."}


@router.post("/sign-in-link/use", response_model=Me)
def use_sign_in_link(body: SignInLinkUseIn, request: Request, response: Response, ids: Ids) -> Me:
    """Public. Sign in with the link's token. Only this POST uses it up: a mail scanner that
    opens the link's page does not."""
    bind(client_ip=_client(request))
    try:
        signed = ids.sign_in_with_link(
            body.token, ip=_client(request), user_agent=request.headers.get("user-agent"),
            attribution=_touch(body.attribution),
        )  # fmt: skip
    except IdentityError as error:
        raise _refuse(error) from None
    return _signed_in(request, response, ids, signed)


@router.get("/password/reset/{token}", response_model=ResetCheckOut)
def reset_check(token: str, request: Request, ids: Ids) -> ResetCheckOut:
    """Public. Whether a reset link can still be used, without using it up, so the page can show
    a dead link before a person types a password. The answer is only ``valid`` true or false and
    names no account. Rate-limited per token and per client."""
    try:
        return ResetCheckOut(valid=ids.reset_link_usable(token, client=_client(request)))
    except IdentityError as error:
        raise _refuse(error) from None


@router.post("/password/reset", response_model=Me)
def reset(body: ResetIn, request: Request, response: Response, ids: Ids) -> Me:
    try:
        return _signed_in(request, response, ids, ids.reset(body.token, body.password))
    except IdentityError as error:
        raise _refuse(error) from None


@router.post("/password/change", status_code=204)
def change_password(body: ChangePasswordIn, user: User, ids: Ids) -> None:
    try:
        ids.change_password(user, body.current_password, body.new_password)
    except IdentityError as error:
        raise _refuse(error) from None


@router.post("/account/delete", status_code=204)
def delete_account(
    body: DeleteAccountIn, request: Request, response: Response, user: User, ids: Ids
) -> None:
    try:
        ids.delete_account(user.user.id, by=user.user.id, password=body.password)
    except IdentityError as error:
        raise _refuse(error) from None
    clear_session(request, response)


@router.get("/invitations/{token}", response_model=InvitationOut)
def invitation(token: str, ids: Ids) -> InvitationOut:
    try:
        found = ids.invitation(token)
    except IdentityError as error:
        raise _refuse(error) from None
    return InvitationOut(
        email=found.email,
        workspace_name=found.workspace_name,
        role=found.role.value if found.role else None,
        has_account=found.has_account,
        workspace_kind=found.workspace_kind,
        first_person=found.first_person,
    )


@router.post("/invitations/{token}/accept", response_model=Me)
def accept(token: str, body: AcceptIn, request: Request, response: Response, ids: Ids) -> Me:
    current = ids.authenticate(session_token(request))
    try:
        result = ids.accept(
            token,
            password=body.password,
            name=body.name,
            accept_terms=body.accept_terms,
            current=current,
            ip=_client(request),
            user_agent=request.headers.get("user-agent"),
            marketing_opt_in=body.marketing_opt_in,
            attribution=_touch(body.attribution),
        )
    except IdentityError as error:
        raise _refuse(error) from None
    if isinstance(result, SignedIn):
        return _signed_in(request, response, ids, result)
    return _me(ids, result)


@router.post("/remove-my-data", status_code=202)
async def request_removal(body: RemovalIn, ids: Ids) -> dict[str, str]:
    """Public. Sends a confirmation link to the address; never says whether we held it."""
    await run_in_threadpool(ids.request_data_removal, body.email)
    return {"detail": "If that address is a valid one, a confirmation link is on its way."}


@router.post("/remove-my-data/confirm", status_code=200)
def confirm_removal(body: RemovalConfirmIn, ids: Ids) -> dict[str, str]:
    try:
        ids.confirm_data_removal(body.token)
    except IdentityError as error:
        raise _refuse(error) from None
    return {"detail": "Done. Your details were removed and will not be added again."}
