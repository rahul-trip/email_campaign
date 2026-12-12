---
type: reference
status: draft
owner: "@rahul-trip"
last_verified: 2026-10-27 (5f6dee4)
applies_to: Phase 6b/6c/6d
---

# API reference

Every operation the API serves: **about 147 operations on 130 paths** (up from 59 on 48 before the SaaS transformation — the growth is almost entirely the new `admin`, `mailboxes`, `team`, `usage` and `setup` routers). The machine-readable contract is `web2/openapi.json`. It is generated from the app, and it is the source the web client's types come from. Every money figure a workspace sees is AI credits: integer `*_credits_milli`/`credits_milli` fields are thousandths of a credit, plan and grant amounts are whole credits. Only the admin console's `cost_micro_usd` fields are dollars. Request and response models are summarised here; their full shape is in that document. Authentication, CSRF, errors and concurrency rules are in [API conventions](api-conventions.md), and they apply to every row below.

**This page is not yet a row-for-row enumeration of all ~147 operations** — the tables below cover every router that existed before Phase 6 in full, and give the new routers' real paths (verified against `outbound/api/routers/*.py`) without yet writing out each one's request/response models and error codes to the same depth. Treat `web2/openapi.json` as authoritative for anything not detailed here; closing this gap is tracked as [R-28](../tech-debt-and-risks.md#r-28--p2--documentation-the-api-reference-has-not-caught-up-with-the-new-routers) rather than left unstated.

**Auth column:**

- **open:** no login;
- **login:** the session cookie (now a real account, not the one shared operator — [identity and access](../lld/identity-and-access.md));
- **login + CSRF:** the session cookie, plus `X-Requested-With` on writes;
- **permission** (new): which `Permission` the route declares via `require()`/`require_platform()` — see [identity and access](../lld/identity-and-access.md#permissions-not-roles-gate-every-route);
- **HMAC:** a signed request, see [webhook integration](webhook-integration.md). The webhook is now per workspace (`/api/intake/webhook/{workspace_id}`), not one platform-wide secret.

**Common errors** apply to every authenticated operation and are not repeated in the rows:

- `401 unauthenticated`;
- `403 missing_header` on writes;
- `422 validation_failed` for a malformed body;
- `404 not_found` for an id that does not exist in this workspace;
- `500 internal_error`.

The "Errors" column lists only the ones specific to that operation.

## Auth

Real accounts and revocable sessions ([ADR 0026](../adr/0026-revocable-sessions-and-fixed-permission-model.md)), not the single operator password. `LoginIn {password}` is now `{email, password}`.

| Method and path | Auth | Request | Response | Errors | Calls |
|---|---|---|---|---|---|
| `POST /api/auth/login` | CSRF | `LoginIn {email, password}` | 200 `Me`; sets the session cookie | 401 `bad_credentials`, 429 `too_many_attempts` | `IdentityService` |
| `POST /api/auth/logout` | CSRF | — | 204; clears the cookie and revokes the session | — | `IdentityService` |
| `POST /api/auth/logout-others` | login + CSRF | — | 204; revokes every other session for this user | — | `IdentityService` |
| `GET /api/auth/me` | login | — | 200 `Me` (memberships, platform role) | 401 when signed out | — |
| `POST /api/auth/password/forgot` | CSRF | `{email}` | 202 `{detail}` always (never reveals whether the address exists). At most 3 links for an address and 10 from one client in 15 minutes; over that nothing is sent and the answer is the same | — | `IdentityService.forgot` |
| `POST /api/auth/sign-in-link` | CSRF | `{email}` | 202 `{detail}` always. Emails `{APP_BASE_URL}/sign-in-link?token=…` (15 minutes, single use, earlier links retired) to an active account that is not platform staff's; the same limit as above, counted apart. Looked up and sent after the answer | — | `IdentityService.request_sign_in_link` |
| `POST /api/auth/sign-in-link/use` | CSRF | `{token}` | 200 `Me`; sets the session cookie; audit `signed_in_by_link`. Only this POST uses the token | 400 `link_invalid` (expired, used, retired, unknown, or the account is now disabled or staff) | `IdentityService.sign_in_with_link` |
| `POST /api/auth/password/reset` | CSRF | `{token, password}` | 200 `Me` | 410 expired/used token | `IdentityService` |
| `GET /api/auth/password/reset/{token}` | public, rate-limited (20 per token and 60 per client in 15 minutes; then 429 `too_many_attempts`) | — | 200 `ResetCheckOut {valid}`: whether the link can still be used, without using it; a bare yes or no that names no account, the same shape and one token lookup for a real or made-up token | 429 | `IdentityService.reset_link_usable` |
| `POST /api/auth/account/delete` | login + CSRF | `{password}` | 204, session cleared | 400 wrong password; 409 `last_admin`, `last_superadmin` | `IdentityService.delete_account` |
| `POST /api/auth/password/change` | login + CSRF | `{current_password, new_password}` | 204 | 401 wrong current password | `IdentityService` |
| `GET /api/auth/invitations/{token}` | open | — | 200 (workspace name, role, inviter) | 410 expired/used/revoked | `IdentityService` |
| `POST /api/auth/invitations/{token}/accept` | CSRF | `{name?, password}` | 200 `Me` | 410 expired/used/revoked | `IdentityService` |
| `POST /api/invite-requests` | open + CSRF | `{email, name, kind, website?, note?, company_hp?}` | 202, empty body, whatever happened (stored, repeat, known address, or `company_hp` filled) | 422 `invalid_field` with `field`; 429 (5 per client, 3 per address an hour, in memory; the client address is never stored) | `IdentityService.request_invite` |
| `POST /api/auth/remove-my-data` | login + CSRF | — | 204; emails a confirmation link | — | `IdentityService` |
| `POST /api/auth/remove-my-data/confirm` | CSRF | `{token}` | 204 | 410 expired/used | `IdentityService` |

## Conversations and feedback
People talk to the platform staff; see [conversations](../lld/conversations.md). Message text is never logged.

| Method and path | Permission | Body | Answer | Errors |
|---|---|---|---|---|
| `POST /api/feedback` | `SETTINGS_READ` + `X-Workspace-Id` | `{chip?, text?, page, context{app_version?, browser?, viewport?, errors[{request_id, status}] (10)}, screenshot? (data URL, webp/jpeg/png), highlight?{x,y,w,h in 0..1}}` | 201 `{id}`; the text is the first message | 422 `feedback_empty` (no chip, no text and no screenshot), `bad_screenshot`; 413 `screenshot_too_big` (over 1.5 MB); 429 `too_many_messages` (10 in 10 minutes per person, in memory) |
| `POST /api/requests` | `LEADS_READ` + `X-Workspace-Id` | `{kind: credits\|more_time\|question, text?, credits?}` | 201 `{id}` | 422 (`question` needs text; `credits` needs an amount or a note); 409 `already_waiting` with `conversation_id` (credits or more time, while the same person has one of that kind waiting in that workspace); 429 |
| `GET /api/me/conversations` | signed in | — | `[ConversationItemOut]` (as the board's items, with `kind`, `status`, `created_at` and, for credits, `credits`), the person's own, across workspaces | — |
| `GET /api/me/conversations/{id}` | signed in | — | `ConversationOut` with `messages` | 404 unless theirs |
| `POST /api/me/conversations/{id}/messages` | signed in | `{body}` (4000) | `ConversationOut`; status back to `waiting`; one staff alert | 404 unless theirs; 429 |

`POST /api/usage/request-credits` and `POST /api/me/workspace-request` answer as before and also make the matching conversation; a staff grant or approval/dismissal through their old admin routes closes it.

## Team

| Method and path | Auth | Permission | Calls |
|---|---|---|---|
| `GET /api/team` | login | `TEAM_READ` | Members, roles, pending invitations |
| `POST /api/team/invitations` | login + CSRF | `TEAM_MANAGE` | `IdentityService.invite` |
| `POST /api/team/invitations/{invitation_id}/resend` | login + CSRF | `TEAM_MANAGE` | Revokes the old token, issues a new one |
| `DELETE /api/team/invitations/{invitation_id}` | login + CSRF | `TEAM_MANAGE` | Revokes a pending invitation |
| `PATCH /api/team/members/{user_id}` | login + CSRF | `TEAM_MANAGE` | Change a member's role |
| `DELETE /api/team/members/{user_id}` | login + CSRF | `TEAM_MANAGE` | Remove a member (refused if they are the last admin) |

## Mailboxes

See [mailboxes and OAuth](../lld/mailboxes-and-oauth.md).

| Method and path | Auth | Permission | Calls |
|---|---|---|---|
| `GET /api/mailboxes` | login | `SETTINGS_READ` | List this workspace's connected mailboxes |
| `POST /api/mailboxes/oauth/start` | login + CSRF | `MAILBOXES_OWN` | Begins the Microsoft/Google PKCE flow, returns the authorize URL |
| `POST /api/mailboxes/oauth/finish` | login + CSRF | `MAILBOXES_OWN` | Exchanges the authorization code, stores the sealed tokens |
| `POST /api/mailboxes/imap` | login + CSRF | `MAILBOXES_OWN` | Connects an IMAP account (host, address, app password); tested before saving |
| `POST /api/mailboxes/{mailbox_id}/test` | login + CSRF | `MAILBOXES_OWN`/`MANAGE` (own vs. any) | Re-checks the connection and DNS |
| `POST /api/mailboxes/{mailbox_id}/pause`, `/resume` | login + CSRF | `MAILBOXES_OWN`/`MANAGE` | Stops/resumes delivery through it |
| `PUT /api/mailboxes/{mailbox_id}/sender` | login + CSRF | `MAILBOXES_OWN`/`MANAGE` | The sender identity (name, title, greeting, voice examples) used when drafting from it |
| `DELETE /api/mailboxes/{mailbox_id}` | login + CSRF | `MAILBOXES_OWN`/`MANAGE` | Disconnects it; the stored credential is deleted |

## Usage and setup

| Method and path | Auth | Permission | Calls |
|---|---|---|---|
| `GET /api/usage` | login | `SETTINGS_READ` | `UsageOut`: the plan, `credits {monthly, granted, allowance, used_milli, remaining_milli}` (AI credits; `_milli` in thousandths), grants, waiting work, access, and `breakdown: list[CreditGroupOut {group: reached|researched|per_call, credits_milli, leads}]`, where this period's credits went, adding up to `used_milli`, and `lead_price {researched, reached, total}` in whole credits (decision 112: the one place the flat price is read from; web4 and the MCP wording use it) (ADR 0045; [plans, credits and admin](../lld/plans-credits-and-admin.md)) |
| `POST /api/usage/request-credits` | login + CSRF | `SETTINGS_WRITE` | `RequestCreditsIn {amount?, note}` (AI credits wanted; one of the two required). Sends a notice to platform staff |
| `POST /api/companies/resume`, `/api/companies/{company_id}/resume`, `/api/targets/resume` | login + CSRF | `LEADS_WRITE` | Retries work that was waiting on credit |
| `GET /api/setup` | login | `SETTINGS_READ` | What a new workspace still has to do (onboarding checklist). A job seeker's answer also has `track` (`engineering`\|`corporate`); a seller's has no such field |

## Job seekers (phase 6j)

A seller's workspace gets `409` or `404` here.

| Method and path | Auth | Permission | Calls |
|---|---|---|---|
| `GET /api/candidate/sources` | login | `SETTINGS_READ` | `sources[] {id, kind, url, filename, characters, facts, read_at, error, counted, glance}` (`glance` is `CandidateSourceOut.glance`: for a résumé, `{name, role, employer, years, skills}` read by code; `CandidateSourceOut.about` is a website source's one-line description, read from its own page, `domain/resume_glance.py::glance`, else null), `counted`, `counted_kinds`, `needed` (2), `ready`, `limits`, `suggested_links[] {kind: github\|website\|linkedin, url, label}` (links read from the résumé, not yet added; the stored links stay out of `facts`) |
| `POST /api/setup/reopen` | login + CSRF | `PROFILE_WRITE` | Any workspace kind: "Set up again". Sets the workspace setting `setup_reopened` (`services/setup.py::SetupService.set_reopened`) so the five guided steps open from step 1; deletes nothing. `GET /api/setup` then answers `reopened: true`. Activity `setup_reopened` (no properties) |
| `PUT /api/setup/reopen` | login + CSRF | `PROFILE_WRITE` | `ReopenModeIn {mode: keep\|fresh}` → `SetupOut` with `reopen_mode`; 409 `not_reopened` when setup is not open again. `keep` (the default after a reopen): steps open filled from what is saved and a blank answer never replaces a saved one (`domain/profile_versions.py::keep_filled`, in `update_sender_profile` and `update_campaign`); `fresh`: steps open blank and saves replace. Deletes nothing either way |
| `POST /api/setup/reopen/finish` | login + CSRF | `PROFILE_WRITE` | Clears `setup_reopened` when the person finishes step 5, or chooses **Skip setup** on the choice screen or in the top bar |
| `GET /api/setup/profile-draft` | login | `PROFILE_WRITE` | Job seekers only (409 `not_job_seeker`): the latest profile draft within 24 hours, `{fields, drafted_at, sources_signature}`; 204 (no body) when there is none, the usual first-visit answer and not an error. `sources_signature` = the usable sources' `"<id>:<read_at>"`, sorted, joined by `\|` |
| `GET /api/setup/findings` | login | `PROFILE_WRITE` | Job seekers only (409 `not_job_seeker`): What we found, from the latest draft: `fields[] {key, status (agrees\|single\|choose\|missing), options[] {value, sources[] {label, quote}}}`, `counts {ready, choose, missing}`, `drafted_at`, `sources_signature`; 204 when there is no recent draft with findings |
| `POST /api/setup/findings/fill` | login + CSRF | `PROFILE_WRITE` | `{choices, include}` (a choice is an option's number or a value; unlisted choices take option 0; `include: false` leaves a field out) returns `{fields}`, the Your profile form's values. Saves and confirms nothing. 409 `no_findings` when there is nothing to fill from |
| `GET /api/setup/quick-answers` | login | `PROFILE_WRITE` | Job seekers only (404 for a seller): the one-tap answers (years, kind of company, what to avoid) for the saved track; needs no kept draft, reads and saves nothing (`routers/setup.py::quick_answers`) |
| `GET /api/setup/suggestions` | login | `PROFILE_WRITE` | Job seekers only (404 for a seller): every onboarding field with what to suggest, from the latest draft, the sources it read and what is saved, plus the saved `track`. A corporate track also offers Indian cities among the places. `sources[]`, `drafted_at`, `sources_signature`, `sections[] {key (you\|work\|search), label, fields[] {key, label, required, kind (text\|list\|choice), options[] {value, label} (choice), suggestions[] {value, sources[] {kind, label, quote}, reason, group}, missing, current, quick_answers[] {value, label, group}, allow_other}}`. A found value carries its verified quote; a worked-out one (places from where you live, titles to write to, company size from past employers) carries a `reason`; `missing` is true when there is nothing to suggest and nothing saved, with one-tap `quick_answers` (notice period, overlap hours, years, kind of company, what to avoid). A list field's suggestion is one item; a scalar's are alternatives, best first. `group` (roles only): current \| same \| related \| resume. Employer grades (e.g. "Associate Manager") are never suggested as roles; links are only the person's own profile and site addresses. Saves nothing and asks no model. 204 when there is no recent draft |
| `GET /api/setup/regions-for?location=` | login | `PROFILE_WRITE` | Job seekers only (404 for a seller): places to look worked out from where the person lives, `RegionsForOut {location, suggestions[]}` with values from the regions field's options (e.g. a city in India → India, Remote). Reads and saves nothing |
| `PUT /api/candidate/sources/{kind}` | login + CSRF | `PROFILE_WRITE` | `{url}` for website, github, linkedin; websites and GitHub accounts are added, the same link is read again |
| `POST /api/candidate/sources/{kind}/upload` | login + CSRF | `PROFILE_WRITE` | A file for resume, linkedin or document, up to 5 MB |
| `DELETE /api/candidate/sources/id/{source_id}`, `/api/candidate/sources/{kind}` | login + CSRF | `PROFILE_WRITE` | Removes one, or all of a kind |
| `POST /api/companies/{company_id}/open-roles` | login + CSRF | `LEADS_WRITE` | Reads the job board again; `409` with a plain reason when it cannot |
| `GET /api/companies/{company_id}/proof-page` | login | `REVIEW_READ` | The company's page: `content`, `state`, `live`, `address`, `views`, `can_restore`, `limits` |
| `GET /api/companies/{company_id}/proof-page/choices` | login | `REVIEW_READ` | The person's confirmed achievements to add, cut to the limits |
| `PUT /api/companies/{company_id}/proof-page` | login + CSRF | `REVIEW_WRITE` | Edits, adds, removes and reorders parts, or `{restore: true}`; a live page changes at once. `422 {code: invalid_page, field, detail}` (`field: private_term` when a live page would say a private term), `409` for a stale `row_version`; `warnings[]` name statements the profile does not give |
| `GET /p/{workspace_slug}/{token}` | none | — | The public page as HTML, or the same `404` for everything else |

`GET /api/companies` takes `matching_roles=true`; `CompanyOut.matching_roles` and `ReviewItemOut.best_role` are left out when there is nothing to say. It also takes `outcome=replied|interview|not_here|no|meeting|not_now|any|none` (`none`: contacted, nothing recorded); `outcome` on a company is left out when there is none; `outcomes {contacted, waiting, replied, no, ...}` on `GET /api/reports/quality` carries the kind's own two more (interview and not_here for a job seeker, meeting and not_now for a seller) and is left out for a seller who has recorded no outcome yet.

## Integrations

| Method and path | Auth | Permission | Calls |
|---|---|---|---|
| `GET /api/integrations/webhook` | login | `INTEGRATIONS_MANAGE` | This workspace's intake webhook URL and whether a secret is set |
| `POST /api/integrations/webhook/rotate` | login + CSRF | `INTEGRATIONS_MANAGE` | Issues a new webhook secret, invalidating the old one |
| `GET /api/integrations/mcp` | login | `INTEGRATIONS_MANAGE` | The MCP server's address, whether it is on, whether OAuth sign-in is on (`oauth`), the signed-in person's live personal tokens (never the token itself) and the chat apps signed in as them (`apps`: `client_id`, `name`, `connected_at`, `last_used_at`) |
| `POST /api/integrations/mcp/tokens` | login + CSRF | `INTEGRATIONS_MANAGE` | Makes a personal token (`name`, `expires_in_days` 1–365 or none, `read_only`), returned this once; at most 20 live per person. Tokens and apps in `McpOut` carry `read_only` |
| `DELETE /api/integrations/mcp/tokens/{token_id}` | login + CSRF | `INTEGRATIONS_MANAGE` | Revokes one of the person's own tokens; someone else's is `404` |
| `DELETE /api/integrations/mcp/apps/{client_id}` | login + CSRF | `INTEGRATIONS_MANAGE` | Disconnects a chat app: every token it holds for the person; `404` if it holds none |
| `POST /api/activity/nudge` | login + CSRF | `SETTINGS_READ` | `NudgeClickIn {source}` → `204`. A click on a suggestion to connect a chat app (`routers/activity.py::nudge_clicked`). `source` is one of `domain/activity.py::NudgeSource` (`desk_card`, `network_hint`, `account_menu`, `settings_tab`, `onboarding`); anything else, or any other field, is `422`. Activity `nudge_clicked` with the one property `source`, best-effort; a superadmin looking in is not recorded |

## Engine

| Method and path | Auth | Permission | Answer |
|---|---|---|---|
| `GET /api/engine` | login | `RUNS_READ` | `EngineOut {running, stopped_by (workspace, platform or null), stopped_at}` |
| `POST /api/engine/stop` | login + CSRF | `SETTINGS_WRITE` (admins) | `EngineOut`; stopping a stopped engine changes nothing |
| `POST /api/engine/start` | login + CSRF | `SETTINGS_WRITE` (admins) | `EngineOut`; 409 `engine_stopped_by_platform` while the staff hold it |
| `POST /api/admin/customers/{workspace_id}/engine` | login + CSRF | `ADMIN_WRITE` | `EngineIn {running, note}` → `CustomerDetailOut` (`row.engine_stop`); audited |
| `POST /api/admin/customers/{workspace_id}/reopen-setup` | login + CSRF | `ADMIN_WRITE` | `{note}` → `CustomerDetailOut`; sets the workspace's `setup_reopened` setting (as Settings → Set up again does); deletes nothing; audited as `setup_reopened` |
| `POST /api/admin/customers/{workspace_id}/empty-leads` | login + CSRF | `ADMIN_WRITE` | `EmptyLeadsIn {confirm, note}` → `EmptyLeadsOut {removed, companies}`. Deletes every lead and what was found for it (`ErasureRepository.purge_leads`: people, addresses, messages, LinkedIn messages, notes, consents, imports, discovery candidates, runs, lead events, replies tied to a lead; vendor calls lose their links and answers). Keeps the profile and versions, campaigns, sources, mailboxes, suppressions, country policies, credits, lead charges and the audit log. 422 `confirm_mismatch` unless `confirm` is the slug; 409 `engine_running` unless the workspace's automatic work is stopped; 409 `run_active` while a run is queued or running (checked again inside the purge's transaction). Before the purge: everything found is shared to the directory (ADR 0056), and every opted-out person is suppressed by address and LinkedIn profile (`services/admin.py::keep_opt_outs`). Vendor calls about a lead or person lose their answer and links; calls about neither keep their answer. Audited `leads_emptied` before the purge (`leads_empty_failed` if it then fails); staff only, no customer route |
| `PUT /api/admin/customers/{workspace_id}/country-rules` | login + CSRF | `ADMIN_WRITE` | `CountryRulesIn {choice: on, off or null, note}` → `CustomerDetailOut` (`row.country_rules`); audited. Null follows `country_rules_enabled` in `PATCH /api/admin/settings` (off by default). `GET /api/settings/workspace` says `country_rules`: `on`, `off_by_workspace` or `off_by_platform` |
| `PUT /api/admin/customers/{workspace_id}/review-limit` | login + CSRF | `ADMIN_WRITE` | `ReviewLimitIn {limit 1–500, note}` → `CustomerDetailOut` (`row.review_limit`); writes the workspace's own `auto_discovery_review_limit`; audited |

## MCP server

`/mcp` speaks the Model Context Protocol (Streamable HTTP, JSON answers; `POST` for calls, `GET` and `DELETE` with an `Mcp-Session-Id` for sessions, [ADR 0039](../adr/0039-mcp-sessions-so-apps-refetch-tools.md)) with `Authorization: Bearer outbound_…`. It is not under `/api`: no cookie, no CSRF header, no `X-Workspace-Id`. A missing or bad token gets `401` with a `WWW-Authenticate` header naming `/.well-known/oauth-protected-resource/mcp`. Tools take an optional `workspace` (slug or id) and act only in a workspace where the token's person is an admin; every tool and argument is in the generated [MCP reference](mcp-reference.md); ten tools are also shown as an MCP Apps card, and seven starters are offered as MCP prompts (`prompts/list`) (`ui://outbound/app.html`, `text/html;profile=mcp-app`), and the design in [the MCP server LLD](../lld/mcp-server.md). Six tools change something (`add_targets`, `retry_lead`, `mark_linkedin_sent` with permission `LEADS_WRITE`; `update_sender_profile` with `PROFILE_WRITE`; `update_campaign` and `create_campaign` with `CAMPAIGNS_WRITE`); a refusal is a tool result with `isError: true` and a sentence for the person.

**OAuth 2.1** (when `APP_BASE_URL` is https or loopback), served by the MCP SDK; a `client_id` may also be the https URL of a Client ID Metadata Document (no registration): `GET /.well-known/oauth-authorization-server` (metadata), `POST /register` (dynamic client registration, RFC 7591; scopes `outbound` and `outbound:read`), `GET /authorize` (code with PKCE S256; redirects to `/connect?request=…`, or back with `temporarily_unavailable` while 20 sign-ins of that app or 500 in all wait), `POST /token` (`authorization_code` or `refresh_token`; access token 3600 s, refresh token 30 days, replaced on use), `POST /revoke` (RFC 7009; the SDK's form needs `client_secret`, empty for a public client). Errors are the OAuth ones (`invalid_grant`, `invalid_client`, `invalid_redirect_uri`, `invalid_client_metadata`).

The consent page's API acts on the signed-in person's own account (no workspace, no permission; listed as open in `tests/api/test_permissions.py`):

| Method and path | Auth | Body | Answer | Errors |
|---|---|---|---|---|
| `GET /api/oauth/sign-ins/{request_id}` | login | — | `SignInOut {client_name, redirect_host, workspaces: [{slug, name}], read_only_requested}` (the person's admin workspaces; whether the app asked only to read) | 410 `sign_in_expired` (unknown, expired or answered); 404 `oauth_off` |
| `POST /api/oauth/sign-ins/{request_id}` | login + CSRF | `SignInAnswerIn {approve, read_only}` | `SignInDoneOut {redirect_url}`: the app's address with `code` and `state`, or `error=access_denied` | 403 `not_an_admin`; 410 `sign_in_expired`; 404 `oauth_off` |

## Platform admin

Behind `require_platform`, never a workspace permission — see [identity and access](../lld/identity-and-access.md) and [plans, credits and admin](../lld/plans-credits-and-admin.md). Selected paths (the full set is in `outbound/api/routers/admin.py`, 45 operations):

| Method and path | Permission | Purpose |
|---|---|---|
| `GET /api/admin/invite-requests?status=open` | `ADMIN_READ` | Requests for an invitation, newest first: `{id, email, name, kind, website, note, status, dismiss_reason, created_at, decided_at, already_user, already_invited}`; `status` open, approved, dismissed, or empty for all |
| `POST /api/admin/invite-requests/{id}/approve` | `ADMIN_WRITE` | 204; sends the normal platform invitation (no workspace) and marks the request approved; 409 `already_member` when the address has an account, 409 `already_decided`; audited as `invite_request_approved` |
| `POST /api/admin/invite-requests/{id}/dismiss` | `ADMIN_WRITE` | `{reason?}` (300); 204; sends nothing; the reason is kept on the row and in the audit note (`invite_request_dismissed`) |
| `GET /api/admin/board?filter=all\|people\|requests\|feedback\|platform&status=waiting\|answered\|done` | `ADMIN_READ` | One list for the notice board, newest activity first: `[{type: conversation\|issue\|invite, id, kind, title, workspace_id, workspace_name, status, created_at, updated_at, age_seconds, advice?, count?, has_screenshot, messages, credits?}]`. `people` is everything a person made (all conversations plus invite requests); `platform` is system issues only. No `status`: what is open (conversations not `done`, open issues, open invite requests); `status=done` lists closed conversations; issues and invites show only with no status (invites also with `waiting`). `requests` is credits, more time, new workspace, question and invite requests |
| `GET /api/admin/board/counts` | `ADMIN_READ` | `{people_waiting, platform_open}`: conversations waiting on staff plus open invite requests; open platform issues |
| `GET /api/admin/customers/{workspace_id}/conversations` | `ADMIN_READ` | One customer's conversations, all statuses, newest activity first, the board's item shape |
| `GET /api/admin/conversations/{id}` | `ADMIN_READ` | `AdminConversationOut`: the thread (`messages[{id, from_staff, body, created_at}]`), `person` (email), `workspace_slug`, `data` (the context), `screenshot_url`, `closed_at/by`, `dismiss_reason` |
| `GET /api/admin/conversations/{id}/screenshot` | `ADMIN_READ` | The image bytes with their content type, `no-store`; 404 `no_screenshot` |
| `POST /api/admin/conversations/{id}/reply` | `ADMIN_WRITE` | `{body}` (4000); status becomes `answered`; the person gets a bell notice (`staff_reply`) and an email without the text; audited as `conversation_replied` |
| `POST /api/admin/conversations/{id}/done`, `/dismiss` | `ADMIN_WRITE` | `{reason?}` (500) for dismiss; status `done`; audited as `conversation_done`, `conversation_dismissed` (a dismissed workspace request is also answered in the audit log) |
| `POST /api/admin/conversations/{id}/grant-credits` | `ADMIN_WRITE` | `{amount}`; `AdminService.grant` (its own `credits_granted` audit), posts "We added N AI credits", status `answered`, tells the person; audited as `conversation_action`; 409 `no_workspace` |
| `POST /api/admin/conversations/{id}/extend` | `ADMIN_WRITE` | `{until}`; `AdminService.extend_access`, posts a message, same notices; 409 `no_workspace` |
| `POST /api/admin/conversations/{id}/approve-workspace` | `ADMIN_WRITE` | optional `{name?, website?, kind?}` (the request's own values are the default); `IdentityService.approve_workspace_request`, posts a message, status `done`; 409 `not_a_workspace_request` |
| `GET /api/admin/notice-board` | `ADMIN_READ` | Open internal issues, newest first: `NoticeOut {id, kind, title, advice, model, step, count, first_at, last_at}` (`title` and `advice` in plain words; never prompt or reply text) |
| `POST /api/admin/notice-board/{id}/dismiss` | `ADMIN_WRITE` | 204; audited as `platform_issue_dismissed`. A new event of the same kind, model and step shows it again with a fresh count |
| `GET /api/admin/overview`, `/customers` | `ADMIN_READ` | Platform-wide figures (with `worker`: `alive`, `last_beat_at`, `threads`, `busy`, `overdue_ticks` as the worker last reported, and `queued` and `oldest_queued_seconds` read live); the customer list |
| `GET /api/admin/customers/{workspace_id}` | `ADMIN_READ` | One customer's detail: plan, quota, members, mailboxes |
| `GET /api/admin/customers/{workspace_id}/progress` | `ADMIN_READ` | `CustomerProgressOut`: how a new customer is getting on, counts and times only (setup done/total, first run, discovery candidates, leads, emails in review and approved, last active, AI credits left, playbook `stage` `day0`/`day1`/`day3`/`day5`); never a lead's content or a person's name |
| `PATCH /api/admin/customers/{workspace_id}/plan`, `/status` | `ADMIN_WRITE` | Change a customer's plan or `WorkspaceStatus` |
| `POST /api/admin/customers/{workspace_id}/access` | `ADMIN_WRITE` | Set `access_until` |
| `PUT /api/admin/customers/{workspace_id}/overrides` | `ADMIN_WRITE` | Replace a customer's active `Override`s |
| `POST /api/admin/customers/{workspace_id}/grants`, `DELETE .../grants/{grant_id}` | `ADMIN_WRITE` | Issue or revoke a `Grant`: `GrantIn {amount (AI credits), expires_at?, note, resume_now}` |
| `POST /api/admin/customers/{workspace_id}/resume` | `ADMIN_WRITE` | Release leads waiting on credit |
| `PATCH /api/admin/customers/{workspace_id}/members/{user_id}`, `DELETE .../members/{user_id}` | `ADMIN_WRITE` | Platform-side team management |
| `GET /api/admin/customers/{workspace_id}/access-states` | `ADMIN_READ` | Each admin as an account or an unaccepted invitation, in words |
| `POST /api/admin/customers/{workspace_id}/invitations/{invitation_id}/resend` | `ADMIN_WRITE` | Send an unaccepted invitation again with a fresh link; audited, no address in the audit data |
| `POST /api/admin/customers/{workspace_id}/members/{user_id}/password-reset` | `ADMIN_WRITE` | Email a member a reset link (3 per address per 15 minutes, never platform staff); audited |
| `POST /api/admin/customers/{workspace_id}/mailboxes/{mailbox_id}/reconnect` | `ADMIN_WRITE` | Force a customer to reconnect a mailbox |
| `DELETE /api/admin/users/{user_id}` | `ADMIN_WRITE` and superadmin | — | 204 | 403 not a superadmin; 409 `not_yourself`, `last_superadmin`, `last_admin`; 404 | `IdentityService.delete_account` |
| `GET /api/admin/users`, `POST .../disable`, `/enable`, `/sign-out`, `PUT .../platform-role` | `ADMIN_READ`/`ADMIN_WRITE` | Platform staff account management |
| `GET /api/admin/plans`, `PUT /plans/default`, `PUT /plans/{code}`, `PUT /plans/credit-value` | `ADMIN_READ` / `ADMIN_PLANS` (superadmins) | The plan catalog (`monthly_credits`, `max_prospect_budget_credits`, …), the default plan and `credit_value_micro_usd`; `PlansOut.can_edit` says whether the caller may change them |
| `PUT /api/admin/models/{code}`, `DELETE /api/admin/models/{code}`, `POST /api/admin/models/{code}/test`, `PUT /api/admin/models/default` | `ADMIN_KEYS` | The AI model catalog: `LlmModelIn {label, provider, model, base_url, temperature, max_tokens, reasoning_effort, input_usd, output_usd (dollars per million tokens, what the model costs us; ADR 0065), api_key?, key_from?}` (`api_key` null keeps the key, "" removes it; never returned; `key_from` makes a copy that uses that model's stored key, read on the server, only for a new code with the same provider and base URL, else 422); `ChooseModelsIn {default_model, writer_model, extract_model, draft_model}` (writer, extraction and draft models must share the default's provider and address). `VendorsOut` lists `models` (key masked), `default_model`, `writer_model`, `extract_model`, `draft_model` (setup profile drafts) and `providers` (`needs_key`, `needs_base_url`, `default_base_url`) |
| `GET /api/admin/analytics/{vendors,waterfall,sources,models,keys,costs}` | `ADMIN_READ` (platform staff) | Staff-only statistics across workspaces (ADR 0058). Query: `days` (1-365, default 30), optional `workspace_id`, `kind` (`seller`/`job_seeker`). Each answers the period plus daily `series` and a `totals` table: `AnalyticsVendorsOut` (per provider and operation: calls, hits, misses, cache hits, errors, blocked, `cost_micro_usd`, `credits_milli`, p50/p95 latency), `AnalyticsWaterfallOut` (found-by per finder, directory hit share, verifier outcomes, catch-all share, cost per verified address), `AnalyticsSourcesOut` (per discovery source: named, leads, passed the fit gate, rate; plus a funnel and verdicts), `AnalyticsModelsOut` (per model: calls, tokens, cost, errors, latency), `AnalyticsKeysOut` (per vendor key slot: the masked key, state, balance, last used, daily series, and the refusal trend as `daily_status` working/refusing/idle plus `refusing_since` and `working_since`, never counts; never a raw key), `AnalyticsCostsOut` (no series: model, vendor and total `*_micro_usd`; `leads_researched`/`leads_reached` and `credits_milli` from `lead_charges`; cost per researched and per reached lead; `outside_leads_micro_usd` for calls with no lead; `unpriced_model_calls` and `unpriced_model_tokens`, model calls paid for with no price recorded; `list_value_micro_usd`, the credits charged at `credit_value_micro_usd`; `workspaces` and `providers` tables) |
| `GET /api/admin/vendors`, `PUT .../key`, `POST .../keys`, `DELETE .../key`, `POST .../reveal`, `POST .../test`, `PUT .../paused`, `PATCH /vendors/llm`, `PUT .../cap` | `ADMIN_KEYS` | Platform vendor keys, encrypted, versioned, with audited reveal; no rollback (removed 2026-12-11: keys are only added and removed, and `outbound vendors restore-old-keys` made every stored old key live in its own slot). A vendor has any number of keys, one per slot: the per-key routes take `?slot=` (1 or more, default 1), and `POST .../keys` with `VendorKeysIn {keys}` (up to 500 per request) adds each in a new slot and answers `KeysAddedOut` (`VendorsOut` plus `added` and `already_there`). `VendorOut.keys` lists the live keys, masked. `VendorOut` has `credits_milli`, `cost_micro_usd` and `cap_credits`; `VendorCapIn {cap_credits}`; `LlmSettingsIn.charges` replaces every model's charge (`{model, per_million_input, per_million_output}` in AI credits) and `VendorsOut.llm_charges` lists them |
| `GET /api/admin/directory`, `POST /directory/flags/{flag_id}/resolve`, `GET /directory/history`, `GET /directory/entries`, `POST/PATCH/DELETE .../entries/{entry_id}`, `GET /directory/companies`, `PUT/DELETE .../companies/{domain}`, `GET/POST /directory/sync` (202; body `workspace_id` or none for every customer, `full`) | `ADMIN_READ`/`ADMIN_WRITE` | The [lead directory](../lld/lead-directory.md) review and editing screen, and the sync of what customers already hold (ADR 0056) |
| `GET /api/admin/settings`, `PATCH /settings` | `ADMIN_WRITE` | The platform's own settings (kill switch, etc.) |
| `GET /api/admin/audit`, `/audit/page`, `/audit/facets`, `/audit.csv` | `ADMIN_READ` | The audit log. `AuditOut` adds `category`, `destructive`, `summary`, `changes [{field, label, before, after}]` (display strings), `actor_user_id`, `actor_name`, `workspace_slug`, all from `outbound/domain/audit.py` at read time. `/audit/page?q&category&workspace_id&actor&since&until&offset&limit` (limit ≤ 200) returns `{items, total, offset, limit, counts}`; `counts` has every chip key (with `destructive`) under all filters but the category; `q` searches action, note, the actor's email and name and the customer name, never `data`; `category=other` also matches uncatalogued actions; a date-only `until` is inclusive. `/audit/facets` lists `actors`, `customers` and `categories`. `/audit.csv` takes the same filters (≤ 5,000 rows) with columns time, who, customer, action, summary, category, target, note, details (JSON) |
| `GET /api/admin/activity/page`, `/activity/facets`, `/activity/insights` | `ADMIN_READ` | The staff Activity page (decision 102). `/activity/page` takes the `/activity` filters plus `group`, `offset` and `limit` (≤ 100). It returns `{items, total, offset, limit, counts}`. Items are `ActivityRowOut`: `ActivityOut` plus `label`, `group` and `properties_labelled [{key, label, value}]`, all from `outbound/domain/activity_catalogue.py` at read time. `counts` has every group key and uses every filter except `group`. `group=other` also matches events missing from the catalogue. `q` searches in SQL: the person's email and name, the customer name and the event. `/activity/facets` lists `people`, `customers`, `groups` and `channels`. `/activity/insights?days=7|30|90&kind&tz` (`ActivityInsightsOut`, staff always left out) counts `days` whole days ending today in the IANA zone `tz` (default UTC), against the `days` before. Fields: `kpis`/`previous` (active people, sign-ups, stickiness, median time to first approval, customers quiet 14+ days), `trend`, `heatmap` (7 × 24, Monday first), `adoption`, `retention` (the last 6 weekly sign-up cohorts; `null` for weeks not reached), `time_to_value` (steps with `biggest_drop`), `channels` (web vs chat apps), `engaged`, `going_quiet` (7+ days) and `sources`. Maths in `outbound/domain/activity_insights.py`. A bad `days` or `tz` gets a 422 in plain words |

## Intake webhook

| Method and path | Auth | Request | Response | Errors | Calls |
|---|---|---|---|---|---|
| `POST /api/intake/webhook/{workspace_id}` | HMAC (`X-Signature`, `X-Timestamp`), per-workspace secret made in Settings → Integrations | Raw JSON, ≤ 1 MB: `event_id`, `targets` (1–200) | 200 object (accepted and duplicate counts) | 401 `bad_signature`, `stale_timestamp`; 413 `body_too_large`; 422 `bad_json`, `missing_event_id`, `bad_targets`; 503 `webhook_disabled` | `WebhookService.receive` |

## Targets

| Method and path | Auth | Request | Response | Errors | Calls |
|---|---|---|---|---|---|
| `POST /api/targets` | login + CSRF | `TargetIn {company?, website?, email?, person?, title?, linkedin?, country?, notes?, priority 1–9?, campaign_id?, validate_only}` | 200 `IntakeOut` (per row: status, domain, reason) | — | `IntakeService.run` |
| `POST /api/targets/upload` | login + CSRF | multipart: `file` (CSV or XLSX, ≤ 2 MB), `campaign_id?`, `preview` (default **true**: checks and saves nothing) | 200 `IntakeOut` | 422 `invalid_request` (too large, unreadable) | `load_rows` → `IntakeService.run` |
| `GET /api/targets/waiting` | login | — | 200 `list[WaitingRowOut]` | — | `IntakeService.needing_confirmation` |
| `POST /api/targets/{row_id}/confirm` | login + CSRF | `ConfirmIn {domain}` | 200 `RowOut` | 409 `action_not_allowed` | `IntakeService.confirm` |
| `PATCH /api/companies/{company_id}` | login + CSRF | `CompanyPatch {row_version, name?, country_code (2 letters)?, priority 1–9?, campaign_id?, …}` | 200 `CompanyOut` (every `CompanyOut` carries `hot`: the fit score is above 75) | 409 `version_conflict` | `LeadService.update` |

## Review

| Method and path | Auth | Request | Response | Errors | Calls |
|---|---|---|---|---|---|
| `GET /api/review` | login | query `limit` (1 to 100, default 100), `best` (best-fitting lead first instead of oldest first), `slim` (leave out each lead's research record) | 200 `list[ReviewItemOut]` (message, company, contact, `flagged`, `skips`) | 422 for a `limit` outside 1 to 100 | `ReviewService.queue` |
| `GET /api/review/rewriting` | login | — | 200 `list[ReviewItemOut]` (slim): notes sent back to be written again whose new draft has not come yet, with their earlier text; Review shows them as *Rewriting* across a reload | — | `ReviewService.rewriting` |
| `GET /api/review/{message_id}` | login | — | 200 `ReviewDetailOut` (item, notes) | — | `ReviewService.show` |
| `POST /api/review/{message_id}/approve` | login + CSRF | `ApproveIn {edited_body?, row_version?, acknowledge_skips}` | 200 `MessageOut` | 409 `version_conflict`; 409 `action_not_allowed` (skips not acknowledged, address suppressed, footer removed, already reviewed); 422 `invalid_page`, field `private_term`, when the page to be published says a private term | `ReviewService.approve` |
| `POST /api/review/{message_id}/check` | login + CSRF | `CheckIn {body}` | 200 `CheckOut {passes, reasons[]}` (reasons in plain words) | 404 | `ReviewService::check_text`; re-runs the corporate note checks on a person's edited text; saves and refuses nothing; Approve is what is gated |
| `POST /api/review/{message_id}/reject` | login + CSRF | `RejectIn {reason}` | 200 `MessageOut` | 409 `action_not_allowed` (no reason, already reviewed) | `ReviewService.reject` |

## Leads, people and addresses

| Method and path | Auth | Request | Response | Errors | Calls |
|---|---|---|---|---|---|
| `GET /api/companies` | login | query `status?`, `hold_reason?`, `campaign_id?`, `q?`, `waiting_for_credits?`, `min_fit?` 0–100, `added_days?` 1–366 (created within the last N days, UTC), `hot?` (fit above 75; unscored is neither), `plan?` (`any` or a plan choice: leads with a person's plan), `plan_due?` (true: the plan's date has come), `bucket?` (`ready` \| `working` \| `decision` \| `screened_out` \| `done`: where the lead stands for a person, see `domain/outcomes.py`), `source?` (`CompanySource`), `country?` (2 letters, any case), `sort` `newest` (default, date added) \| `fit` \| `updated` \| `name` \| `status` \| `country` \| `source` \| `priority`, `direction?` `asc` \| `desc` (default: newest, best fit and latest change first; the rest A to Z; empty values last either way), `include?` `summary`, `archived?` (true: only archived leads; the default leaves them out), `limit` 1–200 (50), `offset` | 200 `CompanyPage {items: list[CompanyRowOut], total}` (every `CompanyOut` also carries `failure_kind`, `attempts`, `max_tries`, `bucket` and `has_linkedin`: a LinkedIn message is written or sent for someone there, which puts a stopped lead in the `ready` bucket; filled by the list and the single-lead routes, false elsewhere. For a corporate job seeker, a lead held `catch_all_unverified` with such a message is also `ready`); with `include=summary` each row's `summary` is `LeadSummaryOut {contact_name, contact_title, email_status, credits_milli}` (first-ranked active or candidate person, their main address status, the AI credits the lead used in thousandths: its lead charges plus the credits of calls made before them), else null | 422 bad `sort`, `direction`, `min_fit` or `country` | `LeadService.search`, `ReportService.lead_summaries` |
| `GET /api/companies/{company_id}` | login | — | 200 `LeadOut` (company, people with addresses and consents, messages, notes, `plan`; `outcome` when one is recorded; for a job seeker `yc_jobs_url`, the company's Y Combinator jobs page when the directory found it, linked and never read) | — | `LeadService.detail` |
| `GET /api/triage/hot-leads` | login (`leads.read`) | query `with_domain?` (adds each row's `domain`, for logos; left out by default) | 200 `TriageOut {items: [TriageRowOut {n, id, name, fit_score, kind, action, why, state, contact, email, email_waiting, linkedin_ready, linkedin_to, message_id, linkedin_id, do_it_at, lead_url, your_plan}], counts}`: every hot lead with its one next action and the app path where it is done | — | `api/triage.py::hot_lead_triage` (shared with the chat tool `outbound_triage_hot_leads`) |
| `PUT /api/companies/{company_id}/plan` | login + CSRF (`leads.write`) | `PlanIn {choice: approve\|linkedin\|add_person\|retry\|wait\|skip\|null, note ≤ 500, until?}` | 200 `PlanOut {choice, note, until, updated_at}`, or `null` when cleared | 404; 422 | `LeadService.set_plan` (ADR 0041; the engine never reads it) |
| `PUT /api/companies/{company_id}/outcome` | login + CSRF (`leads.write`) | `OutcomeIn {outcome: replied\|interview\|not_here\|no\|meeting\|not_now\|null}` (a job seeker's first four, a seller's replied, meeting, not_now, no) | 200 `OutcomeAnswer {outcome: {outcome, updated_at} \| null}` | 404; 409 `outcome_not_for_workspace` for the other kind's value; 422 | `LeadService.set_outcome` (the engine never reads it) |
| `GET /api/companies/counts` | login (`leads.read`) | the filter parameters of `GET /api/companies` (no sort, paging or `include`) | 200 `FilterCountsOut {total, hot, min_fit_70, source_discovery, matching_roles, buckets: {working, decision, ready, done, screened_out}}`. `total` is the list's total; each other number is the total with that one parameter set (`hot=true`, `min_fit=70`, `source=discovery`, `matching_roles=true`, `bucket=…`), replacing any value given for it, the rest unchanged. One query | 422 as for the list | `LeadService.filter_counts` |
| `POST /api/companies/archive`, `POST /api/companies/unarchive` | login + CSRF (`leads.write`) | `ArchiveManyIn {company_ids 1–200}` | 200 `ArchiveManyOut {changed, skipped}` (skipped: not in this workspace, or already that way). `GET /api/companies?archived=true` lists the archived; without it they are left out. `CompanyOut.archived_at` is present only on an archived lead | 422 empty or over 200; 409 `version_conflict` if a lead changed at the same moment | `LeadService.set_archived` ([ADR 0049](../adr/0049-archived-leads-are-hidden-not-moved.md)) |
| `POST /api/companies/{company_id}/rule-out` | login + CSRF (`campaigns.write`) | `RuleOutIn {reason ≤ 120 after tidying spaces}` | 200 `RuleOutOut {campaign_id, rule_out, disqualifiers[]}`: added to the brief of the lead's campaign | 404; 409 `rule_out_duplicate`, `rule_out_full` (12), `rule_out_no_campaign`, `rule_out_no_brief`; 422 blank or too long | `SettingsService.add_rule_out` |
| `POST /api/companies/{company_id}/rule-out/undo` | login + CSRF (`campaigns.write`) | `RuleOutUndoIn {text}` (matched ignoring case) | 200 `RuleOutOut`, with `rule_out` the one removed | 404; 409 `rule_out_not_found`, `rule_out_no_campaign`, `rule_out_no_brief` | `SettingsService.remove_rule_out` |
| `GET /api/companies/{company_id}/connections` | login (`leads.read`) | — | 200 `ConnectionsOut {company_id, company_name, domain, people: [PersonConnectionOut {contact_id, name, title, status, email: {message_id, state, step, sent_at} \| null, linkedin: {draft_id, state, sent_at} \| null}], roles: [{title, url, closeness}], roles_total, signals: [{kind, headline, date}], signals_total, found_by: {run_id, kind, started_at} \| null, campaign: {id, name, active} \| null, plan: {choice, until} \| null}`: each person (forgotten ones left out) with the email that stands for them (one waiting for approval first, else the furthest along) and their LinkedIn message; a job seeker gets the first three matching open roles, a seller the three newest buying signals, each with the total; `found_by` is the search (run) that first found the lead (null for one added by hand or imported), `campaign` its campaign, `plan` the person's plan for it. Read only (decisions 114, 115) | 404 another workspace's lead | `LeadService.connections`, `CandidateRepository.found_by`, `RolesList.list(company_id=)`, `Signals.list(company_id=)` |
| `GET /api/companies/{company_id}/journey` | login | — | 200 `JourneyOut`; `total_credits_milli` is everything the lead used (its lead charges plus the credits of calls made before them), `lead_charges_milli` the part charged per lead; a stage's `credits_milli` counts only its calls' credits | — | `LeadService.journey` |
| `GET /api/companies/{company_id}/timeline` | login | — | 200 `list[TimelineOut]` (events) | — | `LeadService.timeline` |
| `GET /api/companies/{company_id}/waterfall` | login | — | 200 `list[WaterfallOut {at, provider, operation, outcome, credits_milli, latency_ms, contact_id, asked, got}]` (vendor calls; `asked` and `got` are empty for calls made before they were kept). **Staff only** (ADR 0057): a customer gets `[]` | — | `LeadService.waterfall` |
| `POST /api/companies/{company_id}/retry` | login + CSRF | — | 200 `CompanyOut` | 409 not failed | `LeadService.retry` |
| `POST /api/companies/find-email-again` | login + CSRF (`leads:write`) | `FindEmailAgainIn {company_ids 1–200}` | 200 `FindEmailAgainOut {queued_run_id \| null, asked, skipped}`: each lead held on a catch-all address has its catch-all people (else the first-ranked one) marked for a fresh search and moves to `contacts_found`; one run is queued for all; other leads are skipped, not refused | 422 empty list | `LeadService.retry_email_for_companies` |
| `POST /api/companies/{company_id}/release-hold` | login + CSRF | `ReleaseIn {resume_to?}` | 200 `CompanyOut` | 409 not held; no default resume point; a country-rule hold whose cause is unchanged | `LeadService.release_hold` |
| `POST /api/companies/{company_id}/requalify` | login + CSRF | — | 200 `CompanyOut` | 409 not disqualified | `LeadService.requalify` |
| `POST /api/companies/{company_id}/policy-skip` | login + CSRF | `PolicySkipIn {from_stage, reason (1–1000)}` | 200 `CompanyOut` | 409 nothing left to check, or the stage is later than where the rule stopped the lead | `LeadService.skip_policy` |
| `DELETE /api/companies/{company_id}/policy-skip` | login + CSRF | — | 200 `CompanyOut` | 409 at or after approval | `LeadService.revoke_policy_skip` |
| `POST /api/companies/release-policy-holds` | login + CSRF | — | 200 object `{released}` | — | `LeadService.release_policy_holds` |
| `POST /api/companies/{company_id}/change-recipient` | login + CSRF | `RecipientIn {contact_id}` | 200 `CompanyOut` | 409 person not at the lead, not workable, or the lead is past the mailbox | `LeadService.change_recipient` |
| `POST /api/companies/{company_id}/people` | login + CSRF | `PersonIn {full_name (1–200), title?, email?, consent_basis? + consent_evidence? (both or neither)}` | 201 `ContactOut` | 409 a one-word name without an email | `LeadService.add_person` |
| `PATCH /api/contacts/{contact_id}` | login + CSRF | `PersonPatch {full_name?, title?, email?, linkedin_url?}` (`linkedin_url` any LinkedIn profile link, made plain and kept as yours; `""` removes it) | 200 `ContactOut` | 422 not a profile link, or another person here has it | `LeadService.update_person` |
| `POST /api/companies/{company_id}/find-people` | login + CSRF (`LEADS_WRITE`) | optional `FindPeopleIn {roles (up to 4; blank: the campaign's titles), reach: none \| email \| linkedin \| both}` | 200 `PeopleFoundOut {found, added, works_here, unsure, retried, people[], queued_run_id}`: up to two searches and one model call; new people only; `people` says for each whether they are confirmed and what was done (`email: "asked"` or why not, `linkedin: "written"` or why not); a lead that failed for want of a person goes back to the people step only for the default search; `queued_run_id` when email addresses were asked for |
| `POST /api/companies/find-people` | login + CSRF (`LEADS_WRITE`) | `FindPeopleManyIn {company_ids (1 to 20), roles, reach}` | 200 `FindPeopleManyOut {leads[{company_id, found, added, people[], email_asked, error}], queued_run_id}`: the same, a few leads at a time; one lead's failure is its own `error` |
| `POST /api/contacts/{contact_id}/consents` | login + CSRF | `ConsentIn {basis, evidence}` | 201 `ConsentOut` | — | `LeadService.record_consent` |
| `POST /api/contacts/{contact_id}/confirm` | login + CSRF | — | 200 `ContactOut` | 409 not unconfirmed | `LeadService.confirm_person` |
| `DELETE /api/contacts/{contact_id}` | login + CSRF | — | 204 | 409 already written to | `LeadService.remove_person` |
| `POST /api/contact-emails/{email_id}/skip-verification` | login + CSRF | `SkipCheckIn {reason (1–1000)}` | 200 `ContactOut` | 409 erased or suppressed address | `LeadService.skip_email_verification` |
| `DELETE /api/contact-emails/{email_id}/skip-verification` | login + CSRF | — | 200 `ContactOut` | 409 after approval | `LeadService.restore_email_verification` |

## Runs and reports

| Method and path | Auth | Request | Response | Errors | Calls |
|---|---|---|---|---|---|
| `POST /api/runs` | login + CSRF | `RunIn {limit 1–500 (50; the web app no longer sends it), only[], mode manual\|discovery\|mixed, discover 1–50 (10), campaign?, places[] (at most 8, each 1–80 characters: where this discovery run looks instead of the brief's own places; "Remote" asks for remote roles; stored in the run's params only when given)}` | **202** `RunOut` (queued) | — | `RunService.queue` |
| `GET /api/runs` | login | — | 200 `list[RunOut]` (the 20 most recent) | — | `RunService.recent` |
| `GET /api/runs/auto-discovery` | login (`runs.read`) | — | 200 `AutoDiscoveryOut {reason, campaign, last_search, next_search, per_day, review_limit, waiting_for_review}`; `reason` is null when a search is due, else `off`, `no_campaign`, `no_credits`, `run_in_progress`, `review_full`, `backlog` or `not_yet` | — | `AutoDiscovery.state` |
| `GET /api/runs/plan?places=…` | login (`runs.read`) | — | 200 `DiscoveryPlanOut {campaign, sources (empty for a customer, ADR 0057): list[PlannedSourceOut {source, suited, why_not, share, found, qualified, rate}], places, looking_in}`: the sources the next discovery run would ask for the active campaign's brief (for the `places` given, at most 8, else the brief's own), in order, then the unsuited ones with the reason; a source whose key is missing is skipped only when the run starts. A job seeker's answer also has `places` (the brief's places, and Remote when it wants remote) and `looking_in` (where this plan looks); a seller's leaves both out. Read-only | — | `ReportService.discovery_plan` |
| `GET /api/runs/{run_id}` | login | — | 200 `RunOut` (live cost while running; `phase` `looking`\|`screening`\|`researching` while a discovery run is running, else null; a running run's `counts` may also hold that `phase` string beside the per-step objects; `credits_milli` is the run's lead charges plus any per-call credits; `leads_reached` and `leads_researched` count its leads' charges, ADR 0045) | — | `RunService.get`, `RunService.charges` |
| `POST /api/runs/{run_id}/cancel` | login + CSRF | — | 200 `RunOut` | — | `RunService.cancel` |
| `GET /api/runs/{run_id}/screening` | login (`runs.read`) | — | Job seekers only (409 `not_job_seeker`): 200 `RunScreeningOut {looked_at, left_out {not_a_fit, already_known, no_website, over_limit, not_judged}}` from the run's `discovery_candidates` | 404 | `outbound/api/routers/runs.py` |
| `GET /api/runs/{run_id}/explanation` | login (`runs.read`) | — | Sellers only (409 `not_seller`): 200 `RunExplanationOut {looked_at, added, left_out {same keys as screening}, reasons: [SearchReasonOut {code: too_narrow, none_in_region, all_contacted, over_limit, not_judged; count; text}]}` from the run's `discovery_candidates`; no reasons when the run added leads and nothing is left over. Nothing is read or written | 404 | `outbound/api/routers/runs.py::run_explanation` |
| `GET /api/runs/{run_id}/searches` | login (`runs.read`) | — | 200 `list[DiscoverySearchOut {query, new_leads, already_leads, source, angle, found, pages[]}]`; **staff only**, a customer gets `[]` (ADR 0057) | 404 | `RunService.searches` |
| `GET /api/runs/{run_id}/candidates` | login (`runs.read`) | — | 200 `list[CandidateOut {id, run_id, name, domain, sources[] and source_urls[] (empty for a customer, ADR 0057), description, evidence, screen_score, rank_score, verdict, reason, company_id, lead_status, lead_fit}]`, best ranked first; `lead_status` and `lead_fit` say what research made of one added as a lead | 404 | `CandidateService.for_run`, `leads_of` |
| `POST /api/candidates/{candidate_id}/promote` | login + CSRF (`leads.write`) | `PromoteIn {domain?}` | 200 `CandidateOut` (`accepted`, with `company_id`) | 404; 422 already a lead, no website known and none given, or intake refused it | `CandidateService.promote` |
| `GET /api/linkedin` | login | query `state` (`drafted` default \| `sent` \| `skipped`), `hot?` (fit above 75, or only the rest), `q?` (company, domain or person), `min_fit?` 0–100, `no_email?` (leads nobody could find a provable address for, or only the others), `country?` (2 letters), `sort?` `fit` \| `newest` \| `company` (default: best fit first for waiting messages, newest first for the rest), `direction?` `asc` \| `desc`, `limit` 1–200 (50), `offset` | 200 `LinkedInDraftPage {items: list[LinkedInDraftRowOut {item, company_name, domain, person, title, profile, fit_score, hot, fit_reason, country_code, company_status, failure_kind, company_bucket}], total}` | 422 bad `state`, `sort` or `min_fit` | `LinkedInService.page` |
| `GET /api/status` | login | — | 200 `StatusOut` (counts by status, review queue, `waiting_hot` (of those, the hot ones), holds, and `buckets`: leads per bucket) | — | `ReportService.status` |
| `GET /api/reports/quality` | login | — | 200 `QualityOut` | — | `ReportService.quality` |
| `GET /api/report/job-search.pdf` | `reports.read` | — | 200 `application/pdf` (attachment) | 404 `report_not_available` for a seller | `api/report_pdf.py::report_response`, `SeekerReport` |
| `GET /api/admin/workspaces/{id}/report/job-search.pdf` | `admin.read` | — | 200 `application/pdf` (attachment); audit row `job_search_report_downloaded_by_staff` | 404 for a seller | same, read-only |
| `GET /api/reports/cost` | login | query `days` 1–365 (30) | 200 `CostOut {total, per_prospect, prospects, by_provider and calls_by_provider (empty for a customer, ADR 0057), outcomes, paid_calls, outside_runs, lead_charges}`, all credits in thousandths; `total` is credits used in the window as `GET /api/usage` counts `used_milli` (lead charges plus per-call credits of calls before [ADR 0045](../adr/0045-a-flat-price-per-lead.md)); `lead_charges` is the part of `total` charged per lead, and `by_provider` holds per-call credits only (new calls carry none), so `by_provider` plus `lead_charges` equal `total`; `prospects` counts leads with credits in the window (charges or calls); `outside_runs` is the part of `total` that no run made (LinkedIn writing, finding people, brief drafting, rewrites, and a first LinkedIn message's charge) | — | `ReportService.cost` |
| `GET /api/reports/daily` | login (`reports:read`) | query `days` 1–90 (14) | 200 `DailyOut {days: list[DayOut {day, leads, approved, reviewed, sent, credits_milli, outside_runs_milli}], review_streak}`: one row per UTC day, oldest first, today included; `credits_milli` is lead charges (on the day each was charged) plus per-call credits, so the days add up to `used_milli` for the same span; `reviewed` counts approvals and rejections by a person (not `auto` or the system); `review_streak` is consecutive days with a review ending today or yesterday | 422 `days` out of range | `ReportService.daily` |
| `GET /api/reports/fit` | login (`reports:read`) | — | 200 `FitOut {campaign_id, campaign, min_fit_score, bands: list[FitBandOut {start, count}], scored, unscored}`: the active campaign's companies (every company when none is active) in fit bands 0, 10 … 90 (90 holds 90–100) | — | `ReportService.fit` |
| `GET /api/reports/funnel` | `reports:read` | `days` (1–365, default 30) | 200 `FunnelOut`: companies discovery named (and how many the model scored), screening verdicts, `became_leads` (accepted and still a lead: a deleted lead is not counted, and `lead_share` is this over `named`), `leads` (companies added in the period by any route, hand-added ones too) and where they are now (`waiting`, `failed:<stage>`, `held:<reason>`, a status), and per-vendor calls and failures in `vendors` (staff only: empty for a customer, ADR 0057) | 422 for `days` out of range | `ReportService.funnel` |
| `GET /api/reports/sources` | `reports:read` | — | 200 `SourceYieldOut[]`: per discovery source over 90 days, companies named, leads, passed the fit gate, rate. **Staff only**: a customer gets `[]` (ADR 0057) | — | `ReportService.sources` |
| `GET /api/reports/writing?days=30` | login (`reports.read`) | — | 200 `WritingQualityOut {window_days, drafts, measured, first_try, first_try_rate, flagged, flagged_rate}`: first emails (notes for a job seeker) written in the last `days` (1–365) days, cancelled excluded; `first_try_rate = first_try / measured` (drafts with a recorded attempt count), `flagged_rate = flagged / drafts`; null when the base is 0. `GET /api/admin/overview` adds the same shape for all workspaces as `writing` | — | `ReportService.writing` |
| `GET /api/roles?closeness=all&q=&remote=&posted_days=&contact=&limit=50&offset=0` | login (`leads.read`) | — | 200 `OpenRolesListOut {items: [OpenRoleItemOut {company_id, company_name, domain, title, place, remote, team, published, url, source, closeness, contact, why}], total, close, related, companies, read_at, yc_jobs: [YcJobsOut {company_id, company_name, domain, url}]}`: a job seeker's open roles across all companies, strength measured live against the profile (`close` = a role they look for, `related` = what they want or a skill; others left out), close first then newest; `remote` (`yes`/`no`/`unknown`), `posted_days` (1-365; undated roles are left out) and `contact` (`ready`/`searching`/`none`) narrow the set like `q`; counts cover the whole filtered set, `total` follows `closeness`. 404 for a seller. `yc_jobs`: leads the Y Combinator directory found, each with its YC jobs page to open (linked, never read; decision 78) | — | `RolesList.list` |
| `GET /api/signals?kind=&q=&since_days=&limit=50&offset=0` | login (`leads.read`) | — | 200 `SignalsListOut {items: [SignalOut {company_id, company_name, domain, kind (news, trigger, hiring, tech, hook), headline, detail, matters, url, date, seen}], total, companies, by_kind}`: buying signals flattened from each company's research (`news_items`, `triggers` dated; `hooks`, `hiring`, `tech` undated), newest first, undated last; `since_days` (1-365) drops undated and older ones; `by_kind` counts follow `q` and `since_days` but not `kind`. Any workspace kind; read only | 422 bad `kind` or limit | `Signals.list` |

## Settings

| Method and path | Auth | Request | Response | Errors | Calls |
|---|---|---|---|---|---|
| `GET /api/settings/sender-profile` | login | — | 200 object; a job seeker's may hold `private_terms` and `avoid_companies` ([shapes](../data/schema.md)); never `track`, `family`, `track_locked` or `added_here` | — | `SettingsService.sender_profile` |
| `GET /api/settings/profile-versions` | login | `PROFILE_WRITE` | 200 `ProfileVersionOut[]` (`id, kind, campaign_id, replaced_at, data`), newest first: what each save of the sender profile or of a campaign's who-we-look-for part replaced | — | `SettingsService.profile_versions` |
| `POST /api/settings/profile-versions/{version_id}/restore` | login + CSRF | `PROFILE_WRITE` | 200 `ProfileVersionOut`; the current profile or campaign part is kept as a version first | 422 when the version does not exist | `SettingsService.restore_profile_version` |
| `PUT /api/settings/sender-profile` | login + CSRF | `SenderProfileIn` (known fields only, with length limits; `reviewed_at` ignored, set by the server) | 200 object | 422 `invalid_request`, including a refused `private_terms` or `avoid_companies` (job seekers only; `detail` names the list and what to change). A seller's `size_served` (list of at most 10 short strings) is saved here. Saving `avoid_companies` adds and removes domain suppressions | `SettingsService.update_sender_profile` |
| `GET /api/settings/workspace` | login | — | 200 object | — | `SettingsService.workspace_settings` |
| `PUT /api/settings/workspace` | login + CSRF | `WorkspaceSettingsIn {safe_to_send_only?, budget_per_prospect_credits 0–1,000,000 or null?, few_shot_examples 0–20?, timezone?, country_policy_enabled?, footer_enabled?, auto_discovery?, auto_discovery_per_day 1–6?, auto_discovery_review_limit 1–500?, auto_approve_cold?}` | 200 object | 422 `send_enabled` before Phase 5; unknown fields | `SettingsService.update_workspace_settings` |
| `GET /api/settings/campaigns` | login | — | 200 `list[CampaignOut]` (each with `status` `active` or `paused`; one is active) | — | `SettingsService.campaigns` |
| `POST /api/settings/campaigns` | login + CSRF | `CampaignIn {name, target_titles, icp_description?, min_fit_score 0–100 (60), research_questions ≤ 3, cadence_days}` | 201 `CampaignOut` | — | `SettingsService.create_campaign` |
| `PATCH /api/settings/campaigns/{campaign_id}` | login + CSRF | `CampaignPatch` (`icp_brief` is cleaned by `domain.brief.Brief`) | 200 `CampaignOut` | — | `SettingsService.update_campaign` |
| `POST /api/settings/campaigns/{campaign_id}/brief/regenerate` | login + CSRF (`campaigns:write`) | optional `BriefOwnAnswersIn` (`example_customers`, `never_sell_to`, `buying_trigger`; at most 5 items of 120 characters each): kept in the brief word for word | 200 `CampaignOut` with a new `icp_brief` (stamps the profile it was drafted from; clears a dismissal) | 404 no such campaign | `SettingsService.regenerate_brief` |
| `POST /api/settings/campaigns/{campaign_id}/brief/dismiss-refresh` | login + CSRF (`campaigns:write`) | — | 200 `CampaignOut` with `brief_profile_changed` false until the profile changes again | 404 no such campaign | `SettingsService.dismiss_brief_refresh` |
| `POST /api/settings/campaigns/{campaign_id}/activate` | login + CSRF (`campaigns:write`) | — | 200 `CampaignOut`: the campaign is the active one and the previous one is paused | 404 | `SettingsService.activate_campaign` |
| `POST /api/settings/campaigns/{campaign_id}/pause` | login + CSRF (`campaigns:write`) | — | 200 `CampaignOut` (paused) | 404 | `SettingsService.pause_campaign` |
| `GET /api/me/notifications` | login | query `workspace_id?` | 200 `NotificationsOut {items[], unread}`: the caller's own notifications, newest first; with `workspace_id`, only that workspace's notices (and the person's own), and `unread` counts the same set (`kind` is one of `join_requested`, `join_approved`, `join_rejected`, `drafts_ready`, `hot_lead`, `needs_attention`, `auto_approved`, `run_finished`, `run_failed`, `discovery_paused`, `account`; `data` holds the counts, ids and the workspace's `slug` and `workspace_name`) | — | `IdentityService.notifications` |
| `POST /api/me/notifications/read` | login + CSRF | `ReadIn {id \| null}` (null: all) | 204 | — | `IdentityService.mark_notifications_read` |
| `GET /api/settings/policies` | login | — | 200 `list[PolicyOut]` | — | `SettingsService.policies` |
| `PUT /api/settings/policies/{country_code}` | login + CSRF | `PolicyIn {rule, requires_corporate_subscriber, allowed_provenance?, footer_template?, reviewed_by?}` | 200 `PolicyOut` (version bumped on change) | — | `SettingsService.save_policy` |
| `DELETE /api/settings/policies/{country_code}` | login + CSRF | — | 204 | — | `SettingsService.delete_policy` |
| `GET /api/settings/suppressions` | login | — | 200 `list[SuppressionOut]` (kind, reason, a fingerprint of the hash; never the value) | — | `SettingsService.suppressions` |
| `POST /api/settings/suppressions` | login + CSRF | `SuppressionIn {kind, value, reason}` | 201 object `{added}` | — | `SettingsService.suppress` |
| `GET /api/settings/mailboxes` | login | — | 200 `list[MailboxOut]` | — | `SettingsService.mailboxes` |
| `POST /api/settings/mailboxes` | login + CSRF | `MailboxIn {address, credentials_ref, daily_cap 1–500 (10), …}` | 201 `MailboxOut` | — | `SettingsService.add_mailbox` |
| `POST /api/settings/mailboxes/{mailbox_id}/dns-check` | login + CSRF | — | 200 object (SPF, DKIM, DMARC results) | — | `SettingsService.dns_check` |

## Privacy

| Method and path | Auth | Request | Response | Errors | Calls |
|---|---|---|---|---|---|
| `POST /api/privacy/forget` | login + CSRF | `ForgetIn {email}` | 200 `PrivacyOut` (found, messages cancelled, drafts deleted, drafts left) | — | `PrivacyService.forget` |
| `POST /api/companies/{company_id}/delete` | login + CSRF | `DeleteLeadIn {confirm_domain, also_suppress_domain}` | 200 `DeleteLeadOut` | 422 domain does not match; 409 the lead was emailed | `PrivacyService.delete_lead` |
| `POST /api/contacts/{contact_id}/suppress` | login + CSRF | — | 200 `PrivacyOut` | — | `PrivacyService.suppress_contact` |
| `POST /api/companies/{company_id}/suppress` | login + CSRF | — | 200 `PrivacyOut` | — | `PrivacyService.suppress_company` |

## Service

| Method and path | Auth | Response |
|---|---|---|
| `GET /api/health` | open | 200 `{"status": "ok"}`. Does not check the database ([R-06](../tech-debt-and-risks.md#r-06--p1--operations-health-checks-do-not-see-a-broken-worker-or-database)) |
| `GET /api/openapi.json` | login | The OpenAPI document. Left out of the document itself |
| any other `/api/...` | — | 404 `no_such_endpoint` |

## Untyped responses

Eight operations return a plain object rather than a named model, so the generated client types them loosely ([R-18](../tech-debt-and-risks.md#r-18--p3--api-the-openapi-document-is-incomplete)):

- the webhook;
- `release-policy-holds`;
- sender profile GET and PUT;
- workspace settings GET and PUT;
- `POST /api/settings/suppressions`;
- `dns-check`.

## How to refresh this page

```bash
uv run python -m scripts.export_openapi > /tmp/openapi.json      # or read web2/openapi.json
jq '.paths | length' /tmp/openapi.json
jq '[.paths[] | to_entries[] | select(.key|test("get|post|put|patch|delete"))] | length' /tmp/openapi.json
jq -r '.paths | to_entries[] | .key as $p | .value | to_entries[] | "\(.key|ascii_upcase) \($p) \(.value.summary)"' /tmp/openapi.json
grep -n "@router\.\(get\|post\|put\|patch\|delete\)" outbound/api/routers/*.py
```

Compare every row with the list and with its router function; then check the request models in `outbound/api/schemas.py`.
