"""Asking for an invitation to the invite-only alpha (public; staff decide under /api/admin)."""

from __future__ import annotations

import re
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from fastapi.concurrency import run_in_threadpool

from outbound.api.deps import identity
from outbound.api.errors import ApiError
from outbound.api.schemas import InviteRequestIn
from outbound.domain.enums import WorkspaceKind
from outbound.services.identity import IdentityError, IdentityService

router = APIRouter(prefix="/api", tags=["invite-requests"])
Ids = Annotated[IdentityService, Depends(identity)]
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _invalid(field: str, detail: str) -> ApiError:
    return ApiError(422, "invalid_field", detail, {"field": field})


@router.post("/invite-requests", status_code=202)
async def request_invite(body: InviteRequestIn, request: Request, ids: Ids) -> Response:
    """Public. The answer is 202 with no body whatever happened to the request (stored, already
    asked, or the address already has an account), so it never says who is known. A filled
    ``company_hp`` is a bot: answered the same, stored never."""
    if body.company_hp:
        return Response(status_code=202)
    email = body.email.strip().lower()
    name = " ".join(body.name.split())
    if not _EMAIL.match(email) or len(email) > 320:
        raise _invalid("email", "Enter a valid email address.")
    if not 1 <= len(name) <= 120:
        raise _invalid("name", "Enter your name, up to 120 characters.")
    try:
        kind = WorkspaceKind(body.kind)
    except ValueError:
        raise _invalid("kind", "Choose finding customers or finding a job.") from None
    website = (body.website or "").strip() or None
    if website and kind is not WorkspaceKind.SELLER:
        raise _invalid("website", "A website is only for finding customers.")
    if website and len(website) > 300:
        raise _invalid("website", "That website is too long.")
    note = (body.note or "").strip() or None
    if note and len(note) > 500:
        raise _invalid("note", "Keep the note to 500 characters.")
    client = request.client.host if request.client else None
    try:
        created = await run_in_threadpool(
            ids.request_invite, email=email, name=name, kind=kind, website=website,
            note=note, client=client,
        )  # fmt: skip
    except IdentityError as error:
        raise ApiError(error.status, error.code, error.detail) from None
    if created is not None:  # no name, no address: staff open the console to see who
        what = "finding customers" if kind is WorkspaceKind.SELLER else "finding a job"
        await run_in_threadpool(
            request.app.state.alerts.alert,
            f"invite_request:{created.id}",
            "A new invitation request",
            f"Someone asked for an invite ({what}).",
            link="/admin",
        )
    return Response(status_code=202)
