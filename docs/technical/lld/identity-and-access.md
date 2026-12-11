---
type: reference
status: draft
owner: "@rahul-trip"
last_verified: 2026-10-27 (5f6dee4)
applies_to: Phase 6b
---

# Identity and access

**Code:** `outbound/db/identity.py`, `outbound/db/models.py` (`UserRow`, `MembershipRow`, `AuthTokenRow`, `SessionRow`, `AuditRow`), `outbound/api/auth.py`, `outbound/api/deps.py`, `outbound/domain/permissions.py`, `outbound/domain/entities.py`, `outbound/services/identity.py` · **Layer:** db → services → api · **Tests:** `tests/services/test_identity.py`, `tests/api/test_auth.py`, `tests/domain/test_permissions.py`

## Purpose

Phase 3b had one operator, one password hash, one stateless signed session. Phase 6b makes the product multi-tenant: a person can belong to several workspaces with a different role in each, needs to be invited, reset a password, and sign out of a device remotely — none of which a stateless session can do. This module is the identity layer underneath multi-tenancy: who a person is, which workspaces they belong to and as what, and how a browser proves it across requests.

## Responsibilities

- Hold people (`users`), their workspace memberships and roles, time-limited email-link tokens (invite, password reset, remove-my-data, sign-in), revocable sessions, and the audit log.
- Let the API resolve a cookie to a signed-in person and, given a requested workspace, to a `Principal` with a fixed role ([permissions](#permissions-not-roles-you-can-edit)).
- Give the platform's own staff (`PlatformRole`) a path into any workspace for support, read-only, and audited.

**Not its job:** deciding what a role may do with that identity once resolved (that's `Permission`/`can()`, used by every route — see below); isolating one workspace's *data* from another's (`db` row-level security — see [tenancy and isolation](tenancy-and-isolation.md)). Identity tables have no `workspace_id` scoping of their own because they are **platform** tables: a user row is the same row no matter which workspace is asking about it, and a membership row is how a user and a workspace are linked, not data belonging to either alone.

## Public interface

| Symbol | Kind | What it does |
|---|---|---|
| `outbound/db/identity.py::UserRepository` | repository | create, `by_email`, `set_password`, `accept_terms`, `set_status`, `set_platform_role` |
| `outbound/db/identity.py::MembershipRepository` | repository | `add`, `get`, `for_user`, `members(workspace_id)`, `set_role`, `remove` |
| `outbound/db/identity.py::AuthTokenRepository` | repository | `create`, `by_hash`, `use`, `revoke`, `revoke_open(purpose, email)`, `pending_invites` |
| `outbound/db/identity.py::SessionRepository` | repository | `create`, lookup by hash, revoke, list a user's sessions |
| `outbound/api/auth.py::session_token`, `set_session`, `clear_session` | functions | Read/write the session cookie |
| `outbound/api/auth.py::LoginThrottle` | class | In-memory per-client-address failed-attempt window |
| `outbound/api/auth.py::require_csrf_header` | dependency | Refuses any non-GET request without `X-Requested-With` |
| `outbound/api/deps.py::current_user`, `tenant`, `require`, `require_platform` | dependencies | The chain every route goes through |
| `outbound/domain/permissions.py::Permission`, `Principal`, `can()` | domain | The fixed permission model |
| `outbound/services/identity.py::IdentityService` | service | Sign-up, invite, accept, sign-in, sign-out, reset, remove-my-data — the use cases, each writing `audit_log` |

## How it works

### People, memberships and roles

```mermaid
erDiagram
    users ||--o{ memberships : "has"
    workspaces ||--o{ memberships : "has"
    users {
        string id
        string email
        string password_hash
        string status
        string platform_role
    }
    memberships {
        string workspace_id
        string user_id
        string role
    }
```

**Password rule** (`outbound/domain/passwords.py::password_problem`, owner decision 2026-12-09): the common rule people know. A new password has 8 to 128 characters with an uppercase letter, a lowercase letter, a number and a special character (any printable non-letter, non-digit; a space inside counts; Unicode letters count as upper or lower), is not on the common list or too simple, does not contain the email's local part, and on a change differs from the old one. One plain message names what is missing ("Add an uppercase letter and a number."). It applies through `IdentityService._check_password` to accept invitation, reset, change and `add_user` (so `outbound users create` and platform staff too: there is no other rule). Sign-in never checks it, so older accounts, which had a 15-character minimum, keep working. Eight is a floor, and NIST SP 800-63B-4 prefers length and breached-password checks to composition rules (R-89). The web app mirrors the limits in `web4/src/pages/public/shared.tsx` (`MIN_PASSWORD`, `MAX_PASSWORD`, `passwordChecks`), kept equal by `tests/domain/test_passwords.py`.

A `UserRow` is global — one email, one password hash, an optional `platform_role` (`admin`/`superadmin`, for platform staff only). A `MembershipRow` is the join: `(workspace_id, user_id, role)` with `role` a `MembershipRole` (`admin`/`member`). The same person can hold `admin` in one workspace and `member` in another, or no membership at all in a third. There is no workspace-level superuser outside this table — an "admin" is just a membership row with `role=admin`.

### Signing in: cookie, hash, and a revocable row

1. `POST /api/auth/login` checks the password (Argon2, via `IdentityService`), and on success calls `SessionRepository.create(user_id, token_hash, expires_at, ip=..., user_agent=...)` — the **hash** of a random token is stored, never the token.
2. `outbound/api/auth.py::set_session` sets the cookie: `httponly`, `samesite=strict`, `path=/`, and named `__Host-outbound_session` when `COOKIE_SECURE` is true (the name itself is part of the `__Host-` contract: no `Domain` attribute, `Secure`, `Path=/`). Over plain HTTP (local development) it falls back to the unprefixed `outbound_session` name, since browsers refuse a `__Host-` cookie without HTTPS.
3. Every request, `current_user` reads the cookie, hashes it the same way, and looks up the still-unexpired, unrevoked session row — so **signing out, or an admin revoking a session, takes effect on the next request**, unlike the Phase 3b signed session that could never be invalidated before its expiry.
4. Every non-GET request must also carry `X-Requested-With` (`require_csrf_header`), which a cross-site form or image tag cannot add — the CSRF defence, replacing nothing (Phase 3b had none, since there was only one operator and no browser-reachable session to forge).

### Resolving a request to a `Principal`

```mermaid
sequenceDiagram
    participant Browser
    participant API as FastAPI dependency chain
    participant DB as identity tables (no RLS)
    Browser->>API: cookie + X-Workspace-Id header
    API->>DB: current_user(): hash cookie, look up session, load user
    API->>DB: tenant(): look up membership(workspace_id, user_id)
    alt member
        API->>API: Principal(role=membership.role)
    else not a member, but platform_role and SUPERADMIN_ENABLED
        API->>DB: audit_log row: superadmin viewed workspace
        API->>API: Principal(superadmin_view=True) — READ only
    else neither
        API->>Browser: 404 (not 403: a non-member must not learn the workspace exists)
    end
    API->>API: require(permission): can(principal, permission)?
```

- `/w/{slug}` is resolved to a `workspace_id` **in the browser**, not as a server path parameter; the SPA sends it as `X-Workspace-Id` on every API call. The server only ever reasons about a `workspace_id`, never a slug.
- A superadmin who is not a member sees the workspace **read-only** (`Principal.superadmin_view=True` grants exactly `READ`, never `WORK`), and the first access in a browser session is written to `audit_log` — repeat accesses in the same session are not re-logged, to keep the log to one row per look, not one per click.
- A non-member, non-superadmin request for a workspace gets `404`, not `403`: confirming a workspace's existence to someone outside it is itself a disclosure.

### Permissions, not roles, gate every route

`outbound/domain/permissions.py` is pure domain code (no I/O): a fixed `Permission` enum, two role→permission maps (`ROLE_PERMISSIONS` for `MembershipRole`, `PLATFORM_PERMISSIONS` for `PlatformRole`), and `can(principal, permission, owner_id=None)`. Every API route — tenant or platform — declares exactly one `Permission` through `require()`/`require_platform()` in `outbound/api/deps.py`; a test (`tests/api/test_routes_declare_permission.py`) fails any tenant route that declares none, so a new endpoint cannot ship unreviewed-open.

One permission, `MAILBOXES_OWN`, is owner-checked rather than role-checked: a `member` may manage *their own* connected mailbox (`owner_id == principal.user_id`) but not another member's, while an `admin` holds the broader `MAILBOXES_MANAGE` and can manage anyone's. This is the only permission in the table with that shape — everything else is role-only.

### Invitation requests

`POST /api/invite-requests` (public, `outbound/api/routers/invite_requests.py`) lets a stranger ask for an invitation. `IdentityService.request_invite` stores an `invite_requests` row (platform table, `InviteRequestRepository` on the identity unit of work) unless the address has an account, a waiting platform invitation or an open request; the route answers 202 with no body in every case, and a filled `company_hp` stores nothing. The limit is in memory (`_invite_request_limit`: 5 a client and 3 an address in an hour); the client address is used for it and never stored or logged. A new request raises one staff alert (`StaffAlerts.alert`, key `invite_request:{id}`, no name or address) and the `invite_requested` activity event (`kind` only). Staff approve (`approve_invite_request`: the ordinary `invite_to_platform`, then the row is marked) or dismiss (reason on the row and in the audit note). Decided rows are deleted 90 days after the decision by `ActivityNotifier.prune`, and `confirm_data_removal` deletes every row for the address.

### Tokens: invite, reset, remove-my-data, sign-in

One table, `auth_tokens`, serves four `AuthTokenPurpose`s with the same shape: a purpose, the target email, a token **hash** (the email link carries the raw token; only the hash is stored), an expiry, and optional `workspace_id`/`role` (set only for an invite, so accepting it creates the right membership). `revoke_open(purpose, email)` retires every still-open token of that purpose for that address before a new one is issued, so a second "forgot password" email invalidates the first link rather than leaving two valid at once. Accepting consumes the token (`use`) rather than deleting the row, so the audit trail of "this address was invited/reset on this date" survives.

**Sign-in by emailed link** ([ADR 0050](../adr/0050-sign-in-by-an-emailed-link.md)). `request_sign_in_link` sends `{APP_BASE_URL}/sign-in-link?token=…` (15 minutes) to an active account with no platform role, and nothing to anyone else; the route answers first and does this afterwards, and a mail failure is only logged. `sign_in_with_link` checks the token and the account again, claims the token (`AuthTokenRepository.claim`, one conditional update), writes the `signed_in_by_link` audit row and opens an ordinary session. A password change or reset retires open links. Staff can help a customer's admin in from Customers → People → *Sign-in help*: `access_states` words each admin's state, `staff_resend_invitation` reuses `resend`, and `staff_send_reset` shares `_issue_reset` with `forgot` under its own per-address limit (no client limit, nothing to platform staff); both write an audit row with ids only. When no account exists for the address, both this and `forgot` call `_reinvite`: a still-open workspace invitation is sent again with a fresh link (`replace_hash`, so the old link dies) under the same limiter, the same answer and timing, an `invitation_resent_on_request` log with the invitation id only; expired or revoked invitations send nothing. `LinkRequestLimit` (in memory) allows 3 sends for an address and 10 from one client in 15 minutes, separately for sign-in links and reset links; a refused request is not counted and answers like any other.

### Bearer tokens for the MCP server

A third kind of credential, besides the cookie session and the single-use links: `api_tokens` (migration 0032) holds tokens a chat app sends as `Authorization: Bearer outbound_…` to `/mcp`. Like a session, a token belongs to a person and only its hash is stored; unlike a session, it reaches **only** `/mcp`, and only the workspaces where its person is an admin, read again on every call. Tokens are personal (made in Settings → Integrations) or issued by OAuth to a chat app a signed-in admin approved on the consent page (`/connect`; `oauth_clients`, `oauth_grants`, migration 0033). A password change or reset, a disabled account and staff signing someone out everywhere revoke a person's tokens of every kind along with their sessions. The details are in [the MCP server LLD](mcp-server.md).

### Deleting an account

`IdentityService.delete_account` serves both the person (`POST /api/auth/account/delete`, password checked) and a superadmin (`DELETE /api/admin/users/{user_id}`). It checks first (`_check_can_leave`: not the last superadmin, not the only admin of a workspace with other members, unless that workspace is already deleted), then disconnects every mailbox the person owns in any workspace (`AdminQueries.mailboxes_owned_by` finds them; the injected `disconnect_mailbox` is `MailboxService.disconnect`, so the credential is erased and a Google grant revoked), suspends workspaces where they were the only member (`_suspend_workspaces`), and finally deletes the `users` row and the address's tokens in one short transaction, repeating the checks there. Memberships, sessions, notifications and join requests go by `ON DELETE CASCADE`. The steps run in that order so a failure part-way leaves an account that can be deleted again. The audit row (`account_deleted` or `user_deleted`) holds the id and counts only. The suspended workspace keeps its data, so `NoticeService._nobody_left` reminds staff every week, without naming it, until it is deleted, restored or has a member.

The owner's tool `scripts/delete_user.py` ([runbook](../operations/runbooks/delete-a-person.md)) deletes a person and what they own: it reads `IdentityService.account_holdings` (memberships with member and admin counts, live sessions, personal tokens, connected chat apps, open invitations to the address, pending join requests) for a plan, deletes each workspace they alone belong to with `AdminService.schedule_deletion(now_=True)` (and, with `--include-shared`, a shared workspace whose only admin they are), then calls `delete_account`. It builds the services with `create_app_from_container`, as the API does. Staff targets are refused.

### Audit log

`audit_log` (platform table, no RLS) gets one row per: sign-in, sign-out, invite sent/accepted, role changed, member removed, mailbox connected/disconnected, a superadmin's first view of a workspace in a session, workspace deleted. Written in the same transaction as the action it records, through `outbound/services/identity.py`. Workspace actions that erase data, bypass a safety gate or change what or who can send are the one exception: the route calls `outbound/api/deps.py::record_audit` after the service call has committed (best-effort: a failure is logged as `audit_record_failed` and never reaches the caller). Those actions are `data_forgotten`, `lead_deleted`, `contact_suppressed`, `company_suppressed`, `suppression_added`, `country_policy_saved`, `country_policy_removed`, `workspace_settings_changed`, `policy_skipped`, `policy_skip_revoked`, `policy_holds_released`, `email_verification_skipped`, `email_verification_restored`, `consent_recorded`, `recipient_changed`, `mailbox_connected`, `mailbox_disconnected`, `mailbox_paused`, `mailbox_resumed`, `mailbox_default_set`, `mailbox_sender_changed`, `webhook_secret_rotated`, `engine_stopped` and `engine_started`. Rows carry ids, counts, enum values and field names only, plus the `channel` and (from `db/identity.py::AuditRepository.record`) the request's `request_id`, so a row can be matched to the log lines of its request; never an address, name, domain or text.

The user activity log ([ADR 0052](../adr/0052-a-user-activity-log-separate-from-the-audit-log.md)) is written by `outbound/api/deps.py::record_activity` from every mutating workspace route, and by `IdentityService` for the team, account and join-request events (`member_invited`, `invitation_resent`, `invitation_revoked`, `member_role_changed`, `member_removed`, `join_request_approved`, `join_request_rejected`, `join_code_changed`, `workspace_requested`, `join_requested`). The webhook intake records `targets_received` on the `webhook` channel with a count. `tests/api/test_audit_activity_coverage.py` fails any mutating router function that records neither log and is not in its short `EXEMPT` list.
The catalogue of events for the staff Activity insights page (label, group, feature, property labels) is `outbound/domain/activity_catalogue.py::CATALOGUE`; a test fails if an `ActivityEvent` has no entry.

## Invariants

- A session row, once revoked or expired, authenticates nothing — checked on every request, not cached.
- The workspace-closed check does not cost a transaction of its own: `IdentityService.authenticate(workspace_id=…)` reads the named workspace's status in the sign-in transaction, after the membership is known (a member, or a superadmin) and with the row-level-security key set to that one workspace (`IdentityUnitOfWork.workspace_status`, `db/session.py::bind_workspace`). `deps.py::tenant` still refuses first for a non-member, and reads the status separately only when the sign-in did not (`_workspace_status`). `deps.py::_signed_in` signs a person in once per request, however many dependencies ask.
- A `Principal`'s permissions come only from `ROLE_PERMISSIONS`/`PLATFORM_PERMISSIONS`/`superadmin_view`; there is no per-user permission override.
- A superadmin's cross-workspace view is always read-only; `can()` grants it exactly `READ`, never `WORK` or any workspace-admin permission.
- An `auth_tokens` row of a given purpose and email is revoked before a fresh one of the same purpose and email is issued.
- A non-member's request for a workspace they do not belong to, and are not viewing as superadmin, returns 404.

## Errors and failure behaviour

| Situation | Response |
|---|---|
| No session cookie, or an expired/revoked one | `401`, problem type `unauthenticated` |
| A member of no role matching the permission required | `403`, problem type `forbidden` |
| A non-member, non-superadmin workspace request | `404` (never `403` — see above) |
| 5 failed logins from one client address within 60s | `429` from `LoginThrottle`, independent of which account was tried |
| A write request missing `X-Requested-With` | `403`, `missing_header` |
| An expired or already-used invite/reset token | `410` (gone), not `404` |
| `SUPERADMIN_ENABLED=false` | Every platform-admin route behaves as if no superadmin exists; a platform admin cannot view a workspace at all |

## Transactions and concurrency

Identity writes (session creation, token use, membership changes) are ordinary short transactions through the **platform** session (no `app.workspace_id` is set, and none of these tables carry row-level security). `LoginThrottle` is in-process memory, not the database — correct for the one-API-process-behind-one-proxy deployment today, but it resets on restart and does not share state across horizontally scaled API processes; flagged in [capacity and limits](../operations/capacity-and-limits.md).

## Configuration

`SECRETS_KEYS` (wraps mailbox/vendor credentials, not sessions — session tokens are hashed, not encrypted, so there is nothing to decrypt), `APP_BASE_URL` (the host invite/reset links point to), `SUPERADMIN_ENABLED`, `TERMS_VERSION`, `COOKIE_SECURE`, `EMAIL_FROM`/`SMTP_*` (how invite/reset mail is sent — blank `SMTP_HOST` logs the message instead of sending it, used in development). See [configuration reference](../operations/configuration-reference.md).

## Observability

Audit rows (above) are the durable record; structured log events (`login_succeeded`, `login_failed`, `session_revoked`, `invite_sent`, …) carry `user_id`/`workspace_id`, never an email address or name, consistent with the project-wide logging rule.

## Security and privacy

See the [threat model](../security/threat-model.md#identity) for session fixation/CSRF/throttle analysis, and [privacy and data processing](../security/privacy-data-processing.md) for what `users`/`audit_log` hold and for how long. Passwords are Argon2id-hashed (`outbound/services/identity.py`); session and auth tokens are stored as SHA-256 hashes of a 32-byte random value.

## Tests

| File | Proves |
|---|---|
| `tests/services/test_identity.py` | Sign-up, invite/accept, reset, revoke-on-reuse, remove-my-data, each use case's audit row |
| `tests/api/test_auth.py` | Cookie attributes by `COOKIE_SECURE`, CSRF header enforcement, throttle behaviour, session revocation taking effect immediately |
| `tests/domain/test_permissions.py` | Every `Permission` is reachable from some role; `MAILBOXES_OWN` owner-vs-manage logic; superadmin grants only `READ` |
| `tests/api/test_routes_declare_permission.py` | Every tenant route declares exactly one permission |

## Known limitations

- `LoginThrottle` is per-process memory: scaling the API to more than one process weakens the throttle to "per process," not "per deployment." Not a problem at today's single-process scale.
- There is no device list UI yet for a user to see and revoke their own other sessions (the data exists in `sessions`; the screen does not).

## Planned

A self-service "your sessions" screen and SSO (OIDC) are out of scope before Phase 6 closes; tracked in the [tech-debt register](../tech-debt-and-risks.md).

## How to refresh this page

```bash
sed -n '1,60p' outbound/domain/permissions.py
sed -n '1,80p' outbound/api/auth.py
grep -n "class.*Repository" outbound/db/identity.py
uv run pytest tests/domain/test_permissions.py tests/api/test_auth.py tests/services/test_identity.py -q
```
