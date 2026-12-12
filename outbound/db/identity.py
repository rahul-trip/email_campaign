"""Users, memberships, sign-in tokens, sessions and the audit log (Phase 6b).

These are platform tables, so there is no workspace scope and no row-level security: every
query here names exactly the rows it wants (a user, a token hash, one workspace's members).
Nothing else in the code reads these tables.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from types import TracebackType
from typing import Any, Self

import structlog
from sqlalchemy import case, delete, func, or_, select, update
from sqlalchemy.orm import Session, sessionmaker

from outbound.db.errors import NotFound
from outbound.db.models import (
    ApiTokenRow,
    AuditRow,
    AuthTokenRow,
    ConversationAttachmentRow,
    ConversationMessageRow,
    ConversationRow,
    InviteRequestRow,
    JoinRequestRow,
    MembershipRow,
    NotificationRow,
    OAuthClientRow,
    OAuthGrantRow,
    SessionRow,
    UserActivityRow,
    UserRow,
    WorkspaceRow,
)
from outbound.db.repositories.base import snapshot
from outbound.db.session import bind_workspace
from outbound.db.types import utcnow
from outbound.domain.activity import sanitize_attribution, sanitize_properties
from outbound.domain.entities import (
    ApiToken,
    AuthToken,
    Conversation,
    ConversationMessage,
    InviteRequest,
    JoinRequest,
    LoginSession,
    Membership,
    Notification,
    OAuthClient,
    OAuthGrant,
    User,
    UserActivity,
)
from outbound.domain.enums import (
    ActivityCategory,
    ActivityChannel,
    ApiTokenKind,
    AuthTokenPurpose,
    ConversationKind,
    ConversationStatus,
    InviteRequestStatus,
    JoinRequestStatus,
    MembershipRole,
    NotificationKind,
    PlatformRole,
    UserStatus,
    WorkspaceKind,
    WorkspaceStatus,
)


def normalise_email(email: str) -> str:
    return email.strip().lower()


class UserRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create(
        self, email: str, password_hash: str, *, name: str = "",
        platform_role: PlatformRole | None = None,
    ) -> User:  # fmt: skip
        row = UserRow(
            email=normalise_email(email),
            name=name.strip(),
            password_hash=password_hash,
            platform_role=platform_role,
        )
        self._session.add(row)
        self._session.flush()
        return snapshot(row, User)

    def get(self, user_id: str) -> User:
        return snapshot(self._row(user_id), User)

    def by_email(self, email: str) -> User | None:
        row = self._session.scalars(
            select(UserRow).where(UserRow.email == normalise_email(email))
        ).one_or_none()
        return snapshot(row, User) if row else None

    def password_hash(self, user_id: str) -> str:
        return self._row(user_id).password_hash

    def set_password(self, user_id: str, password_hash: str) -> None:
        self._row(user_id).password_hash = password_hash
        self._session.flush()

    def set_name(self, user_id: str, name: str) -> None:
        self._row(user_id).name = name.strip()
        self._session.flush()

    def logged_in(self, user_id: str) -> None:
        self._row(user_id).last_login_at = utcnow()
        self._session.flush()

    def accept_terms(self, user_id: str, version: str) -> None:
        row = self._row(user_id)
        row.terms_version, row.terms_accepted_at = version, utcnow()
        self._session.flush()

    def set_status(self, user_id: str, status: UserStatus) -> None:
        self._row(user_id).status = status
        self._session.flush()

    def set_platform_role(self, user_id: str, role: PlatformRole | None) -> None:
        self._row(user_id).platform_role = role
        self._session.flush()

    # Update marketing opt-in preference and timestamp.
    def set_marketing_opt_in(self, user_id: str, opt_in: bool) -> User:
        row = self._row(user_id)
        row.marketing_opt_in = bool(opt_in)
        row.marketing_updated_at = utcnow()
        self._session.flush()
        return snapshot(row, User)

    # Record first-touch attribution only if not already set on the user.
    def set_attribution_if_empty(self, user_id: str, attribution: Mapping[str, Any]) -> bool:
        row = self._row(user_id)
        if row.attribution:
            return False
        clean = sanitize_attribution(attribution)
        if not clean:
            return False
        row.attribution = clean
        self._session.flush()
        return True

    def delete(self, user_id: str) -> None:
        """Remove the account. Memberships, sessions, notifications and join requests go with
        it (``ON DELETE CASCADE``); a mailbox they owned is left with no owner."""
        self._session.delete(self._row(user_id))
        self._session.flush()

    def all(self) -> list[User]:
        rows = self._session.scalars(select(UserRow).order_by(UserRow.email))
        return [snapshot(row, User) for row in rows]

    def _row(self, user_id: str) -> UserRow:
        row = self._session.get(UserRow, user_id)
        if row is None:
            raise NotFound(f"user {user_id}")
        return row


class MembershipRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, workspace_id: str, user_id: str, role: MembershipRole) -> Membership:
        row = MembershipRow(workspace_id=workspace_id, user_id=user_id, role=role)
        self._session.add(row)
        self._session.flush()
        return snapshot(row, Membership)

    def get(self, workspace_id: str, user_id: str) -> Membership | None:
        row = self._one(workspace_id, user_id)
        return snapshot(row, Membership) if row else None

    def for_user(self, user_id: str) -> list[Membership]:
        stmt = select(MembershipRow).where(MembershipRow.user_id == user_id)
        return [snapshot(row, Membership) for row in self._session.scalars(stmt)]

    def members(self, workspace_id: str) -> list[tuple[Membership, User]]:
        stmt = (
            select(MembershipRow, UserRow)
            .join(UserRow, UserRow.id == MembershipRow.user_id)
            .where(MembershipRow.workspace_id == workspace_id)
            .order_by(UserRow.email)
        )
        return [
            (snapshot(m, Membership), snapshot(u, User)) for m, u in self._session.execute(stmt)
        ]

    def counts(self) -> dict[str, int]:
        """Members of every workspace, in one query."""
        stmt = select(MembershipRow.workspace_id, func.count()).group_by(MembershipRow.workspace_id)
        return {w: int(n) for w, n in self._session.execute(stmt)}

    def count(self, workspace_id: str, role: MembershipRole | None = None) -> int:
        stmt = (
            select(func.count())
            .select_from(MembershipRow)
            .where(MembershipRow.workspace_id == workspace_id)
        )
        if role is not None:
            stmt = stmt.where(MembershipRow.role == role)
        return int(self._session.scalar(stmt) or 0)

    def set_role(self, workspace_id: str, user_id: str, role: MembershipRole) -> Membership:
        row = self._required(workspace_id, user_id)
        row.role = role
        self._session.flush()
        return snapshot(row, Membership)

    def remove(self, workspace_id: str, user_id: str) -> None:
        self._session.delete(self._required(workspace_id, user_id))
        self._session.flush()

    def _one(self, workspace_id: str, user_id: str) -> MembershipRow | None:
        stmt = select(MembershipRow).where(
            MembershipRow.workspace_id == workspace_id, MembershipRow.user_id == user_id
        )
        return self._session.scalars(stmt).one_or_none()

    def _required(self, workspace_id: str, user_id: str) -> MembershipRow:
        row = self._one(workspace_id, user_id)
        if row is None:
            raise NotFound(f"membership {workspace_id}/{user_id}")
        return row


class AuthTokenRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create(
        self,
        purpose: AuthTokenPurpose,
        email: str,
        token_hash: str,
        expires_at: datetime,
        *,
        workspace_id: str | None = None,
        role: MembershipRole | None = None,
        created_by: str | None = None,
    ) -> AuthToken:
        row = AuthTokenRow(
            purpose=purpose,
            email=normalise_email(email),
            token_hash=token_hash,
            expires_at=expires_at,
            workspace_id=workspace_id,
            role=role,
            created_by=created_by,
        )
        self._session.add(row)
        self._session.flush()
        return snapshot(row, AuthToken)

    def by_hash(self, token_hash: str) -> AuthToken | None:
        row = self._session.scalars(
            select(AuthTokenRow).where(AuthTokenRow.token_hash == token_hash)
        ).one_or_none()
        return snapshot(row, AuthToken) if row else None

    def get(self, token_id: str) -> AuthToken:
        row = self._session.get(AuthTokenRow, token_id)
        if row is None:
            raise NotFound(f"token {token_id}")
        return snapshot(row, AuthToken)

    def use(self, token_id: str) -> None:
        self._set(token_id, used_at=utcnow())

    def claim(self, token_id: str) -> bool:
        """Mark the link used only if it still is not, in one statement: of two requests that
        arrive together, one gets True."""
        result = self._session.execute(
            update(AuthTokenRow)
            .where(
                AuthTokenRow.id == token_id,
                AuthTokenRow.used_at.is_(None),
                AuthTokenRow.revoked_at.is_(None),
            )
            .values(used_at=utcnow())
        )
        return bool(getattr(result, "rowcount", 0))

    def revoke(self, token_id: str) -> None:
        self._set(token_id, revoked_at=utcnow())

    def replace_hash(self, token_id: str, token_hash: str, expires_at: datetime) -> None:
        self._set(token_id, token_hash=token_hash, expires_at=expires_at)

    def delete_for_email(self, email: str) -> None:
        """Forget every invitation and reset link for an address (its account is gone)."""
        self._session.execute(
            delete(AuthTokenRow).where(AuthTokenRow.email == normalise_email(email))
        )

    def revoke_open(self, purpose: AuthTokenPurpose, email: str) -> None:
        """Retire every open link of this kind for this address (a new one replaces them)."""
        self._session.execute(
            update(AuthTokenRow)
            .where(
                AuthTokenRow.purpose == purpose,
                AuthTokenRow.email == normalise_email(email),
                AuthTokenRow.used_at.is_(None),
                AuthTokenRow.revoked_at.is_(None),
            )
            .values(revoked_at=utcnow())
        )

    def pending_invites(self, workspace_id: str, now: datetime) -> list[AuthToken]:
        stmt = (
            select(AuthTokenRow)
            .where(
                AuthTokenRow.purpose == AuthTokenPurpose.INVITE,
                AuthTokenRow.workspace_id == workspace_id,
                AuthTokenRow.used_at.is_(None),
                AuthTokenRow.revoked_at.is_(None),
                AuthTokenRow.expires_at > now,
            )
            .order_by(AuthTokenRow.created_at)
        )
        return [snapshot(row, AuthToken) for row in self._session.scalars(stmt)]

    def open_invites_for(self, email: str, now: datetime) -> list[AuthToken]:
        """Invitations to this address, to any workspace or the platform, still usable."""
        stmt = (
            select(AuthTokenRow)
            .where(
                AuthTokenRow.purpose == AuthTokenPurpose.INVITE,
                AuthTokenRow.email == normalise_email(email),
                AuthTokenRow.used_at.is_(None),
                AuthTokenRow.revoked_at.is_(None),
                AuthTokenRow.expires_at > now,
            )
            .order_by(AuthTokenRow.created_at)
        )
        return [snapshot(row, AuthToken) for row in self._session.scalars(stmt)]

    def pending_platform_invites(self, now: datetime) -> list[AuthToken]:
        """Open invitations from platform staff: to the platform, not to one workspace."""
        stmt = (
            select(AuthTokenRow)
            .where(
                AuthTokenRow.purpose == AuthTokenPurpose.INVITE,
                AuthTokenRow.workspace_id.is_(None),
                AuthTokenRow.used_at.is_(None),
                AuthTokenRow.revoked_at.is_(None),
                AuthTokenRow.expires_at > now,
            )
            .order_by(AuthTokenRow.created_at)
        )
        return [snapshot(row, AuthToken) for row in self._session.scalars(stmt)]

    def _set(self, token_id: str, **values: Any) -> None:
        row = self._session.get(AuthTokenRow, token_id)
        if row is None:
            raise NotFound(f"token {token_id}")
        for name, value in values.items():
            setattr(row, name, value)
        self._session.flush()


class SessionRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def create(
        self, user_id: str, token_hash: str, expires_at: datetime, *,
        ip: str | None = None, user_agent: str | None = None,
    ) -> LoginSession:  # fmt: skip
        row = SessionRow(
            user_id=user_id,
            token_hash=token_hash,
            expires_at=expires_at,
            ip=ip,
            user_agent=(user_agent or "")[:300] or None,
        )
        self._session.add(row)
        self._session.flush()
        return snapshot(row, LoginSession)

    def by_hash(self, token_hash: str) -> LoginSession | None:
        row = self._session.scalars(
            select(SessionRow).where(SessionRow.token_hash == token_hash)
        ).one_or_none()
        return snapshot(row, LoginSession) if row else None

    def with_user(self, token_hash: str) -> tuple[LoginSession, User] | None:
        """The session and its person in one round trip (this runs on every request)."""
        found = self._session.execute(
            select(SessionRow, UserRow)
            .join(UserRow, UserRow.id == SessionRow.user_id)
            .where(SessionRow.token_hash == token_hash)
        ).one_or_none()
        if found is None:
            return None
        return snapshot(found[0], LoginSession), snapshot(found[1], User)

    def seen(self, session_id: str, at: datetime) -> None:
        self._session.execute(
            update(SessionRow).where(SessionRow.id == session_id).values(last_seen_at=at)
        )

    def revoke(self, session_id: str) -> None:
        self._session.execute(
            update(SessionRow)
            .where(SessionRow.id == session_id, SessionRow.revoked_at.is_(None))
            .values(revoked_at=utcnow())
        )

    def live_count(self, user_id: str, now: datetime) -> int:
        """This person's sessions that still work (signed-in browsers)."""
        return int(
            self._session.scalar(
                select(func.count())
                .select_from(SessionRow)
                .where(
                    SessionRow.user_id == user_id,
                    SessionRow.revoked_at.is_(None),
                    SessionRow.expires_at > now,
                )
            )
            or 0
        )

    def revoke_for_user(self, user_id: str, *, keep: str | None = None) -> int:
        stmt = update(SessionRow).where(
            SessionRow.user_id == user_id, SessionRow.revoked_at.is_(None)
        )
        if keep is not None:
            stmt = stmt.where(SessionRow.id != keep)
        result = self._session.execute(stmt.values(revoked_at=utcnow()))
        return int(getattr(result, "rowcount", 0) or 0)

    def data(self, session_id: str) -> dict[str, Any]:
        row = self._session.get(SessionRow, session_id)
        return dict(row.data or {}) if row else {}

    def set_data(self, session_id: str, data: dict[str, Any]) -> None:
        row = self._session.get(SessionRow, session_id)
        if row is not None:
            row.data = data
            self._session.flush()


class ApiTokenRepository:
    """Bearer tokens for the MCP server (``api_tokens``). Every query names the person."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create(
        self, user_id: str, kind: ApiTokenKind, token_hash: str, *, name: str, last4: str,
        expires_at: datetime | None = None, client_id: str | None = None, read_only: bool = False,
    ) -> ApiToken:  # fmt: skip
        row = ApiTokenRow(
            user_id=user_id,
            kind=kind,
            name=name.strip()[:100],
            token_hash=token_hash,
            last4=last4,
            expires_at=expires_at,
            client_id=client_id,
            read_only=read_only,
        )
        self._session.add(row)
        self._session.flush()
        return snapshot(row, ApiToken)

    def with_user(self, token_hash: str) -> tuple[ApiToken, User] | None:
        """The token and its person in one round trip (this runs on every MCP call)."""
        found = self._session.execute(
            select(ApiTokenRow, UserRow)
            .join(UserRow, UserRow.id == ApiTokenRow.user_id)
            .where(ApiTokenRow.token_hash == token_hash)
        ).one_or_none()
        if found is None:
            return None
        return snapshot(found[0], ApiToken), snapshot(found[1], User)

    def live(self, user_id: str, kind: ApiTokenKind, now: datetime) -> list[ApiToken]:
        """This person's tokens of one kind that still work, newest first."""
        rows = self._session.scalars(
            select(ApiTokenRow)
            .where(
                ApiTokenRow.user_id == user_id,
                ApiTokenRow.kind == kind,
                ApiTokenRow.revoked_at.is_(None),
                (ApiTokenRow.expires_at.is_(None)) | (ApiTokenRow.expires_at > now),
            )
            .order_by(ApiTokenRow.created_at.desc())
        )
        return [snapshot(row, ApiToken) for row in rows]

    def used(self, token_id: str, at: datetime) -> None:
        self._session.execute(
            update(ApiTokenRow).where(ApiTokenRow.id == token_id).values(last_used_at=at)
        )

    def revoke(self, user_id: str, token_id: str) -> ApiToken:
        """Revoke one of this person's tokens. Someone else's is reported as not found."""
        row = self._session.scalars(
            select(ApiTokenRow).where(ApiTokenRow.id == token_id, ApiTokenRow.user_id == user_id)
        ).one_or_none()
        if row is None:
            raise NotFound(f"token {token_id}")
        if row.revoked_at is None:
            row.revoked_at = utcnow()
            self._session.flush()
        return snapshot(row, ApiToken)

    def revoke_for_user(self, user_id: str) -> int:
        """Revoke every token this person has: after a password change, or a sign-out from
        everywhere."""
        result = self._session.execute(
            update(ApiTokenRow)
            .where(ApiTokenRow.user_id == user_id, ApiTokenRow.revoked_at.is_(None))
            .values(revoked_at=utcnow())
        )
        return int(getattr(result, "rowcount", 0) or 0)

    def revoke_if_live(self, token_id: str) -> bool:
        """Revoke one token, and say whether this call did it: a refresh token is used once,
        so of two requests racing with the same one, only one wins."""
        result = self._session.execute(
            update(ApiTokenRow)
            .where(ApiTokenRow.id == token_id, ApiTokenRow.revoked_at.is_(None))
            .values(revoked_at=utcnow())
        )
        return int(getattr(result, "rowcount", 0) or 0) == 1

    def revoke_client(self, user_id: str, client_id: str) -> int:
        """Disconnect one chat app from this person: every token it holds for them."""
        result = self._session.execute(
            update(ApiTokenRow)
            .where(
                ApiTokenRow.user_id == user_id,
                ApiTokenRow.client_id == client_id,
                ApiTokenRow.revoked_at.is_(None),
            )
            .values(revoked_at=utcnow())
        )
        return int(getattr(result, "rowcount", 0) or 0)


class OAuthClientRepository:
    """Chat apps registered for OAuth sign-in (``oauth_clients``)."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(
        self, client_id: str, *, name: str, redirect_uris: list[str], details: dict[str, Any],
        secret: str | None,
    ) -> OAuthClient:  # fmt: skip
        row = OAuthClientRow(
            id=client_id, name=name, redirect_uris=redirect_uris, details=details, secret=secret
        )
        self._session.add(row)
        self._session.flush()
        return snapshot(row, OAuthClient)

    def get(self, client_id: str) -> OAuthClient | None:
        row = self._session.get(OAuthClientRow, client_id)
        return None if row is None else snapshot(row, OAuthClient)

    def save_document(
        self, client_id: str, *, name: str, redirect_uris: list[str], details: dict[str, Any],
        fetched_at: datetime,
    ) -> OAuthClient:  # fmt: skip
        """Keep, or refresh, an app known by its metadata document's URL."""
        row = self._session.get(OAuthClientRow, client_id)
        if row is None:
            row = OAuthClientRow(id=client_id, secret=None)
            self._session.add(row)
        row.name, row.redirect_uris, row.details = name, redirect_uris, details
        row.fetched_at = fetched_at
        self._session.flush()
        return snapshot(row, OAuthClient)

    def set_secret(self, client_id: str, secret: str) -> None:
        self._session.execute(
            update(OAuthClientRow).where(OAuthClientRow.id == client_id).values(secret=secret)
        )

    def named(self, client_ids: list[str]) -> dict[str, str]:
        """Each client's name, for the list of connected apps."""
        if not client_ids:
            return {}
        rows = self._session.execute(
            select(OAuthClientRow.id, OAuthClientRow.name).where(OAuthClientRow.id.in_(client_ids))
        )
        return {str(row[0]): str(row[1]) for row in rows}

    def registered_since(self, at: datetime) -> int:
        return int(
            self._session.scalar(
                select(func.count())
                .select_from(OAuthClientRow)
                .where(OAuthClientRow.created_at >= at)
            )
            or 0
        )


class OAuthGrantRepository:
    """OAuth sign-ins in progress (``oauth_grants``). Rows are found by hash only."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def open(
        self, client_id: str, request_hash: str, *, redirect_uri: str, redirect_uri_explicit: bool,
        code_challenge: str, state: str | None, scopes: str, resource: str | None,
        expires_at: datetime,
    ) -> OAuthGrant:  # fmt: skip
        row = OAuthGrantRow(
            client_id=client_id, request_hash=request_hash, redirect_uri=redirect_uri,
            redirect_uri_explicit=redirect_uri_explicit, code_challenge=code_challenge,
            state=state, scopes=scopes, resource=resource, expires_at=expires_at,
        )  # fmt: skip
        self._session.add(row)
        self._session.flush()
        return snapshot(row, OAuthGrant)

    def by_request(self, request_hash: str) -> OAuthGrant | None:
        row = self._session.scalars(
            select(OAuthGrantRow).where(OAuthGrantRow.request_hash == request_hash)
        ).one_or_none()
        return None if row is None else snapshot(row, OAuthGrant)

    def by_code(self, code_hash: str) -> OAuthGrant | None:
        row = self._session.scalars(
            select(OAuthGrantRow).where(OAuthGrantRow.code_hash == code_hash)
        ).one_or_none()
        return None if row is None else snapshot(row, OAuthGrant)

    def decide(
        self, grant_id: str, *, user_id: str, code_hash: str | None, now: datetime,
        read_only: bool = False,
    ) -> bool:  # fmt: skip
        """Record the person's answer once: approved (with the code's hash, and whether only
        to read) or refused (no code, and the grant is spent). False if it was already answered
        or has expired."""
        values: dict[str, Any] = {
            "user_id": user_id, "code_hash": code_hash, "read_only": read_only
        }  # fmt: skip
        if code_hash is None:
            values["used_at"] = now
        result = self._session.execute(
            update(OAuthGrantRow)
            .where(
                OAuthGrantRow.id == grant_id,
                OAuthGrantRow.user_id.is_(None),
                OAuthGrantRow.used_at.is_(None),
                OAuthGrantRow.expires_at > now,
            )
            .values(**values)
        )
        return int(getattr(result, "rowcount", 0) or 0) == 1

    def use(self, grant_id: str, now: datetime) -> bool:
        """Spend the code; False if it was already spent (a replay)."""
        result = self._session.execute(
            update(OAuthGrantRow)
            .where(OAuthGrantRow.id == grant_id, OAuthGrantRow.used_at.is_(None))
            .values(used_at=now)
        )
        return int(getattr(result, "rowcount", 0) or 0) == 1

    def waiting(self, now: datetime, client_id: str | None = None) -> int:
        """Sign-ins not yet answered or expired: of one client, or of all."""
        query = (
            select(func.count())
            .select_from(OAuthGrantRow)
            .where(
                OAuthGrantRow.user_id.is_(None),
                OAuthGrantRow.used_at.is_(None),
                OAuthGrantRow.expires_at > now,
            )
        )
        if client_id is not None:
            query = query.where(OAuthGrantRow.client_id == client_id)
        return int(self._session.scalar(query) or 0)

    def forget_before(self, at: datetime) -> int:
        """Delete sign-ins that expired before ``at``: nothing is left to do with them."""
        result = self._session.execute(
            delete(OAuthGrantRow)
            .where(OAuthGrantRow.expires_at < at)
            .execution_options(synchronize_session=False)
        )
        return int(getattr(result, "rowcount", 0) or 0)


class AuditRepository:
    """Append-only: the roles can insert and read it, never change it."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def record(
        self,
        action: str,
        *,
        actor_user_id: str | None,
        workspace_id: str | None = None,
        target_type: str | None = None,
        target_id: str | None = None,
        note: str | None = None,
        data: dict[str, Any] | None = None,
    ) -> None:
        row_data = dict(data or {})
        request_id = structlog.contextvars.get_contextvars().get("request_id")
        if request_id and "request_id" not in row_data:
            row_data["request_id"] = str(request_id)
        self._session.add(
            AuditRow(
                action=action,
                actor_user_id=actor_user_id,
                workspace_id=workspace_id,
                target_type=target_type,
                target_id=target_id,
                note=note,
                data=row_data,
                created_at=utcnow(),
            )
        )
        self._session.flush()

    def exists(self, action: str, target_type: str, target_id: str) -> bool:
        """Whether a row with this action and target was ever written (rows outlive deletions)."""
        stmt = select(AuditRow.id).where(
            AuditRow.action == action,
            AuditRow.target_type == target_type,
            AuditRow.target_id == target_id,
        )
        return self._session.scalars(stmt.limit(1)).first() is not None

    def recent(
        self,
        *,
        workspace_id: str | None = None,
        actor_user_id: str | None = None,
        action: str | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """Newest first; every filter given must match."""
        stmt = select(AuditRow).order_by(AuditRow.created_at.desc(), AuditRow.id.desc())
        if workspace_id is not None:
            stmt = stmt.where(AuditRow.workspace_id == workspace_id)
        if actor_user_id is not None:
            stmt = stmt.where(AuditRow.actor_user_id == actor_user_id)
        if action is not None:
            stmt = stmt.where(AuditRow.action == action)
        if since is not None:
            stmt = stmt.where(AuditRow.created_at >= since)
        if until is not None:
            stmt = stmt.where(AuditRow.created_at < until)
        return [
            {
                "id": row.id,
                "at": row.created_at,
                "actor_user_id": row.actor_user_id,
                "workspace_id": row.workspace_id,
                "action": row.action,
                "target_type": row.target_type,
                "target_id": row.target_id,
                "note": row.note,
                "data": row.data,
            }
            for row in self._session.scalars(stmt.limit(limit))
        ]

    # -- the staff audit page: one filter set for the list, the total, the counts and the CSV

    def _filtered(
        self,
        *,
        q: str | None,
        actions: frozenset[str] | None,
        or_unknown: frozenset[str] | None,
        actor_user_id: str | None,
        workspace_id: str | None,
        since: datetime | None,
        until: datetime | None,
    ) -> Any:
        """``select(AuditRow, actor email, actor name, workspace name, workspace slug)`` with
        every filter given applied. ``or_unknown``: also match any action not in this set."""
        stmt = (
            select(AuditRow, UserRow.email, UserRow.name, WorkspaceRow.name, WorkspaceRow.slug)
            .outerjoin(UserRow, UserRow.id == AuditRow.actor_user_id)
            .outerjoin(WorkspaceRow, WorkspaceRow.id == AuditRow.workspace_id)
        )
        if q and q.strip():
            needle = q.strip().lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            like = f"%{needle}%"
            stmt = stmt.where(
                or_(
                    func.lower(AuditRow.action).like(like, escape="\\"),
                    func.lower(func.coalesce(AuditRow.note, "")).like(like, escape="\\"),
                    func.lower(func.coalesce(UserRow.email, "")).like(like, escape="\\"),
                    func.lower(func.coalesce(UserRow.name, "")).like(like, escape="\\"),
                    func.lower(func.coalesce(WorkspaceRow.name, "")).like(like, escape="\\"),
                )
            )
        if actions is not None:
            cond: Any = AuditRow.action.in_(sorted(actions))
            if or_unknown is not None:
                cond = or_(cond, AuditRow.action.not_in(sorted(or_unknown)))
            stmt = stmt.where(cond)
        if actor_user_id is not None:
            stmt = stmt.where(AuditRow.actor_user_id == actor_user_id)
        if workspace_id is not None:
            stmt = stmt.where(AuditRow.workspace_id == workspace_id)
        if since is not None:
            stmt = stmt.where(AuditRow.created_at >= since)
        if until is not None:
            stmt = stmt.where(AuditRow.created_at < until)  # exclusive
        return stmt

    def search(
        self,
        *,
        q: str | None = None,
        actions: frozenset[str] | None = None,
        or_unknown: frozenset[str] | None = None,
        actor_user_id: str | None = None,
        workspace_id: str | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[dict[str, Any]], int]:
        """A page of entries, newest first, and how many match in all."""
        stmt = self._filtered(
            q=q, actions=actions, or_unknown=or_unknown, actor_user_id=actor_user_id,
            workspace_id=workspace_id, since=since, until=until,
        )  # fmt: skip
        total = self._session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        page = stmt.order_by(AuditRow.created_at.desc(), AuditRow.id.desc()).offset(offset)
        rows = [
            {
                "id": row.id,
                "at": row.created_at,
                "actor_user_id": row.actor_user_id,
                "actor": email or "",
                "actor_name": name or "",
                "workspace_id": row.workspace_id,
                "workspace": ws_name or "",
                "workspace_slug": slug,
                "action": row.action,
                "target_type": row.target_type,
                "target_id": row.target_id,
                "note": row.note,
                "data": row.data,
            }
            for row, email, name, ws_name, slug in self._session.execute(page.limit(limit))
        ]
        return rows, int(total)

    def action_counts(
        self,
        *,
        q: str | None = None,
        actor_user_id: str | None = None,
        workspace_id: str | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> dict[str, int]:
        """Entries per action under the filters (the caller groups them into chips)."""
        stmt = self._filtered(
            q=q, actions=None, or_unknown=None, actor_user_id=actor_user_id,
            workspace_id=workspace_id, since=since, until=until,
        )  # fmt: skip
        sub = stmt.subquery()
        rows = self._session.execute(select(sub.c.action, func.count()).group_by(sub.c.action))
        return {action: int(n) for action, n in rows}

    def facets(self) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
        """Who has acted (id, name, email) and which customers have entries (id, name)."""
        actors = [
            {"id": uid, "name": name or "", "email": email}
            for uid, name, email in self._session.execute(
                select(UserRow.id, UserRow.name, UserRow.email)
                .where(UserRow.id.in_(select(AuditRow.actor_user_id).distinct()))
                .order_by(UserRow.name, UserRow.email)
            )
        ]
        customers = [
            {"id": wid, "name": name}
            for wid, name in self._session.execute(
                select(WorkspaceRow.id, WorkspaceRow.name)
                .where(WorkspaceRow.id.in_(select(AuditRow.workspace_id).distinct()))
                .order_by(WorkspaceRow.name)
            )
        ]
        return actors, customers


class JoinRequestRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def open(self, workspace_id: str, user_id: str) -> JoinRequest:
        """Ask to join. One open request per person and workspace."""
        row = JoinRequestRow(workspace_id=workspace_id, user_id=user_id)
        self._session.add(row)
        self._session.flush()
        return snapshot(row, JoinRequest)

    def pending_for(self, workspace_id: str, user_id: str) -> JoinRequest | None:
        stmt = select(JoinRequestRow).where(
            JoinRequestRow.workspace_id == workspace_id,
            JoinRequestRow.user_id == user_id,
            JoinRequestRow.status == JoinRequestStatus.PENDING,
        )
        row = self._session.scalars(stmt).one_or_none()
        return snapshot(row, JoinRequest) if row else None

    def get(self, request_id: str) -> JoinRequest:
        row = self._session.get(JoinRequestRow, request_id)
        if row is None:
            raise NotFound(f"join request {request_id}")
        return snapshot(row, JoinRequest)

    def pending(self, workspace_id: str) -> list[tuple[JoinRequest, User]]:
        stmt = (
            select(JoinRequestRow, UserRow)
            .join(UserRow, UserRow.id == JoinRequestRow.user_id)
            .where(
                JoinRequestRow.workspace_id == workspace_id,
                JoinRequestRow.status == JoinRequestStatus.PENDING,
            )
            .order_by(JoinRequestRow.created_at)
        )
        return [
            (snapshot(r, JoinRequest), snapshot(u, User)) for r, u in self._session.execute(stmt)
        ]

    def of_user(self, user_id: str) -> list[JoinRequest]:
        """Everything this person asked for, newest first (what they see while they wait)."""
        stmt = (
            select(JoinRequestRow)
            .where(JoinRequestRow.user_id == user_id)
            .order_by(JoinRequestRow.created_at.desc())
        )
        return [snapshot(r, JoinRequest) for r in self._session.scalars(stmt)]

    def decide(
        self, request_id: str, status: JoinRequestStatus, *, by: str, role: MembershipRole | None
    ) -> JoinRequest:
        row = self._session.get(JoinRequestRow, request_id)
        if row is None:
            raise NotFound(f"join request {request_id}")
        row.status, row.role, row.decided_by, row.decided_at = status, role, by, utcnow()
        self._session.flush()
        return snapshot(row, JoinRequest)


class NotificationRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(
        self,
        user_id: str,
        kind: NotificationKind,
        *,
        workspace_id: str | None = None,
        data: dict[str, Any] | None = None,
    ) -> Notification:
        row = NotificationRow(
            user_id=user_id, kind=kind, workspace_id=workspace_id, data=data or {}
        )
        self._session.add(row)
        self._session.flush()
        return snapshot(row, Notification)

    def upsert_unread(
        self,
        user_id: str,
        kind: NotificationKind,
        *,
        workspace_id: str | None,
        data: dict[str, Any],
        add_up: tuple[str, ...] = (),
        once: tuple[str, str] | None = None,
        quiet_since: datetime | None = None,
    ) -> bool:
        """Tell a person something without piling up lines. Returns whether anything was written.

        - an unread notice of the same kind for the same workspace is updated, not repeated: the
          counts named in ``add_up`` are added, other values replaced, and it moves to the top;
        - ``once=(key, value)``: nothing if this person ever had a notice of this kind with that
          value (one per lead, however often it is read);
        - ``quiet_since``: nothing if one of this kind, read or not, is newer than that.
        """
        rows = list(
            self._session.scalars(
                select(NotificationRow)
                .where(
                    NotificationRow.user_id == user_id,
                    NotificationRow.kind == kind,
                    NotificationRow.workspace_id == workspace_id,
                )
                .order_by(NotificationRow.created_at.desc(), NotificationRow.id.desc())
                .limit(200)
            )
        )
        if quiet_since is not None and any(r.created_at >= quiet_since for r in rows):
            return False
        if once is not None:
            key, value = once
            if any(r.data.get(key) == value for r in rows):
                return False
        else:
            unread = next((r for r in rows if r.read_at is None), None)
            if unread is not None:
                merged = dict(unread.data)
                for key, value in data.items():
                    old = merged.get(key)
                    merged[key] = (
                        old + value
                        if key in add_up and isinstance(old, int) and isinstance(value, int)
                        else value
                    )
                unread.data = merged
                unread.created_at = utcnow()
                self._session.flush()
                return True
        self.add(user_id, kind, workspace_id=workspace_id, data=data)
        return True

    def prune(self, before: datetime) -> int:
        """Delete notifications older than ``before``; returns how many."""
        result = self._session.execute(
            delete(NotificationRow).where(NotificationRow.created_at < before)
        )
        return int(result.rowcount or 0)  # type: ignore[attr-defined]

    @staticmethod
    def _in_workspace(workspace_id: str | None) -> list[Any]:
        """The filter that keeps one workspace's notices, plus the person's own (no workspace)."""
        if workspace_id is None:
            return []
        return [
            or_(
                NotificationRow.workspace_id == workspace_id,
                NotificationRow.workspace_id.is_(None),
            )
        ]

    def for_user(
        self, user_id: str, *, limit: int = 50, workspace_id: str | None = None
    ) -> list[Notification]:
        stmt = (
            select(NotificationRow)
            .where(NotificationRow.user_id == user_id, *self._in_workspace(workspace_id))
            .order_by(NotificationRow.created_at.desc(), NotificationRow.id.desc())
            .limit(limit)
        )
        return [snapshot(r, Notification) for r in self._session.scalars(stmt)]

    def unread_count(self, user_id: str, *, workspace_id: str | None = None) -> int:
        stmt = (
            select(func.count())
            .select_from(NotificationRow)
            .where(
                NotificationRow.user_id == user_id,
                NotificationRow.read_at.is_(None),
                *self._in_workspace(workspace_id),
            )
        )
        return int(self._session.scalar(stmt) or 0)

    def mark_read(self, user_id: str, notification_id: str | None = None) -> None:
        """One notification, or all of this person's when no id is given."""
        stmt = update(NotificationRow).where(
            NotificationRow.user_id == user_id, NotificationRow.read_at.is_(None)
        )
        if notification_id is not None:
            stmt = stmt.where(NotificationRow.id == notification_id)
        self._session.execute(stmt.values(read_at=utcnow()))

    def clear_join_request(self, workspace_id: str, user_id: str) -> None:
        """Read the "asks to join" notices about one person, once their request is decided."""
        for row in self._session.scalars(
            select(NotificationRow).where(
                NotificationRow.kind == NotificationKind.JOIN_REQUESTED,
                NotificationRow.workspace_id == workspace_id,
                NotificationRow.read_at.is_(None),
            )
        ):
            if row.data.get("user_id") == user_id:
                row.read_at = utcnow()
        self._session.flush()


# Cross-workspace user activity feed repository (no RLS; explicit predicates).
class ConversationRepository:
    """Conversations between people and platform staff, their messages and screenshots (0064).
    Platform tables: every query names the rows it wants; nothing here is workspace-scoped."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create(
        self,
        *,
        workspace_id: str | None,
        user_id: str | None,
        kind: ConversationKind,
        data: dict[str, Any],
        created_at: datetime | None = None,
    ) -> Conversation:
        now = created_at or utcnow()
        row = ConversationRow(
            workspace_id=workspace_id, user_id=user_id, kind=kind,
            status=ConversationStatus.WAITING, data=data, created_at=now, updated_at=now,
        )  # fmt: skip
        self._session.add(row)
        self._session.flush()
        return snapshot(row, Conversation)

    def get(self, conversation_id: str) -> Conversation | None:
        row = self._session.get(ConversationRow, conversation_id)
        return snapshot(row, Conversation) if row else None

    def get_for_user(self, conversation_id: str, user_id: str) -> Conversation | None:
        """The conversation only if it is this person's."""
        row = self._session.get(ConversationRow, conversation_id)
        return snapshot(row, Conversation) if row and row.user_id == user_id else None

    def for_user(self, user_id: str) -> list[Conversation]:
        rows = self._session.scalars(
            select(ConversationRow)
            .where(ConversationRow.user_id == user_id)
            .order_by(ConversationRow.updated_at.desc(), ConversationRow.id.desc())
        )
        return [snapshot(r, Conversation) for r in rows]

    def for_workspace(self, workspace_id: str) -> list[Conversation]:
        rows = self._session.scalars(
            select(ConversationRow)
            .where(ConversationRow.workspace_id == workspace_id)
            .order_by(ConversationRow.updated_at.desc(), ConversationRow.id.desc())
        )
        return [snapshot(r, Conversation) for r in rows]

    def listed(
        self,
        *,
        kinds: tuple[ConversationKind, ...] | None = None,
        status: ConversationStatus | None = None,
        limit: int = 200,
    ) -> list[Conversation]:
        """For the staff's board, newest activity first. With no ``status``: every open one."""
        stmt = select(ConversationRow).order_by(
            ConversationRow.updated_at.desc(), ConversationRow.id.desc()
        )
        if kinds is not None:
            stmt = stmt.where(ConversationRow.kind.in_(kinds))
        if status is not None:
            stmt = stmt.where(ConversationRow.status == status)
        else:
            stmt = stmt.where(ConversationRow.status != ConversationStatus.DONE)
        return [snapshot(r, Conversation) for r in self._session.scalars(stmt.limit(limit))]

    def has_data(self, key: str, value: str) -> bool:
        """Whether any conversation has ``data[key] == value`` (the backfill's guard)."""
        return any(r.data.get(key) == value for r in self._session.scalars(select(ConversationRow)))

    def open_for(
        self, kind: ConversationKind, *, user_id: str | None = None, workspace_id: str | None = None
    ) -> list[Conversation]:
        """Open (not done) conversations of a kind, for one person or one workspace."""
        stmt = select(ConversationRow).where(
            ConversationRow.kind == kind, ConversationRow.status != ConversationStatus.DONE
        )
        if user_id is not None:
            stmt = stmt.where(ConversationRow.user_id == user_id)
        if workspace_id is not None:
            stmt = stmt.where(ConversationRow.workspace_id == workspace_id)
        return [snapshot(r, Conversation) for r in self._session.scalars(stmt)]

    def add_message(
        self,
        conversation_id: str,
        body: str,
        *,
        from_staff: bool,
        author_user_id: str | None,
        status: ConversationStatus,
        at: datetime | None = None,
    ) -> ConversationMessage:
        """Add a message and set the conversation's status in the same step."""
        now = at or utcnow()
        row = self._row(conversation_id)
        message = ConversationMessageRow(
            conversation_id=conversation_id, author_user_id=author_user_id,
            from_staff=from_staff, body=body, created_at=now,
        )  # fmt: skip
        self._session.add(message)
        row.status, row.updated_at = status, now
        row.closed_at = row.closed_by = row.dismiss_reason = None  # a new message reopens it
        self._session.flush()
        return snapshot(message, ConversationMessage)

    def messages(self, conversation_id: str) -> list[ConversationMessage]:
        rows = self._session.scalars(
            select(ConversationMessageRow)
            .where(ConversationMessageRow.conversation_id == conversation_id)
            .order_by(ConversationMessageRow.created_at, ConversationMessageRow.id)
        )
        return [snapshot(r, ConversationMessage) for r in rows]

    def message_counts(self, conversation_ids: list[str]) -> dict[str, int]:
        if not conversation_ids:
            return {}
        rows = self._session.execute(
            select(ConversationMessageRow.conversation_id, func.count())
            .where(ConversationMessageRow.conversation_id.in_(conversation_ids))
            .group_by(ConversationMessageRow.conversation_id)
        )
        return {cid: int(n) for cid, n in rows}

    def last_message(self, conversation_id: str) -> ConversationMessage | None:
        row = self._session.scalars(
            select(ConversationMessageRow)
            .where(ConversationMessageRow.conversation_id == conversation_id)
            .order_by(ConversationMessageRow.created_at.desc(), ConversationMessageRow.id.desc())
            .limit(1)
        ).first()
        return snapshot(row, ConversationMessage) if row else None

    def close(
        self,
        conversation_id: str,
        *,
        by: str,
        reason: str | None = None,
        at: datetime | None = None,
    ) -> None:
        row = self._row(conversation_id)
        now = at or utcnow()
        row.status, row.closed_at, row.closed_by = ConversationStatus.DONE, now, by
        row.dismiss_reason = reason
        row.updated_at = now
        self._session.flush()

    def add_attachment(self, conversation_id: str, mime: str, content: bytes) -> str:
        row = ConversationAttachmentRow(conversation_id=conversation_id, mime=mime, content=content)
        self._session.add(row)
        self._session.flush()
        return row.id

    def attachment(self, conversation_id: str) -> tuple[str, bytes] | None:
        row = self._session.scalars(
            select(ConversationAttachmentRow)
            .where(ConversationAttachmentRow.conversation_id == conversation_id)
            .order_by(ConversationAttachmentRow.created_at)
            .limit(1)
        ).first()
        return (row.mime, row.content) if row else None

    def with_attachments(self, conversation_ids: list[str]) -> set[str]:
        if not conversation_ids:
            return set()
        return set(
            self._session.scalars(
                select(ConversationAttachmentRow.conversation_id).where(
                    ConversationAttachmentRow.conversation_id.in_(conversation_ids)
                )
            )
        )

    def prune_attachments(self, before: datetime) -> int:
        """Delete screenshots created before ``before`` (the conversations stay)."""
        result = self._session.execute(
            delete(ConversationAttachmentRow).where(ConversationAttachmentRow.created_at < before)
        )
        return int(getattr(result, "rowcount", 0) or 0)

    def delete_for_user(self, user_id: str) -> int:
        """An account is deleted: its conversations, messages and screenshots go too."""
        ids = list(
            self._session.scalars(
                select(ConversationRow.id).where(ConversationRow.user_id == user_id)
            )
        )
        for model in (ConversationAttachmentRow, ConversationMessageRow):
            self._session.execute(delete(model).where(model.conversation_id.in_(ids)))
        self._session.execute(delete(ConversationRow).where(ConversationRow.id.in_(ids)))
        self._session.flush()
        return len(ids)

    def _row(self, conversation_id: str) -> ConversationRow:
        row = self._session.get(ConversationRow, conversation_id)
        if row is None:
            raise NotFound(f"conversation {conversation_id}")
        return row


class UserActivityRepository:
    """Append, query, anonymize and prune rows in ``user_activity``."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def record(
        self,
        category: ActivityCategory,
        event: str,
        *,
        user_id: str | None = None,
        workspace_id: str | None = None,
        workspace_kind: WorkspaceKind | None = None,
        actor_role: str | None = None,
        channel: ActivityChannel = ActivityChannel.WEB,
        properties: Mapping[str, Any] | None = None,
        occurred_at: datetime | None = None,
    ) -> UserActivity:
        """Append one activity row with sanitized properties."""
        row = UserActivityRow(
            occurred_at=occurred_at or utcnow(),
            user_id=user_id,
            workspace_id=workspace_id,
            workspace_kind=WorkspaceKind(workspace_kind) if workspace_kind is not None else None,
            actor_role=actor_role[:30] if actor_role else None,
            category=ActivityCategory(category),
            event=str(event)[:80],
            channel=ActivityChannel(channel),
            properties=sanitize_properties(properties),
        )
        self._session.add(row)
        self._session.flush()
        return snapshot(row, UserActivity)

    def recent(
        self,
        workspace_id: str | None = None,
        user_id: str | None = None,
        kind: WorkspaceKind | None = None,
        category: ActivityCategory | None = None,
        event: str | None = None,
        channel: ActivityChannel | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
        exclude_staff: bool = False,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        """Newest first; joins user and workspace metadata when present."""
        stmt = (
            select(
                UserActivityRow,
                UserRow.email,
                UserRow.name,
                UserRow.marketing_opt_in,
                UserRow.platform_role,
                UserRow.attribution,
                WorkspaceRow.name,
                WorkspaceRow.slug,
            )
            .outerjoin(UserRow, UserRow.id == UserActivityRow.user_id)
            .outerjoin(WorkspaceRow, WorkspaceRow.id == UserActivityRow.workspace_id)
            .order_by(UserActivityRow.occurred_at.desc(), UserActivityRow.id.desc())
        )
        if workspace_id is not None:
            stmt = stmt.where(UserActivityRow.workspace_id == workspace_id)
        if user_id is not None:
            stmt = stmt.where(UserActivityRow.user_id == user_id)
        if kind is not None:
            stmt = stmt.where(UserActivityRow.workspace_kind == WorkspaceKind(kind))
        if category is not None:
            stmt = stmt.where(UserActivityRow.category == ActivityCategory(category))
        if event is not None:
            stmt = stmt.where(UserActivityRow.event == str(event))
        if channel is not None:
            stmt = stmt.where(UserActivityRow.channel == ActivityChannel(channel))
        if since is not None:
            stmt = stmt.where(UserActivityRow.occurred_at >= since)
        if until is not None:
            stmt = stmt.where(UserActivityRow.occurred_at < until)
        if exclude_staff:
            stmt = stmt.where(
                UserRow.platform_role.is_(None),
                or_(
                    UserActivityRow.actor_role.is_(None),
                    UserActivityRow.actor_role.not_in(("superadmin", "platform_admin", "staff")),
                ),
            )
        rows = self._session.execute(stmt.limit(limit)).all()
        return [
            {
                "id": activity.id,
                "occurred_at": activity.occurred_at,
                "user_id": activity.user_id,
                "workspace_id": activity.workspace_id,
                "workspace_kind": activity.workspace_kind,
                "actor_role": activity.actor_role,
                "category": activity.category,
                "event": activity.event,
                "channel": activity.channel,
                "properties": activity.properties or {},
                "user_email": user_email,
                "user_name": user_name,
                "marketing_opt_in": bool(marketing_opt_in),
                "platform_role": platform_role,
                "attribution": attribution,
                "workspace_name": workspace_name,
                "workspace_slug": workspace_slug,
            }
            for (
                activity,
                user_email,
                user_name,
                marketing_opt_in,
                platform_role,
                attribution,
                workspace_name,
                workspace_slug,
            ) in rows
        ]

    # -- the staff activity page: one filter set for the list, the total and the chip counts

    def _filtered(
        self,
        *,
        q: str | None,
        events: frozenset[str] | None,
        or_unknown: frozenset[str] | None,
        workspace_id: str | None,
        user_id: str | None,
        kind: WorkspaceKind | None,
        category: ActivityCategory | None,
        event: str | None,
        channel: ActivityChannel | None,
        since: datetime | None,
        until: datetime | None,
        exclude_staff: bool,
    ) -> Any:
        """``select(row, email, name, opt-in, role, attribution, workspace name, slug)`` with
        every filter given applied. ``or_unknown``: also match any event not in this set."""
        stmt = (
            select(
                UserActivityRow,
                UserRow.email,
                UserRow.name,
                UserRow.marketing_opt_in,
                UserRow.platform_role,
                UserRow.attribution,
                WorkspaceRow.name,
                WorkspaceRow.slug,
            )
            .outerjoin(UserRow, UserRow.id == UserActivityRow.user_id)
            .outerjoin(WorkspaceRow, WorkspaceRow.id == UserActivityRow.workspace_id)
        )
        if q and q.strip():
            needle = q.strip().lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            like = f"%{needle}%"
            stmt = stmt.where(
                or_(
                    func.lower(UserActivityRow.event).like(like, escape="\\"),
                    func.lower(func.coalesce(UserRow.email, "")).like(like, escape="\\"),
                    func.lower(func.coalesce(UserRow.name, "")).like(like, escape="\\"),
                    func.lower(func.coalesce(WorkspaceRow.name, "")).like(like, escape="\\"),
                )
            )
        if events is not None:
            cond: Any = UserActivityRow.event.in_(sorted(events))
            if or_unknown is not None:
                cond = or_(cond, UserActivityRow.event.not_in(sorted(or_unknown)))
            stmt = stmt.where(cond)
        if workspace_id is not None:
            stmt = stmt.where(UserActivityRow.workspace_id == workspace_id)
        if user_id is not None:
            stmt = stmt.where(UserActivityRow.user_id == user_id)
        if kind is not None:
            stmt = stmt.where(UserActivityRow.workspace_kind == WorkspaceKind(kind))
        if category is not None:
            stmt = stmt.where(UserActivityRow.category == ActivityCategory(category))
        if event is not None:
            stmt = stmt.where(UserActivityRow.event == str(event))
        if channel is not None:
            stmt = stmt.where(UserActivityRow.channel == ActivityChannel(channel))
        if since is not None:
            stmt = stmt.where(UserActivityRow.occurred_at >= since)
        if until is not None:
            stmt = stmt.where(UserActivityRow.occurred_at < until)
        if exclude_staff:
            stmt = stmt.where(
                UserRow.platform_role.is_(None),
                or_(
                    UserActivityRow.actor_role.is_(None),
                    UserActivityRow.actor_role.not_in(("superadmin", "platform_admin", "staff")),
                ),
            )
        return stmt

    def search(
        self,
        *,
        q: str | None = None,
        events: frozenset[str] | None = None,
        or_unknown: frozenset[str] | None = None,
        workspace_id: str | None = None,
        user_id: str | None = None,
        kind: WorkspaceKind | None = None,
        category: ActivityCategory | None = None,
        event: str | None = None,
        channel: ActivityChannel | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
        exclude_staff: bool = True,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[dict[str, Any]], int]:
        """A page of rows, newest first (same shape as ``recent``), and how many match."""
        stmt = self._filtered(
            q=q, events=events, or_unknown=or_unknown, workspace_id=workspace_id, user_id=user_id,
            kind=kind, category=category, event=event, channel=channel, since=since,
            until=until, exclude_staff=exclude_staff,
        )  # fmt: skip
        total = self._session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        page = stmt.order_by(UserActivityRow.occurred_at.desc(), UserActivityRow.id.desc())
        rows = [
            {
                "id": a.id, "occurred_at": a.occurred_at, "user_id": a.user_id,
                "workspace_id": a.workspace_id, "workspace_kind": a.workspace_kind,
                "actor_role": a.actor_role, "category": a.category, "event": a.event,
                "channel": a.channel, "properties": a.properties or {},
                "user_email": email, "user_name": name, "marketing_opt_in": bool(opt_in),
                "platform_role": role, "attribution": attribution,
                "workspace_name": ws_name, "workspace_slug": slug,
            }
            for a, email, name, opt_in, role, attribution, ws_name, slug in self._session.execute(
                page.offset(offset).limit(limit)
            )
        ]  # fmt: skip
        return rows, int(total)

    def group_counts(
        self,
        *,
        q: str | None = None,
        workspace_id: str | None = None,
        user_id: str | None = None,
        kind: WorkspaceKind | None = None,
        category: ActivityCategory | None = None,
        event: str | None = None,
        channel: ActivityChannel | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
        exclude_staff: bool = True,
    ) -> dict[str, int]:
        """Rows per event under the filters (the caller groups them into chips)."""
        sub = self._filtered(
            q=q, events=None, or_unknown=None, workspace_id=workspace_id, user_id=user_id,
            kind=kind, category=category, event=event, channel=channel, since=since,
            until=until, exclude_staff=exclude_staff,
        ).subquery()  # fmt: skip
        rows = self._session.execute(select(sub.c.event, func.count()).group_by(sub.c.event))
        return {name: int(n) for name, n in rows}

    def people_with_activity(self) -> list[dict[str, str]]:
        """Customers who have any activity (id, name, email); staff left out."""
        stmt = (
            select(UserRow.id, UserRow.name, UserRow.email)
            .where(
                UserRow.platform_role.is_(None),
                UserRow.id.in_(select(UserActivityRow.user_id).distinct()),
            )
            .order_by(UserRow.name, UserRow.email)
        )
        return [
            {"id": uid, "name": name or "", "email": email}
            for uid, name, email in self._session.execute(stmt)
        ]

    def hits(
        self, since: datetime, until: datetime
    ) -> list[tuple[datetime, str, str | None, str, str]]:
        """(time, person, workspace, event, channel) of each customer-person row in the window."""
        stmt = self._people(
            select(
                UserActivityRow.occurred_at,
                UserActivityRow.user_id,
                UserActivityRow.workspace_id,
                UserActivityRow.event,
                UserActivityRow.channel,
            ),
            None,
            False,
        ).where(UserActivityRow.occurred_at >= since, UserActivityRow.occurred_at < until)
        return [
            (at, str(uid), wid, str(ev), str(ch))
            for at, uid, wid, ev, ch in self._session.execute(stmt)
        ]

    def first_by_workspace(self, event: str) -> dict[str, datetime]:
        """When each workspace first did ``event`` (customer people only)."""
        stmt = self._people(
            select(UserActivityRow.workspace_id, func.min(UserActivityRow.occurred_at)),
            None,
            False,
        ).where(UserActivityRow.event == event, UserActivityRow.workspace_id.is_not(None))
        grouped = stmt.group_by(UserActivityRow.workspace_id)
        return {str(w): at for w, at in self._session.execute(grouped)}

    def last_by_workspace(self, until: datetime | None = None) -> dict[str, datetime]:
        """When each workspace's customer people last did anything (before ``until``)."""
        stmt = self._people(
            select(UserActivityRow.workspace_id, func.max(UserActivityRow.occurred_at)),
            None,
            False,
        ).where(UserActivityRow.workspace_id.is_not(None))
        if until is not None:
            stmt = stmt.where(UserActivityRow.occurred_at < until)
        grouped = stmt.group_by(UserActivityRow.workspace_id)
        return {str(w): at for w, at in self._session.execute(grouped)}

    def per_user(
        self,
        events: tuple[str, ...],
        *,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> dict[str, dict[str, Any]]:
        """For each person: how many times each of ``events`` happened, when they were last
        active, and when their first ``onboarding_completed`` was (in the time window)."""
        columns = [
            func.sum(case((UserActivityRow.event == name, 1), else_=0)).label(name)
            for name in events
        ]
        stmt = select(
            UserActivityRow.user_id,
            func.max(UserActivityRow.occurred_at).label("last_active_at"),
            func.min(
                case(
                    (UserActivityRow.event == "onboarding_completed", UserActivityRow.occurred_at),
                    else_=None,
                )
            ).label("onboarding_completed_at"),
            *columns,
        ).where(UserActivityRow.user_id.is_not(None))
        if since is not None:
            stmt = stmt.where(UserActivityRow.occurred_at >= since)
        if until is not None:
            stmt = stmt.where(UserActivityRow.occurred_at < until)
        out: dict[str, dict[str, Any]] = {}
        for row in self._session.execute(stmt.group_by(UserActivityRow.user_id)).mappings():
            item = dict(row)
            user_id = item.pop("user_id")
            out[user_id] = {k: (int(v or 0) if k in events else v) for k, v in item.items()}
        return out

    @staticmethod
    def _people(stmt: Any, kind: WorkspaceKind | None, marketing_only: bool) -> Any:
        """Only customer people (no staff), optionally one workspace kind or opted-in people."""
        stmt = stmt.join(UserRow, UserRow.id == UserActivityRow.user_id).where(
            UserRow.platform_role.is_(None),
            or_(
                UserActivityRow.actor_role.is_(None),
                UserActivityRow.actor_role.not_in(("superadmin", "platform_admin", "staff")),
            ),
        )
        if kind is not None:
            stmt = stmt.where(UserActivityRow.workspace_kind == WorkspaceKind(kind))
        if marketing_only:
            stmt = stmt.where(UserRow.marketing_opt_in.is_(True))
        return stmt

    def reach(
        self,
        since: datetime,
        until: datetime,
        *,
        kind: WorkspaceKind | None = None,
        marketing_only: bool = False,
    ) -> dict[str, dict[str, int]]:
        """Per event in the window: rows, distinct people and distinct workspaces. The key
        ``"*"`` holds the totals over every event (``people`` is the active people)."""
        window = (UserActivityRow.occurred_at >= since, UserActivityRow.occurred_at < until)
        cols = (
            func.count(UserActivityRow.id).label("count"),
            func.count(func.distinct(UserActivityRow.user_id)).label("people"),
            func.count(func.distinct(UserActivityRow.workspace_id)).label("workspaces"),
        )
        by_event = self._people(select(UserActivityRow.event, *cols), kind, marketing_only)
        out: dict[str, dict[str, int]] = {}
        names = ("count", "people", "workspaces")
        for event, *values in self._session.execute(
            by_event.where(*window).group_by(UserActivityRow.event)
        ).all():
            out[str(event)] = {k: int(v or 0) for k, v in zip(names, values, strict=True)}
        total = self._session.execute(
            self._people(select(*cols), kind, marketing_only).where(*window)
        ).one()  # fmt: skip
        out["*"] = {k: int(v or 0) for k, v in zip(names, total, strict=True)}
        return out

    def daily_active(
        self,
        since: datetime,
        until: datetime,
        *,
        kind: WorkspaceKind | None = None,
        marketing_only: bool = False,
    ) -> list[tuple[str, str | None, int]]:
        """(day ``YYYY-MM-DD``, workspace kind, distinct people) for each day with activity.

        Rows with no workspace kind (sign-ins, account events) are left out of the series;
        those people still count in the active-people total.
        """
        day = func.date(UserActivityRow.occurred_at)
        stmt = self._people(
            select(
                day.label("day"),
                UserActivityRow.workspace_kind,
                func.count(func.distinct(UserActivityRow.user_id)),
            ),
            kind,
            marketing_only,
        ).where(
            UserActivityRow.occurred_at >= since,
            UserActivityRow.occurred_at < until,
            UserActivityRow.workspace_kind.is_not(None),
        )
        rows = self._session.execute(stmt.group_by(day, UserActivityRow.workspace_kind)).all()
        return [
            (str(d), str(k) if k is not None else None, int(n or 0)) for d, k, n in rows
        ]  # fmt: skip

    def has_event(self, workspace_id: str, event: str) -> bool:
        """Whether ``workspace_id`` already recorded ``event``."""
        stmt = (
            select(UserActivityRow.id)
            .where(
                UserActivityRow.workspace_id == workspace_id,
                UserActivityRow.event == str(event),
            )
            .limit(1)
        )
        return self._session.scalar(stmt) is not None

    def anonymize_user(self, user_id: str) -> int:
        """Detach ``user_id`` from activity rows when an account is deleted."""
        result = self._session.execute(
            update(UserActivityRow).where(UserActivityRow.user_id == user_id).values(user_id=None)
        )
        return int(getattr(result, "rowcount", 0) or 0)

    def prune_before(self, cutoff: datetime) -> int:
        """Delete activity rows strictly older than ``cutoff``; returns how many."""
        result = self._session.execute(
            delete(UserActivityRow).where(UserActivityRow.occurred_at < cutoff)
        )
        return int(getattr(result, "rowcount", 0) or 0)


class InviteRequestRepository:
    """Requests for an invitation (platform table). Emails are stored lower-cased."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def has_open(self, email: str) -> bool:
        return (
            self._session.scalar(
                select(InviteRequestRow.id).where(
                    InviteRequestRow.email == normalise_email(email),
                    InviteRequestRow.status == InviteRequestStatus.OPEN,
                )
            )
            is not None
        )

    def add(
        self, email: str, name: str, kind: WorkspaceKind, website: str | None, note: str | None
    ) -> InviteRequest:
        row = InviteRequestRow(
            email=normalise_email(email), name=name, kind=kind, website=website, note=note
        )
        self._session.add(row)
        self._session.flush()
        return snapshot(row, InviteRequest)

    def get(self, request_id: str) -> InviteRequest:
        row = self._session.get(InviteRequestRow, request_id)
        if row is None:
            raise NotFound(f"invite request {request_id}")
        return snapshot(row, InviteRequest)

    def recent(self, status: InviteRequestStatus | None, limit: int = 200) -> list[InviteRequest]:
        stmt = select(InviteRequestRow).order_by(InviteRequestRow.created_at.desc()).limit(limit)
        if status is not None:
            stmt = stmt.where(InviteRequestRow.status == status)
        return [snapshot(r, InviteRequest) for r in self._session.scalars(stmt)]

    def decide(
        self, request_id: str, status: InviteRequestStatus, *, by: str | None, reason: str | None
    ) -> None:
        row = self._session.get(InviteRequestRow, request_id)
        if row is None:
            raise NotFound(f"invite request {request_id}")
        row.status, row.decided_by, row.decided_at = status, by, utcnow()
        row.dismiss_reason = reason
        self._session.flush()

    def delete_for_email(self, email: str) -> int:
        result = self._session.execute(
            delete(InviteRequestRow).where(InviteRequestRow.email == normalise_email(email))
        )
        return int(getattr(result, "rowcount", 0) or 0)

    def prune(self, decided_before: datetime) -> int:
        """Delete decided requests whose decision is older than ``decided_before``."""
        result = self._session.execute(
            delete(InviteRequestRow).where(
                InviteRequestRow.status != InviteRequestStatus.OPEN,
                InviteRequestRow.decided_at < decided_before,
            )
        )
        return int(getattr(result, "rowcount", 0) or 0)


class IdentityUnitOfWork:
    session: Session

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._factory = session_factory

    def __enter__(self) -> Self:
        self.session = self._factory()
        self.users = UserRepository(self.session)
        self.memberships = MembershipRepository(self.session)
        self.tokens = AuthTokenRepository(self.session)
        self.sessions = SessionRepository(self.session)
        self.api_tokens = ApiTokenRepository(self.session)
        self.oauth_clients = OAuthClientRepository(self.session)
        self.oauth_grants = OAuthGrantRepository(self.session)
        self.audit = AuditRepository(self.session)
        self.activity = UserActivityRepository(self.session)
        self.join_requests = JoinRequestRepository(self.session)
        self.invite_requests = InviteRequestRepository(self.session)
        self.notifications = NotificationRepository(self.session)
        self.conversations = ConversationRepository(self.session)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        try:
            if exc_type is not None:
                self.session.rollback()
        finally:
            self.session.close()

    def commit(self) -> None:
        self.session.commit()

    def forget_workspace(self, workspace_id: str) -> None:
        """A deleted customer's open invitations, join requests and notifications. Memberships
        stay: they are how a former member is known to need a new workspace from the staff."""
        bind_workspace(self.session, workspace_id)
        for model in (AuthTokenRow, JoinRequestRow, NotificationRow):
            self.session.execute(
                delete(model)
                .where(model.workspace_id == workspace_id)
                .execution_options(synchronize_session=False)
            )
        self.session.flush()

    def workspace_status(self, workspace_id: str) -> WorkspaceStatus | None:
        """The status of one workspace, or None if there is none, read in this transaction.

        The workspace row is behind row-level security, so the key is set first, to this one
        workspace. Used by the sign-in check so a request does not open a second transaction
        just to ask whether its workspace is closed.
        """
        bind_workspace(self.session, workspace_id)
        return self.session.scalars(
            select(WorkspaceRow.status).where(WorkspaceRow.id == workspace_id)
        ).one_or_none()

    def workspace_status_and_use(
        self, workspace_id: str
    ) -> tuple[WorkspaceStatus | None, datetime | None]:
        """The status of one workspace and when a person last used it, in one statement (each
        request's sign-in check reads both); ``(None, None)`` if there is no such workspace."""
        bind_workspace(self.session, workspace_id)
        row = self.session.execute(
            select(WorkspaceRow.status, WorkspaceRow.last_used_at).where(
                WorkspaceRow.id == workspace_id
            )
        ).one_or_none()
        return (row[0], row[1]) if row else (None, None)

    def workspace_kind(self, workspace_id: str) -> WorkspaceKind | None:
        """The kind of one workspace, or None if there is none (for the activity log)."""
        bind_workspace(self.session, workspace_id)
        return self.session.scalars(
            select(WorkspaceRow.kind).where(WorkspaceRow.id == workspace_id)
        ).one_or_none()


class IdentityUnitOfWorkFactory:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._factory = session_factory

    def __call__(self) -> IdentityUnitOfWork:
        return IdentityUnitOfWork(self._factory)
