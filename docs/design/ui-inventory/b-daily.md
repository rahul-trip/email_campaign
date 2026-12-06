# UI inventory, part B: the daily work screens

Scope: Today (seller and job seeker), Emails ready / Notes ready (with the proof-of-work page panel, preview and editor), Failed leads, LinkedIn ready, Hot leads: what to do, Jobs.

Source read: `web3/src/pages/Today.tsx`, `SeekerToday.tsx`, `Review.tsx`, `Attention.tsx`, `LinkedIn.tsx`, `Triage.tsx`, `Jobs.tsx`, `SeekerGuides.tsx`; `web3/src/components/ProofPage.tsx`, `ProofEditor.tsx`, `ProofSheet.tsx`, `LinkedInDraft.tsx`, `OpenRoles.tsx`; `web3/src/ui/sections.tsx`, `filters.tsx`, `Guide.tsx`, `ChatAppsNudge.tsx`, `EngineNotice.tsx`; `web3/src/lib/words.ts`, `status.ts`, `seeker.ts`; `web3/src/app/nav.ts`, `Shell.tsx::useCounts`; `web3/src/router.tsx`. The code is the source of truth throughout.

Notation: **S** = seller wording, **JS** = job seeker wording. "Primary / secondary / ghost / soft / danger" are the `Button`/`buttonClass` variants in `web3/src/ui/core.tsx`. Every route sits under `/w/{slug}`.

---

## 0. Things shared by every screen in this scope

### 0.1 Sidebar entries ("Work" group, `app/nav.ts::navFor`)

| Path | S label | JS label | Badge |
|---|---|---|---|
| `/` | Today | Today | none |
| `/review` | Emails ready | Notes ready | count waiting for review (`status.waiting_for_review`) |
| `/linkedin` | LinkedIn ready | LinkedIn ready | count of drafted LinkedIn messages |
| `/triage` | Hot leads: what to do | Best matches: what to do | none |
| `/attention` | Failed leads | Failed companies | holds + failed-after-every-try + websites to confirm + leads waiting for credits (`useCounts().attention`) |
| `/jobs` (JS only, under the "Companies" group) | not shown | Jobs | none |

Sellers who type `/jobs` get the NotFound page.

### 0.2 Folding sections (`ui/sections.tsx`)

- Every `Section` is a card whose whole header is one toggle button (chevron, optional icon, title, a one-line **summary** shown while it is closed). A **chip** sits on the right (hidden below `sm`), and **actions** (buttons) sit on the right in both states. So an action button is visible even while its section is folded.
- In a `SectionGroup` the first section on the page starts open and the rest closed, unless `closed` is set (then all start closed). What a person opens or closes is saved in `localStorage` per page key.
- A group shows an **Expand all / Collapse all** pair of small text buttons above it, unless `toolbar={false}`.

### 0.3 Filter bar (`ui/filters.tsx`)

- `SearchBox` (text input with a magnifier), `FilterChip` (a toggle pill, `aria-pressed`, optional count), `SortControl` (a select whose options read "Sort: {label}", plus a separate arrow button that reverses the direction).
- On a phone the bar folds to the search box plus a **Filters** button. That button shows the number of filters switched on and opens the chips, selects and sort below it.

### 0.4 Job seeker "Guide" row (`ui/Guide.tsx`, `pages/SeekerGuides.tsx`)

Job seekers only. It is a one-line card with an icon (arrow = to do, clock = waiting, alert = stopped, check = done), a short progress text, an optional thin progress bar and at most one button. Each page's guide is listed under its screen below.

### 0.5 Engine-stopped notice (`ui/EngineNotice.tsx::EngineStopped`)

An attention callout, shown on both Today pages while the engine is stopped. Title: "The engine is stopped", or "Outbound's staff stopped the engine". Body: "Contact support to start it again." (platform stop only), then "Nothing moves by itself since {time}: no research, writing, retries or discovery. A run you start on Discovery runs still runs, and opt-outs and bounces are still handled." It has no button. The page it points to is not linked.

### 0.6 Read-only viewing

When staff view a workspace (`isViewing`), Approve, Copy note, Edit this page, Connect a mailbox and Start now are hidden. Pages otherwise look the same.

---

## 1. Today (seller)

- **Route:** `/`, with no search parameters.
- **Who sees it:** seller workspaces, both admins and members. Reached from the sidebar (Today), as the app's landing page, and from the logo.
- **Purpose:** the home page. It shows how many emails are ready (with the best few to approve right here), the hot leads to message on LinkedIn, this week's results, and then folding sections about the pipeline, failures, plans, the campaign, sources and recent activity.

### Layout, top to bottom

1. **Engine stopped callout** (0.5). Shown only while the engine is stopped.
2. **Chat apps nudge** (`ChatAppsNudge`). Admins only, until a chat app or token is connected and until it is dismissed in this browser. It is a card with a message icon. Title: "Ask about your leads from Claude, ChatGPT or Gemini". Text: "Connect your chat app once, then ask "what's waiting for me?" or "why did this lead stop?" without opening Outbound." Buttons: **Connect a chat app** (primary link to Settings → Integrations) and **Not now** (secondary; dismisses it for good in this browser).
3. **Finish-setup card.** Shown only while setup is not done. Sparkles icon. Title "Finish setting up: {next step title}" with the step's detail text under it. Button **Continue setup →** (primary, small; links to `/onboarding`).
4. **Bento row** (3 columns on desktop):
   - **Hero** (spans 2 columns, `data-tour="today-hero"`):
     - Greeting line: "Good morning/afternoon/evening, {first name}".
     - Display headline, depending on the data: "{N} emails are ready for you" / "1 email is ready for you"; or, with no emails waiting, "{N} hot leads are ready to message"; otherwise "You are all caught up."
     - Lead paragraph. With emails waiting: an optional flame and "{n} are hot leads (fit above 75) ·", then "Approve them and they land in your mailbox as drafts. Nothing is sent without you." With none waiting: "New emails appear here as the engine writes them. Next discovery in {x} min." (the second sentence only when the next search is known).
     - **Draft preview cards.** The server sends up to 10, best first. On a phone they are a sideways swipe row of all 10; from `sm` only the first 3 show, in a 2- or 3-column grid. Loading state: 3 pulsing placeholder cards. Each card (`DraftPreview`) shows a logo, the company name, the contact title (or "Decision-maker"), a hot chip with a flame and the fit score (tooltip "A fit score above 75"), the subject, and the first two lines of the body. Its buttons:
       - **Approve** (primary, small, check icon). Shown only when the card does not need a full review and the workspace is not read-only. It approves at once, without opening the email. Toast: "Approved · {name}", "It will be saved to your mailbox as a draft within 15 minutes."
       - **Open** (secondary link to `/review?message={id}`). The same link becomes **Check and approve** (primary) when the email has skipped checks, is flagged, or has a proof page in draft.
     - **Footer buttons:**
       - **Start reviewing** (primary, large, play icon, with the waiting count in a pill). Links to `/review`. Shown when emails wait.
       - Otherwise **See discovery** (secondary, large, radar icon). Links to `/runs`.
       - **"{N} need(s) a decision →"** (ghost, large). Links to `/attention`. Shown when the attention count is above 0.
   - **Right column:**
     - **Reviewed today card** (`data-tour="review-progress"`): a progress ring showing the number reviewed, the heading "Reviewed today", "{x} done, {y} to go", and a "{n}-day review streak" chip with a flame when the streak is above 1. Nothing in it can be pressed.
     - **Discovery card** (`EngineCard`, `data-tour="engine"`): a status dot (green and pulsing, or attention colour when paused), the heading "Discovery" and "{n}× a day". Then one of the reason texts: "Automatic discovery is switched off." / "Waiting for an active campaign with an ideal customer." / "No AI credits left this period." / "A run is in progress." / "Waiting a few hours after your own search, so its leads are worked first." / "Paused: Review holds enough drafts. Work through them and it starts again." / "Paused: plenty of leads still wait for their emails.", or "Next search in {x}." / "A search is due now.", followed by "Last one {ago}." Then a progress bar labelled "Drafts in Review {n} / {limit}" and the line "Discovery pauses at {limit} so you are never buried." Nothing in it can be pressed, and it has no link to Discovery runs.
5. **Hot leads strip** (`HotLeads`, `data-tour="hot-leads"`). Hidden when there are none; a skeleton while loading.
   - Heading: flame, "LinkedIn ready: hot leads to message". Chip: "{N} messages written".
   - Header controls: **‹** and **›** scroll buttons (ghost, hidden on a phone; aria "Scroll hot leads left/right") and a **See all →** text link to `/linkedin`.
   - Up to 10 cards in a sideways scroller, each 18rem wide. Each has a logo, the company name as a link to the lead page, "{person} · {title}" (or "Decision-maker"), a fit ring, the optional chip "No email we could prove", and the note in quotes (3 lines). Buttons on each card:
     - **Copy note & open** (primary for S, secondary for JS). It copies the note and opens the LinkedIn profile. With no profile link it reads **Copy note**, and after a press **Copied**. Hidden when read-only.
     - **Full message** (text link to `/linkedin`, not to this company).
6. **KPI row** (3 cards, `data-tour="kpis"`). A card has a hover style but does nothing when pressed; its "why" text shows only on hover (and as a tooltip).
   - "Emails approved this week": the value, a sparkline, and the change against last week. Why: "Each approved email is one draft in your mailbox, ready to send."
   - "Approved without edits": "{x}%" and the footer "of {n} sent · target 80%". Why: "How often the first draft was good enough to send as written. The engine aims for 8 in 10."
   - "New leads this week": the value, a sparkline, and the change. Why: "Companies that became leads, by discovery or by you."
7. **Section group** (`storageKey="today"`, toolbar shown: **Expand all** / **Collapse all**). The order on the page sets which section opens first:
   1. **Behind the scenes** (filter icon; open by default because it comes first). Summary: "{total} companies looked at · {reached} reached you · {n} screened out (normal)". Chip: "{total} looked at". Body: a stacked bar, then 4 tiles that link to Leads: "Reached you" (`/leads?bucket=done`), "Being worked on" (`?bucket=working`), "Failed leads" (`?bucket=decision`), "Screened out" (`?bucket=screened_out`). Then the paragraph "Most companies are meant to drop out: they do not fit your brief, nobody suitable works there, or no address could be proven. Screening them out is how the engine keeps your list sharp, so a long grey bar is a sign it works." Empty state: "Nothing yet / Companies you add or discovery finds appear here as they are looked at."
   2. **Failed leads** (`NeedsYou`, alert icon, `data-tour="needs-you"`). Summary: the item labels joined with " · ", or "Nothing needs a decision." Chip: "{n} to decide" (stopped tone) or "All clear" (good). Body: up to four kinds of card, each a link to `/attention` with a chip, a sentence and "Open →":
      - One card per hold reason: the chip is the hold label (for example "Country unknown", "Consent required", "Catch-all unverified", "Messaged on LinkedIn", "Needs you"), and the text is "{n} leads. {why}".
      - "Stopped" (error tone): "{n} leads stopped after every try. Check the cause, then retry."
      - "Websites to confirm": "{n} uploaded rows need a website before research."
      - "Waiting for credits": "{n} leads paused until credits renew or more are granted."
      - Empty state: a check icon, "Nothing needs a decision ✨", "Holds and stopped steps show up here the moment they need you."
   3. **Plans due** (calendar icon). Hidden when nothing is due. Summary: "{n} leads whose plan's date has come". Chip: "{n} due". Body: up to 5 rows, each with a logo, the name as a link to the lead, the plan text, and "due {ago}". Then the link **See all {n} →** or **Open in Leads →**, which goes to `/leads?plan=due`.
   4. **Active campaign: {name}** (or "Active campaign"). Summary: the first 3 target titles · regions · "{x} of {y} scored pass the fit gate", or "No active campaign." Chip: "Active" (pulsing). Action: **Edit brief** (secondary, small; link to `/campaigns`). It shows even while the section is folded. Body: the brief summary; chip lists "Must-haves" (primary), "Signals" (good) and "Rule-outs" (error); a "Fit scores" histogram labelled "keep at {min}+" with the axis 0 / 50 / 100; and "{n} not scored yet." Empty state: "No active campaign / Create one, or switch one on, under Campaigns." with the button **Open Campaigns** (primary).
   5. **Where good leads come from.** Summary: "{source} leads pass the fit gate most often ({x}%) · last {n} days", or "No discovery history yet." Body: one row per source with its name, a bar, and "{x}% · {q}/{l} leads · {n} named". Empty state: "No discovery yet / After the first runs, each source's record shows here, and discovery asks the best ones first." with the button **Start a run** (secondary; it only links to `/runs` and does not start anything).
   6. **What happened.** Summary: the latest notice and how long ago. Body: a timeline of up to 8 notices (unread ones in bold). Nothing in it can be pressed. Empty state: "Quiet so far / Runs, drafts and hot leads are reported here as they happen." with the button **Add leads** (secondary link to `/targets`).

### States

- Loading: the hero placeholders, skeletons in the KPI cards and the Discovery card, and a skeleton in place of the hot leads strip.
- Empty: "You are all caught up." with See discovery; the hot strip and Plans due are hidden.
- The API refreshes every 30 s for the review queue, the hot leads and auto-discovery, and every 60 s for the daily report and plans.
- Toast after Approve (above). An approval error is not shown on the card: `DraftPreview` has no `Problem` element.

### Count on first load (typical: setup done, nudge dismissed, 6 emails waiting, 4 hot LinkedIn messages, 3 to decide, desktop)

- Hero: 3 cards × (Approve + Open) = 6, plus Start reviewing and "3 need a decision" = **8**.
- Hot strip: ‹, ›, See all, plus 4 cards × (name link + Copy note & open + Full message) = **15**.
- KPI cards: 0 (they look clickable).
- Section group: Expand all, Collapse all, 5 or 6 section toggles, Edit brief, the 4 tiles inside the open Behind-the-scenes section = **about 13**.
- **About 36 interactive elements before scrolling past the fold, and 3 separate primary-looking calls to action in the hero alone.**

### Clutter and confusion notes

- **The same failures appear four times on one page:** the hero ghost link "{N} need a decision", the section "Failed leads" with the chip "{n} to decide", the "Failed leads" tile inside Behind the scenes, and the sidebar badge. It has three names: "need a decision", "Failed leads" and "to decide". The section's empty text says "Nothing needs a decision" under the title "Failed leads".
- **The section opened by default is the least useful one.** The file header says "wins first", but the first section, and so the one open by default, is "Behind the scenes" (screened-out counts, "a long grey bar is a sign it works"). The actionable "Failed leads" section starts closed.
- **Approving from Today duplicates Emails ready.** A person can approve an email after reading only its first two lines. That is a second approval path with different safety cues from the Review page (no checks, no research, no footer note).
- **"LinkedIn ready" is three things on this page.** The hero headline falls back to "{N} hot leads are ready to message"; the strip is titled "LinkedIn ready: hot leads to message"; and the sidebar has both "LinkedIn ready" and "Hot leads: what to do". "Full message" on every card goes to the top of `/linkedin`, not to that company.
- **KPI cards look clickable and are not.** They have a hover lift (`Card hover`), and their explanation appears only on hover, so touch users never see it.
- **The Discovery card has no link** to Discovery runs, while the hero shows **See discovery** only when no email is waiting.
- **Jargon:** "fit gate", "Rule-outs", "Signals", "keep at 60+", "Catch-all unverified", "{n} named", source codes such as "Exa" and "Companies House". "Edit brief" goes to a page called Campaigns.
- **Buttons whose labels promise more than they do:** "Start a run" in the Sources empty state only links to `/runs`. "Add leads" sits in the empty state of the activity feed.
- **Engine-stopped text names a place without linking to it** ("on Discovery runs").

---

## 2. Today (job seeker)

- **Route:** `/`. `TodayPage` switches on the workspace kind.
- **Who sees it:** job seeker workspaces. Admins see the setup button; members read "Your workspace admin is finishing setup". `Shell` may send a new job seeker to `/onboarding` once per visit before this page shows.
- **Purpose:** a calmer home page. One row says what is ready (with one button), then the best three notes and one quiet line of counts. Everything else sits under a closed **More**.

### Layout, top to bottom

1. **Page header:** "Today". It has no subtitle and no actions.
2. **Engine stopped callout** (0.5).
3. **The status row** (`data-tour="seeker-today"`). There are three possible states:
   - **Loading:** a 56px shimmer card.
   - **Setup unfinished** (résumé, profile or job search not done): the `Steps` row with five numbered steps (Your workspace, Your résumé, What we suggest, Check and confirm, Mailbox), ticks for the ones done, and the current step highlighted. On narrow screens only the current step is named. Action: **Continue setup** (primary, small; link to `/onboarding`) for admins; for others the text "Your workspace admin is finishing setup". The optional note under it, when a required step was skipped, reads "{step} is not done ({missing}): {consequence}", followed by a link: **Add your résumé** / **See what we suggest** / **Check and confirm** (to `/onboarding?step=n`).
   - **Setup done** (`Now`): one Guide row with one button, chosen in this order:
     - "{n} notes ready" → **Start reviewing** (primary, to `/review`).
     - "{n} LinkedIn messages ready" → **Open messages** (primary, to `/linkedin`).
     - "{n} companies stopped" (stopped icon) → **See why** (primary, to `/attention`).
     - "Working on {n} companies, nothing needed" / "Searching, nothing needed" (waiting) → **See companies** (secondary, to `/leads`).
     - "Nothing is ready yet" → **Start a search** (primary, link to `/runs`; it only opens the page).
4. **First search block** (`FirstSearch` → `onboarding/seeker/FirstCompanies`). Shown to admins (not read-only) after setup, while no company exists yet, and it stays for the rest of the visit once shown.
   - Card: search icon, "Find up to 10 companies that fit what you want. Each search uses some of your AI credits." Button **Start search**, or **Search again** after a finished run. It is primary, or secondary when something was found. It is disabled when credits are out or a run is working, with the note "No search can start right now: your AI credits have run out, or the engine is stopped."
   - Once a run exists, a run card. Heading: "Waiting to start" / "Searching now" (spinner) / "The search has finished" / "The search stopped". Link: **See this search** (to `/runs/{id}`). Status text: for example "Checking which ones fit you. {n} companies checked so far, {m} added.", "The search added {n} companies.", or, for an empty result, "Looked at {n} companies; none fit." with the top three reasons. A list of companies with verdict chips: "Added", "Fits, kept for the next search", "Fits, no website found yet", "You have it already", "Does not fit", "Checked again in the next search".
   - **Your own companies** card (`OwnCompany`): heading, link **Add several at once** (to `/targets`), the field label "A company you already have in mind (website)", a text input with the placeholder "e.g. acme.com", and the button **Add** (secondary, disabled while the field is empty). Help: "We research it and find who to write to, as we do for a company the search finds." Errors: "Not added: {reason}." or "We could not tell which company this is. Check it under Needs attention." Below it, a list of up to 5 added companies with status chips.
5. **Mailbox line.** Shown after setup while the mailbox is missing or broken. Text: "No mailbox yet: approved notes wait until you connect one." / "Your mailbox needs connecting again: approved notes wait until it is." Button: **Connect a mailbox** / **Open mailboxes** (secondary, to Settings → Mailboxes; hidden when read-only).
6. **Best three notes.** A 3-card skeleton while loading. Each `NoteCard` is one link to `/review?message={id}` showing a logo, the company, "{name} · {title}" (or "Name unknown"), a fit ring, the subject, and a "Flagged" chip. These cards have no Approve button.
7. **Quiet counts line** (after setup): "{x} reviewed today · {review} of {limit} ready · {n} LinkedIn messages · {n} being worked on · {n} need you". The parts are shown only when they apply.
8. **More** (a `<details>` with a chevron, closed by default). Inside:
   - The same **Hot leads strip** as the seller's (heading "LinkedIn ready: best matches to message"; scroll aria "Scroll matches left/right"; the card copy button is secondary; the person fallback is "Name unknown"; the chip reads "No address we could prove").
   - A section group (`storageKey="seeker-today"`, every section closed, no Expand/Collapse toolbar) in this order: **Failed companies** (NeedsYou), **Plans due**, **Behind the scenes**, **Job search: {name}** (with the action button **Edit** and the chip lists "Must-haves" / "Good signs" / "Rule-outs"; summary "... pass the fit check"; empty state "No active job search" with **Open Job search**), **Where good matches come from** (summary "{source} companies fit most often ..."), and **What happened** (empty state "Searches, notes and best matches are reported here as they happen." with **Add companies**).
9. **Chat apps nudge**, job-seeker form (at the very bottom, admins only): a link **Ask about your companies from a chat app** (to Settings → Integrations) and a plain button **Not now**.

### States

Loading: a shimmer row. Setup unfinished: the Steps row (and nothing else except the mailbox line, which is hidden). Done with nothing found: the First search block plus "Nothing is ready yet / Start a search".

### Count on first load (typical: setup done, 4 notes ready, mailbox ok)

Start reviewing, 3 note cards and More = **5 controls**. With the First search block showing as well: Start search, See this search, Add several at once, the website input and Add = **10**.

### Clutter and confusion notes

- **The empty first-time state can show two search buttons:** the Guide row's "Start a search" (a link to `/runs`) and the First search card's "Start search" (which really starts one). They look alike and do different things.
- **Stale name:** `OwnCompany` tells the person to "Check it under Needs attention", but that page is now called "Failed companies".
- **Section order differs between the two kinds.** Inside More, Failed companies comes first; on the seller's page, Behind the scenes comes first. The same components open in a different order with different defaults (all closed versus the first open), and with or without an Expand/Collapse toolbar.
- **"Hot leads strip" wording leaks in:** the heading starts "LinkedIn ready:" while the sidebar's "LinkedIn ready" page is not limited to best matches.
- **Three similar counts are said in three places:** the Guide row ("4 notes ready"), the counts line ("4 of 50 ready"), and the sidebar badge. "of 50 ready" exposes the discovery pause limit, which means nothing to a job seeker.

---

## 3. Emails ready (S) / Notes ready (JS)

- **Route:** `/review`, with the optional `?message={messageId}` to open one email.
- **Who sees it:** both kinds, admins and members. Read-only viewers see it without the edit and copy controls on the proof panel; the reader's Approve, Write it again and Reject are not hidden by the page code (`Review.tsx::Reader` has no read-only check; the server decides). Reached from the sidebar (with badge), Today's Start reviewing, Open, Check and approve and the note cards, LinkedIn ready's "Open it in Emails ready", Triage's **Open**, and the lead page.
- **Purpose:** read each written email or note exactly as it will be drafted, change it if needed, and approve it (it is saved as a draft in the mailbox within 15 minutes; nothing is sent), send it back to be written again, or reject it.

### Header (`PageHeader`)

- Title: **Emails ready** / **Notes ready**.
- Subtitle. S: "{n} emails waiting. Nothing reaches your mailbox until you approve it." / "Nothing is waiting for you." / "Loading…". JS: always "Read it, then approve."
- Actions (only while something waits):
  - A good-tone chip: "{x} reviewed today · best {y}" (tooltip "Best day in the last two weeks: {y}"). Hidden on a phone for JS.
  - The text "{i} of {n}".
  - **‹** (secondary; aria "Previous email (K)" / "Previous note (K)").
  - **›** (secondary; aria "Next email (J)" / "Next note (J)").
  - **Shortcuts** (ghost, keyboard icon). Hidden below `lg` for JS.

### Job seeker guide (`ReviewGuide`)

Only when nothing waits: "Working on {n} companies, nothing needed" + **See the search**; or "{n} companies stopped" + **See why**; or "No notes yet" + **Start a search**.

### Empty state (nothing waiting)

A card with a check icon. Title: "The queue is clear ✨" (S) / "No note waits for you" (JS). Text: "New emails appear here as runs write them." / "New notes appear here as they are written." Action: the text link **See discovery runs →**. Extra lines:

- JS without a mailbox: "{n} approved notes wait. Connect a mailbox and approved notes are saved there as drafts." + **Connect a mailbox** (secondary).
- Otherwise, when there are approved items: "{n} approved emails are saved as drafts within 15 minutes, or now:" + **Start now** (secondary; it starts a manual run). After a press: "Started. **Follow it**" (link to the run). When a run is already active: "A run is already working; it picks this up."

### Layout with items

- Phone and tablet (below `lg`): a **queue strip** labelled "Waiting ({n}) · swipe to pick", a sideways row of queue cards.
- Desktop: three columns for S (queue 280–296px | reader | context 360px at `xl`); three for JS at `xl` (queue 220px | note | page panel), with the context sections spanning below.
- The list is sorted with hot leads first and keeps the server's order otherwise.

### 3.1 Queue (left column, `data-tour="review-queue"`)

Label "Waiting ({n})". Each **queue card** is a button: a logo, a flame for hot (aria "Hot lead"/"Best match"), the company name, "{name} · {title}" (or "Name unknown"), "waited {x}" (S only), a "Flagged" mark, and a fit ring. The active card is highlighted. **J** / **K** move through the cards and **?** opens the shortcuts.

### 3.2 Reader: the email or note card (`data-tour="review-editor"`)

**JS below 1280px when the note has a proof page:** tabs **Note** | **Page** above the card. The Page tab shows the proof panel (3.5) inside the same card. The action bar stays under both.

**Card header** (grey band):

- A logo; the contact's full name (or "Name unknown"); an email-status chip (for example "Valid", "Catch-all resolved"; JS: "Proven", "Being checked", "Not proven"; tooltip "Safe to send" / "Not safe to send"); and the chip "Not verified: you skipped the check" (attention) when verification was skipped.
- "{title} at **{company}**" (the company name links to the lead) · `{address}` in monospace (or "no address").
- S only: a provenance line, for example "{provenance}, found by {vendor}, checked by {vendor} {ago}".
- S only: **Open lead ↗** (text link to the lead page). JS gets no such link.

**Body:**

- JS: the warning callouts first (see Warnings below).
- **"Opens with" banner** (S always; JS only when there is news): "**Opens with:** {headline link} ({date}) · check it is right before you approve", or, when there is no news, "Opens with a fact from their own site: research found no dated news about them."
- JS: **Open role** line (`BestRole`): briefcase icon, "Open role: {title ↗} · {place}".
- The label "SUBJECT" and the subject line.
- The label "EMAIL, EXACTLY AS IT WILL BE DRAFTED" / "NOTE, ..." (JS: visually hidden until edited), with the chip "edited by you" once changed.
- **Textarea** with the whole text, editable. S: 16 rows. JS: grows with the content. **Ctrl/⌘+Enter** approves from inside it.
- Line under it: "{n} words as written · reading grade {g}." followed by S: "The legal footer for the country is part of the text; an edit that removes it is refused." or JS (only when there is a footer): "The last line lets the reader ask you not to write again; an edit that removes it is refused."
- JS: `AddressGone` callouts (see 3.5).
- **Your changes** (only once edited): a word diff, with additions in green and deletions struck through in red.
- **Ask for changes** box (S always; JS only after pressing **Change it**). Wand icon and title, then the help "The text above, with your own edits, is rewritten as you say. Nothing is saved until you approve."
  - Five suggestion chips (each appends its text to the instructions). S: "More formal.", "Warmer and more personal.", "Shorter.", "More specific about what we offer.", "Softer ask." JS: the same, except "More specific about my work.".
  - Textarea "Instructions for the rewrite", with a placeholder giving an example.
  - **Rewrite with these changes** (soft, small; disabled until something is typed). While it works: "Rewriting… this can take a few seconds."
  - Error box. When the rewrite fails a check: the callout "The rewrite does not pass every check" with a list of issues and "You can still approve it: your instructions come first."
- **Warnings** (S: below Ask for changes; JS: at the top of the body):
  - **Flagged** (only while not edited): the callout "The checker flagged this email/note", a list of issues, the checkbox **"I read what the checker flagged, and I approve this email anyway"**, and the help "Editing the email yourself also counts as reading it."
  - **Skipped checks:** the callout "This email relies on checks you skipped", a list, and the checkbox **"I know these checks were skipped, and I approve this email anyway"**.

**Sticky action bar** (stays at the bottom of the card):

- **Approve** / **Approve with my edit** (primary, large, with a "Ctrl ↵" key hint from `sm`). It is disabled while an unticked warning box applies or (JS) while the page has not been seen yet.
- **Undo my edits** (secondary, disabled until edited). S: always shown. JS: shown only once edited.
- S: **Write it again** (ghost; tooltip "Cancel this email and have the next run write a new one to the same person") and **Reject…** (danger).
- JS: **Change it** (ghost; toggles the Ask for changes box) and **More** (ghost). More reveals **Write it again** (ghost) and **Reject…** (ghost in error colour).
- Hint line. S (from `sm`): "Approving sends nothing: within 15 minutes it is saved as a draft in your mailbox." JS, one of:
  - **See the page first** (link-style button, when the page would go live and has not been opened);
  - **Tick the box on the note first** (on the Page tab while a warning box is unticked);
  - the no-mailbox text "**Connect a mailbox** and approved notes are saved there as drafts. Approving makes the page public.";
  - otherwise `approveHint`: "Saves a draft in your mailbox and makes the page public." / "Saves a draft in your mailbox. The page stays private: its address is not in the note." / "Saves a draft in your mailbox. The page is live already." / "Saves a draft in your mailbox. Nothing is sent."
- Error box for approve or rewrite.

**Toasts:** "Approved · {company}", "Approved with your edit · …", "Approved, and its page is live · …", "Sent back to be written again · …", "Rejected · …", each with the body "Next: {next company}" or "That was the last one."

### 3.3 Context sections ("Why this lead", right column for S at `xl`, under the card otherwise)

A section group with no toolbar. S (`review-context`): the first section is open. JS (`seeker-review`): all closed, in a 2-column grid.

1. **Why this lead** / **Why this company**. Summary: "{met} of {musts} must-haves met · hot" (JS "· best match"), or the fit reason, or "Not scored yet". Chip: a fit ring. Body: the fit reason, the research summary, the fit breakdown (lists of must-haves, signals and rule-outs with tick, cross or question marks), and notes as callouts ("Your note: …" S / "Also known: …" JS).
2. **What research found.** Summary: "{n} talking points · {m} answers", or "Nothing notable". Body: a bulleted list of hooks and the question/answer pairs, or "Research found nothing worth opening with."
3. **Checks.** Summary: "{n} to look at" or "All 15 pass". Chip: "Flagged" or "Passed". Body: 15 rules, each with a tick or warning icon (S wording such as "Length 50–90 words, greeting, sign-off and footer excluded", "Subject 2–6 words, lower case", "Reading grade 12 or lower", "One or two questions, with a clear ask at the end", "Paragraphs, no bullet lists", "At most one em dash", "No links in the first email", "No email address in the body", "No stock or machine-sounding phrases", "The news it opens with is a real source from the research", "Opens with the recent news about them when there is some", "Opens about them, not another company's news", "Every fact is in the research notes or your facts", "Reads like a person wrote it", "Country footer present"; JS changes three of these). Then the issues callout, and a small table: Country; Company type (S only); Country rule with version (only when country rules are on).
4. **History of this email** / **History of this note** (only when there are steps). Summary: "{n} steps · last {ago}". Body: a timeline of what happened, when, and by whom ("the engine" / "you" / an actor).

### 3.4 Dialogs on this page

- **Keyboard shortcuts** (`Dialog`): J "Next email/note", K "Previous email/note", Ctrl ↵ "Approve (in the editor too)", ? "This list". Closed with the dialog's close button or Escape.
- **Reject {company}?** (`RejectDialog`): text, S: "Rejecting ends work on this company: no email is drafted and it leaves the queue. The reason is kept with the lead." The JS text is the same idea in note words. Field: **Reason** (input, autofocus, placeholder "For example: wrong person, or not a fit"). Footer: **Cancel** (ghost) and **Reject** (danger, disabled until a reason is given). Error box.

### 3.5 Proof-of-work page panel ("Your page", JS only)

Shown beside the note at `xl` (the third column) or under the **Page** tab. `PagePane` → `components/ProofPage.tsx::ProofPanel`.

- Card heading: "Your page".
- With no page (`NoPage`): "This note has no page: nothing in your profile or their site was strong enough to show." / "Add your GitHub and your achievements to your profile, so later notes can have one." Button: **Open your profile** (secondary, to Settings → Profile).
- **State chip:** "Live" (good), "Taken down" (stopped), "Goes live when you approve" (working), or "Will not go live" (attention; the address is not in the note).
- **Address box:** the page address (a live link with ↗ when published, plain text when not; struck through with "This address does not work any more, and never will again." when taken down, or "This page has no public address."). A **copy icon button** (aria "Copy the address"). Status after a press: "Copied." / "Your browser did not allow copying. Select the address instead."
- When the page is a draft and its address is not in the note: "Its address is not in the note, so approving will not publish the page."
- Buttons: **Edit this page** (secondary, pencil; hidden when read-only) and **Preview** (ghost, eye).
- Below them, **the whole page rendered inline** (`ProofSheet`, see 3.6).

**Callouts under the note text (`AddressGone`):**

- "The page's address is not in the note": "Approving will not publish the page, and this address will never work." + **Put the address back** (secondary, when the place can be found).
- "This note links a page you took down": "The address does not work any more. Take it out of the note before you approve." + **Take the address out** (secondary).

### 3.6 The page as its reader sees it (`ProofSheet`)

This is a rendering of the public page, not a set of controls. In order: "Written for **{company}**"; the person's name; the role line; "**Looking for:** …"; the key figures; **What I noticed** (the lede and "Read at {source, date}" links); the thread, with the headings "{Company} is building" | "I have built" and up to 4 rows (match text, title, metric, text, a folding **How it was built** with The problem / What I did / The trade-off, and a "Code"/"Write-up" evidence link; rows 3 and 4 fold behind "{title} / One more piece of work"); **On both sides** (the tech list, "Named in their stack and in my own work."); **Public record** (a fold "{unit} in {n} projects"); **Next** ("Open at {company}" with role links, "Reply" with the ask, notice period and overlap hours); **Elsewhere** (links, plus a fold "{n} more: …", and a GitHub note); and the footer "Made with Outbound. {first name} reviewed this page before sharing it." Its interactive parts are the external links and the `<details>` folds (How it was built, One more piece of work, Public record, n more).

### 3.7 Preview sheet (from **Preview**)

A full-height sheet (`FullSheet`). Title: "Preview". Subtitle: "This page is live." / "This page is down." / "Not public yet." It has a close **×** (aria "Close"), Escape closes it, and so does a click on the scrim. Body: the same `ProofSheet`, scrollable. It has no other controls.

### 3.8 Edit your page for {company} (`ProofEditor`, from **Edit this page**)

- **Sheet header:** "Edit your page for {company}". Subtitle: "This changes the page for {company} only." plus "Changes go live when you save." / "This page is down; it stays down." / "It is not public yet." Close **×**. Escape closes it unless a question is open. The browser warns before leaving with unsaved changes.
- **Below 1024px:** tabs **Edit** | **Preview**. From 1024px: the editor on the left (34rem) and a live preview on the right.
- **Editor column, top to bottom.** Each part is a box with: its title; the chip **Yours** when the person changed it (tooltip "You changed this. The engine will not write over it."); optional move and remove tools; and **Edit** (secondary) / **Done** (soft). Closed, the box shows the part as printed; open, it shows its fields. A missing part shows a "+ Add …" text button instead.
  1. A fixed header showing who the page is for, the person's name and the role. Not editable here.
  2. **Looking for**: **Remove**, **Edit**. Field "Looking for". Add: **+ Add what you are looking for**.
  3. **Key numbers**: **Remove**, **Edit**. Inside: rows "Number 1…" with ↑ ↓ (when more than one) and **Remove**, fields "Number" plus "What it counts", **+ Add a number**, and "{max} is the most." at the limit. Add: **+ Add a key number**.
  4. **What I noticed**: **Edit** only. Field "What you noticed about {company}" (4 rows). Hint: "New words take the "Read at" links off: they were for the old ones."
  5. **Work 1…n**: ↑ ↓, **Remove** (not on the last one), **Edit**. Fields: "Title"; "What you did" (3 rows); "What {company} is building that it fits (optional)"; "Number" + "What it counts (optional)"; "Link to it (optional)" (https). A fold **How it was built (optional)** holds "The problem", "What I did" and "The trade-off".
  6. **+ Add a piece of work** (or "{max} pieces of work is the most."). It opens the **Choose** panel: **Write your own** (secondary) and "Choose from your achievements", a list of buttons, one per profile achievement not yet on the page. Other states: "All of them are on the page." / "Your profile has no achievements yet." / an error with **Try again**.
  7. **On both sides**: **Remove**, **Edit**. Rows "Technology n" with the field "Name", **+ Add a technology**. Add: **+ Add technology you share**.
  8. **Public record**: **Remove**, **Edit**. Fields: "What is counted" (hint "For example: Merged pull requests"); rows "Project n" with "Number" + "Project" and **+ Add a project**; "Where it can be checked (optional)". Add: **+ Add a public record**. The closed view shows "Not finished." when the part is incomplete.
  9. **Open roles**: **Remove**, **Edit**. Rows "Role n" with "Title" and "Address of the role", **+ Add a role**. Add: **+ Add an open role**.
  10. **Reply**: **Remove**, **Edit**. Field "What you ask for" (2 rows). Add: **+ Add what you ask for**.
  11. **Links**: **Remove**, **Edit**. Rows "Link n" with "Address" and "What is there (optional)", **+ Add a link**. Add: **+ Add a link**. The same label appears for the part and for its rows.
  12. **Plain facts to show** (a fieldset of checkboxes, one per printable fact such as years of experience, notice period, overlap hours or GitHub facts).
- **Field notes:** "{n} left" / "{n} too many" (only near the limit); red errors from the server or from local checks ("Say what the number counts.", "Add the number.", "Say what is counted.", "Add a project and its number."); and the warning "Your profile does not say this. Keep it only if it is true." (after save, beside parts the profile does not support).
- **Footer:**
  - The conflict callout "This page changed in another tab": "Nothing was saved. Load the newer page; what you changed here stays." + **Load the newer page** (secondary).
  - An error box.
  - **Start again from the engine's version** (ghost; only when it can be restored).
  - A status line: "Saving…", "Not saved. Fix the marked field.", "{part} removed." / "Moved to {n} of {m}." / "Saved. Read the marked part." / "Loaded. What you changed here is kept. Save to use it." / "The engine's version is back." / "Put back.", with an inline **Undo** after a removal.
  - **Cancel** (when dirty) / **Close** (when clean) (secondary).
  - **Save** (primary, disabled until something changed).
- **Toasts:** "Saved. The public page is updated." / "Page saved." The sheet closes when there are no warnings.
- **Dialogs:**
  - **Leave without saving?** "Your changes to this page are not saved." **Keep editing** (secondary) | **Discard changes** (danger).
  - **Start again?** "Everything you changed on this page is replaced by what the engine wrote. The public page changes at once." (the last sentence only when the page is live). **Keep my version** (secondary) | **Use the engine's version** (danger).

### 3.9 Counts on first load

- **S, desktop `xl`, 8 emails waiting:**
  - Header: ‹, ›, Shortcuts = 3.
  - Queue: 8 cards.
  - Reader: company link, Open lead, Opens-with link, textarea, 5 suggestion chips, instructions textarea, Rewrite with these changes, Approve, Undo my edits (disabled), Write it again, Reject… = 15.
  - Context: 3 or 4 section toggles.
  - **About 30, with 3 text areas visible at once** (email, instructions, and the reject reason later).
- **JS, `xl`, with a page:**
  - ‹, ›, Shortcuts, 8 queue cards, textarea, Approve, Change it, More, company link, role link.
  - Proof panel: copy, Edit this page, Preview, plus the links and folds inside the inline page (often 5–10).
  - 4 section toggles.
  - **About 30–35.**
- **Proof editor on open:** about 12 boxes × 1–3 buttons, plus 8 "Add …" buttons, the fact checkboxes, and Close / Save / Start again = **about 35–45 controls**.

### Clutter and confusion notes

- **Four ways to change a draft, with near-identical names:** editing the text by hand; **Ask for changes → Rewrite with these changes** (an AI edit, kept until you approve); **Write it again** (cancels this one and has the *next run* write a new one, which ends the review); and, on LinkedIn ready, **Rewrite** (writes a fresh message at once). "Write it again" and "Rewrite" sound the same and do different things.
- **The S reader always shows the whole Ask for changes box** (5 chips, a textarea, a button) under every email, even though most emails are approved as written (the KPI target is 80% unedited). The JS version hides it behind **Change it**, so the two kinds have different patterns for the same feature.
- **The company link appears twice in the S card header** (the name in the subtitle and **Open lead ↗**). JS gets neither "Open lead" nor the provenance line.
- **Too much meta text above the fold for S:** a provenance line naming vendors ("found by …, checked by …"), "Not verified: you skipped the check", the "Opens with" banner, the word count and reading grade, the legal footer sentence, and the approve hint. Each is useful alone; together they bury the email.
- **Counts repeat:** the header chip "reviewed today · best", "i of n", the queue label "Waiting (n)", the subtitle "n emails waiting", and the sidebar badge.
- **The proof panel previews the page twice:** the whole `ProofSheet` is printed inline under the panel, and **Preview** opens the same page full screen. The editor then shows it a third time on the right.
- **Hidden gating for JS:** Approve is disabled until "See the page first" is pressed (below 1280px) or a box is ticked on another tab. The reason is given only in the small hint line under the buttons.
- **Checks count:** the summary says "All 15 pass" with a long list of 15 rules printed even when everything passes. Some rule names are jargon ("Reading grade 12 or lower", "At most one em dash", "Country footer present").
- **The ProofEditor is very dense:** 10 part types, each with Edit/Done/Remove/↑/↓, plus 8 different "Add …" phrasings ("Add what you are looking for", "Add a key number", "Add technology you share", "Add what you ask for" …). "Reply" (the part's title) and "What you ask for" (its field label) name the same thing, and "Add a link" is both the part button and the row button.
- **Two ways to restore:** "Start again from the engine's version" (the editor footer) and **Undo** in the status line (only the last removal).
- **Keyboard shortcuts** are a header button plus a dialog listing only four keys. This could be a tooltip.

---

## 4. Failed leads (S) / Failed companies (JS)

- **Route:** `/attention`. It has no search parameters; the tab and filters live in component state and are lost on reload.
- **Who sees it:** both kinds, admins and members. Reached from the sidebar (badge), Today's "{N} need a decision" and the NeedsYou cards, the JS Guide "See why", and the onboarding text ("Needs attention", a stale name).
- **Purpose:** everything that stopped and needs a person: steps that broke on every try, holds the engine will not release by itself, uploaded rows whose website must be confirmed, and leads paused for lack of AI credits. Retry, release, find again, confirm or resume.

### Header

- Title: **Failed leads** / **Failed companies**.
- Subtitle. S with items: "{n} leads stopped for something only you can fix or decide. Retrying costs AI credits, so the engine retries on its own with longer and longer waits, and you can look first." S with none: "Holds, websites to confirm and leads waiting for AI credits land here. Companies that do not fit are not a problem: the engine screens most out." JS: "{n} stopped. Retry or leave." / "Only what needs you."
- Header action (only when the tab is not Credits, more than 1 lead failed, and failures sit at more than one step): **Retry every stopped lead ({n})** / **Retry every stopped company ({n})** (primary for S, secondary for JS; refresh icon). It opens a confirmation dialog.

### JS guide (`AttentionGuide`)

"{n} companies to decide" + **Go to first** (scrolls to the first section toggle); or "{n} notes ready" + **Read notes**; or "Working on {n} companies, nothing needed" / "Nothing has stopped".

### Tabs (`Tabs`, "Show")

**All ({n})**, **Stopped ({n})**, **On hold ({n})**, **Websites to confirm ({n})**, **Waiting for AI credits ({n})**. All five show even when their count is 0.

### Filter card (only when there are held or failed leads)

S: always open. JS: folded behind a **Filter** text toggle.

- Search: "Search company, website or person".
- **Hot only** / **Best matches only** (chip with flame).
- Select "Minimum fit": Any fit, Fit 40+, 60+, 70+, 80+, 90+.
- Select "Step that stopped": Any step, Stopped at research / qualification (JS "the fit check") / people / the email address (JS "the work address") / writing the email (JS "writing the note") / the mailbox.
- Select "Source": Any source, Found by discovery, Added by you, Imported, Referral.
- Select "Country" (only when more than one country): Any country, then the codes.
- Sort: "Sort: Best fit / Waiting longest / Newest / Company A to Z", plus the direction arrow.
- **× Clear** (ghost; only when narrowed).
- The line "Showing {x} of {y} leads." when narrowed.
- Phone: the **Filters** button (0.3).

### Section group

Storage key per tab. The Expand all / Collapse all toolbar shows for S when the total is above 0, never for JS. The first section is open.

- **Stopped at {step}** (one per step with failures; attention tone). Summary: "{n} leads · {first plain error}". Chip: "{n} stopped". Action: **Retry all ({n})**. Help (S only): "This step broke on every try (each lead is tried up to 5 times, waiting longer each time). Retry once the cause is fixed." Rows: `FailedRow`.
- **{Hold label}** (one per hold reason present: Country unknown, Company type unknown, Consent required, Catch-all resolving (JS "Address being checked"), Catch-all unverified (JS "Address not proven"), Messaged on LinkedIn, Needs you). Summary: "{n} leads · {why}". Chip: "{n} held". Action: **Find again for all ({n})** for catch-all unverified; **Release all ({n})** for Messaged on LinkedIn; none for the rest. Help (S only): "{why} {fix}". Rows: `HeldRow`.
- **Websites to confirm.** Summary: "{n} uploaded rows need a website before research". Chip: "{n}". Help (S only): "These were added by name, and the website found is not certain. Confirm it, or give the right one." Rows: `ConfirmRow`.
- **Waiting for AI credits** (`CreditWait`). Summary: "{n} paused where they are, losing nothing · allowance renews {date}". Chip: "{n}". Action: **Resume all now**. Help: "Your plan's AI credits for this month ran out. They continue by themselves when credits are back; Resume tries now." The line "{n} companies you added are waiting to become leads. See them under **Add leads**." Rows: the common row with the detail "Waiting for AI credits before: {step}" and the button **Resume** (secondary).

### Common row (`Row`)

- Left: an avatar; the name (link to the lead); the domain (monospace); a country chip; **Plan: {label}** (tooltip with the note); **Worth checking** (flame; tooltip "A fit score above 75: a strong match, so look at this one before the others").
- Detail line (see each row kind).
- Meta: "{person}, {title}", "Try {x} of {max}", "Stopped at {step}", the source ("Found by discovery" / "Added by you" / …), and "{credits} used so far".
- A hint line: "Fit {n} is below your minimum ({min}): probably not worth retrying", or "A hot lead (fit above 75): worth a look before the others".
- Right: a fit ring, the row's buttons, and **Details ▾** (ghost; expands "Why it fits:", "What went wrong:" and the fit breakdown, or "No fit details were recorded for this lead.").

### Row buttons by kind

- **FailedRow.** Detail: the plain error in red, then " · automatic retry at {time}" or "due". Buttons: **Retry now** (primary for S, secondary for JS) and **Open →** (secondary link).
- **HeldRow.** Detail: "Held {ago}", with " · probably {code}: {evidence}" for the country. Buttons by hold:
  - Country unknown with a suggestion: **Use {code} and release** (primary).
  - Company type unknown / Consent required: **Add a person with consent** (primary link to `lead#add-person`).
  - Catch-all resolving: the text "⏱ Waiting for the resolver".
  - Catch-all unverified: **Find email again** / **Find address again** (primary; tooltip "Search for this person's email again, with fresh vendor answers"). After a press: "Queued: it runs now".
  - Every hold: **Open →**.
  - Messaged on LinkedIn and Needs you have **no per-row action** apart from Open.
- **ConfirmRow.** The typed row's fields ("Company: … · Country: …"); "Best guess `{domain}`, {x}% sure" or "No website found" · the reason. An input "Website for this row" (placeholder "Or type the right website" / "Company website"). Button: **Use this website** / **Yes, {domain}** / **Confirm** (primary; disabled with nothing to confirm).

### Confirmation dialogs (`Confirm`: Cancel (ghost) + confirm)

- **Retry {n} leads?** Text: "Each lead goes back to the step that failed and runs again now, in one run. A step that calls vendors or the AI model (research, the email address, writing) uses AI credits again for every lead; anything already found is reused." Confirm: **Retry**.
- **Release {n} leads?** Text: "Each lead goes back to looking for its email and writing it, in one run started now; the email will say you already wrote on LinkedIn." Confirm: **Release**.
- **Look for {n} emails again?** Text: "Each lead is checked once more with fresh answers from the vendors. This uses AI credits for every lead. They run in one run, started now." Confirm: **Find again**.
- Toast after a bulk retry or release: "{n} started", body "{n} had already moved on." / "They run now, in one run."

### States

- Loading: a skeleton.
- Error: a problem box.
- Empty: the card "Nothing needs a decision ✨", "Holds, stopped steps and websites to confirm appear here the moment they need you." There is no button.
- Data refreshes every 10 s.

### Count on first load (S; 6 failed at 2 steps, 3 held under 2 reasons, 1 website)

- Header: Retry every stopped lead = 1.
- Tabs: 5.
- Filters: search, Hot only, 3–4 selects, sort plus direction = 7.
- Toolbar: 2.
- Sections: 5 toggles plus 3 section actions = 8.
- First open section: 4 rows × (name link + Retry now + Open + Details) = 16.
- **About 39.**

### Clutter and confusion notes

- **The name does not match the content.** The page is "Failed leads", but it lists holds (not failures), websites to confirm (not leads yet) and leads waiting for credits (paused, "losing nothing"). Other screens call the same thing "Stopped", "need a decision", "to decide", "Needs you", "Needs attention", "On hold" and "Worth checking".
- **Each split is shown three times:** tabs by type, sections by step or reason inside a tab, and a "Step that stopped" filter. The tab counts, section chips, header subtitle total and sidebar badge all count the same things.
- **Three levels of retry with similar labels:** **Retry every stopped lead ({n})** (header), **Retry all ({n})** (section), **Retry now** (row). The "Release all" button uses the same refresh icon as Retry.
- **On the S page every action button is primary,** through the page's own `Button` wrapper that defaults to primary. A row can show Use XX and release, Find email again and Open, with two or three primaries, and a section header adds another.
- **Jargon in labels:** "Catch-all resolving", "Catch-all unverified", "Waiting for the resolver", "fresh vendor answers", "Company type unknown", "release". The JS wording is plainer for the same holds, which shows that plain wording is possible.
- **Holds with no direct fix:** "Messaged on LinkedIn" has only a section-level **Release all** (nothing per row), and "Needs you" has only Open.
- **The filter bar is large for a list that is usually short.** It has 6 controls plus sort, and the Country select appears and disappears with the data.
- **The tabs and filters are not in the URL,** so a person cannot link to "Websites to confirm" and a reload loses them. Today's cards all link to the "All" tab.

---

## 5. LinkedIn ready

- **Route:** `/linkedin?state=drafted|sent|skipped&q=&hot=true&email=none|has&fit=60..90&country=XX&sort=fit|newest|company&dir=asc|desc`. Every filter is in the URL.
- **Who sees it:** both kinds, admins and members. Read-only viewers see no edit or mark buttons. Reached from the sidebar (badge), Today's hot strip (See all, Full message), the JS Guide "Open messages", and Triage rows (through the lead page).
- **Purpose:** copy a connection note and a first message for each confirmed decision-maker, paste them into LinkedIn by hand, and mark them as sent. Companies are listed on the left, and each company's people are grouped on the right.

### Header

- Title: **LinkedIn ready** (the same for both kinds).
- Subtitle. S (4 sentences): "Hot leads first. A connection note and a first message for each confirmed decision-maker, written before their email is found, so a lead with no email we could prove still has a way in. Everyone at a company is together. Copy the messages into LinkedIn yourself: nothing is sent from here." JS: "Best matches first. A connection note and a first message for each confirmed person. Copy them into LinkedIn yourself: nothing is sent from here."
- Actions:
  - Chips: "{n} to send", "🔥 {n} hot" (JS "{n} best matches"), "{n} with no email we could prove" (JS "address").
  - With companies listed: "{i} of {n}", **‹** (aria "Previous company (K)"), **›** ("Next company (J)") and **Shortcuts**.

### JS guide (`LinkedInGuide`)

"{sent} of {n} messages sent" with a progress bar and **Open the first**. That button scrolls to and focuses the first link in the reader, which is the company name, not the first message. With nothing to send: the shared empty guide ("Working on…" + **See the search** / "… stopped" + **See why** / "No messages yet" + **Start a search**).

### State switch (`Segmented`, "Show")

**To send** | **Sent** | **Skipped**. Changing it resets the sort.

### Filter card

- Search: "Search company, website or person" (debounced).
- **Hot only** / **Best matches only**.
- **No email** / **No address**.
- **Has email** / **Has address** (these two chips exclude each other).
- Select: Any fit, Fit 60+, 70+, 80+, 90+.
- A **Country** text input (2 letters, upper-cased; applied only at exactly 2 letters).
- Sort: Best fit / Newest / Company A to Z, plus the direction arrow.
- **× Clear** (ghost).
- Status line: "{n} messages for {m} companies (match) · showing {r}", or "Loading…".

### Empty states

- "No message matches / Try fewer filters." with **Clear filters** (secondary).
- "Nothing to send yet" (check icon). S: "Messages are written when a lead's people are found and a person with a LinkedIn profile is a confirmed decision-maker." The JS text is similar. Button: **Browse leads** / **Browse companies** (secondary link to `/leads`).
- "Nothing here / Messages you mark here will be listed." (Sent or Skipped with none.)

### Company queue (left on desktop, a swipe strip "Companies ({n}) · swipe to pick" on a phone)

Label "Companies ({n})". Each card is a button: a logo, a flame for hot, the name; up to 3 people "{person} · {title}" plus "and {n} more"; "{n} people", "no email", the country, "{n} sent"; and a fit ring. **J**/**K**/**?** work as on Review.

### Reader (right, `data-tour="linkedin-reader"`)

1. **Company card.**
   - A logo and the name (link to the lead; tooltip "Open the lead").
   - The domain as an external link ↗.
   - Chips: "🔥 Hot" / "Best match", the sector, "No email we could prove", the country, "{n} people".
   - A fit ring and **Open lead ↗** / **Open company ↗** (text link).
   - "Why it fits: {reason}".
2. **Email note banner** (attention). Either "**Already emailed:** {person} {ago}. Say so in your note, or write to someone else.", or "**An email to {person} is waiting for you.** **Open it in Emails ready** (link). Marking a LinkedIn message as sent withdraws an email still waiting for review." (or "…is approved and on its way to your drafts.")
3. **Section group** (`storageKey="linkedin"`). The Expand all / Collapse all toolbar shows whenever there is more than one person or the lead has loaded, which is nearly always.
   - **What they do** (chip "Hiring" when hiring). It opens by itself when short. It shows the research summary and "Hiring: …".
   - **Worth mentioning** (chip: count). It opens when there are 3 points or fewer. It shows "Why now: …" and the hooks.
   - **In the news** (chip: count). It opens when there are 2 items or fewer. It shows the headline links and dates.
   - Or, with none of these: "Research found nothing more to show. The lead page has everything that is known."
   - **One section per person.** Title: the person (or "Decision-maker" / "Name unknown"). Summary: "Sent / Skipped / Check wording · {title} · "{note preview}"". Chips: **First choice** (primary) plus one of **Sent** / **Skipped** / **Check wording** / **To send**. The first person who still waits, and anyone with wording issues, open by default.

### 5.1 LinkedIn draft card (`components/LinkedInDraft.tsx::LinkedInDraftCard`, inside each person section)

- Top line: the person, the title, **Open their LinkedIn ↗** (link), "Sent on LinkedIn {ago}" (pill), "Skipped" (pill), "edited by you".
- **Person facts** (`PersonFacts`):
  - Chips: **First choice** (again; tooltip "The engine's first choice at this company"), seniority, "Added by you" / "Found by {source}", "Unconfirmed: check they work here" / "No longer here".
  - An email chip: "Emailed {ago}" / "Email approved" / "Email waiting for you" / "Email {state}". JS: "Note sent …" / "Note approved" / "Note waiting for you".
  - The placement note.
  - The email status chip and the address, or "No email address found yet: the next run looks again".
- Callout "Check this before you send it" with the issues (when not sent).
- **Connection note** block: the label, the hint "{n} of 200 characters", and a button **Copy & open LinkedIn ↗** (with a profile; primary unless `quiet`), **Copy** (without one), or **Copied** after a press. The note text sits in a grey box.
- **Message after they accept** block: the same button. For S it is also primary; for JS it is secondary. The message text sits in a box.
- **Action row** (not read-only, not sent, not editing):
  - **Mark sent on LinkedIn** (primary for S, secondary for JS; disabled when skipped).
  - **Edit** (ghost).
  - **Rewrite** (ghost; tooltip "Write a fresh note and message").
  - **Skip** (ghost), or **Use it again** (ghost) when skipped.
- **Edit mode:** "Connection note ({n} of 200 characters)" (a 3-row textarea), "Message after they accept" (an 8-row textarea), **Save** (primary, disabled while empty) and **Cancel** (secondary).
- An error box.
- **Confirm dialog "Mark this as sent on LinkedIn?"** Text, S: "Say so only after you pasted it into LinkedIn and sent it. The email to this lead then waits, so the person is not contacted twice at once; an email waiting for review is withdrawn. Release the hold on the lead when you want the email written again." The JS text is the same in note words. Buttons: Cancel and **Yes, I sent it**.

### Below the reader

**Show more ({n} messages left)** (secondary), when more than 200 messages exist.

### Keyboard shortcuts dialog

J "Next company", K "Previous company", ? "This list".

### Count on first load (S, desktop, 12 companies, the selected one has 2 people, first open)

- Header: 3 chips, ‹, ›, Shortcuts = 3 controls.
- Segmented: 3.
- Filters: search, 3 chips, fit, country, sort plus direction, (Clear) = 8.
- Queue: 12 cards.
- Reader: name link, domain link, Open lead, (Open it in Emails ready).
- Section toolbar: 2.
- Section toggles: 3 company plus 2 person = 5.
- Open person: Open their LinkedIn, 2 copy buttons, Mark sent, Edit, Rewrite, Skip = 7.
- **About 45, with 3 primary buttons inside one person's card for S** (two "Copy & open LinkedIn" buttons and "Mark sent on LinkedIn").

### Clutter and confusion notes

- **Three primary buttons per person (S)**, two of which are the same action ("Copy & open LinkedIn"). Pressing both opens the profile in two tabs. The Today strip calls the same action "Copy note & open".
- **Five names for opening the same profile or company:** "Open their LinkedIn", "Copy & open LinkedIn", "Copy note & open", "Open lead", "Open the lead" (tooltip), plus the company name link and the domain link.
- **"First choice" appears twice for the same person** (the section header chip and the PersonFacts chip). The state chip ("To send") repeats the segmented control's state.
- **Counts appear five times:** three header chips, "i of n", the queue label "Companies (n)", the status line "n messages for m companies", the sidebar badge, and on Today. "{n} with no email we could prove" is a chip that looks like a filter but cannot be pressed; the actual filter is the "No email" chip lower down.
- **Overlapping filters:** "No email" and "Has email" are two chips that exclude each other, where one three-way control would do. The country is a free-text box here but a select on Failed leads. The fit options are 60–90 here and 40–90 on Failed leads.
- **The S subtitle is a 4-sentence paragraph** explaining the engine's internals.
- **Research sections sit above the messages,** so the person's message can be pushed below the fold by "What they do / Worth mentioning / In the news", even with the auto-open rules.
- **"Rewrite" here writes a new message at once;** on Emails ready, "Write it again" queues a new one for the next run.
- **The JS guide's "Open the first"** focuses the company name link, not the first message.

---

## 6. Hot leads: what to do (S) / Best matches: what to do (JS)

- **Route:** `/triage`. It has no search parameters; the action filter is component state.
- **Who sees it:** both kinds, admins and members. Reached from the sidebar and the ⌘K palette.
- **Purpose:** every lead with a fit above 75, best first, with the one next action for each and a link to where it is done. The rows are the same as the chat-app tool `outbound_triage_hot_leads`.

### Layout

- **Header.**
  - Title: as above.
  - Subtitle. S: "Every lead that fits above 75, best first, with the one thing to do next and where to do it. A plan you saved (skip, or wait until a date) is respected. Nothing changes until you act on the page it opens." JS: the first sentence only.
  - Action: the chip "{n} hot" / "{n} best matches". It cannot be pressed.
- **JS guide** (`TriageGuide`): "{open} of {n} need you" with a progress bar + **Open the first** (primary; opens the first open row's lead page); "You are up to date" + **Add companies** (secondary); or the shared empty guide.
- **Error box.**
- **Action filter chips** (`data-tour="triage"`): **All {n}**, then one chip per action present, with a count. The action names come from the server: "Approve the email" (JS "Approve the note"), "Fix the flagged email, then approve" (JS "Fix the flagged note, then approve"), "Send the LinkedIn message", "Add a person", "Retry", "Wait", "Skip (your plan)", "Done".
- **List** (one card, rows divided):
  - The rank "{n}.", a logo, and the name (link to the lead).
  - An **action chip** (good for approve or LinkedIn; attention for fix, add person or retry; neutral for wait, skip or done).
  - "why" text; "{contact}", "· address {email}"; the chips "Email waiting" / "Note waiting", "LinkedIn to {person}" / "LinkedIn ready"; and "Your plan: {plan}".
  - Right: a fit ring and the **target button**:
    - **Open →**: to `/review?message=…` when the action is done in Review, otherwise to the lead page. Primary for S, secondary for JS.
    - **Open the lead →** / **Open the company →**: secondary, for wait, skip or done.
- **States:** a skeleton table while loading; empty "No hot leads yet" / "No best match yet" ("Leads that fit above 75 show up here with what to do next."). Data refreshes every 30 s.

### Count on first load (12 hot leads, 4 action kinds)

- 5 filter chips.
- 12 × (name link + Open) = 24.
- **About 29.**

### Clutter and confusion notes

- **This page duplicates three others.** "Approve the email" rows open Emails ready, "Send the LinkedIn message" rows open the lead page (not LinkedIn ready, where the message is copied), and "Retry" rows open the lead page, while Retry also lives on Failed leads. It works as an index of other screens but sits in the sidebar as a peer of them.
- **The name has three forms:** "Hot leads: what to do" (sidebar and title), "hot" (chip), "Worth checking" (Failed leads), "Hot" (LinkedIn chip) and "best match" (JS). The definition "fit above 75" is repeated in subtitles and tooltips on four screens.
- **One generic button label, "Open",** for every action kind, while the chip already says what to do. The button does not repeat the action ("Approve", "Copy message"), so the person cannot tell where it goes.
- **The "{n} hot" chip in the header** repeats the All count on the first filter chip.
- **"Send the LinkedIn message" goes to the lead page,** whose People tab holds the message, not to `/linkedin`.

---

## 7. Jobs (job seeker only)

- **Route:** `/jobs?closeness=close|related&q=`. Sellers see NotFound.
- **Who sees it:** job seeker workspaces, admins and members. Reached from the sidebar ("Jobs", in the "Companies" group, not "Work").
- **Purpose:** the open roles read from the job boards and careers pages of every company found, with the closest matches to the person's wanted roles first.

### Layout

- **Header:** "Jobs". Subtitle: "Open roles at the companies we found, the ones closest to what you look for first."
- **Counts line** (live): "{x} close · {y} related · at {n} companies · checked {date}", "Counting…", or nothing when there are none.
- **Card:**
  - **Filter bar** (hidden when nothing exists and nothing is filtered):
    - Search "Search by role or company".
    - Chips (group "How close"): **All {n}**, **Close {n}**, **Related {n}**.
    - **× Clear** (ghost, when filtered).
    - Phone: the Filters button.
  - **Table.** Columns: **Role** (always), **Company** (from `md`), **Match** (from `sm`). Each row:
    - The role title as an external link ↗ (or plain text without a URL).
    - "{place} · Remote/On site · {date}", the why line, "From their careers page".
    - When there is no contact: "No contact yet — apply on their page" + **Apply** (secondary, external).
    - When searching: "Looking for someone to write to".
    - On a phone, the company and the match chip move under the title.
    - The company is a logo plus the name (link to the company page).
    - The match chip reads **Close match** (good) or **Related** (primary).
  - **Footer:** "Showing {x} of {total}" + **Show {n} more** (secondary; "Loading…" while it loads).
  - **Error:** a problem box + **Try again** (secondary).
  - **Empty states:**
    - Filtered: "No role or company matches "{q}"" / "No close matches" / "No related roles", with "Try another word, or clear the search." / "Try the other filter, or show all roles." and **Show all roles** (secondary).
    - Read, none close: "No open role is close to what you look for yet", "Roles are read from each company's job board or careers page. We list the ones that match the roles your profile says you want." + **Check the roles in your profile** (secondary, to Settings → Profile).
    - Nothing read yet: "No open roles read yet / Roles appear as companies are researched." + **See your companies** (secondary, to `/leads`) and **Your job search** (ghost, to `/campaigns`).
- **More roles on Work at a Startup** (a card, only when there are Y Combinator companies). Text: "These companies came from the Y Combinator directory and list their roles on YC's jobs board. Open a company's page there to see them." A list of a logo, the company name (link) and **Open on Work at a Startup ↗** (secondary, external) per company.

### Count on first load (50 roles)

- Search plus 3 chips = 4.
- 50 × (title link + company link, with Apply on some) ≈ 100–120.
- Show more = 1.
- Each YC row adds 2.
- **About 105–125.** It is a long link list by design.

### Clutter and confusion notes

- **Two "how close" vocabularies:** the chips say "Close" and "Related", the table chip says "Close match", and the counts line says "12 close · 30 related". Elsewhere a match is a "best match" (a fit above 75), which is a different idea from a role being a "close match".
- **Every row is two links** (the role and the company) plus an optional **Apply**. **Apply** appears only when no contact exists, so most rows have no button and a few do, which makes the table look uneven.
- **The YC section is a second, differently shaped list** of companies at the bottom, with a long explanation of YC's terms.
- **Jobs sits under "Companies" in the sidebar,** while the daily pages sit under "Work".

---

## 8. Cross-screen wording table (scope B)

| Concept | Labels used across these screens |
|---|---|
| Things that stopped and need a person | Failed leads, Failed companies, need a decision, to decide, Stopped, On hold, Needs you, Needs attention (stale), Nothing needs a decision, See why |
| Fit above 75 | hot, Hot, hot lead, Hot leads: what to do, Worth checking, best match, Best matches, Hot only, 🔥 |
| Approve | Approve, Approve with my edit, Check and approve, Start reviewing, Read notes, Read the note, Open |
| Change a draft | Ask for changes, Rewrite with these changes, Change it, Write it again, Rewrite, Edit, Undo my edits |
| Open the company | Open lead, Open the lead, Open company, Open the company, Open, Open →, Open in Leads, Browse leads, the name link |
| Copy a LinkedIn note | Copy note & open, Copy note, Copy & open LinkedIn, Copy, Full message, Open messages, Open the first |
| Start discovery | See discovery, See discovery runs →, Start a run, Start a search, Start search, Search again, Start now, See the search |
| The campaign | Active campaign, Campaigns, Edit brief, brief, ideal customer, Job search, Edit, fit gate, fit check |

---

## 9. The five worst clutter and confusion problems in scope B

1. **One concept, many names, many places: "things that need you".** Today shows the same failures four times ("{N} need a decision" hero link, "Failed leads" section with "to decide" chip, "Failed leads" tile in Behind the scenes, sidebar badge). The destination page is called "Failed leads", although most of what it lists are holds, websites to confirm and credit waits, which are not failures. Onboarding still says "Needs attention". Evidence: `Today.tsx::SellerTodayPage`, `NeedsYou`, `BehindTheScenes`; `Attention.tsx` header; `OwnCompany.tsx::ROW.needs_confirmation`.
2. **Hot leads are spread over three sidebar pages and a strip with overlapping actions.** "LinkedIn ready", "Hot leads: what to do" and the Today strip "LinkedIn ready: hot leads to message" all list the same hot companies. Triage rows only link elsewhere, with a generic **Open**, and its "Send the LinkedIn message" rows go to the lead page, not to LinkedIn ready. Evidence: `nav.ts`, `Triage.tsx::Target`, `Today.tsx::HotLeads`.
3. **Too many equal-weight primary buttons and repeated copy actions.** On LinkedIn ready a seller's person card has three primaries (two "Copy & open LinkedIn" plus "Mark sent on LinkedIn"), and the copy action has four labels across screens. On Failed leads every button defaults to primary through the local `Button` wrapper, so a row can show three primaries next to a primary section action and a primary header action. Evidence: `LinkedInDraft.tsx::Copyable` (`quiet || say(false, true)`), `Attention.tsx::Button`.
4. **Changing a draft has four mechanisms with clashing names, and the seller's Review shows all of them all the time.** Hand edit, "Ask for changes → Rewrite with these changes", "Write it again" (re-queues to the next run and ends this review), and, on LinkedIn, "Rewrite" (writes now). The seller reader permanently shows the 5-chip, textarea and button rewrite panel plus vendor provenance, the opens-with banner, word and grade counts, footer text and the approve hint around every email. The job seeker version hides most of it, so the two kinds also learn different patterns. Evidence: `Review.tsx::Reader`, `LinkedInDraft.tsx`.
5. **Counts and filters repeated and inconsistent across list pages.** Each list states its size 3–5 times: header chips, "i of n", queue label, status line, tab counts, section chips and sidebar badge. The filters for the same facets differ by page: fit 40–90 versus 60–90; country as a select versus a free-text box; two mutually exclusive email chips; Failed leads tabs and filters kept in component state and not in the URL, while LinkedIn ready's are in the URL. Evidence: `LinkedIn.tsx` header and FilterBar, `Attention.tsx` Tabs and FilterBar, `router.tsx` (no search for `/attention` or `/triage`).
