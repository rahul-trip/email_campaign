# Design references, part 2: restored features (Stitch project 13658747076910735734)

Screens that restore features the first redesign dropped (`web4/audit/SCREENS-NEEDED.md`, section A).
Project: https://stitch.withgoogle.com/projects/13658747076910735734 · design system `assets/13506404391902959021`
("Outbound Dual-Mode (existing palette)"). PNGs are 1500 px wide. Every screen is also listed in
`../manifest-part2.json` (HTML exports not saved yet: `html_saved: false`, Stitch file name given).

Builder rules that apply to every screen:
- Map colours to the project tokens; Stitch's HTML uses its own Material palette (amber renders peach #ffdcbc,
  "secondary" is teal #006a61, Pass pills look mint). Amber = #A16207 on #FDF3DC; Pass = #047857 on rgba(4,120,87,0.10).
- Canonical shells: Customer Search = 74/75; Job Search = 81.

| File | Screen title | Stitch screen ID | Entry | Restores |
|---|---|---|---|---|
| 70-get-started-choose.png | Get started — choose a workspace | b8ac1f00e5744df5a15d635be39e500c | A1 | workspace chooser, Admin console link for staff |
| 71-get-started-create.png | Get started — create a workspace | b8bd56d36a764a12a71397b04d8a2b8b | A1 | create workspace and pick its permanent kind |
| 72-get-started-join-code.png | Get started — join with a code (enter + waiting) | a4b4c5e9d37d41b1851e0a0807eea802 | A1 | join with a code, waiting state (build without "Withdraw": no server route) |
| 73-get-started-workspace-deleted.png | Get started — your workspace was deleted (ask + sent) | dbe0db59b829411bb1805bc6e13386db | A1 | ask for a new workspace (sent-state copy overridden: no "one working day") |
| 74-shell-switcher-account-menu.png | Shell — workspace switcher and account menu open (CS) | eadad07a2a434783887c4ae697fed85f | A2 | workspace switcher, account menu with theme and Admin console |
| 75-shell-notifications.png | Shell — notifications panel open (CS) | 66587a591ad34fc0a00e91382e118914 | A2 | notification bell |
| 76-shell-command-palette.png | Shell — command palette open (⌘K, CS) | 0b34c7a469b34c3d974d337d5297bb92 | A2 | ⌘K palette (pages incl. LinkedIn, Triage, Reports) |
| 77-banners-engine-chip.png | Banners and engine chip — states board | 8eeb90949f84441294542de1e54c9393 | A3 | all banners, engine chip states (chips are single-line when built) |
| 78-searches-engine-control.png | Searches — engine control | f374cf9b578e45548b30cd664bd861b5 | A4 | stop/start engine with confirm, stopped and stuck states (no retry time, no stopper name) |
| 79-account-detail-full-cs.png | Account detail — full page (CS) | 99cb40bb1b36450b97c19b350674f40e | A5 | research, override and qualify, people menu, plan, LinkedIn list, shared directory, calls, values kept, danger zone |
| 80-account-edit-drawer-cs.png | Account detail — Edit drawer open (CS) | 82715bed82ab4c49a260da28eb69084a | A5 | edit name, country, priority (1/5/9), campaign |
| 81-company-detail-js-extras.png | Company detail — Job Search extras | 2199825f84b64452a27be804c0ff00de | A6 | open roles, Work at a Startup link, outcome (4 real values only), proof page card (no put-back-up) |
| 82-proof-page-editor-js.png | Proof page editor (JS) | df18dd25ca7d44cc92b3b2bcb7e0b71f | A7 | full proof page editor, claims check, revert, preview (taken-down copy overridden) |
| 83-linkedin-messages-cs.png | LinkedIn messages (CS) — master-detail (regenerated) | a9da9b553fa9465dbc63ed846e90bc66 | A8 | LinkedIn queue with one primary "Copy & open LinkedIn" |
| 84-what-to-do-next-cs.png | What to do next (Triage, CS) | ddfb76bf6f49421cbce581f6eafc6a09 | A9 | triage with filters, skip with undo, empty state |
| 85-reports-cs.png | Reports (CS) | 8dde22a7bb164e97b52861b37c86b463 | A10 | week tiles, 14-day chart, funnel, sources, fit histogram, ruled out, writing quality, outcomes |
| 88-needs-you-holds-cs.png | Needs you — holds, resume at, release all (CS) | afec29b4820541469f81e9581ebb2ca6 | A12 | Resume at chooser, Release all LinkedIn holds, skip the country rule (reason + from step), next automatic try |
| 91-setup-check-cs.png | Setup check — items with one fix each (CS) | d7419c4ee22c49caa9f62c56dc2bfc12 | A15 | setup items list with status and one fix each, reachable after setup (Settings › Setup check) |
| 92-campaign-gate-cs.png | Campaign gate — create your campaign with templates (CS) | f5937d7affa248408f96491a58724d05 | A16 | campaign gate with three starter templates, write your own, Suggest from my profile |
| 93-job-search-gate-js.png | Job search gate — what are you looking for? (JS) | 0201ec5bba584f15bf7a6954fe666778 | A16 | job-search gate: roles, places, titles to write to, optional company detail; finish-setup state |
| 89-accounts-filters-views-cs-fl-superseded.png (SUPERSEDED, Flash Lite) | Accounts — more filters, views menu, credits column (CS) | e2d03888c4f3465ba3d0471a8c1d934c | A13 | Hold, Plan, Outcome, Country filters; views menu open (preset views with counts); per-account credits column |
| 86-today-activity-plans-cs-fl-superseded.png (SUPERSEDED, Flash Lite) | Today — with activity, plans and campaign (CS) | 5924eb72b9fd45689eda0601860125f3 | A11 | week figures strip, What happened feed, Plans due, LinkedIn-ready strip, active campaign card with fit histogram, Needs you card |
| 86-today-activity-plans-cs.png | Today — with activity, plans and campaign (CS) | 388b4958e3cf45d5a4763951d2970518 | A11 | week figures, What happened feed, Plans due, LinkedIn-ready strip, active campaign with fit histogram |
| 87-today-calm-js.png | Today — calm, with activity and plans (JS) | 42920c89aab84394ab1e26d769dc2734 | A11 | JS Today: What happened, Plans due, LinkedIn ready, your search with fit histogram, this week |
| 89-accounts-filters-views-cs.png | Accounts — more filters, views menu, credits column (CS) | ed0c3719f4db4074bc37880de765221b | A13 | Hold, Plan, Outcome, Country filters; views menu open; per-account credits column |
| 90-profile-sources-js.png | Settings › Your profile — sources and redraft (JS) | 97095d5ce8824bdfac7b4bd15b759b63 | A14 | several GitHub accounts and websites, LinkedIn PDF, other documents, Add all found, Draft my profile again, fill with your own chat assistant |
| 94-policies-country-rules-cs.png | Policies & privacy — country rules on, add a country (CS) | ac847a5731df46edb7d45026ab6f24f5 | A17 | country rules table, Add a country dialog (rule, incorporated-only, address sources, footer + preview, reviewer), release leads the rules no longer hold |
| 95-onboarding-welcome-all-set.png | Onboarding — welcome and you're all set (both modes, best) | d0770ba4b6584b32b0478fb52a3017cb | A20 | onboarding welcome (5 steps, CS words) and finish with next steps (JS words); GEMINI_3_8_FLASH. Override: "Finish later" on one line |
| 96-guided-tour-step-cs.png | Guided tour — step 2 of 6, To approve (CS) | 30ce1d3426974748817cb6a5ea7616ce | A21 | tour step: spotlight on To approve, Step 2 of 6, Skip tour / Back / Next; GEMINI_3_8_FLASH. Overrides: add the 55% scrim (not rendered); popover must not cover the page heading |
| 97-not-found-workspace-cs.png | Not found — inside a workspace (CS) | f38d49b87c2045d68d1986e6769af27d | A22 | not found inside the shell, Go to Today / Open Accounts, ⌘K hint; GEMINI_3_8_FLASH. Override: drop "or archived" from the body |
| 98-jobs-open-roles-js.png | Jobs — open roles and Work at a Startup (JS) | 9646a4cde1dc407f8886853817e9673b | A18 | Jobs page: close/related/all filter, role rows with place, contact state, Open the role; Work at a Startup card (yc_jobs); default model. Overrides: drop page-wide "Check again" (no route; only per company); "Review note" is the only primary, only on a row with a draft; contact ready = "Someone to write to"; remote is Remote / On site / nothing (no Hybrid, no Remote OK); "from their careers page" when source is page |
| 99-plan-credits-cs.png | Plan & credits — admin and member views (CS) | 0494e3a661574a3d93f0d105a7664f1c | A19 | Plan & credits: credits left, where they went, ask for more, allowances, access; default model. Overrides: breakdown groups are Reached / Researched / Earlier per-call charges (not Research, Finding people, Writing); one page for admins and members (members see and ask too; no admin-only control), the member side panel is an annotation only |
| 100-admin-plans-readonly.png | Admin — Plans, read-only for a platform admin | ceed7f1d761b4ef086a6d580b9b5f6c1 | A23 | Admin console Plans read-only (can_edit false), ask a superadmin, credit value, 4 + 6 per lead; GEMINI_3_8_FLASH. Overrides: features are discovery / directory_bypass / follow_ups / auto_send (no LinkedIn messages, Chat apps); "Searches" row is Active campaigns; numbers are illustrative, render the served catalog; customer overrides still beat the plan |

Superseded when they appeared (2026-12-07, first copy wins): 4d377b0f19b14c808f6e0d9c1f86425f (Jobs, best), ec8adecf5a9240b993a883342191f4ea
(Plan & credits, best), b1be8939477c4b04a7f3da36b4f6f71b (Onboarding, unset model; d0770ba4 is final), aeb75aea2679491c8c182452f231f195 and
80f85434f56547e0aca7cc58f0bf4267 (Accounts resends; ed0c3719 is final).

Not the spec (kept, not deleted): 579139f3159c462d94d43889a6f66f37 (first version of 77) and
1cccc895667b4b2dbf0a6c728a12f81a (first, timed-out LinkedIn generation; duplicate of 83).

Also not the spec: 5924eb72b9fd45689eda0601860125f3 and e2d03888c4f3465ba3d0471a8c1d934c (Flash Lite, superseded by
388b4958 and ed0c3719), a011e8f2646e470baf0ba2d92d5482a3 (Flash Lite profile, never used), 924ba8c587364c62baa1e0457b54dde1
(Flash Lite Today JS), 6c74adcd46c74f51bbd52581f1ebdea1 (best-model duplicate of Today JS 42920c89). Owner rule: best model only.

Pending in Stitch at hand-back (2026-12-07 ~19:36 IST; all sent with the default/best model, all timed out; prompts in
`pending-prompts.md`): two resends of entry 13 Accounts (duplicates of ed0c3719 when they appear: mark superseded),
entry 18 Jobs (JS), entry 19 Plan & credits (CS), entry 20 Onboarding welcome + all set. Not started: entries 21, 22, 23.
Note: list_screens lags by an hour or more; a timed-out generation usually appears later.

Update 2026-12-07: every generation in flight has now appeared; entries 18, 19 and 23 are delivered as 98-100. Nothing is pending in Stitch.
