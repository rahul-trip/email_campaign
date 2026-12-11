"""People: signing in, sessions, invitations, password resets and teams (Phase 6b).

Accounts exist only by invitation (the alpha is invite-only). A platform admin creates a
customer's workspace and invites its first admin; workspace admins invite their own people.
Every link (invite or reset) is a random single-use token, stored only as a hash. A session is
a row the server can revoke; the browser holds only a random token in an HTTP-only cookie.
"""

from __future__ import annotations

import contextlib
import secrets
import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from outbound.db.errors import NotFound
from outbound.db.identity import IdentityUnitOfWork, IdentityUnitOfWorkFactory, normalise_email
from outbound.db.platform import PlatformUnitOfWorkFactory
from outbound.db.types import utcnow
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain import activity as act
from outbound.domain.entities import (
    ApiToken,
    AuthToken,
    InviteRequest,
    JoinRequest,
    Membership,
    Notification,
    User,
    Workspace,
)
from outbound.domain.enums import (
    ActivityCategory,
    ApiTokenKind,
    AuthTokenPurpose,
    InviteRequestStatus,
    JoinRequestStatus,
    MembershipRole,
    NotificationKind,
    PlatformRole,
    UserStatus,
    WorkspaceKind,
    WorkspaceStatus,
)
from outbound.domain.hashing import hash_value
from outbound.domain.join_codes import normalise_join_code
from outbound.domain.passwords import (
    hash_password,
    hash_token,
    new_token,
    password_problem,
    verify_password,
)
from outbound.logging import get_logger
from outbound.providers.ports import TransactionalEmail
from outbound.services import email_templates as templates
from outbound.services.activity import ActivityRecorder
from outbound.services.email_layout import EmailContent, EmailLayout
from outbound.services.workspaces import create_workspace

log = get_logger(__name__)

INVITE_TTL = timedelta(days=7)
RESET_TTL = timedelta(minutes=30)
REMOVAL_TTL = timedelta(days=1)
SIGN_IN_TTL = timedelta(minutes=15)
USER_IDLE, USER_ABSOLUTE = timedelta(hours=24), timedelta(days=14)
STAFF_IDLE, STAFF_ABSOLUTE = timedelta(hours=8), timedelta(days=3)
SEEN_EVERY = timedelta(minutes=5)  # how often last_seen_at is written
JOIN_CODE_TRIES = 10  # wrong join codes one person may try in JOIN_CODE_WINDOW
JOIN_CODE_WINDOW = timedelta(hours=1)
MAX_WORKSPACE_ID = 64  # ids are 36 characters; a longer header names nothing
# Marks an MCP token, so secret scanners and people can tell one. A prefix, not a secret.
TOKEN_PREFIX = "outbound_"  # noqa: S105
MAX_TOKENS = 20  # live personal tokens one person may hold
MAX_TOKEN_DAYS = 365


class IdentityError(Exception):
    """Refused, with a reason a person can act on. ``status`` and ``code`` are for the API."""

    def __init__(self, status: int, code: str, detail: str) -> None:
        super().__init__(detail)
        self.status, self.code, self.detail = status, code, detail


@dataclass(frozen=True)
class WorkspaceCheck:
    """The status of the workspace a request named, read while signing the person in."""

    workspace_id: str
    status: WorkspaceStatus | None  # None: no such workspace
    last_used_at: datetime | None = None  # when a person last used it, read with the status


@dataclass(frozen=True)
class CurrentUser:
    user: User
    session_id: str
    memberships: tuple[Membership, ...] = ()
    workspace: WorkspaceCheck | None = None

    def role_in(self, workspace_id: str) -> MembershipRole | None:
        return next((m.role for m in self.memberships if m.workspace_id == workspace_id), None)


@dataclass(frozen=True)
class SignedIn:
    token: str  # goes in the cookie; never stored
    current: CurrentUser
    max_age: int  # seconds


@dataclass(frozen=True)
class DeletedAccount:
    mailboxes: int  # disconnected
    workspaces_suspended: tuple[str, ...]  # ids of workspaces they were the only member of


@dataclass(frozen=True)
class AccountHoldings:
    """What one account holds, for the staff's delete-a-person tool (``scripts/delete_user``).
    Each membership comes with how many members and admins its workspace has."""

    user: User
    memberships: list[tuple[Membership, int, int]]  # (membership, members, admins)
    sessions: int  # signed-in browsers
    personal_tokens: int  # live MCP tokens made in Settings
    chat_apps: int  # chat apps connected by OAuth
    invitations: int  # open invitations to this address
    join_requests: int  # pending


@dataclass(frozen=True)
class InvitationView:
    email: str
    workspace_name: str | None  # None: an invitation to the platform; they pick a workspace after
    role: MembershipRole | None
    has_account: bool
    workspace_kind: WorkspaceKind | None = None  # None: an invitation to the platform
    first_person: bool = False  # the workspace has no member yet: this person opens it


@dataclass(frozen=True)
class TeamView:
    members: list[tuple[Membership, User]]
    invitations: list[AuthToken]
    requests: list[tuple[JoinRequest, User]]
    join_code: str | None


@dataclass(frozen=True)
class MyJoinRequest:
    request: JoinRequest
    workspace_name: str


@dataclass
class AccountThrottle:
    """At most ``attempts`` failed sign-ins per account in ``window`` seconds, whatever the IP."""

    attempts: int = 10
    window: float = 900.0
    _failures: dict[str, deque[float]] = field(default_factory=lambda: defaultdict(deque))
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def blocked(self, key: str) -> bool:
        with self._lock:
            now, failures = time.monotonic(), self._failures[key]
            while failures and now - failures[0] > self.window:
                failures.popleft()
            return len(failures) >= self.attempts

    def failed(self, key: str) -> None:
        with self._lock:
            self._failures[key].append(time.monotonic())

    def succeeded(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)


@dataclass
class LinkRequestLimit:
    """How often an emailed link may be asked for: at most ``per_address`` for one address and
    ``per_client`` from one client in ``window`` seconds. Counted the same whether or not the
    address has an account. Kept in memory, like the sign-in throttles."""

    per_address: int = 3
    per_client: int = 10
    window: float = 900.0
    _asked: dict[str, deque[float]] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def allow(self, address: str, client: str | None, now: float | None = None) -> bool:
        """Whether to send, counting it if so. A refused request is not counted, so asking
        again and again does not push the wait out."""
        moment = time.monotonic() if now is None else now
        limits = [(f"address:{address}", self.per_address)]
        if client:
            limits.append((f"client:{client}", self.per_client))
        with self._lock:
            if len(self._asked) > 10_000:  # forget what is old, so it cannot grow for ever
                self._asked = {
                    k: v for k, v in self._asked.items() if v and moment - v[-1] <= self.window
                }
            for key, most in limits:
                asked = self._asked.setdefault(key, deque())
                while asked and moment - asked[0] > self.window:
                    asked.popleft()
                if len(asked) >= most:
                    return False
            for key, _ in limits:
                self._asked[key].append(moment)
        return True


class IdentityService:
    def __init__(
        self,
        identity: IdentityUnitOfWorkFactory,
        platform: PlatformUnitOfWorkFactory,
        uow: UnitOfWorkFactory,
        email: TransactionalEmail,
        *,
        base_url: str,
        terms_version: str,
        throttle: AccountThrottle | None = None,
        disconnect_mailbox: Callable[[str, str], None] | None = None,
        layout: EmailLayout | None = None,
    ) -> None:
        self._layout = layout or EmailLayout(base_url=base_url)
        self._disconnect_mailbox = disconnect_mailbox  # (workspace id, mailbox id)
        self._identity = identity
        self._platform = platform
        self._uow = uow
        self._email = email
        self._base_url = base_url.rstrip("/")
        self._terms_version = terms_version
        self._throttle = throttle or AccountThrottle()
        self._reset_limit = LinkRequestLimit()
        self._sign_in_limit = LinkRequestLimit()
        # Checking a reset link: a page load or two per token, many more per client.
        self._reset_check_limit = LinkRequestLimit(per_address=20, per_client=60)
        self._staff_reset_limit = LinkRequestLimit()  # per address only: staff are signed in
        # Asking for an invitation: a few a day from one client, never stored (kept in memory).
        self._invite_request_limit = LinkRequestLimit(per_address=3, per_client=5, window=3600.0)
        self.activity = ActivityRecorder(identity)

    # ------------------------------------------------------------------ sessions

    def login(
        self,
        email: str,
        password: str,
        *,
        ip: str | None = None,
        user_agent: str | None = None,
        attribution: Mapping[str, Any] | None = None,
    ) -> SignedIn:
        key = normalise_email(email)
        if self._throttle.blocked(key):
            raise IdentityError(429, "too_many_attempts", "Too many failed sign-ins. Wait a while.")
        with self._identity() as ids:
            user = ids.users.by_email(key)
            stored = ids.users.password_hash(user.id) if user else None
        # The same answer, and about the same time, whether or not the account exists.
        if user is None or stored is None or not verify_password(stored, password):
            if user is None:
                verify_password(_DUMMY_HASH, password)
            self._throttle.failed(key)
            log.warning("login_failed", user_id=user.id if user else None)
            self.activity.record(
                act.USER_SIGN_IN_FAILED, ActivityCategory.AUTH,
                user_id=user.id if user else None, properties={"reason": "bad_password"},
            )  # fmt: skip
            raise IdentityError(401, "bad_credentials", "That email and password do not match.")
        if user.status is not UserStatus.ACTIVE:
            raise IdentityError(403, "account_disabled", "This account is disabled.")
        self._throttle.succeeded(key)
        signed = self._open_session(user, ip=ip, user_agent=user_agent)
        log.info("login_succeeded", user_id=user.id)
        self.activity.record(
            act.USER_SIGNED_IN, ActivityCategory.AUTH, user_id=user.id,
            properties={"method": "password"}, attribution=attribution,
        )  # fmt: skip
        return signed

    def authenticate(
        self,
        token: str | None,
        *,
        workspace_id: str | None = None,
        default_to_only: bool = False,
    ) -> CurrentUser | None:
        """The signed-in person behind a cookie, or None if it is missing, revoked or expired.

        With ``workspace_id`` (what the request's ``X-Workspace-Id`` named), the status of that
        workspace is read in the same transaction, for a member of it or a platform superadmin.
        With none named, ``default_to_only`` uses the person's one workspace, as a request without
        the header does. Anyone else gets no check, and the caller refuses them before it would
        matter. This saves the request a transaction of its own for that one question, which at a
        distance from the database is most of a tenth of a second.
        """
        if not token:
            return None
        now = utcnow()
        with self._identity() as ids:
            found = ids.sessions.with_user(hash_token(token))
            if found is None:
                return None
            session, user = found
            if session.revoked_at is not None or session.expires_at <= now:
                return None
            idle = STAFF_IDLE if user.platform_role else USER_IDLE
            if user.status is not UserStatus.ACTIVE or now - session.last_seen_at > idle:
                return None
            if now - session.last_seen_at > SEEN_EVERY:
                ids.sessions.seen(session.id, now)
                ids.commit()
            memberships = tuple(ids.memberships.for_user(user.id))
            target = workspace_id
            if not target and default_to_only and len(memberships) == 1:
                target = memberships[0].workspace_id
            check = None
            may_look = user.platform_role is PlatformRole.SUPERADMIN or any(
                m.workspace_id == target for m in memberships
            )
            if target and len(target) <= MAX_WORKSPACE_ID and may_look:
                status, used = ids.workspace_status_and_use(target)
                check = WorkspaceCheck(target, status, used)
        return CurrentUser(user, session.id, memberships, check)

    def logout(self, token: str | None) -> None:
        if not token:
            return
        with self._identity() as ids:
            session = ids.sessions.by_hash(hash_token(token))
            if session is not None:
                ids.sessions.revoke(session.id)
                ids.commit()
        if session is not None:
            self.activity.record(
                act.USER_SIGNED_OUT, ActivityCategory.AUTH, user_id=session.user_id
            )

    def set_marketing_preference(self, user_id: str, opt_in: bool) -> User:
        """A person opts in to, or out of, marketing email."""
        with self._identity() as ids:
            user = ids.users.set_marketing_opt_in(user_id, opt_in)
            ids.commit()
        self.activity.record(
            act.MARKETING_PREFERENCE_CHANGED, ActivityCategory.ACCOUNT, user_id=user_id,
            properties={"opt_in": opt_in},
        )  # fmt: skip
        return user

    def logout_everywhere(self, current: CurrentUser) -> int:
        """Sign out every other browser; this one stays signed in."""
        with self._identity() as ids:
            count = ids.sessions.revoke_for_user(current.user.id, keep=current.session_id)
            ids.audit.record("sessions_revoked", actor_user_id=current.user.id, data={"n": count})
            ids.commit()
        return count

    # ------------------------------------------------------------------ MCP tokens

    def create_api_token(
        self, current: CurrentUser, name: str, *, expires_in_days: int | None = None,
        read_only: bool = False,
    ) -> tuple[str, ApiToken]:  # fmt: skip
        """A personal token for a chat app (Claude Code, Cursor), shown to the person once.
        A read-only token may read everything its person may, and do nothing."""
        label = name.strip()
        if not label or len(label) > 100:
            raise IdentityError(422, "bad_name", "Give the token a name of up to 100 characters.")
        if expires_in_days is not None and not 1 <= expires_in_days <= MAX_TOKEN_DAYS:
            raise IdentityError(
                422,
                "bad_expiry",
                f"A token may last from 1 to {MAX_TOKEN_DAYS} days, or never end.",
            )
        now = utcnow()
        expires_at = now + timedelta(days=expires_in_days) if expires_in_days else None
        token = TOKEN_PREFIX + secrets.token_urlsafe(32)
        with self._identity() as ids:
            if len(ids.api_tokens.live(current.user.id, ApiTokenKind.PERSONAL, now)) >= MAX_TOKENS:
                raise IdentityError(
                    409, "too_many_tokens", f"You have {MAX_TOKENS} tokens. Revoke one first."
                )
            made = ids.api_tokens.create(
                current.user.id, ApiTokenKind.PERSONAL, hash_token(token),
                name=label, last4=token[-4:], expires_at=expires_at, read_only=read_only,
            )  # fmt: skip
            ids.audit.record(
                "api_token_created", actor_user_id=current.user.id, target_type="api_token",
                target_id=made.id, data={"read_only": read_only},
            )  # fmt: skip
            ids.commit()
        log.info("api_token_created", token_id=made.id)
        self.activity.record(
            act.MCP_TOKEN_CREATED, ActivityCategory.INTEGRATIONS, user_id=current.user.id,
            properties={"read_only": read_only},
        )  # fmt: skip
        return token, made

    def api_tokens(self, current: CurrentUser) -> list[ApiToken]:
        with self._identity() as ids:
            return ids.api_tokens.live(current.user.id, ApiTokenKind.PERSONAL, utcnow())

    def revoke_api_token(self, current: CurrentUser, token_id: str) -> None:
        with self._identity() as ids:
            ids.api_tokens.revoke(current.user.id, token_id)
            ids.audit.record(
                "api_token_revoked", actor_user_id=current.user.id, target_type="api_token",
                target_id=token_id,
            )  # fmt: skip
            ids.commit()
        self.activity.record(
            act.MCP_TOKEN_REVOKED, ActivityCategory.INTEGRATIONS, user_id=current.user.id
        )

    def authenticate_token(self, token: str | None) -> CurrentUser | None:
        """The person behind an MCP bearer token, with their memberships read now; None if the
        token is unknown, revoked or expired, or the account is disabled."""
        found = self.bearer(token)
        return None if found is None else found[0]

    def bearer(self, token: str | None) -> tuple[CurrentUser, ApiToken] | None:
        """As ``authenticate_token``, with the token's row (its kind and OAuth client)."""
        if not token or not token.startswith(TOKEN_PREFIX) or len(token) > 200:
            return None
        now = utcnow()
        with self._identity() as ids:
            found = ids.api_tokens.with_user(hash_token(token))
            if found is None:
                return None
            made, user = found
            if made.kind is ApiTokenKind.OAUTH_REFRESH:  # renews a token; never a bearer itself
                return None
            if made.revoked_at is not None or (made.expires_at and made.expires_at <= now):
                return None
            if user.status is not UserStatus.ACTIVE:
                return None
            if made.last_used_at is None or now - made.last_used_at > SEEN_EVERY:
                ids.api_tokens.used(made.id, now)
                ids.commit()
            memberships = tuple(ids.memberships.for_user(user.id))
        return CurrentUser(user, f"token:{made.id}", memberships), made

    def _open_session(
        self, user: User, *, ip: str | None = None, user_agent: str | None = None
    ) -> SignedIn:
        absolute = STAFF_ABSOLUTE if user.platform_role else USER_ABSOLUTE
        token, token_hash = new_token()
        with self._identity() as ids:
            session = ids.sessions.create(
                user.id, token_hash, utcnow() + absolute, ip=ip, user_agent=user_agent
            )
            ids.users.logged_in(user.id)
            memberships = tuple(ids.memberships.for_user(user.id))
            ids.commit()
        current = CurrentUser(user, session.id, memberships)
        return SignedIn(token, current, int(absolute.total_seconds()))

    # ------------------------------------------------------------------ passwords

    def change_password(self, current: CurrentUser, old: str, new: str) -> None:
        self._check_password(new, current.user.email)
        with self._identity() as ids:
            if not verify_password(ids.users.password_hash(current.user.id), old):
                raise IdentityError(400, "bad_credentials", "Your current password is not right.")
            if new == old:
                raise IdentityError(
                    422, "weak_password", "Choose a password different from your current one."
                )
            ids.users.set_password(current.user.id, hash_password(new))
            ids.sessions.revoke_for_user(current.user.id, keep=current.session_id)
            ids.api_tokens.revoke_for_user(current.user.id)  # chat apps must connect again
            ids.tokens.revoke_open(AuthTokenPurpose.SIGN_IN, current.user.email)
            ids.audit.record("password_changed", actor_user_id=current.user.id)
            ids.commit()
        self.activity.record(act.PASSWORD_CHANGED, ActivityCategory.AUTH, user_id=current.user.id)
        self._send(
            current.user.email,
            templates.password_changed(self._layout, current.user.email, utcnow()),
            name=current.user.name,
        )

    def forgot(self, email: str, *, client: str | None = None) -> None:
        """Email a reset link if the account exists. The caller always says the same thing,
        also when the request is over the limit and nothing is sent."""
        if not self._reset_limit.allow(normalise_email(email), client):
            log.warning("reset_link_limited", client_ip=client)
            return
        with self._identity() as ids:
            user = ids.users.by_email(email)
            if user is None:
                self._reinvite(email)
                return
            if user.status is not UserStatus.ACTIVE:
                return
            token = self._issue_reset(ids, user)
        self.activity.record(act.PASSWORD_RESET_REQUESTED, ActivityCategory.AUTH, user_id=user.id)
        self._send_reset(user, token)

    def _issue_reset(self, ids: IdentityUnitOfWork, user: User) -> str:
        token, token_hash = new_token()
        ids.tokens.revoke_open(AuthTokenPurpose.RESET, user.email)
        ids.tokens.create(AuthTokenPurpose.RESET, user.email, token_hash, utcnow() + RESET_TTL)
        ids.commit()
        return token

    def _send_reset(self, user: User, token: str) -> None:
        link = f"{self._base_url}/reset-password?token={token}"
        self._send(
            user.email,
            templates.password_reset(user.email, link, RESET_TTL, utcnow() + RESET_TTL),
            name=user.name,
        )

    # ------------------------------------------------------------------ staff: help a customer in

    def access_states(self, workspace_id: str) -> list[dict[str, str | bool | None]]:
        """Each admin of a workspace in words, for staff: an account, or an invitation not
        accepted yet. Never lists addresses of anyone else."""
        out: list[dict[str, str | bool | None]] = []
        with self._identity() as ids:
            team = ids.memberships.members(workspace_id)
            for membership, user in team:
                if membership.role is not MembershipRole.ADMIN:
                    continue
                staff = user.platform_role is not None
                state = (
                    "Platform staff: signs in with a password"
                    if staff
                    else "Account active"
                    if user.status is UserStatus.ACTIVE
                    else "Account disabled"
                )
                out.append({
                    "kind": "account", "id": user.id, "email": user.email,
                    "state": state, "can_send": user.status is UserStatus.ACTIVE and not staff,
                })  # fmt: skip
            for invite in ids.tokens.pending_invites(workspace_id, utcnow()):
                if invite.role is MembershipRole.ADMIN:
                    out.append({
                        "kind": "invitation", "id": invite.id, "email": invite.email,
                        "state": "Invitation not accepted yet", "can_send": True,
                    })  # fmt: skip
        return out

    def staff_resend_invitation(self, workspace_id: str, invitation_id: str, *, by: str) -> None:
        self.resend(workspace_id, invitation_id, by=by)
        with self._identity() as ids:
            ids.audit.record(
                "invitation_resent_by_staff", actor_user_id=by, workspace_id=workspace_id,
                target_type="invitation", target_id=invitation_id,
            )  # fmt: skip
            ids.commit()

    def staff_send_reset(self, workspace_id: str, user_id: str, *, by: str) -> None:
        with self._identity() as ids:
            membership = ids.memberships.get(workspace_id, user_id)
            user = ids.users.get(user_id) if membership else None
            if user is None:
                raise NotFound(f"user {user_id}")
            if user.platform_role is not None:
                raise IdentityError(
                    409, "staff_account", "Platform staff reset their password themselves."
                )
            if user.status is not UserStatus.ACTIVE:
                raise IdentityError(409, "account_disabled", "This account is disabled.")
            if not self._staff_reset_limit.allow(normalise_email(user.email), None):
                raise IdentityError(
                    429, "too_many", "A reset link was sent a moment ago. Wait a few minutes."
                )
            token = self._issue_reset(ids, user)
            ids.audit.record(
                "password_reset_sent_by_staff", actor_user_id=by, workspace_id=workspace_id,
                target_type="user", target_id=user.id,
            )  # fmt: skip
            ids.commit()
        self._send_reset(user, token)

    # ------------------------------------------------------------------ sign-in by emailed link

    def request_sign_in_link(self, email: str, *, client: str | None = None) -> None:
        """Email a single-use sign-in link to an active account that is not platform staff's.
        Anyone else gets nothing, and the caller says the same thing every time. A newer link
        retires the earlier ones."""
        if not self._sign_in_limit.allow(normalise_email(email), client):
            log.warning("sign_in_link_limited", client_ip=client)
            return
        with self._identity() as ids:
            user = ids.users.by_email(email)
            if user is None:
                self._reinvite(email)
                return
            if not _may_use_a_link(user):
                return
            token, token_hash = new_token()
            expires = utcnow() + SIGN_IN_TTL
            ids.tokens.revoke_open(AuthTokenPurpose.SIGN_IN, user.email)
            ids.tokens.create(AuthTokenPurpose.SIGN_IN, user.email, token_hash, expires)
            ids.commit()
        link = f"{self._base_url}/sign-in-link?token={token}"
        # A failure is logged by ``_send``; passing it on would say the account exists.
        with contextlib.suppress(IdentityError):
            self._send(
                user.email,
                templates.sign_in_link(user.email, link, SIGN_IN_TTL, expires),
                name=user.name,
            )

    def sign_in_with_link(
        self,
        token: str,
        *,
        ip: str | None = None,
        user_agent: str | None = None,
        attribution: Mapping[str, Any] | None = None,
    ) -> SignedIn:
        """Sign in with an emailed link, once. The account is checked again now: it may have
        been disabled, or made platform staff's, since the link was sent."""
        gone = IdentityError(400, "link_invalid", "This link has expired or was already used.")
        with self._identity() as ids:
            found = self._usable(ids, token, AuthTokenPurpose.SIGN_IN)
            user = ids.users.by_email(found.email)
            if user is None or not _may_use_a_link(user) or not ids.tokens.claim(found.id):
                raise gone
            ids.audit.record("signed_in_by_link", actor_user_id=user.id)
            ids.commit()
        signed = self._open_session(user, ip=ip, user_agent=user_agent)
        log.info("login_succeeded", user_id=user.id, method="email_link")
        self.activity.record(
            act.USER_SIGNED_IN, ActivityCategory.AUTH, user_id=user.id,
            properties={"method": "email_link"}, attribution=attribution,
        )  # fmt: skip
        return signed

    def request_data_removal(self, email: str) -> None:
        """A person asks to be removed from the lead directory. A link is sent to the address
        itself, so only its owner can confirm. The caller always says the same thing."""
        address = normalise_email(email)
        if "@" not in address:
            return
        with self._identity() as ids:
            token, token_hash = new_token()
            ids.tokens.revoke_open(AuthTokenPurpose.REMOVE_DATA, address)
            ids.tokens.create(
                AuthTokenPurpose.REMOVE_DATA, address, token_hash, utcnow() + REMOVAL_TTL
            )
            ids.commit()
        link = f"{self._base_url}/remove-my-data?token={token}"
        self._send(address, templates.data_removal(link, REMOVAL_TTL))

    def confirm_data_removal(self, token: str) -> None:
        with self._identity() as ids:
            found = self._usable(ids, token, AuthTokenPurpose.REMOVE_DATA)
            ids.tokens.use(found.id)
            ids.invite_requests.delete_for_email(found.email)
            ids.commit()
        with self._platform() as directory:
            directory.directory.remove_address(found.email)
            # The address itself is not recorded; the hash identifies the request.
            directory.audit.record(
                "directory_removal_confirmed", actor_user_id=None,
                data={"hash": hash_value(found.email)},
            )  # fmt: skip
            directory.commit()

    def reset_link_usable(self, token: str, *, client: str | None = None) -> bool:
        """Whether a reset link could still be used, without using it. The answer is a bare
        yes or no for whoever holds the token: it names no account, and a made-up token costs the
        same single lookup as a real one. Over the limit it refuses (429), never says "no"."""
        if not self._reset_check_limit.allow(hash_token(token)[:16], client):
            log.warning("reset_check_limited", client_ip=client)
            raise IdentityError(429, "too_many_attempts", "Too many tries. Wait a minute.")
        with self._identity() as ids:
            try:
                found = self._usable(ids, token, AuthTokenPurpose.RESET)
            except IdentityError:
                return False
            return ids.users.by_email(found.email) is not None

    def reset(self, token: str, new: str) -> SignedIn:
        with self._identity() as ids:
            found = self._usable(ids, token, AuthTokenPurpose.RESET)
            user = ids.users.by_email(found.email)
            if user is None:
                raise IdentityError(400, "link_invalid", "This link is not valid any more.")
            self._check_password(new, user.email)
            ids.users.set_password(user.id, hash_password(new))
            ids.tokens.use(found.id)
            ids.sessions.revoke_for_user(user.id)
            ids.api_tokens.revoke_for_user(user.id)
            ids.tokens.revoke_open(AuthTokenPurpose.SIGN_IN, user.email)
            ids.audit.record("password_reset", actor_user_id=user.id)
            ids.commit()
        self.activity.record(act.PASSWORD_RESET_COMPLETED, ActivityCategory.AUTH, user_id=user.id)
        return self._open_session(user)

    def _check_password(self, password: str, email: str) -> None:
        problem = password_problem(password, email=email)
        if problem:
            raise IdentityError(422, "weak_password", problem)

    def add_user(
        self,
        email: str,
        password: str,
        *,
        name: str = "",
        platform_role: PlatformRole | None = None,
        workspace_id: str | None = None,
        role: MembershipRole = MembershipRole.ADMIN,
        check_password: bool = True,
    ) -> User:
        """Create an account (or reuse one) without an invitation: the CLI's ``users create``,
        the first tenant's migration and tests. The person is added to ``workspace_id``."""
        if check_password:
            self._check_password(password, email)
        with self._identity() as ids:
            user = ids.users.by_email(email)
            if user is None:
                user = ids.users.create(email, hash_password(password), name=name)
                ids.users.accept_terms(user.id, self._terms_version)
            if platform_role is not None:
                ids.users.set_platform_role(user.id, platform_role)
            if workspace_id and ids.memberships.get(workspace_id, user.id) is None:
                ids.memberships.add(workspace_id, user.id, role)
            ids.audit.record(
                "user_added", actor_user_id=None, workspace_id=workspace_id,
                target_type="user", target_id=user.id,
                data={"platform_role": platform_role.value if platform_role else None},
            )  # fmt: skip
            ids.commit()
            return ids.users.get(user.id)

    # ------------------------------------------------------------------ invitations

    def invite(
        self, workspace_id: str, email: str, role: MembershipRole, *, by: str | None
    ) -> AuthToken:
        address = normalise_email(email)
        if "@" not in address or len(address) > 320:
            raise IdentityError(422, "bad_email", "Enter a valid email address.")
        with self._identity() as ids:
            existing = ids.users.by_email(address)
            if existing and ids.memberships.get(workspace_id, existing.id):
                raise IdentityError(409, "already_member", "That person is already in the team.")
            for open_invite in ids.tokens.pending_invites(workspace_id, utcnow()):
                if open_invite.email == address:
                    ids.tokens.revoke(open_invite.id)  # the new invitation replaces it
            token, token_hash = new_token()
            invitation = ids.tokens.create(
                AuthTokenPurpose.INVITE, address, token_hash, utcnow() + INVITE_TTL,
                workspace_id=workspace_id, role=role, created_by=by,
            )  # fmt: skip
            ids.audit.record(
                "member_invited", actor_user_id=by, workspace_id=workspace_id,
                target_type="email", data={"role": role.value},
            )  # fmt: skip
            ids.commit()
        self.activity.record(
            act.MEMBER_INVITED,
            ActivityCategory.ACCOUNT,
            user_id=by,
            workspace_id=workspace_id,
            properties={"role": role},
        )
        self._send_invite(workspace_id, address, token, by=by, role=role)
        return invitation

    def _reinvite(self, email: str) -> None:
        """Someone with no account asked for a reset or a link: if a workspace invitation to
        them is still open, send it again with a fresh link (the old one stops working). Says
        nothing to the caller and never raises, so it cannot reveal that an invitation exists."""
        with self._identity() as ids:
            open_ones = [t for t in ids.tokens.open_invites_for(email, utcnow()) if t.workspace_id]
            if not open_ones:
                return
            invitation = open_ones[-1]
            token, token_hash = new_token()
            ids.tokens.replace_hash(invitation.id, token_hash, utcnow() + INVITE_TTL)
            ids.commit()
        log.info("invitation_resent_on_request", invitation_id=invitation.id)
        with contextlib.suppress(IdentityError):
            self._send_invite(
                invitation.workspace_id or "",
                invitation.email,
                token,
                role=invitation.role or None,
            )

    def resend(self, workspace_id: str, invitation_id: str, *, by: str | None) -> None:
        with self._identity() as ids:
            invitation = ids.tokens.get(invitation_id)
            if invitation.workspace_id != workspace_id or invitation.purpose is not (
                AuthTokenPurpose.INVITE
            ):
                raise NotFound(f"invitation {invitation_id}")
            token, token_hash = new_token()
            ids.tokens.replace_hash(invitation.id, token_hash, utcnow() + INVITE_TTL)
            ids.commit()
        self.activity.record(
            act.INVITATION_RESENT, ActivityCategory.ACCOUNT, user_id=by, workspace_id=workspace_id,
        )  # fmt: skip
        self._send_invite(
            workspace_id, invitation.email, token, by=by, role=invitation.role or None
        )

    def revoke_invite(self, workspace_id: str, invitation_id: str, *, by: str | None) -> None:
        with self._identity() as ids:
            invitation = ids.tokens.get(invitation_id)
            if invitation.workspace_id != workspace_id:
                raise NotFound(f"invitation {invitation_id}")
            ids.tokens.revoke(invitation.id)
            ids.audit.record("invitation_revoked", actor_user_id=by, workspace_id=workspace_id)
            ids.commit()
        self.activity.record(
            act.INVITATION_REVOKED, ActivityCategory.ACCOUNT, user_id=by, workspace_id=workspace_id,
        )  # fmt: skip

    def invitation(self, token: str) -> InvitationView:
        with self._identity() as ids:
            found = self._usable(ids, token, AuthTokenPurpose.INVITE)
            has_account = ids.users.by_email(found.email) is not None
        if found.workspace_id is None:
            return InvitationView(found.email, None, None, has_account)
        workspace_id, role = _invited(found)
        workspace = self._workspace(workspace_id)
        with self._identity() as ids:
            first = ids.memberships.count(workspace_id) == 0
        return InvitationView(found.email, workspace.name, role, has_account, workspace.kind, first)

    def accept(
        self,
        token: str,
        *,
        password: str | None = None,
        name: str = "",
        accept_terms: bool = False,
        current: CurrentUser | None = None,
        ip: str | None = None,
        user_agent: str | None = None,
        marketing_opt_in: bool = False,
        attribution: Mapping[str, Any] | None = None,
    ) -> SignedIn | CurrentUser:
        """Join the workspace. A new person sets a password and accepts the Terms; someone with
        an account must already be signed in as the invited address."""
        with self._identity() as ids:
            found = self._usable(ids, token, AuthTokenPurpose.INVITE)
            # A platform invitation names no workspace: the person picks or makes one after.
            workspace_id, role = (None, None) if found.workspace_id is None else _invited(found)
            user = ids.users.by_email(found.email)
            if user is not None:
                if current is None or current.user.id != user.id:
                    raise IdentityError(
                        403, "sign_in_first",
                        f"Sign in as {found.email} first, then open this link again.",
                    )  # fmt: skip
            else:
                if not accept_terms:
                    raise IdentityError(422, "terms_required", "Accept the Terms to continue.")
                if password is None:
                    raise IdentityError(422, "password_required", "Choose a password.")
                self._check_password(password, found.email)
                user = ids.users.create(found.email, hash_password(password), name=name)
                ids.users.accept_terms(user.id, self._terms_version)
                if marketing_opt_in:
                    user = ids.users.set_marketing_opt_in(user.id, True)
            if workspace_id is not None and role is not None:
                if ids.memberships.get(workspace_id, user.id) is None:
                    ids.memberships.add(workspace_id, user.id, role)
                ids.audit.record(
                    "member_joined", actor_user_id=user.id, workspace_id=workspace_id,
                    target_type="user", target_id=user.id, data={"role": role.value},
                )  # fmt: skip
            else:
                ids.audit.record(
                    "platform_invitation_accepted", actor_user_id=user.id,
                    target_type="user", target_id=user.id,
                )  # fmt: skip
            ids.tokens.use(found.id)
            ids.commit()
        self.activity.record(
            act.INVITATION_ACCEPTED, ActivityCategory.ACCOUNT, user_id=user.id,
            workspace_id=workspace_id, actor_role=role.value if role else None,
            properties={"has_workspace": workspace_id is not None, "role": role},
            attribution=attribution,
        )  # fmt: skip
        if current is not None:
            return self.authenticate_session(current)
        return self._open_session(user, ip=ip, user_agent=user_agent)

    def authenticate_session(self, current: CurrentUser) -> CurrentUser:
        with self._identity() as ids:
            memberships = tuple(ids.memberships.for_user(current.user.id))
        return CurrentUser(current.user, current.session_id, memberships)

    def _usable(self, ids: IdentityUnitOfWork, token: str, purpose: AuthTokenPurpose) -> AuthToken:
        found = ids.tokens.by_hash(hash_token(token))
        if (
            found is None
            or found.purpose is not purpose
            or found.used_at is not None
            or found.revoked_at is not None
            or found.expires_at <= utcnow()
        ):
            raise IdentityError(400, "link_invalid", "This link has expired or was already used.")
        return found

    def _send_invite(
        self,
        workspace_id: str,
        email: str,
        token: str,
        *,
        by: str | None = None,
        role: MembershipRole | None = None,
    ) -> None:
        link = f"{self._base_url}/invite/{token}"
        expires_at = utcnow() + INVITE_TTL
        workspace = self._workspace(workspace_id)
        if workspace.kind is WorkspaceKind.JOB_SEEKER:
            with self._identity() as ids:
                first = ids.memberships.count(workspace_id) == 0
            if first:  # the name is the person's own: do not "invite" them to themselves
                self._send(email, templates.seeker_ready(link, expires_at))
                return
        inviter = None
        if by is not None:
            with self._identity() as ids:
                inviter = ids.users.get(by)
        self._send(
            email,
            templates.invitation(
                self._layout,
                workspace=workspace.name,
                link=link,
                expires_at=expires_at,
                inviter_name=inviter.name if inviter and inviter.name else "",
                inviter_email=inviter.email if inviter else "",
                role=(role or MembershipRole.MEMBER).value,
            ),
        )

    # ------------------------------------------------------------------ teams

    def team(self, workspace_id: str) -> TeamView:
        with self._identity() as ids:
            members = ids.memberships.members(workspace_id)
            invitations = ids.tokens.pending_invites(workspace_id, utcnow())
            requests = ids.join_requests.pending(workspace_id)
        return TeamView(members, invitations, requests, self._workspace(workspace_id).join_code)

    def set_role(
        self, workspace_id: str, user_id: str, role: MembershipRole, *, by: str | None
    ) -> Membership:
        with self._identity() as ids:
            current = ids.memberships.get(workspace_id, user_id)
            if current is None:
                raise NotFound(f"member {user_id}")
            if current.role is MembershipRole.ADMIN and role is not MembershipRole.ADMIN:
                self._keep_an_admin(ids, workspace_id)
            changed = ids.memberships.set_role(workspace_id, user_id, role)
            ids.audit.record(
                "role_changed", actor_user_id=by, workspace_id=workspace_id, target_type="user",
                target_id=user_id, data={"from": current.role.value, "to": role.value},
            )  # fmt: skip
            ids.commit()
        self.activity.record(
            act.MEMBER_ROLE_CHANGED,
            ActivityCategory.ACCOUNT,
            user_id=by,
            workspace_id=workspace_id,
            properties={"role": role},
        )
        return changed

    def remove(self, workspace_id: str, user_id: str, *, by: str | None) -> None:
        with self._identity() as ids:
            current = ids.memberships.get(workspace_id, user_id)
            if current is None:
                raise NotFound(f"member {user_id}")
            if current.role is MembershipRole.ADMIN:
                self._keep_an_admin(ids, workspace_id)
            ids.memberships.remove(workspace_id, user_id)
            ids.audit.record(
                "member_removed", actor_user_id=by, workspace_id=workspace_id,
                target_type="user", target_id=user_id,
            )  # fmt: skip
            ids.commit()
        self.activity.record(
            act.MEMBER_REMOVED, ActivityCategory.ACCOUNT, user_id=by, workspace_id=workspace_id,
        )  # fmt: skip

    @staticmethod
    def _keep_an_admin(ids: IdentityUnitOfWork, workspace_id: str) -> None:
        if ids.memberships.count(workspace_id, MembershipRole.ADMIN) <= 1:
            raise IdentityError(
                409,
                "last_admin",
                "A workspace needs at least one admin. Make someone else admin first.",
            )

    # ------------------------------------------------------------------ deleting an account

    def delete_account(
        self, user_id: str, *, by: str, password: str | None = None
    ) -> DeletedAccount:
        """Delete a person for good. A person deleting themselves gives their ``password``;
        a superadmin deleting someone gives none. Their mailboxes are disconnected, a workspace
        they alone belong to is suspended (its data stays), and the audit log keeps only the id."""
        with self._identity() as ids:
            user = ids.users.get(user_id)
            if password is not None and not verify_password(
                ids.users.password_hash(user_id), password
            ):
                raise IdentityError(400, "bad_credentials", "That password is not right.")
            alone = self._check_can_leave(ids, user)
        owned = []
        with self._platform() as p:
            owned = p.figures.mailboxes_owned_by(user_id)
        disconnect = self._disconnect_mailbox
        if owned and disconnect is None:
            raise IdentityError(500, "not_configured", "Mailboxes cannot be disconnected here.")
        for workspace_id, mailbox_id in owned:
            if disconnect is not None:
                disconnect(workspace_id, mailbox_id)
        suspended = self._suspend_workspaces(alone, by=by)
        with self._identity() as ids:
            user = ids.users.get(user_id)
            self._check_can_leave(ids, user)  # nothing changed since the first look
            ids.tokens.delete_for_email(user.email)
            ids.conversations.delete_for_user(user_id)
            ids.users.delete(user_id)
            ids.activity.anonymize_user(user_id)
            ids.audit.record(
                "account_deleted" if by == user_id else "user_deleted",
                actor_user_id=by, target_type="user", target_id=user_id,
                data={"mailboxes": len(owned), "workspaces_suspended": list(suspended)},
            )  # fmt: skip
            ids.commit()
        log.info("account_deleted", user_id=user_id, by=by, mailboxes=len(owned))
        self.activity.record(
            act.ACCOUNT_DELETED, ActivityCategory.ACCOUNT,
            properties={"self_service": by == user_id, "workspaces_suspended": len(suspended)},
        )  # fmt: skip
        try:  # the account is already gone; a failed goodbye email must not report a failure
            self._send(user.email, templates.account_deleted(self._layout, user.email))
        except IdentityError:
            log.warning("account_deleted_email_failed", user_id=user_id)
        return DeletedAccount(len(owned), suspended)

    def account_holdings(self, email: str) -> AccountHoldings | None:
        """Everything an account holds, by its address; None if there is no such account."""
        now = utcnow()
        with self._identity() as ids:
            user = ids.users.by_email(email)
            if user is None:
                return None
            memberships = [
                (
                    m,
                    ids.memberships.count(m.workspace_id),
                    ids.memberships.count(m.workspace_id, MembershipRole.ADMIN),
                )
                for m in ids.memberships.for_user(user.id)
            ]
            oauth = [
                t
                for kind in (ApiTokenKind.OAUTH_ACCESS, ApiTokenKind.OAUTH_REFRESH)
                for t in ids.api_tokens.live(user.id, kind, now)
            ]
            return AccountHoldings(
                user,
                memberships,
                ids.sessions.live_count(user.id, now),
                len(ids.api_tokens.live(user.id, ApiTokenKind.PERSONAL, now)),
                len({t.client_id for t in oauth if t.client_id}),
                len(ids.tokens.open_invites_for(user.email, now)),
                sum(
                    1
                    for r in ids.join_requests.of_user(user.id)
                    if r.status is JoinRequestStatus.PENDING
                ),
            )

    def _check_can_leave(self, ids: IdentityUnitOfWork, user: User) -> list[str]:
        """Refuse what would strand someone; return the workspaces only this person is in."""
        if user.platform_role is PlatformRole.SUPERADMIN:
            supers = [u for u in ids.users.all() if u.platform_role is PlatformRole.SUPERADMIN]
            if len(supers) <= 1:
                raise IdentityError(
                    409, "last_superadmin", "There must be at least one superadmin."
                )
        alone = []
        for membership in ids.memberships.for_user(user.id):
            workspace_id = membership.workspace_id
            if ids.memberships.count(workspace_id) <= 1:
                alone.append(workspace_id)
            elif (
                membership.role is MembershipRole.ADMIN
                and ids.memberships.count(workspace_id, MembershipRole.ADMIN) <= 1
            ):
                workspace = self._workspace(workspace_id)
                if workspace.status is WorkspaceStatus.DELETED:
                    continue  # a deleted workspace needs no admin
                name = workspace.name
                raise IdentityError(
                    409,
                    "last_admin",
                    f"{name} needs at least one admin. Make someone else admin first.",
                )
        return alone

    def _suspend_workspaces(self, workspace_ids: list[str], *, by: str) -> tuple[str, ...]:
        done = []
        with self._platform() as p:
            for workspace_id in workspace_ids:
                found = p.workspaces.get(workspace_id)
                if found is None or found.status not in (
                    WorkspaceStatus.ACTIVE,
                    WorkspaceStatus.PAUSED,
                ):
                    continue
                p.workspaces.set_status(workspace_id, WorkspaceStatus.SUSPENDED)
                p.audit.record(
                    "status_changed", actor_user_id=by, workspace_id=workspace_id,
                    target_type="workspace", target_id=workspace_id,
                    note="its only member's account was deleted",
                    data={"from": found.status.value, "to": WorkspaceStatus.SUSPENDED.value},
                )  # fmt: skip
                done.append(workspace_id)
            p.commit()
        return tuple(done)

    # ------------------------------------------------------------------ platform invitations

    def invite_to_platform(self, email: str, *, by: str | None) -> AuthToken:
        """Platform staff invite someone to Outbound itself, with no workspace. After accepting,
        the person makes a workspace or asks to join one."""
        address = normalise_email(email)
        if "@" not in address or len(address) > 320:
            raise IdentityError(422, "bad_email", "Enter a valid email address.")
        with self._identity() as ids:
            if ids.users.by_email(address) is not None:
                raise IdentityError(409, "already_member", "That person already has an account.")
            for open_invite in ids.tokens.pending_platform_invites(utcnow()):
                if open_invite.email == address:
                    ids.tokens.revoke(open_invite.id)  # the new invitation replaces it
            token, token_hash = new_token()
            invitation = ids.tokens.create(
                AuthTokenPurpose.INVITE, address, token_hash, utcnow() + INVITE_TTL, created_by=by
            )
            ids.audit.record("platform_invited", actor_user_id=by, target_type="email")
            ids.commit()
        self._send(
            address,
            templates.platform_invitation(
                f"{self._base_url}/invite/{token}", utcnow() + INVITE_TTL
            ),
        )
        return invitation

    def platform_invitations(self) -> list[AuthToken]:
        with self._identity() as ids:
            return ids.tokens.pending_platform_invites(utcnow())

    def revoke_platform_invite(self, invitation_id: str, *, by: str | None) -> None:
        with self._identity() as ids:
            invitation = ids.tokens.get(invitation_id)
            if invitation.workspace_id is not None:
                raise NotFound(f"invitation {invitation_id}")
            ids.tokens.revoke(invitation.id)
            ids.audit.record("invitation_revoked", actor_user_id=by)
            ids.commit()

    # ------------------------------------------------------------------ invitation requests

    def request_invite(
        self,
        *,
        email: str,
        name: str,
        kind: WorkspaceKind,
        website: str | None,
        note: str | None,
        client: str | None,
    ) -> InviteRequest | None:
        """A stranger asks for an invitation. Returns the new request, or None when nothing was
        stored (the address has an account, an invitation or an open request). The caller
        answers the same either way. Over the limit it refuses (429). The client address is
        used for the limit only and is never stored or logged."""
        address = normalise_email(email)
        if not self._invite_request_limit.allow(address, client):
            raise IdentityError(429, "too_many_attempts", "Too many requests. Try again later.")
        with self._identity() as ids:
            if (
                ids.users.by_email(address) is not None
                or ids.invite_requests.has_open(address)
                or any(i.email == address for i in ids.tokens.pending_platform_invites(utcnow()))
            ):
                return None
            created = ids.invite_requests.add(address, name, kind, website, note)
            ids.commit()
        self.activity.record(
            act.INVITE_REQUESTED, ActivityCategory.AUTH, properties={"kind": kind.value}
        )
        return created

    def invite_requests(
        self, status: InviteRequestStatus | None
    ) -> list[tuple[InviteRequest, bool, bool]]:
        """Requests, newest first, each with whether the address already has an account and
        whether an invitation to it is waiting."""
        with self._identity() as ids:
            invited = {i.email for i in ids.tokens.pending_platform_invites(utcnow())}
            return [
                (r, ids.users.by_email(r.email) is not None, r.email in invited)
                for r in ids.invite_requests.recent(status)
            ]

    def approve_invite_request(self, request_id: str, *, by: str) -> None:
        """Send the normal platform invitation, then mark the request approved."""
        with self._identity() as ids:
            found = ids.invite_requests.get(request_id)
        if found.status is not InviteRequestStatus.OPEN:
            raise IdentityError(409, "already_decided", "That request was already decided.")
        self.invite_to_platform(found.email, by=by)  # 409 when the address has an account
        with self._identity() as ids:
            ids.invite_requests.decide(request_id, InviteRequestStatus.APPROVED, by=by, reason=None)
            ids.audit.record(
                "invite_request_approved", actor_user_id=by,
                target_type="invite_request", target_id=request_id,
            )  # fmt: skip
            ids.commit()
        self.activity.record(
            act.INVITE_REQUEST_APPROVED, ActivityCategory.ADMIN, user_id=by,
            properties={"kind": found.kind.value},
        )  # fmt: skip

    def dismiss_invite_request(self, request_id: str, *, by: str, reason: str | None) -> None:
        """Close a request without sending anything. The reason stays on the row and in the
        audit log."""
        with self._identity() as ids:
            found = ids.invite_requests.get(request_id)
            if found.status is not InviteRequestStatus.OPEN:
                raise IdentityError(409, "already_decided", "That request was already decided.")
            ids.invite_requests.decide(
                request_id, InviteRequestStatus.DISMISSED, by=by, reason=reason
            )
            ids.audit.record(
                "invite_request_dismissed", actor_user_id=by,
                target_type="invite_request", target_id=request_id, note=reason,
            )  # fmt: skip
            ids.commit()
        self.activity.record(
            act.INVITE_REQUEST_DISMISSED, ActivityCategory.ADMIN, user_id=by,
            properties={"kind": found.kind.value},
        )  # fmt: skip

    # ------------------------------------------------------------------ making or joining one

    def create_my_workspace(
        self,
        current: CurrentUser,
        name: str,
        *,
        website: str = "",
        kind: WorkspaceKind = WorkspaceKind.SELLER,
    ) -> Workspace:
        """Someone with an account makes a workspace and becomes its admin. Someone whose
        workspace was deleted asks the staff instead (``request_workspace``)."""
        _require_name(name, kind)
        if self.lost_a_workspace(current):
            raise IdentityError(
                403, "ask_platform",
                "Your workspace was deleted. Ask the platform team for a new one.",
            )  # fmt: skip
        return self._start_workspace(
            current.user.id, name, website=website, by=current.user.id, kind=kind
        )

    def _start_workspace(
        self, user_id: str, name: str, *, website: str, by: str, kind: WorkspaceKind
    ) -> Workspace:
        created = create_workspace(
            self._uow, self._platform, name, website=website, kind=kind, welcome_for=user_id
        )
        with self._identity() as ids:
            ids.memberships.add(created.id, user_id, MembershipRole.ADMIN)
            ids.audit.record(
                "workspace_created", actor_user_id=by, workspace_id=created.id,
                target_type="workspace", target_id=created.id, data=_created_data(name, kind),
            )  # fmt: skip
            ids.commit()
        self.activity.record(
            act.WORKSPACE_CREATED, ActivityCategory.ACCOUNT, user_id=user_id,
            workspace_id=created.id, workspace_kind=kind, actor_role=MembershipRole.ADMIN.value,
            properties={"kind": kind},
        )  # fmt: skip
        return created

    def lost_a_workspace(self, current: CurrentUser) -> bool:
        """Whether a workspace of theirs was deleted (or is about to be) and they have no other
        left. Such a person asks the staff for a new workspace instead of making one."""
        gone = (WorkspaceStatus.PENDING_DELETION, WorkspaceStatus.DELETED)
        with self._platform() as directory:
            found = [directory.workspaces.get(m.workspace_id) for m in current.memberships]
        statuses = [w.status for w in found if w is not None]
        return any(s in gone for s in statuses) and all(s in gone for s in statuses)

    def request_workspace(
        self,
        current: CurrentUser,
        name: str,
        *,
        website: str = "",
        note: str = "",
        kind: WorkspaceKind | None = None,
    ) -> None:
        """Ask the platform staff for a new workspace (after one was deleted). The kind the person
        names is kept in the request's audit data (no column), for the staff to see."""
        if not name.strip():
            raise IdentityError(422, "name_required", "Give the company's name.")
        if self.my_workspace_request(current) is not None:
            raise IdentityError(
                409, "already_asked", "You have already asked. The team will reply."
            )
        with self._identity() as ids:
            ids.audit.record(
                "workspace_requested", actor_user_id=current.user.id, target_type="user",
                target_id=current.user.id, note=note.strip() or None,
                data={
                    "name": name.strip(), "website": website.strip(),
                    **({"kind": kind.value} if kind else {}),
                },
            )  # fmt: skip
            ids.commit()
        self.activity.record(
            act.WORKSPACE_REQUESTED, ActivityCategory.ACCOUNT, user_id=current.user.id,
            properties={"kind": kind} if kind else None,
        )  # fmt: skip
        log.info("workspace_requested", user_id=current.user.id)

    def my_workspace_request(self, current: CurrentUser) -> dict[str, Any] | None:
        """This person's open request for a new workspace, if any."""
        answered = ("workspace_request_approved", "workspace_request_dismissed")
        with self._identity() as ids:
            entries = ids.audit.recent(limit=1000)
        for entry in entries:  # newest first
            if entry.get("target_id") != current.user.id:
                continue
            if entry["action"] in answered:
                return None
            if entry["action"] == "workspace_requested":
                return entry
        return None

    def approve_workspace_request(
        self,
        user_id: str,
        name: str,
        *,
        by: str,
        website: str = "",
        kind: WorkspaceKind = WorkspaceKind.SELLER,
    ) -> Workspace:
        """A platform admin gives the person a new workspace, with them as its admin."""
        _require_name(name, kind)
        with self._identity() as ids:
            user = ids.users.get(user_id)
        created = self._start_workspace(user_id, name, website=website, by=by, kind=kind)
        with self._identity() as ids:
            ids.audit.record(
                "workspace_request_approved", actor_user_id=by, workspace_id=created.id,
                target_type="user", target_id=user_id,
            )  # fmt: skip
            ids.commit()
        try:
            self._send(
                user.email,
                templates.workspace_ready(self._layout, created.name),
                name=user.name,
            )
        except IdentityError:
            log.warning("workspace_ready_email_failed", user_id=user_id)
        return created

    def request_to_join(self, current: CurrentUser, code: str) -> MyJoinRequest:
        """Ask to join the workspace with this code; its admins decide."""
        typed = normalise_join_code(code)
        user_id = current.user.id
        with self._identity() as ids:
            tries = ids.audit.recent(
                actor_user_id=user_id, action="join_code_failed",
                since=utcnow() - JOIN_CODE_WINDOW, limit=JOIN_CODE_TRIES,
            )  # fmt: skip
        if len(tries) >= JOIN_CODE_TRIES:
            raise IdentityError(429, "too_many_attempts", "Too many wrong codes. Try again later.")
        with self._platform() as directory:
            found = directory.workspaces.by_join_code(typed) if typed else None
        if found is None or found.status is not WorkspaceStatus.ACTIVE:
            with self._identity() as ids:
                ids.audit.record("join_code_failed", actor_user_id=user_id)
                ids.commit()
            raise IdentityError(404, "no_such_code", "No workspace has that code. Check it.")
        with self._identity() as ids:
            if ids.memberships.get(found.id, user_id) is not None:
                raise IdentityError(409, "already_member", "You are already in that workspace.")
            if ids.join_requests.pending_for(found.id, user_id) is not None:
                raise IdentityError(409, "already_requested", "You already asked to join it.")
            request = ids.join_requests.open(found.id, user_id)
            for member, admin in ids.memberships.members(found.id):
                if member.role is MembershipRole.ADMIN and admin.status is UserStatus.ACTIVE:
                    ids.notifications.add(
                        admin.id, NotificationKind.JOIN_REQUESTED, workspace_id=found.id,
                        data={
                            "request_id": request.id, "user_id": user_id,
                            "email": current.user.email, "name": current.user.name,
                            "workspace_name": found.name, "slug": found.slug,
                        },
                    )  # fmt: skip
            ids.audit.record(
                "join_requested", actor_user_id=user_id, workspace_id=found.id,
                target_type="join_request", target_id=request.id,
            )  # fmt: skip
            ids.commit()
        self.activity.record(
            act.JOIN_REQUESTED, ActivityCategory.ACCOUNT, user_id=user_id, workspace_id=found.id
        )
        return MyJoinRequest(request, found.name)

    def decide_join(
        self,
        workspace_id: str,
        request_id: str,
        *,
        approve: bool,
        role: MembershipRole = MembershipRole.MEMBER,
        by: str,
    ) -> JoinRequest:
        """An admin approves (with the role to give) or rejects a request to join."""
        workspace = self._workspace(workspace_id)
        with self._identity() as ids:
            request = ids.join_requests.get(request_id)
            if request.workspace_id != workspace_id:
                raise NotFound(f"join request {request_id}")
            if request.status is not JoinRequestStatus.PENDING:
                raise IdentityError(409, "already_decided", "That request was already decided.")
            if approve and ids.memberships.get(workspace_id, request.user_id) is None:
                ids.memberships.add(workspace_id, request.user_id, role)
            status = JoinRequestStatus.APPROVED if approve else JoinRequestStatus.REJECTED
            decided = ids.join_requests.decide(
                request_id, status, by=by, role=role if approve else None
            )
            ids.notifications.add(
                request.user_id,
                NotificationKind.JOIN_APPROVED if approve else NotificationKind.JOIN_REJECTED,
                workspace_id=workspace_id,
                data={"workspace_name": workspace.name, "slug": workspace.slug},
            )
            ids.notifications.clear_join_request(workspace_id, request.user_id)
            ids.audit.record(
                "join_approved" if approve else "join_rejected", actor_user_id=by,
                workspace_id=workspace_id, target_type="user", target_id=request.user_id,
                data={"role": role.value} if approve else {},
            )  # fmt: skip
            ids.commit()
        self.activity.record(
            act.JOIN_REQUEST_APPROVED if approve else act.JOIN_REQUEST_REJECTED,
            ActivityCategory.ACCOUNT, user_id=by, workspace_id=workspace_id,
        )  # fmt: skip
        if approve:
            self.activity.record(
                act.WORKSPACE_JOINED, ActivityCategory.ACCOUNT, user_id=request.user_id,
                workspace_id=workspace_id, actor_role=role.value, properties={"role": role},
            )  # fmt: skip
        return decided

    def new_join_code(self, workspace_id: str, *, by: str | None) -> str:
        """Replace the workspace's join code; the old one stops working at once."""
        with self._platform() as directory:
            code = directory.workspaces.new_join_code(workspace_id).join_code
            directory.commit()
        with self._identity() as ids:
            ids.audit.record("join_code_changed", actor_user_id=by, workspace_id=workspace_id)
            ids.commit()
        self.activity.record(
            act.JOIN_CODE_CHANGED, ActivityCategory.ACCOUNT, user_id=by, workspace_id=workspace_id,
        )  # fmt: skip
        return code or ""

    def my_join_requests(self, current: CurrentUser) -> list[MyJoinRequest]:
        with self._identity() as ids:
            requests = ids.join_requests.of_user(current.user.id)
        with self._platform() as directory:
            names = {
                r.workspace_id: w.name
                for r in requests
                if (w := directory.workspaces.get(r.workspace_id))
            }
        return [MyJoinRequest(r, names.get(r.workspace_id, "")) for r in requests]

    # ------------------------------------------------------------------ notifications

    def notifications(
        self, current: CurrentUser, workspace_id: str | None = None
    ) -> tuple[list[Notification], int]:
        """A person's notices and the unread count, both from one source. With a workspace, only
        that workspace's notices (and the person's own, which name none) count."""
        with self._identity() as ids:
            return (
                ids.notifications.for_user(current.user.id, workspace_id=workspace_id),
                ids.notifications.unread_count(current.user.id, workspace_id=workspace_id),
            )

    def mark_notifications_read(self, current: CurrentUser, notification_id: str | None) -> None:
        with self._identity() as ids:
            ids.notifications.mark_read(current.user.id, notification_id)
            ids.commit()

    # ------------------------------------------------------------------ directory

    def workspaces_of(self, current: CurrentUser) -> list[tuple[Workspace, MembershipRole | None]]:
        """The workspaces this person may open; for a superadmin, every active one."""
        roles = {m.workspace_id: m.role for m in current.memberships}
        with self._platform() as directory:
            if current.user.platform_role is PlatformRole.SUPERADMIN:
                found = directory.workspaces.all()
            else:
                found = [w for w in (directory.workspaces.get(i) for i in roles) if w]
        gone = (WorkspaceStatus.PENDING_DELETION, WorkspaceStatus.DELETED)
        return [(w, roles.get(w.id)) for w in found if w.status not in gone]

    def my_workspaces(
        self, current: CurrentUser
    ) -> tuple[list[tuple[Workspace, MembershipRole | None]], bool]:
        """``workspaces_of`` and ``lost_a_workspace`` together, from one read of the person's
        workspaces (the web app asks both on every page load)."""
        roles = {m.workspace_id: m.role for m in current.memberships}
        with self._platform() as directory:
            own = [w for w in (directory.workspaces.get(i) for i in roles) if w]
            everyone = (
                directory.workspaces.all()
                if current.user.platform_role is PlatformRole.SUPERADMIN
                else own
            )
        gone = (WorkspaceStatus.PENDING_DELETION, WorkspaceStatus.DELETED)
        statuses = [w.status for w in own]
        lost = any(s in gone for s in statuses) and all(s in gone for s in statuses)
        return [(w, roles.get(w.id)) for w in everyone if w.status not in gone], lost

    def _workspace(self, workspace_id: str) -> Workspace:
        with self._platform() as directory:
            found = directory.workspaces.get(workspace_id)
        if found is None:
            raise NotFound(f"workspace {workspace_id}")
        return found

    def create_customer(
        self,
        name: str,
        admin_email: str,
        *,
        by: str,
        website: str = "",
        kind: WorkspaceKind = WorkspaceKind.SELLER,
    ) -> tuple[Workspace, AuthToken]:
        """A platform admin creates a customer's workspace and invites its first admin."""
        _require_name(name, kind)
        created = create_workspace(
            self._uow, self._platform, name, website=website, kind=kind, welcome_new_person=True
        )
        with self._identity() as ids:
            ids.audit.record(
                "customer_created", actor_user_id=by, workspace_id=created.id,
                target_type="workspace", target_id=created.id, data=_created_data(name, kind),
            )  # fmt: skip
            ids.commit()
        return created, self.invite(created.id, admin_email, MembershipRole.ADMIN, by=by)

    def _send(self, to: str, content: EmailContent, *, name: str = "") -> None:
        try:
            self._email.send(self._layout.customer(to, content, name=name))
        except Exception:
            log.exception("email_failed", subject=content.subject)
            raise IdentityError(
                502, "email_failed", "The email could not be sent. Try again."
            ) from None


def _may_use_a_link(user: User) -> bool:
    """Platform staff sign in with their password only: their accounts reach every workspace."""
    return user.status is UserStatus.ACTIVE and user.platform_role is None


def _require_name(name: str, kind: WorkspaceKind) -> None:
    if not name.strip():
        who = "your" if kind is WorkspaceKind.JOB_SEEKER else "the company's"
        raise IdentityError(422, "name_required", f"Give {who} name.")


def _created_data(name: str, kind: WorkspaceKind) -> dict[str, Any]:
    """The audit data of a new workspace; the kind is recorded only for a job seeker, so a
    seller's record is what it always was."""
    if kind is WorkspaceKind.JOB_SEEKER:
        return {"name": name, "kind": kind.value}
    return {"name": name}


def _invited(token: AuthToken) -> tuple[str, MembershipRole]:
    if token.workspace_id is None or token.role is None:
        raise IdentityError(400, "link_invalid", "This link is not an invitation.")
    return token.workspace_id, token.role


# Verified against on unknown accounts, so a wrong email costs as much time as a wrong password.
_DUMMY_HASH = hash_password("not-a-real-password-just-for-timing")
