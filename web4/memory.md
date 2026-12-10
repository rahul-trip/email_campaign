# web4 handoff memory

Read this first when resuming. It is the one place that says where the web4 work stands. The main
thread keeps it current; parallel agents never edit it (they report to the main thread).
Last updated: **2026-12-07 22:30 IST, handover to a new session.** Start with "HANDOVER" below; the
older sections further down (Status, Next steps, gap lists) are history and partly out of date.

## HANDOVER — start here (2026-12-07 22:30 IST)

### State in one paragraph
Branch `phase-6/web4-foundation` (base main 97fc3d88). **Nothing is committed** (~80 changed paths:
`web4/` untracked, plus backend, docs, tests, CI, Dockerfile, `scripts/theme.py`, web3's generated API
client). Every web4 page is built; part-2 screens 70-97 are built (see table). `npx tsc --noEmit` and
`node scripts/check-tokens.mjs` pass as of 22:25. Three screens are still generating in Stitch
(none now: all part-2 screens delivered). One builder agent (guided tour, screen 96)
finished at handover (guided tour built; see the table).

### Owner decisions (binding; most made 2026-12-07)
- **Stitch: best model only** (`GEMINI_3_8_FLASH`; the only other option is 3.5 Flash-Lite). Never downgrade
  without asking. The default (unset) model counts as best; screens 86-94 (default model) are **kept**.
  **No resends**: a timed-out generation is polled by title; the first copy to appear wins, later copies
  are marked `superseded` in `design-refs/manifest-part2.json`. Never delete Stitch screens/projects.
- **Agents:** Sonnet for everything now, **including the Stitch designer**; backend work by a Sonnet
  agent at medium effort. (Memory files `subagent-models.md`, `stitch-best-model.md`.)
- **Short, scannable labels** everywhere ("make it easy for the user"); long explanation in a line beside.
- **Accounts table keeps the new column set** (no four fixed fact slots in the table; cards keep them).
- **Email-link sign-in: yes**, platform staff excluded, **no web3 feature** (web3 only got its regenerated
  API client). Skip Google/Microsoft sign-in.
- **Report credits fixed** (owner said yes): reports include per-lead charges.
- Job Search badge: outline teal (shown to owner, no change asked). Customer Search: filled aubergine.
- web3 is not a design source (API/behaviour reference only). Screens are the spec; truth beats the
  screen (never claim what the server does not do).
- "Raise PR" = create **and merge** (global rule). PR comes at the end, only when the owner says.

### Stitch
- Part 1: project `15443564456104898467`, PNGs `design-refs/00-61`, manifest `design-refs/manifest.json`.
- Part 2: project `13658747076910735734`, design system `assets/13506404391902959021`; PNGs
  `design-refs/part2/70-97`; index `design-refs/part2/README.md`; manifest `design-refs/manifest-part2.json`;
  in-flight prompts and duplicates `design-refs/part2/pending-prompts.md`. Next PNG number **98**.
- `list_screens`/`get_project` lag an hour or more; `get_screen` does not record the model.
- **In flight (poll by title, do not resend):** 18 "Jobs — open roles and Work at a Startup (JS)" (two
  sends: default and "(JS, best)"); 19 "Plan & credits — admin and member views (CS)" (two sends);
  23 "Admin — Plans, read-only for a platform admin" (one send). Entry 23's "AI models" part needs no
  screen (done in code, see below). Duplicates to mark superseded when they appear: the later copy of
  18 and 19, the unset-model "Onboarding — welcome… (both modes)", two Accounts resends of entry 13.
- Superseded already: e2d03888 (Accounts, Flash Lite), 5924eb72 (Today CS, Flash Lite), a011e8f2,
  924ba8c5 (Flash Lite), 6c74adcd (Today JS dup), 1cccc895 (LinkedIn dup), 579139f3 (banners old).
- Part-2 HTML exports are **not saved** (`html_saved:false`): fetching with the Stitch API key via curl was
  blocked by the permission check; do not work around it. Merging manifest.json + manifest-part2.json is open.

### Part-2 screens → code (all built unless noted)
| Screen | Code |
|---|---|
| 70-73 get started (choose/create/join/deleted) | `pages/getstarted/*`, `app/Home.tsx`, `app/Public.tsx` |
| 74-77 shell: switcher, account menu, bell, palette, banners + engine chip | `app/{Shell,Switcher,AccountMenu,Bell,Palette,Banner}.tsx`, `lib/engine.ts` |
| 78 Searches engine control | `pages/Searches.tsx`, `pages/finding/*` |
| 79-81 account detail (CS), edit drawer, JS extras | `pages/Record.tsx`, `pages/records/*` |
| 82 proof page editor | `pages/ProofEditor.tsx`, `pages/proof/*` (only verified with a mocked page) |
| 83 LinkedIn messages | `pages/LinkedIn.tsx`, `pages/linkedin/*` |
| 84 What to do next | `pages/Triage.tsx` |
| 85 Reports | `pages/Reports.tsx`, `pages/reports/*` |
| 86/87 Today CS/JS | `pages/Today.tsx`, `pages/today/*` |
| 88 Needs you | `pages/NeedsYou.tsx`, `pages/needsyou/*` |
| 89 Accounts filters/views | `pages/Records.tsx`, `records/{query,ViewMenu,FilterBar,Table}.ts(x)` |
| 90 JS profile sources | `pages/settings/profile/*`, `settings/Profile.tsx` |
| 91 Setup check | `pages/settings/SetupCheck.tsx` (`?tab=setup`) |
| 92/93 campaign gate CS/JS | `app/gate/*` (Shell uses `useGate`) |
| 94 Policies & country rules | `pages/Compliance.tsx` (`?view=policies`), `pages/compliance/*`, menu entry in `settings/nav.tsx` |
| 95 onboarding Welcome / All set | `pages/onboarding/Bookends.tsx`, flows |
| 96 guided tour | `web4/src/tour/{Tour,steps,start}.ts(x)`; data-tour on nav items in Shell; "Take the tour" in ⌘K and account menu (built, walked in both modes light/dark/390px with setup mocked) |
| 97 Not found | `app/NotFound.tsx` |
| 98 Jobs (entry 18) | `pages/Jobs.tsx`, `pages/jobs/{RoleRow,StartupCard}.tsx` (built; mocked data only; "Note ready" matched from the first 100 review items) |
| 99 Plan & credits (entry 19) | `pages/settings/Plan.tsx` (members may open it: Billing group admin:false) |
| 100 Admin Plans read-only (entry 23) | `admin/Plans.tsx`; AI models open to platform admins |
| 62-6f part-1 screens never saved before | being saved; then conformance passes on Searches, Target profile, first-day Today, states board, admin overview, chat apps, JS companies list, JS needs you, JS review mobile |

### Backend changes on this branch (uncommitted; all tests the agents ran passed)
- Rule-out from "Not a fit" (+undo), archive/unarchive leads (migration **0053** `archived_at`, engine skips
  archived), `GET /api/companies/counts`, email-link sign-in (migration **0054**, `POST /api/auth/sign-in-link`
  and `/use`, 15 min, single use, staff refused, 3/address/15 min limit also on `/password/forgot`).
  ADRs 0049, 0050; PLAN decisions 80-82. Source worktree `.claude/worktrees/agent-a0b447df07d50f837`
  (branch phase-6/web4-backend, locked) — **remove after the commit**; its changes are already applied here.
- Report credits (R-78): cost/daily/journey/summaries include lead charges; `CostOut.lead_charges`,
  `JourneyOut.lead_charges_milli`; ADR 0045 and PLAN decision 48 updated.
- `WEB_APP=web4` serves web4 (default stays web3). Docker image still builds **only web3** — do not set
  `WEB_APP=web4` in Doppler until the Dockerfile builds web4. New CI job `web4` (gen:api stale check, tsc,
  check-tokens, build) and web4 audit; `scripts/affected_tests.py` knows web4; `tests/api/test_web_app.py`.
- Main-thread web4 fixes today: lazy routes + vendor chunks (no size warning); one notification wording file
  `lib/notices.ts` (bell + Today); error toasts stay until dismissed; setup banner hidden on Settings and under
  the gate; JS menu "Your profile", account item "Name & look"; admin Plans (read-only) and AI models
  reopened to platform admins (web4 had made them superadmin-only).

### Test servers (STOPPED at handover, 22:35; start them again as below, stop by PID when done, never pkill)
- Fake-vendor API `uv run python -m scripts.e2e_server` on :8765. Its data is fresh on each start (it now
  includes the report-credits fix): seed accounts as in "Where things are", and recreate the job workspace
  (`POST /api/me/workspaces {"name":"Alex Job Search","kind":"job_seeker"}`, slug `alex-job-search`).
  Test mail: `GET http://127.0.0.1:8765/e2e/outbox`.
- web4 dev `cd web4 && API_TARGET=http://127.0.0.1:8765 npx vite` on :5176.
- Sign in `operator@e2e.example` / `E2e-password-1234567!` (not staff). A fresh browser with two workspaces lands
  on the chooser at `/`: go to `/w/<slug>/...` directly. Browser scripts: scratchpad of the old session
  (`.../scratchpad/lazy/*.mjs`: smoke, darkphone, arch, bell, gate) using
  `web3/node_modules/@playwright/test` with `channel: "chrome"`.

### What is left, in order
1. Tour (96) is DONE. Add this paragraph to `docs/USER_MANUAL.md` "Guided tour" when web4 ships:
   "The first time you open a workspace on a browser, once setup is done, a short tour opens by itself: six
   steps, one for each place in the menu (Today, To approve, Needs you, your accounts or companies, Searches,
   and your ICP brief or target profile). Each step dims the page, rings the menu item and says what that
   place is for. Next (or →, ↓, Enter) goes on, Back (or ←) goes back, Skip tour or Escape closes it; the last
   step says Done. On a phone it points at the bottom bar; Searches and the brief are under More. It opens once
   per browser for each kind of workspace. To see it again, press ⌘K and choose Take the tour, or choose Take
   the tour in your account menu." Steps: `web4/src/tour/steps.ts`; remembered in localStorage only
   (`outbound.web4.tour.{job|customer}.{userId}`). Not verified: arriving straight from real onboarding
   (useSetup caches 10 s), read-only viewer. No browser test for it yet (web3 has tour.spec.ts).
2. Poll Stitch for 18, 19, 23 (no resends); build each with a Sonnet builder on disjoint files (Jobs:
   `pages/Jobs.tsx`, `pages/jobs/*`; Plan & credits: `pages/settings/Plan.tsx`; Admin Plans: `admin/Plans.tsx`),
   then browser-compare with the PNG. Pending-prompts.md lists the Jobs prompt's corrections.
3. Start the e2e server and web4 dev server, seed, recreate the job workspace, then a full browser pass: every route, both
   modes, light/dark, 390px, plus flows by hand (approve, onboarding, settings saves, email link, archive,
   rule-out, gate save). Not yet verified with real data: proof editor, Credits/Websites tabs on Needs you,
   job-mode archive/rule-out, read-only viewer views, several error states.
4. Docs: `docs/phases/PROGRESS-6.md` (web4 + today's backend), a PLAN/ADR note for web4, `docs/USER_MANUAL.md`
   (email link, tour, new screens when web4 ships), `web4/README.md` gaps.
5. Decide with the owner: commit `design-refs/` (~7 MB+) or not; merge the two manifests.
6. One full test run (Python suite + web3 browser suite as the repo rules say; Haiku runs, one at a time),
   then commit, and raise PR **only when the owner asks** (then merge, sync main, remove the backend worktree,
   stop servers).

### Open questions / known gaps (tell the owner)
- Server texts still say "lead" in places (`services/setup.py` "lead(s)", policy refusal "Edit this lead").
- `/password/forgot` answers slower for a known address (timing leak, pre-existing).
- Rollback to code before migration 0053 would list and work archived leads again.
- Needs you menu badge excludes address checks shown on the page (recommended: keep).
- Members can save a campaign (CAMPAIGNS_WRITE); gates show "admin has to set this up" only where admin-only steps block.
- Triage "Skip" lasts for the browser tab only; LinkedIn page counts capped at 200; run summaries still show per-call credits (0 since ADR 0045, recorded in R-78 "Left").
- Job Search: "Start a full search" in onboarding now ends at All set instead of /runs (one-line change back).

## BROWSER TEST PASS — how to run it (give this section to the test agent)

Owner rule: **test runs are done by a Haiku agent** from these exact steps. It reports evidence only
and edits nothing; a Sonnet/main thread fixes what it finds. Never run two browser passes at once,
and do not run it alongside the full Python suite (the machine is short of memory: check
`uptime` and `sysctl vm.swapusage` first; wait if swap is nearly full).

1. Start the two servers (from the repo root), each in the background, and note their PIDs:
   - fake-vendor API: `uv run python -m scripts.e2e_server` (port 8765)
   - web4: `cd web4 && API_TARGET=http://127.0.0.1:8765 npx vite` (port 5176)
   Ready when `curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8765/api/auth/me` gives 401
   and `curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:5176/sign-in` gives 200.
   If they are already running, do not start them again.
2. Seed invented data once per API start: `sh web4/scripts/seed-e2e.sh`, then wait 30 s.
   (Adds 4 accounts and a run to workspace `default` (Customer Search) and creates the empty Job
   Search workspace `alex-job-search`. Sign-in: `operator@e2e.example` / `E2e-password-1234567!`;
   staff: `staff@e2e.example`, same password, a superadmin. Test mail: `GET :8765/e2e/outbox`.)
3. Run once, with a 20-minute timeout: `node web4/scripts/browser-pass.mjs`
   (Chrome via `web3/node_modules/@playwright/test`, channel "chrome". It visits 25 workspace
   routes × 2 workspaces × light/dark × 1440/390 px plus 8 public pages, then 6 flows: archive +
   undo, ⌘K to Reports, the bell, the review queue, the Job Search gate, the emailed sign-in link.
   The guided tour is marked seen so it does not cover the page.)
4. Results: `web4/test-results/browser-pass/report.json` and `shots/*.png` (git-ignored).
   Report, from report.json:
   - the summary line the script printed, or its full error if it crashed;
   - every page with `errs` non-empty, `over > 0`, `notBuilt` true or `h1` "(no h1)": name, url, h1,
     over, and every errs line exactly;
   - pages with `small > 0` or `tiny > 0` (name, small, tiny; at most 40 rows, then a count);
   - every flow: name, ok, note exactly;
   - totals.
5. Clean up: stop only the servers you started, by PID (never `pkill`), and any Chrome the script
   left (command line containing `--headless` started by you).

Known, not bugs: `/w/alex-job-search/*` pages show the "What are you looking for?" gate (setup not
done); `tiny` counts include links inside sentences, which the accessibility rule allows.
Last run (2026-12-08 00:30, before fixes): 208 page views, no overflow, crashes or failed API
calls; 3 flows failed only because the tour covered the page (fixed since).

## Goal

Build `web4/`: the dual-mode redesign of the React app, in a new folder beside `web3/` (the app in
use, never changed by this work). One app, two kinds of workspace:
**Job Search** (`workspace.kind == "job_seeker"`) and **Customer Search** (`"seller"`). About 90% of
screens are shared; the modes differ only by words (`src/mode/dictionary.ts`) and one accent colour
(`--accent-mode`). The owner asked for the whole redesign to be built ("complete everything").

- Design: Stitch project `15443564456104898467` ("Outbound — Dual-Mode Redesign"), design system
  `assets/15008687136132709963`. About 40 screens. The API only lists the first 20; open the project
  in the Stitch app to see all. Screen IDs are at the bottom.
- Spec the owner gave (fundamental rules): semantic tokens only; mode badge in the top bar; one
  workspace = one mode; domain nouns only through the dictionary; 5 type levels, tabular numbers;
  every interactive piece has default/hover/focus/active/loading/disabled/empty/error; WCAG 2.2 AA;
  Today-first landing; explainable scoring (Pass/Fail/Unknown + evidence); undo toasts; zero results
  never a dead end; pre-flight safety badges; sender address on the primary button; human approval
  on by default; defer mailbox OAuth until the first approve; autosave and resumable steps.
- Palette: **the existing one** (theme/theme.toml, aubergine + warm paper). Owner said keep it. The
  mode accent reuses existing colours: Job Search = the logo teal, Customer Search = aubergine. It
  marks only the mode badge icon, the 3px strip over the top bar and the selected menu bar; never
  text (teal on paper < 4.5:1), never a status.

## Where things are

Branch `phase-6/web4-foundation` (from `main` 97fc3d88). **Nothing is committed yet** (the owner has
not asked for a commit or PR). Files: `web4/` (new) and `scripts/theme.py` (modified: also writes
`web4/src/theme.generated.css` and scans `web4/src`).

Run: `cd web4 && npm install && npm run dev` (port 5176; `API_TARGET=http://127.0.0.1:8765` for the
fake-vendor server `uv run python -m scripts.e2e_server`; sign in `operator@e2e.example` /
`E2e-password-1234567!`). Checks: `npx tsc --noEmit`, `node scripts/check-tokens.mjs`,
`uv run python -m scripts.theme --check`, `npx vite build`.

Seeding the fake server by hand (what worked): login `POST /api/auth/login` (headers
`X-Requested-With: outbound`, cookie jar); add `POST /api/targets {company, person, title}` then
`POST /api/targets/{row_id}/confirm {domain}` with an invented `.io` domain (`.example` is refused);
start a run `POST /api/runs {"mode":"manual"}`; three drafts appear in ~20 s. A job-seeker workspace:
`POST /api/me/workspaces {name, kind:"job_seeker"}`; open `/w/<slug>/`.

## Architecture (web4/src)

| Path | What |
|---|---|
| `mode/dictionary.ts`, `mode/ModeContext.tsx` | `modeOf(kind)`, `DICTIONARY` (words per mode), `useMode()`, sets `<html data-mode>` |
| `styles.css`, `theme.generated.css` | Tailwind token map (copy of web3's, no seeker type scale) + `--accent-mode`; generated tokens (never edit) |
| `ui/core.tsx` | Button (primary/secondary/tertiary/danger), Card, PageHeader, SectionTitle, Block (skeleton), Empty, ErrorState |
| `ui/badges.tsx` | StatusBadge (pass/fail/unknown/check/verified/working: icon + word), ModeBadge, ScoreChip |
| `ui/DecisionCard.tsx`, `ui/Stepper.tsx` | polymorphic card with 4 fixed slots; the 7-stage pipeline |
| `ui/overlay.tsx` | `ToastProvider`/`useToast` (undo countdown 8 s), `ConfirmDialog` |
| `ui/form.tsx` | Field, Input, Textarea, Select, Switch, Segmented, ChipToggle, ChipEditor (amber "Needs check") |
| `ui/nav.tsx` | Tabs (counts), FilterPill (live count, disabled when 0), ZeroResults, MasterDetail |
| `ui/Meter.tsx`, `ui/Notice.tsx`, `ui/Criteria.tsx` | SpecificityMeter, Notice (one per thing), CriteriaList (evidence + source) |
| `lib/cards.ts`, `lib/criteria.ts`, `lib/pipeline.ts` | slot values read only from real API fields; criteria from `research.qualification.criteria`; status→stage map |
| `lib/usage.ts` | `useUsage`, `useCounts`; `lib/{format,status,outcome,words,theme}.ts` copied from web3 |
| `app/Shell.tsx` | frame: 7-item menu, mode badge, engine chip (`usage.engine`), credits, sign out; `NotBuilt` placeholder |
| `app/{session,SignIn,Home,Public}.tsx`, `main.tsx`, `router.tsx` | session helpers; email+password sign-in; Home redirect; public app; entry; routes |
| `api/client.ts`, `api/schema.ts` | copy of web3's typed client. Regenerate with `npm run gen:api` after an API change |

Routes keep web3's paths: `/`, `/review`, `/attention`, `/leads`, `/leads/$companyId`, `/targets`,
`/runs`, `/runs/$runId`, `/campaigns`, `/linkedin`, `/triage`, `/jobs`, `/reports`, `/compliance`,
`/settings?tab=`, `/onboarding`, `/mailboxes`→settings. Outside a workspace: `/sign-in` (SignIn),
`/admin*` (`admin/AdminApp.tsx`), everything else `app/Public.tsx` (`PublicApp`).
Each page file started as a `NotBuilt` stub exporting a fixed name; an owner replaces its stubs.

## Rules for anyone working here

- **web3 is not a design source.** The owner does not want web4 influenced by web3. Use it only as a map of the
  backend (which API routes exist, what the server refuses), because the server is shared. Layout, wording,
  grouping, flows and route naming follow the screens and the owner's spec. (Still inherited for now, and open to
  change: web3's route paths, `lib/status.ts` / `lib/words.ts` wording, `api/schema.ts` copy.)
- **The Stitch screens are the specification.** The owner made them on purpose. Open the PNGs in
  `web4/design-refs/` (index in its README.md; use the Read tool) BEFORE building or changing a page, and match
  layout, hierarchy, states and wording; where a written brief and a screen disagree, follow the screen. In
  a report, say which screens you opened and list any difference you kept. (Wave 1 agents skipped the screens;
  that was a mistake in the brief, and the conformance pass below fixes it.)
- Only the owner of a file edits it. Shared files (router.tsx, main.tsx, Shell.tsx, existing `ui/*`,
  existing `lib/*`, styles.css, package.json, README, this file) belong to the main thread.
- Tokens only (`check:tokens`); no hex, no `text-sm`, no `text-[13px]`. Words from `useMode().words`.
- A fact the API does not hold shows "Not known". Never invent data; never real people's data.
- Do not touch the Python backend from web4 work. Do not add dependencies.
- No servers, builds or browsers from sub-agents; the main thread does the one browser check.
- Machine is tight on memory (swap used ~6.5 of 8 GB): at most 4 agents at a time.
- Subagent model: Sonnet only until the owner says otherwise.

## Status

| Area | Owner files | State |
|---|---|---|
| Foundation: tokens, mode, kit, shell, sign-in, Today (both modes), router with every route | main thread | **done**, typecheck + tokens + theme check pass; Today screenshotted in light/dark, both modes |
| Review (To approve) | `pages/Review.tsx`, `pages/review/*` | **done** (typecheck + tokens pass; not yet seen in a browser) |
| Records list + detail, Needs you | `pages/Records.tsx`, `Record.tsx`, `NeedsYou.tsx`, `records/*` | **done** (typecheck + tokens pass; not yet seen in a browser) |
| Searches, one search, Brief editor, Add | `pages/Searches.tsx`, `Search.tsx`, `Brief.tsx`, `Targets.tsx`, `finding/*` | **done** (typecheck + tokens pass; not yet seen in a browser) |
| Settings, Reports, Do-not-contact | `pages/Settings.tsx`, `Reports.tsx`, `Compliance.tsx`, `settings/*` | **done**, matched to screens 60, 61, 00 (typecheck + tokens pass) |
| Onboarding, 5 steps × 2 modes | `pages/Onboarding.tsx`, `pages/onboarding/*` | **done** (agent built the steps and matched screens 10-14, 20-24; it stopped on the usage limit before wiring, so the main thread wrote `Onboarding.tsx`, `job/Flow.tsx`, `job/Mailbox.tsx`). Not yet seen in a browser |
| Public: landing (both modes), reset/invite/join/connect/remove-my-data/help | `app/Public.tsx`, `pages/public/*` | **done**, matched to screens 01-03, 00 (typecheck + tokens pass) |
| Admin console (staff) | `admin/*` | **done** (opened screens 00 and 60; typecheck + tokens pass; not yet seen in a browser) |
| LinkedIn, Triage, Jobs | `pages/LinkedIn.tsx`, `Triage.tsx`, `Jobs.tsx`, `linkedin/*` | **done**: LinkedIn by the agent (stopped on the usage limit, typechecks; review it in the browser), Triage and Jobs by the main thread. Jobs is in the Job Search menu |
| Shell: hide chrome on /onboarding; one banner at a time (engine stopped > out of credits > low credits > setup unfinished) | `app/Shell.tsx`, `app/Banner.tsx`, `lib/setup.ts` | **done**, typecheck passes |
| **Conformance pass (screens as spec)**: Review (40-42) **done**, Records (50, 51) **done**, Finding (21, 11, 00, 50, 31) **done**; Finding **done**; main thread: Today (30-32) done (Needs you card, This week list with credits, next-search time in the engine chip), mobile bottom tab bar and shared-kit check against 00 still to do | all page owners | in progress (wave 2 agents were told to open their screens up front) |
| Mobile bottom tab bar (Today, To approve, Needs you, records, More) | `app/Shell.tsx` | **done** |
| Final: wire anything missing, one browser pass (both modes, light/dark, mobile width), update README gaps, then ask the owner about commit/PR | main thread | after wave 2 |

## Next steps (in order)

1. **Browser pass, part 1 DONE 2026-12-07:** a scripted run opened all 38 routes (both modes, public, admin) on the fake-vendor server: no crashes, console errors, failed API calls or placeholders. Mobile approve button no longer breaks the address. Still to do: click through flows by hand (approve, onboarding steps, settings saves), dark mode, a page-by-page visual comparison with `design-refs/`. Original note: (when the machine is not busy: check `uptime`, swap): start the fake-vendor server and the dev
   server (see "Where things are"), seed as described, then screenshot every route in both modes, light and dark,
   at 1440 px and 390 px; put each next to its PNG in `design-refs/`, fix differences, fix runtime errors.
   Pages never yet seen running: everything except Today and sign-in.
2. Split the bundle per route (`lazy` routes in `router.tsx`); the build warns at >500 kB.
3. Decide with the owner: commit `design-refs/` (7 MB) or keep local; then commit on `phase-6/web4-foundation`
   and raise the PR (owner's rule: "raise PR" means create and merge). Not done: nothing is committed.
4. CI for web4 (typecheck, tokens, build), `outbound serve` option to serve web4/dist, `gen:api` freshness, browser
   tests; docs the repo rules require (`docs/phases/PROGRESS-6.md`, a phase or ADR note on web4, USER_MANUAL when it ships).
5. Close the API gaps below with the owner (rule-out endpoint, archive/undo, sign-in link/OAuth, counts endpoint, ...).

Agents: the weekly usage limit was hit on 2026-12-07 (resets 2026-12-09 21:30 IST); background agents could not run after that.

## Known gaps between the design and the API (decide before building)

- No email-link / Google / Microsoft sign-in (password only), so "mode preserved through sign-in" has
  nothing to carry. Mode is the workspace's kind (chosen by creating a workspace), not a sign-up choice.
- Card facts not stored as fields: company size/stage, salary, timezone overlap, posting age (`research` is untyped).
- Pass/Fail/Unknown needs an ICP brief; a lead without one shows no counts.
- Pipeline numbers are where leads sit now (`GET /api/status` → `by_status`), not weekly counts; Discovery has none.
- No API for: undo of a dismissal, live specificity/cost preview before a search, a sandbox preview
  before a mailbox is connected, per-step resumable onboarding progress, a log of what a chat app changed.
- CI does not build or check web4; `outbound serve` does not serve it. `web4/src/api/schema.ts` is a copy.
- Docs the repo rules call for are not updated yet (`docs/phases/PROGRESS-6.md`, a phase doc, ADR if
  web4 replaces web3, `docs/technical/...`).
- Agent reports add more gaps below as they come in.

### Gaps found by the Admin build
- Overview tiles "Drafts approved today" and "AI credits granted this month" show "Not known" (API has neither); hints show drafts made and credits used this month.
- Audit categories (Sign-ins, Customers, Credits & plans, Vendors & keys, Mailboxes, Pages, Other) filter in the browser over the latest 300 rows; the API filters only by one raw action code and a start date, so "To" and search are client-side too.
- Engine named once (Overview, typed-confirmation stop for everyone); per customer only Suspend / Restore (+ "Start automatic work" when staff had stopped it); Pause and Stop-automatic-work can no longer be created from the console. "Reveal key" removed (secrets never shown after save). Plans and AI models hidden for non-superadmins.
- `admin/whatsapp.ts` is copied from web3.

### Review conformance pass (screens 40-42, 00): done
- Queue is one joined card ("N drafts to approve", sort select in `?sort=`: Best fit / Oldest / Newest); detail header is a plain title with pre-flight badges directly under it (Customer) or subtitle + mini pipeline (Job); Job editor shows cited terms teal, unsupported claims amber, "Cited from your profile" column, Remove/Keep chip, tone row (each runs a rewrite); Customer editor has subject, message, read-only opt-out line, words/grade; sticky action bar with the sender address on the primary; mobile "To approve · 1 of 6" with collapsed "Why this account".
- Kept: pre-flight badges for suppression, domain history and cost read "checked on approve" / "not known" (API holds none; Stitch shows them green); Job Search page has a hidden h1 (accessibility) instead of a visible title; "Ask for changes" and the proof-page panel sit in collapsed sections the screens do not show; "Not a fit" opens the reason dialog (no rule-out endpoint).

### Records conformance pass (screens 50, 51, 00): done
- List is a bordered table (checkbox, record, four slots under mode headers, score, status, action), "Filters saved in the link" chip, "Add accounts" primary, "Reset filters" with undo toast, zero-results block with real counts and "Widen ICP brief".
- Detail: breadcrumb, "Researched Xd ago" chip, full-width stepper with Done / Needs you / Waiting / Pending words and the amber banner inside the card, score card with criteria + source host, people tiles; one primary below People ("Review draft" if one waits, else "Write LinkedIn message").
- Kept: no "What you'd cite" card and no stage/staff/role chips (API holds none); Must-haves/Good-signs line only when the parts add up to the score; rule-out link goes to /campaigns (no endpoint); bulk "Try again" has no undo (no archive route). Needs you has no screen image.

### Gaps found by the Public / landing build
- CTAs read "Sign in with your invitation" (+ "Ask for an invitation": the same link web3's sign-in uses), not "Start with your résumé/website": accounts are invite-only and there is no anonymous way to request a workspace.
- Left out because the product does not do or measure them: Pricing link, "Takes about 3 minutes", daily caps / warm-up pacing, "credits previewed before every run", footer Privacy link (no privacy page exists). "Live preview" is labelled "Sample preview" (static, invented).
- Sign-in by email link / Google / Microsoft does not exist in the API, so screen 03's buttons are not drawn. `SignIn.tsx` now reads `?intent=job|customer` (badge, heading, switch-mode link) and `?email=`.
- The "what a connected app can do" list on `/connect` and `/help/chat-apps` is worded from CLAUDE.md: check it against `outbound/api/mcp/guide.py`.

### Gaps found by the Settings / Reports / Do-not-contact build
- Do not contact: no search box, Source column or Remove (API stores only a one-way fingerprint, no source, no delete route; entries are permanent: the page says so). Filter by Reason with counts instead. No open data-requests list in the API: the card is the erase-a-person form (`/api/privacy/forget`) plus a pointer to the public Remove my data page. No CSV upload route: parsed in the browser, posted one by one.
- Mailboxes: no daily-cap edit or "used today" figure; per-mailbox sender override dropped (Who signs links to the sender profile). Domain safety is one block per sending domain.
- Chat apps: no default read-only choice (it is on the approval page and on token creation); no recent-changes list. No invoices; no guardrail switches beyond the per-lead budget (under Sending limits). No profile name edit under Your account. Job-seeker profile in Settings is a plain form (AI draft and sources are not there).
- Reports: periods 7/30/90 days; the "change" tiles compare with the period before.
- Members see only Mailboxes (their own) and Your account; admin-only tabs in the URL fall back to the first allowed tab; old tab names (`profile`, `integrations`, `account`) still land correctly.
- `ConfirmDialog` fixed-id bug found and fixed (now `useId`).

### Gaps found by the Finding build
- One "Start search" button always sends `mode:"mixed"` (10/25/50 companies, optional places for job seekers); disabled while one runs. No API for choosing sources: they are shown read-only.
- Past searches: the API has no per-run "found" count; "Found" = new + already-known leads, "Passed" = new leads, drafts = `copy.advanced`; a missing figure shows "–". The run page uses real candidate counts.
- Specificity meter is computed in the browser from how much of the brief is filled in; it says so and never claims a number of matches.
- No impact preview of a brief change, no count of matching companies, no credit price per fit, no undo for stopping a search or adding a company.
- Brief editor: follow-up-days field removed (did nothing); local draft with Restore/Discard; new rule-outs tagged "New" until saved; brief keys the page does not edit are preserved on save. Add page: one smart field (website / work email / LinkedIn / company name), extra fields under "Add detail".
- `pages/finding/runs.ts` is a copy of web3's `lib/runs.ts`.

### Gaps found by the Records / Needs-you build
- **No archive endpoint** for companies: bulk select offers "Try again" and "Clear selection"; nothing in Records can be undone, so releases use ConfirmDialog.
- Status tabs map to API buckets: Waiting for you = `ready`, Held = `decision` (held + stopped after all tries), Stopped = `screened_out`.
- Each filter pill and each zero-results blocker runs its own `limit=1` query for a real count (extra requests; fine for now, a counts endpoint would be better).
- Detail: no rule-out endpoint ("Not a fit" links to /campaigns); the API gives no cost for the next action, so none is shown; job-search Role focus / Remote / Salary read "Not known" in list rows (the list row has no best role); only matching-role count is filled.
- Needs you has a fifth tab, "Stopped steps", so failures outside contact steps are not dropped.
- Not ported from web3: consent withdrawal, suppress and delete, policy-skip. Email drafts are written by the engine; "Write LinkedIn message" is the only write-a-draft action (per person).
- `pages/needs/` is empty (folder can be deleted).

### Gaps found by the Review build
- Skip is local only (sessionStorage); no server-side skip. Its Undo works.
- "Not a fit" rejects with a reason; **no endpoint adds a rule-out to the brief** (the dialog links to /campaigns). A rejection cannot be reversed, so that toast has no Undo.
- Pre-flight badges: the API has no suppression, recent-contact or per-draft credit data. Suppression reads "Checked again on approve"; the other two "Not known". Email status and the opt-out line (found in the text) are real.
- Flagged claims: the API gives only the checker's issue list, no per-sentence spans, so "Remove" focuses the editor.
- Citations are matched by substring against the proof page's project titles; no structured citation data.
- Proof-page editing in Review is the short version (noticed / looking for / ask); full sheet preview is text only.
- Score breakdown shows Pass/Fail/Unknown counts, not web3's score parts.
- Review treats `!workspace.role` as read-only (isViewing was restored in session.ts afterwards; switch to it).

## Stitch screen IDs (project 15443564456104898467)

Components sheet `3284febaca1344d6b928dabc1a539a47` · Landing JS `d5f8cfb346264d419b632882d86108da` ·
Landing CS `61fa6011c7e446ae8a40b97ff8ff3dc2` · Sign in `478c7752eff045539819df53a0203c68` ·
Job onboarding 1–5 `cdbcd3b34ae34ff8b4568350c4f45b87`, `72aeb186692842568b606be0939523f5`,
`14d48ce6ad51419ba397740a4d492a9e`, `105abe2a49fd4d3ab725a2b76fabe452`, `2d1d22c693e14749bf7ae2a440acdc45` ·
Customer onboarding 1–5 `31970c5c5fb84e3db80bcbc869ac37a3`, `9c61ca6e6eb849758c81b2c79f4c0a6c`,
`5b23855fe62a4dcd92ef5674ec883e7f`, `4305ace9564944119366ffb945cf561a`, `d3663b57f1b04acd8275bf3dda8bdb76` ·
Today JS `532a4c68db3c47bd8faced1b32c122a7`, CS `fc0cd892e2b4491fb3da21588411caa0`, JS mobile `91c63feafda24a4d8352c87830c2f4d1` ·
Review JS `48ca9c5d83cd4b81bb21e40c408d05ac`, CS `516e05406cd44ab397af06117d666163`, CS mobile `4ef8a13f998e4ae6bc9139095d935da8` ·
Accounts `7fd2c613838b4186bf920cf339e3a54d` · Company detail JS `902018e55dc147b298ec637e3eed5159` ·
Settings `598bbe70321144809102cad2601e7ed9` · Do not contact `78fa80ae0d8f484ba7ff8a14677bca48` ·
Proof page `2bae176bf03c4ab09649c9ff817df7fc`.
No ID known (generated but timed out; look in the Stitch app): Account detail CS, Companies JS, Searches,
Needs you ×2, Target profile, Reports, first-day Today ×2, States board, Admin overview, Chat apps,
Review JS mobile, Plan & credits. The text of each prompt is in the agent briefs above/below; the spec
in this file and `docs/design/ui-inventory/` is enough to build them.
View a screen: `mcp__stitch__get_screen` → screenshot file name → `mcp__stitch__download_file` (saved JSON) →
`jq -r .image f | base64 -d > a.png; sips -Z 1400 a.png --out a-s.png`.

## Source documents

`docs/design/ui-inventory/` (README.md = the 12 problems that repeat, glossary; catalogue.md = 251
features; a–i = every screen's controls). `docs/design.md` (tokens). `CLAUDE.md` (architecture rules).
web3 is the reference for API calls and behaviour.

## Log

- 2026-12-05: Stitch project built (21 screens verified by API; ~40 per the owner's count).
- 2026-12-07: web4 scaffolded; foundation + Today done and checked in a browser (both modes, light/dark).
  Shared kit written. Router, stubs and entry points in place. Wave 1 (4 agents) started.
- 2026-12-07: shell banner (one notice at a time) and onboarding full-screen mode added; `useIsAdmin`/`isViewing` restored in `app/session.ts`.
- 2026-12-07: Review agent finished. Onboarding agent started (3 wave-1 agents still running).
- 2026-12-07: Records / Needs-you agent finished. Public + landing agent started.
- 2026-12-07: Finding agent finished. Admin agent started.
- 2026-12-07: owner said the screens must be followed. All 25 available screens saved as PNGs in `web4/design-refs/` (7 MB; decide whether to commit). Running agents (Settings, Onboarding, Public, Admin) were messaged to open them and match. Conformance pass for finished agents queued.
- 2026-12-07: Settings agent finished (opened screens 60, 61, 00 and matched). ConfirmDialog id fixed. Review conformance pass started.
- 2026-12-07: Public agent finished (opened 01-03, 00). SignIn.tsx updated to read intent/email. Records conformance pass started (Review's too).
- 2026-12-07: Records conformance pass finished. LinkedIn/Triage/Jobs agent started.
- 2026-12-07: Review conformance finished. Finding conformance started.
- 2026-12-07: Admin agent finished. Finding conformance finished. Today rebuilt against screens 30/31 (Needs you card, This week). Owner: do not take design cues from web3.
- 2026-12-07: Onboarding and LinkedIn agents stopped on the weekly usage limit; their work was scanned (nothing suspicious) and completed by the main thread (onboarding wiring, job mailbox step, Triage, Jobs). Mobile tab bar added. Build passes. Browser pass deferred: machine at load ~10 with a video call running.
- 2026-12-07: scripted browser pass over 38 routes passed; mobile approve label fixed. Servers left running for the owner to look (API :8765, web4 :5176).
- 2026-12-07: **Visual comparison done** for all 23 Stitch screens with a page (`design-refs/` vs built, side by side; script in the session scratchpad). Fixed: top bar now has search (to records list `?q=`) and an account menu (initials, Your account, Sign out) like the screens; sidebar user footer; Today cards have "Not a fit" (opens Review's reason dialog via `?notafit=1`); accounts sort control no longer full width; approve/finish buttons never split the email address; preview subtitle wrap. Re-ran all 38 routes: no errors.
  Differences kept on purpose (API or data, not design): sign-in has password only (no link/OAuth); Stitch shows data our fake world lacks (sizes, stages, signals read "Not known"); job-seeker workspace has no drafts in the fake world, so Job Search Today/Review/preview compare only as empty states; job mailbox step is a page, not a modal over the draft; only IMAP is offered because OAuth is not configured on the test server; landing CTAs say "Sign in with your invitation" (invite-only); Do-not-contact has no Remove (entries are permanent); salary floor and timezone fields absent (no API field).
- 2026-12-07: **Feature-parity audit started** (owner: be very vigilant that nothing was dropped). Mechanical check: web3 calls 232 API routes, web4 186; ~45 routes web3 uses are never called by web4 (list: scratchpad route-gaps.txt; regenerate with the script below). Four read-only agents are checking all 251 catalogue features (areas 1-5, 6-10, 11-16, 17-20). Browser flow test passed: sign in, Today, top search, record detail, Not a fit dialog, approve (queue shrinks), skip + undo, Needs you, settings tabs, brief, searches, add a company, account menu, job onboarding step, mobile tab bar. Fixed: singular "1 matching account", score column header overlap.
  Route-diff script: compare `client.(GET|POST|PUT|PATCH|DELETE)("...")` strings in web3/src vs web4/src (excluding schema.ts).
- 2026-12-07: **Parity audit finished** (all 251 catalogue features): `web4/audit/areas-01-05.md`, `06-10`, `11-16`, `17-20`. Many dropped features (engine stop broken, no create/join/switch workspace, no bell, research not shown, contact corrections, proof page editor, plans/outcomes, delete/suppress, palette, tour, banners, Reports/Triage/LinkedIn unreachable, members lose allowed actions...). Consolidated list: `web4/audit/SCREENS-NEEDED.md` (A: 23 new screens; B: controls that fit existing screens).
- 2026-12-07: Owner: "Only use Stitch to generate UI screens; let Opus guide them in a subagent separately; the subagent reports all details to me." An Opus subagent is generating the part-A screens in a NEW Stitch project "Outbound — Dual-Mode Redesign (part 2: restored features)" (the first project's API lists only 20 screens, so verification there failed). Outputs go to `web4/design-refs/part2/` with a README of IDs. Next: after the owner reviews them, build part A to the screens and part B into existing pages.
- 2026-12-07: **Part B started** (owner: only where the screen is not being redesigned in part A). Main thread: engine state now from `lib/engine.ts::useEngine` (GET /api/engine stop + usage.engine) in the chip and Banner, with a Start button only for a workspace's own stop; sign-in "Forgot password?" link. Three Sonnet agents: Review (JS approve without mailbox, see-page-first gate, history + word diff, reviewed-today, open role link); settings/brief/access (segments/keywords fields + onboarding Industries mapping, member and viewer access, per-mailbox signer, help-page starters); search detail/add (leads this run touched + params, Check only, outcome filter in records/query.ts).
  Deferred to part A (screens being redesigned): menu entries, engine control and banners, Plan & credits member view, Jobs paging, manual-only run / Start now, shortcuts dialog, Expand all.
- 2026-12-07: Part B search/add agent done: Search.tsx "What it was asked" + "{records} this search touched" (`/runs/{id}/leads`); Targets "Check only, don't save" (validate_only); records/query.ts `?outcome=`. Follow-up for part A Records filters: show outcome as a filter chip and clear it on Reset filters.
- 2026-12-07: Part B Review agent done: JS approve without a mailbox ("saves when you connect a mailbox"), "See the page first" gate (blocks approve until the page preview was opened), Put the address back / Take it out, "History of this draft", "Your changes" word diff (own LCS), "N reviewed today" (`/reports/daily`), open role link + place.
- 2026-12-07: **Part B done and browser-checked** (all items pass; 38 routes load, no errors). Also fixed: `ui/core.tsx` Button now disables when busy even with a `disabled` prop; Brief editor read-only (fieldset disabled + notice) for staff viewers.
- 2026-12-07: **Incremental hand-over from the Stitch designer (owner: "very carefully, no design conflicts")**: designer sends `SCREEN FINAL: title | entry | ID | PNG | depends on | notes` only for screens it will not change; `SCREEN REVISED` before any change; shell (entries 2, 3) first; shared pieces never changed silently. Build rules: build only FINAL screens; shell first (main thread owns Shell/Banner/shared ui); one builder per screen on disjoint files; compare each with its PNG before calling it done.
- 2026-12-07: First FINAL screens from the designer (Stitch project part 2 = 13658747076910735734, design system assets/13506404391902959021; PNGs in design-refs/part2/): 74 switcher + account menu, 75 notifications, 76 command palette, 77 banners + engine chip (use ID 8eeb9094…, ignore 579139f3…), 70 choose / 71 create / 72 join (no withdraw: no API route). Designer note: Stitch HTML colours are Material, map to tokens (amber #A16207 on #FDF3DC, green #047857). Building now: Shell agent (app/Shell, Banner, new Bell/Palette/Switcher/AccountMenu/NotFound, lib/engine, router notFound) and Get started agent (app/Home, app/Public routes, pages/getstarted/*).
- 2026-12-07: Owner: every generated Stitch screen is kept as a design asset tagged web4, separate from web3. Layout: PNGs in `design-refs/` (part 1) and `design-refs/part2/`; Stitch HTML export in `design-refs/html/` (reference only, never pasted: Material colours); `design-refs/manifest.json` (part 1, written by an archiver agent) and `design-refs/manifest-part2.json` (written by the designer), each entry {tag:"web4", part, stitch_project, screen_id, title, png, html, feeds, superseded?}. Merge the two manifests at the end. Searches engine-control builder started (screen 78).
- 2026-12-07: Built and browser-checked against part-2 screens: shell (74-77: switcher, account menu, bell, ⌘K palette with Option+A/S/T actions, up to two banners, five engine-chip states, NotFound), Get started (70-73 at /workspaces, /workspaces/new, /workspaces/join; "/" opens last workspace, else only workspace, else Choose), Searches engine card (78; "Start search" secondary while stopped; engine banners hidden on /runs). No page errors. Part-1 assets archived: design-refs/html/ (25) + manifest.json (39 entries, 14 with lost IDs). Part-2 HTML pending (designer records stitch_html_file in manifest-part2.json; backfill by copying from tool results, as the part-1 archiver did; curl with the Stitch key was blocked by the permission check and needs the owner's approval if wanted).
- 2026-12-07: Screen 79 FINAL (Account detail full page, CS, ID 99cb40bb…): builder started on Record.tsx + records/* (research, criteria + override, LinkedIn list, details with calls/values kept/next retry, danger zone, people More menu, plan, shared directory). Edit drawer = next screen; Edit button left out until then. Job-only extras = later screen (entry 6).
- 2026-12-07: Screen 80 FINAL (Edit account drawer, ID 82715bed…): sent to the record builder. Facts settled: changing a lead's campaign only changes the field (drafts already written stay); priority 1-9, 1 handled first; UI High/Normal/Low = 1/5/9 (bands 1-3/4-6/7-9).
- 2026-12-07: Screen 81 FINAL (Company detail Job Search extras + canonical JS shell, ID 2199825f…): sent to the record builder. Fact settled: a withdrawn proof page can never go back up (address dead for good; editing keeps it down) — no "Put it back up" anywhere. JS shell: teal strip, badge surface fill + teal border/dot, 8 nav items incl. Jobs, teal only as the 3px selected bar.
- 2026-12-07: Screen 82 FINAL (proof page editor, ID df18dd25…): new route `/leads/$companyId/page` (router.tsx; full screen like onboarding in Shell.tsx), builder started on pages/ProofEditor.tsx + pages/proof/*. Drag/hide/add only where the API supports them; claims block under the part that contains the claim; no put-back-up; preview from real content only. Record builder told to point "Edit page" there.
- 2026-12-07 (afternoon): **Usage limit hit** (5-hour, resets 19:00 IST) — the Opus designer and the proof-editor builder both stopped; their saved work was kept. Main thread finished the proof editor itself: `pages/ProofEditor.tsx` wired to the agent's `pages/proof/{model,Parts,Preview}.ts*`; checked with a mocked page (claim block under the right part, "Remove the claim" cuts only that sentence, Save sends only changed parts + row_version). Not yet seen with a real proof page (the test seeker workspace has none).
  **Designer resume**: send agent a88931261c91a184b a message after 19:00 IST ("continue from entry 8, LinkedIn messages; see SCREENS-NEEDED.md and your manifest-part2.json"). Done so far: 70-82 (13 screens). Remaining: entries 8-23 (~16).
  Record page (79-81) builder finished: rebuilt Record.tsx + records/*; gaps vs screens: no size/stage chips (no data), What came of it has no Offer/date (API values: replied, interview, no, not_here), plan saved with next step "wait", directory date is a month only.
- 2026-12-07 16:30: Designer resumed (entry 8, LinkedIn). Owner: **build every screen in parallel as soon as it is delivered** (screens 70-82 all built). Record page browser-checked (drawer save, people menu, plan, details, delete confirm: pass). Fixed: plan card now asks for a next step instead of silently saving "wait"; "a account/outreach draft" grammar via `a()`/`A()` in mode/dictionary.ts; Priority label in drawer; danger buttons red outline; **false claim removed** ("take it off the list later" — suppressions are permanent, no DELETE route).
- 2026-12-07: Owner asked for backend changes by a Sonnet medium-effort subagent. Running in a separate git worktree, branch `phase-6/web4-backend` (uncommitted): rule-out from "Not a fit" (with undo), archive/unarchive leads (`archived_at`, migration), one filter-counts GET. NOT in scope (owner decision needed): email-link/OAuth sign-in; company size/stage/salary fields. After it lands: regenerate web4 `api/schema.ts` and wire Review/Record "Not a fit", Records archive + undo and filter counts.
- 2026-12-07: Owner: **skip Google/Microsoft sign-in** (do not build it; web4 sign-in stays password only, no such buttons). Email-link sign-in: not in the backend task; ask the owner before building. (Mailbox connection via Microsoft/Google is a different, existing feature and stays.)
- 2026-12-07 16:31: Screen 83 FINAL (LinkedIn messages CS, ID a9da9b553fa9465dbc63ed846e90bc66; a duplicate of it may exist in Stitch, ignore). Sonnet builder started on pages/LinkedIn.tsx + linkedin/*. Email-link sign-in proposed to owner (staff excluded), awaiting yes.
- 2026-12-07: Screen 84 (What to do next, ID ddfb76bf6f49421cbce581f6eafc6a09) built in pages/Triage.tsx by the main thread; checked wide + phone dark with invented rows (skip/undo, no overflow). Skip is per browser tab only ("for now"). Browser scripts: a fresh browser with 2 workspaces lands on the chooser at `/`, so goto `/w/<slug>/...` directly.
- 2026-12-07: Email-link sign-in approved in effect, **no web3 feature**; backend agent a0b447df07d50f837 asked to build it (staff excluded, rate limit also on forgot; link path `/sign-in-link?token=`). Still to do in web4: button on SignIn + landing page that POSTs on click.
- 2026-12-07: Screen 83 built by Sonnet builder (report: server limit is 200 chars not 300; LinkedIn drafts exist before email lookup, so the screen's 'couldn't confirm' subtitle was removed; checked with mocked data only; Rewrite, email warning, read-only, Show more unverified). Triage pills shortened on owner request: **prefer short scannable labels across web4**. Fixed w-auto ignored on Brief, Plan, onboarding Parts.
- 2026-12-07 16:36: Screen 85 FINAL (Reports CS, ID 8dde22a7…); Sonnet builder started on Reports.tsx + pages/reports/*. Stitch duplicate LinkedIn 1cccc895… is superseded (spec is a9da9b55…); not deleted.
- 2026-12-07 16:40: **Backend done and applied to this branch** (uncommitted; source worktree .claude/worktrees/agent-a0b447df07d50f837, remove after commit): rule-out, archive, filter counts, email-link sign-in, migrations 0053/0054, ADRs 0049/0050, tests (agent: 5576 passed on SQLite, 135 on Postgres; browser tests not run). web4 gen:api run; e2e server restarted. Sonnet builder wiring all four into web4. For the PR: web3 has no /sign-in-link page (owner: no web3 feature); /password/forgot timing still differs for known addresses; rollback before 0053 re-lists archived leads.
- 2026-12-07: Screen 85 built (Reports.tsx + pages/reports/*; periods now 7/30/90/365). Confirmed: /api/reports/cost and /daily show 0 credits for work since ADR 0045 (listed there as a consequence, line 16); web4 uses /api/usage for "Credits used". Backend gaps (not done, ask owner): credits by period incl. lead charges, drafted per day, flag types, rule-out reason counts, max-fit/disqualified list filter. To fix: lib/status.ts lines 78/80 say "lead"/"Fits..." instead of workspace words.
- 2026-12-07: All four new routes wired in web4 (rule-out, archive, counts, email link). Real link sign-in verified end to end (no sign-in before click, lands on saved next, reuse refused; test mail at GET /e2e/outbox on :8765). Earlier "API gaps" for these four are closed. Unverified: job mode and read-only viewer for archive/rule-out, dark mode, rule_out_full/no_brief/version_conflict messages. Per-record archive control placement is ours (not on screens 50/51); server does not say which ids were skipped, so Undo could restore one someone else archived.
- 2026-12-07: First designer handed back (screens 70-85 = entries 1-10, all built). Fresh Opus designer started on entries 11-23 (PNGs from 86). JS badge stays outline (as built) unless owner says otherwise. Superseded in Stitch: 1cccc895… (LinkedIn), 579139f3… (banners). Part-2 HTML still to backfill.
- 2026-12-07 17:03: Screen 88 FINAL (Needs you holds, afec29b4…); Sonnet builder on NeedsYou.tsx + pages/needsyou/*. Entry 11 (Today CS+JS) still pending in Stitch.
- 2026-12-07: Screen 88 built (NeedsYou.tsx + pages/needsyou/*; mocked data only; Credits/Websites tabs, suggested country, engine-stopped wording, non-admin member unverified). Error toasts now stay until dismissed. Open: sidebar "Needs you" badge excludes address checks shown on the page (recommend keep: they need nothing from the person); server refusal texts say "lead"/"Settings, Country policies".
- 2026-12-07 17:12: Screen 91 FINAL (Setup check, d7419c4e…); Sonnet builder on Settings.tsx + pages/settings/SetupCheck.tsx. Entries 11, 13, 14 pending in Stitch.
- 2026-12-07 17:14: Screen 92 FINAL (campaign gate CS, f5937d7a…); Sonnet builder on app/Shell.tsx + app/CampaignGate*. Send it the JS gate screen when it arrives.
- 2026-12-07: Screen 91 built (settings/SetupCheck.tsx, ?tab=setup); banner hidden there. JS 'sources' row goes to /onboarding?step=1 until entry 14 (JS profile sources) is built. Server texts say 'lead(s)' (services/setup.py).
- 2026-12-07: Screen 89 FINAL (Accounts filters, e2d03888…; Flash Lite, content only); Sonnet builder on Records.tsx + records/*. Stitch part-2 list_screens frozen at 19 though project holds ~56: timed-out generations may be unrecoverable duplicates in the Stitch app.
- 2026-12-07 17:20: Screen 86 FINAL (Today CS, 5924eb72…); Sonnet builder on Today.tsx + pages/today/*. Untracked Stitch duplicates of Today exist (not reachable by API).
- 2026-12-07 17:25: **All agents stopped on the 5-hour usage limit (resets 21:20 IST)**; resume each with SendMessage (work saved): designer a6868290aa9f3c545, gate builder aef713981c0dd8f5a (CS + JS gate), Accounts builder a6d189e2085373769, Today builder a1e51d325e0affff4 (it found notifications carry no text/link and there is no "last visit"). Their file edits are partial and unreviewed.
- **Owner rule: Stitch uses the best available model only; ask before any downgrade.** Screen 89 was made with Flash Lite without asking: regenerate it with the best model, then point the Accounts builder at the new PNG. The designer was about to make Today JS with Flash Lite: check it did not, and do not use any Flash Lite screen.
- 2026-12-07 19:10: Main thread: pages, admin and public are now lazy chunks (router.tsx lazyRouteComponent, main.tsx React.lazy) and libraries split in vite.config.ts (react 218 kB, tanstack 114, vendor 35, app 188; no size warning). Smoke-tested 12 routes + public, no errors. Discovery verdict labels made mode-neutral and short (lib/status.ts). Records.tsx has the paused Accounts builder's type error; leave it to that builder.
- 2026-12-07 19:20: Dark + 390px sweep of 18 routes x 2 workspaces (lazy/darkphone.mjs): no overflow, no page errors, no light surfaces except switch knobs (intended). Mocked-only states not covered.
- 2026-12-07 19:25: The alex-job-search test workspace was lost when the e2e server restarted at 16:40 (it is made by hand: POST /api/me/workspaces {"name":"Alex Job Search","kind":"job_seeker"}); recreated, and the JS half of the dark/phone sweep redone: pass. Owner approved the report credits fix: Sonnet-medium backend agent working in this checkout (outbound/, tests/, docs/). Owner shown both mode badges.
- 2026-12-07 19:45: Report credits fixed in backend (R-78; CostOut.lead_charges, journey lead_charges_milli, daily and summaries include lead charges; tests pass SQLite + Postgres for touched files). web4 Reports "Credits used" now follows the period (cost.total) with per-account and plan-month lines; staff fold names lead charges. Today builder (paused) still told to use /api/usage: tell it on resume that /api/reports/daily credits are now correct. scripts/theme.py lint fixed.
- 2026-12-07 19:50: All agents resumed (limit allowed it). Designer: best model only; regenerate 89 (and Today JS if Flash Lite), then 14, 17-23. Left to design: 89 (redo), 11-JS, 14, 17, 18, 19, 20 (x2 modes), 21, 22, 23 ≈ 11 screens. Built from part 2: 70-86 (86 in progress), 88, 91; 92/93 in progress.
- 2026-12-07 19:55: Designer withdrew Flash Lite screens 86 (Today CS) and 89 (Accounts) and an unannounced profile screen; regenerating with GEMINI_3_8_FLASH (verified: the only other Stitch option is 3.5 Flash-Lite). 88, 91, 92, 93 were made with the best model and stand. Today and Accounts builders told to build content/behaviour now and do a conformance pass on the new PNGs.
- 2026-12-07 20:05: Gates 92/93 built (app/gate/*, Shell uses useGate; open pages /settings, /campaigns, /onboarding). Checked on real alex-job-search: gate + step strip, no errors; setup banner hidden while gated. Note for owner: members CAN save a campaign (CAMPAIGNS_WRITE), so the 'admin has to set this up' notice shows only where admin-only steps block.
- 2026-12-07 20:15: Accounts content built (records/query.ts, ViewMenu, FilterBar, Table); archive + undo rechecked on real server: pass. Awaiting regenerated 89 for conformance. OPEN for owner: new list dropped screen 50's four fixed fact columns (the spec's '4 fixed slots'); 'Approved & sent' renamed 'Approved & later' (done bucket includes unsent); no city stored; Outcome is Job Search only.
- 2026-12-07 20:20: Screen 86 re-made with best model (388b4958…), sent to Today builder for conformance. Designer recovered best-model screens from the listing: Today JS 42920c89, Accounts ed0c3719, Profile JS 97095d5c, Policies ac847a57 (to be announced). Duplicates: Today JS 6c74adcd (best, dup), 924ba8c5 (Flash Lite, superseded).
- 2026-12-07 20:25: Screen 87 FINAL (Today JS, 42920c89…, best model) sent to Today builder too.
- 2026-12-07 20:35: Today content pass done (Today.tsx + today/*); builder resumed for conformance to 86 (CS) and 87 (JS). To do after it: make app/Bell.tsx and today/notices.ts share one notification-text file; restart e2e server (it predates the lead-charge fix, so 7-day credits read 0) then recreate alex-job-search. Plans are team-shared (ADR 0041): caption says "Your team's notes".
- 2026-12-07 20:40: Screen 89 FINAL re-made with best model (ed0c3719…); Accounts builder doing the conformance pass. Possible later duplicates of 89 in Stitch (timed-out resends).
- 2026-12-07 20:45: Screen 90 FINAL (JS profile sources, 97095d5c…, best model); Sonnet builder on settings/Profile(+profile/*) and the SetupCheck sources link.
- 2026-12-07 20:50: Screen 94 FINAL (Policies & country rules, ac847a57…). QUEUED: start its builder after the profile builder finishes (Settings overlap) and memory frees.
- 2026-12-07 21:00: Owner decided: Accounts table keeps the new column set (no four fact slots in the table). Remove SHOW_SLOTS switch in records/Table.tsx during cleanup. Archive rechecked after conformance: pass. Screen 94 builder started (Compliance.tsx + compliance/* + settings/nav.tsx entry).
- 2026-12-07 21:05: Owner: screen designer moves to Sonnet. Opus designer asked to stop cleanly and hand back (pending prompts to design-refs/part2/pending-prompts.md); then start a Sonnet designer (Stitch still GEMINI_3_8_FLASH).
- 2026-12-07 21:15: Opus designer handed back (86-94 final; 18/19/20 sent with model unset, not found; 21-23 not started; prompts in design-refs/part2/pending-prompts.md). Stitch get_screen does not record the model, so 'default model' for 86-94 cannot be verified (asked owner). Sonnet designer started: modelId GEMINI_3_8_FLASH explicit on every call; redo 18-20, then 21-23; PNGs from 95.
- 2026-12-07 21:30: Today (86/87) and JS profile (90, settings/profile/*) built. Notification wording now in one file lib/notices.ts (Bell and today/notices.ts use it); bell's circular "See all activity on Today" footer removed (Today shows 5, bell shows all). Open small items: Settings menu still says "Sender profile" (JS screen says "Your profile"; nav.tsx is with the policies builder); profile draft does not re-read sources and found links come from the résumé only (labels corrected).
- 2026-12-07 21:35: Owner: keep screens 86-94 (default model) as they are.
- 2026-12-07 21:45: Removed SHOW_SLOTS / asReviewItem (owner: new columns). Sonnet-medium agent started: WEB_APP=web4 serving + web4 CI job (no web3/web4 src edits).
- 2026-12-07 21:50: Screen 95 FINAL (onboarding welcome + all set, d0770ba4…, GEMINI_3_8_FLASH); Sonnet builder on Onboarding.tsx + onboarding/*. 18, 19 resent with best model, polling.
- 2026-12-07 22:00: Screen 94 built (compliance/*, Policies & privacy entry when rules on). Settings menu: JS shows 'Your profile', account item renamed 'Name & look'; Settings subtitle hidden for JS profile; global setup banner hidden on all Settings pages (Settings' own notice is more specific). Owner: no more Stitch resends; default model = best; designer uses first copy of 18/19. Left to design: 18, 19, 21, 22, 23.
- 2026-12-07 22:10: Serving + CI done: WEB_APP=web4 (default stays web3; Docker image still builds only web3, don't set WEB_APP=web4 in Doppler until it builds web4), new CI job web4 (gen:api stale check, tsc, check-tokens, build), affected_tests knows web4, tests/api/test_web_app.py. Docs: configuration-reference, deployment, ci-cd, lld/web-frontend. Screen 96 (tour, 30ce1d34…) builder running (web4/src/tour/*). Screen 97 (Not found) built by main thread (app/NotFound.tsx). PROGRESS-6/PLAN lines still to add before PR.
- 2026-12-07 22:20: Onboarding Welcome / All set (95) built (onboarding/Bookends.tsx; JS "Start a full search" now ends at All set instead of /runs). Designer handed back: 18 Jobs, 19 Plan & credits, 23 Admin Plans read-only are generating in Stitch (no resends; poll by title; first copy wins). Main thread: admin Plans (read-only via can_edit) and AI models opened to platform admins again (web4 had wrongly made them superadmin-only; web3 and server allow ADMIN_READ/ADMIN_KEYS).
- 2026-12-07 23:00: Resumed in the same session (owner did not close). Servers restarted (API :8765, web4 :5176), seeded (4 accounts + run; credits now show 40 for 7 days), alex-job-search recreated. Owner: **test runs go to Haiku** with an exact script; full pass script at scratchpad/fullpass/pass.mjs (routes x modes x light/dark x 1440/390 + flows), Haiku running it. Stitch 18/19/23 not listed yet (95-97 not listed either: lag).
- 2026-12-07 23:10: PROGRESS-6 web4 section added (and the two backend entries corrected). Sonnet collector started: polls Stitch for 18/19/23 (no new generations), saves PNGs from 98, announces SCREEN FINAL.
- 2026-12-07 23:30: All Stitch screens delivered (98 Jobs, 99 Plan & credits, 100 Admin Plans; duplicates marked superseded; nothing pending in Stitch). 100 built by main thread (admin/Plans.tsx: Read-only pill, notice, full rows, plain feature names, credit sentence; editable view unchanged for superadmins). Builders running: Jobs (98), Plan & credits (99). Haiku full browser pass running.
- 2026-12-07 23:40: design-refs/manifest-all.json = both parts (82 entries, 70 current, 12 superseded). 14 part-1 screens have no PNG/ID locally (never listed by the old Stitch API: 'not archived: ID unknown'); they exist only in the Stitch app.
- 2026-12-07 23:45: Sonnet docs agent: ADR 0051 (web4), PLAN decision 83, web4/README.md refresh, lld/web-frontend.md web4 section (no USER_MANUAL until web4 ships).
- 2026-12-07 23:55: Part-1 Stitch listing now returns all ~40 screens. 14 were never saved, so pages Searches, Target profile, first-day Today, states board, admin overview, chat apps, JS companies list, JS needs you, JS review mobile were built WITHOUT their screens. Sonnet agent saving them as design-refs/62-6f; next: conformance passes on those pages (part-2 screens win where both exist).
- 2026-12-08 00:05: Plan & credits (99) built (settings/Plan.tsx); main thread opened Billing > Plan & credits to members (nav.tsx admin:false; server allows usage + request-credits with read permission) and dropped its Settings subtitle. Found: plans say 2-5 active campaigns but DB allows one (uq_campaigns_one_active); seat/mailbox limits are not enforced anywhere (tell owner).
- 2026-12-08 00:15: 15 part-1 PNGs saved (62-6f; 62 = 2d22d992, 62b superseded; Settings grouped = 60). Conformance builders: conf1 Searches(64, with 78)/Brief(67)/ChatApps(6d); conf2 Today first-day (69,6a)/NeedsYou JS(66)/Review JS mobile(6e); conf3 Records JS (63)/Record evidence (62 under 79)/Admin overview (6c). Main thread: states board 6b vs ui kit. Jobs (98) built.
- 2026-12-08 00:20: States board 6b checked by main thread: skeletons, engine stopped notice, low credits, staff viewing banner, failed draft (Needs you retry) exist; read-only tooltip on disabled Review controls + offline/back-online note sent to conf2 builder.
- 2026-12-08 00:35: Haiku browser pass #1: 208 page views, 0 overflow/crash/API errors; Plan error was mid-edit (fine now); /admin non-staff + workspace-not-found pages now have h1 (Empty level prop); engine chip min 24px; row checkboxes to 24px sent to conf3; 3 flow failures caused by the auto-opening tour covering the page — pass.mjs now marks the tour seen; rerun flows with Haiku after conformance builders finish.
- 2026-12-08 00:50: conf2 done: Today first-day state (today/FirstDay.tsx; no time estimate or email-me promise), Needs you JS wording/pills + 'Find someone by role', Review JS phone single card, read-only tooltips on disabled Review controls, offline/'Back online' (no 'synced': autosave is device-only). Test instructions saved: section 'BROWSER TEST PASS' above + scripts/browser-pass.mjs, scripts/seed-e2e.sh.
- 2026-12-08 01:00: conf3 done: JS companies list (role focus line, Add a company + Run search, 24px checkbox label), account page numbered pipeline + per-criterion evidence/source/age + must-haves/signals split (only when it adds up), admin overview to 6c (truthful tiles). Main thread: 'relative' on every table scroll box (sr-only headers escaped them -> sideways scroll at 390px); finding/common TableWrap sent to conf1.
- 2026-12-07 21:30 IST (note: earlier "2026-12-08" log times were wrong; the clock says 12-07 evening): conf1 agent stopped on the usage limit; main thread reviewed its edits (clean), checked Searches/Brief/Chat apps (no errors/overflow). Owner: **then deploy to prod.** Dockerfile now builds web3 AND web4 (.dockerignore updated); `WEB_APP=web4` in Doppler + recreate api = switch, remove = back. Docs updated; affected_tests + test updated (115 passed); clean web4 build from a copy passes; Docker daemon not running locally, so the image itself is NOT yet built/rehearsed (deploy/local-test.sh).
- 2026-12-07 21:35 IST: Owner: **switch now (keep web3), commit incl. design-refs, deploy with usual flow.** compose.yml sets WEB_APP: web4 (Doppler WEB_APP=web3 + recreate api = back); docs, CLAUDE.md, USER_MANUAL updated. Waiting for Haiku's full test pass, then commit -> PR -> wait CI -> merge -> deploy (run_checks=false), cancel merge CI. R-01: roll forward after a release with a migration.
- 2026-12-07 21:45 IST: Haiku full pass: browser 208 pages 0 problems, flows 6/6; pytest 5614 passed, 1 failed (test_theme expected outputs lacked WEB4_CSS: fixed, 175 related pass); ruff/mypy/lint-imports/theme/web3+web4 builds pass. Committing, then PR -> CI -> merge -> deploy.
- 2026-12-07 22:00 IST: PR #168 open; its only CI failure was web3's seeker-outcomes browser test (race). Owner: **web3 must not be used in any form; only check web4.** Not merged. Sonnet-medium agent retiring web3 (CI, Docker, default, theme, e2e server, affected_tests, docs; adds a web4 browser-check CI job). Then commit, push, CI, merge, deploy. web3 code stays in the repo like web2.
- 2026-12-07 22:10 IST: Owner: web3-only things not relevant to web4 may be dropped, after a proper check (web3/ and web2/ folders stay). Both agents told. Gap audit agent (writes web4/TEST-GAPS.md only) running.
- 2026-12-07 22:15 IST: Owner: **safety-critical web4 browser tests before deploy** (nothing drafted without approval, do-not-contact, permissions/read-only, destructive actions), by a Sonnet writer AFTER the retirement and audit agents finish (web4/e2e/*, web4/playwright.config.ts). Then: review, commit, push, CI green, merge, deploy.
- 2026-12-07 22:20 IST: Owner: work in parallel; deploy as soon as possible for testing. Plan: deploy when retirement STAGE 1 + safety fixes 1-5 are in and CI green (tests may follow in a 2nd PR). Audit done (web4/TEST-GAPS.md; 8 suspected bugs). Running: web3 retirement (2 stages), web4/src bug fixer, safety test writer (web4/e2e).
- 2026-12-07 22:30 IST: web3 retirement STAGE 1 + safety bug fixes (8/8) + safety specs (approval, guards, proof-page-seen, destructive; 24 pass) committed to PR #168. roles.spec.ts (6 failing) held back, follows later. CSP no longer allows icons.duckduckgo.com (web3 logos only).
- 2026-12-07 22:35 IST: retirement agent final report: WEB_APP setting removed (stale value ignored with a log line); coverage lost = web3's 50 specs (sign-up/reset, admin actions, job-seeker flows, seller flows, phone/contrast, tour check, hooks lint). **Possible missing web4 features** (routes web3 called, web4 may not; rough match, check): vendor key reveal, bulk find-people, policy-skip DELETE, waterfall, contact suppress, run screening, setup/regions-for, setup/suggestions. Dependabot watches /web not /web4 (R-16). Local-only pytest failure test_migrate_first_tenant (.env SENT_FOLDER leak).
- 2026-12-07 22:45 IST: Owner: **after the deploy**, follow-up PR restoring company logos (web3 ui/lead.tsx::LeadIcon, DuckDuckGo icons + CSP img-src entry; letter fallback) wherever web3 showed them; Sonnet line-by-line inventory check running (writes web4/INVENTORY-CHECK.md). Logos were a miss: screens never drew them and the parity audit did not catch it. Follow-up also: roles.spec.ts.
- 2026-12-07 22:50 IST: roles.spec found 2 real UI bugs, fixed in the WORKING TREE only (not in PR #168): member was offered Delete (records/Danger.tsx), read-only viewer had a live paid-vendors switch (finding/StartSearch.tsx). Ship in the follow-up with roles.spec.ts and logos.
- 2026-12-07 22:55 IST: safety writer finished: 75/75 specs pass with the 2 role fixes. Follow-up PR to include web4/e2e/roles.spec.ts (untracked), records/Danger.tsx, finding/StartSearch.tsx (+ logos). ('?tab=account' it noticed is fine: nav LEGACY maps account->security.) Still untested: Add-and-release-hold, remove-claim layout, rewrite, DNC CSV, job delete/archive/roles, TEST-GAPS 7-15.
- 2026-12-07 22:20 IST: **DEPLOYED.** PR #168 merged (ea92262e), all CI green, deploy run 47870452764; VM release ea92262effab, DB revision 0054, api healthy, worker started, no errors; public site serves web4. Local branch now phase-6/web4-follow-up (from main) holding: e2e/roles.spec.ts, records/Danger.tsx, finding/StartSearch.tsx, INVENTORY-CHECK.md.
  **web4/INVENTORY-CHECK.md: 121 dropped items (10 high, 41 medium).** High: logos; recipient email not shown on To approve or People; per-person suppress; skipped country rule invisible; proof preview partial (pages/proof/Preview.tsx::PagePreview exists); onboarding truth confirmation gone; research talking points not shown; JS job-titles-to-write-to input/label wrong; staff cannot stop a customer's engine. Reports/Triage/LinkedIn not in the menu (ask owner). Old worktree .claude/worktrees/agent-a0b447df07d50f837 still to remove.
- 2026-12-07 22:30 IST: Owner: follow-up with all 10 high items (branch phase-6/web4-follow-up). ui/LeadIcon.tsx written by main. Sonnet agents: A review/proof (H2,H6,H8,H1), B record/people (H3,H4,H5,H8,H1), C logos on lists + CSP (H1), D staff stop/onboarding truth/job titles (H10,H7,H9). Shared servers on :8765/:5176 started and seeded (API PID on 8765, vite on 5176). Raise PR/deploy only when the owner says.
- 2026-12-07 22:45 IST: all 4 follow-up agents stopped on the 5-hour limit (resets 02:20 IST); work saved, reviewed (nothing suspicious), tsc fixed (exported privacyProblem). State: A (review: H2,H6,H8,H1) NOT STARTED in files; B (record: H3,H4,H5,H8,H1) mostly done (new records/CountryRule.tsx); C (logos + CSP + test) largely done; D (H10 done; H7/H9 partial). Resume each with SendMessage after 02:20: A aedfd97e43dfa6cd1, B a91ca1759a9dbf3d7, C a81a02e4300fc69b3, D a678a7bb12c5d9bc6. Servers left running (api 6623/6616, vite 6646/6618).
- 2026-12-07 22:55 IST: H2 done by main thread (seller desktop + phone header in review/Panel.tsx show 'To name, title · address'); checked on fake server at 1440/390 (address shown, no overflow). Agent A, when resumed: H2 done, do H6, H8, H1 in review only.
- 2026-12-07 23:10 IST: agent B done: H3 (all addresses with status), H4 (per-person Do not contact in More menu), H5 (Country rule card, restore for admins), H8 (Worth mentioning), H1 (logo), plus M4-M11 (M5 confirm-for-elsewhere route acceptance unverified). Writes mocked only; dark/job wording not checked.
- 2026-12-07 23:15 IST: agent E (medium items in free files): M1, M3, M12, M14, M15, M21-M29, M37, M39, M41. Still open after A/C/D: M2 (bulk find-people), M13 (Jobs badge, C's file), M16-M20 (review/LinkedIn), M26, M30-M36 (onboarding/profile), then tests for the follow-up safety items.
- 2026-12-07 23:20 IST: all 41 medium items now assigned: A +M16,M17,M18; C +M13,M19,M20,M26,M2 (Records.tsx); D +M33,M34,M36 (plus its M30-32,M35,M38,M40); E M1,M3,M12,M14,M15,M21-M29,M37,M39,M41; B did M4-M11. Low items (70) not assigned yet.
- 2026-12-07 23:40 IST: agent D done: H10, H7 (TrueCheck on seller steps 1+3, job step 3, JS settings and assistant), H9 (target_titles = who we write to; job step 2 field; Brief labels), M30, M31, M33-M36, M38, M40. M32 sent to A (Preview.tsx). Mocked writes only.
- 2026-12-07 23:50 IST: agent A done (H6 full preview via proof/Preview::PagePreview, H8 research fold, H1, M16, M17 checks + facts, M18 address/copy). Owner: low items in THIS PR too. Low batch 1 (sonnet low): L1,L4,L5,L12,L13,L23-26,L29,L32,L43,L44 + phone approve bar shows recipient. Low batch 2 (sonnet low): L45-L64, L68, L69, M32 check. Waiting on C and E; then low batch 3: L2,L3,L6-L11,L14-L22,L27,L28,L30,L31,L33-L42,L65-L67,L70.
- 2026-12-07 23:55 IST: M32 done by A (Preview.tsx; also fixed step 4 sideways scroll at 390px). Batch-2 agent told to skip it.
- 2026-12-08 00:00 IST: agent C done (logos everywhere incl. palette/search/triage via hot list; CSP + test_security test; docs; M13, M19, M20, M26 incl. today/ChatApps.tsx, M2 bulk find people via records/FindPeople.tsx). Low batch 3 (sonnet low): L6-L11, L14-L22, L37-L40, L42. E gets L2,L3,L27,L28,L30,L31,L33-L36,L41,L65-L67,L70 after its mediums. That covers all 70.
- 2026-12-08 00:10 IST: low batch 2 did only 5/21 (L59, L63, L64, L68, L69); resumed to finish L45-L58, L60-L62. Lesson: low-effort agents may stop early; brief them to finish every row or give a reason.
- 2026-12-08 00:20 IST: owner approved main-thread edits of records/Details.tsx (L29 edited %/sent) and records/Plan.tsx (L32 saved ago): done. Low batch 1 done 11/13 + these 2 + phone approve bar.
- 2026-12-08 00:30 IST: low batch 2 finished all 21 (L45-L64 except M32, L68, L69); tsc clean across web4 now. Remaining: low batch 3 (running) and agent E (mediums + its low rows). Then main-thread check, safety tests for follow-up, Haiku browser run, ask owner before PR/deploy.
- 2026-12-08 00:40 IST: low batch 3 done (all but L38); L38 (duration on past searches) done by main thread in finding/PastSearches.tsx. L39 is a separate card. Waiting only on agent E.
- 2026-12-08 00:55 IST: agent E done (M1,M3,M12,M14,M15,M21-M29,M37,M39,M41 + L2,L3,L27,L28,L30,L31,L33-L36,L41,L65-L67,L70). All 10 high, 41 medium, 70 low items now in the working tree (unverified against the real server beyond each agent's mocked checks). Small items: old worktree agent-a0b447 + branch phase-6/web4-backend removed (all its additions confirmed committed); Dependabot npm dir /web -> /web4 (+R-16 line); browser-pass ignores icons.duckduckgo.com console 404s. Test writer (sonnet medium) running: follow-up safety specs + roles sweep extension + TEST-GAPS 7-12, one full e2e run. Owner to do: delete WEB_APP from Doppler. Owner questions open: menu (Reports/Triage/LinkedIn), plan limits, 9 'ask owner' items in INVENTORY-CHECK.md.
- 2026-12-08 01:05 IST: Owner answers on INVENTORY 'ask owner': 1 contact line in Accounts rows YES; 2 bring back Journey (as a section on the account page, server /journey) YES; 3 Today why-discovery-waits YES; 4 source quotes: fine as is; 5 waterfall: put the ordered attempts inside Journey's email stage (my proposal, owner unsure); 6 vendor credits staff-only OK; 7 top-bar Add button: explained, awaiting answer. Agents: journey (sonnet medium), contact line + Today reason (sonnet low).
- 2026-12-08 01:20 IST: Owner: bring back the top-bar Add button (done by main: app/Shell.tsx AddButton, 'Add accounts/companies', icon-only below lg, hidden for viewers, while gated, and for a job seeker until sources/profile/campaign are done) and agreed the waterfall goes inside the Journey (agent running). Contact line under Accounts rows + Today why-search-waits done (agent), browser-checked. Sign-in: label now exactly 'Password' (Forgot link moved out); 'Show password' button made getByLabel('Password') ambiguous: browser-pass uses exact; test agent told. roles.spec should see the new Add link: test agent to cover.
- 2026-12-08 01:30 IST HANDOVER NOTE (usage limit near): owner said YES to menu (LinkedIn, What to do next, Reports back in app/nav.ts) and **deploy immediately**. Plan: commit all of branch phase-6/web4-follow-up, push, open PR, deploy the BRANCH (ref=phase-6/web4-follow-up, run_checks=false) right away, merge PR when CI is green. Journey agent (ae9189d292527dd62) and test agent (a5e92188f1b8c63bb) were told to stop at a clean point; their later edits go in a second commit. Plan limits question still open with owner.
- 2026-12-07 23:51 IST Follow-up 2 & 3:
  - PR #169 (`62636e33`) and PR #170 (`094c1568`, `phase-6/web4-follow-up-2`) merged and deployed to VM `136.71.142.213` (release `094c15683fa1`, healthy).
  - On `phase-6/web4-follow-up-3`:
    - Triaged and fixed the 5 `test.fixme` cases in `e2e/approval-guards.spec.ts` (`Shell.tsx` `<main id="main" tabIndex={-1}>` caught focus on non-focusable clicks; wrapped `Review.tsx` in `data-review-context` and allowed `target.id === "main"` in `review/Panel.tsx::inReview`).
    - Fixed `Records.tsx` showing `Add`/`Run search` links to read-only viewers and verified in `e2e/roles.spec.ts`.
    - Audited `records/Journey.tsx` (explained `job_seeker` `/api/auth/me` mount cache; added unknown-stage fallback, primary `found_by` resolution, and whitespace-only `full_name` fallback) and added 7 tests in `e2e/journey.spec.ts`.
    - Added 16 tests in `e2e/gaps-follow-up.spec.ts` covering onboarding/gates, proof editor & 409/withdraw, out-of-credits & resume-at, platform-admin read-only plans & kill switch, review rewrites/claim removal, DNC CSV upload, job-seeker open roles/outcome, Accounts contact line, and Today auto-discovery waiting line.
    - Synced `docs/technical/lld/web-frontend.md`, `docs/USER_MANUAL.md`, `CLAUDE.md`, `agent.md`, and `memory.md`.
    - Verified: `ruff`, `mypy`, `lint-imports`, `scripts.theme --check`, `web4` `typecheck`, `check:tokens`, `vite build`, and full headed Playwright suite **135/135 passed** on `:8777`.
  - Still open with owner: deleting unused `WEB_APP` from Doppler and deciding on plan limits (`uq_campaigns_one_active` vs advertised 2–5 campaigns, seat/mailbox enforcement).

- 2026-12-11 (branch `phase-6/admin-analytics-ui`): staff Analytics page (`/admin/analytics`, `admin/analytics/*`) and Vendors and keys tabs (Vendors, Keys, Caps) built from Stitch screens 5dabd9b5 (Analytics, owner's pick) and the Keys screen; Keys' "Last refusals" list is a day-by-day status strip by the owner's rule (no refusal counts). recharts is lazy and in its own chunk; chart colours are the `chart-N` theme tokens. Gotcha: recharts ignores children inside a fragment. The spec uses `POST /e2e/calls` (e2e server only). Not rebased yet when this was written; see the commit log.
