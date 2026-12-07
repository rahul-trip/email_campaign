# Feature-parity audit: catalogue areas 17-20 (integrations, engine, staff admin, help/search)

Read-only audit of web4, 2026-12-07.

## MISSING or PARTIAL, most important first
1. Engine: workspace admin cannot stop (`POST /api/engine/stop` never called); "Start the engine" in `app/Banner.tsx` is driven by the wrong signal; `EngineChip` and Banner read `usage.engine`, which ignores `workspaces.engine_stop` (server: `domain/entitlements.py::engine_may_run`), so a stopped workspace shows "Engine running". Only Searches reads `/api/engine` correctly (no button). No disabled state / 409 message when staff stopped it.
2. No Get started / create workspace / join with code / ask for a workspace (`/api/me/workspaces`, `/api/me/join-requests`, `/api/me/workspace-request`).
3. No workspace switcher.
4. No command palette (⌘K): jump to page, open a lead, add a company, theme.
5. No guided tour (and no replay); not recorded as removed.
6. Reports and Triage reachable only by typing the URL.
7. Superadmin read-only view: no "Superadmin view of {name}, read-only" banner with Exit; write controls hidden on only some pages.
8. No stuck-run / worker-not-running warning ("Waiting its turn" forever).
9. Holds: no "Resume at" choice for `needs_operator`, no bulk release (`/companies/release-holds`), no hold filter in Records.
10. Platform announcement only on Settings > Plan (not a banner on every page).
11. Platform admins lose AI models and Plans (superadmin-only on purpose per memory.md, but server allows platform admins `ADMIN_KEYS`; web3 let them read plans).
12. No Admin console link from the workspace app or Home.
13. Workspace "Not found" page wrongly says "Not built in web4 yet".
14. Next automatic retry time (`next_action_at`) not shown.
15. Paused-campaign notice missing on the lead page.
16. Job-seeker guide rows, "?" shortcuts dialog, remembered folding / Expand all gone without a decision.
17. Help page dropped the starters line; members have no in-app path to chat-app help. Chat-app Today nudge and account-menu entry gone (Settings is the one home).

Present: chat-app connect (Settings), approve page `/connect`, check connection, connected apps, personal tokens, webhook setup, failed-leads page (Needs you), automatic discovery settings, retry now (one, all, selected), all staff admin routes except `/vendors/{vendor}/reveal` (removed on purpose), phone layout, chat-app deep links resolve (old tab names mapped). `/leads/{id}?tab=journey` opens the record but there is no Journey tab.
