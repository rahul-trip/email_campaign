"""What a person says to the platform staff: in-app feedback, requests for credits or more time or
a question, and reading and answering their own conversations (Settings → Messages).

The staff's side is in ``routers/admin.py``. Message text is never logged."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Request

from outbound.api.auth import LoginThrottle
from outbound.api.deps import Tenant, current_user, require
from outbound.api.errors import ApiError
from outbound.api.schemas import (
    ConversationCreatedOut,
    ConversationItemOut,
    ConversationMessageOut,
    ConversationOut,
    FeedbackIn,
    MessageBodyIn,
    RequestIn,
)
from outbound.db.types import utcnow
from outbound.domain.enums import ConversationKind
from outbound.domain.permissions import Permission as P
from outbound.services.admin import AdminError
from outbound.services.conversations import (
    AlreadyWaiting,
    BoardItem,
    ConversationService,
    Thread,
    decode_screenshot,
)
from outbound.services.identity import CurrentUser

router = APIRouter(prefix="/api", tags=["conversations"])
User = Annotated[CurrentUser, Depends(current_user)]


def conversations(request: Request) -> ConversationService:
    service: ConversationService = request.app.state.conversations
    return service


Conv = Annotated[ConversationService, Depends(conversations)]


def _slow_down(request: Request, user_id: str, what: str) -> None:
    """At most ten of each in ten minutes per person (the app's in-memory limiter)."""
    limiter: LoginThrottle = request.app.state.conversation_throttle
    key = f"{what}:{user_id}"
    if limiter.blocked(key):
        raise ApiError(
            429, "too_many_messages", "You have sent a lot just now. Wait a few minutes."
        )
    limiter.failed(key)  # counts this one


def item_out(item: BoardItem, now: datetime | None = None) -> ConversationItemOut:
    moment = now or utcnow()
    return ConversationItemOut(
        type=item.type,
        id=item.id, kind=item.kind, title=item.title, workspace_id=item.workspace_id,
        workspace_name=item.workspace_name, status=item.status, created_at=item.created_at,
        updated_at=item.updated_at,
        age_seconds=max(0, int((moment - item.created_at).total_seconds())),
        advice=item.advice, count=item.count, has_screenshot=item.has_screenshot,
        messages=item.messages, credits=item.credits,
    )  # fmt: skip


def thread_out(found: Thread) -> ConversationOut:
    c = found.conversation
    return ConversationOut(
        id=c.id, kind=c.kind.value, title=found.title, status=c.status.value,
        workspace_id=c.workspace_id, workspace_name=found.workspace_name,
        created_at=c.created_at, updated_at=c.updated_at, has_screenshot=found.has_screenshot,
        messages=[
            ConversationMessageOut(
                id=m.id, from_staff=m.from_staff, body=m.body, created_at=m.created_at
            )
            for m in found.messages
        ],
    )  # fmt: skip


@router.post("/feedback", response_model=ConversationCreatedOut, status_code=201)
def send_feedback(
    body: FeedbackIn,
    request: Request,
    ctx: Annotated[Tenant, Depends(require(P.SETTINGS_READ))],
    service: Conv,
) -> ConversationCreatedOut:
    """Feedback from any member: a short reason (chip), words, or both, with the page and
    context, and optionally a screenshot (a data URL, at most 1.5 MB) and the box drawn on it."""
    user_id = ctx.user.user.id
    if (
        not (body.chip and body.chip.strip())
        and not (body.text and body.text.strip())
        and not body.screenshot
    ):
        raise ApiError(
            422, "feedback_empty", "Pick a short reason, write a few words or add a screenshot."
        )
    _slow_down(request, user_id, "feedback")
    try:
        shot = decode_screenshot(body.screenshot) if body.screenshot else None
        made = service.send_feedback(
            user_id, ctx.workspace_id, chip=body.chip, text=body.text, page=body.page,
            context=body.context.model_dump(),
            highlight=body.highlight.model_dump() if body.highlight else None,
            screenshot=shot,
        )  # fmt: skip
    except AdminError as error:
        raise ApiError(error.status, error.code, error.detail) from None
    return ConversationCreatedOut(id=made)


@router.post("/requests", response_model=ConversationCreatedOut, status_code=201)
def send_request(
    body: RequestIn,
    request: Request,
    # A read permission, as for credits: asking must work when access has ended.
    ctx: Annotated[Tenant, Depends(require(P.LEADS_READ))],
    service: Conv,
) -> ConversationCreatedOut:
    """Ask the team for AI credits, more time or an answer to a question."""
    user_id = ctx.user.user.id
    _slow_down(request, user_id, "request")
    try:
        made = service.send_request(
            user_id, ctx.workspace_id, ConversationKind(body.kind),
            text=body.text, credits=body.credits,
        )  # fmt: skip
    except AlreadyWaiting as error:
        raise ApiError(
            409, error.code, error.detail, {"conversation_id": error.conversation_id}
        ) from None
    except AdminError as error:
        raise ApiError(error.status, error.code, error.detail) from None
    return ConversationCreatedOut(id=made)


@router.get("/me/conversations", response_model=list[ConversationItemOut])
def my_conversations(user: User, service: Conv) -> list[ConversationItemOut]:
    """The person's own conversations, newest activity first, across their workspaces."""
    now = utcnow()
    return [item_out(i, now) for i in service.mine(user.user.id)]


@router.get("/me/conversations/{conversation_id}", response_model=ConversationOut)
def my_conversation(conversation_id: str, user: User, service: Conv) -> ConversationOut:
    """One conversation with its messages; 404 unless it is theirs."""
    return thread_out(service.thread_for(user.user.id, conversation_id))


@router.post("/me/conversations/{conversation_id}/messages", response_model=ConversationOut)
def reply(
    conversation_id: str, body: MessageBodyIn, request: Request, user: User, service: Conv
) -> ConversationOut:
    """Answer in a conversation of their own; it goes back to waiting for the team."""
    service.thread_for(user.user.id, conversation_id)  # 404 before the limiter counts
    _slow_down(request, user.user.id, "reply")
    try:
        return thread_out(service.reply_as_person(user.user.id, conversation_id, body.body))
    except AdminError as error:
        raise ApiError(error.status, error.code, error.detail) from None
