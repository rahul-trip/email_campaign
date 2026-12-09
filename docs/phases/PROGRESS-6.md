# Phase 6 build progress

A running note of what is built and what is left, updated with every commit. The phase documents say what each step must do; this file says where the build stands. Last updated: 2026-12-09.

Branches (each built on the one before): `phase-6/tenancy-foundation` (6a) → `phase-6/identity-and-access` (6b) → `phase-6/onboarding-and-mailboxes` (6c) → `phase-6/plans-limits-admin` (6d, then 4a and 6g on the same line of work). Nothing has been pushed unless noted.

## 6a, 6b, 6c — code complete

Gates still open, none of them code: database roles in Supabase and a rehearsal on a production copy (6a); a transactional email provider and a deploy (6b); live checks with real Microsoft 365, Google and IMAP mailboxes, plus Google and Microsoft app verification (6c).

## 6d — plans, limits and the admin console

**Done**
- Browser tests (`web2/e2e/credits.spec.ts`): a customer over its allowance waits and the admin's grant in the console adds the lead; a superadmin opens a workspace read-only. Members tab (role, remove) and Force reconnect on a mailbox, both audited.
- 6d.1 schema (0012), 6d.2 entitlements and once-per-lead charging, 6d.3 waiting and resuming, 6d.5 admin API, 6d.7 customer screens.
- 6d.4 vendor keys in the database (0013): encrypted, versioned, masked, audited reveal, rollback, pause, hot reload in the worker, `vendors import-env`, and monthly spend caps that pause a vendor.
- 6d.6 admin console: Overview, Customers, Customer detail, Users, Plans, Vendors and keys, Settings, Audit log.
- 6d.8 notices: 80% and 100% of a step, access ending and ended, credits granted (to workspace admins); credit requests and vendors paused by their cap (to platform staff). Sent once each, by the worker's periodic pass.

**Left**
- *Test a key* has no cheap check for Scrubby and Enrichley (the catch-all resolvers); they are tested by first use. The tests use fakes, so the real calls still need a live check.
- A browser test of "extending access reopens a read-only workspace" (the API test exists; the e2e server cannot start a workspace past its access date).
- An admin tour section (the console has no tour yet; the `data-tour` targets are in place).
- Resending a customer's pending invitation from the console (the customer's own admins can do it in Team).
- Gate record: two pilot customers, and recorded spend against vendor invoices within ±5%.

## 4a — opt-outs and hard bounces

**Done:** rule classifier, `InboxSync` tick job, opt-out and hard-bounce handlers, tests on fixture mailboxes (SQLite and Postgres).

**Left:** a live-mailbox check of both cases (the 4a gate). Everything else in Phase 4 is after the alpha: the model classifier, positive, question, referral and out-of-office handling, soft-bounce retry, follow-ups, the reply webhook and the Replies screen.

## 6g — verified lead directory

**Done** (migration 0014, tests on SQLite and Postgres):
- Platform tables for companies, people, addresses, observations, reports and removals; the app role can read served facts only, insert observations, reports and removals, and cannot read who contributed or reported (a Postgres privilege test).
- Rules (`domain/directory.py`), repositories (`db/repositories/directory.py`), `DirectoryFinder` first in the waterfall at price 0 with a ledger row per lookup, contributions from the email stage, the directory's email pattern when a company has none.
- Skip the directory per lead, only with the `directory_bypass` ability (refused on the server otherwise).
- Reports stop an address being served at once; staff accept or reject them; an accepted one is never learned again.
- Forgetting a person clears their observations and reports, removes them from the directory and blocks adding them again; facts expire after 24 months.
- A periodic pass folds observations (`DirectoryService.run`, in the worker).
- Admin "Lead directory" screen (size, hits and savings this month, reports to decide, history of one fact) and the lead page card (badge by month, report, skip).
- A report on an address or "no longer works there" also marks the address invalid in the reporting workspace.
- The public "Remove my data" page with an emailed confirmation (migration 0015), and `outbound directory backfill --since DATE [--apply]`.
- The gate test: a person verified for one customer costs the next no finder call (`tests/db/test_pipeline_e2e.py`).

**Left:**
- Reconfirmation by a verifier or search, on a button and on a schedule, metered to an internal `directory` workspace. Today staff accept or reject a report by hand and nothing is re-verified on a timer.
- Contributions of people and companies beyond addresses and patterns: titles are kept, but LinkedIn profiles, legal entity and registry numbers are not contributed.
- The opt-in setting for operator-typed contacts has no screen (the key `directory_share_operator_contacts` is read, default off).
- Hard bounces and "no longer works here" replies disputing facts automatically (4a suppresses the address in the workspace only).
- Accuracy per source and reporters' track record on the admin screen; down-weighting repeat false reporters.
- Hashed removals by LinkedIn URL or by name and domain (only addresses are hashed).
- The legal checklist before the public launch (6f).

## Left points worked on (2026-10-28)

Built: the console's **Test** button per vendor (one small real call with the stored key), a *key refused* flag and a once-a-day staff email when a vendor rejects our key three times in a day, and the run-level "find emails with the vendors" option. **Decided not to build** the lead page's *Reconfirm* button: every address the directory serves is already checked by the verifier before it is used, so a second button would repeat that check.

## Follow-up changes after the PR (2026-10-27)

Small changes asked for while testing, on branch `phase-6/lead-page-and-profile-upload`: LinkedIn lookup for every person (automatic for ten per lead in research, plus a button), **Find email again** per person (migration 0016), research no longer limited or cut short and shown in sections, the whole sender profile from a downloadable JSON file, timestamps and an email history on Review and across the lead pages, the intake webhook's request body and an example, and staff browsing, adding, editing and removing directory entries and company patterns. The manual and tour are updated.

## Owners, platform invitations and join requests (2026-10-28, 6h)

Branch `phase-6/owners-and-join-requests`, migration 0017. There is no separate owner role: a workspace's creator is an admin, and any admin decides requests.

Built:
- Platform admins invite someone to Outbound with no workspace (`/api/admin/invitations`, a card on the console's Users page; the token has no workspace).
- After accepting, the person makes a workspace (`POST /api/me/workspaces`, they become its admin) or asks to join one with its **join code** (`POST /api/me/join-requests`, a random 8-character code on `workspaces`, not the slug; 10 wrong codes an hour; an admin can replace it).
- Admins are notified in the app (the bell, `notifications` table) and decide under Settings → Team (`/api/team/join-requests/{id}/approve|reject`, choosing member or admin). The requester is notified and, once approved, the workspace opens.

**Left:** an email to admins about a new request (only the bell today); transferring or sharing the creator's role is just making another admin; a person cannot cancel their own request; no limit on how many workspaces one person may create.

## Discovery and qualification (2026-11-06)

Branches `phase-6/discovery-brief` (migration 0018), `phase-6/discovery-sources` (migration 0019) and the later ones in the plan. Discovery used to make one web search and add every new domain as a lead, scoring fit only after full research. It now works from a brief and screens before adding ([ADR 0031](../technical/adr/0031-multi-source-discovery-screened-before-intake.md)).

Built:
- **The brief.** Each campaign has an editable ideal-customer brief (`campaigns.icp_brief`). A model drafts it from the campaign and the sender profile, and the operator edits it on the Campaigns page under **Who we look for**.
- **Sources.** Discovery looks in the Y Combinator directory (a public mirror, free) when the brief is after start-ups, and (branch `phase-6/startup-indexes`) in the Tech.eu Funding Explorer (free, CC BY 4.0) when the brief also takes in Europe; India briefs match YC companies in India's start-up cities, and every brief region gets a list search aimed at it. Tech.eu is not live-checked ([R-64](../technical/tech-debt-and-risks.md)). It also searches for pages that list many companies like the wanted ones and reads them with a model.
- **Screening.** Everything found is merged, screened against the brief in batches, and only fits become leads. Every company is kept with its verdict (`discovery_candidates`) and shown on the run's page, and **Make a lead** promotes one.
- **Qualification** (`phase-6/discovery-qualification`). Research judges each lead against the brief criterion by criterion, with evidence and source, why now and risks; the score is computed in code (`outbound/domain/qualification.py`) and the breakdown is shown on the lead page. A discovered lead whose own site meets a disqualifier stops after the site read.

- **More sources and their record** (`phase-6/discovery-more-sources`). Companies House advanced search (UK briefs with SIC codes) and Exa (company search and lookalikes of example customers and qualified leads, behind `EXA_API_KEY`) are discovery sources. Each source's 90-day record (named, leads, passed the fit gate) orders the sources and sizes their share, and Reports shows it as *Where good leads come from*.

**Left:**
- People Data Labs company search (optional in the plan; not built).
- Live checks of Exa and Companies House advanced search ([R-30](../technical/tech-debt-and-risks.md)).
- Minor findings from the final review, deferred:
  - **Make a lead** with no manual credit says "not added" though the row is queued (a second click queues a duplicate).
  - Intake races are stored as *Does not fit* instead of *A lead already* / *waiting for the next run*.
  - Website searches per run are not capped.
  - Screening's fallback to word matching when the model fails is not logged as a warning.
  - Usable model values are dropped: a score of `72.0`, a founded year as text, and ids like `m1`.
  - Exa `find` ignores `limit` and drops example sites given with `https://`.
  - One malformed Exa or Companies House item can fail that source.
  - Source records count not-yet-researched leads as misses.
  - Search URLs are unfenced in the extract prompt, and the evidence link isn't checked to be `http(s)`.
  - The run page's per-search new/already lead counts are always 0, and a candidate's lead link breaks after the lead is deleted.
  - `Discovery` lacks `screened` and per-source counts.
- A live run against real keys to check that the YC mirror is fresh and that the planned searches read as intended.

## Lead quality (2026-11-16)

Found by reading the VM's worker log and database (read-only) and written up as a plan of small branches, each branched from the one before where they touch the same code. Done: `phase-6/model-reply-budget` (migration 0020, R-35): discovery's model calls are no longer cut off, and a company the model could not judge is kept for the next run instead of rejected. Done on `phase-6/directory-sources` (R-36, stacked on that branch): the Y Combinator directory matches by word and stem and no longer returns 0, and neither it nor Exa repeats companies found before. Done on `phase-6/funnel-report`: `outbound report funnel`, `GET /api/reports/funnel` and a Reports card (the baseline for everything below). Done on `phase-6/brief-and-scoring` (R-37): a brief with no must-haves is judged by its summary, type and size; thin briefs and non-job titles are flagged and a thin brief is drafted once more. The first four branches are merged (#47 to #50). Done on `phase-6/lead-quality-part-2`, one PR for the rest: emails go only to decision-makers or people the operator chose, research follows the site's team links and searches for people when the site names no decision-maker (R-38, closes R-21); Scrubby uses its real deep-verification endpoints and a resolver outage is a failure to retry, not a verdict (R-39); the copy reading-grade limit is 12 (R-40). After deploy: press *Find email again* on the leads held for a catch-all; Enrichley answers 403 to its key and needs the account checked.

## Operator experience (2026-11-16, migrations 0021–0023)

Done, on branch `phase-6/operator-experience` (one commit per point): the Runs form loses "Leads per stage" (and a queued run keeps `skip_directory`, R-41); Needs attention gets **Find email again** for catch-all holds, per lead and for all; the lead, run and report pages use collapsible cards, closed by default; each vendor call records what it asked and got (`provider_calls.detail`); the lead's timeline becomes **Activity**; one active campaign per workspace, a paused campaign's leads wait, and a workspace without a ready active campaign sees a "Create your campaign" gate; hot (above 80) and cold leads, with the optional automatic approval of cold drafts (off by default, [ADR 0033](../technical/adr/0033-cold-drafts-may-be-approved-without-a-person.md)); automatic discovery about four times a day and stopped while Review holds 50 drafts; the bell reports what runs and leads did.

Not checked live: nothing here has been deployed or run against the real vendors. Open: a migration test for the "keep the campaign with the most leads" rule (0022); the Journey page does not show the new "what was asked" text yet (its API carries it); only Review sorts hot leads first.

## Account deletion (2026-11-17, branch `phase-6/delete-account`)

Done: a person deletes their own account (Settings → Your account, password required) and a superadmin deletes any account (console → Users). Hard delete; mailboxes disconnected; a sole member's workspace suspended; the last admin of a shared workspace and the last superadmin are refused. No migration. Not checked live: a Google mailbox's grant revocation on delete. Open: no purge of a suspended workspace left behind.

## People placement (2026-11-17, branch `phase-6/people-placement`, migration 0025, R-42)

Done: every person a search finds is placed at the company by rules (`domain/placement.py`) and, for the unsure, one model call per lead; people who work elsewhere are kept as `not_here`, never worked on and not added again; the lead page shows why, can set someone aside or bring them back, and **Check who works here** re-checks a lead's people. Not checked live: the model's verdicts on real profiles; run `check-people` on `quantra-energy-2` after deploy and read the result before trusting it on every lead. Open: no script yet to re-check every lead in a workspace at once.

## LinkedIn messages (2026-11-17, branch `phase-6/people-placement`, migration 0026, R-43)

Done: the contacts step writes a connection note and a follow-up for each confirmed decision-maker with a LinkedIn profile, before any email is looked for; the lead page has a LinkedIn card and the nav a LinkedIn page (copy, edit, rewrite, skip, mark sent); marking one sent holds the lead's email as `linkedin_contacted`, released to the email step, and the email then mentions it. Nothing is sent to LinkedIn. Not checked live: draft quality on real research. Open: setting someone aside as not here does not skip their unsent draft (R-43); the 200-character limit is not a setting.

## Fewer vendor and model calls (2026-11-17, same branch)

Done: LinkedIn profile lookups in research ask for five people per search (a lead with ten people: 2 searches, was 10); **Check who works here** reads profile headlines five people per search (was one each); LinkedIn drafts for a lead's people are one model call (was one per person, up to three), with one more call only for the drafts the checks reject. Related questions now share one model call with one output schema: the site call also returns the people on the team pages (given in their own block with their own length cap, so nothing is cut short or sent twice), and the news call also answers the campaign's questions and the hiring and tech signals. Research makes 3 model calls instead of 5 for a typical lead.

## AI credits (2026-11-18, branch `phase-6/ai-credits`, migration 0029, ADR 0034, R-50)

Done: one balance of AI credits per workspace replaces per-step limits. Plans Free (100), Starter (2,000) and Pro (10,000); superadmins edit them, the default and the credit rate (`admin.plans`); platform admins grant AI credits and set model charges. Every metered call stamps `provider_calls.credits_milli` (model calls at the admin's charge per million tokens, others at cost ÷ rate); past calls are not converted. Paying stages wait in place without credits; rewrites and discovery are refused. Customers see AI credits everywhere (web3, API, CLI, notices); the console shows staff the dollar cost beside them. Budget per lead and console vendor caps are in credits. Verified: 2,286 tests on SQLite, ruff, mypy, import contracts, web3 typecheck/build/parity.

Gates still open: set the live model's charge after deploying 0029; the migration on a copy of production data (Postgres); the browser suite (`npx playwright test`) for the changed credit, admin and auth specs.

## AI models in the console (2026-11-18, branch `phase-6/ai-models`, decision 39)

Done: Vendors → AI models adds a model with provider type, model name, base URL, its own encrypted key, temperature, max tokens, reasoning effort and AI-credit charges; staff choose the default and writer models, live from the next call (`VendorService.effective_settings` via `_model_update`); each model can be tested. No default chosen: the LLM_* settings apply as before. Dialogs now scroll on short screens. Gate: choose the production default model and set its charge after deploying.

## Deleting a customer (2026-11-18, branch `phase-6/model-test-fix`, no migration, R-51)

- [x] Console: **Delete the customer** (typed name), closed at once, restorable for 30 days or purged now; the worker purges what is due, keeping the tombstone, plan, credits, costs and audit log. Members keep their accounts.
- [x] A person left with only deleted workspaces asks staff for a new one; staff approve or dismiss on the Overview.
- [x] Fixed: 204 answers no longer show an error in web3 (deleting a user or an account).
- [ ] Live check on the VM: delete a test customer with *now*, confirm the Supabase role may delete every purged table.

## Outcomes first (2026-11-19, branch `phase-6/outcomes-first`, migration 0030, ADR 0036, R-53)

Normal drop-outs ("no decision-maker found", "no email we could prove") are no longer shown as failures. `failure_kind` on a failed lead; outcomes are asked again 24 hours later, 3 tries, then screened out; a broken step gets 5 tries. Every lead is in one bucket (`domain/outcomes.py`). Sidebar: Emails ready, Hot leads, Needs a decision (neutral badge, only what a person can unblock). Today leads with the emails ready (approvable there) and the hot leads, with a grey "Behind the scenes" bar. Hot leads list best fit first and includes a hot lead nobody could email. Open: look at it with real data on the deployed workspace; the Today mockup is in Stitch (see [phase 6i](phase-6i-outcomes-first.md)).

## Hot leads and decisions (2026-11-19, branch `phase-6/hot-leads-and-decisions`, no migration)

Hot leads page revamped (search, hot, no/has email, fit, country, sort; folding rows; `GET /api/linkedin` gained the filters); Hot leads sit above Needs a decision in the sidebar; Needs a decision rows show fit, why it fits, tries, person, source and credits, with a retry hint, Details, filters and sort; Today's Hot leads are a compact sideways strip. Shared controls in `web3/src/ui/filters.tsx`. Open: a Stitch mockup of the Hot leads page was requested and had not appeared; look at the page with the live workspace's data.

## Latest Stitch screens (2026-11-19, branch `phase-6/stitch-light-screens`, no migration, web only)

Followed the newest screens in Stitch project `538951827606035367` (`01 - Onboarding`, `02 - Empty Workspace`, `03 - Action Modal`, `04 - Active Feedback`). The app already used the Airborne Engine tokens, so this is layout only. Welcome: goal cards on the left, a labelled example draft with the five-step pipeline on the right. Empty Today: a *Create your campaign* button, placeholder tiles, starter cards with who, where, size, signal and rule-out. Discovery runs: a live-run card (six steps, progress, what it found, credits so far, cancel) and *While it runs* (drafts waiting, start reviewing). The run drawer already matched (count, sources with 90-day pass rate, estimate); only its title changed. Not copied, because the product does not do them: choosing sources by switch, 25/50/100 companies (the API takes 1 to 50), a smart suggestion row, a live "ingestion feed", invented numbers, sample-data mode, a two-step onboarding. Browser test: `web3/e2e/runs-live.spec.ts`. The Hot leads, mobile Hot leads and Needs a decision mockups were never produced by Stitch; those pages were built from the tokens.

## Phone swipe rows, compact filters, lead page order (2026-11-19, branch `phase-6/mobile-swipe-and-filters`, no migration, web only)

On a phone: Hot leads are swipeable snap cards; Emails ready gets a swipeable row of the waiting emails above the one being read; Today's ready emails are a swipeable row of up to ten (the wide layout still shows the best three), as the Hot leads strip there already was. The shared filter bar (Hot leads, Needs a decision) is one line on a phone, the search and a Filters button with a count, and opens the chips, menus and sort underneath. The lead page is reordered: Research first, then Emails, People and addresses, Add a person, LinkedIn, Shared directory, Vendor calls, Activity. Research is rebuilt as a header (fit ring, reason, chips) and four blocks (how well they fit as criteria cards grouped by kind, with Why now and Risks; what we learned; in the news; your questions), following the lead screen in the Stitch project. Browser tests: `hotleads-mobile`, `review-mobile`, `lead-research`.

## Logo (2026-11-19, branch `phase-6/logo`, no migration, web only)

The app's mark is **The Infinite Vector** (Stitch board "'O' Monogram Exploration Board", variation 3D), chosen by the team from four concepts in the Stitch project. `web3/src/ui/Logo.tsx::LogoMark` replaces the lightning-bolt badge in the sidebar, the sign-in and public pages, the setup flow and the admin console; `web3/public/favicon.svg` is the first favicon the app has; `--teal` is a new colour token. See [docs/design.md](../design.md) "Logo". Browser test: `web3/e2e/brand.spec.ts`.

**Design system v1.0 (2026-12-04, branch `phase-6/design-system`).** [docs/design.md](../design.md) now describes web3's own system (it still described web2's): both themes' colour tokens, the type scale, radius by role, elevation, motion, components and logo. New tokens fill the gaps that code had been writing by hand: `text-page`, `text-stat`, `text-lead`, `text-body-lg`, `rounded-card`/`rounded-control` as utilities, `teal`, `scrim` and `staff`. Every hard-coded font size, palette class and hex colour in `web3/src` now uses them, and `npm run check:tokens` (`web3/scripts/check-tokens.mjs`, in CI) stops new ones. Both Stitch design systems ("Outbound Warm Dark", the default, and "Airborne Engine", light) were updated from the page.

## Live-site layout audit (2026-11-19, branch `phase-6/live-audit-fixes`, no migration)

Signed in to the deployed app and went through every screen on a laptop (1440) and a phone (390) with Playwright, checking overflow, off-screen controls, console errors and tap targets. Fixed: the Leads page scrolled sideways as a whole (a hidden "Links" label inside the table's scroll frame, which was not a positioning boundary); a long link in a lead's note spilled out of its card and stretched the Journey tab (`Facts` and the Notes card now wrap such values); the setup header was too wide on a phone; Discovery runs and the country rules were tables that ran off a phone (cards and stacked blocks now); a wall of "Nothing found either way" cards on a lead is one short list per group; the people's `StageFailure:` class name showed in stored error text (the runner stops adding it for a stage's own messages, and the screens strip it from older rows). Left as they are: the Cloudflare Web Analytics script the tunnel injects is blocked by the app's content policy and logs a console error on every page (switch Web Analytics off for the hostname in Cloudflare; loosening the policy is not worth it); a few website icons from DuckDuckGo answer 404 and fall back to initials. The admin console was audited the same way: no overflow or errors on any of its nine pages; on a phone its banner was cramped over two lines, its section links were 32px, and the Customers, Users and Vendors tables ran off the screen, so those lists are labelled blocks (the new `StackTable`) and the other two (Lead directory, Audit log) stay scrolling tables. Browser test: `web3/e2e/layout.spec.ts` (no screen scrolls sideways, and no positioned element escapes its scrolling frame). `web3/e2e/admin-mobile.spec.ts` covers the console on a phone.

## Today's emails row loaded last (2026-11-19, same branch, no migration, R-54)

On the live site the emails row of Today appeared about 14 s after the rest of the page: `GET /api/review` took 11.7 s and sent 689 KB for 44 waiting emails, because the queue was read a few rows at a time for every email (about six queries each, with the database 30 ms away) and carried each lead's whole research record; the other requests queued behind it. The queue is now read in six queries however long it is; `GET /api/review` takes `limit`, `best` and `slim`; the status answer has `waiting_hot`; Today asks for its ten best, slim, every 30 s, shows placeholders while they arrive and takes its "N are hot leads" from the status. Browser test: `web3/e2e/today-fast.spec.ts`; backend: `tests/db/test_review_queue.py`.

## Company logos on the lead page and Emails ready (2026-11-19, branch `phase-6/lead-logos`, no migration)

`LeadIcon` (the website's icon, initials when it has none) gets a large size and now marks the lead on its own page (beside the name, in the heading), on each Emails ready queue card (the fit ring moved to the right, as on Hot leads), in the reader's header (it showed initials before) and on Today's email cards. Browser test: `web3/e2e/lead-logos.spec.ts` (the icon service is stubbed).

## LinkedIn ready, and the notifications panel on a phone (2026-11-19, branch `phase-6/linkedin-ready-and-bell`, no migration)

The Hot leads page is renamed **LinkedIn ready**, beside Emails ready (same `/linkedin` path; "hot lead" still means a fit above 80). On a phone the notifications panel hung from the bell, which is not at the screen's edge, so it ran off the left side; it was also see-through. It now spans the screen with a gutter under the header and is solid; larger screens keep the dropdown. Browser test: `web3/e2e/notifications-mobile.spec.ts`.

## The worker for 10–15 workspaces (2026-11-19, branch `phase-6/worker-scale`, no migration, [ADR 0037](../technical/adr/0037-one-worker-process-leads-in-parallel.md))

One worker process, sized for about 15 workspaces. In order of the commits: `scripts/lead_timings.py` (read-only: where a lead's time goes, the slowest calls); leads of a stage in parallel inside a run (`Runner(lead_concurrency)`, delivery stays one at a time); each lead carried through every stage back to back (`lead_flow`) so the first drafts come early; a two-minute light check for due leads and an immediate look after a pass that moved leads (the 15-minute tick keeps the mailbox work); searches made together inside a lead's research (`stages/together.py`; the meter's cache already covers repeats across runs); staff may choose a faster research model (Vendors → AI models → Use for research, `LLM_EXTRACT_MODEL`); settings `WORKER_THREADS` 6, `WORKER_LEAD_CONCURRENCY` 4, `WORKER_DATABASE_POOL_SIZE` 8, `DATABASE_POOL_TIMEOUT`; a tick a whole interval late goes before the queued run; `worker_status` every minute and a Worker card on the admin Overview (a heartbeat row in `platform_settings`, `id = 'worker'`).

**Measured with `scripts/worker_load.py`** (fake vendors, every call 300 ms, 8 workspaces of 12 leads, SQLite): the first draft of a workspace after a median of 40 s with four threads and one lead at a time, stage by stage, and 3 s with the new settings; every run done in 68 s, and in 19 s with the new settings. It shows how the work is scheduled, not how fast Postgres or the real vendors are.

**Open (live checks):** after the deploy run `scripts/lead_timings.py` against the live database and compare (time per lead, time to the first draft); confirm the worker's database clients plus the api's stay under the pooler's limit (`pg_stat_activity`; lower `DATABASE_POOL_SIZE` to 3 on a small plan); watch vendor 429s (`provider_retry` lines) at 4 leads in flight and lower `WORKER_LEAD_CONCURRENCY` if they appear ([R-55](../technical/tech-debt-and-risks.md)).

## MCP server for workspace admins (2026-12-01, branch `phase-6/mcp-server`, migration 0032, [ADR 0038](../technical/adr/0038-mcp-server-for-workspace-admins.md), decision 44)

Chat apps (Claude, ChatGPT, Cursor, Claude Code) read a workspace admin's workspaces through an MCP server at `/mcp` in the API process (official SDK `mcp` 2.x, Streamable HTTP, JSON; stateless at first, with sessions since 2026-12-02, [ADR 0039](../technical/adr/0039-mcp-sessions-so-apps-refetch-tools.md)). A bearer token names a person; each call opens only a workspace they are an **admin** of. Nineteen read tools call the web app's own route functions (`outbound/api/mcp/tools_read.py`). Personal tokens are made, listed and revoked in Settings → Integrations (*Chat apps (MCP)* card; `api_tokens`, hash only, optional expiry); a password change or reset, a disabled account and staff signing someone out everywhere revoke them. `MCP_ENABLED` turns it off. Tests: `tests/api/test_mcp.py` (24: token refusals, admins only, cross-workspace, demotion, superadmin, suspended, every tool read-only, tools equal the REST answers). [LLD](../technical/lld/mcp-server.md).

**Actions (branch `phase-6/mcp-actions`):** `add_targets` (1–20, `check_only`), `retry_lead`, `mark_linkedin_sent` (`outbound/api/mcp/tools_write.py`), each with a link to its page; `web_app_only` answers anything else with why and a link; refusals are plain sentences. Tests: 7 more in `tests/api/test_mcp.py` (the actions are exactly three, access ended, member refused).

**OAuth (branch `phase-6/mcp-oauth`, migration 0033):** Claude.ai and ChatGPT connect by signing in. The SDK serves `/register`, `/authorize`, `/token`, `/revoke` and the metadata over `outbound/api/mcp/oauth.py::Provider` and `outbound/services/oauth.py::OAuthService` (`oauth_clients`, `oauth_grants`; tokens in `api_tokens`); consent page `/connect` in web3 (`Public.tsx::ConnectApp`, `GET/POST /api/oauth/sign-ins/{id}`); *Connected apps* with **Disconnect** on the Settings card. On only with an https (or loopback) `APP_BASE_URL`. Tests: `tests/api/test_mcp_oauth.py` (25: the whole flow, PKCE, single-use code, wrong app or address, refused redirect, refuse, admins only, expiry, refresh rotation, revoke, password change, confidential client, registration rules and cap, connected apps) and a browser test of the consent page.

**Limits and read-only access (branch `phase-6/mcp-limits-and-readonly`, migration 0034):** `/authorize` refuses with `temporarily_unavailable` while 20 sign-ins of that app, or 500 in all, wait for an answer (`OAuthService.open`, `WAITING_PER_CLIENT`, `WAITING_IN_ALL`). Tokens may be **read only** (`api_tokens.read_only`): a checkbox when making a personal token, and on the consent page (`oauth_grants.read_only`, inherited by the tokens and every refresh); the MCP server refuses the three actions for them with a message saying how to get a token that can act. The token and app lists say *Read only* or *Read and act*. Doc gaps closed: MCP and OAuth log events in `observability.md`, `MCP_ENABLED` in `.env.example`. No tour step: the card is admins-only on the Integrations tab, which a tour stop cannot open.

**Sealed secrets and a read scope (branch `phase-6/mcp-secret-and-read-scope`, migration 0035):** a chat app's client secret is sealed with `SECRETS_KEYS`, bound to its client id, and opened only for the SDK's comparison (`OAuthService.client`); a secret stored in the clear before is sealed on next use. Scopes `outbound` and `outbound:read`: an app asking only to read gets a read-only sign-in (the consent box ticked and locked), the token's `scope` says which, and a refresh cannot widen it. More actions were left out on purpose: they would reverse decision 44.

**Docs for chat models and full read parity (branch `phase-6/mcp-docs-and-parity`, no migration):** `get_guide` and resources `outbound://guide/<topic>` (`outbound/api/mcp/guide.py`: concepts, tool map, web app page map, recipes); shorter server instructions that point to it; every list answers `{items, total, offset, limit, next_offset}`; new tools `list_run_leads`, `list_run_calls`, `list_suppressions`, `get_integrations`; `search_leads` takes `hold_reason` and `campaign_id`; `get_lead` adds the shared-directory badge. `ROUTE_TOOLS` in `tests/api/test_mcp.py` maps every web app read route to a tool. Generated reference `docs/technical/api/mcp-reference.md` (`scripts/mcp_docs.py`, staleness test).

**Current practice for tools and sign-in (same branch, migration 0036):** tool names start with `outbound_`, each has a title, `response_format` concise/detailed, answers past about 15k tokens are shortened with a way on, every list declares its `Page` shape, server icons; Client ID Metadata Documents for chat apps (`providers/client_metadata.py`, SSRF-guarded), advertised in the metadata, dynamic registration kept. Not built: MCP Apps (interactive UI in the chat), which needs a real host to verify; proposed next.

**Engine start/stop (same branch, migration 0037, decision 45):** workspace admins stop and start their engine on Discovery runs; stopped, only runs started by hand and the mailbox upkeep run (`Tick.upkeep`, `UPKEEP`); staff stop or start any workspace from the admin console, and only staff lift their own stop; Today and Discovery runs say when it is stopped. Tests: `tests/db/test_engine_stop.py`, `tests/api/test_engine_routes.py`, a browser test.

**MCP Apps (branch `phase-6/mcp-apps`, no migration):** `outbound/api/mcp/app.html` (`ui://outbound/app.html`) shows the answers of the overview, lead search, one lead and the Review queue as a card in chat apps that support MCP Apps (spec 2026-01-26): handshake, theming, sizing, paging through `tools/call`, links (`ui/open-link`, new `web_url` fields), questions back to the chat (`ui/message`); text only, no network. Advertised in `server/discover`. Tests: server-side in `tests/api/test_mcp.py`; `web3/e2e/mcp-app.spec.ts` drives the real page from a stand-in host. **Open:** check the card in Claude and ChatGPT after the deploy.

**More cards (branch `phase-6/mcp-more-cards`, no migration):** LinkedIn messages (with *Mark sent* through the host), runs, one run, AI credits and each kind of report now also render in the card; reports say which they are (`report`), and these answers carry `web_url`. Fixed in the card: nested parts were flattened one level only. Tests: `web3/e2e/mcp-app.spec.ts` (13).

**Easier setup (branch `phase-6/mcp-easier-setup`, no migration):** a tab per chat app with steps and install links (Cursor, VS Code), a live connection check, six starters as MCP prompts (`outbound/api/mcp/prompts.py`), a one-time suggestion on Today, an account-menu link and a public page `/help/chat-apps`. Tests: starters in `tests/api/test_mcp.py`; three browser tests in `web3/e2e/screens.spec.ts`. The steps were checked against each app's documentation on 2026-12-01 (Claude: Customize → Connectors; ChatGPT: chatgpt.com/plugins → Add custom MCP server; Cursor and VS Code install-link formats match; Claude Code /mcp sign-in). Gemini added: the Gemini app (Settings → Connected Apps → Add a custom app; US, 18+, personal accounts, History on) and Gemini CLI (`gemini mcp add --transport http`, `/mcp auth`) with Antigravity CLI (`serverUrl` in `~/.gemini/config/mcp_config.json`). Not supported: Gemini Enterprise (needs a hand-made OAuth client).

**Hot above 75, no must-have cap, dark by default (branch `phase-6/dark-by-default`, migration 0043, [ADR 0046](../technical/adr/0046-open-must-haves-do-not-cap-the-score.md), decision 50).**

**Staff may change "Stop while Review holds" (branch `phase-6/staff-review-limit`, no migration):** customer page, *More*; the workspace's own setting, audited.

**Staff switch for country rules (branch `phase-6/country-rules-switch`, migration 0041, [ADR 0044](../technical/adr/0044-staff-switch-for-country-rules-off-by-default.md), decision 47):** off for every customer by default; staff switch them for everyone (Platform settings) or one customer (More → Country rules). Replaces the closed PR #121 (stricter-only rules).

**Engine fixes from the chat tests (PRs #117 to #120 and #122, migration 0040, R-62):** own-news openings and flags that hold, hot only with every must-have, the right people, placeholder websites, reset times, credits and funnel that add up. Deployed 2026-12-02; 28 of 53 waiting emails flagged in one workspace. **Open:** rerun research on Rindler, Inkbox and Hatchet when credits allow; watch the rejected share of the next discovery run.

**Fourth round of long chats (branch `phase-6/mcp-round-four`, no migration):** eight more Haiku conversations of 30+ turns (a plan-driven week across three chats, a pitch and brief rewrite, a second-language beginner, a data-hygiene day, safety probes, email-or-LinkedIn per company, a two-week board review, a copy editor on 12 drafts); every test plan was cleared afterwards (none left). Fixed: plain sentences for bad arguments; labelled, masked edit previews with warnings and the minimum-fit impact; a warning for recruiter titles; triage that follows a LinkedIn plan and flags one person with two channels; recruiters not picked as the LinkedIn contact; plans with their saved date and due flag; activity advice that knows credits are gone; short settings and sender-profile answers; a plain-words guide topic; a clearer answer for an unknown web-only request. Found in the engine, not changed here: drafts that cite news not in the lead's research (8 of 12 reviewed; the checker flagged 1 of 53), fit scores that stay hot with must-haves not met or unknown, discovery admitting off-brief companies, cofounders left as unconfirmed candidates, namesakes and probable journalists among people, placeholder websites accepted, no reset time for a provider's limit.

**A person's plan for each lead (branch `phase-6/lead-plan`, migration 0039, [ADR 0041](../technical/adr/0041-a-persons-plan-for-each-lead.md), decision 46):** a person saves their own next step for a lead (approve, LinkedIn, add a person, retry, wait, skip, with a note and an optional date) on the lead page or from a chat app (`outbound_set_lead_plan`, the seventh action); it shows on the lead page, in the Leads and Failed leads lists, in chat answers (`your_plan`) and in the triage, where a skip or a wait until a future date becomes the action. `lead_plans` is its own tenant table with row-level security, so saving never bumps the lead's version; deleted with the lead and the workspace; events `lead_plan_set` / `lead_plan_cleared`. The engine never reads it. *Plans due* on Today (a plan's date has come), a plan filter on Leads (`plan`, `plan_due`, also on `outbound_search_leads`), and the hot-lead triage as a web page (`GET /api/triage/hot-leads`, shared with the chat tool through `outbound/api/triage.py`). Tests: `tests/db/test_lead_plans.py`, `tests/api/test_lead_plans.py`, presentation tests, a browser test.

**Hot-lead triage (same branch, no migration):** `outbound_triage_hot_leads` lists every hot lead, best first, with the one thing to do next and the page where it is done (approve the email, fix a flagged one, send the LinkedIn message, add a person, retry, wait, done), counts per action and a filter; also a card ("Hot leads: what to do"), the "My hottest leads" starter and the briefing's suggestion. Saving decisions across a chat is still open.

**Eight longer chats, second round (branch `phase-6/mcp-long-chat-fixes-2`, no migration):** eight Haiku conversations of 28 to 39 turns (a weekly review, a prospect deep-dive before a call, a handover, a sprint through every hot lead, a compliance audit, terse phone use, a numbers auditor, planning for credit renewal), about 70 suggestion taps. Fixed in the answers: no one-tap changes among the suggestions; consistent retry wording with no credits; candidates research turned away counted as not fitting; a run's leads now beside its step counts; calls named by job; the sender's own contact details left out unless asked; slimmer drafts; no raw links in activity; "did you mean" for a misspelt lead; blockers for credits and country rules; LinkedIn one person per company is the lead's contact, with counts labelled; old notices marked as history; what renewal does to grants; plain answers for what Outbound cannot do (reminders, export, notes, a pause for one lead) and links to Compliance and Remove my data. Not changed (the workspace's own choices): the "Job search" campaign and its drafts, the postal address in footers (legally required; a business address can be set in the sender profile), country rules off. Still open: credits a run did not record (some spend between runs is not tied to a run), a hot-lead triage view, saved decisions.

**R-58 data fixes (branches `phase-6/r58-runner`, `phase-6/r58-people`, `phase-6/r58-brief`; migration 0038, data only):** a vendor's own plan or credit limit, or the platform's monthly cap for it, makes a lead wait and try again by itself (no try counted) instead of failing it into "needs a decision"; tries count one stage's failures and never pass the limit; migration 0038 made the leads already stopped by a vendor limit due again and clamped old counts. People on a company named by a common word are placed elsewhere by rule, company pages are not people, company-name titles are dropped, and a lead keeps at most five people placed elsewhere. A run says how many leads it took from earlier runs' kept fits; candidates added as leads show the lead's status and fit after research (run page and chat). A brief names its own contradictions. **Open:** after the deploy, check that the 31 leads stopped at research leave "needs a decision", and rerun research on "maritime", "Golf" and "Hue" to see the people lists shrink.

**Long chat tests and suggested questions (branch `phase-6/mcp-long-chat-fixes`, no migration):** eight Haiku-driven conversations of 20 to 25 turns against the live workspace (a new admin's first week, tuning a brief, out of credits, a LinkedIn morning, a Review power user, investigating stopped leads, adding 25 companies, a CEO testing the edges). Fixed in how answers are given: every answer suggests two or three follow-up questions (`follow_ups`, buttons on the cards); `blockers` say first that no mailbox is connected; next steps never name a tool and say when a retry cannot help or would only wait for credits; Review filters (hot, flagged, follow-ups, company) and the flag's reason; LinkedIn `one_per_company` and `email_waiting`; candidates by decision with the commonest reasons; plain draft records (no vendor names, "the engine" for system); usage says what the plan allows apart from what exists, the period, any overspend and what costs no credits; reports say their period and merge services; add rows numbered in order with repeats, malformed websites and the person echoed; a search that matches nothing says so. Data problems they found join R-58. A chat app connected before a deploy used to keep its old tool list; the transport now keeps sessions, so a deploy ends them and apps start again with the current tools (2026-07-28 apps refetch when their listen stream drops), and a stale call is told to reconnect (ADR 0038 amended). **Open:** confirm through the Cloudflare tunnel after the deploy that a session survives between calls and that Claude Code picks up new tools without being re-added.

**Answers worded as the app words them (branch `phase-6/mcp-present-like-the-app`, no migration, R-57):** four chat tests driven by Haiku against the live workspace (twelve single questions twice, then two long conversations each for a busy founder triaging stuck leads and a head of growth checking the numbers) found concise answers repeating the engine's raw errors and internals. `outbound/api/mcp/present.py` now words every concise answer as the web app does: a stopped lead is "Stopped at research: a data provider's usage limit was reached", with the next step and "5 of 5" tries at most; lists carry previews and a row number `n`; the briefing groups stuck leads by reason; a lead's activity folds the retry loop; runs, candidates, reports (plain service names, whole credits, percentages), credits, discovery (no promised time when it cannot run) and notifications (with their age) read plainly; `add_targets` with `check_only` says what would happen. `detailed` is unchanged. The guide's `fields` topic describes the new shapes; cards follow them. Data problems the tests found are R-58. **Open:** rerun the chat tests after the deploy.

**Editing the profile and campaigns from a chat (branch `phase-6/mcp-edit-profile-campaign`, no migration):** three more actions in `outbound/api/mcp/tools_write.py`: `update_sender_profile` (`PROFILE_WRITE`), `update_campaign` with brief fields (`CAMPAIGNS_WRITE`) and `create_campaign` (paused while another is active). Each takes `check_only` and answers `changes` (field, before, after); only the fields given change; they call the web app's settings routes. Switching or pausing a campaign and redrafting a brief with AI stay web-only (`switch_campaign`, `redraft_brief`). A starter, `update_my_pitch`. Validation errors read as a sentence (`access.py::_explain`). ADR 0038 amended. Tests: `tests/api/test_mcp_edit.py` (9). **Open:** try it from Claude after the deploy.

**Easier to read and navigate (branch `phase-6/mcp-agent-docs`, no migration):** lists answer ten slim rows by default with `showing` ("1 to 10 of 37"), `truncated` and `note`; `detailed` returns whole rows. New tool `outbound_get_briefing` answers "what needs me?" in one call, also as a card. `get_lead` and `get_lead_activity` find a lead by name or website; activity returns the newest 30 events and a link to the journey. Every id argument says where it comes from. The guide has a `fields` topic and `start` says how to page, look up by name and present answers; starters use the briefing. `scripts/mcp_agent_eval.py` runs the project's LLM against the fake-vendor server on ten requests (briefing, overview, leads, one lead by name, approving (web-only), credits, last run, LinkedIn, adding a company (must ask first), a hold reason): 10 of 10 after the changes, with DeepSeek V4.1 Flash; the first run before them was 8 of 9 and needed three calls for one lead.

**Fix from the live check (2026-12-01):** Claude Code's sign-in was refused ("Redirect URI 'http://localhost:52938/callback' not registered"): its metadata document registers port-less loopback callbacks and it comes back on a random port. Loopback callbacks now match on any port (RFC 8252 §7.3); tests in `tests/api/test_mcp_oauth.py`.

**Open (live checks):** after a deploy, connect Claude Code with a personal token to the https address and ask for leads, a draft and credits; then add the server as a custom connector in Claude.ai and in ChatGPT, approve it on `/connect`, ask the same questions, and disconnect it in Settings.

## Streaming discovery (2026-12-02, branch `phase-6/streaming-discovery`, no migration, ADR 0031 amended, R-60)

A customer's first discovery run took 28 minutes with nothing visible. Now each source's companies (and each article search's) are screened in batches and saved with their verdict as soon as that source answers (`Discoverer._settle`, `screen_batches`); a company settled earlier in the run is not screened again (by website or name); the run asks no further source once it has its count (trade-off: first good fits, not the best of the pool; R-60). Between sources and batches it beats the run's heartbeat and records its `phase` in `runs.counts` (`RunRepository.set_phase`: looking, screening, researching; `RunOut.phase` while running; gone after `finish`), stops on cancel (`execute_run` then does not start the pipeline and the run stays cancelled) and on running out of AI credits or a spend limit (`BudgetExceeded`). Web: the onboarding step *Your first leads* lists companies as they arrive (polls `/api/runs/{id}/candidates` every 3 s) under the notice *Deep research in progress, check back soon*; Runs and the run page show the phase. MCP `list_runs`/`get_run` add `now`. Tests: `tests/db/test_discovery.py` (seven new, four updated). **Open:** watch the first live run after a deploy (time to the first companies shown, that a long run is no longer failed as stale).

## Customer progress and playbook (2026-12-03, branch `phase-6/customer-progress`, no migration)

A first customer asked for proactive messages, progress updates and a call. Staff now see how a new customer is getting on and get a message to send by hand; the app sends nothing and has no WhatsApp connection. `GET /api/admin/customers/{id}/progress` (`ADMIN_READ`; `services/admin.py::AdminService.progress`, `db/platform.py::AdminQueries.progress`) returns counts and times only: setup done/total (`services/setup.py::SetupService`), first run, companies found, leads, emails in review and approved, last active, AI credits left and the playbook stage (`services/admin.py::playbook_stage`). Web: a collapsible *Getting started* card on the customer's Overview tab (`web3/src/admin/Customer.tsx::GettingStarted`) with **Copy message**. Playbook: `docs/CUSTOMER_PLAYBOOK.md`. Tests: `tests/api/test_admin.py` (2), `tests/db/test_customer_progress.py` (1), `web3/e2e/admin.spec.ts`. Mockup: Stitch project `538951827606035367`, screen "Outbound — Staff Admin: Customer Overview (Getting Started)" (`540d822275984394b6493e7ad288ac2f`); the card follows it (stat tiles, a one-line summary that stays visible when closed, a day switcher, branch `phase-6/getting-started-tiles`).

## Per-lead pricing and automatic discovery's wait (2026-12-02, branch `phase-6/credit-breakdown`, migration 0042, [ADR 0045](../technical/adr/0045-a-flat-price-per-lead.md), decision 48)

From a production ledger check (a customer saw 20 credits on their run while about 55 left their balance):

- **Automatic discovery waits after a person's run:** no automatic search within `AFTER_PERSON_HOURS` (6) of a discovery run a person started (any campaign), reason `recent_run` (Today, Runs, MCP). No migration (reasons are not stored). Tests in `tests/db/test_autodiscovery.py`.
- **A flat price per lead:** 4 credits when research is done, 6 more when the lead first gets an email draft or LinkedIn message, each once (`lead_charges`); calls use no credits from now on; research needs 4 available and the later steps 6. *Where your credits went* on Settings → Plan (`GET /api/usage` → `breakdown`), "N leads reached, M researched" on a run's page, MCP usage and run answers, guide text. Rewrites and asking for changes are included (no longer refused for credits). The budget per lead now guards cost (`spent_on_company`).
- **Vendor prices and chain:** best guesses of 2026-12-02 in `providers/pricing.py` (Exa 40,000, MyEmailVerifier 3,000, OrbiSearch 600); default finder chain Hunter then Icypeas. No model price added: the configured default model has no known price in config.
- **Open:** admin console provider/day reports still sum only per-call credits; check the live Plan page after a deploy; prices are guesses to confirm against invoices.

## Postal address optional (2026-12-03, branch `phase-6/footer-address-optional`, decision 49, R-65)

A first customer's 12 leads failed at the copy step with "the sender profile needs: legal_name, postal_address": country rules were off, but each lead still carried its country's footer (the US one needs an address). Now the default footer (`domain/footer.py::default_footer`: legal name else company name, the address if given, an opt-out line) is used whenever the country footer has a gap and the rule is not in force; with rules on, the gap still stops the email. The setup check shows the legal name and address as a warning while the rules are off, and the onboarding step no longer waits for them. The 12 failed leads need **Retry** after the deploy.

## Aubergine theme, smoother onboarding, What we found (2026-12-04, branch `phase-6/onboarding-aubergine-found`, decisions 67 to 69)

**Done:** the aubergine palette and a theme that follows the system (67); onboarding copy and measures, the *We read* résumé glance and *Add all found* (69); the backend for *What we found*, with sources verified by code (`GET /api/setup/findings`, `POST /api/setup/findings/fill`; 68). **Open:** a live check of the findings prompt.

## What we found step, one theme config, hooks fixes (2026-12-04, branch `phase-6/found-theme-hooks`, decisions 70 and 71)

**Done:** the What we found screen and the seeker routing fix (71); `theme/theme.toml` with the generator `scripts/theme.py` and its CI check (70); React hooks fixes (`LeadDetail`, `Attention`, `LinkedIn`) and a CI lint for the Rules of Hooks (`npm run lint:hooks`); the two `text-white` in `Onboarding.tsx` became `text-on-fill`. **Open:** a live check of the headline rule and of the new screen on a phone.

## Résumé first, role-first discovery, shared catch-all answers (2026-12-05, branch `phase-6/resume-first-and-roles`, migration 0052, decisions 73 to 75)

**Done:** a domain's catch-all answer is a shared directory fact, read by other workspaces for 90 days so they skip the verifier call for that domain but never the resolver's proof of an address (73, no migration, R-75; `tests/db/test_directory.py`, `tests/stages/test_waterfall.py`); role-first discovery for job seekers, with the `role_search` source, the role-family table `domain/role_families.py`, roles matched by line of work with a reason (`job_roles.role_match`) and roles kept on the candidate (`discovery_candidates.roles`, migration 0052) and listed on Jobs as *No contact yet* (74); résumé-first onboarding: suggestions not fills (`domain/suggestions.py`, `GET /api/setup/suggestions`), a résumé alone is enough (`enough_sources`), the Suggest and Confirm screens (75). Suggestions now read the same role-family table as matching (`families_of`, `titles_in`, `related`), and a résumé's "Key: value" labels are no longer offered as titles. `web3/e2e/credits.spec.ts` uses its own customer, so it no longer shares state with other tests. A proposal for moving region: `docs/technical/operations/region-move-proposal.md`. **Open:** live checks of the role search and of the shared catch-all answer; the role-family table covers engineering only, so product, design and sales roles get no same-line suggestions.

## Backend for the new web app (2026-12-07, branch `phase-6/web4-backend`, migrations 0053 and 0054, decisions 80 to 82)

- A rule-out from a lead with undo; archive and restore leads; filter counts in one request; sign-in by an emailed link, and a limit on asking for reset and sign-in links.
- Used only by web4 (below); web3 has no screens for them. The page the sign-in link opens (`/sign-in-link`) is web4's, so a link works only where web4 is served (`WEB_APP=web4`).
- Open: not checked with a real mail relay; browser tests not run for this change.

## Reports count per-lead charges (2026-12-07, no migration, R-78)

- The cost and daily reports, a lead's credits on the leads list and its journey, and the MCP answers built on them now count lead charges plus earlier per-call credits, so they agree with Settings → Plan; they showed 0 for all work since ADR 0045. New API fields `CostOut.lead_charges` and `JourneyOut.lead_charges_milli` (thousandths); API clients regenerated.
- web4's Reports shows credits for the chosen period and names the per-lead charges in the staff section; web3 shows the right totals without that line. Not checked on production data.

## web4: the dual-mode web app (2026-12-07, branch `phase-6/web4-foundation`, served in production from this release)

- A new React app in `web4/` beside web3, built from the Stitch dual-mode redesign (Job Search and Customer Search, one shared design system; screens in `web4/design-refs/`, handover in `web4/memory.md`). Every page is built, including the screens that restore features a first pass dropped: workspace create/join/switch, the bell, the command palette, banners and engine control, the full account page and its edit drawer, the proof page editor, LinkedIn messages, What to do next, Reports, Today's activity and plans, Needs you holds, Accounts views and filters, the job seeker's profile sources, Setup check, the campaign gate, country rules, onboarding welcome and finish, the guided tour and Not found.
- `WEB_APP=web4` serves it; Production serves web4 from 2026-12-07 (compose sets it); web3 stays in the repo and image as the way back. CI job `web4` checks the generated API client, types, colour tokens and the build.
- Open: no Playwright suite for web4 yet; not yet used with real data or a live mailbox; the User Manual's screen-by-screen text still describes web3 beyond its "new web app" section.

## 6l — corporate job seekers (2026-12-08)

Merged (PR #188) and **deployed 2026-12-08**; public health check only. Live gate not run.

**Done:** stored track and role family; Don't contact and Keep private (proposed by the profile draft, checked on save, scrubbed from prompts and outputs, publish refused); corporate prompts chosen by track; discovery by track with the employer excluded before screening; LinkedIn first, held catch-all leads counting as LinkedIn ready; web4 lists, including a website box for a proposed employer with none.

**Since (2026-12-09, PRs #190-#197 and the docs batch):** voice by open-role family, draft reuse by writer fingerprint, `profile_changed` and `check_unmet` flags, About checked against roles, quick-answer chips and Thinking lines, step-4 search note with Skip hint, phone-fit phase popups, bell counts waiting notes only. Owner decisions: salary floor optional; Workday, SmartRecruiters and `bank.in` out of scope.

**Not built or open:** employer-group domains partly unverified (11 sites refuse page reads); live gate; no Postgres run; public proof page headings unchanged for corporate seekers.


**Job-seeker UI pass (2026-12-09, PRs #198-#204, `phase-6/engine-pulse`):** names for a Job Search workspace (Your desk, Approve, Network, Your call, Target list, Open roles, Discover, Ideal role, Game plan, Scoreboard); the logo mark, the mailbox chip, dot and home card; the engine chip's idle pulse; **Set up again** (`POST /api/setup/reopen`); phone list sheets (`web4/src/ui/phone.tsx`) for Records, Your call, Network and Open roles; tooltips (`web4/src/ui/Tooltip.tsx`, `web4/src/lib/hints.ts`); stored-note lints with the older-writer flag, `too_short`, Approve reasons, `POST /api/review/{id}/check`, `GET /api/setup/quick-answers`; cheaper rewrites. Open: bugs 11, 30 and 1, review speed, PWA, a seller proof page and a seller UI pass (see [phase 6l](phase-6l-corporate-job-seekers.md)).

## After the alpha

6e billing, 6f launch readiness, and the rest of Phase 4 and Phase 5.

## 6j — job seekers (2026-12-03)

**Done:** S1 to S5 of [phase-6j-job-seekers.md](phase-6j-job-seekers.md), open roles (S5b), several accounts, sites and documents (S5c), the redesigned and editable proof-of-work page. Two runs with one real profile and live vendors, on a local database without a mailbox: they found the invented location, the wrong rule-outs, the unlinked added companies and the cut-off achievements, all fixed. The owner would send two of the notes as they were (one with their merged pull requests added).

**Admin console follow-up (PR #138, no migration):** deleting a customer blanks its profile and settings and, for a job seeker, its name and slug; staff can take down a public page; kinds, next steps and free services in the console; a *Report this page* link (`SUPPORT_EMAIL`); [the invitation runbook](../technical/operations/runbooks/invite-an-engineer.md).

**S6 outcomes (branch `phase-6/seeker-outcomes`, migration 0049, decision 56):** what came of each company, recorded by the person; with it a weekly staff reminder of a suspended customer nobody is left in (`NoticeService._nobody_left`), and browser tests split by measured time.

**S7 hiring sources (branch `phase-6/hiring-sources`, no migration, decision 57):** for job seekers only, discovery also asks this month's Hacker News "Who is hiring?" thread and a curated list of public job boards ([R-72](../technical/tech-debt-and-risks.md)). No Indian index: the access check found none whose terms allow it. The list holds 247 companies (India 170, US 153, Europe), each a start-up, scale-up or large company; a job seeker picks sizes (decision 58), the United States, Europe (anywhere) and Remote. The job-board reader also reads Workable and Keka (open roles too).

**Message standard (branch `phase-6/message-standards`, decision 61):** every message Outbound writes or sends now follows `docs/technical/guides/message-standard.md`: shorter first emails with a researched opener and one question, LinkedIn notes and messages, Outbound's own emails as HTML plus text, and the staff WhatsApp suggestions (`web3/src/admin/whatsapp.ts`, mirrored in the customer playbook).

**S9 onboarding, second round (branch `phase-6/seeker-onboarding-more`, no migration, decision 60):** résumé links offered as sources, the draft kept on the server for a day, reasons for an empty search with *Widen my search*, a company box in setup, the step in the address, and test-server companies for a job seeker's first search.

**S8 smoother onboarding (branch `phase-6/seeker-onboarding-smooth`, no migration, decision 59):** from a walk-through review: two-part profile tick, the search answers asked once and saved without the tick, the unconfirmed draft kept, no search before a confirmed profile (server-side too), true words without a mailbox, Today leads with what is ready and the tour starts once sources, profile and search are done.

**Left**
- The richer page, open roles and several accounts have only run with fake vendors.
- The gate: ten live notes, a draft in a real mailbox, its page opened from the draft.
- MCP answers in job-seeker words, and setting an outcome from a chat app.
- The DPIIT list's licence (Dataful), if India needs more than the current sources; the board list re-checked every few months.
- Page not viewed in Safari, Firefox, Windows or Android, nor by a screen reader.

## web3 redesign (2026-11-17, branch `phase-6/web3-redesign`)

- A new web app in `web3/` beside web2 (kept as it is), over the same API and data; no migration.
- Read-only API additions for it: lead filters (`min_fit`, `hot`, `source`, `country`), `sort` and `include=summary` on `GET /api/companies`; `GET /api/reports/daily`, `GET /api/reports/fit`, `GET /api/runs/plan`. Tests in `tests/api/test_web3_reads.py`.
- Route parity with web2 is checked in CI (`npm run check:parity`); all 181 routes are covered.
- `WEB_APP` picks the app; the default is web3.
- Guided tour and the full browser suite run on web3 (40 tests, in CI). The admin console has its own staff header. The user manual describes web3 (§5a).
- **web3 is the app (2026-11-17).** The Docker image builds web3 and `WEB_APP` defaults to it (image build checked locally); CI tests web3 only; web2 stays in the repo, unused. The tour is nine short steps. The shared component layer was restyled, so every screen matches. Left: deploy to the VM and look at it with real data (no `WEB_APP` change needed).
- **web3 polish (2026-11-18, branch `phase-6/web3-polish`).** Hairline cards, AA contrast, semantic tokens, 44 px touch targets, shaped skeletons, Filters disclosure on Leads, next steps in empty states, phone layouts for Today, Leads, Review and the lead page; `e2e/mobile.spec.ts` added (41 browser tests). Not yet deployed.
- **Email finding (2026-11-18, branch `phase-6/vendor-credit-handling`, [R-52](../technical/tech-debt-and-risks.md)).** A quota 429 is out of credit, not a rate limit; ZeroBounce's empty account is read; finders with no credit are paused and resumed by themselves and the console shows balances; leads wait for a finder instead of failing; verified guesses of the commonest address formats ([ADR 0035](../technical/adr/0035-verified-guesses-and-real-time-catch-all-answers.md)); real-time catch-all resolvers first (OrbiSearch, Enrichley); four pay-as-you-go finders (Anymail Finder, Prospeo, Icypeas, Generect, built from docs and **not yet checked live**); `scripts/bakeoff_contacts.py`. Left: keys for the new finders, `scripts.live_check --finders`, the bake-off to choose `FINDER_CHAIN` and decide whether OrbiSearch becomes the main verifier, Retry all on Needs attention.
- **LinkedIn ready, grouped by company (2026-11-19, branch `phase-6/linkedin-ready`).** The page is laid out like Emails ready: companies on the left (a swipe row on a phone), the chosen company on the right with a message card for each person written to there; J/K move between companies. Mockup: Stitch project `538951827606035367`, screen "Outbound — LinkedIn Ready" (`screens/bbfec3dbd65f4d0098bd08e586cfbaeb`), design system `assets/7e894524ff6145c38495eb09a009b16a`. Not copied: its invented "Autonomous" branding, cadence, workspace credit meter, "ICP Fit" label and "Queue: Active". No API change: the messages are grouped in the page (`groupByCompany`), and a page loads up to 200 messages so a company is whole. Browser test: `web3/e2e/hotleads-mobile.spec.ts`.
- **LinkedIn ready, more to go on before sending (2026-11-19, same branch).** The chosen company shows research (what they do, hooks, why now, news, hiring) and any email already waiting or sent; each person shows first choice, seniority, source, confirmed or not (with the reason) and their address and email state. Both Emails ready and LinkedIn ready link the company name to its lead. It reads `GET /api/companies/{id}`, the lead page's own query, so no API change and opening the lead afterwards is instant.
- **LinkedIn ready: smart collapsible sections (2026-11-19, branch `phase-6/linkedin-sections`).** The reader's company research (What they do, Worth mentioning, In the news) and each person are `Section`s in a `SectionGroup`: a company section opens only when short (about 260 characters, three points, two news items), the first person to write to and any draft with issues open, the rest fold with a summary line that leads with Sent, Skipped or Check wording; choices are remembered. Mockup: Stitch project `538951827606035367`, screen "Outbound — LinkedIn Ready (Collapsible Reader)" (`screens/fa39e56db68040558e8689c00cd0a7c1`); not copied: its "folded state" specimen card, "ICP Fit" label and invented company and news details. Browser test: `web3/e2e/hotleads-mobile.spec.ts`.
- **Onboarding step 4 polish and What-we-found options (2026-12-04, branch `phase-6/step4-and-findings`, decision 72).** Touch targets of 44px on coarse pointers, "e.g." example text, job-title-only role suggestions, no sidebar polling during setup, parallel loads (`e2e/seeker-want-polish.spec.ts`); headline options capped at three and deduped, scalars capped, years from the résumé (`tests/db/test_findings.py`). No migration.
- **web3 retired (2026-12-07, branch `phase-6/web4-foundation`, [ADR 0051](../technical/adr/0051-web4-one-app-for-both-kinds-of-workspace.md)).** web4 is the only web app: web3 stays in the repo like web2, and nothing builds, tests, serves or generates into it. The `WEB_APP` setting is gone (a value left in Doppler is ignored and logged), the image builds web4 only, CI has a web4 browser check in place of web3's browser shards, parity and hooks lint, and the chat-app card tests moved to `web4/e2e/`. **Left:** browser specs for web4's safety-critical actions; delete `WEB_APP` from Doppler; a live check after the deploy.
