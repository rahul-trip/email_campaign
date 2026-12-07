# 0052 · A user activity log separate from the audit log

- **Status:** accepted, 2026-12-08 (builds on [0010](README.md) identity and the audit log)
- **Context:** staff want to see what customers do in the product (sign-ins, setup, runs, approvals, MCP calls) across workspaces, and to export audiences for marketing. `audit_log` records staff and security changes; `events` is per workspace, RLS-bound, purged with the workspace and mostly the worker's own transitions. Neither fits.
- **Decision:**
  1. **A new platform table, `user_activity`** (migration 0055; no RLS, listed in `outbound/db/isolation.py::PLATFORM_TABLES`): who (`user_id`, `workspace_id`, `workspace_kind`, `actor_role`), what (`category`, `event`), how (`channel`: web, mcp, api, cli, webhook, system) and `properties`.
  2. **Not in `audit_log`.** Its grants are `SELECT, INSERT` only, so it stays immutable; activity must be anonymised and pruned (GDPR Art. 17), which needs `UPDATE` and `DELETE`. High-volume rows would also push open workspace requests out of the window `IdentityService.my_workspace_request` and `AdminService.workspace_requests` scan, and drown security entries on the Audit page.
  3. **Best-effort recording.** A failed insert is logged and never fails the user's action.
  4. **No personal data in properties.** `outbound/domain/activity.py::sanitize_properties` drops keys for emails, names, message text and secrets; no IP or user agent is stored (sessions keep those for security only).
  5. **Anonymised on delete.** Deleting an account sets its rows' `user_id` to NULL, so funnel counts survive and the person does not.
  6. **Marketing by consent.** `users.marketing_opt_in` (default false) is the person's own choice (`PATCH /api/me/marketing`); the audience export (`GET /api/admin/activity/audience.csv`) lists only people who opted in. First-touch UTM attribution (`web4/src/app/attribution.ts`) is saved once on `users.attribution`.
  7. **Staff read it** with `ADMIN_READ`: `GET /api/admin/activity`, `GET /api/admin/activity.csv`.
- **Consequences:**
  - **Good:** the Audit log stays focused and immutable; staff get a cross-workspace feed and lifecycle segments (`outbound/domain/activity.py::lifecycle_stage`) with no new infrastructure.
  - **Bad:** another table that holds behaviour about people; no automatic retention prune yet ([R-79](../tech-debt-and-risks.md#r-79--p2--privacy-user-activity-has-no-retention-prune--open)). Best-effort means a row can be missing.
- **Alternatives rejected:** writing activity to `audit_log` (immutable grants, workspace-request scan, no anonymisation); using `events` (per workspace, purged, no user or channel); an outside analytics service (a new sub-processor and personal data leaving the platform); storing IP and user agent (more personal data for no marketing need).
- **Evidence:** `outbound/db/migrations/versions/0055_user_activity.py`, `outbound/db/models.py::UserActivityRow`, `outbound/domain/activity.py`, `outbound/services/activity.py`; tests `tests/domain/test_activity.py`, `tests/db/test_user_activity.py`.
