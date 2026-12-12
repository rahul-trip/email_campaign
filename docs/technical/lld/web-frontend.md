---
type: reference
status: draft
owner: "@rahul-trip"
last_verified: 2026-10-21 (6deda34)
applies_to: Phase 3b
---

# Web frontend (web4; web3 and web2 retired)

> **web4 is the only web app (2026-12-07, [ADR 0051](../adr/0051-web4-one-app-for-both-kinds-of-workspace.md)).** `web3/` and `web2/` stay in the repository but nothing builds, tests or serves them. Read the section [web4](#web4-the-dual-mode-redesign-2026-12-07); the notes about web3 and the sections about web2 are history.

> **web3 (2026-11-17, branch `phase-6/web3-redesign`).** A redesigned app in `web3/`, beside web2, over the same API and database. It keeps web2's paths, so links still open. `web3/FEATURE_MAP.md` gives every feature its home and `web3/VERIFICATION.md` checks each mockup element against the API; `npm --prefix web3 run check:parity` (in CI) fails while web3 does not call a route web2 calls. Design system: tokens on `:root` with a warm dark theme (`web3/src/styles.css`), components in `web3/src/ui/` (`core`, `sections` — every section folds, the first open — `overlay`, `viz`, `lead`), and `ui/compat.tsx`, web2's component API drawn with web3's tokens, so ported screens keep their exact behaviour. Rebuilt screens: shell with ⌘K palette and credits meter, day-zero campaign gate, Today, Review (Emails ready), Attention (Failed leads), Leads, Lead detail tabs (journey is a tab), full-screen onboarding, and the start-run drawer (uses `GET /api/runs/plan`). It is the app `outbound serve` hands out and the Docker image builds (`WEB_APP` defaults to `web3`); web2 stays in the repo, unused. The tour (`web3/src/tour/`) is nine short steps.
>
> **web4 serving and CI (2026-12-07).** `outbound serve` hands out `web4/dist` (`outbound/api/app.py::WEB_DIST`); there is no setting to choose another. Every path but `/api/…`, `/assets/…`, `/mcp`, the MCP sign-in routes and `/p/…` loads the built `index.html`, and `web4/src/main.tsx` picks the workspace app (`/w/{slug}/…`), sign-in, the staff console (`/admin…`) or `app/Public.tsx` (`/sign-in-link`, `/reset-password`, `/invite/{token}`, `/remove-my-data`, `/connect`, `/workspaces…`, `/welcome/…`) from the address (`tests/api/test_web_app.py`). The Docker image builds web4 only. CI's **web4**, **web4-crawl** (four parts) and **web4-specs** (up to three shards) jobs check it ([CI/CD](../quality/ci-cd.md)). The content security policy allows images only from the app itself, `data:` and `icons.duckduckgo.com`, which serves the company logos (`web4/src/ui/LeadIcon.tsx::LeadIcon`: the website's icon, asked for with no referrer; the company's initial when there is none).

> **web3 polish (2026-11-18, branch `phase-6/web3-polish`).** Hairline 1px cards in place of shadows; semantic token names (`--surface-base`, `--surface-elevated`, `--border-subtle`, `--text-primary`, `--text-muted`) that point at the base tokens; secondary text raised to WCAG AA (at least 4.5:1 in both themes); tabular figures in tables and times, running text capped at 75ch. On touch screens every control is at least 44 px (`@media (pointer: coarse)` in `styles.css`). `Skeleton`/`QueryState` take a `shape` (`lines`, `table`, `cards`, `stat`) so loading looks like what arrives. Leads hides hold, source, fit and country behind **Filters**; empty states name the next step. `e2e/mobile.spec.ts` checks, on a 390 px touch phone, that no control is under 44 px and nothing runs off the screen.
>
> **One theme file (2026-12-04, branch `phase-6/theme-config`, decision 70).** Colours are written only in `theme/theme.toml`; `scripts/theme.py` generates `web3/src/theme.generated.css` (imported by `styles.css`, which keeps the Tailwind `@theme` mapping), the favicon and its PNGs, and the proof page preview's colours. `scripts/theme.py --check` (CI) fails on a stale output or a colour written outside the theme; `check-tokens.mjs` reads the palette from the generated CSS. New tokens: `on-fill` (text on a saturated fill, replacing `text-white`/`bg-white`), `spotlight` (the tour), `shadow-inset`. See `docs/design.md` "How to change the theme".
>
> **web3 pages added 2026-11-17 to 2026-11-19.**
>
> - **LinkedIn ready** (`web3/src/pages/LinkedIn.tsx`, path `/linkedin`; named Hot leads until 2026-11-19), laid out like Emails ready. Companies wait on the left (a row to swipe on a phone); the chosen one is on the right with every person written to there, one under another (`groupByCompany` keeps a company whole). Filters (state, hot, no email, fit, country, text) and sort live in the URL; J and K move between companies. The company's research and each person are `Section`s in a `SectionGroup` (`ui/sections.tsx`): a company section opens only when short, the first person to write to and any draft with issues open, the rest fold with a summary line, and choices are remembered. Company and lead names are links to the lead page. Messages come from `GET /api/linkedin` (up to 200 at a time); nothing is sent from here.
> - **Failed leads** is the page that was Needs attention, then Needs a decision (`pages/Attention.tsx`, bucket `decision`). A lead with a fit above 75 carries a *Worth checking* flag. The sidebar badge counts only that bucket.
> - **Find more people** (`ui/FindPeople.tsx::FindPeopleDialog`): one dialog for one lead (lead page, People) or for the leads shown on the Leads page (up to 20). It takes up to four roles (presets or free text) and a reach (just add, find their email, write a LinkedIn message, both), then calls `POST /api/companies/{company_id}/find-people` or `POST /api/companies/find-people`, and lists each person with what happened for them (`outcome`). Nothing runs by itself; a search costs a few AI credits per lead.
> - **Company logos** (`ui/lead.tsx::LeadIcon`): the website's icon from `icons.duckduckgo.com` (the one extra host the content security policy allows for images), asked for only when `domain` is a plain domain. With no domain, or an icon that does not load, it shows the initials. Size `lg` marks a page's own heading (the lead page); `md` marks rows and cards (Leads, Emails ready queue and reader, LinkedIn ready, Today).
> - **Today's emails row is slim and limited.** It asks `GET /api/review` for `limit=10&best=true&slim=true` (the ten best emails, hot first then by fit, without each lead's research) instead of the whole queue, shows three placeholder cards while they load, and takes the hot count from the status answer. The Emails ready page reads the whole queue. The server reads the queue in six queries however long it is.


## web4: the dual-mode redesign (2026-12-07)

`web4/` is the React app for both kinds of workspace: Customer Search (`seller`) and Job Search (`job_seeker`) ([ADR 0051](../adr/0051-web4-one-app-for-both-kinds-of-workspace.md), decision 83). Same API, data and paths as web3, same stack (React 19, TanStack Router with lazy routes, TanStack Query, `openapi-fetch`, Tailwind 4). The mode is the workspace's kind: shared screens take their words from a mode dictionary, and one accent colour (`--accent-mode`) marks only the mode badge's icon, the 3px strip over the top bar and the selected menu item. The Stitch screens in `web4/design-refs/` are the spec; a page never claims what the server does not hold or do. `web4/README.md` says how to run and check it; `web4/memory.md` holds the status of each screen.

| Path (under `web4/src/`) | What it holds |
|---|---|
| `mode/dictionary.ts`, `mode/ModeContext.tsx` | `modeOf(kind)`, `DICTIONARY` (words per mode), `useMode()`; `ModeProvider` sets `<html data-mode>` |
| `styles.css`, `theme.generated.css` | Tailwind token map and `--accent-mode`; the generated tokens (`scripts/theme.py`, never edited) |
| `main.tsx`, `router.tsx` | Entry: picks the workspace app (`/w/{slug}/…`), sign-in, the staff console or the public app from the address; `web4/src/router.tsx::makeRouter` wires the workspace routes (web3's paths, lazy-loaded), including `/leads/$companyId/journey` redirecting to `/leads/$companyId#journey` and `/mailboxes` redirecting to `/settings?tab=mailboxes` |
| `app/` | `web4/src/app/Shell.tsx::Shell` (sidebar/bottom bar, `AddButton`, mode badge, `EngineChip`, `Credits`), `web4/src/app/nav.ts::useNavGroups` (Work, Find, Learn and Settings; `useNav` is the same list flat for the palette; `PHONE_TABS` names the bottom bar's four places), `web4/src/app/sidebar.ts::useSidebar` (full or icon rail, `outbound.web4.sidebar` per person, width default at 1280px; `--sidebar-w` set by `data-sidebar` in `styles.css`; the `[` key and the palette action fold it; the More tab opens a `Sheet`), `web4/src/app/nav.ts::useNav` (with `LinkedIn messages`, `What to do next`, and `Reports` restored to the menu alongside `Today`, `To approve`, `Needs you`, `Accounts`/`Companies`, `Jobs`, `Searches`, `ICP brief`/`Target profile`, and `Settings`), `Switcher`, `AccountMenu`, `Bell` (counts and lists the open workspace's notices: `GET /api/me/notifications?workspace_id=`, the same source as Today's Activity), `Palette` (⌘K), `Banner`, `Home`, `web4/src/app/SignIn.tsx::SignIn` (password with show/hide toggle or emailed link), `web4/src/app/Public.tsx::PublicApp` (pages outside a workspace, including `web4/src/pages/public/Account.tsx::SignInLink`), `NotFound` |
| `app/gate/` | The campaign gate for each mode (`SellerGate`, `JobGate`); `Shell` uses `useGate` |
| `tour/` | The guided tour (`steps.ts`, `Tour.tsx`, `start.ts`): one step per menu place, opened once per browser per mode (`localStorage` only), by itself only on Today, after setup (for a job seeker the mailbox is not needed: `lib/setup.ts::setupDone`, also used by the setup banner), again from ⌘K or the account menu |
| `ui/` | Shared components: `core`, `badges` (`StatusBadge`, `ModeBadge`, `ScoreChip`), `web4/src/ui/LeadIcon.tsx::LeadIcon`, `DecisionCard`, `Stepper`, `overlay` (toasts with undo, confirm), `form`, `nav`, `Meter`, `Notice`, `Criteria` |
| `lib/` | `cards.ts` (card slots from real API fields, else "Not known"), `criteria.ts`, `pipeline.ts`, `usage.ts`, `engine.ts`, `setup.ts`, `notices.ts` (the one wording of notifications, for the bell and Today), and `format`, `status`, `outcome` (`outcomesFor(mode)`, `outcomeLabel`, `outcomeChip`: the job seeker's four or the seller's Replied, Meeting booked, Not now, No; the Records Outcome column and filter, `OutcomeCard` and the Reports `OutcomesPanel` all take them, for both kinds of workspace), `words`, `theme` |
| `pages/` | One file per page (`Today`, `Review`, `NeedsYou`, `Records`, `Record`, `Searches`, `Search`, `Brief`, `Targets`, `LinkedIn`, `Triage`, `Jobs`, `Reports`, `Compliance`, `Settings`, `Onboarding`, `ProofEditor`), each with a subfolder for its parts: `today/`, `review/`, `needsyou/`, `records/` (including `Journey.tsx`, `calls.ts`, `Stepper.tsx`, `CountryRule.tsx`, `FindPeople.tsx`, `Details.tsx`), `finding/`, `linkedin/`, `jobs/`, `reports/`, `compliance/`, `settings/` (with `profile/`), `onboarding/`, `proof/`, `getstarted/`, `public/` |
| `lib/` | `cards.ts` (card slots from real API fields, else "Not known"), `criteria.ts`, `pipeline.ts`, `usage.ts`, `engine.ts`, `setup.ts`, `notices.ts` (the one wording of notifications, for the bell and Today), and `format`, `status`, `outcome`, `words`, `theme` |
| `pages/` | One file per page (`Today`, `Review`, `NeedsYou`, `Records`, `Record`, `Searches`, `Search`, `Brief`, `Targets`, `LinkedIn`, `Triage`, `Jobs`, `Signals` (a seller's Buying signals at `/signals`, `signals/`; the nav shows it instead of Jobs; `finding/WhyNothingSeller.tsx` is the seller's reasons on `Search`, from `GET /api/runs/{id}/explanation`), `Reports`, `Compliance`, `Settings`, `Onboarding`, `ProofEditor`), each with a subfolder for its parts: `today/`, `review/`, `needsyou/`, `records/` (including `Journey.tsx`, `calls.ts`, `Stepper.tsx`, `CountryRule.tsx`, `FindPeople.tsx`, `Details.tsx`), `finding/`, `linkedin/`, `jobs/`, `reports/`, `compliance/`, `settings/` (with `profile/`), `onboarding/`, `proof/`, `getstarted/`, `public/` |
| `admin/` | The staff console (`AdminApp.tsx` and one file per page) |
| `api/client.ts`, `api/schema.ts` | The typed client; `schema.ts` is generated (`npm run gen:api`, CI fails on a stale one) |

### Corporate job seekers (phase 6l)

Job seekers (both tracks) also have **Your timezone** (`ui/TimezoneField.tsx`, `lib/timezone.ts`): setup step 2 starts it from the browser's zone when nothing is saved (the résumé draft's proposal, from `location`, fills it first on step 1), the overlap choices name the zone, and Settings → Your profile edits it. Saved as `sender_profile.timezone`; no effect on search or ranking.

- **Track:** `web4/src/lib/track.ts::useTrack` takes it from `GET /api/setup/suggestions` (asked for admins only); with no answer, a profile holding either privacy list reads as corporate. `web4/src/lib/words.ts::TRACK_WORDS` holds each track's role, people, question and place lists.
- **Privacy lists:** `web4/src/ui/PrivacyLists.tsx::DontContact` (a tick per company) and `KeepPrivate` (an editable replacement and a remove button per word), shown in onboarding (`web4/src/pages/onboarding/job/Resume.tsx::Resume`) and Settings (`web4/src/pages/settings/Profile.tsx`). They only edit; the page saves.
- **Add boxes:** a company needs a name, a website and current or former, and is added ticked; a word needs its replacement. Enter adds the row without submitting the page; a repeated website or word is ignored. A company row cannot be deleted here, only unticked. A ticked company with no website shows a box for it (`PrivacyLists.tsx::DontContact`). The server's quick answers for years, kind of company and what to avoid are not shown. The server's checks still apply on save.
- **Who to write to:** `TRACK_WORDS.*.titleGroups` (Recruiting and talent, HR and people, Leaders who hire) feed `ChipPicker`'s optional `groups` prop in `app/gate/JobGate.tsx`; `track.writeTo` is the few titles the server ticks (`mark_preselected_titles`, at most four) on either track.
- **Track wording:**  `TRACK_WORDS` also sets the overlap labels (setup `Roles.tsx`, Settings `Profile.tsx`), the note preview's opener and question (`onboarding/job/Proof.tsx`) and `asksStage`: corporate shows company stage (`Roles.tsx`, `app/gate/JobGate.tsx`) only if one is already picked. The stored track from setup is used when there is no draft.
- **What setup step 2 starts with (corporate):** the server marks suggestions `preselect` (`domain/suggestions.py::mark_preselected_roles`, `mark_preselected_titles`, a city from the résumé's location) and the form ticks them: up to five roles the résumé holds, three people to write to, the city; Remote is never ticked. Current title and years (earliest dated job, education lines ignored: `years_worked`) fill only blank boxes (`Resume.tsx`). The salary floor has a currency (`form.ts::CURRENCIES`, default INR for an Asia/Kolkata zone or an Indian location, else USD) and is written into the search text as `Salary floor: INR 25,00,000`; an older value with no code stands as typed. Notice period is a Select with Other. Must-have and deal-breaker chips are offered, never ticked.
- **Private-term warning:** `web4/src/pages/review/Panel.tsx::DraftPanel` checks the email's subject and text with `lib/track.ts::saidIn` (whole words, any case) and shows a warning. It never blocks approval, and there is no server check. `pages/linkedin/Draft.tsx::PersonDraft` warns the same way on a message not yet sent (the text as typed while editing).
- **Proof page headings by track:** `lib/words.ts::PROOF_WORDS`, used by `pages/proof/Preview.tsx::PagePreview` and `pages/proof/Parts.tsx::WorkEditor`, matching `outbound/api/proof_html.py::_WORDS`. The public page takes the track from the stored sender profile at each view (`outbound/services/public_pages.py::PublicProofPages.read`); nothing is stored in the page.
- **Refused list in setup:** `onboarding/job/Resume.tsx::Resume` stays on step 1 and shows the reason when a **Don't contact** list is refused.
- **LinkedIn ready:** `web4/src/pages/linkedin/Reader.tsx::EmailReason` offers **Find address again** to a corporate seeker whose address is unproven.

### Record Journey and follow-up additions

- **Journey section on the record page (`web4/src/pages/records/Journey.tsx::JourneyCard`):** rendered inside `web4/src/pages/Record.tsx::RecordPage` at `#journey` (replacing web3's standalone `/leads/$companyId/journey` tab; `web4/src/router.tsx::makeRouter` redirects `/leads/$companyId/journey` to `/leads/$companyId#journey`, and `JourneyBody` honours `#journey`, `#journey-stage-<key>`, and `?tab=journey` on load). It loads `GET /api/companies/{company_id}/journey` and `GET /api/companies/{company_id}/waterfall`, displays the headline, `What happens next`, four credit/stage tiles, collapsible per-stage folds (`StageFold`) with incidents, facts, and vendor/model calls, and the `How this account/company was added` origin card.
- **Email waterfall inside the email stage (`web4/src/pages/records/Journey.tsx::Waterfall`):** filters waterfall steps to email operations (`find`, `verify`, `submit` for catch-all checks) and renders them in the exact order tried, tagging the lookup that found the active address with `Found the address` and summarising tries and total credits. Non-waterfall calls in the `email` stage remain under `Other calls`.
- **Job search report:** `web4/src/ui/ReportDownload.tsx` is the one download button (a person's own at `/api/report/job-search.pdf`, or staff's for one workspace); it shows *Making your report…* while it waits, saves the blob under the server's file name and writes a plain sentence beside the button when it fails. It sits in the Scoreboard's header (`pages/Reports.tsx`, job seekers only) and in the admin customer page's Controls (`admin/Customer.tsx`, job seekers only). No tour step: the button is a plain action on a page the tour already shows.
- **No vendors, sources or directory (ADR 0057):** a customer's pages show no per-call rows, found-by or checked-by services, discovery sources, per-source or per-vendor figures, or the shared directory (`DirectoryCard`, the Reports sources card, `VendorDetail`, and the start-search source list and directory switch are gone). The server sends such data only to platform staff, so `web4/src/pages/records/Journey.tsx`, `Details.tsx`, `web4/src/pages/Search.tsx`, `People.tsx` and `review/Panel.tsx` render whatever arrives and draw nothing when it is empty; `web4/src/lib/status.ts::discoverySource` and `::serviceName` are for that staff rendering.
- **Pipeline stepper links (`web4/src/pages/records/Stepper.tsx::RecordStepper` & `web4/src/pages/records/calls.ts::openJourney`):** each of the seven pipeline steps on `RecordPage` calls `web4/src/pages/records/calls.ts::openJourney` to scroll to `#journey-stage-<key>` and open that stage's `<details>` fold (`DetailsFold` in `web4/src/pages/records/Details.tsx` also links directly to `openJourney("email")`). `calls.ts` exports `RESULT`, `resultOf`, `resultTone`, `JOURNEY_ID`, `stageAnchor`, and `openJourney`.
- **One source per statement:** the lead price is read from `GET /api/usage` `lead_price` (`web4/src/pages/settings/Plan.tsx::Plan`), never written as numbers; the next automatic search is shown only through `web4/src/lib/engine.ts::nextSearchAt`; the addresses being checked are one query (`web4/src/lib/usage.ts::checkingQuery`) for the Needs you count and Today's card; customers see a service by its job (`web4/src/lib/status.ts::serviceName`); `web4/src/pages/records/Plan.tsx::PlanCard` keeps unsaved input with `useDraft`.
- **Menu badges:** `nav.ts::useNav` puts `LinkedIn messages` directly under `To approve` and gives it, and `Accounts`/`Companies`, a number badge like To approve's: drafted LinkedIn messages from `GET /api/linkedin?state=drafted&limit=1` (`total`), and companies whose `created_at` is after the time the person last opened the list (`GET /api/companies?sort=newest&limit=100`; the time is in `localStorage` per workspace and user, no server field). Both refetch every 20-30 s and on invalidating `linkedin`/`companies`; `99+` past 99; the number is also read out (`sr-only` text). The phone bar's four are now Today, To approve, LinkedIn messages, Needs you.
- **Restored navigation and top-bar Add button:** `web4/src/app/nav.ts::useNav` puts `LinkedIn messages` (`/linkedin`), `What to do next` (`/triage`), and `Reports` (`/reports`) back into the sidebar menu (after the daily items so the mobile bottom bar `TabBar` keeps its first four slots and places the rest under `More`), which `Palette` lists once from the same menu. `web4/src/app/Shell.tsx::AddButton` restores the top-bar `Add accounts` / `Add companies` link to `/targets` (icon-only below `lg`, hidden for read-only viewers, while gated, and in Job Search until `sources`, `profile`, and `campaign` setup items pass).
- **Record and list follow-ups:** `web4/src/ui/LeadIcon.tsx::LeadIcon` draws each company's favicon from `icons.duckduckgo.com` with `referrerPolicy="no-referrer"` and an initial fallback across lists, review cards, command palette, and record headers. `web4/src/pages/records/CountryRule.tsx::CountryRuleCard` shows any skipped country rule on a record and lets workspace admins skip (via `SkipRule`) or restore (`DELETE /api/companies/{company_id}/policy-skip`) when `country_rules === "on"`. `web4/src/pages/records/FindPeople.tsx::FindPeopleDialog` lets operators run bulk `Find more people` (`POST /api/companies/find-people`) on up to `MAX_FIND` (20) selected records from `web4/src/pages/Records.tsx::RecordsPage`.
- **Admin customer page (2026-12-11):** the first tab opens on `web4/src/admin/Customer.tsx::Controls`, one `Control` row per setting (its state beside the one button that changes it), with the AI credits card beside it; the irreversible actions sit apart in `Customer.tsx::DangerZone` at the bottom; allowances and features are the **Plan and limits** tab (`PlanAndLimits`; an old `?tab=access` link opens the overview). The console's overview opens with the notice-board card, then *Needs attention* (`web4/src/admin/Overview.tsx::OverviewPage`). The Overview is ordered by urgency (notice board, attention, engine, worker, numbers, reference cards); the engine stop is `EngineCard part="danger"` at the bottom; the vendor card leads with dollar cost. Settings groups Controls and a Danger zone (`AdminSettings.tsx`).
- **Admin customers list, plan colours and model copy (2026-12-11):** `web4/src/admin/Customers.tsx::CustomersPage` loads every customer once and searches, filters and groups in the browser: `GROUPS` (access ended, ending within 7 days, suspended or paused, open, waiting to be deleted, deleted; each with its own order) via `groupOf`, and `QUICK` chips combined with "and", each showing the count it would leave; `q`, `plan`, `kind` and `show` stay in the address. `web4/src/admin/kit.tsx::PlanBadge` and `planColour` give each plan one theme colour (never a status colour). `web4/src/admin/Models.tsx::ModelDialog` takes `copyOf` and sends `key_from` while the provider and base URL match, so `outbound/services/vendors.py::VendorService._copied_key` copies the stored key on the server.
- **Admin users list (2026-12-11):** `web4/src/admin/Users.tsx::UsersPage` follows the customers list: it loads every account once and groups them in the browser (`GROUPS`, `groupOf`: no workspace, never signed in, platform staff, active, disabled), with instant search (name, email, workspace) and `QUICK` chips with counts; `q` and `show` stay in the address.
- **Admin AI models and Directory (2026-12-11):** `web4/src/admin/Models.tsx` shows one row per model slot with an unsaved-changes bar (Save choices, Discard) and states whether the environment fallback is in use; `web4/src/admin/Directory.tsx` keeps "Look up one fact" always visible under "Reports to decide", and `DirectoryBrowser.tsx` has one shared, debounced server-side search (`q`, `/` to focus) with tab counts from the page's figures and one-line rows.
- **Admin audit log (2026-12-11):** `web4/src/admin/Audit.tsx::AuditPage` reads `GET /api/admin/audit/page` (server-side search, category, actor, customer, dates, offset paging, chip counts) and `/audit/facets` for the Who and Customer selects; filters stay in the address; rows are grouped by day and expand to *What changed* and details. The server reads categories, summaries and changes from `outbound/domain/audit.py` through `outbound/db/identity.py::AuditRepository.search`, `action_counts` and `facets` (counts are summed per category from per-action counts).
- **Notice board and Messages (2026-12-12, [conversations](conversations.md)):** staff: `web4/src/admin/board/` holds `Board.tsx::NoticeBoardPage` (`/admin/board`; tabs *From people* `GET /api/admin/board?filter=people|requests|feedback` and *From the platform* `filter=platform`; `tab`, `show`, `status` and `thread` stay in the address; `useBoardCounts` polls `GET /api/admin/board/counts` every 30 s while visible and the page shows *N new* against the counts taken when the list loaded; `quickFor` picks each row's quick action; j/k, Enter, r, e and ? are read on `window` but never while a text field or dialog has focus), `Row.tsx::BoardRow` (quick action and Done shown on hover and `focus-within`), `Panel.tsx::BoardPanel` (one body per kind: credits, more time, new workspace, feedback with the screenshot and its `data.highlight` box, a person's question; `InviteBody` reads `GET /api/admin/invite-requests`, `IssueBody` reads `GET /api/admin/notice-board` for the model and step; quick replies fill the reply box), `actions.ts` (each action as a deferred call: grant or extend, then the reply if written, then `/done`; `close` for Done and Dismiss, one call per row; invites and platform issues use their own routes; `keepalive` so a call made as the tab closes still goes), `undo.tsx::useUndo` (rows leave the list at once; the call is sent when the five-second toast ends, at once on another action, on leaving the page or on `pagehide`; Undo sends nothing), `BoardCard.tsx` (the Overview card, which replaces the old notice-board and workspace-request cards; credit and workspace requests left *Needs attention*) and `CustomerRequests.tsx` (the customer page's *Requests and messages* tab, `GET /api/admin/customers/{id}/conversations`, same panel). The console header uses `ui/Logo.tsx::LogoMark`. People: `pages/settings/Messages.tsx::MessagesTab` (`settings?tab=messages&thread=<id>`; `GET /api/me/conversations`, `/me/conversations/{id}`, `POST …/messages`; *Ask the team* is `POST /api/requests` kind `question`), `pages/settings/requests.tsx` (`RequestLine`, `AskMoreTime`, `useSendRequest`, which reads a 409 `already_waiting` as the waiting state), `lib/conversations.ts` (`useMyRequest`, `useDraft`, which keeps a typed message in sessionStorage), `ui/ConversationStatus.tsx` and `ui/ConversationThread.tsx`. The Plan page shows the waiting credit and more-time requests in place and turns the ask off while one waits (credits still go through `POST /api/usage/request-credits`, which keeps its audit row and the staff email and opens the conversation); `app/Banner.tsx` offers **Ask for more time** on the access-ending and read-only banners, then the request's line. `e2e/notice-board.spec.ts` (`@board`). The admin console has no tour and Messages is not a tour stop, so `tour/steps.ts` is unchanged.
- **Admin activity (2026-12-11, decision 102):** `web4/src/admin/activity/` holds `ActivityPage.tsx` (the header, both CSV exports and the two sections), `Insights.tsx` (loaded with `React.lazy`; `GET /api/admin/activity/insights` with its own *Insights period* and kind, sending the browser's IANA zone as `tz`; five KPI tiles and nine cards, the last being *Where people came from*), `Events.tsx` (`GET /api/admin/activity/page` and `/activity/facets`: search with `/`, Who, Customer, Workspace type and Channel, its own *Events period*, Include staff, group chips with counts, rows grouped by day that expand to labelled properties and details, *Show 50 more*), `charts.tsx` (heatmap, cohort table, bars; trend and channel charts reuse `admin/analytics/charts.tsx` with `whole` for people counts) and `helpers.ts` (`useUrl`: filters stay in the address, `idays`/`ikind` for insights and `q`, `who`, `customer`, `wtype`, `channel`, `group`, `staff`, `edays`, `from`, `to` for events, with digits kept as numbers; dates as "11 Dec 2026"). Labels come from the server (`outbound/domain/activity_catalogue.py`). `e2e/admin-activity.spec.ts` seeds events through the test server's `POST /e2e/activity`.

Checks: `npx tsc --noEmit`, `node scripts/check-tokens.mjs` (colours and font sizes are tokens only), `uv run python -m scripts.theme --check`, `npm run build` (CI job **web4**); `scripts/browser-pass.mjs` and `npm run test:e2e` against `scripts/e2e_server.py` (CI jobs **web4-crawl** and **web4-specs**).

**Code:** `web2/` · **Layer:** client (talks only to the API) · **Tests:** `web2/e2e/*.spec.ts` (Playwright), `npm run typecheck`

## Purpose

`web2` is the operator's application: a single-page React app, built to static files and served by the API from `web2/dist`. It turns the API into screens for every operator task, follows the Stitch design system ([design.md](../../design.md)), and includes a guided tour that a test keeps in step with the screens. `web2` replaced the first app, `web/`, which is no longer served ([ADR 0014](../adr/0014-web2-replaces-web.md)).

## Responsibilities

- Thirteen screens (below), a sign-in page, and the layout shell (navigation, status chips, banners).
- Call the API through a client generated from its OpenAPI document. Send the CSRF header; react to sign-out.
- Poll where state changes without the user acting (runs, the review queue).
- Show server problems (problem details) as readable messages, and field errors next to their fields.
- The guided tour.

**Not its job:** any rule or check. Everything the screens enforce is enforced again by the API ([safety model](../hld/safety-model.md), principle 2).

## Stack

| Concern | Choice |
|---|---|
| Framework | React 19, TypeScript (strict), Vite 8 |
| Routing | TanStack Router, code-based routes, lazy-loaded pages, `defaultPreload: "intent"` |
| Data | TanStack Query (`retry: false`, `refetchOnWindowFocus: false`) |
| API client | `openapi-fetch` over types generated by `openapi-typescript` (`src/api/schema.ts`, about 3,500 lines, generated) |
| Styling | Tailwind 4 with the design tokens; Inter and JetBrains Mono self-hosted via `@fontsource-variable` |
| Components | Hand-written, in the shadcn style, in `src/components/ui.tsx` |
| Icons, diff | `lucide-react`; `diff`, for the Review screen's edit view |
| Browser tests | Playwright |

## Structure

| Path | What it holds |
|---|---|
| `src/main.tsx` | `QueryClient`, theme, `RouterProvider` |
| `src/router.tsx` | The route tree; `/leads` keeps `q`, `status`, `hold` and `page` in the URL so a filtered view can be linked |
| `src/app/Layout.tsx` | The auth gate (`["me"]` query), the shell, the signed-out handler, the run and status chips, the "worker stuck" warning |
| `src/app/Login.tsx`, `src/app/nav.ts` | Sign-in; the navigation as data ("Replies" and "Sending" shown as *Soon*) |
| `src/api/client.ts` | The client, `ok()`, `ApiProblem`, `isConflict`, `multipart`, `asUpload` |
| `src/pages/` | `Dashboard`, `Review`, `Attention`, `Leads`, `LeadDetail`, `LeadJourney`, `Targets`, `Runs`, `Campaigns`, `Mailboxes`, `Reports`, `Compliance`, `Settings` |
| `src/components/ui.tsx` | `Button`, `Card` (`collapsible`, `defaultOpen`, `forceOpen`: the header is a button, the subtitle stays visible as a summary, the section and its `data-tour` are always rendered and the body only while open), `PageHeader`, `Field`, `Input`, `Select`, `Checkbox`, `Problem`, `Callout`, `QueryState`, `Skeleton`, `Empty`, `Table`, `Tabs`, `Segmented`, `Dialog`, `Confirm`, … |
| `src/components/PolicySkip.tsx`, `SkipCheck.tsx`, `StatusBadge.tsx` | The country-rule skip control, the verification-skip control, status pills |
| `src/lib/status.ts` | **The one place for status words and colours**: a label and family (working, attention, good, stopped, error) for every lead, email, message, run, import-row and call status; hold reasons with why, fix and action; the stage list |
| `src/tour/` | `steps.ts` (sections and steps as data), `Tour.tsx` (the overlay) |
| `e2e/` | `helpers.ts`, `lead.spec.ts`, `loop.spec.ts`, `screens.spec.ts`, `tour.spec.ts` |

## How it works

### Talking to the API

```ts
const leads = useQuery({
  queryKey: ["companies", search],
  queryFn: () => ok(client.GET("/api/companies", { params: { query: search } })),
});
```

- **Every request** gets `X-Requested-With: outbound` (middleware in `client.ts`), so writes pass the server's CSRF check.
- **`ok()`** returns the data, or throws `ApiProblem(status, code, detail, fields)` from the problem-details body. `Problem` and `Field` render it.
- **A 401** from any request except `/api/auth/login` and `/api/auth/me` dispatches `outbound:signed-out`. The layout then refetches `["me"]` and shows the sign-in page. Sign-out clears the whole query cache.
- **Writes** are `useMutation`s that invalidate the affected query keys on success; there are no optimistic updates. Edits to a lead or message send the `row_version` they read. A `409` (`isConflict`) tells the user the record changed and reloads it.
- **Uploads** use `multipart()` and `asUpload()`, because `openapi-typescript` types a file as a string.

### Polling (2026-12-10, X12)

One map in `web4/src/lib/poll.ts`: `POLL_MS` is **counts 20 s, lists 30 s, a running search 5 s**. A query spreads `poll.counts`, `poll.lists` or `poll.live` (or `pollWhile(isLive, idle)` for "quick while something runs"); every kind pauses in a hidden tab (`refetchIntervalInBackground: false`) and asks again when the tab returns (`refetchOnWindowFocus`). No page writes its own interval. Unit test `src/lib/poll.test.ts`, browser spec `e2e/poll-and-zero.spec.ts`.

**List state.** `web4/src/lib/listState.ts`: filters live in the link; a sort a person picked is kept on the device per page (`outbound.list.<page>` in localStorage) and used when the link names none (`useKeptSort`, `choose`, `keep`, `readKept`). Records (sort, direction), Review (sort) and Needs you (search, filters, sort via `useLinkFilters`) use it. Unit test `src/lib/listState.test.ts`, browser spec `e2e/list-state.spec.ts`.

### Evidence links (2026-12-11)

`src/lib/evidence.ts::evidenceLink` returns a link only for a specific page (third-party host, or a deep page on their own site); a bare homepage, a non-http or an unparsable URL gives null, so `pages/records/Score.tsx`, `ui/Criteria.tsx::CriteriaList` (takes `domain`) and `pages/records/Research.tsx` (news, answer sources) show the quote alone. `fromTheirSite` (old homepage sources, or `from_site`) adds the plain text " · their website".

### Connected objects (2026-12-11, decision 114)

`src/ui/Connections.tsx` reads `GET /api/companies/{company_id}/connections` (query key `["connections", companyId]`, refreshed by every action that already refreshes leads, Review or LinkedIn). `PersonLinks` shows one person's links (their place on the company's page, their email, their LinkedIn message, the company's open roles or buying signals) and leaves out the page it is on (`here`: `email`, `linkedin`, `record`); it sits in the Review panel (`pages/review/Panel.tsx`, every layout), the LinkedIn reader (`pages/linkedin/Reader.tsx`) and each person on the company's page (`pages/records/People.tsx`, whose rows carry `id="person-{contact_id}"` and are scrolled to and marked when the address names them). `CompanyPeople` folds out everyone at a company and reads only when opened, so long lists stay cheap: Open roles rows (`pages/jobs/RoleRow.tsx`, when there is someone to write to) and Buying signals rows (`pages/signals/SignalRow.tsx`). An email waiting for approval links to `/review?message=`; any other email state links to the person on the company's page; a LinkedIn message links to `/linkedin?draft=&person=` (with `state=` for sent or skipped). The LinkedIn page opens `?person=` like `?company=`. Your call's *Use LinkedIn path* opens `/linkedin?company=`. `CompanyLinks` (decision 115) shows the lead's own links from the same read: *Found by a search* (`/runs/$runId`, absent without a run), the campaign (`/campaigns?c=`, words `criteriaShort`) and the plan (`#plan` on the company's page, left out there, words `next`); it sits under `PersonLinks` in the Review panel and the LinkedIn reader and in the company page's header (`pages/Record.tsx`, replacing the plain *Campaign:* line). The search page (`pages/Search.tsx`) folds out `CompanyPeople` on each found and each touched company. The campaign page (`pages/Brief.tsx`) links *See its {records}* to `/leads?campaign=`, which the Records list reads as the `campaign` filter (`pages/records/query.ts::listQuery`, chip in `FilterBar.tsx`, cleared by the phone sheet's *Clear all*). Browser tests: `e2e/connections.spec.ts`, `e2e/connections-lead.spec.ts` (both kinds of workspace).

### Zero results, hints and disabled controls (2026-12-10, X8, X9)

- `ui/core.tsx::ZeroResults` is the one card for a list that filters or a search emptied (title, hint, each way out with the number it brings back, optional Clear). LinkedIn, Records, Signals and Jobs use it; `Empty` stays for "nothing yet".
- `ui/core.tsx::Button` takes `disabledReason`: while disabled it shows that reason (or its `title`) as a hint on hover, focus or long press, through a focusable wrapper. An icon-only button (children are only `aria-hidden` icons) shows its `aria-label` (or `title`) as a hint. Other icon-only controls are wrapped in `ui/Tooltip.tsx`.
- Phones: inputs, medium buttons and `QuietLink` are at least 44 px tall below 640 px, not only on touch screens.
| Leads list | 15 s (keeps the previous page while loading) |

A run still `queued` 45 s after it was created shows a "worker stuck" warning, because the worker is probably not running.

### Repeated setup and earlier versions (2026-12-10)

While `GET /api/setup` answers `reopened`, `app/Shell.tsx::Shell` sends a workspace admin from any page to `/onboarding` (members and read-only viewers are not sent). Arriving with no step, both flows show `pages/onboarding/Bookends.tsx::Again`: **Keep and continue**, **Start fresh** (`store.ts::useChooseMode`, `PUT /api/setup/reopen`; in fresh mode `useDraft` opens forms blank with `blankOf`) or **Skip setup** (`store.ts::useSkip`, which also replaces "Finish later" in the top bar while reopened). Settings → Setup check → **Earlier versions** (`pages/settings/SetupCheck.tsx::EarlierVersions`) lists and restores profile versions ([ADR 0061](../adr/0061-profile-versions-and-a-repeated-setup-that-keeps-what-is-saved.md)). The admin customer page has **Reopen setup** and **Empty all leads** (`admin/Customer.tsx::ReopenSetupConfirm`, `::EmptyLeadsConfirm`, typed slug; [ADR 0060](../adr/0060-staff-empty-a-workspaces-leads-and-every-opt-out-survives.md)).

### Constraints from the server

- **No inlined assets.** The CSP allows scripts, styles and fonts only from the same origin (`img-src` also allows `data:` and the logo host, `icons.duckduckgo.com`). So `vite.config.ts` sets `assetsInlineLimit: 0`, no CDN is used, and fonts are bundled.
- **Routing.** The server returns `index.html` for unknown non-API paths, so client-side routes work on reload. An unknown `/api/...` path returns a JSON 404, never the app shell.

### The guided tour

- **Content.** `steps.ts` holds sections (welcome, targets, runs, review, attention, leads, journey, lead, reports, settings, compliance). Each has a place (a route, or `lead` and `journey`, which open the newest lead) and steps with an optional `target`.
- **Behaviour.** `Tour.tsx` opens automatically on the first visit (`localStorage["outbound.tour"]`). It navigates to each section and highlights the first visible `[data-tour=<target>]` element, re-measuring every 250 ms. Next, Back, Skip section and End tour are always available, and it can be restarted from the header.
- **The rule** ([CLAUDE.md](../../../CLAUDE.md)): a PR that adds or changes a screen, a button or a flow updates `steps.ts`, marks the element with `data-tour="name"` (or `tour="name"` on a `Card` or `Tabs`), and updates the manual's "Guided tour" section. `e2e/tour.spec.ts` fails when a step points at something that does not exist.

## Building and developing

| Task | Command |
|---|---|
| Develop against a local API | `cd web2 && npm run dev`: port 5174, proxies `/api` to `:8000` |
| Develop against fake vendors | `uv run python -m scripts.e2e_server`, then `API_TARGET=http://127.0.0.1:8765 npm run dev` |
| Type-check and build | `npm run typecheck`, `npm run build` (writes `web2/dist`, which `outbound serve` serves) |
| Regenerate the API client | `npm run gen:api`: exports `web2/openapi.json` from the app (against a throwaway database) and regenerates `src/api/schema.ts`. CI fails if either is stale |
| Browser tests | `npx playwright test` |

**Playwright** runs against `scripts/e2e_server.py`: the real API and a real worker on a throwaway SQLite database, with the fake vendors from `tests/stages/world.py`, serving `web2/dist` on `:8765`. It uses one worker, no retries, and keeps traces on failure. `e2e/helpers.ts` fails a test on any page error, console error or 5xx response, and marks the tour as seen.

The production image builds `web2` in a Node 22 stage and copies `dist` into the Python image (`Dockerfile`).

## Invariants

- The client is generated from the server's own OpenAPI document; CI refuses a stale one.
- Every write carries the CSRF header.
- Status words and colours come only from `lib/status.ts`.
- Every tour step points at an element that exists.

## Security and privacy

- **Session.** The cookie is `HttpOnly`, so the app never reads it. Session state is the `["me"]` query.
- **Rendering.** Lead and email text is rendered as text, never as HTML; the strict CSP is the second line.
- **Browser storage.** Only whether the tour was seen, and the theme.

## Tests

| File | Proves |
|---|---|
| `e2e/loop.spec.ts` | Targets to review to draft, and an unapproved email is never drafted; rejecting needs a reason; a lead held by its country rule goes on once the rule is skipped, and approval asks to confirm it |
| `e2e/lead.spec.ts` | A consent hold released by adding a person who consented; edit and delete (typed domain); suppress asks first and reports what it cancelled |
| `e2e/screens.spec.ts` | Every screen opens without errors on a laptop and a phone; add leads (check-only, upload preview, website confirmation); header search; settings, policies and privacy, campaigns and mailboxes; the country-rules switch and banner; not-found page |
| `e2e/tour.spec.ts` | Every tour step points at something that exists; navigation |

## List filters

Filters live in the link, so a reload, a shared link and the back button keep them. Records and LinkedIn ready have a filter bar of their own (`pages/records/FilterBar.tsx`, `pages/linkedin/filters.tsx`). `ui/FilterMenu.tsx` gives the other lists a `QuickChips` row (one scrolling line, `FilterPill`s) and a `FilterMenu` ("Filters" button with a count, one choice per group, Apply and Clear). Jobs uses `remote`, `posted` and `contact` (server params of `GET /api/roles`, because the list is paged); Records adds `added=1|7|30` (server `added_days`) as an "Added this week" chip and a Filters menu group; no company row carries an industry or a size class (size classes belong to the brief, `domain/company_size.py`), so those two filters are not offered. Needs you keeps its in-page filters and gains a hold-reason select (its state is not in the link). To approve (chips on the phone layout too) narrows the loaded queue with `only=flagged|hot` (the queue is not paged, so a client filter is true).

### Phone lists (2026-12-09)

Below `sm` (640px, `ui/usePhone.ts`) Records (`pages/Records.tsx`, `pages/records/Phone.tsx`) and Your call (`pages/needsyou/Filter.tsx`, `ScrollTabs`) swap the wrapping tab, select and pill stack for `ui/phone.tsx`: `PhoneControls` (search, Filters with a count badge, Sort), `ScrollTabs` (one row, zero-count tabs hidden), `ActiveChips`, and bottom `Sheet`s on the native dialog (focus kept inside, Escape, scroll lock, safe-area padding) with `SheetSelect`, `Segmented`, `SwitchRow` and `SortSheet` (direction words per key; Records' are in `PHONE_SORTS`, true to the server's `_SORTS` default order). Filters apply as they are chosen; the footer count is the counts endpoint's total. Desktop and the shared `Tabs` are unchanged; LinkedIn (`pages/linkedin/Phone.tsx`: Filters sheet with country, score, email/address and Hot; Sort sheet over `sort`/`dir`; state tabs; chips) and Jobs (`pages/jobs/Phone.tsx`: one sheet with a select per group; closeness tabs; chips; no sort because the page has none) use the same parts (2026-12-09; `PhoneControls` takes no `onSort` for a page without sort). To approve already has a one-card pager with a chip row and stepper on a phone, and Searches has no filters, tabs or sort, so both keep their layout. Specs: `e2e/phone-lists.spec.ts`, `e2e/phone-lists-2.spec.ts`.

## Known limitations

- `lib/status.ts` cites a "design brief, Section 7" that does not exist ([R-19](../tech-debt-and-risks.md#r-19--p3--housekeeping-stale-references-and-inconsistent-versions)).
- The legacy `web/` is still built, tested and audited in CI, and Dependabot watches it instead of `web2/` ([R-16](../tech-debt-and-risks.md#r-16--p2--supply-chain-gaps-in-update-and-pinning-coverage)).
- The `web2` package version (0.1.0) is not tied to releases.

## Extending it

Follow [add a screen or tour step](../guides/add-a-screen-or-tour-step.md): a lazy route, a page using `QueryState` and `ok()`, status words from `lib/status.ts`, `data-tour` marks, tour steps, a `screens.spec.ts` check, and the manual.

## Planned

- Phase 4 turns on **Replies**; Phase 5 turns on **Sending**: [phase-4-close-the-loop.md](../../phases/phase-4-close-the-loop.md), [phase-5-automated-sending.md](../../phases/phase-5-automated-sending.md).
- Phase 6 adds users and workspaces to the shell: [phase-6-saas-ready.md](../../phases/phase-6-saas-ready.md).

## Screenshots

`web2/e2e/shots.spec.ts` writes a PNG of every screen (desktop and phone, light and dark) to `web2/shots/`, which is not committed. It compares nothing: it is for looking at a change before and after. It is skipped unless `SHOTS` is set, so the normal test run is unchanged.

```bash
cd web2 && npm run build && SHOTS=1 npx playwright test shots
```

## How to refresh this page

```bash
cd web2
grep -n "page(\"/\|path: \"/" src/router.tsx
grep -rn "refetchInterval" src
grep -n "\"scripts\"" -A6 package.json
npm run typecheck && npx playwright test --list
```

## Waiting on a model (`web4/src/ui/Thinking.tsx`)

`Thinking` shows pulsing dots and a short status line (`steps`, rotating, or `at` for a real phase) with `role="status"`; it appears only after `delayMs` (400 by default), keeps its height, and shows still dots and no ellipsis under `prefers-reduced-motion`. `showElapsed` adds seconds. `Button ai` swaps the spinner for the dots on AI waits only. Used in: the setup résumé draft (`onboarding/job/Resume.tsx`), the preview search phases (`onboarding/Preview.tsx::SearchPhases`), and the `ai` buttons for brief draft (`pages/Brief.tsx`) and revise / Write it again (`pages/review/Panel.tsx`). Test: `web4/e2e/thinking.spec.ts`.

`pages/Brief.tsx` shows the *profile changed* notice when `CampaignOut.brief_profile_changed` is true (decision 106): **Draft it again** asks first (the redraft replaces the fields) and is off while the form has unsaved edits; **Keep it as it is** calls `POST /api/settings/campaigns/{id}/brief/dismiss-refresh`. The auto-search reason `idle` is worded in `finding/AutoSearch.tsx`, `finding/EngineCard.tsx`, `Today.tsx` and `onboarding/Bookends.tsx`.

## Quick answers, From your roles and the step-4 search note (2026-12-09)

`lib/quick.ts::quickAnswers` reads the server's `quick_answers` for a field; Settings → Profile shows them as chips for years of experience (`settings/profile/Profile.tsx`) and onboarding uses them for kind and avoid. `settings/profile/derive.ts::aboutFromRoles` proposes a replacement About sentence when the saved one conflicts with the confirmed roles (a proposal, never applied unasked), `bareTitle` and `withDerived` fill the field of work from the latest title, and `refusedFields`/`refusedKeys` name a refused field with its limit and drop what was refused from the saved draft. `ui/PrivacyLists.tsx::proposalKept` keeps a proposed employer's current/former choice. `pages/onboarding/Preview.tsx` says the search is real and shows `skip-hint` after 12 seconds; `Frame.tsx` and `ui/overlay.tsx` make the stepper, footer and phase popups fit a phone. The tour (`tour/steps.ts`) was checked and needs no change.

Seller setup step 2 (`pages/onboarding/customer/Brief.tsx`): before the first draft `IdealCustomer` asks three optional questions (kept as typed in `ob.ideal.<workspace>.<campaign>`) and sends them with `useDraftBrief`; the form then shows *Example customers* (`seed_companies`) and, when `thinGaps` finds no summary, fewer than two must-haves or no rule-out, a notice with an explicit *Continue anyway*. The size served comes from the saved profile (`size_served`), not local storage. The server mirrors the check as the `brief` item of `GET /api/setup` (`domain.brief.onboarding_gaps`), a warning only.

## Today welcome (2026-12-09)

`web4/src/pages/today/Welcome.tsx` sits above Today's content (`data-tour="welcome"`); its rules are pure and unit-tested in `today/nextStep.ts::nextStep`, `completeness`, `facts`, `greeting`. Each card reads and fails on its own (profile, setup, status, LinkedIn drafts, sources). Salary floor is parsed from the active campaign's `icp_description` (`onboarding/job/form.ts::salaryFrom`); sources come from `GET /api/candidate/sources` (chips for four kinds, minimum two). Completeness is "N of M details filled" over `JOB_FIELDS` or `CUSTOMER_FIELDS`. Spec: `web4/e2e/today-welcome.spec.ts`. Seller parity (`e2e/seller-parity.spec.ts`): `nextStep` takes `seller` (`briefMissing`, `targets`, `mailbox`) and adds the `brief` and `mailbox` steps and a first-search step with an Add targets button; Today's `MailboxLine`, `LinkedInReady`, `ChatApps` and `TopCard` are the job layouts for both kinds; the Brief page's `QuickChips` and the `StartSearch` region chips only fill fields or choose places for one run; onboarding Preview uses `JobCards` for both kinds with `SELLER_PHASE` names; `review/Panel.tsx` re-checks a seller's edit through `POST /api/review/{id}/check` (the server lints a seller's edit). Set up again works for both kinds (`routers/setup.py::reopen`, `SetupService.set_reopened`; `onboarding/customer/Flow.tsx` starts at step 1 when `reopened`; `e2e/seller-reopen.spec.ts`).

## Chat app suggestions (2026-12-11)

`web4/src/lib/chatApps.ts` holds the rules for every suggestion to connect a chat app: workspace admins acting as themselves only (`useChatAppsAdmin`), only while `GET /api/integrations/mcp` answers `enabled` with no app and no token, all reading the one `["mcp"]` query Settings → Chat apps uses (cached five minutes from here, so no suggestion adds a request). At most one per page:

- Your desk: a card at the foot of the side column (`pages/today/ChatApps.tsx::ChatAppsNudge`, `data-testid="chat-apps-nudge"`), × and **Not now** dismiss it under `outbound.chat-apps-nudge`.
- Network: one muted line above the messages, drafted tab only, never on an empty or error state (`pages/LinkedIn.tsx::ChatAppsHint`, key `outbound.chat-apps-network-hint`).
- The last onboarding step: a small card under "While you wait" (`pages/onboarding/Bookends.tsx::AllSet`).
- "New" labels (`ui/NewChip.tsx`) on Settings → Chat apps (`pages/settings/nav.tsx`) and the account menu's **Connect a chat app** (`app/AccountMenu.tsx::ConnectChatApp`, mounted only while the menu is open), until `CHAT_APPS_NEW_UNTIL` or until the person opens Chat apps (`outbound.chat-apps-tab-seen`, set by `settings/ChatApps.tsx::ChatAppsTab`).

Flags are kept by `setFlag`/`useFlag` (localStorage, with an in-memory fallback, shared through `useSyncExternalStore` so a label goes the moment the tab opens). Each click calls `recordNudge(source)`, a fire-and-forget `POST /api/activity/nudge` that never blocks or errors the page. Once an app is connected, Settings → Chat apps opens with "{App} is connected" for the newest app and **Try these in {App}**: three questions the tools answer, each with a Copy button (`TryQuestions`). The bell's one-time `chat_apps:announce` account notice opens Settings → Chat apps (`lib/notices.ts`). Spec: `web4/e2e/chat-apps-nudges.spec.ts`.

## Feedback panel (2026-12-11)

A speech bubble in the top bar, left of the bell (`web4/src/feedback/Feedback.tsx::FeedbackButton`, shell menu `"feedback"`), for every member of the workspace; the frame leaves it out while staff view a workspace read-only (`isViewing`). The account menu's **Send feedback** and the palette's **Send feedback** action open the same panel through `openFeedback()` (window event `outbound:feedback`, as the tour does). On desktop it is a 380px non-modal dialog under the icon, the page untouched; under 640px it is the shared bottom `Sheet` (dimmed, focus kept inside). Escape, × or a click outside closes it (`app/menus.tsx::useDismiss`), and focus goes back to the icon.

- **Chips send at once** (`feedback/chips.ts::chipsFor`): the page's own chip first (`/review` "This draft is off", `/leads/{id}` "Wrong company details", `/runs` and `/runs/{id}` "These aren't good fits"), then five common ones. The panel then reads "Thanks. Add a detail?" with the chip and the page name in the workspace's words (`pageName`), and **Add** sends a second message with the same chip. After any send it closes after four seconds (a bar runs down, `styles.css::countdown`) unless the person types or focuses a control.
- **Words:** Enter sends, Shift+Enter makes a new line; **Send** is off until there are words or a picture. The server needs a chip or words, so a picture with no words is sent with the line "See the picture."
- **Picture (desktop only):** `feedback/screenshot.ts::capturePage` loads `modern-screenshot` (MIT, its own lazy chunk `screenshot` in `vite.config.ts`, about 9 kB gzipped) only when the camera is pressed, hides the panel (`data-feedback-skip`), draws the visible part of the page at most 1600px wide as WebP (JPEG fallback), and lowers the quality until it is under 1.2 MB. `Highlight.tsx` lets the person drag one box on the thumbnail, sent as 0 to 1 fractions. A failed capture says only that the picture could not be taken.
- **Mic:** where the browser has `SpeechRecognition`/`webkitSpeechRecognition` (`feedback/speech.ts::useSpeech`): interim results fill the box live after what was typed, with a Listening line, **Stop**, and a note that the browser's speech service may process the audio.
- **Context** (`feedback/context.ts`): the page path without its query string, the browser family (never the whole user agent), the window size, and the last ten failed API answers as `{request_id, status}` from the `X-Request-ID` header, kept in memory by a `client.use` middleware (feedback's own refusals are left out). The app has no build stamp, so no app version is sent.
- **Refusals in plain words:** 429 "You've sent a lot just now. Try again in a few minutes.", 413 "That picture is too big. Remove it and send your words.", anything else a plain sentence. Spec: `web4/e2e/feedback.spec.ts` (`@feedback`; `POST /api/feedback` is stubbed, the capture and speech are not run).

## Installable app (2026-12-12, decision 120)

- **Manifest and icons:** `web4/public/manifest.webmanifest`, `icon-192.png`, `icon-512.png`, `icon-maskable-512.png` are outputs of `scripts/theme.py` (`[pwa]` colours, `[favicon]` tile; PNGs rendered by `web4/scripts/render-icons.mjs`); `--check` fails on a stale one. `index.html` links the manifest; there is no theme-color meta (it would be a colour outside the theme file).
- **Service worker:** `web4/pwa/sw.js` is a template; the `serviceWorker()` plugin in `vite.config.ts` writes `dist/sw.js` on build only, with `VERSION` (a hash of every built file name, the template and the cached `public/` files) and `SHELL` (the entry chunk, its imports and CSS, the offline page and its `offline.css`/`offline.js`, the manifest and icons). `/assets` and `/fonts` are cache-first (status 200, same origin, not redirected only); navigations are network-only with `cache: "no-store"`, falling back to `/offline.html`; `/api/`, `/p/`, `/mcp`, `/.well-known/`, the OAuth paths and Range requests are never touched. Nothing else is cached.
- **Updates (`src/lib/pwa.ts`):** the new worker calls `skipWaiting` on install; on `controllerchange` (not the first one) the page reloads when it is hidden, or at the next `visibilitychange` to hidden. `vite:preloadError` reloads at once, at most once a minute (`sessionStorage`). Registration is production-only and checks for an update hourly and when the tab is shown.
- **Sign-out:** `clearCaches()` (account menu, admin console) and the server's `Clear-Site-Data: "cache"` on logout; `"storage"` is never sent, since drafts live in `localStorage`.
- **Install panel:** `pages/settings/InstallApp.tsx`, under Appearance in Name & look, built from `Panel` and `SettingRow`: **Install app** when the browser fired `beforeinstallprompt` (`canInstall`, `onInstallChange`), the two Safari steps on iOS (`isIos`), a one-line confirmation when standalone or `justInstalled`, and no panel otherwise.
- **Offline page:** `public/offline.html` with `offline.css` (colours in a generated block from `[offline]`) and `offline.js` (no inline style or script: the server's CSP forbids them); reloads on `online` and checks the server every 15 seconds while the device is online.
- **Tests:** `e2e/pwa.spec.ts` (`@pwa`; manifest and icons, registration, offline page, `/api` not answered from a cache, the install panel with a simulated `beforeinstallprompt`). Every other spec runs with `serviceWorkers: "block"` (`playwright.config.ts`).

## Engine pulse (2026-12-09)

The engine chip's dot (`app/Shell.tsx`, `styles.css::engine-pulse`) pulses slowly while the engine is idle; the mailbox warning dot stands still; both are off under `prefers-reduced-motion`. Checked by `e2e/engine-pulse.spec.ts`. Job Search pages take their names from `mode/dictionary.ts`; `ui/Logo.tsx` is the mark top-left.

## Tooltips (2026-12-09)

`ui/Tooltip.tsx` wraps one control: a hint (`role="tooltip"`, in a portal so nothing clips it, flipped above when there is no room below) on hover after 400 ms, on focus, or a 500 ms touch hold; Escape, scroll and resize close it; the control keeps its own name and gets `aria-describedby` only while the hint shows. Every hint's words are in `lib/hints.ts` (`HINTS`, nav hints per kind of workspace via `navHint`); `lib/hints.test.ts` keeps each to one sentence of at most 12 words. Use it only where a label is cryptic. Spec: `e2e/tooltips.spec.ts`.
- **Staff Analytics and Keys (2026-12-11, ADR 0057/0058):** `web4/src/admin/analytics/` holds `Analytics.tsx` (the page, tabs, period, workspace and kind filters and the one **Export CSV**, loaded with `React.lazy` from `AdminApp.tsx`), `tabs.tsx` (Vendors, Email finding, Discovery sources, AI models and Costs, each reading `GET /api/admin/analytics/{vendors,waterfall,sources,models,costs}`), `Keys.tsx` (the Keys tab of `Vendors.tsx`, also lazy, from `GET /api/admin/analytics/keys`, with the per-key panel and status strip), `charts.tsx` (recharts: stacked area and bars, lines with a dashed threshold, horizontal bars, an SVG sparkline; legend chips that toggle series; drag-to-zoom through `ZoomProvider` and `ZoomBar`; a bar click filters the table) and `ui.tsx` (tabs, CSV, number and day helpers, no chart code). Recharts is its own chunk (`vite.config.ts` group `recharts`) that only these two pages import, together with the Activity page's lazy `Insights.tsx`, so neither the customer bundle nor other admin pages load it. Series colours are `--chart-1` to `--chart-6` in `theme/theme.toml`. Recharts reads only direct children: pass axes, grid and tooltip as an array, never a fragment. `e2e/admin-analytics.spec.ts` (`@admin`) seeds fake calls through the test server's `POST /e2e/calls`. The admin console has no guided tour, so `tour/steps.ts` is unchanged.
- Lead page readability (2026-12-11): fit criteria show the text, then a muted kind line, then the evidence quote at body size (70ch measure) with its source on its own line; Research section labels are sentence case, and market-news detail is body size (`pages/records/Score.tsx`, `Research.tsx`).
- **Admin console on a phone (2026-12-12):** below `lg`, `admin/AdminApp.tsx::PhoneTabs` replaces the sideways strip of twelve links with a bottom tab bar (Overview, Board, Customers, Users) and a **More** `Sheet` (`ui/phone.tsx`) that holds the other pages by group plus Back to app and Sign out (hidden from the header below `sm`); the sheet closes when the path changes. Every admin `Td` carries a `label` so the phone card (`admin/kit.tsx::Table`) names each value; action cells use `max-sm:justify-end`. A grid holding a wide chart sets its column to `minmax(0,1fr)` so the chart scrolls inside its card instead of widening the page (`admin/activity/Insights.tsx`).
