# Part A: the shell, its overlays, and the public pages

Scope: everything around the workspace pages (sidebar, top bar, banners, workspace switcher, account menu, ⌘K palette, notification bell, campaign gate, guided tour, shared notices), plus every page outside a workspace (`web3/src/app/Public.tsx`, `web3/src/main.tsx`) and the server-rendered public proof page.

Sources read: `web3/src/app/Shell.tsx`, `app/nav.ts`, `app/Palette.tsx`, `app/Bell.tsx`, `app/CampaignGate.tsx`, `app/NotFound.tsx`, `app/session.ts`, `app/tour.tsx`, `app/Public.tsx`, `main.tsx`, `router.tsx`, `lib/words.ts`, `lib/usage.ts`, `tour/steps.ts`, `tour/Tour.tsx`, `ui/EngineNotice.tsx`, `ui/ChatAppsNudge.tsx`, `ui/Guide.tsx`, `ui/ConnectGuide.tsx`, `ui/overlay.tsx::Menu`, `pages/onboarding/seeker/SeekerGate.tsx`, `outbound/api/routers/public.py`, `outbound/api/proof_html.py`.

Conventions used below:
- **Seller / seeker**: the two workspace kinds (`workspaces.kind`). Wording comes from `lib/words.ts::wordsFor` / `sayFor`.
- **Admin / member**: the person's role in the workspace. **Viewing**: a superadmin looking into a workspace they are not a member of (`session.ts::isViewing`, role is null); everything is read-only.
- **Staff**: a person with `platform_role` (platform admin or superadmin).
- Button styles: **primary**, **secondary**, **soft**, **ghost**, **danger** as passed to `Button`/`buttonClass`.

---

## How the app is split (top-level routing)

`web3/src/main.tsx` picks one of three apps by the URL, each with a full page load between them:

| URL | App | Notes |
|---|---|---|
| `/w/{slug}/...` | `WorkspaceApp` → TanStack router (`router.tsx`) wrapped in `Shell` | Every workspace page. `/w/{slug}` without a trailing slash is rewritten to `/w/{slug}/`. |
| `/admin...` | `AdminApp` | Staff console; out of this part's scope. |
| anything else | `PublicApp` (`app/Public.tsx`) | Sign in, passwords, invitations, OAuth returns, chat-app consent, help page, workspace chooser. |

Workspace routes (all inside the shell): `/` (Today), `/review?message=`, `/attention`, `/leads?q&status&hold&page&view&bucket&sort&dir&source&country&fit&plan&roles&outcome`, `/leads/$companyId?tab=overview|people|journey|activity`, `/leads/$companyId/journey` (redirects to `?tab=journey`), `/linkedin?state&q&hot&email&fit&country&sort&dir`, `/jobs?closeness&q` (seeker only; a seller sees Not found), `/triage`, `/targets`, `/runs`, `/runs/$runId`, `/onboarding` (full screen, no chrome), `/campaigns`, `/mailboxes` (redirects to `/settings?tab=mailboxes`), `/reports`, `/compliance`, `/settings?tab=setup|profile|mailboxes|limits|plan|team|integrations|account`.

---

## Opening states (before the shell)

### Loading skeleton ("Opening")
- **Route:** any `/w/{slug}/...` while `GET /api/auth/me` is in flight.
- **Who:** everyone.
- **Layout:** a grey shimmer sidebar (6 bars, desktop only), an empty 64px top bar, and three shimmer blocks where the page goes. `role="status"`, `aria-label="Loading"`. No text, no controls.
- If `/api/auth/me` fails (not signed in), the browser goes to `/sign-in?next=<current path>`.

### "You cannot open this workspace"
- **Route:** `/w/{slug}/...` when the signed-in person has no membership in that slug (and is not a superadmin viewing it).
- **Purpose:** explain a dead link.
- **Layout:** centred empty state. Title **"You cannot open this workspace"**; body "You are not a member of it, or it no longer exists. Ask one of its admins for an invitation."
- **Controls (1):** **"Go to your workspaces"** (secondary button): forgets the remembered workspace and loads `/` (which may immediately redirect back into another workspace; see Home below).

---

## Shell (the signed-in frame around every workspace page)

- **Where:** `app/Shell.tsx::Shell` → `Frame` → `Chrome`. Wraps every workspace route except `/onboarding`, which renders full screen with no sidebar, top bar or banners.
- **Who:** everyone in a workspace (seller and seeker, admin and member, staff viewing).
- **Purpose:** navigation with live counts, a search/jump palette, the engine's activity, notifications, the account menu, and the workspace-wide warnings.

### Layout, top to bottom
1. **"Skip to content"** link (visually hidden until focused; keyboard users only). Jumps to `#main`.
2. **Sidebar** (fixed, 264px; always shown at `lg` and up; a slide-in drawer below `lg`):
   1. Logo mark + **workspace switcher** (bold "Outbound", the workspace name under it, chevron).
   2. **Search button** "Search or jump to…" with a `⌘K` key hint. Opens the command palette.
   3. **Main navigation** in three labelled groups (see the full lists below), each item with an icon and, for three items, a live count badge.
   4. **Credits meter** at the bottom (only when the plan has a credit allowance above 0).
3. **Top bar** (fixed, 64px, frosted glass):
   - Left: **hamburger** (below `lg` only), then the **engine chip**.
   - Right: **"Add leads" / "Add companies"** button, **notification bell**, **account avatar** (account menu).
4. **Main area** (max width 1360px):
   1. **Superadmin viewing banner** (only when viewing; sticky).
   2. **Banner stack** (workspace warnings; only the first shows until expanded).
   3. Either the **Campaign gate** (when the workspace has no ready active campaign) or the page itself.
5. **Command palette** (overlay, when open).
6. Tour card and spotlight (overlay, when the tour runs; `TourProvider`).
7. Toasts (bottom right, from `ToastProvider`; max 3, 6 seconds each).

### Sidebar: full list, seller

Group labels are small uppercase captions. Badges are rounded counts shown only when above 0.

| Group | Label | Route | Badge (what it counts) |
|---|---|---|---|
| WORK | Today | `/` | none |
| WORK | Emails ready | `/review` | `review`: drafts waiting for review (`/api/status` → `waiting_for_review`), accent colour |
| WORK | LinkedIn ready | `/linkedin` | `linkedin`: LinkedIn messages in state `drafted` (`/api/linkedin?state=drafted` → `total`), accent colour |
| WORK | Hot leads: what to do | `/triage` | none |
| WORK | Failed leads | `/attention` | `attention`: decision bucket + rows waiting in `/api/targets/waiting` + leads waiting for credits/limits (`usage.waiting_leads` + `usage.waiting_rows`), grey |
| LEADS | Leads | `/leads` | none |
| LEADS | Add leads | `/targets` | none |
| LEADS | Discovery runs | `/runs` | none |
| LEADS | Campaigns | `/campaigns` | none |
| WORKSPACE | Reports | `/reports` | none |
| WORKSPACE | Policies & privacy | `/compliance` | none |
| WORKSPACE | Settings | `/settings` | none |

12 links. Counts refresh every 20 s (status), 15 s (waiting), 30 s (LinkedIn), while the tab is visible.

### Sidebar: full list, job seeker

| Group | Label | Route | Badge |
|---|---|---|---|
| WORK | Today | `/` | none |
| WORK | Notes ready | `/review` | `review` |
| WORK | LinkedIn ready | `/linkedin` | `linkedin` |
| WORK | Best matches: what to do | `/triage` | none |
| WORK | Failed companies | `/attention` | `attention` |
| COMPANIES | Companies | `/leads` | none |
| COMPANIES | Jobs | `/jobs` | none (seeker only) |
| COMPANIES | Add companies | `/targets` | none |
| COMPANIES | Discovery runs | `/runs` | none |
| COMPANIES | Job search | `/campaigns` | none |
| WORKSPACE | Reports | `/reports` | none |
| WORKSPACE | Policies & privacy | `/compliance` | none |
| WORKSPACE | Settings | `/settings` | none |

13 links. The sidebar is the same for admins and members and for a viewing superadmin (no role-based hiding).

Active item: tinted background, bold, a 3px accent bar on the left. `Today` is active only on an exact `/` match.

### Every control in the shell

| Control | Type | Label (seeker wording) | What it does | Shown when | Style |
|---|---|---|---|---|---|
| Skip to content | link | "Skip to content" | Jumps focus to the page | keyboard focus only | plain |
| Workspace switcher | menu button | "Outbound" + workspace name; aria "Switch workspace" | Opens the switcher menu (below) | always | ghost |
| Search | button | "Search or jump to…" + `⌘K` | Opens the command palette | always | outlined field look |
| `⌘K` / `Ctrl+K` | keyboard shortcut | — | Toggles the palette from anywhere | always | — |
| Nav items | links | see tables above | Go to the page | always | nav |
| Credits meter | button | "{remaining} of {allowance} left · AI credits · renew {date}" with a ring showing % left | Opens `/settings?tab=plan` | allowance > 0 | card |
| Hamburger | icon button | aria "Open menu" / "Close menu" | Slides the sidebar in/out; tapping the dark scrim also closes it; it closes on every route change | below `lg` | ghost |
| Engine chip | status text, or a link while a run exists | see states below | Opens `/runs` when it is a link | idle text hidden below `md` | chip |
| Add leads | link button | "Add leads" ("Add companies") with a plus icon | Opens `/targets` | not viewing; for a seeker, only once résumé, profile and job search are done; hidden on phones (`max-sm:hidden`) | primary for a seller; for a seeker secondary, except on `/leads` where it is primary |
| Notification bell | icon button | aria "Notifications" / "Notifications, N unread" | Opens the notifications panel | always | ghost |
| Account avatar | menu button | initials avatar; aria "Your account" | Opens the account menu | always | ghost |
| Viewing banner "Exit" | button | "Exit" | Forgets the workspace and loads `/` | viewing only | on red fill |
| Banners "and N more" | text button | "and {n} more" | Shows every banner | more than one banner | link |
| Links inside banners | links | "Switch them back on", "Review and confirm it" ("Check and confirm it"), "Ask for an extension", "Ask for more time", "See your plan" | Go to the fixing page | with their banner | underlined |

**Typical first load, seller admin, desktop:** 1 switcher + 1 search + 12 nav links + 1 credits meter + 1 Add leads + 1 bell + 1 avatar = **18 interactive elements** before the page's own, plus 0–2 banner links and the engine chip link while a run exists. Seeker admin after setup: 19.

### Engine chip states (top bar, left)

| State | Text | Look |
|---|---|---|
| No queued or running run | "Engine idle" (green dot) | plain text, hidden below `md` |
| A run is queued | "Run queued" | blue "working" chip, link to `/runs` |
| A run is running | "Run in progress · {time ago}" | blue chip, pulsing dot, link |
| Queued for more than 45 s | "Run waiting for a worker" | red chip, link |

Runs are polled every 2 s while one is queued/running, else every 10 s.

### Banners (main area, above the page)

Errors sort before attention items. Only the **first** banner shows; the rest hide behind "and N more" (reset on every page change).

| Key | Tone | When | Text (seeker wording) | Link |
|---|---|---|---|---|
| announcement | attention | staff set a platform announcement (`usage.announcement`) | the announcement text | none |
| read-only | error | access ended (`usage.access === "read_only"`) | "Access to this workspace ended on {date}, so it is read-only: nothing is lost, but nothing can be added or run." | "Ask for an extension" → Settings › Plan |
| ending | attention | full access ending within 7 days | "Your access ends on {date}." | "Ask for more time" → Settings › Plan |
| engine | error | full access but engine stopped (`usage.engine` false) | "The engine is stopped for this workspace, so nothing runs. You can still read everything. Ask the team who runs the service." | none |
| credits | attention, or error when out | credits used ≥ 80% or none left | "{n} left; they renew on {date}." / "No AI credits left, so paid work waits; they renew on {date}." | "See your plan" → Settings › Plan |
| stuck | error | a run queued > 45 s | "A run has waited {ago} and nothing picked it up. The worker is probably not running: start it with `uv run outbound worker`." | none |
| rules | error | workspace switched country rules off | "Country rules are switched off for this workspace: no lead (company) is held or blocked by its country. The do-not-contact list still applies." | "Switch them back on" → `/compliance` |
| unconfirmed | attention | sender profile has no `reviewed_at`, and the page is not Today or `/onboarding` | Seller: "Your sender profile is not confirmed, so no emails are written yet." Seeker: "Your profile is not confirmed, so no notes are written yet." | Seller: "Review and confirm it" → `/settings` (no tab). Seeker: "Check and confirm it" → `/settings?tab=profile` |

### Superadmin viewing banner
- Sticky red bar: eye icon, "Superadmin view of {workspace name}, read-only", **Exit** button.
- While viewing: the Add leads button is hidden and the campaign gate is skipped; the sidebar and menus are unchanged.

### Redirect on Today (seeker)
A seeker admin whose résumé or profile step is still open is sent from Today (`/`) to `/onboarding` once per visit (`lib/seeker.ts::setupComesFirst`, `sentToSetup`). "Later" in setup brings them back and they stay.

### Workspace switcher (menu)
- **Opened by:** the "Outbound / {workspace}" button at the top of the sidebar.
- **Header:** "Your workspaces".
- **Items:** one per membership: a check mark on the current one (bold), the name, and a hint on the right with the role ("admin", "member") or "view only".
- **Action:** choosing another workspace loads `/w/{slug}/` with a full page load.
- **Missing:** no "Create a workspace", "Join a workspace" or "All workspaces" item. Escape or clicking outside closes it.

### Account menu
- **Opened by:** the avatar at the top right.
- **Header:** the person's name (or email if no name), the email, "PLATFORM {ROLE}" in accent caps for staff, and after use "Signed out of {n} other session(s)."
- **Items, in order:**

| # | Label | Icon | Shown to | Does | Tone |
|---|---|---|---|---|---|
| 1 | Admin console | shield | staff (`platform_role`) | full load of `/admin` | normal |
| 2 | Take the guided tour | compass | everyone | starts the tour (window event `outbound:tour`) | normal |
| 3a | Connect a chat app | message | workspace admins (not viewing) | `/settings?tab=integrations` | normal |
| 3b | Use Outbound from a chat app | message | members and viewers | opens `/help/chat-apps` in a new tab | normal |
| 4 | Theme: system / light / dark, hint "change" | monitor / sun / moon | everyone | cycles system → light → dark → system | normal |
| 5 | Account and password | key | everyone | `/settings?tab=account` | normal |
| 6 | Sign out everywhere else | log-out | everyone | ends every other session; the count shows in the header | normal |
| 7 | Sign out | log-out | everyone | ends this session, loads `/sign-in` | danger (red) |

6 items for a normal user, 7 for staff.

### Notifications panel (bell)
- **Opened by:** the bell. Closes on Escape, clicking outside, or choosing a notice. On phones it spans the screen width under the header; from `sm` it hangs from the bell (384px).
- **Badge on the bell:** red count of unread notices (any workspace). Polled every 30 s.
- **Header:** "Notifications" and, when there are unread notices, **"Mark all read"** (text button).
- **List:** newest first, scrolls at 24rem. Each row is one button: an icon (amber for a hot lead, red for a failed run or platform alert, grey otherwise), the text (bold and tinted background when unread), then "{time ago} · {workspace name}". No grouping, no per-item dismiss, no "see all".
- **Clicking a row:** marks it read, closes the panel and, when the notice has a destination, does a full page load there (possibly into another workspace).
- **Empty state:** "Nothing yet." (also shown while loading and on a failed load; there is no loading or error state).

Every notice kind and what it says (seller / seeker):

| Kind | Text | Goes to |
|---|---|---|
| join_requested | "{name or email} asks to join {workspace}" | that workspace's Settings › Team |
| join_approved | "You can now open {workspace}" | that workspace |
| join_rejected | "{workspace} did not accept your request" | nowhere (just marks read) |
| drafts_ready | "{n} drafts waiting for review ({h} hot)" / "{n} notes waiting for you ({h} best matches)" | Review |
| hot_lead | "Hot lead: {company} (fit {n})" / "Best match: …" | the lead page (or Leads) |
| needs_attention | "{n} leads need you: {x} held, {y} failed" / "{n} companies need(s) you: …" | Failed leads |
| auto_approved | "{n} cold drafts approved automatically and saved to your mailbox" / "{n} notes approved automatically…" | Leads |
| run_finished | "Your run finished: {n} leads moved, {d} drafts written" / "…{n} companies moved on, {d} notes written" | the run |
| run_failed | "A run failed: {reason}" | the run |
| discovery_paused | "Automatic discovery is paused: Review holds {n} drafts" / "…{n} notes wait for you" | Review |
| account | free text, or "A notice about your account" | the workspace |
| platform_alert (staff) | "{title}: {first line}" or "Something needs the platform team"; a crash alert expands in place to its facts, with Copy details | `/admin...` |

### Command palette (⌘K)
- **Opened by:** `⌘K` / `Ctrl+K` anywhere (toggles), or the sidebar's "Search or jump to…" button. Modal over a blurred scrim; clicking the scrim or pressing Escape closes it.
- **Input:** placeholder "Find a lead, open a page, or run an action…" ("Find a company, …"), `Esc` key hint on the right. Focused on open.
- **Result groups, in order:**
  1. **Leads** (Companies): up to 6 matches by name or website, once 2+ characters are typed; each with an avatar, name, and its status word on the right. Opens the lead page.
  2. **"Show every lead matching “{text}”"** (company): opens `/leads?q={text}`. Shown whenever anything is typed.
  3. **Go to:** every sidebar item (12 seller, 13 seeker), filtered by label as you type.
  4. **Actions:** "Add a company or upload a list" (→ `/targets`), "Start a discovery run" (→ `/runs`; it only opens the page, it does not start a run), "Switch theme (now system|light|dark)" (cycles the theme in place).
- **Keyboard:** ↑/↓ move, Enter opens, Escape closes; hover also moves the highlight. Footer: "↑ ↓ move", "↵ open".
- **Empty states:** "Searching…" while the lead search runs, else "Nothing matches."
- **First open, nothing typed:** 15 rows (seller) / 16 (seeker): 12–13 pages + 3 actions.

### Campaign gate (seller)
- **Where:** `app/CampaignGate.tsx::SellerGate`, rendered in place of every page except `/settings`, `/onboarding` and `/campaigns` while the workspace has no ready active campaign (`lib/setup::useNeedsCampaign`). Not shown to a viewing superadmin. Sidebar, top bar and banners stay around it.
- **Purpose:** day zero: make the first campaign before anything else opens.
- **Layout:**
  1. A decorative row of four dashed "ghost tabs" (desktop, `aria-hidden`).
  2. **Hero card:** radar-over-tray illustration; heading **"Your engine is ready. Tell it who to look for."**; paragraph "Pick a starting campaign or describe your own. Outbound then finds companies that fit, researches them, and drafts first emails for you to review. Nothing is sent without your approval."; admins get a large primary **"Create your campaign"** button (it only scrolls down to the form).
  3. Admins: **"Start from a template"** (with "One click fills the form below. You can change everything.") — three cards: "UK fintech finance leaders", "Dutch SaaS founders", "Recruitment agencies in the Midlands". Each card shows who (titles), where, size, an amber "Signal: …" chip, a grey "Rule-out: …" chip, and a full-width **"Use this"** strip that turns into "Filled in below ✓". The whole card is one button; it fills name, titles and ideal customer and scrolls to the form.
  4. Admins: **"Your campaign"** card ("Who you want to reach. Research, scoring and discovery all read this."):
     - **"Suggest from my profile"** (soft button, sparkles): asks the model; fills only empty fields. If it cannot: neutral callout "Confirm your company profile first; the suggestion is written from it." or "No suggestion could be written just now. Fill it in yourself; you can change it later."
     - **Campaign name** (input, pre-filled "{workspace} outreach").
     - **Job titles to reach** (textarea, hint "One per line. The first ones count most.", placeholder "CFO / VP Finance").
     - **Your ideal customer** (textarea, full width, hint "Size, place, what they do, and who you do not want. A model turns this into a brief you can edit.").
     - Error box (server problem).
     - **"Save campaign"** (large primary), disabled until a name, at least one title, and more than 20 characters of ideal customer. On success: toast "Campaign saved — Discovery can now look for companies that fit it." and the gate lifts.
  5. Members: attention callout **"An admin has to set this up"** — "This workspace has no campaign yet. Ask one of its admins to create it; everything opens as soon as they have."
- **Counts (admin):** 1 hero button + 3 template cards + 1 suggest + 3 fields + 1 save = 9, plus the 18 shell controls.

### Campaign gate (job seeker): "SeekerGate"
- **Where:** `pages/onboarding/seeker/SeekerGate.tsx`, same placement rule as the seller's.
- **Layout:**
  - Heading "Finish setting up" (a step before Check and confirm is open) or "What are you looking for?" (setup done but no job search).
  - Line: "Step {n} of 5 is next. The rest opens once setup is through Check and confirm." / "The rest opens once this is saved."
  - **Steps row** (`ui/Guide.tsx::Steps`): Your workspace · Your résumé · What we suggest · Check and confirm · Mailbox, each a numbered dot (tick when done, ring on the current one). Below `xl`, only the current step is named.
  - Admin, earlier step: card "Next: {step} ({what is missing})" with a one-line reason ("Everything is suggested from your résumé. Nothing else can start before it." / "What we read in your résumé is waiting: add what is right, then confirm it once.") and primary link **"Continue setup: {step} →"** to `/onboarding?step={n}`.
  - Admin, setup done without a search: the job-search form (`WantForm`, documented with onboarding): Roles you want (required), Where (pills), Where you want to work in your words, Notice period, Overlap hours, Job titles to write to (required), fold "More filters (optional)" (Kind of company, Company stage, Your stack, What to avoid, Anything else), fold "See what we look for", and **"Save my job search"**.
  - Member: callout "An admin has to set this up — This workspace has no job search yet."

### Not found (inside a workspace)
- **Route:** any unknown path under `/w/{slug}/`, and `/jobs` for a seller.
- Card: "This page does not exist" — "The address may be old or mistyped. Use the menu, or press ⌘K to find what you need." No button.

---

## Shared notices shown on several pages

### Engine stopped callout (`ui/EngineNotice.tsx::EngineStopped`)
- **Shown on:** Today (seller and seeker, `where="on Discovery runs"`) and Discovery runs (`where` = "here"). Polls `/api/engine` every 30 s.
- **Who:** everyone, when the workspace's engine is stopped.
- **Title:** "The engine is stopped" (stopped by a workspace admin) or "Outbound's staff stopped the engine" (by the platform).
- **Body:** (platform: "Contact support to start it again. ") "Nothing moves by itself since {date}: no research, writing, retries or discovery. A run you start on Discovery runs still runs, and opt-outs and bounces are still handled."
- No controls (starting it again is on Discovery runs for admins).

### Chat-apps nudge (`ui/ChatAppsNudge.tsx`)
- **Shown on:** Today (seller and seeker), for workspace admins only, while the MCP server is on and the workspace has no connected app and no token, until dismissed in this browser (`localStorage outbound.chat-apps-nudge`).
- **Seller:** card with a message icon, "Ask about your leads from Claude, ChatGPT or Gemini", line "Connect your chat app once, then ask “what's waiting for me?” or “why did this lead stop?” without opening Outbound.", **"Connect a chat app"** (primary small link → Settings › Integrations), **"Not now"** (secondary small, dismisses forever).
- **Seeker:** one quiet text line: link **"Ask about your companies from a chat app"** (→ Settings › Integrations) and text button **"Not now"**.

### Guide row (`ui/Guide.tsx::Guide`, seeker pages)
- One row per seeker page: an icon (arrow = to do, clock = "In progress", alert = "Stopped", tick = done), a short progress line (e.g. "3 of 5 messages sent", "Searching, nothing needed"), at most one button, and a thin green progress bar along the bottom. Texts and buttons are set per page in `pages/SeekerGuides.tsx` (other parts).
- `Steps` is the setup row described under SeekerGate.

### Connect guide (`ui/ConnectGuide.tsx`)
- **Shown on:** `/help/chat-apps` (public) and Settings › Integrations.
- **Control:** segmented choice "Your chat app" with 8 options: Claude · ChatGPT · Gemini · Claude Code · Gemini CLI · Cursor · VS Code · Other.
- **Body:** a numbered list of 2–6 steps for the chosen app, with these controls:
  - **Copy** buttons (secondary small, copy icon, shows "Copied" for 1.5 s) next to: the server address (Claude, ChatGPT, Gemini, Cursor, VS Code, Other), the Claude Code command, the Gemini CLI command, the Antigravity config JSON (block), the generic JSON config (Other).
  - **"Add to Cursor"** and **"Add to VS Code"** install links (primary small, external-link icon; `cursor://` / `vscode:` deep links).
- **States:** with https (OAuth possible) the steps end in "A page from Outbound opens: sign in if asked, check the app's name, tick Read only if it should only read, and press Approve." Without https, Claude/ChatGPT/Gemini show a single step: "This server is not on an https address, so apps cannot sign in to it. Use a personal token instead: {where to make one}."
- Long fine print stays in the list (muted): Claude Team/Enterprise owner steps; Gemini's age/country/account limits.

---

## Guided tour

- **Code:** `tour/steps.ts` (content), `tour/Tour.tsx` (behaviour), started from `Shell`.
- **Who:** everyone in a workspace; separate content for sellers (`SECTIONS`) and seekers (`SEEKER_SECTIONS`).
- **How it opens:**
  - **Automatically, once**, when setup is done and no campaign gate is up (seller: `setup.done`; seeker: résumé, profile and job search done) and it has not been seen in this browser. A seeker's never opens on `/onboarding`.
  - **By hand:** account menu → "Take the guided tour".
  - "Seen" is stored in `localStorage` (seller key `outbound.tour`, shared by everyone on that browser; seeker key `outbound.tour.job_seeker.{userId}`, per person). If storage is blocked it never opens by itself.
- **Behaviour:** each section navigates to its page; the target element (`data-tour="…"`) is spotlit (page dimmed, element ringed) and the page scrolls to it; clicks pass through to the page. If the target is missing, the card is centred.

### Tour card (dialog "Product tour")
- Top: a coloured bar; **section title** (uppercase accent) and "**{n} of {total}**".
- Progress track: dots for every step, filled to the current one; a 🚀 rides along (seller only).
- Step: a large emoji badge (seller), **title**, **body**.
- Help lines when the target cannot be shown: seller "This part of the screen appears once there is something to show."; seeker the step's own `missing` text after 1.5 s; seller lead pages (unused today) "There is no lead yet, so there is nothing to point at. Add a lead and start a run, then take the tour again."
- **Buttons:**

| Button | Style | Label seller | Label seeker | Shown |
|---|---|---|---|---|
| Next | primary, autofocus | "Show me" on the first step, "Next", "Let's go" on the last | "Next", "Done" on the last | always |
| Back | secondary | "Back" | "Back" | not on the first step |
| Skip | ghost, right-aligned | "Skip tour", "Close" on the last | "Skip tour"; hidden on the last | as described |

- **Keyboard:** Escape ends (marks seen), → next, ← back (not while typing in a field).
- Last seller step fires confetti. After a seeker's tour, focus returns to the account menu button.

### Seller tour: 7 sections, 9 steps

| # | Section | Page | Target | Title | Body (abridged) |
|---|---|---|---|---|---|
| 1 | Welcome | `/` | none (centred) | Welcome to Outbound | "Seven quick stops, about a minute…" |
| 2 | Welcome | `/` | `today-hero` | Your day starts here | emails ready first, best three, one button; hot leads to message on LinkedIn follow |
| 3 | Welcome | `/` | `search` (sidebar search) | ⌘K finds anything | "Press ⌘K (Ctrl+K) anywhere…" |
| 4 | Emails ready | `/review` | `review-queue` | Approve in one keystroke | "…Edit it, ask for changes, or press Ctrl+Enter…" |
| 5 | Failed leads | `/attention` | `attention-filter` | Unstick leads in one click | "Only what you can unblock lands here…" |
| 6 | Leads | `/leads` | `leads-list` | Every company, your way | "Saved views, fit and source filters…" |
| 7 | Discovery | `/runs` | `start-run` | Start a run | "Discovery already runs about four times a day… Admins can stop the engine here too…" |
| 8 | Campaigns | `/campaigns` | `campaign-brief` | Tell it who to look for | "Your brief decides which companies discovery keeps…" |
| 9 | Ready | `/` | none | You're all set | "Reports, policies and settings are in the menu… Replay this tour any time from your account menu." |

### Seeker tour: 4 sections, 4 steps

| # | Section | Page | Target | Title |
|---|---|---|---|---|
| 1 | Today | `/` | `seeker-today` | Start here each day |
| 2 | Notes ready | `/review` | `seeker-notes` (card in bottom-left corner) | Read the note and its page |
| 3 | Companies | `/leads` | `leads-list` | See what was found |
| 4 | Your profile | `/settings?tab=profile` | `seeker-profile` | Keep your profile true |

Other `data-tour` names in the shell that no step uses: `nav`, `credits`, `workspace-switcher`, `user-menu`, `notifications`, `viewing`, `campaign-gate`, `get-started`.

---

## Public pages (outside a workspace)

All except `/help/chat-apps` use one frame (`Public.tsx::Frame`): left column with the logo and "Outbound", a page title and subtitle, then the form (420px wide; 560px for growing pages). From `lg` a decorative right panel shows the same seller pitch on every page: **"The companies, the person, the first email. You approve."** and three glass cards: "Find companies that fit your brief" / "Every address checked before it is used" / "You approve every email". The panel is hidden only for a job seeker's own invitation and once "I am looking for a job" is picked. Each page leaves with a full page load.

The shared **password field** has a label, the input, and an eye icon button "Show password" / "Hide password".

### Sign in
- **Route:** `/sign-in?next={path}&email={address}`. Reached from any signed-out visit, sign out, invitation links, the "Sign in" links below.
- **Who:** anyone with an account.
- **Title / subtitle:** "Sign in" — "Use the email address your invitation was sent to."
- **Controls:** Email (input; autofocus unless pre-filled), Password (with show/hide), **"Sign in"** (primary, full width; disabled until both are filled; busy while signing in), link **"Forgot your password?"**, text "No account?" + external link **"Ask for an invitation"** (to the marketing site's contact section).
- **States:** server error in a red box. Success goes to `next` (only same-site paths), else the last workspace, else `/`.
- **Count:** 2 inputs, 1 eye toggle, 1 button, 2 links.

### Forgot password
- **Route:** `/forgot-password` (from Sign in).
- **Title / subtitle:** "Reset your password" — "We email you a link that works once, for 30 minutes."
- **Controls:** Email, **"Email me a link"** (primary; disabled without "@"), link **"Back to sign in"**.
- **Success:** green callout "Check your email — If {address} has an account, a reset link is on its way. It can take a minute or two; look in spam as well."

### Reset password
- **Route:** `/reset-password?token=…` (from the emailed link).
- **Title / subtitle:** "Choose a new password" — "This signs you out on every other device."
- **Controls:** New password (live checklist: 8 to 128 characters, uppercase, lowercase, number, special character"), New password again (hint "The two passwords differ." when they do), **"Save and sign in"** (primary; disabled without a token, under 15 characters, or not matching). On an expired link: link **"Ask for a new link"** → `/forgot-password`.
- **Success:** signs in and opens the last workspace.

### Invitation
- **Route:** `/invite/{token}` (from the invitation email).
- **Loading:** title "Opening your invitation", text "Loading…".
- **Invalid:** "This invitation cannot be used" + attention callout "It was used already, replaced by a newer one, withdrawn, or is more than 7 days old. Ask the person who invited you to send it again." + link **"Sign in"**.
- **Titles by case:** a job seeker's own new workspace: "Your workspace is ready" (no side panel); a workspace invitation: "Join {workspace}" ("You are invited as an admin / a member."); an invitation to Outbound itself: "Welcome to Outbound" ("Set up your account. Next you can start your own workspace or ask to join your team's.").
- **New account form:** Email (read-only text), Your name (input, not required), Choose a password (with hint), checkbox **"I accept the Terms of Service and the Acceptable Use Policy"** (hint "Lawful lists only, and every opt-out is honoured."; no links to either document), **"Create my account"** (primary; disabled until 15+ characters and the box ticked). Success: an admin of a new workspace goes to `/onboarding`, others to the workspace, or `/` with no workspace.
- **Existing account, signed in as that address:** one primary button: "Open my workspace" / "Join {workspace}" / "Continue".
- **Existing account, signed out or as someone else:** "{address} already has an account. Sign in with it to accept." or "You are signed in as {other}; sign in as {address} to accept." and one primary button **"Sign in as {address}"** or **"Sign out and continue as {address}"**.

### Mailbox OAuth return
- **Route:** `/oauth/callback?code&state` (Microsoft or Google sends the browser back after Settings › Mailboxes).
- **Waiting:** "Connecting your mailbox" — "Finishing sign-in…". On success: `/w/{slug}/settings?tab=mailboxes`.
- **Refused or broken:** "The mailbox was not connected" + attention callout "{provider's reason} Nothing was saved. Start again from Settings → Mailboxes." (or the server error) + link **"Back to Outbound"**.

### Connect a chat app (OAuth consent)
- **Route:** `/connect?request={id}`. Opened by a chat app (Claude, ChatGPT, …) during its sign-in. Signed out → `/sign-in?next=…`.
- **Who:** workspace admins can approve; others are told why not.
- **States:** no request: "Nothing to connect" + "This link is missing its request. Start connecting again from your chat app."; loading: "Connect a chat app" / "Loading…"; bad request: "This sign-in cannot be used" + error.
- **Layout:**
  1. Title "Connect {app}?" — "Signed in as {email}".
  2. App card: initial letter tile, app name, "Published by {host}" with a shield (when verified), "Returns to {host}".
  3. No admin workspaces: attention callout "You are not an admin of any workspace. Chat apps connect only for workspace admins; ask an admin of your workspace to make you one."
  4. Otherwise two columns: **IT CAN** — Read everything; Add companies; Retry failed leads; Mark LinkedIn messages sent (the last three struck through when read-only). **IT CAN NEVER** — Approve or send an email; Change settings; See a password or secret.
  5. **WORKSPACE / WORKSPACES (n):** list of names (with slug when different).
  6. **ACCESS:** two radio cards **"Read and act"** ("Reads, and acts when you ask") and **"Read only"** ("Reads everything, changes nothing"); or, if the app asked only to read, a note "Read only. {app} asked only to read, so that is all it gets."
  7. Buttons: **"Approve"** (primary, only with workspaces) and **"Refuse"** (secondary; "Go back" when there are no workspaces). Both return to the app.
  8. Footnote: "Disconnect it any time in Settings → Integrations. Changing your password disconnects every app."
- **Count:** 2 radios + 2 buttons.

### Help: use Outbound from a chat app
- **Route:** `/help/chat-apps`. Public; opened from the account menu for members ("Use Outbound from a chat app", new tab) and linked from Settings.
- **Layout (no side panel, single column):** logo link to `/`; H1 "Use Outbound from your chat app"; intro listing seven apps; **What it can do** (3 bullets); **Connect it** (the Connect guide above; token hint "make one in Outbound under Settings → Integrations"); **Things to ask** (5 example questions); a line naming the six ready-made starters; **Stay in control** (disconnect in Settings → Integrations; Read only; password change disconnects); link **"Open Outbound"**.
- **Count:** 1 logo link + 8 segmented buttons + 1–3 copy/install buttons + 1 link.

### Remove my data
- **Route:** `/remove-my-data` and `/remove-my-data?token=…`. Public; for people whose work address is in the shared verified-address directory (linked from outside the app).
- **Ask step:** title "Remove my data", subtitle "Companies using Outbound share work email addresses they have checked. Ask here to be removed; we email a link to confirm it is you."; Your work email; **"Email me a link"** (primary; needs "@"). Success callout "Check your email — If that address is valid, a confirmation link is on its way. It works once, for a day."
- **Confirm step (token):** subtitle "Confirm that your details should leave the lead directory."; text "This removes the address this link was sent to, and any report or note about it, and blocks it from being added again."; **"Remove my details"** (primary). Success callout "Done — Your details were removed from the directory and will not be added again."
- No link back anywhere. The seller sales pitch shows beside it on desktop.

### Home and "Choose a workspace" / "Get started"
- **Route:** `/` and any old path without `/w/` (e.g. `/leads`).
- **Behaviour:** loading shows "Opening Outbound" / "Loading…". Signed out → Sign in. If the person has a remembered or own workspace, the browser goes straight into it (with the old path appended). Only a person with no own workspace (or a superadmin with only view-only ones) sees this page. A member of a workspace therefore cannot reach it to make a second workspace.
- **Title:** "Get started" (no workspaces) or "Choose a workspace"; subtitle "Signed in as {email}."
- **Workspace list** (when any): one link row per workspace, building icon, bold name, role on the right ("admin", "member", or "view only" for staff).
- **Get started** (`GetStarted`):
  - Line (no workspace, not seeker): "You are not in a workspace yet. Start your own, or ask to join your team's."
  - **"What will you use Outbound for?"**: two radio cards, **"I sell to companies"** ("Find companies that fit, and write to the person who decides.") and **"I am looking for a job"** ("Find companies that fit you, and write to the person who hires engineers."); note "This cannot be changed later." Choosing the seeker card hides the side panel and switches text sizes.
  - After a choice: **Company name** (seller) / **Your name** (seeker); seller also **Website** (hint "We read it to draft your profile, so you do not start from a blank page. Optional.").
  - **"Create workspace"** (primary, full width; disabled until a kind and a name). Seller note "You become its admin and can invite your team and approve requests to join." Success → the new workspace's `/onboarding`.
  - **Join a workspace** box: Join code (placeholder "Ask a workspace admin for it"), **"Ask to join"** (secondary; disabled when empty). Always visible for sellers and before a kind is picked; for a seeker hidden behind the text toggle **"I have a join code"**.
  - Per request: primary callout "Waiting for an admin of {workspace} to approve you. You will see it here and in your notifications." or attention callout "{workspace} did not accept your request." Checked every 15 s; an approval opens the workspace by itself.
  - **"Admin console"** (outlined link, staff only) → `/admin`.
  - **"Sign out"** (secondary, full width).
- **Workspace deleted variant** (`me.needs_new_workspace`): instead of Get started, a box "Your workspace was deleted — Your account is still here. Ask the platform team for a new workspace, and you become its admin." with Company name, Website ("Optional."), Anything the team should know ("Optional."), **"Ask for a new workspace"** (primary). After asking: callout "You asked for a new workspace, {name}. The platform team will set it up and email you."
- **Count (new person, nothing picked):** 2 radio cards + 1 Create (disabled) + join code input + Ask to join + Sign out = 6.

### Public proof-of-work page (server-rendered)
- **Route:** `/p/{workspace_slug}/{token}` (`outbound/api/routers/public.py`, HTML from `outbound/api/proof_html.py`). Not part of the React app; no scripts, no forms.
- **Who:** anyone with the link; published only when a job seeker approves a note.
- **Layout:** header "Written for {company}" and the person's name; an observation about the company; the person's work under "I have built" (title, metric, what it shows, folding "How it was built", evidence links), with what the company builds alongside; optional public-record and stack bands; "Read at {sources}". Folds collapse on phones and open from 48rem. Light/dark follows the device.
- **Unavailable:** "This page is not available — The address may be wrong, or the page may have been taken down." Same for `/p` and any other `/p/...` path.
- The in-app preview is `web3/src/components/ProofSheet.tsx` (covered with Review / lead pages).

---

## Clutter and confusion notes (evidence from the code)

### Navigation and naming
1. **Three names for "add a company".** Sidebar "Add leads" (`nav.ts`), top bar "Add leads" (`Shell.tsx`, same route, always visible), palette "Add a company or upload a list" (`Palette.tsx`). The sidebar item and the top-bar button sit on screen together; the palette lists both "Add leads" (Go to) and "Add a company or upload a list" (Actions) for the same `/targets`.
2. **"Failed leads" counts things that have not failed.** The `attention` badge adds held decisions, rows waiting in `/api/targets/waiting`, and leads waiting for credits/limits (`Shell.tsx::useCounts`). The bell calls the same thing "{n} leads need you: x held, y failed", the tour calls it "Unstick leads… holds and steps that broke", and the route is `/attention`. Four names for one page.
3. **Two overlapping "hot" pages.** "LinkedIn ready" (`/linkedin`) and "Hot leads: what to do" (`/triage`) both sit in WORK; the tour describes Today's "Hot leads to message on LinkedIn" but has no stop for either page. The label "Hot leads: what to do" is a sentence, not a name.
4. **Group label repeats its first item.** The middle group is titled "LEADS" and its first item is "Leads" (seeker: "COMPANIES" / "Companies") (`nav.ts`, `label: words.leads`).
5. **Route words leak.** `/review` is "Emails ready", `/attention` is "Failed leads", `/compliance` is "Policies & privacy", `/campaigns` is "Job search" for a seeker, `/targets` is "Add leads". The tour section for `/runs` is "Discovery", the sidebar says "Discovery runs". Bell texts say "Review holds {n} drafts" though no screen is called Review.
6. **"Campaigns" vs gate wording.** The gate says "Create your campaign", the sidebar "Campaigns", the template card "Use this", the form "Save campaign"; for a seeker the same page is "Job search" and the gate is "What are you looking for?" / "Save my job search".
7. **Sidebar never adapts to role.** Members see Settings, Policies & privacy and Campaigns at full weight, though most actions there are admin-only (`nav.ts` has no role filter).
8. **13 seeker / 12 seller nav entries plus three header actions**, all shown at once; Reports, Policies & privacy and Discovery runs are rarely needed but rank equal with daily work.

### Top bar, banners and status
9. **Engine status said three ways, and can contradict itself.** The top-bar chip says "Engine idle" with a green dot whenever no run is queued (`Shell.tsx::EngineChip` looks only at runs), even when the engine is stopped. At the same time the banner stack says "The engine is stopped for this workspace…" (`usageBanners`, key `engine`) and Today shows the `EngineStopped` callout with a different text ("The engine is stopped" / "Outbound's staff stopped the engine"). On Today a stopped engine therefore shows a green "idle" dot, a red banner and an amber callout.
10. **Banners hide each other.** Only the first is shown; the rest are behind "and N more" (`Banners`), and expansion resets on every page change. A read-only workspace with low credits and unconfirmed profile shows one of three.
11. **Developer jargon to customers.** The stuck banner tells a customer to "start it with `uv run outbound worker`" (`Shell.tsx`).
12. **Credits shown twice.** The sidebar credits meter is always visible, and a credits banner appears at 80%; both link to Settings › Plan with different words ("… left · AI credits · renew", "See your plan").
13. **Unconfirmed-profile links differ by kind.** Seller link "Review and confirm it" opens `/settings` with no tab; seeker "Check and confirm it" opens `?tab=profile`.
14. **Mobile:** the Add button is hidden on phones and "Engine idle" below `md`; the only way to add on a phone is the sidebar or palette.

### Menus and overlays
15. **Account menu mixes kinds of things:** staff console, tour, chat apps, theme, account, two sign-outs. "Sign out everywhere else" and "Sign out" use the same icon side by side. The theme item cycles (system → light → dark) with a hint "change" instead of offering a choice; the palette has a second theme toggle "Switch theme (now system)".
16. **Chat-app entry has three labels:** "Connect a chat app" (admin menu, Today nudge), "Use Outbound from a chat app" (member menu, opens a public page in a new tab), "Ask about your companies from a chat app" (seeker nudge).
17. **Workspace switcher** shows the brand "Outbound" in bold and the actual workspace in small grey text; it lists roles ("admin"/"member") as hints but offers no way to create or join another workspace, and `/` redirects members away from the page that does (`Public.tsx::Home`).
18. **Palette action "Start a discovery run" does not start one;** it only opens `/runs`.
19. **Bell has no loading or error state:** "Nothing yet." shows while loading and on failure. Notices from every workspace are mixed; clicking one may silently switch workspace with a full reload. FEATURE_MAP says the bell drawer is "grouped by run/lead"; the code is a flat list.

### Tour
20. **Tour counts disagree with itself.** Step 1 says "Seven quick stops" while the counter reads "1 of 9" (7 sections, 9 steps). It skips LinkedIn ready, Hot leads: what to do, Reports and Settings; `Place` still has `lead`/`journey` with no section using them. FEATURE_MAP lists a `?` key for the tour that does not exist (only Review and LinkedIn use `?`, for their own key lists).
21. **Seller "seen" flag is per browser, seeker's per person** (`Tour.tsx::storageKey`), so a second seller on the same browser never gets the tour automatically.
22. **Three different button sets** across first/middle/last steps and kinds ("Show me", "Next", "Let's go", "Done", "Skip tour", "Close").

### Campaign gate
23. **The hero's "Create your campaign" button only scrolls** to a form already on the page; with the three template cards and "Suggest from my profile" the admin has five ways to start the same form.
24. **Hidden validation:** "Save campaign" stays disabled until the ideal customer is over 20 characters (`FirstCampaign.ready`), with no message saying so.
25. **Templates are fixed and regional** (UK fintech, Dutch SaaS, Midlands recruitment) and carry two chip rows each, which makes three dense cards above the real form.
26. **Seeker step count mismatch:** `ui/Guide.tsx` says setup has "six steps"; `lib/seeker.ts::SEEKER_STEPS` has five, and the gate says "Step n of 5".

### Public pages
27. **One seller pitch on every public page**, including Remove my data (a privacy request from someone who is not a customer), password resets, and an invitation to a job seeker's team workspace (`Public.tsx::SELLER_SIDE`).
28. **Sign-in subtitle assumes an invitation** ("Use the email address your invitation was sent to.") and "Ask for an invitation" leaves the product for an external site.
29. **Terms checkbox without links** to the Terms of Service or Acceptable Use Policy (`NewAccount`).
30. **Get started asks "What will you use Outbound for?"** (permanent choice) before the person can see that they may only need to join a team; the join form sits below the create form for sellers and behind "I have a join code" for seekers — the same action shown two ways.
31. **Reset password with no token** shows a form whose button can never enable, with no explanation.
32. **Remove my data has no way back** and no link to a privacy notice.
