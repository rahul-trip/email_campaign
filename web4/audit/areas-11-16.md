# Feature-parity audit: catalogue areas 11-16 (jobs, reports, notifications, policies, plans, team, roles)

Read-only audit of web4, 2026-12-07.

## MISSING or PARTIAL, most important first
1. Notification bell and Today's "What happened" gone (`GET /api/me/notifications`, `POST .../read` never called): drafts ready, hot leads, run finished/failed, discovery paused, join results; staff crash alerts.
2. Reports has no link anywhere (only by typing `/reports`).
3. Banners cut to four: missing read-only (access ended), access ending in 7 days, platform announcement, stuck run / worker not running, country rules off, superadmin viewing banner with Exit.
4. Delete a lead (`/companies/{id}/delete`), suppress person/company (`/contacts/{id}/suppress`, `/companies/{id}/suppress`), policy skip (`/policy-skip`), record consent (`/contacts/{id}/consents`).
5. Members lose what the server allows: add to Do not contact (members hold SUPPRESSIONS_WRITE), campaign activate/pause (CAMPAIGNS_WRITE), Plan & credits, ask for credits, read the member list. Superadmin viewers cannot read Sender profile, Limits, Team, Do not contact.
6. Open roles on the lead page + "Check again" (`POST /companies/{id}/open-roles`, `research.open_roles`), YC "Work at a Startup" links (`yc_jobs`, `YcJobsLink`), Jobs' Apply / no-contact / searching state, paging past 100, "From their careers page" source line.
7. Week KPIs and quality figures (`/reports/daily`): approved this week, new leads, 14-day series, flagged %, catch-all share, cache reuse, companies worked on; fit histogram and "below your minimum" hint (`/reports/fit`).
8. Plan allowances (seats, mailboxes, active campaigns) not shown.
9. Country rules: cannot add a country; incorporated-only and address-source rules not editable; "Release leads the rules no longer hold" only while rules are off.
10. Bulk "Release all" (`/companies/release-holds`) and "Resume at" chooser on one hold.
11. Outcome links open an unfiltered list; Leads lacks hold, plan, outcome, country filters, saved views and the per-lead credits column.
12. Lead page cannot edit name, country, priority, campaign; research notes not on lead page; journey credits per stage and "what happens next" gone (`/journey`).
13. Engine chip only running/stopped (no queued/running/stuck); Reports lacks 1-year period; customers no longer see vendor credit breakdown / vendor failures (staff only, not recorded as deliberate).
14. Open role beside a note lost its link and place.

Present: matching-roles filter, writing quality, holds report, where good leads come from (Reports), lead activity, toasts, account/credit/removal email landings, forget a person, remove my data, waiting for credits, budget per lead, extra credits, invite, join code, approve/reject join requests.
