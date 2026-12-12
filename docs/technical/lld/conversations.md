---
type: reference
status: draft
owner: "@rahul-trip"
last_verified: 2026-12-11 (phase-6/conversations-server)
applies_to: Phase 6
---

# Conversations and feedback

**Code:** `outbound/domain/conversations.py`, `outbound/db/identity.py::ConversationRepository`, `outbound/services/conversations.py`, `outbound/api/routers/conversations.py` (people), `outbound/api/routers/admin.py` (the board and staff actions), `outbound/db/migrations/versions/0065_conversations.py` · **Layer:** domain → db → services → api · **Tests:** `tests/api/test_conversations.py`, `tests/db/test_migrations.py`

## Purpose

The admin notice board is the one place where people and platform staff talk. It lists the platform's own notices (`platform_issues`, never key failures), open requests for an invitation and every request a person made as a **conversation**. A person reads and answers their conversations in Settings → Messages; a staff reply or action reaches their bell and their email.

## Data

Three platform tables (no row-level security; only `outbound.db.identity` reads them): `conversations` (kind `credits`, `more_time`, `new_workspace`, `feedback`, `question`; status `waiting`, `answered`, `done`; `data` JSON), `conversation_messages` and `conversation_attachments` (feedback screenshots). Full columns are in [schema](../data/schema.md). `workspace_id` has no key and may be null. A deleted account takes its conversations (`ON DELETE CASCADE`, and `delete_account` deletes them explicitly).

## How it works

- **Starting.** `POST /api/feedback`, `POST /api/requests`, and the two old routes (`POST /api/usage/request-credits`, `POST /api/me/workspace-request`, which keep their answers and audit rows and also call `ConversationService`). Every start tells staff once (`StaffAlerts`, the admin bell). The old credit route passes `alert=False`: the notices job already tells staff about `credits_requested`.
- **Status.** A person's message sets `waiting`; a staff reply or action sets `answered`; `done` is set by staff (done, dismiss, workspace approval). Any new message reopens a closed conversation.
- **Staff actions** reuse the services (`AdminService.grant`, `extend_access`, `IdentityService.approve_workspace_request`), so their own audit rows and rules apply; the conversation adds a short staff message and a `conversation_action` audit row. A staff grant or workspace decision through the old admin routes closes the matching conversation (`settle_credits`, `settle_workspace_request`).
- **Notices.** To the person: a `staff_reply` notification (`data.conversation_id`, `data.link` `settings?tab=messages&thread=<id>`) and the email "The Outbound team replied" (`email_templates.staff_reply`); neither holds the message. To staff: a `platform_alert` that names no person and quotes nothing ("New feedback (Approve page)"). Both are best-effort and never fail the request.
- **One at a time.** `send_request` refuses a second credits or more-time request while the same person has one of that kind `waiting` in that workspace: 409 `already_waiting` with `conversation_id` (`AlreadyWaiting`). Once staff answer it, a new one may be sent. Items carry `credits` for a credits request.
- **Board extras.** `filter=people` is every conversation plus invite requests (what a person made); `platform` is issues only. `GET /api/admin/board/counts` (`people_waiting`, `platform_open`) feeds the Overview; `GET /api/admin/customers/{workspace_id}/conversations` lists one customer's. Staff alerts link to `/admin/board?thread=<id>`; people's bell to `settings?tab=messages&thread=<id>`. Staff messages show as the Outbound team: the person's view has no staff name.
- **The board** (`ConversationService.board`) merges conversations, open platform issues (`type: issue`) and open invite requests (`type: invite`, read through `InviteRequestRepository`; they are decided under `/api/admin/invite-requests`).
- **Limits.** A screenshot is at most 1.5 MB (413 `screenshot_too_big`), WebP, JPEG or PNG; a message at most 4000 characters; ten feedback notes (and ten requests, ten replies) per person in ten minutes, in memory (`LoginThrottle`, `app.state.conversation_throttle`), so a restart resets it.
- **Privacy.** Message text is never logged, put in an activity event (`feedback_sent`, `request_sent`, `conversation_replied` carry the chip, kind and booleans only), an alert or an email. The page path is kept without its query string. Feedback `errors` hold request ids and status codes only.
- **Retention.** Screenshots are deleted 180 days after creation by the worker's "conversation screenshot cleanup" (`ConversationHousekeeping.prune`); the conversation stays.
- **Backfill.** Migration 0065 carries open requests from the audit log: the latest `credits_requested` of each workspace with no later `credits_granted` or `credits_dismissed`, and the latest `workspace_requested` of each person with no later approval or dismissal (when the account still exists). Each becomes a `waiting` conversation with the note as its first message and its audit row id in `data.audit_id`; `backfill()` skips rows already carried, so running it again adds nothing.

## Invariants

- A person reaches only their own conversations (404 otherwise); staff routes need `ADMIN_READ` or `ADMIN_WRITE`.
- Every staff action is audited (`conversation_replied`, `conversation_done`, `conversation_dismissed`, `conversation_action`, plus the reused service's own row).
