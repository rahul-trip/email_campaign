"""Emails the platform sends about AI credits and access (Phase 6d.8).

One periodic pass (``run``, from the worker's tick) finds what deserves a notice and sends each
once. "Once" is the audit log: every notice sent leaves a ``notice_sent`` row whose key names it,
so a restart or a second worker never repeats one. Workspace admins hear about their own
allowance; platform staff hear about credit requests."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from outbound.db.identity import IdentityUnitOfWorkFactory
from outbound.db.types import utcnow
from outbound.domain.enums import (
    ApiTokenKind,
    MembershipRole,
    NotificationKind,
    UserStatus,
    WorkspaceStatus,
)
from outbound.domain.words import say
from outbound.logging import get_logger
from outbound.providers.errors import ProviderError
from outbound.providers.ports import TransactionalEmail
from outbound.services import email_templates as templates
from outbound.services.admin import AdminService
from outbound.services.email_layout import Action, EmailContent, EmailLayout
from outbound.services.staff_alerts import StaffAlerts

log = get_logger(__name__)

SOON = timedelta(days=7)
LOOKBACK = timedelta(days=3)  # grants and requests older than this are not announced late
WARN_AT = 0.8
FAILING_AT = 3  # refused calls in a day before staff are told


class NoticeService:
    name = "notices"

    def __init__(
        self,
        admin: AdminService,
        identity: IdentityUnitOfWorkFactory,
        email: TransactionalEmail,
        app_base_url: str,
        *,
        now: Callable[[], datetime] = utcnow,
        layout: EmailLayout | None = None,
        mcp_enabled: bool = False,
    ) -> None:
        self._layout = layout or EmailLayout(base_url=app_base_url)
        self._admin = admin
        self._alerts = StaffAlerts(identity, now=now)
        self._identity = identity
        self._email = email
        self._base = app_base_url.rstrip("/")
        self._now = now
        self._chat_apps = mcp_enabled and self._base.startswith("https://")

    def run(self) -> dict[str, int]:
        sent = {"workspace": 0, "staff": 0}
        now = self._now()
        for row in self._admin.customers():
            ws, quota = row.workspace, row.quota
            period = f"{quota.period_start:%Y-%m}"
            allowance, used = quota.credits.allowance, quota.credits.used_milli / 1000
            if allowance:
                level = 100 if used >= allowance else 80 if used >= allowance * WARN_AT else 0
                key = f"credits:{level}:{period}"
                if level and self._once(ws.id, key):
                    text = (
                        f"You have used all {allowance:,} of your AI credits this month."
                        if level == 100
                        else f"You have used {used:,.0f} of your {allowance:,} AI credits "
                        "this month."
                    )
                    sent["workspace"] += self._to_admins(
                        ws.id,
                        templates.credits_notice(
                            self._layout,
                            workspace=ws.name,
                            allowance=allowance,
                            used=used,
                            resets_on=quota.period_end,
                        ),
                    )
                    self._bell(ws.id, ws.slug, ws.name, text, key)
            if quota.access_until:
                day = f"{quota.access_until:%Y-%m-%d}"
                if quota.access_until <= now:
                    kind, text = (
                        "access_ended",
                        "Your access has ended. Your data is kept and can be read.",
                    )
                elif quota.access_until <= now + SOON:
                    kind, text = "access_ending", f"Your access ends on {day}."
                else:
                    kind = ""
                if kind and self._once(ws.id, f"{kind}:{day}"):
                    sent["workspace"] += self._to_admins(
                        ws.id,
                        templates.access_notice(
                            self._layout,
                            workspace=ws.name,
                            until=quota.access_until,
                            ended=kind == "access_ended",
                        ),
                    )
                    self._bell(ws.id, ws.slug, ws.name, text, f"{kind}:{day}")
            sent["workspace"] += self._grants(ws.id, ws.name, now)
            if ws.status is WorkspaceStatus.ACTIVE and self._announce_chat_apps(ws, now):
                sent["workspace"] += 1
            if (
                ws.status is WorkspaceStatus.SUSPENDED
                and row.members == 0
                and ws.deletion_due_at is None
            ):
                sent["staff"] += self._nobody_left(ws.id, now)
        sent["staff"] += self._requests(now) + self._failing_keys(now)
        if any(sent.values()):
            log.info("notices_sent", **sent)
        return sent

    # ------------------------------------------------------------------ the kinds

    def _announce_chat_apps(self, ws: Any, now: datetime) -> bool:
        """Once per workspace, in the bell only: chat apps exist, for a workspace whose admins
        have connected none and made no token."""
        if not self._chat_apps:
            return False
        with self._identity() as ids:
            admins = [
                u.id
                for m, u in ids.memberships.members(ws.id)
                if m.role is MembershipRole.ADMIN and u.status is UserStatus.ACTIVE
            ]
            if not admins or any(
                ids.api_tokens.live(uid, kind, now) for uid in admins for kind in ApiTokenKind
            ):
                return False
        key = "chat_apps:announce"
        if not self._once(ws.id, key):
            return False
        text = say(
            ws.kind,
            "New: ask about your accounts from Claude, ChatGPT or Gemini.",
            "New: ask about your job search from Claude, ChatGPT or Gemini.",
        )
        self._bell(ws.id, ws.slug, ws.name, text, key, link="settings?tab=chat")
        return True

    def _grants(self, workspace_id: str, name: str, now: datetime) -> int:
        with self._identity() as ids:
            grants = ids.audit.recent(
                workspace_id=workspace_id, action="credits_granted", since=now - LOOKBACK
            )
        count = 0
        for grant in grants:
            if self._once(workspace_id, f"grant:{grant['id']}"):
                data = grant["data"]
                count += self._to_admins(
                    workspace_id, templates.credits_added(self._layout, name, data.get("amount"))
                )
        return count

    def _requests(self, now: datetime) -> int:
        with self._identity() as ids:
            asks = ids.audit.recent(action="credits_requested", since=now - LOOKBACK, limit=100)
        count = 0
        for ask in asks:
            if self._once(ask["workspace_id"], f"request:{ask['id']}"):
                count += self.to_staff(
                    "A customer asked for more credits",
                    f"{ask['note'] or 'No note.'}",
                    key=f"request:{ask['id']}",
                )
        return count

    def _nobody_left(self, workspace_id: str, now: datetime) -> int:
        """A suspended workspace nobody belongs to any more: staff hear once a week until it is
        deleted, restored or has a member. The text never names the workspace or the person: a
        job seeker's workspace is named after them, and they asked to be deleted."""
        year, week, _ = now.isocalendar()
        key = f"nobody:{workspace_id}:{year}-W{week:02d}"
        if not self._once(workspace_id, key):
            return 0
        link = f"/admin/customers/{workspace_id}"
        return self.to_staff(
            "A customer has nobody left in it",
            "A suspended customer has no members, and its data is still kept. Open it to delete "
            "it, or to restore it and invite someone.",
            key=key,
            link=link,
        )

    def _failing_keys(self, now: datetime) -> int:
        """A vendor that keeps refusing our key, or says our account is out of credit: staff
        hear once a day until it is fixed."""
        count = 0
        day = f"{now:%Y-%m-%d}"
        since = now - timedelta(days=1)
        for vendor, refused in self._admin.key_refusals(since).items():
            if refused >= FAILING_AT and self._once(None, f"keyfail:{vendor}:{day}"):
                if vendor == "github":  # a token from the environment, not a managed key
                    title = "GitHub is refusing our token"
                    what = (
                        f"{refused} GitHub lookups in the last day were rejected (401). Set a "
                        "valid GITHUB_TOKEN in the environment and restart. Job seekers cannot "
                        "read a GitHub profile meanwhile."
                    )
                else:
                    title = f"The {vendor} key is being refused"
                    what = (
                        f"{refused} calls in the last day were rejected for a bad key. Replace "
                        "it in the admin console, under Vendors and keys."
                    )
                count += self.to_staff(
                    title,
                    what,
                    key=f"keyfail:{vendor}:{day}",
                    link="/admin/vendors",
                )
        for vendor, refused in self._admin.key_refusals(since, "BudgetExceeded").items():
            if self._once(None, f"nocredit:{vendor}:{day}"):
                count += self.to_staff(
                    f"{vendor} is out of credit",
                    f"{refused} calls in the last day were refused because the {vendor} account "
                    "ran out of credit or reached its plan limit. Top it up, or add another key "
                    "under Vendors and keys.",
                    key=f"nocredit:{vendor}:{day}",
                    link="/admin/vendors",
                )
        return count

    # ------------------------------------------------------------------ helpers

    def _once(self, workspace_id: str | None, key: str) -> bool:
        """Claim the notice ``key``; false when it was already sent."""
        with self._identity() as ids:
            done = [
                e
                for e in ids.audit.recent(
                    workspace_id=workspace_id, action="notice_sent", limit=500
                )
                if e["data"].get("key") == key
            ]
            if done:
                return False
            ids.audit.record(
                "notice_sent", actor_user_id=None, workspace_id=workspace_id, data={"key": key}
            )
            ids.commit()
        return True

    def _bell(
        self, workspace_id: str, slug: str, name: str, text: str, key: str, link: str | None = None
    ) -> None:
        """The same notice in the app's bell, once, for each admin of the workspace. ``link`` is
        a path inside the workspace (``settings?tab=chat``) for the app to open."""
        extra = {"link": link} if link else {}
        with self._identity() as ids:
            for member, user in ids.memberships.members(workspace_id):
                if member.role is MembershipRole.ADMIN and user.status is UserStatus.ACTIVE:
                    ids.notifications.upsert_unread(
                        user.id,
                        NotificationKind.ACCOUNT,
                        workspace_id=workspace_id,
                        data={
                            "slug": slug,
                            "workspace_name": name,
                            "text": text,
                            "key": key,
                            **extra,
                        },
                        once=("key", key),
                    )
            ids.commit()

    def _to_admins(self, workspace_id: str, content: EmailContent) -> int:
        with self._identity() as ids:
            people = [
                (user.email, user.name)
                for m, user in ids.memberships.members(workspace_id)
                if m.role is MembershipRole.ADMIN and user.status is UserStatus.ACTIVE
            ]
        sent = 0
        for address, name in people:
            try:
                self._email.send(self._layout.customer(address, content, name=name))
                sent += 1
            except ProviderError:
                log.warning("notice_failed", subject=content.subject)
        return sent

    def to_staff(self, subject: str, text: str, *, key: str, link: str = "/admin") -> int:
        """Email every active staff member, and put it in the admin console's bell."""
        self._alerts.alert(key, subject, text, link=link)
        with self._identity() as ids:
            people = [
                u.email
                for u in ids.users.all()
                if u.platform_role and u.status is UserStatus.ACTIVE
            ]
        facts = (text, f"Time: {self._now():%Y-%m-%d %H:%M} UTC.")
        action = Action("Open the admin console", self._layout.url(link))
        sent = 0
        for address in people:
            try:
                self._email.send(self._layout.staff(address, subject, facts, action=action))
                sent += 1
            except ProviderError:
                log.warning("notice_failed", subject=subject)
        return sent
