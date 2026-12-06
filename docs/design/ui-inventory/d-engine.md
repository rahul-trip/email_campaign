# Scope D: finding companies, running and configuring

This part covers the screens where a person adds companies, starts and watches discovery runs, sets up what to look for (Campaigns or Job search), reads reports, manages policies and privacy, and changes settings. The code in `web3/src` is the source for everything below; the operator manual was used only to understand what each screen is for.

**Conventions**
- "Seller" is a workspace of kind `seller`, and "seeker" is a workspace of kind `job_seeker`. When a label differs, it is written as *seller label / seeker label*. The source is `useSay()`/`say(seller, seeker)` in `web3/src/lib/words.ts`.
- **Button styles:** "Primary" is the filled main button (`variant` default). "Secondary" is outlined. "Ghost" has no frame. "Danger" is filled red. "Danger-ghost" is red text with no frame.
- **Seeker guide row** (`web3/src/pages/SeekerGuides.tsx`, `ui/Guide.tsx`) is a one-line strip shown only to job seekers at the top of most pages. It has a status icon (to do, waiting "In progress", done, failed), a progress sentence, an optional progress bar, and an optional small button. Sellers never see it.
- **Collapsible cards** are `Card collapsible`. Inside a `<Sections>` wrapper they act as an **accordion**: opening one card closes the others, and the first card marked `defaultOpen` starts open (`ui/compat.tsx::Sections`).
- **Confirm dialog** (`Confirm`) is a modal with a title, body text, a Cancel button and one confirm button. Its error appears inside the dialog.
- **SaveNote** is the small inline text next to a save button: "Saving…", then the success text ("Saved." unless another text is given), or the error.
- **QueryState** shows a skeleton while data loads (a table, card or row shape) and an error block (`Problem`) if the load fails.
- **Who can act:** a person who is only *viewing* (the alpha superadmin's read-only look into another workspace, `isViewing`) has many action buttons hidden, as noted on each screen.

Sidebar entries in this scope (`web3/src/app/nav.ts`):
- **Leads group:** *Add leads / Add companies* (`/targets`), *Discovery runs* (`/runs`, the same label for both kinds) and *Campaigns / Job search* (`/campaigns`).
- **Workspace group:** *Reports* (`/reports`), *Policies & privacy* (`/compliance`) and *Settings* (`/settings`).

---

## Add leads / Add companies (Targets)

- **Route:** `/w/{slug}/targets`. There are no search params; the tab is local state and is not in the URL.
- **Who sees it:** everyone in the workspace, sellers and seekers alike, with no admin check in the UI.
- **How a person gets here:**
  - the sidebar entry *Add leads / Add companies*;
  - the Setup check button "Add leads / Add companies";
  - the seeker Triage guide button "Add companies".
- **Purpose:** put companies into the engine by hand, one at a time or from a spreadsheet, and confirm websites the engine was not sure about.

**Layout, top to bottom**
1. **Page header.** The title is *Add leads / Add companies*. The subtitle reads: "One company at a time from whatever you know, or a whole spreadsheet. They are researched within 15 minutes, or press Start now after adding." The header has no actions.
2. **Seeker guide (AddGuide).** It shows only to a seeker and only when websites are waiting to be confirmed. It reads "N websites to confirm" and has a secondary button **Confirm websites**, which switches to the third tab.
3. **Waiting-for-credits callout (WaitingRows).** It shows only when `usage.waiting_rows > 0`.
   - It is an attention-tone callout titled "N companies are waiting for AI credits". The body reads "Your AI credits are used up this month. They are saved and become leads / added when credits are back, by themselves or when you press Resume."
   - It has a primary small button **Resume**. After a press, an inline status shows "N added." or "No AI credits yet."
4. **Two-column grid.** The main column holds the tabs, and a side column 320px wide holds a help card. On narrow screens the help card stacks under the tabs.
   - The tabs have the accessible label *Ways to add leads / Ways to add companies*:
     - **Add one company** (the default)
     - **Upload a file**
     - **Websites to confirm (N)**. The count shows only when N > 0.
   - The side card **"What happens to each row"** does not fold. It holds six bullet rules:
     - one piece is enough;
     - a name only uses one web search;
     - the same website is never added twice (notes go to the *existing lead / company you have*);
     - the do-not-contact list always wins;
     - what you type is never overwritten;
     - LinkedIn profiles are never opened.

### Tab: Add one company (QuickAdd)
The card is titled "Add one company", with the subtitle "Fill in whatever you know; one of the first four is enough." It is a two-column form.

| Control | Type | Notes |
|---|---|---|
| Website or domain | text input | placeholder `acme.com` |
| Company name | text input | placeholder `Acme Energy` |
| Known work email | email input | hint "The address is still verified before use." |
| LinkedIn profile URL | text input | hint "Never opened; used only to find the person and company." |
| Person | text input | placeholder "First and last name"; hint: "They are tried first when the email / note is written." |
| Job title | text input | |
| Country | text input | hint "For example GB, US or Germany. Leave blank to have it worked out." |
| Priority | number 1–9 | hint "1 first, 9 last" |
| *Campaign / Job search* | select | "Default" plus each campaign by name |
| *Notes for the copywriter / What to know about them* | textarea, 2 rows | hint with an example ("met at the expo" for a seller, "I use their API at work" for a seeker) |
| Check only, do not save | checkbox | turns the submit button into "Check" |
| **Add company** / **Check** | primary submit | disabled until one of website, company, email or LinkedIn is filled |

**After a submit**
- A real add shows "Added. It is researched within 15 minutes, or now:" followed by a **Start now** secondary button (`StartNow`).
- **StartNow** changes depending on what is running:
  - while a run is already going, it becomes the text "A run is already working; it, or the next one, picks this up.";
  - after a press, it becomes "Started. **Follow it**", where *Follow it* links to `/runs/{id}`.
- The **report table** shows:
  - a "Preview only: nothing has been saved." info callout when the add was a check only;
  - status chips with counts (*Pending, Needs confirmation, Accepted, Merged, Rejected*);
  - a table with the columns **Row · Result · Website · Note**.
- Errors appear in a Problem block.

**Counts on first load:** 9 inputs, 1 checkbox and 1 button.

### Tab: Upload a file (UploadFile)
The card is titled "Upload a CSV or Excel file". Its subtitle lists the loose column names (Company, Website, Email, Person, Title, LinkedIn, Country, Notes, Priority) and gives the 2 MB limit.

- **Drop zone.** It is a large dashed label that wraps a hidden file input (aria "Targets file", `.csv,.xlsx`).
  - It reads "Choose a .csv or .xlsx file" and "Nothing is saved until you import after the preview."
  - Once a file is chosen, it shows the file name and its size in KB.
- **Campaign / Job search** select ("Default" plus each campaign).
- **1. Preview** (secondary). It is disabled with no file.
- **2. Import** (primary, upload icon). It is disabled until the same file has been previewed.
- **After import:** a good-tone callout reads "Imported. The accepted rows are researched within 15 minutes, or now:" followed by the **Start now** button. Then the same report table as above.
- **Counts:** 1 file picker, 1 select and 2 buttons.

### Tab: Websites to confirm
The card is titled "Websites to confirm", with the subtitle "Added by name, and the website found is not certain (below 80% sure). Confirm it or give the right one."

- **Empty state:** a green tick and "Nothing is waiting for confirmation."
- **Each row (ConfirmRow, shared with Failed leads in `pages/Attention.tsx`)** shows:
  - the typed values joined with "·", or "A row without details" when there are none;
  - "Best guess *domain*, N% sure" or "No website found", plus the reason;
  - a text input, with the placeholder "Or type the right website" or "Company website";
  - a primary small button whose label changes: **Yes, {domain}**, then **Use this website** once something is typed, or **Confirm**.
- The same component is also on the Failed leads page, so a person can confirm a website from two places.

### Clutter and confusion notes
- **Three names for one action.** The page is "Add leads" in the sidebar, but the button is "Add company" and the help card says "existing lead". For a seller, "lead" and "company" are used for the same thing on one screen.
- **The 15-minute message is repeated.** It appears in the header subtitle, again after adding, and again after importing. The same Start now button appears in two places, and the Runs page has its own "Start a run now".
- **Quick add shows nine fields** when one is enough. Priority, Country, Campaign, Job title and Notes are rarely needed and could fold under "More details".
- **The Campaign select defaults to "Default"**, yet the product allows only one active campaign at a time (uq_campaigns_one_active). A person may wonder what "Default" means.
- **"Check only, do not save" (quick add) and "1. Preview / 2. Import" (upload) are the same idea** with two different patterns.
- **Websites to confirm lives in three places.** It is a tab here, a seeker guide button here, and rows on the Failed leads page.
- **The help card holds six rules of policy text** that are always visible. That suits first use, but it is noise on every later visit.
- **The tab is not in the URL,** so a link (for example from the seeker guide) cannot open "Websites to confirm" directly.

---

## Discovery runs (Runs)

- **Route:** `/w/{slug}/runs`.
- **Who sees it:** everyone in the workspace, sellers and seekers alike. Only admins see the engine switch.
- **How a person gets here:**
  - the sidebar entry *Discovery runs*;
  - seeker guide buttons "See the search" and "Start a search" on many pages;
  - the Run detail breadcrumb.
- **Purpose:** see past and current runs, start a run by hand, stop or start the workspace's automatic work, and see whether automatic discovery is on.

**Layout, top to bottom**
1. **Page header.** The title is "Discovery runs". The subtitle differs by kind:
   - seller: "A run moves every company that is due as far as it can go, step by step, and records what it spent.";
   - seeker: "Each search adds companies that fit."

   The header actions are:
   - **Engine switch** (admins only, secondary). It shows either **Start the engine** or **Stop the engine**.
     - *Start the engine* is disabled, with the tooltip "Outbound's staff stopped it; contact support", when staff stopped the engine.
     - *Stop the engine* opens the Confirm dialog "Stop the engine?" (see below).
   - **Start a run now** (primary, play icon). It opens the Start a run drawer.
2. **Seeker guide (RunsGuide).** The text depends on the state: "A run starts soon", the live phase label, "A run is working", "The last run stopped early" (failed), "N companies added this week", or "No run yet". It has no button.
3. **Engine-stopped callout (EngineStopped).** It is attention-tone.
   - The title is "The engine is stopped", or "Outbound's staff stopped the engine".
   - The body reads "Nothing moves by itself since {time}: no research, writing, retries or discovery. A run you start here still runs, and opt-outs and bounces are still handled."
4. **Live run panel (LiveRun).** It shows only while a run is queued or running.
   - **The left card shows:**
     - a status badge (*Queued/Running*) and the mode name;
     - the heading "Waiting for the worker to pick this run up" or "A run is working right now";
     - "Started {ago}";
     - a danger-ghost button **Cancel run**;
     - a progress box with "Step X of 6: {stage}" (or the discovery phase text "…: companies appear on the run's page as they are checked", or "Not started yet") and a percentage;
     - a progress bar;
     - six stage pills: *Research, Fit check, Find people, Find emails / Find work addresses, Write emails / Write notes, Save drafts*. Each pill is green with a tick once done;
     - a footer line with what has finished, and "AI credits so far: N".
   - **The right aside** has a chip "While it runs", then:
     - the heading "N emails/notes are waiting for you" or "Nothing is waiting for you yet";
     - a hint;
     - when N > 0, a full-width primary link **Start reviewing →** (to `/review`).
5. **Week stats (RunStats).** These are five stat tiles, shown when there is at least one run:
   - Runs this week (hint "N failed" or "none failed");
   - Steps completed;
   - *New leads found / Companies added* (hint "N were already yours");
   - Held or stopped (hint "see Failed leads / Failed companies" or "nothing stuck");
   - AI credits this week (hint "N per step completed" or "no paid calls").
6. **Automatic discovery line (AutoDiscoveryLine).** This is an info callout, or an attention one when paused. Its text is one of:
   - "Automatic discovery is on, about every N hours. Next search around HH:MM." or "…The next search starts on the next pass.";
   - "…is switched off (Settings, Limits).";
   - "…waits: the engine is stopped.";
   - "…waits for an active campaign that says who it is after." / "…waits for an active job search.";
   - "…is paused: no discovery credits are left.";
   - "A run is in progress; the next search waits for it.";
   - "…waits a few hours after a search you started…";
   - "…is paused: Review holds / Notes ready holds N drafts/notes. It resumes below M.";
   - "…waits while the leads/companies already found are being worked on."
7. **Worker warning.** This error callout shows only if a run has been queued for more than 45 seconds. It is titled "Nothing is picking up queued runs" and reads "The worker is probably not running. Start it in a terminal with `uv run outbound worker`."
8. **Card "Recent runs"** (not collapsible).
   - **Empty state:** the title "No runs yet" and a seller or seeker text, with a **Start your first run** button. This is the StartNow secondary button, which starts a *manual* run directly and does not open the drawer.
   - **Desktop table columns:**
     - **Started:** a link with "{ago}", a "New" chip on a run just started, the mode name, and for a seeker the places, "In A, B";
     - **State:** a badge (*Queued, Running, Succeeded, Failed, Cancelled*);
     - **What it did:** RunSummary, made of:
       - a progress line and bar while the run is live;
       - coloured chips: "N moved on", "N held", "N failed", "N will retry", "N waiting for credits";
       - or the text "Cancelled before it moved anything." / "Nothing was due, so nothing moved." / "Nothing recorded.";
       - plus the discovery line;
     - **Took** (a duration, or "not started");
     - **AI credits**;
     - **Actions:** a danger-ghost **Cancel** while the run is live, and a ghost **Open**.
   - **Phone:** each run is a card with a date link, a badge, a meta line, the summary, an optional **Cancel** and an **Open** (secondary).
9. **Toast after starting.** It reads "Run started. We'll show what it finds here as it goes." and has an action **Cancel run**.

### Drawer: Start a discovery run (StartRunDrawer)
It is a slide-over drawer titled "Start a discovery run".
- **Subtitle:** "Looks for companies that fit "{campaign}"", or "No campaign is active: only the leads you added can move." / "No job search is active: only the companies you added can move."
- **Section "What to run"** has three radio cards:

| Value | Seller label | Seeker label | Hint |
|---|---|---|---|
| manual (default) | Only the leads I added | Only the companies I added | Moves the companies you added as far as each can go. |
| discovery | Discover new companies | Find new companies | Searches the web for companies matching the campaign's ideal customer / your job search… |
| mixed | My leads and discovery | Mine and new ones | Both of the above in one run. |

- **When the mode is not manual,** these sections appear:
  - **"Where to look"** (seekers only, RunPlaces).
    - The help text reads "Pick places to search only there this time. Your job search keeps all of them." or "Add a place to search only there this time…".
    - It shows filter chips: **Everywhere in your job search** (the default) and one chip per place in the job search, with a pin icon except for Remote. Places typed in earlier are listed too.
    - It has a text input, "Another place, such as Germany or London" (max 80 characters), and a secondary **+ Add** button. Up to 8 places can be chosen.
  - **"How many companies to find."** This is a segmented control with **10 / 25 / 50** (default 25). The note reads "Up to 50 a run. Only companies that pass your brief become leads. / Only companies that fit your job search are added."
  - **"Where it will look / Sources it will ask"**, labelled "chosen for your brief / for your job search". It is a read-only list of sources:
    - the sources are *YC directory, Tech.eu, Open roles (web search), HN Who is hiring, Company job boards, Companies House, Exa, Web lists*;
    - each has a chip "{N}% pass · 90 days" or "new";
    - each has a bar for its share; a skipped source is greyed out with "Skipped: {why}".
    - Under the list: "A source whose key is not set is skipped when the run starts. To sharpen what it finds, *edit the brief in Campaigns / edit your job search*" (a link to `/campaigns`).
- **Toggle (only if the plan has `directory_bypass`).** The label is "Find emails with the vendors, not the shared directory" / "Find addresses with the search services, not the shared directory". The hint mentions AI credits.
- **Footnote:** "A run works on up to 50 leads/companies at each step. Budget per lead/company: {N credits | no limit}; a lead that reaches it uses no more AI credits."
- **Footer:**
  - when searching, an estimate box: "≈ 25 companies named · about N likely fits (from your X% recent pass rate) · a discovery credit only for each fit" (seeker: "nothing is charged for companies that do not fit");
  - "A run is already queued or running; this one waits for it." when the workspace is busy;
  - a Problem block for errors;
  - **Cancel** (ghost) and **Start run** (primary).
- **Counts:**
  - manual mode: 3 radios and 2 buttons;
  - discovery mode for a seller: about 8 controls, plus the source list;
  - discovery mode for a seeker: about 10 to 14 controls.

### Dialog: Stop the engine?
- **Body:** "Nothing moves by itself until you start it again: no research, writing, retries or discovery. A run you start here still runs, and approved emails/notes reach your mailbox on the next run. Opt-outs and bounces are still handled."
- **Buttons:** Cancel and **Stop the engine** (confirm).

**Counts on first load (a seller with past runs and no live run):**
- 2 header buttons for an admin, or 1 for a member;
- 5 stat tiles and 1 callout;
- per table row: a date link and an Open link, about 2 per row, so 20 or more links for 10 runs.

### Clutter and confusion notes
- **The title says "Discovery runs", but most runs are not discovery.** The default mode is "Only the leads I added", which discovers nothing. The run page and its breadcrumb call it "Run" and "Runs", and the seeker guide calls it a "search" ("Start a search", "See the search"). That makes three names for one thing: run, discovery run and search.
- **Three ways to start a run, with different behaviour:**
  - **Start a run now** opens the drawer;
  - **Start your first run** and **Start now** (from Targets and the after-add messages) start a *manual* run at once, with no drawer;
  - the seeker guide's **Start a search** only links here.

  The empty state's button skips the very choice the drawer exists for.
- **"Engine" and "run" overlap.** The header puts "Stop the engine" and "Start a run now" side by side, with no explanation that the engine is automatic work while a run is manual. The automatic discovery callout repeats engine state, and the EngineStopped callout says it a third time.
- **Many status lines stack above the list:** seeker guide, engine callout, live run panel, five stat tiles, the auto-discovery callout and the worker callout. Up to six blocks can sit above "Recent runs".
- **The worker warning shows developer jargon** to end users: "Start it in a terminal with `uv run outbound worker`". It is meaningless in a hosted SaaS.
- **Cancel appears twice per live run:** "Cancel run" in the live panel and "Cancel" in the table row. A third copy is in the toast action.
- **Jargon in the drawer:**
  - "pass rate", "90 days" and "Asked for N× the usual amount" (a tooltip);
  - "discovery credit" versus "AI credits", two currencies named on one screen;
  - "shared directory" and "vendors";
  - "Budget per lead" is defined in Settings → Limits.
- **The table rows show two links to the same place:** the date link and the Open button.
- **The stat "Held or stopped" leads to the page called "Failed leads".** That is two names for the same bucket.

---

## Run detail

- **Route:** `/w/{slug}/runs/{runId}`.
- **Who sees it:** everyone, sellers and seekers.
- **How a person gets here:** a row link on Runs; the StartNow "Follow it" link.
- **Purpose:** what one run was asked to do, what each step did, the companies discovery found, the credits it used per vendor, and every lead it touched.

**Layout, top to bottom (wrapped in `Sections`, so the collapsible cards act as an accordion)**
1. **Breadcrumb** "Runs / Run from {ago}". The title is "**Run**".
   - The subtitle row holds a status badge, the phase label, "Started {time}", "Finished {time}", "Used N credits" and the raw run id in monospace.
2. **Seeker guide (RunGuide).** The text is one of "Waiting to start", "N companies checked so far", "This run stopped early" with **Start another**, or "N companies added" / "N steps done".
   - When it has a button, it is **Read notes** (when notes are waiting) or **See companies** (secondary).
3. **Five stat tiles:**
   - Took;
   - Steps completed (hint "N new leads found" / "N companies added");
   - Held;
   - Could not continue (hint "normal: no person or address found, or a step to try again");
   - AI credits (hint "N leads reached, M researched").
4. **Charge explanation paragraph:** "A lead costs 10 credits once it reaches an email or LinkedIn message, 4 if it was researched… *see where your credits went*". The link goes to Settings → Plan.
5. **Callouts, each conditional:**
   - "This run failed" (error);
   - "N steps could not continue": an info callout explaining that this is normal;
   - a live discovery phase callout ("Each source's companies are checked against your brief/job search as they arrive…");
   - "Discovery", a good or attention callout with the discovery line, **sellers only**.
6. **Card "Step by step"** (not collapsible).
   - **Subtitle:** for a seller, "Asked for: {param words} · …" or "Every step, over all the work that was due."; for a seeker, "How far each step moved the companies."
   - **Table:** "Step" plus outcome columns: moved on, held, failed, and only when present *waiting for credits, will retry, suppressed / do not contact, skipped*.
   - **Empty text:** "No step has finished yet." / "Nothing was due, so no step had anything to do."
   - **Live note:** "This run is still going; the numbers and the list below fill in as it works."
7. **Card "Where it looked."** It is collapsible and opens by default, and shows only when there were searches.
   - The subtitle explains: directories first, then list pages; never the same page twice.
   - **Each item shows:** the source name, the query, the angle and "N found", plus external links to the pages read.
8. **Card "Companies it found."** It is collapsible, opens by default only while the run is live, and shows only when there are candidates.
   - The subtitle says "…Add one the screening left out with Make a lead." (seller) or "…with Add company." (seeker).
   - **Table columns:**
     - **Company:** the name (a link when it became a lead), the domain, and 2 lines of evidence;
     - **Found in:** the sources and up to 2 source links;
     - **Fit:** the score;
     - **Decision:** a badge with one of *Added as a lead, Fits, waiting for the next run, Fits, no website yet, A lead already, Does not fit, Not judged yet, checked again next run*, plus the reason and "Lead now: {status}, fit N after research";
     - **Action:** a website input (only when there is no domain) and a secondary button **Make a lead / Add company**, hidden when the company was accepted or was already a lead.
9. **Card "AI credits it used, by vendor / by service."** It is collapsible and closed.
   - **Table columns:** Vendor/Service · For · Calls · Found · Nothing · Reused · Errors (with "+N blocked") · Avg time · AI credits, then a Total row.
   - **Empty text:** "No vendor was called in this run."
10. **Card "Leads this run touched / Companies this run worked on"** (not collapsible).
    - **Columns:**
      - **Lead/Company:** a link and the domain;
      - **Result:** a chip with *Moved on, Held, Could not continue, Will retry*;
      - **What happened:** a list of "from → to" status steps with detail, or "put off";
      - **Now:** a status badge and a ghost link **Journey**.
    - **Empty state:** "Nothing yet" / "No lead changed", each with an explanation.

**Counts:** about 1 breadcrumb link and 1 credits link, plus 2 links per lead row (the name and Journey), plus 1 button per unpromoted candidate. A discovery run with 50 candidates and 20 leads shows 70 or more interactive items.

### Clutter and confusion notes
- **The raw run id (a UUID) is in the header subtitle.** This is developer data that a person never needs.
- **"Could not continue", "failed" and "Held or stopped" name overlapping things.** The tiles say "Could not continue". The step table column says "failed", shown in red. The Runs page stat says "Held or stopped". The calm "this is normal" callout then contradicts the red column.
- **There are two credit explanations,** the charge paragraph here and the Plan tab paragraph, and the vendor table uses a third view.
- **The vendor table has 9 columns** (Found / Nothing / Reused / Errors / Avg time): engineering telemetry on a customer page. It repeats the Reports page's "AI credits per vendor".
- **The "Journey" link goes to an old address** (`/leads/$id/journey`), which redirects to the lead page's Journey tab. The lead name link in the same row goes to the lead page too, so there are two links to almost the same place.
- **The promote button reads "Make a lead"** while the page and nav say "Add leads", and the subtitle says "Make a lead". The seeker wording says "Add company".
- **The "Discovery" callout duplicates the discovery line** already shown in the Runs table and the live panel.
- **In the accordion, opening the vendor card closes "Where it looked" and "Companies it found",** which may surprise people who compare them.

---

## Campaigns (seller) / Job search (seeker)

- **Route:** `/w/{slug}/campaigns`.
- **Who sees it:** everyone. There is no admin check in the UI; the server enforces permissions. The page renders completely differently for the two kinds:
  - seller: `CampaignsPage` with a `CampaignForm` and a `BriefCard` per campaign;
  - seeker: a `JobSearchCard` (`SeekerJobSearch.tsx`) per job search.
- **How a person gets here:**
  - the sidebar entry *Campaigns / Job search*;
  - the Setup check "Open campaigns / Open job search";
  - the Settings Setup "Elsewhere" link;
  - the Runs drawer link "edit the brief in Campaigns";
  - the onboarding BriefSummary link "Edit the full brief";
  - the campaign gate (outside this scope).
- **Purpose:** say who to reach (job titles), what a good customer or company looks like (the ideal customer and the brief), the minimum fit score, and which campaign is active.

**Header**
- The title is *Campaigns / Job search*.
- **Subtitle (seller):** "Who you want to reach and what makes a good customer. Research, ranking and the fit score all read this."
- **Subtitle (seeker):** "Which companies, and who to write to."
- **Action:** **+ New campaign / + New job search**. It is primary for a seller and secondary for a seeker, and it hides while the new form is open.

**Seeker guide (JobSearchGuide):** "No job search is on" (failed state) or "No job search yet". It shows only when nothing is active.

**"New campaign" card** (shown after the header button is pressed)
- The subtitle reads "It starts paused when another campaign is active; switch it on when it is ready."
- It contains the CampaignForm (below) with a **Cancel** button.

**Empty state:** a megaphone icon, "No campaign yet / No job search yet", one explaining line, and the primary button **Create a campaign / Create a job search**.

### Seller: one collapsible card per campaign (in an accordion)
- **Title:** the campaign name plus a pill, *Active* (green) or *Paused*. The subtitle reads "Minimum fit N · N job titles".
- **Open by default:** only the active campaign, or the first one.
- **Card action (CampaignSwitch):**
  - an active campaign shows **Pause** (secondary small);
  - a paused one shows **Switch on** (primary small). If another campaign is active, this opens the dialog "Switch on {name}?" (body: "{active} is paused. Its leads wait where they are, and lose nothing… Discovery, new leads and runs follow {name}.") with a confirm button **Switch on**.
- An attention callout **"Check the job titles"** lists `title_warnings` when there are any.
- **CampaignForm** (two columns):
  - **Suggest from my profile** (secondary, sparkles). It fills only blank fields. The status text is "Suggested. Check it and change what is wrong; nothing is saved until you press the button below.", or a reason such as "Confirm your company profile first…" or "No suggestion could be written just now…".
  - **Name** (text).
  - **Minimum fit score: N.** This is a range slider plus a number input (0–100), with the hint "Discovered companies below this are disqualified. Companies you add by hand skip this check." It is hidden in "essentials" (onboarding) mode.
  - **Wanted job titles** (textarea, placeholder "Head of Trading / COO"). The hint reads "One per line, best first. People found are ranked against these."
  - **Research questions** (textarea). The hint reads "Up to 3, one per line…" and becomes "At most 3 questions." when there are more.
  - **Ideal customer** (textarea, full width). The hint mentions fit score and discovery.
  - **Follow-up days** (text, monospace, default "0, 3, 8"). The hint reads "Business days after the first email, comma separated. Stored now; follow-ups arrive in a later phase." It shows for sellers only and is not in essentials mode.
  - **Save campaign** (primary). It is disabled when the name is empty or there are more than 3 questions. The SaveNote reads "Campaign saved."
- **Brief card "Who we look for"** (a separate collapsible card under each campaign, in its own Sections; open by default when the campaign is active).
  - The subtitle reads "Discovery searches from this, drops companies that do not fit it, and research checks each lead against it."
  - **Action:** **Draft from the campaign** when there is no brief, otherwise **Draft again** (secondary, sparkles).
  - **When there is no brief:** "Not drafted yet. Draft it from the ideal customer above and your sender profile, then check it; the first discovery run drafts it if you have not."
  - **When there is a brief:**
    - an attention callout "This brief is thin, so leads are judged loosely" listing the gaps;
    - fields:
      - **In short** (textarea);
      - **Kind of company:** a segmented control with *Any / Start-ups / Small and mid-sized / Enterprises / Public sector*, hinted "Start-ups also search start-up directories such as Y Combinator.";
      - **Must have:** a textarea, with the hint "Add (3) after one that is essential, (2) after one that matters…";
      - nine list textareas: *What they do (keywords), Kinds of company, Where, Rule out, Signs they may buy now, Where such companies are listed, Funding stages, UK SIC codes, Example customers*, each with a hint;
      - **Size** (text, placeholder "10-200 employees");
      - **Founded after** (number);
    - **Save brief** (primary). The SaveNote reads "Brief saved."
  - After a draft: "Brief drafted. Check it, then save any change."

**Counts for one seller campaign with both cards open:** about 3 buttons and 7 inputs in the campaign form, then 1 button, 1 segmented control (5 options) and 14 inputs in the brief. That is about 27 controls per campaign, with 2 Save buttons.

### Seeker: JobSearchCard per job search (the active one first)
- **Summary card**
  - **Header:** the job-search name, an *Active/Paused* chip, a ghost **Draft again / Draft it** (sparkles, tooltip "Written again from your answers", disabled while there are unsaved changes) and **Pause** or **Switch on** (the same confirm dialog as the seller's, with "companies").
  - **Body:**
    - the summary text;
    - an attention callout "Make this clearer" that combines title warnings and brief gaps;
    - a definition list of six groups:
      - *Who to write to*;
      - *Must have*;
      - *Good signs*;
      - *Leave out*;
      - *Where*, with an extra **Remote roles** checkbox;
      - *Kinds of company*.

      Each group shows its items as chips, or "Any", with a ghost **pencil** button (aria "Edit {label}"). That button turns into **Close** and reveals a textarea with a hint.
    - Under the list is the **Company size** picker (`ui/CompanySize.tsx`: size classes, outside this scope's files).
- **Section "Advanced"** (folds, closed by default). Its summary reads "Minimum fit N". It holds:
  - Name;
  - Minimum fit score (number), hinted "Companies below it are left out, except those you add.";
  - In short;
  - In your own words (this is the ideal customer text);
  - Research questions;
  - Size and age (Size, Founded after);
  - Kind of company (segmented, 5 options);
  - four more list textareas: *What they do, Where such companies are listed, Funding stages, Example companies*.
- **Sticky save bar** (only when something changed): "Not saved yet.", the SaveNote, a ghost **Undo** and a primary **Save**.
- **Counts on first load:** about 3 header buttons, 6 pencil buttons, 1 checkbox and the size picker (several chips). Advanced holds 12 more fields.

### Clutter and confusion notes
- **Two save buttons per seller campaign**, "Save campaign" and "Save brief", for what the person sees as one thing. The "Ideal customer" textarea and the brief's "In short" overlap. The seeker version hides that as "In your own words" beside "In short", which is still two summary boxes.
- **Two AI buttons with different names:** "Suggest from my profile" (form) and "Draft from the campaign / Draft again" (brief). For a seeker it is "Draft it / Draft again".
- **The seller brief is long.** It has 14 inputs, including jargon ("UK SIC codes", "Funding stages", "Where such companies are listed", "keywords"), all visible as soon as the card opens.
- **"Follow-up days" is a dead field.** Its own hint says it is "Stored now; follow-ups arrive in a later phase."
- **Minimum fit is set twice in the seller UI,** with a slider and a number box for the same value.
- **Two cards per campaign stack in two separate accordions.** Opening another campaign closes the first campaign card, but its brief card stays open, because the brief has its own Sections.
- **The seller's "New campaign" is primary even though only one campaign can be active.** Most workspaces never need a second campaign.
- **The page has two very different layouts for the same data** (seller: forms; seeker: chips with pencils and Advanced). A redesign could unify on the seeker pattern.
- **"Pause" / "Switch on" here is a different on/off from the "engine" on Runs.** The page does not explain how they relate.

---

## Reports

- **Route:** `/w/{slug}/reports`.
- **Who sees it:** everyone, sellers and seekers.
- **How a person gets here:** the sidebar entry Reports.
- **Purpose:** how good the writing is, what AI credits were used and on what, where leads are held, the discovery funnel, which sources produce good leads, and for seekers what came of their contacts.

**Layout (wrapped in `Sections`)**
1. **Header.**
   - The title is "Reports".
   - **Subtitle (seller):** "Are the emails good enough to send unedited, and does each prospect stay within its AI-credit budget?"
   - **Subtitle (seeker):** "How good the notes are as first written, and what each company used in AI credits."
   - **Action:** a segmented control **7 days / 30 days / 90 days / 1 year** (default 30), aria "Period for AI credits". It changes only the cost stats, the funnel and the vendor cards.
2. **Seeker guide (ReportsGuide):**
   - "No note written yet" with **Start a search**, or the waiting state;
   - "N notes written" with **Read notes** when notes are waiting.
3. **Card "What came of it"** (seekers only).
   - The header action shows "N companies contacted".
   - **When nothing has been contacted:** "No company contacted yet. Send a note or a LinkedIn message, then tap what came of it on the company's page." with a secondary **Open companies** link.
   - **Otherwise:** five clickable rows with counts and bars (each outcome label, then "Still waiting"). Each row links to `/leads?outcome=…`.
4. **Label "Quality, since the start"**, then four stat tiles:
   - Sent without an edit, as a % ("N of M sent · target 80%"), good or attention tone;
   - Flagged by the checks, as a %;
   - *Catch-all addresses / Servers that accept every address*, as a %;
   - Companies ("N emails/notes written").
5. **Card "Writing quality"** (WritingQualityCard).
   - The header action reads "Last 30 days".
   - **Rows:** "First try: N of M drafts" with a % bar, and "Needed your tick: N of M" with a % bar.
   - **Notes:**
     - "Drafts written before this was tracked aren't counted.";
     - the empty text "No drafts written in the last 30 days.";
     - when some were flagged, a link "Check the flagged drafts/notes in Emails ready/Notes ready".
6. **Label "AI credits, last N days"**, then four stat tiles:
   - Total ("N paid calls");
   - *Per prospect / Per company* ("Budget N" or "No budget set");
   - *Prospects / Companies worked on*;
   - Answered from cache, as a % ("N calls reused, using no credits").
7. **A two-column grid of cards:**
   - **"AI credits by vendor / by service."** It shows the BudgetMeter ("Average per lead against the budget", "N% used"; only when a budget is set) and ProviderBars (per vendor: "N calls · N credits (N%)" with a bar). The empty text is "No vendor calls recorded yet."
   - **"Where leads are held / Where companies are held."**
     - **Seller subtitle:** "Many catch-all holds mean slow or costly addresses; many company-type holds mean a Companies House key would help."
     - **List:** the hold reasons with counts and bars. The empty text is "No lead is held."
   - **"AI credits per vendor / per service."** It is collapsible and opens by default, and spans the full width.
     - **Table columns:** Vendor · Calls · AI credits · Average per call · Share.
     - **Footer:** outcome chips with counts (*Hit, Miss, Error, Cache hit, free, Blocked by cap*).
   - **"From a company found to a draft"** (full width). It has three columns:
     - "Companies named: N", with "X% read by the model · Y% became leads" and the verdict counts;
     - "Leads added: N", with "Where they are now";
     - "Vendors that failed": "N of M (X%)", red at 25% or more.

     Its empty text is "Nothing in this period yet."
   - **"Where good leads come from / Where good matches come from"** (full width).
     - **Table columns:** Source · Companies named · Became leads/Added · Passed the fit check · Of those named.
     - The empty text is "Nothing yet: this fills in once discovery has run."

**Counts:** 1 segmented control (4 options). The rest is read-only apart from 1 link (flagged drafts) and the seeker outcome links (5 links plus 1 button).

### Clutter and confusion notes
- **Four separate credit or vendor views on one page:**
  - the "AI credits" stat tiles;
  - "AI credits by vendor" (bars);
  - "AI credits per vendor" (a table with the same data plus outcome chips);
  - the "Vendors that failed" column in the funnel.

  The bars card and the table card show the same numbers twice.
- **Mixed time periods without clear marking.** "Quality, since the start", "Writing quality: last 30 days" (fixed), "Where good leads come from: last 90 days" (fixed), and the rest follow the selector. The selector's aria label is "Period for AI credits", yet it also changes the funnel.
- **Seller jargon:** "Catch-all addresses", "cache", "Hit/Miss", "Blocked by cap", "paid calls", "prospects" (a word used only here), "read by the model", and "a Companies House key would help". The last is an admin or staff concern, shown to customers.
- **"Prospect", "lead" and "company" are all used on the same page** for the same thing.
- **The "Flagged by the checks" tile and the "Needed your tick" row measure almost the same thing,** over different periods and under different names.
- **"Sent without an edit" carries a "target 80%"** that is an internal phase-gate metric (the Phase 2 gate), not a customer goal.

---

## Policies and privacy (Compliance)

- **Route:** `/w/{slug}/compliance`. The tab is local state and is not in the URL.
- **Who sees it:** everyone. There is no admin check in the UI.
- **How a person gets here:**
  - the sidebar entry *Policies & privacy*;
  - the Setup check "Open policies";
  - the Settings Setup "Elsewhere" link.
- **Purpose:** per-country sending rules and footers, the do-not-contact list, and erasing a person on request. For seekers it also covers what their public proof pages show.

**Layout**
1. **Header.** The title is "**Policies and privacy**", which differs from the sidebar's "Policies & privacy".
   - **Subtitle:** seller: "Where cold email is allowed and with what footer, who must never be contacted, and erasure on request."
   - **Subtitle (seeker, country rules off):** "Who is never contacted, and what your pages show."
   - **Subtitle (seeker, rules on):** the seller sentence with "a first note".
2. **Seeker guide (PrivacyGuide):** "N on the do-not-contact list" or "Nobody is on your do-not-contact list", with a secondary **Open the list** that switches to that tab.
3. **Card "Your proof-of-work pages"** (seekers only). It holds five bullets: what a page shows; that it goes live only on approval; no search-engine listing; no cookies; and how to take it down, with a link to **Companies** and the words "press **Take it down**".
4. **Tabs** (label "Policies and privacy"):
   - **Country rules** (globe icon);
   - **Do not contact (N)**;
   - **Forget a person**.

### Tab: Country rules
- **Card RulesSwitch.** Its tone is attention when switched off.
  - **Title:** "Country rules are on", "Country rules are off" (seeker), "Country rules are not used" (off by staff) or "Country rules are switched off".
  - **Subtitle:** long, with four variants that cover the footer, the do-not-contact list and Settings → Limits.
  - **Buttons:**
    - **Switch country rules off…** (danger-ghost, shown when on). It opens a confirm dialog.
    - **Switch country rules back on** (primary, shown when off by the workspace). It is hidden when staff turned the rules off.
    - **Release leads / companies the rules no longer hold** (secondary). For seekers it shows only when something is held. It reports "N leads went on."
  - **Dialog "Switch country rules off for the whole workspace?":** two paragraphs about responsibility, with a confirm button **Switch off**.
- **Policies card "Country rules."** For a seeker with rules off, this is wrapped in a folded Section titled "Country rules (not used)" with the summary "Nothing here applies while country rules are off."
  - **Subtitle:** "Working defaults, not legal advice. Have them reviewed and record who did before automatic sending. A change to the rule, the companies-only box or the footer saves a new version, and each decision records the version it used."
  - **Header actions:** a country code input (2 letters, placeholder "FR"), a rule select (*Allow / Allow with footer / Consent required / Block*, default Block) and **+ Add country** (secondary small). That button is disabled unless the code has 2 letters and is not already listed.
  - **Table** (each row is a block on a phone). Its columns are Country · Rule · Footer template · Reviewed by · Save. Per row:
    - a coloured Rule select (4 options);
    - a checkbox **Incorporated companies only**;
    - a fieldset "Only addresses from (none ticked: any)" with 5 checkboxes: *Given by you, Published by them, A business directory, Guessed from the company's format, A referral*;
    - a footer template textarea (monospace; placeholder "Footer text with {fields}" or "Not used while blocked");
    - a "Who checked this?" input and "version N";
    - **Save**, which is primary when changed and disabled otherwise. The SaveNote reads "Saved as a new version." or "Reviewer saved.";
    - **Remove** (danger-ghost). It opens a confirm dialog, "Remove the rule for XX?", with a confirm button **Remove**.
  - **Empty state:** "No country rules yet. Countries without a rule are held until one is added…"
  - **Footnote:** the footer field names `{sender_legal_name}`, `{postal_address}`, `{registration_details}`, `{contact_info}` and `{data_source}`, plus what happens to countries without a rule.
  - **Counts:** per country, 1 select, 6 checkboxes, 1 textarea, 1 input and 2 buttons, which is 11 controls. With 6 default countries that is about 66 controls, plus 3 in the header.

### Tab: Do not contact
- **The left card "Do not contact"** has the subtitle "Anything on this list is never added and never emailed. Entries cannot be removed."
  - **Table columns:** Kind (Address/Domain) · Fingerprint ("abc…") · Reason · Added.
  - **Empty state:** "Nobody is on the list yet. Add an address or domain above to stop all contact with it…" The form is actually to the right or below, not above.
- **The right card "Add to the list"** has:
  - a **Kind** select (*One address / A whole domain*);
  - an **Address/Domain** input;
  - **Add** (primary, ban icon), disabled until the value is valid;
  - a note: "The value is kept only as a one-way fingerprint. A fingerprint of a guessable address can still be tested, so treat the list as sensitive."
- **Dialog "Never contact {value}?":** "It cannot be removed from the list afterwards.", with a confirm button **Add to the list**.

### Tab: Forget a person
- **Card "Forget a person"** has the subtitle "For someone who asks to be erased." It contains:
  - three bullets on what happens;
  - an **Email address** input;
  - **Forget this address…** (danger, filled red), disabled until the value is a valid email.
- **Result callout:** "Done." or "That address was not in the system, but it is now on the do-not-contact list.", plus the counts cancelled and deleted, and a hand-delete warning if drafts were left.
- **Dialog "Erase {email}?":** "…This cannot be undone.", with a confirm button **Forget permanently**.

### Clutter and confusion notes
- **Country rules default to off for every workspace** (decision 47; platform switch). Yet the tab opens first, and for sellers the full 66-control table shows unfolded even when the rules do nothing. Only seekers get the folded "(not used)" version.
- **The page title "Policies and privacy" differs from the sidebar's "Policies & privacy",** and the Setup button calls it "Open policies".
- **Heavy legal text** sits in card subtitles (versioning, reviewers, "before automatic sending" — a feature that does not exist yet). There is also template-variable jargon (`{sender_legal_name}`).
- **The footer setting lives in two places.** The rules switch text points to "Settings, Limits" for the footer toggle, and Settings → Sender profile has a footer preview fed from these rules. Footer behaviour is spread across three screens.
- **The do-not-contact empty state says "above"** while the form is beside it. The "Fingerprint" column shows a hash with no meaning for people.
- **Five provenance checkboxes per country** ("Only addresses from") are expert controls shown inline, all at once.
- **The tab is not in the URL,** so "Open the list" and links from elsewhere cannot open Do not contact directly.

---

## Settings (shell)

- **Route:** `/w/{slug}/settings?tab={setup|profile|mailboxes|limits|plan|team|integrations|account}`. Leaving the tab out means `setup`. The old `/mailboxes` redirects to `?tab=mailboxes`.
- **Who sees it:** everyone. The tabs are always all visible; some tabs show "only admins" messages instead of content.
- **How a person gets here:**
  - the sidebar entry Settings;
  - links from many places, such as the Run detail "see where your credits went", the Setup items and the Mailboxes text.
- **Header.**
  - The title is "Settings".
  - **Subtitle (seller):** "Who you are in every email, the limits the engine works within, and who works here."
  - **Subtitle (seeker):** "Who you are in every note, the limits Outbound works within, and your account."
- **Seeker guide (SettingsGuide)**, which changes per tab:
  - **setup:** "N of M parts in place" with a bar, and **Continue setup** (to `/onboarding`, admins only);
  - **mailboxes:** "Connect the same account again" (failed), "N mailboxes working" or "No mailbox connected";
  - **plan:** "N of M AI credits left" with a bar, or "No limit on AI credits".
- **Tabs (8):**
  1. Setup check
  2. *Sender profile / Your profile*
  3. Mailboxes
  4. Limits and budget
  5. Plan and usage
  6. Team
  7. Integrations
  8. Your account

**Clutter notes for the shell**
- **Eight tabs** mix workspace configuration (profile, mailboxes, limits), billing (plan), people (team), developer tools (integrations) and personal account settings. The "Your account" tab is personal and would usually sit in a user menu.
- **"Setup check" is the default tab,** even after setup is done.
- **The member experience is uneven.** Members see the tabs Integrations (with "Only workspace admins manage integrations.") and, for seekers, Profile ("Your profile is changed by an admin…"). They also see all the Limits inputs and a Save button, with no UI permission check.

### Tab: Setup check
- **Left card "Setup check."**
  - **Subtitle:** "Checking…", "Everything is in place." or "N of M need attention."
  - **SetupList** has one row per server item, each with an icon (*Done* / *Missing* red / *Worth a look* amber), a title, a detail and a secondary fix button. The fix label is one of:
    - "Fill in" (profile);
    - "Open mailboxes";
    - "Open campaigns" / seeker "Open job search";
    - "Open policies";
    - "Add leads" / seeker "Add companies";
    - "Open".
  - **Guide me through it** (a primary link to `/onboarding`). It shows when setup is not done.
- **Right card "Elsewhere"** has two link tiles:
  - Campaigns ("Job titles, ideal customer, questions") / Job search ("Which companies to look for, and who to write to");
  - Policies and privacy ("Country rules, do not contact, erasure" / "Your public pages, do not contact, erasure").
- **Counts:** up to N fix buttons (typically 2–5), 1 guide link and 2 tile links.
- **Notes:**
  - For a seeker, "Continue setup" (guide row) and "Guide me through it" (card) are the same action with two labels, shown together.
  - The "Elsewhere" card repeats sidebar items.

### Tab: Sender profile (seller)
Two columns: the form on the left and a sticky **Footer preview** on the right (on wide screens).
1. **Status callout:**
   - "Confirmed {time}. Saving again confirms it again." (good); or
   - "Not confirmed yet" (attention): "Emails are not written until you have read this profile and saved it. Every statement here ends up in emails under your name, so keep only what is true and can be shown."
2. **Card "Fill it in from a file"** has the subtitle "Download the file, fill in every value in any editor, and upload it back."
   - **Buttons:**
     - **Download empty file** (primary);
     - **Download my current profile** (secondary);
     - **Upload a file** (secondary, which opens a hidden JSON input).
   - **Long help text:** "Keep the keys exactly as they are; a file with other keys is refused. Lists (value propositions, technologies, target verticals, case studies, style examples) are lists of text. The greeting is Hi, Hello or Dear. Uploading replaces what is saved and counts as confirming the profile."
   - **Results:**
     - success: "Your profile was filled in from the file and confirmed. Check each part below.";
     - errors: "That file is not valid JSON…" or "The file must be one JSON object, like the template."
3. **Card "1. Legal identity"** ("Printed in the footer the law of each country requires.") has five fields:
   - Legal name;
   - Postal address (textarea);
   - Registration details;
   - Contact details;
   - Privacy policy link (url, validated with an inline red error).
4. **Card "2. Signature"** ("Ends every email.") has two fields: Your name and Your title.
5. **Card "3. What the writer may use"** ("The copywriter draws on these. Only true statements.") has:
   - Company name, Website, Industry and Where you sell;
   - Mission;
   - four list textareas: Value propositions, Proof points, Technologies, Target industries;
   - About you (a textarea of 6 rows).

   A field filled from a website suggestion gets the hint "From your website. Check it."
6. **Card "4. How you write"** has:
   - Greeting (*Hi Jane, / Hello Jane, / Dear Jane,*), hinted "Code adds it, so every email opens the same way.";
   - "What you want from these emails" (textarea);
   - the label "Emails you have sent before (optional, up to four)" with a paragraph of explanation;
   - four textareas, "Past email 1–4".
7. **Sticky save bar:** **Confirm and save** (primary), with the SaveNote "Saved and confirmed."

**Side card "Footer preview"** has the subtitle "As this profile fills the country's footer. The server builds the real one."
- A segmented control picks one of up to 6 country codes.
- A "Legal footer" box shows the filled template, with red "[missing field]" chips and a privacy line.
- A note reads "A missing field stops the email from being written for that country."

**Counts:** 3 file buttons, 22 inputs, textareas and selects, 1 save button and the 6-option segmented control. That is about 32 controls.

**Notes**
- **The tab is very long,** with four numbered cards and a file workflow above them. The JSON round-trip is a power-user path but sits at the top, above the actual form.
- **Legal identity comes first** although country rules are off by default. With the rules off, those fields matter only for the generic footer.
- **The footer preview shows country footers** even when country rules are off, which contradicts the Compliance page.
- **The same thing has several names:** "the writer" and "the copywriter", "Proof points" (label) and "case studies" (file help).
- **The save button is labelled "Confirm and save",** while every other tab says "Save …".

### Tab: Your profile (seeker) — `SeekerSettings`
- **A non-admin** sees only an info callout: "Your profile is changed by an admin of this workspace."
- **For an admin, top to bottom:**
  1. **DraftNote.** It is one of:
     - a working callout, "Drafting your profile: We are reading your sources. This can take a minute…";
     - an attention callout, "No draft this time", with **Try again**;
     - "We drafted this from your sources. Correct anything that is wrong." with **Draft again**;
     - "✓ Confirmed {day}" with **Draft again / Draft my profile** (secondary small, sparkles; disabled until the sources are enough).
  2. **"Use your own chat assistant"** (a native `<details>`, closed). Its summary hint reads "ChatGPT, Claude or Gemini fills it; you check it". Open, it shows:
     - step 1, a prompt block with **Copy the prompt** (which becomes "Copied");
     - step 2, an **Upload JSON** link (file input, up to 100 KB), a **Paste JSON** textarea and **Fill the form**;
     - results: "Filled N fields. Check each part, then save. Left out, not part of a profile: …", or the error "Nothing was filled. …"
  3. **ProfileParts.** There are five part cards:
     - **You:** Name, Headline, Years of experience, Where you live now, plus Postal address when country rules are on;
     - **Your work:** About you (narrative), Proof points (case studies), Technologies (tags);
     - **Looking for:** Roles you want (a PickMany picker, max 10), Where you want to work, Notice period, Overlap hours, What you want from the note;
     - **More:** Your field, Industries you know or want (tags), The work you want in one sentence, Strengths;
     - **How notes sound:** Greeting (*Hi/Hello/Dear Jane,*) and four "Past note" textareas.

     Each card shows its values as text, or "Empty", with a ghost **Change ⌄** / **Close** button. A part with a missing or invalid field opens by itself and its button is disabled. A "not found" badge marks fields the draft could not fill.
  4. **Sticky save bar** (shown when something changed or the profile is not confirmed yet). It has:
     - the checkbox **Everything here is true**, with "Saving confirms every part.";
     - **Save my profile** (primary);
     - on success, the toast "Profile saved and confirmed".
  5. **Section "What we read about you"** (folds; open by default when the sources are not ready). Its summary reads "N added" or "Add your résumé". It holds the source cards:
     - **Résumé:** "The one thing we need…"; a drop box "Choose your résumé, or drop it here" (PDF or .docx, up to 5 MB).
     - **GitHub:** a "GitHub username" input with an **Add** button, suggested links "Found in your résumé" with per-link Add buttons, and **Add another GitHub**.
     - **Website:** the same layout as GitHub, with a "Website address" input.
     - **LinkedIn:** a "LinkedIn address" input with **Add**, and a `<details>` "Upload your LinkedIn profile as a PDF" holding a drop box. A note reads "We show the address on your proof-of-work page… We never open or read it."
     - **Other documents:** a multi-file drop box (PDF, Word, text, Markdown).

     Each card shows "Added ✓" when it counts. Each entry has **Remove**, which may ask "Your profile is drafted from this. Without it there is too little to draft from." with **Keep** / **Remove anyway**, and **Try again** on a read error. Working states read "Reading your résumé…", "Removing…" and "Reading again…".
- **Counts:** 1 draft button, 1 assistant disclosure, 5 Change buttons, about 5 Add or upload controls in the sources (when open), plus a Remove per source.
- **Notes:**
  - **There are three ways to fill the profile:** draft from sources ("Draft my profile"), "Use your own chat assistant" (copy a prompt, paste JSON) and editing by hand. They sit stacked together.
  - **"Draft again"** appears for both the profile and the job search (on Campaigns), with different meanings.
  - **The sources come below the profile** although the profile is drafted *from* them, so the order runs backwards.
  - **The seller profile uses numbered cards and one big form.** The seeker profile uses read-mode cards with Change buttons. The two patterns are inconsistent.

### Tab: Mailboxes — `Mailboxes.tsx`
- **Info callout** (sellers only): "Approved emails are saved as **drafts** in a mailbox you connect here; you read them and press Send in your own mail program. Passwords and sign-in tokens are stored encrypted, and nothing is ever sent without you."
- **Card "Connect a mailbox"** is hidden while viewing.
  - **Subtitle (seller):** "Each person can connect their own; an email is drafted in the campaign's mailbox, or the default one."
  - **Subtitle (seeker):** "The one you write from. Its password is stored encrypted."
  - **Buttons** (secondary; one becomes primary for a seeker's first mailbox):
    - **+ Microsoft 365 / Outlook** (when available; starts OAuth and redirects);
    - **+ Google Workspace / Gmail** (when available);
    - **+ Any other (IMAP)** / seeker **+ Other mail (IMAP)**, which opens the IMAP dialog.
  - A note reads "Signing in with Microsoft or Google is not set up on this server yet, so only IMAP is offered." (sellers, when no OAuth is available).
- **Empty state** (sellers): "No mailbox connected. Connect one above. Until you do, approved emails wait and no draft is saved." A seeker sees nothing.
- **One card per mailbox:**
  - **Title:** the address (monospace) and a "★ Default" pill.
  - **Subtitle:** the provider · the status (*Working, Paused, Problem, Connect again*) · "checked {ago}" · "signs as {name}".
  - **Actions** (when the person may act: an admin, or the owner of a personal mailbox):
    - **Test** (secondary small), which shows a green or red result line;
    - **Pause** or **Resume**;
    - **Who signs**, which opens a dialog;
    - **Make default** (admins, when not already the default);
    - **Disconnect** (danger-ghost), which opens a confirm.
  - **Callout** when the status is needs_reconnect: "Access to this mailbox has run out or was withdrawn. Approved emails/notes to be drafted here are waiting. Connect the same account again above to continue."
  - **DNS section.** For a seeker on a free mail provider: "Nothing to set up for {domain}: your mail provider looks after it." Otherwise:
    - "Email authentication for {domain}" with a ghost **Check DNS / Check DNS again**;
    - up to 4 tiles (MX, SPF, DKIM, DMARC), each "Set up" or "Problem" with technical detail in monospace;
    - or "DNS has not been checked yet."
- **Dialog "Connect an IMAP mailbox."**
  - **Text:** "Use an **app password** if your provider offers one…"
  - **Fields:**
    - Email address;
    - IMAP server;
    - Port (993 "Encrypted" or 143 "Upgraded to encrypted");
    - User name ("Leave empty if it is the email address.");
    - App password.
  - **Buttons:** Cancel and **Test and connect**.
- **Dialog "Who signs from {address}."**
  - **Text:** "Emails drafted in this mailbox are signed by this person. Anything left empty uses the company profile in Settings → Sender profile." The seeker variant refers to "Settings → Your profile".
  - **Fields:**
    - Name;
    - Title (sample placeholders in the source);
    - Greeting (*Company default / Same as your profile*, Hi, Hello, Dear);
    - "Emails in this person's voice / Notes you have written" (a textarea, "separated by a line with ---", up to 4).
  - **Buttons:** Cancel and **Save**.
- **Disconnect confirm:** "Its stored password or sign-in is deleted (and Google is told to withdraw access). Drafts already saved stay in the mailbox. Campaigns that sent from it use the default mailbox instead."
- **Counts:** 3 connect buttons, plus 5 or 6 buttons per mailbox and 1 DNS button per mailbox. Two mailboxes make about 17 buttons.
- **Notes:**
  - **Five or six buttons per mailbox card,** all visible. The DNS tiles show raw record detail ("MX/SPF/DKIM/DMARC") to non-technical users.
  - **Two places for the signature and greeting.** "Who signs" per mailbox duplicates the profile's Signature and Greeting fields, and its "past emails" textarea (separated by `---`) duplicates the profile's four "Past email" boxes in a different input pattern.
  - **"Test" and "Check DNS" are two separate checks** with similar refresh icons.
  - **The mailbox subtitle says "the campaign's mailbox"**, but no campaign screen offers a mailbox choice.

### Tab: Limits and budget
This is one card, "Limits and budget" (max width 3xl). It has no admin check in the UI.

| Control | Type | Seller label / seeker label | Hint (abridged) |
|---|---|---|---|
| Budget | number, blank = no limit | Budget per lead (AI credits) / Budget per company (AI credits) | "…Blank means no limit; 0 means no paid calls at all." |
| Min words | number 40–600 | Shortest first email (words) / Shortest first note (words) | |
| Max words | number | Longest first email (words) / Longest first note (words) | "50 to 90 reads like a real note." / "50 to 125…" |
| Examples | number 0–20 | Earlier edits shown to the writer / Your earlier edits to learn from | |
| Checkbox | | Only send to proven addresses (recommended) | catch-all explanation |
| Checkbox | | Try common address formats first | names the formats first.last@, first@, flast@, firstlast@ and mentions "a finder" and "a verifier" |
| Checkbox | | Add a footer to every email (recommended) / End every note with a way to say no (recommended) | long legal hint (US, UK, EU, Canada) |
| Checkbox | | Search for new companies by itself | "…using discovery credits" / "…using AI credits" |
| Searches a day | number 1–6 (when the checkbox above is on) | | "Four is about every six hours." |
| Stop while… | number 1–500 (when on) | Stop while Review holds / Stop while this many notes wait | |
| Checkbox (sellers only) | | Approve cold leads' emails automatically | a five-sentence hint on hot and cold at 75 |
| Seeker text instead | | "Your notes always wait for you. None is approved by itself." | |
| Info line | | "Automatic sending is off and cannot be switched on until the sending phase. Approved emails are saved as drafts." (seeker: "…yet.") | |
| **Save limits** | primary | | disabled on invalid values; SaveNote |

- **Counts:** 4–6 number inputs, 4–5 checkboxes and 1 button.
- **Notes:**
  - **One card mixes four unrelated concerns:** money (budget), writing length, address finding, discovery schedule and approval. There are no sub-headings.
  - **Hints are long and full of jargon:** "catch-all", "finder", "verifier", "first.last@", "discovery credits" versus "AI credits", and "the sending phase", which is project-phase language.
  - **"Search for new companies by itself" is also controlled by the Runs page's engine switch**, and is explained in the Runs auto-discovery callout ("switched off (Settings, Limits)"). That makes two on/off switches for automatic discovery: the engine, and this checkbox.
  - **"Stop while Review holds" uses the old name "Review".** The sidebar now says "Emails ready".
  - **The footer checkbox here interacts with the country rules on the Compliance page** and with the Sender profile footer preview, so it is spread across three places.

### Tab: Plan and usage — `SettingsPlan.tsx`
- **Callouts:** an announcement (info) when one is set, and "Access to this workspace has ended" (error, when read-only): "…nothing can be added or run until your access is extended. Ask below."
- **Card "{Plan name} plan."**
  - **Subtitle:** "AI credits renew on {day}. Access until {day}."
  - **Action:** **Ask for more AI credits** (secondary small; hidden while viewing).
  - **Four figures:** Each month · Extra given ("+N" or "—") · Used · Left ("No limit").
  - **Meter:** a bar with "N% used", turning amber at 80% and red at 100%, or "No limit on AI credits".
  - **Pricing paragraph:** "10 credits for a lead that reaches an email or LinkedIn message; 4 for a lead we researched but could not reach; nothing for companies screened out… A step that has started finishes even if it takes you a little past your allowance."
  - **"Where your credits went"** table, with the columns What · Leads/Companies · AI credits. The rows are "Leads reached (an email or LinkedIn message)", "Leads researched but not reached" and "Earlier per-call charges", then the total "Used".
- **Card "Also in your plan":** People, Mailboxes and *Active campaigns / Active job searches* (a number or "No limit").
- **Card "Waiting for AI credits":** "Nothing is waiting.", or a list: "N leads waiting at {step}" and "N you added are waiting to become leads".
- **Card "Extra credits you were given"** (only when grants exist). Its columns are AI credits · Given · Until · Note; revoked grants are struck through.
- **Dialog "Ask for more AI credits."**
  - **Text:** "The team who runs this service sees your request…"
  - **Fields:** "How many AI credits do you need?" (a number, which may be blank) and "Anything we should know?" (a textarea).
  - **Buttons:** **Cancel** (which becomes **Close** after sending) and **Send request**, which is disabled when both fields are empty. The success text reads "Sent. The team will get back to you."
- **Counts:** 1 button, read-only otherwise.
- **Notes:**
  - **The credit pricing explanation is repeated almost word for word** here and on Run detail.
  - **"Earlier per-call charges" is a legacy billing row.**
  - **"Waiting for AI credits" repeats the Targets WaitingRows callout** and the Runs chip "waiting for credits".

### Tab: Team — `SettingsTeam.tsx`
- **Non-admins** see: "Only admins invite people and change roles. Ask one of the admins below."
- **Card "Invite someone"** (admins). Subtitle: "They get an email with a link that works once, for 7 days, to choose a password and join." Fields:
  - Email (placeholder `name@yourcompany.com` / `name@example.com`);
  - Role (*Member / Admin*), with a hint: "Day-to-day work: leads, runs, review, campaigns" (seeker: "…companies, runs, notes, job search") or "Everything, including the team, compliance and settings";
  - **Send invitation** (primary), disabled without "@". The SaveNote reads "Invitation sent."
- **Card "Join requests"** (admins). Subtitle: "Someone with an account asks to join with your workspace's code. You decide, and choose the role they get."
  - "Join code" in monospace, with a **copy** icon button (secondary, aria "Copy the join code") and **New code** (secondary).
  - **New code** opens a confirm: "Make a new join code? The old code stops working at once. Requests already waiting stay." with a confirm button **New code**.
  - **Each request:** the name and email, "asked {ago}", a role select, **Approve** (primary) and **Reject** (secondary).
  - **Empty text:** "No one is waiting."
- **Card "Members."** Subtitle: "N people. A workspace always keeps at least one admin."
  - **Table columns:** Person (avatar, name, "(you)", email) · Role (a select for admins, which changes immediately on pick; plain text otherwise) · Last signed in ("Never") · and, for admins, **Remove** / **Leave** (danger-ghost).
  - **Confirm:** "Remove {name}?" / "Leave this workspace?": "They lose access to this workspace at once. Their leads, reviews / companies, notes and history stay. They can be invited again later."
- **Card "Waiting to join"** (only when invitations exist). Subtitle: "Invitations not used yet. Sending again makes a new link; the old one stops working."
  - **Columns:** Email · Role · Link works until · and, for admins, **Send again** (ghost) and **Withdraw** (danger-ghost). Withdraw has no confirmation.
- **Counts (admin):** about 1 input, 1 select and 1 button for the invite; 2 buttons for the join code; 1 select and 1 button per member.
- **Notes:**
  - **Two ways to add people sit side by side:** invite, and join code with requests. The join-code card comes *above* Members even when nobody is waiting.
  - **A role select changes the role at once, with no confirmation,** while Remove asks first. "Withdraw" an invitation also has no confirmation.
  - **The "Leave" button in the admin table differs from Delete account** on the Your account tab.

### Tab: Integrations — `SettingsIntegrations.tsx`
- **Non-admins, or anyone viewing,** see: "Only workspace admins manage integrations."
- **For admins, four stacked cards (none fold):**
  1. **Card "Chat apps (MCP)."**
     - **Subtitle** (seller): "Ask about your leads, drafts, runs and credits from Claude, ChatGPT, Cursor or another chat app. It reaches only the workspaces you are an admin of. It can read everything here, add companies, retry a failed lead and mark a LinkedIn message sent, but it cannot approve or send an email."
     - "The MCP server is turned off on this server." (an attention callout, when disabled).
     - **Server address:** a monospace box with a **copy** icon button.
     - **"Connect your chat app"** (ConnectGuide).
       - A segmented control picks the app: *Claude, ChatGPT, Gemini, Claude Code, Gemini CLI, Cursor, VS Code, Other*.
       - Each app has a numbered list of steps, with copy buttons and, for Cursor and VS Code, install links ("Add to Cursor", "Add to VS Code").
     - **Connection check.** Before checking, it is a secondary button, **I've added it: check the connection**. Then it becomes one of:
       - "Waiting for your chat app…" with **Stop waiting**;
       - "Connected: {app}" with sample questions;
       - "Not seen yet…" with troubleshooting text.
     - **"Connected apps"** list: the name, "Read only" or "Read and act", "Connected {ago}", "Last used {ago}" / "Not used yet", and **Disconnect** (secondary), which opens a confirm.
     - **"Personal tokens, for Claude Code, Cursor and scripts."** Once a token is made, it shows "Your token. Copy it now: it is not shown again." with two code blocks (a Claude Code command and a JSON config), each with a copy button.
     - **Token form:**
       - Name (placeholder "Claude Code on my laptop");
       - Lasts (*90 days / 30 days / A year / Until I revoke it*);
       - **Make a token** (primary);
       - a **Read only** checkbox with a long hint.
     - **Token table** columns: Name · Ends in ("…last4") · Can · Made · Last used · Expires · **Revoke** (secondary, which opens a confirm).
     - **Footnote:** "A token is yours, not the workspace's…"
  2. **Card "Intake webhook."** Subtitle: "Let a CRM, a form or a script add targets here. Requests are signed, so nothing else can."
     - "Send a POST to", with the URL and a copy button.
     - The new secret callout: "Copy it now: it is not shown again."
     - The signing paragraph (X-Timestamp, X-Signature, HMAC-SHA256…).
     - **Turn the webhook on** (primary, when no secret is set) or **Make a new secret** (secondary, which opens a confirm), with "A secret is set." or "Off until you make a secret."
  3. **Card "Request body."** It shows a one-target JSON and a several-targets JSON, each with a copy button, and an 11-row field table (Field · When · What it is).
  4. **Card "Example."** It shows the example body, a signed curl command and the reply, each with a copy button.
- **Counts:** 8 app options; about 3–6 copy buttons in the guide; 1 check button; 3 token form controls; 1 webhook button; 5 or more copy buttons on the body and example cards. That is about 20–25 controls on first load.
- **Notes:**
  - **This is developer documentation inside the customer's settings:** HMAC signing, curl and JSON schemas, all unfolded. It is the longest tab by far.
  - **Two auth models are explained together:** OAuth "connected apps" and personal tokens. "Ends in" really means the last four characters, and "Expires" means the end date. "Ends in" reads like a time.
  - **The MCP subtitle is about 60 words.**
  - **"targets" (in the webhook subtitle) is a third name** for leads and companies.

### Tab: Your account — `SettingsTeam.tsx::Account`
- **Card "Password."** Subtitle: "You sign in as {email}." Fields:
  - Current password;
  - New password ("At least 15 characters…");
  - **Change password** (primary), disabled until both fields are valid. The SaveNote reads "Changed. Other devices are signed out."
- **Card "Where you are signed in."** It has **Sign out everywhere else** (secondary), which reports "Signed out of N other session(s)."
- **Card "Delete your account."** It has a long subtitle and **Delete my account** (danger), which opens a confirm. The confirm asks for "Your password" and has a confirm button **Delete my account**.
- **Counts:** 2 inputs and 3 buttons.
- **Notes:** these are personal, not workspace, settings. They sit beside the workspace tabs, and the destructive "Delete my account" sits in the same grid at the same weight as the password form.

---

## Five worst clutter or confusion problems in scope D

1. **One concept, many names.**
   - The thing being worked on is called a *lead, company, prospect, target* or *candidate*. Examples: "Add leads" (nav) versus "Add company" (button); "Prospects" (Reports); "targets" (webhook); "Make a lead" (Run detail).
   - A run is a *run, discovery run* or *search*.
   - The queue is "Review" in Limits, but "Emails ready" in the nav.
   - The bucket is "Held or stopped" (Runs) versus "Failed leads" (nav), and "Could not continue" versus "failed" on Run detail.
2. **Three separate "automatic" switches and several ways to start work, never explained together.**
   - The engine switch is on Runs (admins).
   - "Search for new companies by itself" is in Settings → Limits.
   - Each campaign has its own Pause / Switch on.
   - "Start a run now" opens the full drawer, while "Start now" and "Start your first run" silently start a *manual* run.
   - Up to six status blocks (guide, engine callout, live panel, stats, auto-discovery callout, worker warning) stack above the Runs list.
3. **Engineering and legal detail shown up front to customers:**
   - the raw run UUID;
   - the 9-column vendor telemetry on Run detail, repeated twice more on Reports (bars and table);
   - "catch-all", "cache hit", "Blocked by cap" and "a Companies House key would help";
   - a terminal command (`uv run outbound worker`);
   - DNS MX/SPF/DKIM/DMARC tiles;
   - footer template variables;
   - HMAC and curl webhook documentation unfolded in Settings;
   - the "Follow-up days" field whose own hint says it does nothing yet;
   - "target 80%", "the sending phase".
4. **The same settings and data are split across screens, with duplicate inputs:**
   - **Signature and greeting** are in Sender profile and again in each mailbox's "Who signs" dialog, and past emails are entered in two different formats.
   - **Footer behaviour** is spread over Compliance country rules, the Limits "Add a footer" checkbox and the Sender profile footer preview.
   - **Credit pricing text** is repeated on Run detail and Plan.
   - **Waiting-for-credits** shows on Targets, Runs and Plan.
   - **Websites to confirm** is on Targets (a tab and the seeker guide) and on Failed leads.
   - **Seller campaigns have two Save buttons and two AI-draft buttons** (form and brief) for one campaign.
5. **Rarely needed or switched-off controls are shown open by default:**
   - The Compliance page opens on the full country-rules table (about 66 controls for six countries) although country rules are off for every workspace by default. Only seekers get it folded.
   - The seller brief shows 14 inputs at once.
   - Quick add shows nine fields when one is enough.
   - Limits packs money, word counts, address guessing, the discovery schedule and auto-approve into one unheaded card with long jargon hints.
   - Settings has eight tabs mixing workspace, billing, team, developer and personal account. "Setup check" is the default even after setup is done, and the personal "Your account" tab sits next to workspace configuration.
