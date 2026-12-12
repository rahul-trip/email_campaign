"""Conversations between people and the platform staff, and in-app feedback.

The admin notice board is the one place where staff and people talk: it lists the platform's own
notices (``platform_issues``) and every request a person made as a conversation. A person sees
their conversations in Settings → Messages and may reply; a staff reply or action reaches their
bell and their email.

Rules this module keeps:

- Message text is never logged, put in an activity event, a staff alert or an email: those carry
  the kind, the page and ids only.
- Every staff action is audited, and the actions that reuse a service (credits, more time, a new
  workspace) go through that service so its own audit row and its rules apply.
- Sending anything never fails the person's request: a failed email or alert is logged and
  dropped.
"""

from __future__ import annotations

import base64
import binascii
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Any

from outbound.db.errors import NotFound
from outbound.db.identity import IdentityUnitOfWorkFactory
from outbound.db.platform import PlatformUnitOfWorkFactory
from outbound.db.types import utcnow
from outbound.domain import activity as act
from outbound.domain import conversations as words
from outbound.domain.entities import Conversation, ConversationMessage
from outbound.domain.enums import (
    ActivityCategory,
    ConversationKind,
    ConversationStatus,
    InviteRequestStatus,
    NotificationKind,
    WorkspaceKind,
)
from outbound.domain.platform_issues import issue_words
from outbound.logging import get_logger
from outbound.providers.ports import TransactionalEmail
from outbound.services import email_templates as templates
from outbound.services.activity import ActivityRecorder
from outbound.services.admin import AdminError, AdminService
from outbound.services.email_layout import EmailLayout
from outbound.services.identity import IdentityError, IdentityService
from outbound.services.staff_alerts import StaffAlerts

log = get_logger(__name__)

# What people may ask for through POST /api/requests; a new workspace has its own route.
REQUESTABLE = (ConversationKind.CREDITS, ConversationKind.MORE_TIME, ConversationKind.QUESTION)
REQUEST_KINDS = (
    ConversationKind.CREDITS,
    ConversationKind.MORE_TIME,
    ConversationKind.NEW_WORKSPACE,
    ConversationKind.QUESTION,
)
FILTERS = ("all", "requests", "feedback", "platform", "people")
STAFF_LINK = "/admin/board"


@dataclass(frozen=True)
class Screenshot:
    mime: str
    content: bytes


@dataclass(frozen=True)
class BoardItem:
    type: str  # conversation | issue | invite
    id: str
    kind: str
    title: str
    workspace_id: str | None
    workspace_name: str | None
    status: str
    created_at: datetime
    updated_at: datetime
    advice: str | None = None  # an issue's "what to do"
    count: int | None = None  # how many times an issue happened
    has_screenshot: bool = False
    messages: int = 0
    credits: int | None = None  # the amount a credits request asked for


@dataclass(frozen=True)
class Thread:
    conversation: Conversation
    title: str
    workspace_name: str | None
    workspace_slug: str | None
    person: str | None  # the person's email, for staff only
    messages: list[ConversationMessage]
    has_screenshot: bool


class AlreadyWaiting(AdminError):
    """The person already has a request of this kind waiting in this workspace."""

    def __init__(self, conversation_id: str) -> None:
        super().__init__(
            409, "already_waiting", "You already have a request like this waiting for the team."
        )
        self.conversation_id = conversation_id


def decode_screenshot(data_url: str) -> Screenshot:
    """A ``data:image/…;base64,…`` URL as bytes. 422 for something that is not a screenshot,
    413 for one over the limit."""
    head, _, payload = data_url.partition(",")
    mime = head.removeprefix("data:").split(";", 1)[0].strip().lower()
    if not head.startswith("data:") or ";base64" not in head or mime not in words.SCREENSHOT_MIMES:
        raise AdminError(422, "bad_screenshot", "Send the screenshot as a WebP, JPEG or PNG image.")
    # Base64 is four characters for three bytes: refuse before decoding what is far too large.
    if len(payload) > words.MAX_SCREENSHOT_BYTES * 4 // 3 + 8:
        raise _too_big()
    try:
        content = base64.b64decode(payload, validate=True)
    except (binascii.Error, ValueError):
        raise AdminError(
            422, "bad_screenshot", "Send the screenshot as a WebP, JPEG or PNG image."
        ) from None
    if len(content) > words.MAX_SCREENSHOT_BYTES:
        raise _too_big()
    return Screenshot(mime, content)


def _too_big() -> AdminError:
    return AdminError(
        413, "screenshot_too_big", "The screenshot is too large. Send your note without it."
    )


def _credits(c: Conversation) -> int | None:
    amount = c.data.get("credits") if c.kind is ConversationKind.CREDITS else None
    return amount if isinstance(amount, int) else None


class ConversationService:
    def __init__(
        self,
        identity: IdentityUnitOfWorkFactory,
        platform: PlatformUnitOfWorkFactory,
        admin: AdminService,
        identities: IdentityService,
        email: TransactionalEmail,
        layout: EmailLayout,
        alerts: StaffAlerts,
        *,
        now: Callable[[], datetime] = utcnow,
    ) -> None:
        self._identity = identity
        self._platform = platform
        self._admin = admin
        self._identities = identities
        self._email = email
        self._layout = layout
        self._alerts = alerts
        self._now = now
        self._activity = ActivityRecorder(identity)

    # ------------------------------------------------------------------ people: start

    def send_feedback(
        self,
        user_id: str,
        workspace_id: str,
        *,
        chip: str | None,
        text: str | None,
        page: str,
        context: Mapping[str, Any],
        highlight: Mapping[str, float] | None,
        screenshot: Screenshot | None,
    ) -> str:
        """A feedback note: the text (if any) is its first message; the screenshot is kept apart."""
        body = (text or "").strip()
        data = words.feedback_data(chip=chip, page=page, context=context, highlight=highlight)
        if not (data["chip"] or body or screenshot):
            raise AdminError(
                422, "feedback_empty", "Pick a short reason, write a few words or add a screenshot."
            )
        created = self._start(
            user_id, workspace_id, ConversationKind.FEEDBACK, data, body, screenshot=screenshot
        )
        self._activity.record(
            act.FEEDBACK_SENT, ActivityCategory.ACCOUNT, user_id=user_id, workspace_id=workspace_id,
            properties={
                "chip": data["chip"], "has_text": bool(body), "has_screenshot": bool(screenshot),
            },
        )  # fmt: skip
        return created.id

    def send_request(
        self,
        user_id: str,
        workspace_id: str,
        kind: ConversationKind,
        *,
        text: str | None = None,
        credits: int | None = None,
        alert: bool = True,
    ) -> str:
        """Ask the team for credits, more time or an answer. ``alert=False`` is for a request the
        existing credit route already tells the staff about."""
        if kind not in REQUESTABLE:
            raise AdminError(422, "bad_kind", "Choose credits, more time or a question.")
        body = (text or "").strip()
        if kind is ConversationKind.QUESTION and not body:
            raise AdminError(422, "text_required", "Write your question.")
        if kind is ConversationKind.CREDITS and not (credits or body):
            raise AdminError(422, "credits_required", "Say how many AI credits, or write a note.")
        if kind in (ConversationKind.CREDITS, ConversationKind.MORE_TIME):
            with self._identity() as ids:
                waiting = [
                    c
                    for c in ids.conversations.open_for(
                        kind, user_id=user_id, workspace_id=workspace_id
                    )
                    if c.status is ConversationStatus.WAITING
                ]
            if waiting:
                raise AlreadyWaiting(waiting[0].id)
        data: dict[str, Any] = {"credits": credits} if kind is ConversationKind.CREDITS else {}
        created = self._start(user_id, workspace_id, kind, data, body, alert=alert)
        self._activity.record(
            act.REQUEST_SENT, ActivityCategory.ACCOUNT, user_id=user_id, workspace_id=workspace_id,
            properties={"kind": kind.value},
        )  # fmt: skip
        return created.id

    def send_workspace_request(
        self, user_id: str, *, name: str, website: str, note: str, kind: WorkspaceKind | None
    ) -> str:
        """The request for a new workspace the existing route already recorded in the audit log."""
        data = {k: v for k, v in (("name", name.strip()), ("website", website.strip())) if v}
        if kind:
            data["kind"] = kind.value
        created = self._start(
            user_id, None, ConversationKind.NEW_WORKSPACE, data, note.strip(), alert=True
        )
        self._activity.record(
            act.REQUEST_SENT, ActivityCategory.ACCOUNT, user_id=user_id,
            properties={"kind": ConversationKind.NEW_WORKSPACE.value},
        )  # fmt: skip
        return created.id

    def _start(
        self,
        user_id: str,
        workspace_id: str | None,
        kind: ConversationKind,
        data: dict[str, Any],
        body: str,
        *,
        screenshot: Screenshot | None = None,
        alert: bool = True,
    ) -> Conversation:
        now = self._now()
        with self._identity() as ids:
            made = ids.conversations.create(
                workspace_id=workspace_id, user_id=user_id, kind=kind, data=data, created_at=now
            )
            if body:
                ids.conversations.add_message(
                    made.id, body[: words.MAX_BODY], from_staff=False, author_user_id=user_id,
                    status=ConversationStatus.WAITING, at=now,
                )  # fmt: skip
            if screenshot:
                ids.conversations.add_attachment(made.id, screenshot.mime, screenshot.content)
            ids.commit()
        log.info("conversation_started", conversation_id=made.id, kind=kind.value)
        if alert:
            self._staff_alert(made, reply=False)
        return made

    # ------------------------------------------------------------------ people: read and reply

    def mine(self, user_id: str) -> list[BoardItem]:
        """A person's own conversations, newest activity first, across workspaces."""
        with self._identity() as ids:
            found = ids.conversations.for_user(user_id)
            shown = [c.id for c in found]
            counts = ids.conversations.message_counts(shown)
            shots = ids.conversations.with_attachments(shown)
        names = self._workspace_names({c.workspace_id for c in found if c.workspace_id})
        return [
            BoardItem(
                "conversation", c.id, c.kind.value, words.title(c.kind, c.data), c.workspace_id,
                names.get(c.workspace_id or ""), c.status.value, c.created_at, c.updated_at,
                has_screenshot=c.id in shots, messages=counts.get(c.id, 0),
                credits=_credits(c),
            )
            for c in found
        ]  # fmt: skip

    def for_workspace(self, workspace_id: str) -> list[BoardItem]:
        """Every conversation of one workspace, all statuses, newest activity first."""
        with self._identity() as ids:
            found = ids.conversations.for_workspace(workspace_id)
            shown = [c.id for c in found]
            counts = ids.conversations.message_counts(shown)
            shots = ids.conversations.with_attachments(shown)
        names = self._workspace_names({workspace_id})
        return [
            BoardItem(
                "conversation", c.id, c.kind.value, words.title(c.kind, c.data), c.workspace_id,
                names.get(workspace_id), c.status.value, c.created_at, c.updated_at,
                has_screenshot=c.id in shots, messages=counts.get(c.id, 0), credits=_credits(c),
            )
            for c in found
        ]  # fmt: skip

    def board_counts(self) -> tuple[int, int]:
        """(people waiting on staff, open platform issues) for the Overview."""
        with self._identity() as ids:
            waiting = ids.conversations.listed(status=ConversationStatus.WAITING, limit=10_000)
            invites = ids.invite_requests.recent(InviteRequestStatus.OPEN)
        return len(waiting) + len(invites), len(self._admin.notice_board())

    def thread_for(self, user_id: str, conversation_id: str) -> Thread:
        with self._identity() as ids:
            found = ids.conversations.get_for_user(conversation_id, user_id)
            if found is None:
                raise NotFound(f"conversation {conversation_id}")
        return self._thread(found, staff=False)

    def reply_as_person(self, user_id: str, conversation_id: str, body: str) -> Thread:
        text = self._clean(body)
        with self._identity() as ids:
            found = ids.conversations.get_for_user(conversation_id, user_id)
            if found is None:
                raise NotFound(f"conversation {conversation_id}")
            ids.conversations.add_message(
                conversation_id, text, from_staff=False, author_user_id=user_id,
                status=ConversationStatus.WAITING, at=self._now(),
            )  # fmt: skip
            ids.commit()
        log.info("conversation_replied", conversation_id=conversation_id, from_staff=False)
        self._activity.record(
            act.CONVERSATION_REPLIED, ActivityCategory.ACCOUNT, user_id=user_id,
            workspace_id=found.workspace_id, properties={"from_staff": False},
        )  # fmt: skip
        self._staff_alert(found, reply=True)
        return self.thread_for(user_id, conversation_id)

    # ------------------------------------------------------------------ staff: the board

    def board(self, filter_: str = "all", status: str | None = None) -> list[BoardItem]:
        """Conversations and open platform issues in one list, newest activity first. With no
        ``status``, every conversation that is not done; ``status=done`` lists the closed ones.
        Issues have the status ``open`` and show only without a status filter."""
        if filter_ not in FILTERS:
            raise AdminError(
                422, "bad_filter", "Filter by all, people, requests, feedback or platform."
            )
        wanted = ConversationStatus(status) if status else None
        items: list[BoardItem] = []
        if filter_ != "platform":
            kinds = {
                "all": None,
                "people": None,
                "requests": REQUEST_KINDS,
                "feedback": (ConversationKind.FEEDBACK,),
            }[filter_]
            with self._identity() as ids:
                found = ids.conversations.listed(kinds=kinds, status=wanted)
                shown = [c.id for c in found]
                counts = ids.conversations.message_counts(shown)
                shots = ids.conversations.with_attachments(shown)
            names = self._workspace_names({c.workspace_id for c in found if c.workspace_id})
            items += [
                BoardItem(
                    "conversation", c.id, c.kind.value, words.title(c.kind, c.data),
                    c.workspace_id, names.get(c.workspace_id or ""), c.status.value,
                    c.created_at, c.updated_at, has_screenshot=c.id in shots,
                    messages=counts.get(c.id, 0), credits=_credits(c),
                )
                for c in found
            ]  # fmt: skip
        if filter_ in ("all", "platform") and wanted is None:
            items += self._issue_items()
        if filter_ in ("all", "requests", "people"):
            items += self._invite_items(wanted)
        return sorted(items, key=lambda i: i.updated_at, reverse=True)

    def _issue_items(self) -> list[BoardItem]:
        out = []
        for issue in self._admin.notice_board():
            title, advice = issue_words(issue.kind, issue.model, issue.step, issue.max_tokens)
            out.append(
                BoardItem(
                    "issue", issue.id, issue.kind, title,
                    issue.workspace_id, None, "open", issue.first_at, issue.last_at,
                    advice=advice, count=issue.count,
                )
            )  # fmt: skip
        names = self._workspace_names({i.workspace_id for i in out if i.workspace_id})
        return [replace(i, workspace_name=names.get(i.workspace_id or "")) for i in out]

    def _invite_items(self, status: ConversationStatus | None) -> list[BoardItem]:
        """Open requests for an invitation (``type: invite``). They are open until staff approve
        or dismiss them under /api/admin/invite-requests, so they show as ``waiting`` and only
        when the status filter is empty or ``waiting``."""
        if status not in (None, ConversationStatus.WAITING):
            return []
        with self._identity() as ids:
            found = ids.invite_requests.recent(InviteRequestStatus.OPEN)
        return [
            BoardItem(
                "invite", r.id, r.kind.value,
                "Asked for an invitation ("
                + ("finding customers" if r.kind is WorkspaceKind.SELLER else "finding a job")
                + ")",
                None, None, ConversationStatus.WAITING.value, r.created_at, r.created_at,
            )
            for r in found
        ]  # fmt: skip

    # ------------------------------------------------------------------ staff: one conversation

    def staff_thread(self, conversation_id: str) -> Thread:
        with self._identity() as ids:
            found = ids.conversations.get(conversation_id)
            if found is None:
                raise NotFound(f"conversation {conversation_id}")
        return self._thread(found, staff=True)

    def screenshot(self, conversation_id: str) -> Screenshot:
        with self._identity() as ids:
            found = ids.conversations.attachment(conversation_id)
        if found is None:
            raise AdminError(404, "no_screenshot", "This conversation has no screenshot.")
        return Screenshot(*found)

    def reply(self, conversation_id: str, body: str, *, by: str) -> Thread:
        text = self._clean(body)
        found = self._post_staff(conversation_id, text, by=by)
        self._audit("conversation_replied", found, by)
        self._tell_person(found)
        return self._thread(self._get(conversation_id), staff=True)

    def done(self, conversation_id: str, *, by: str) -> Thread:
        found = self._get(conversation_id)
        with self._identity() as ids:
            ids.conversations.close(conversation_id, by=by, at=self._now())
            ids.commit()
        self._audit("conversation_done", found, by)
        return self._thread(self._get(conversation_id), staff=True)

    def dismiss(self, conversation_id: str, *, by: str, reason: str | None = None) -> Thread:
        found = self._get(conversation_id)
        why = " ".join((reason or "").split())[:500] or None
        with self._identity() as ids:
            ids.conversations.close(conversation_id, by=by, reason=why, at=self._now())
            ids.commit()
        self._audit("conversation_dismissed", found, by, has_reason=bool(why))
        self._settle_legacy(found, by, approved=False)
        return self._thread(self._get(conversation_id), staff=True)

    # ------------------------------------------------------------------ staff: actions

    def grant_credits(self, conversation_id: str, amount: int, *, by: str) -> Thread:
        found = self._need_workspace(conversation_id)
        workspace_id = found.workspace_id or ""
        self._admin.grant(workspace_id, amount, by=by, note="From a conversation")
        say = f"We added {amount:,} AI credits to your workspace."
        self._act(found, say, by, "credits_granted")
        return self._thread(self._get(conversation_id), staff=True)

    def extend(self, conversation_id: str, until: datetime, *, by: str) -> Thread:
        found = self._need_workspace(conversation_id)
        workspace_id = found.workspace_id or ""
        self._admin.extend_access(workspace_id, by=by, until=until, note="From a conversation")
        say = f"We extended your access until {templates.long_date(until)}."
        self._act(found, say, by, "access_extended")
        return self._thread(self._get(conversation_id), staff=True)

    def approve_workspace(
        self,
        conversation_id: str,
        *,
        by: str,
        name: str | None = None,
        website: str | None = None,
        kind: WorkspaceKind | None = None,
    ) -> Thread:
        found = self._get(conversation_id)
        if found.kind is not ConversationKind.NEW_WORKSPACE or not found.user_id:
            raise AdminError(409, "not_a_workspace_request", "This is not a workspace request.")
        data = found.data
        chosen = (name or str(data.get("name") or "")).strip()
        try:
            wanted_kind = kind or WorkspaceKind(str(data.get("kind") or "seller"))
        except ValueError:
            wanted_kind = WorkspaceKind.SELLER
        try:
            self._identities.approve_workspace_request(
                found.user_id, chosen, by=by,
                website=(website if website is not None else str(data.get("website") or "")),
                kind=wanted_kind,
            )  # fmt: skip
        except NotFound:
            raise AdminError(404, "not_found", "That person no longer has an account.") from None
        except IdentityError as error:
            raise AdminError(error.status, error.code, error.detail) from None
        self._act(found, "Your new workspace is ready.", by, "workspace_approved")
        with self._identity() as ids:
            ids.conversations.close(conversation_id, by=by, at=self._now())
            ids.commit()
        return self._thread(self._get(conversation_id), staff=True)

    def _act(self, found: Conversation, say: str, by: str, action: str) -> None:
        """Post the short message for a staff action, answer the person, and audit it."""
        self._post_staff(found.id, say, by=by)
        self._audit("conversation_action", found, by, what=action)
        self._tell_person(self._get(found.id))

    # ------------------------------------------------------------------ the old routes

    def settle_credits(self, workspace_id: str, *, by: str) -> int:
        """Staff granted credits by the old route: the workspace's open credit requests are
        answered (marked done, with no message)."""
        return self._settle(ConversationKind.CREDITS, by, workspace_id=workspace_id)

    def settle_workspace_request(self, user_id: str, *, by: str) -> int:
        """Staff approved or dismissed a workspace request by the old route."""
        return self._settle(ConversationKind.NEW_WORKSPACE, by, user_id=user_id)

    def _settle(
        self,
        kind: ConversationKind,
        by: str,
        *,
        user_id: str | None = None,
        workspace_id: str | None = None,
    ) -> int:
        try:
            with self._identity() as ids:
                open_ones = ids.conversations.open_for(
                    kind, user_id=user_id, workspace_id=workspace_id
                )
                for c in open_ones:
                    ids.conversations.close(c.id, by=by, at=self._now())
                ids.commit()
            return len(open_ones)
        except Exception:
            log.warning("conversation_settle_failed", kind=kind.value, exc_info=True)
            return 0

    def _settle_legacy(self, found: Conversation, by: str, *, approved: bool) -> None:
        """A dismissed workspace request is also answered in the audit log the old list reads."""
        if found.kind is ConversationKind.NEW_WORKSPACE and found.user_id and not approved:
            self._admin.dismiss_workspace_request(found.user_id, by=by)

    # ------------------------------------------------------------------ helpers

    def _get(self, conversation_id: str) -> Conversation:
        with self._identity() as ids:
            found = ids.conversations.get(conversation_id)
        if found is None:
            raise NotFound(f"conversation {conversation_id}")
        return found

    def _need_workspace(self, conversation_id: str) -> Conversation:
        found = self._get(conversation_id)
        if not found.workspace_id:
            raise AdminError(409, "no_workspace", "This conversation is not about a workspace.")
        return found

    @staticmethod
    def _clean(body: str) -> str:
        text = body.strip()
        if not text:
            raise AdminError(422, "text_required", "Write a message first.")
        if len(text) > words.MAX_BODY:
            raise AdminError(422, "text_too_long", "That message is too long.")
        return text

    def _post_staff(self, conversation_id: str, text: str, *, by: str) -> Conversation:
        found = self._get(conversation_id)
        with self._identity() as ids:
            ids.conversations.add_message(
                conversation_id, text, from_staff=True, author_user_id=by,
                status=ConversationStatus.ANSWERED, at=self._now(),
            )  # fmt: skip
            ids.commit()
        log.info("conversation_replied", conversation_id=conversation_id, from_staff=True)
        self._activity.record(
            act.CONVERSATION_REPLIED, ActivityCategory.ADMIN, user_id=by,
            workspace_id=found.workspace_id, properties={"from_staff": True},
        )  # fmt: skip
        return found

    def _audit(self, action: str, found: Conversation, by: str, **data: Any) -> None:
        with self._identity() as ids:
            ids.audit.record(
                action, actor_user_id=by, workspace_id=found.workspace_id,
                target_type="conversation", target_id=found.id,
                data={"kind": found.kind.value, **data},
            )  # fmt: skip
            ids.commit()

    def _thread(self, found: Conversation, *, staff: bool) -> Thread:
        with self._identity() as ids:
            messages = ids.conversations.messages(found.id)
            shot = found.id in ids.conversations.with_attachments([found.id])
            person = None
            if staff and found.user_id:
                try:
                    person = ids.users.get(found.user_id).email
                except NotFound:
                    person = None
        names = self._workspace_names({found.workspace_id} if found.workspace_id else set())
        slug = None
        if found.workspace_id:
            with self._platform() as p:
                workspace = p.workspaces.get(found.workspace_id)
            slug = workspace.slug if workspace else None
        return Thread(
            found, words.title(found.kind, found.data), names.get(found.workspace_id or ""),
            slug, person, messages, shot,
        )  # fmt: skip

    def _workspace_names(self, ids_: set[str | None]) -> dict[str, str]:
        wanted = sorted(i for i in ids_ if i)
        if not wanted:
            return {}
        out: dict[str, str] = {}
        with self._platform() as p:
            for workspace_id in wanted:
                workspace = p.workspaces.get(workspace_id)
                if workspace is not None:
                    out[workspace_id] = workspace.name
        return out

    # ------------------------------------------------------------------ notices

    def _staff_alert(self, found: Conversation, *, reply: bool) -> None:
        """One bell notice for every staff member. It names no person and quotes no message."""
        title = words.staff_alert_title(found.kind, found.data, reply=reply)
        key = f"conversation:{found.id}:{'reply:' + self._now().isoformat() if reply else 'new'}"
        self._alerts.alert(
            key, title, "Open the notice board to read it and answer.",
            link=f"{STAFF_LINK}?thread={found.id}",
        )  # fmt: skip

    def _tell_person(self, found: Conversation) -> None:
        """A staff reply or action: a bell notice and an email to the person. Best-effort; the
        message text is in neither."""
        if not found.user_id:
            return
        title = words.title(found.kind, found.data)
        slug = name = None
        if found.workspace_id:
            with self._platform() as p:
                workspace = p.workspaces.get(found.workspace_id)
            if workspace:
                slug, name = workspace.slug, workspace.name
        link = f"settings?tab=messages&thread={found.id}"
        try:
            with self._identity() as ids:
                user = ids.users.get(found.user_id)
                ids.notifications.add(
                    user.id, NotificationKind.STAFF_REPLY, workspace_id=found.workspace_id,
                    data={
                        "conversation_id": found.id, "title": title,
                        "text": "The Outbound team replied.", "link": link,
                        **({"slug": slug, "workspace_name": name} if slug else {}),
                    },
                )  # fmt: skip
                ids.commit()
        except NotFound:
            return
        except Exception:
            log.warning("conversation_bell_failed", conversation_id=found.id, exc_info=True)
            return
        path = f"/w/{slug}/settings?tab=messages&thread={found.id}" if slug else "/"
        try:
            self._email.send(
                self._layout.customer(
                    user.email, templates.staff_reply(self._layout, path), name=user.name
                )
            )
        except Exception:  # noqa: BLE001
            log.warning("conversation_email_failed", conversation_id=found.id)


class ConversationHousekeeping:
    """The worker's periodic cleanup: screenshots are kept 180 days, then deleted."""

    def __init__(
        self, identity: IdentityUnitOfWorkFactory, *, now: Callable[[], datetime] = utcnow
    ) -> None:
        self._identity = identity
        self._now = now

    def prune(self) -> int:
        cutoff = self._now() - timedelta(days=words.SCREENSHOT_KEEP_DAYS)
        with self._identity() as ids:
            removed = ids.conversations.prune_attachments(cutoff)
            ids.commit()
        if removed:
            log.info("conversation_screenshots_pruned", removed=removed)
        return removed


__all__ = [
    "AlreadyWaiting",
    "BoardItem",
    "ConversationHousekeeping",
    "ConversationService",
    "Thread",
]
