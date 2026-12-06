# Scope E: onboarding (seller and job seeker)

Source read (code is the truth): `web3/src/pages/Onboarding.tsx`, `pages/onboarding/{Frame,Company,Sender,Audience,FirstLeads}.tsx`, `pages/onboarding/seeker/{SeekerSetup,SeekerGate,SeekerSettings,Sources,Suggest,Confirm,Found,Profile,JobSearch,FirstCompanies,OwnCompany,fields,want}`, `ui/PickMany.tsx`, `ui/CompanySize.tsx`, `lib/profilePrompt.ts`, `lib/seeker.ts`. Parts embedded from other files and described here only as far as onboarding shows them: `pages/SenderProfileParts.tsx` (seller profile fields), `pages/Campaigns.tsx::FirstCampaign/CampaignForm/BriefSummary`, `pages/Mailboxes.tsx`, `app/CampaignGate.tsx`.

Route: `/w/{slug}/onboarding` (router entry `/onboarding`, `OnboardingPage`). The page branches on `workspace.kind`: `job_seeker` gets `SeekerSetup`, everyone else gets `SellerSetup`. It runs outside the app shell (no sidebar, no top bar; `Shell.tsx` returns children bare for `/onboarding`).

## How people reach onboarding

| Entry | Who | Label |
|---|---|---|
| Right after making a workspace (`Public.tsx::NewAccount`, `go(inWorkspace(slug, "/onboarding"))`) | new admin, both kinds | (automatic) |
| Accepting an invitation as an admin (`Public.tsx::joined`) | admins | (automatic) |
| Job seeker opens Today with setup still open (`Shell.tsx`, once per browser session via `sentToSetup`) | job-seeker admins | (automatic redirect) |
| Seller Today card "Finish setting up: {next.title}" (`Today.tsx`) | sellers | **Continue setup** (primary, small) |
| Job-seeker Today setup row (`SeekerToday.tsx`, `Steps` row) | job-seeker admins | **Continue setup**; skipped-step note link (wording from `SKIPPED`) |
| Job-seeker guides page (`SeekerGuides.tsx`) | job-seeker admins | **Continue setup** |
| Settings, "Setup check" card (`Settings.tsx`) | admins | **Guide me through it** (primary) |
| Job-seeker gate (in place of every page until the job search is saved) | job seekers | **Continue setup: {step name}** |

There is no sidebar item for onboarding.

---

## Shared frame (`Frame.tsx`), both kinds

A full-screen page with a sticky 64px header:

- Left: logo mark plus the word "Outbound" (word hidden on phones).
- Middle:
  - Seller: a pill with a progress ring (`Ring`, tooltip "{n}% set up"), the label "Step N of 5", and "{n}% done" (hidden on phones).
  - Job seeker: on screens narrower than `lg`, a `<details>` chip (ring, "Step N of 5" or "All steps done", chevron) that opens a dropdown with the step list. On wide screens the step list sits in the left column instead.
- Right: **Save and finish later** (ghost link, small; on phones the text is **Later**, with a LogOut icon). It goes to `/` (Today). While a job seeker's save is running (`hold`), it is greyed out with a progress cursor, does nothing, and its tooltip reads "Wait a moment: your profile and job search are being saved." It is hidden only when `finished` is passed (job seeker "all set"). Seller screens never pass `finished`.

Header background: glass (translucent) for sellers, solid for job seekers.

**Non-admin state (both kinds):** a single callout in the frame.
- Seller: "Setting up the workspace is for admins. Ask one of yours."
- Seeker: "Setting up the workspace is for its admins. Ask one of them."

---

## Seller onboarding (`SellerSetup`)

There are three phases: **Welcome**, then **Steps** (five steps), then **Celebration**. Which phase opens first:
- Welcome: no required step is done and this browser session has not seen it (`sessionStorage outbound.onboarding.welcomed`).
- Celebration: the server's setup list says done.
- Steps: everything else.

Until the setup list loads, only the empty frame shows. The phase is not in the URL, so reloading recomputes it.

### Seller 0: Welcome

Purpose: a sales screen that states what the product does and asks what the person wants first.

Layout, two columns on desktop (left: text and choices; right: an example draft):

- Chip (primary, dot, pulsing): "Setup takes about 6 minutes".
- "Welcome, {first name}" (primary-coloured line).
- H1 (display size): "Outbound finds the companies, the right person and the first email. You just approve."
- Lead text: "We do most of the typing: your company is drafted from your website, and your campaign from your company."
- "What do you want first?" Three large radio cards (role=radio), each with an icon, a title, a line of text and a round check:
  1. **Book meetings in a new market**, with a **Recommended** chip: "We will lean on discovery: it finds companies that fit your brief while you work." (default)
  2. **Work through my own list**: "Bring a list or add companies one by one; we research, verify and write for each."
  3. **Both**: "Start with your list, and let discovery top it up with companies that fit."
- **Let's set up my engine →** (primary, large). Goes to Steps.
- Three reassurance lines, each with a shield icon:
  - "Nothing is sent without your approval: approved emails land in your Drafts."
  - "Country rules are applied for you."
  - "Opt-outs and bounces are handled automatically."
- Right column, `ExampleDraft` (not interactive):
  - Chips "Example · what you will review" and "Not real data".
  - An inner card: chip "Ready to approve"; From "you@your-company.com"; To "a decision-maker, address verified"; Subject "A quick question about how you handle inbound"; a body explanation; a fit ring at 86 with "Hot fit" and "Judged against your brief"; a fake **Approve** button (a span, not clickable).
  - Pipeline strip: Found, Researched, Verified, Written, Approved.
- Header: **Save and finish later**.

Counts on first load: 3 radio cards, 1 primary button, 1 header link, plus 1 fake button that looks clickable.

Clutter and confusion:
- **The goal choice does nothing.** `goal` is written to sessionStorage (`outbound.onboarding.goal`) and read only to restore the radio. No later step, copy or default changes with it. Three large cards plus a "Recommended" chip ask for a decision with no effect.
- "Country rules are applied for you." Country rules are off for every workspace unless staff switch them on (decision 47), so this line is usually false.
- The example draft's **Approve** looks like a real primary button but cannot be pressed.
- "engine", "discovery" and "brief" appear before they are explained.

### Seller steps (common layout)

Two columns on desktop: a 280px left rail and the step content.

**Left rail, card "Your setup":**
- Eyebrow "YOUR SETUP" and heading "Let's get your engine running".
- An ordered list of 5 step buttons. Each shows a numbered circle (a green check when done, filled primary when it is the current step), the title, "optional" on optional steps, and a short line under it:
  1. **What you sell**: "Your company, drafted from your website"
  2. **Who signs**: "Your name, and your legal name and address if you like"
  3. **Who to reach**: "Job titles and your ideal customer"
  4. **Your first leads** (optional): "Let it search, or bring a list"
  5. **A mailbox** (optional): "Where approved drafts are saved"
- Footer line with a shield icon: "Your progress is saved as you go."

**Left rail, "What Outbound will do for you" card:** rotates two promise lines every 6 seconds, with dot indicators. The text is per step (listed below). It is not interactive.

**Main column header:** an icon tile, H1 with the step title, the "why" paragraph, and a **Done ✓** chip (good tone) on the right once the step is done.

**Main card:** the step's form (below).

**Sticky footer bar:**
- **← Back** (ghost; disabled on step 1).
- Centre text (hidden on phones): "Next: {next step title}", or "Last step".
- Right forward button. Its label and style depend on state:
  - Last step: **Finish setup →** (primary).
  - Step done: **Continue →** (primary).
  - Required step not done: **Skip for now →** (secondary). On "Who to reach" it is **disabled** while not done.
  - Optional step not done: **Skip — do it later →** (secondary).

Ticks come from the server's setup list (`/api/setup` items):

| Step | Items |
|---|---|
| company | `profile` |
| sender | `legal`, `signature` |
| campaign | `campaign` |
| leads | `leads` |
| mailbox | `mailbox`, `dns` |

A `warning` counts as done.

The opening step is the first one not done. If every step is done, it opens on "leads".

Counts in the shell alone: 5 rail buttons, Back, the forward button, and the header link, so 8 controls before any step content.

Clutter and confusion (shell):
- **Every step has two forward buttons.** One is inside the form ("Confirm and continue", "Looks right, find my first leads", "Next: connect a mailbox"); the other is the footer's "Continue" or "Skip…". They have different labels and different effects: the in-form one saves, the footer one only moves.
- **Required steps can be skipped.** Steps 1 and 2 are marked required but offer "Skip for now". Step 3 shows the same label disabled, with no reason given.
- **The header chip mixes two measures.** "Step 2 of 5" is the step being viewed; the ring and "{n}% done" are completion. They disagree whenever someone clicks back or ahead.
- The rotating promise card moves every 6 seconds next to a form the person is filling in.
- **"Save and finish later" sits next to autosave copy.** Nothing is autosaved: each form saves only on its own button. The rail says "Your progress is saved as you go.", but leaving through this link drops anything unsaved.

### Seller step 1: What you sell (`Company.tsx`)

- Why: "We read your website and draft this for you. Keep only what is true: it ends up in emails under your name."
- Promise lines: "We read your site so you never start from a blank page." / "Only what you confirm is used in your emails."

Layout and controls:

1. **Website box** (a tinted panel). It shows while the profile is not confirmed and not hidden, while a read is running, or after a read.
   - Input **Your website** (placeholder "example.com"; prefilled with the profile's `domain`).
   - **Read my website** (primary, Sparkles icon). Disabled when the box is empty; shows busy while reading.
   - **Fill it in myself** (text link-button). Shown before confirmation and before any read; it hides the box.
   - While reading: "Reading your website and drafting your profile. This takes about half a minute."
   - Error area (`Problem`).
2. **After a successful read:** a good callout, "Drafted from N page(s) of your website. Check each line and change what is wrong. Nothing is saved until you confirm.", then the collapsible card **Pages we read** (open by default), listing each URL as an external link.
3. **After a failed read:** an attention callout with one of:
   - "We could not read that website. Check the address, or fill the form in yourself." (unreadable or bad site)
   - "A draft could not be written just now. Fill the form in yourself; it takes a few minutes." (no model, no search, model failed)
   - "Your website has been read five times today. Fill the rest in yourself, or try again tomorrow."
4. **Already confirmed:** a good callout, "Confirmed {when}. Saving again confirms it again."
5. **Main fields** (two-column grid). Each field filled by the read gets the hint "From your website. Check it."
   - Company name (input)
   - Website (input)
   - Industry (input)
   - Where you sell (input)
   - Value propositions (textarea, 4 rows; "What you offer, one per line.")
   - Proof points (textarea; "One per line, and only what you can show. The writer may quote them.")
   - About you (textarea, 6 rows, full width; "Background, voice and what sets you apart. The copywriter reads all of it.")
6. Collapsible card **Add more detail (optional)**. Closed by default; forced open when a read filled any of its fields.
   - Mission (input)
   - Technologies (textarea; "One per line.")
   - Target industries (textarea; "One per line.")
7. **Confirm and continue** (primary; saves the profile, then moves to step 2), with the note "By confirming you say these statements are true." Save errors show under it.

States: skeleton (6 rows) while the profile loads; error via `QueryState`.

Counts on first load (new workspace): 1 website input, 2 buttons (Read, Fill myself), 7 fields, 1 fold toggle, Confirm. With the shell, about 12 clickable controls and 8 inputs.

Clutter and confusion:
- **The website is asked for twice:** "Your website" in the box and "Website" in the form (both are `domain`).
- **"About you" holds the company narrative.** On a seller's company step the label reads as personal. Hints use three names for the AI: "the writer", "the copywriter" and "Outbound".
- "Value propositions" and "Proof points" are sales jargon.
- Two confirmation mechanisms: "By confirming you say these statements are true" here, and the job seeker's checkbox "Everything here is true" for the same act.

### Seller step 2: Who signs (`Sender.tsx`)

- Why: "Your name ends every email. Your legal name and address, when you give them, go in the footer; your company name is used without them."
- Promise lines: "Every email ends with a plain way to say no. We add it for you, every time." / "Some countries ask for a postal address in cold email: add yours when you can."

On first load, blank fields are prefilled once: Your name from the account name, and Legal name from the company name.

Layout (two columns on extra-wide screens: form, then a 360px preview):

- **Your name** (input) and **Your title** (input).
- **What you want from these emails** (textarea, 2 rows; placeholder "a short call to explore working together"; hint "For example: explore a partnership, or book a demo. The closing ask follows it.").
- Card **Legal lines**, subtitle "Printed in the footer the law of each country requires." (not collapsible):
  - Legal name: "Printed in the footer. Your company name is used when it is blank."
  - Postal address (textarea): "Optional. Printed in the footer when given; the US, EU and Canada expect one in cold email."
  - Registration details: "Company number and where registered, for the UK footer."
  - Contact details: "A way to reach you, for the Canadian footer."
  - Privacy policy link (url): "Optional. Shown in the footer of every email you send." A bad value shows the inline error "Enter the full https address…" and blocks the save.
- **Confirm and continue** (primary), with the note "Greeting and examples of your own emails are under Settings → Sender profile."
- Right card **Footer preview** ("As this profile fills the country's footer. The server builds the real one."):
  - A segmented control **Country** (up to 6 country codes, default US).
  - A "Legal footer" box with a lock icon. Missing values show as red "[missing {field}]" tokens; the privacy link shows when given.
  - Note: "A missing field stops the email from being written for that country."

Counts: 8 inputs, up to 6 segmented buttons, Confirm, plus the shell.

Clutter and confusion:
- **The legal block is heavy and usually unused.** It has five legal fields and a per-country footer preview with red "[missing …]" tokens and a warning that emails will not be written, yet country rules are off by default (decision 47). A new seller sees alarming red gaps that usually do not apply.
- **The step title does not match its contents.** "Who signs" also holds the outreach goal, which is about what the email asks for, not the signer.
- The note sends people to "Settings → Sender profile" for the greeting and examples. The same profile is now split across onboarding and Settings.

### Seller step 3: Who to reach (`Audience.tsx`, embedding `FirstCampaign` and `BriefSummary`)

- Why: "The job titles you want and what your ideal customer looks like. Everything else is found from this."
- Promise lines: "Discovery looks for companies like these about four times a day." / "Each company is scored against your must-haves, signals and rule-outs; only fits become leads."

Behaviour: on an empty form, "Suggest from my profile" runs by itself once (`autoSuggest`). Once the campaign has titles and an ideal customer, the brief is drafted by itself.

Controls (`CampaignForm` in "essentials" mode):
- **Suggest from my profile** (secondary, Sparkles icon). After it runs:
  - "Suggested. Check it and change what is wrong; nothing is saved until you press the button below."
  - Or why it failed: "Confirm your company profile first; the suggestion is written from it." / "No suggestion could be written just now. Fill it in yourself; you can change it later."
- **Name** (input; prefilled "{workspace} outreach").
- **Wanted job titles** (textarea; "One per line, best first. People found are ranked against these."; placeholder "Head of Trading / COO").
- **Research questions** (textarea; "Up to 3, one per line. The research answers each one for every company."; at more than 3 the hint changes to "At most 3 questions." and Save is disabled).
- **Ideal customer** (textarea, full width; "Plain words: who they are, their size, what they do. The fit score and discovery read this.").
- **Create campaign** or **Save campaign** (primary; disabled without a name or with too many questions), with a save note "Campaign created." / "Campaign saved.".

Hidden in essentials mode: minimum fit score and follow-up days.

Once ready (titles plus ideal customer saved):
- Card **This is who we will look for**, subtitle "Written from your campaign and profile. Discovery searches from it, and every lead is checked against it."
  - While drafting: "Drafting this from your campaign…"
  - If it fails: "It could not be drafted just now. You can write it under Campaigns."
  - Otherwise `BriefSummary`:
    - The summary paragraph.
    - An attention callout "This brief is thin, so leads are judged loosely", listing the gaps.
    - Lists: Must have, Rule out, Where, Kinds of company.
    - Link **Edit the full brief** (goes to `/campaigns` and leaves onboarding).
- **Looks right, find my first leads** (primary; disabled while drafting). Goes to step 4.

Footer: the forward button is **Skip for now** and disabled until done, then **Continue**.

Counts: 1 suggest button, 4 inputs, Create, then after saving a link and a second primary button. With the shell, about 12 controls.

Clutter and confusion:
- **One thing, six names:**
  - "Who to reach" (step)
  - "campaign" (fields and button)
  - "ideal customer"
  - "brief" (callout, link)
  - "This is who we will look for" (card)
  - "Who we look for" (the Campaigns page card)
- **Two primary buttons in sequence** ("Create campaign", then "Looks right, find my first leads"), plus the footer "Continue". That is three forward actions.
- "Research questions" is an advanced setting shown in the essentials form.
- "Edit the full brief" leaves the full-screen setup for the Campaigns page with no way back except the browser.

### Seller step 4: Your first leads (`FirstLeads.tsx`)

- Why: "Let the engine find companies that fit, or bring your own list."
- Promise lines: "Every address is checked before it is used; catch-all domains wait until they are proven." / "You pay credits only for leads that pass your brief."

Layout:

- Two cards side by side:
  - **Find companies for me**, subtitle "The engine searches the web for companies that match who you described, and adds the best as leads.":
    - Button **Find 10 companies now** (primary, Search icon). Disabled with no AI credits, with the engine stopped, or while a run is working.
    - "Your plan has no AI credits left this month. Bring your own list instead."
    - "A run is already working. Watch it below."
    - Errors.
  - **I have my own list**, subtitle "Type a website, paste a list or upload a file.":
    - **Add leads →** (secondary link to `/targets`; leaves onboarding).
- When a run exists, a callout titled "Waiting to start", "Searching now" or "The search has finished":
  - Text: the discovery line (for example "Discovery added N new leads in K searches…"), or "This takes a few minutes. You can connect a mailbox meanwhile.", or "It finished without adding companies."
  - Links **Watch this run** (to `/runs/{id}`) and, when leads were added, **See the leads** (to `/leads`).
- While running, a second info callout "Deep research in progress, check back soon": "{phase}. N companies checked so far, M added as leads. The list below fills in as each source is checked." Phase labels: "Looking for companies", "Checking fit", "Researching the leads".
- Card **Companies found** ("Each one with what was decided. The best fits become leads and are researched next."). Rows show the company name, the domain, and a status badge (tooltip: the reason). Badge words:
  - "Added as a lead"
  - "Fits, waiting for the next run"
  - "Fits, no website yet"
  - "A lead already"
  - "Does not fit"
  - "Not judged yet, checked again next run"
- Note: "After this, the engine looks for more about {per_day} times a day. Change it under Settings → Limits."
- **Next: connect a mailbox** (primary).

Counts: 2 buttons/links up front, plus Next, plus the shell (about 10). During a run, 2 more links and a growing list.

Clutter and confusion:
- **Two callouts at once while running**, one saying "Searching now" and the other "Deep research in progress, check back soon". The second shows even while the phase is "Looking for companies", which is not research.
- **Three forward buttons:** "Next: connect a mailbox", the footer "Skip — do it later" or "Continue", and the rail. "Next: connect a mailbox" is primary even before anything is done.
- "Add leads", "Watch this run", "See the leads" and the Settings → Limits mention all leave the full-screen flow.
- **Vocabulary differs from the job seeker's version.** The seeker's `FirstCompanies` uses "See this search" instead of "Watch this run" and has its own verdict words.

### Seller step 5: A mailbox (embeds `Mailboxes`)

- Why: "Approved emails are saved here as drafts for you to send. You can connect it later."
- Promise lines: "Nothing is sent by itself: approved emails land in your Drafts and you press send." / "Opt-out replies and hard bounces are spotted in your inbox and handled for you."

Content (the whole Settings → Mailboxes panel):

- Info callout: "Approved emails are saved as drafts in a mailbox you connect here; you read them and press Send in your own mail program. Passwords and sign-in tokens are stored encrypted, and nothing is ever sent without you."
- Card **Connect a mailbox** ("Each person can connect their own; an email is drafted in the campaign's mailbox, or the default one."). Buttons (all secondary for a seller):
  - **Microsoft 365 / Outlook** (only if the server offers it)
  - **Google Workspace / Gmail** (only if the server offers it)
  - **Any other (IMAP)**
  - If neither OAuth option exists: "Signing in with Microsoft or Google is not set up on this server yet, so only IMAP is offered."
- No mailbox: an empty card "No mailbox connected": "Connect one above. Until you do, approved emails wait and no draft is saved."
- Each connected mailbox card:
  - Title: the address, plus a **Default** chip when it is the default.
  - Subtitle: gateway · status (Working, Paused, Problem, Connect again) · checked {ago} · signs as {name}.
  - Actions: **Test** (secondary), **Pause** or **Resume** (secondary), **Who signs** (secondary), **Make default** (secondary; admins, non-default mailboxes), **Disconnect** (danger ghost).
  - A reconnect error callout when access has run out.
  - The test result line.
  - "Email authentication for {domain}", with **Check DNS** or **Check DNS again** (ghost), and four record tiles (MX, SPF, DKIM, DMARC), each marked "Set up" or "Problem" with technical detail. Before any check: "DNS has not been checked yet."

Dialogs opened from this step:
- **Connect an IMAP mailbox**:
  - Intro text about app passwords.
  - Fields: Email address, IMAP server, Port (select 993 or 143; hint "Encrypted" or "Upgraded to encrypted"), User name ("Leave empty if it is the email address."), App password.
  - Buttons: Cancel (secondary) and **Test and connect** (primary; disabled until an address, server and password are given).
- **Who signs from {address}**:
  - Fields: Name, Title, Greeting (select: Company default, Hi, Hello, Dear), "Emails in this person's voice" (textarea, separated by `---`).
  - Buttons: Cancel and **Save**.
- **Disconnect {address}?** confirm: explains that the stored password or sign-in is deleted and that drafts stay. Buttons: Disconnect and cancel.
- The OAuth buttons leave the app for Microsoft or Google sign-in.

Footer: **Finish setup →** (primary) always, done or not. Celebration follows.

Clutter and confusion:
- **Operations controls at setup time.** It embeds the full management panel: Test, Pause, Who signs, Make default, Disconnect, and DNS tiles with MX/SPF/DKIM/DMARC jargon. The step only needs "connect one".
- **"Who signs" appears twice:** as step 2's title and as a per-mailbox dialog with another name and title. Which one wins is explained only inside the dialog.
- "Finish setup" is primary even with no mailbox connected, so it reads as "done" while the setup list still says otherwise.

### Seller 6: Celebration (`Celebration`)

Purpose: the end screen, with what happens next.

- Confetti (skipped with reduced motion) and an animated orb.
- H1: "Your engine is ready, {first name} 🎉".
- One status line, in this order of preference:
  - "A run is working right now."
  - "Add who to reach and discovery starts by itself."
  - "Discovery runs by itself; the next search is due now / at HH:MM."
  - "Discovery runs by itself about four times a day."
- A numbered card of four steps (the first turns "working" while a run is live):
  1. Discovery finds companies that fit: "Each one is screened against your brief; only fits become leads."
  2. Research, people and verified addresses: "Within minutes of a lead arriving, the next steps run on their own."
  3. First drafts arrive in Review: "You read, edit or approve. Hot leads (fit above 75) come first."
  4. Approved emails land in your Drafts: "Saved to your mailbox within 15 minutes. You press send."
- **Go to Today →** (primary large link).
- **Take the guided tour** (secondary large; starts the product tour).
- **Back to the setup steps** (plain text button; carries `data-tour="onboarding-steps"`).
- The header still shows **Save and finish later**.

Polling: runs every 5 s, auto-discovery every 15 s.

Clutter and confusion:
- **The header contradicts the page.** "Your engine is ready" appears with "Save and finish later" still in the header (the seller frame never passes `finished`).
- **Reached even when setup is incomplete.** It shows if someone presses "Finish setup" on step 5 with required steps open: the title says ready while the line may say "Add who to reach…".
- "Hot leads (fit above 75)" brings in a number and a term not seen before.

---

## Job-seeker onboarding (`SeekerSetup`)

The steps (`lib/seeker.ts::SEEKER_STEPS`) are: 1 Your workspace, 2 Your résumé, 3 What we suggest, 4 Check and confirm, 5 Mailbox. The URL carries the step: `/onboarding?step=2..5`, and `?step=6` for "all set" (only once every step is done). `?step=found` is an old alias for 3. Browser Back and Forward move between steps; a reload stays put.

Without a step in the URL, the page opens on the first step not done. If the person pressed Next on step 3 earlier in this browser, it opens on step 4 instead.

Done rules, from the server's setup items:

| Step | Items that must be `ok` |
|---|---|
| 2 | `sources` |
| 3 | `profile`, `signature` |
| 4 | `profile`, `signature`, `campaign` |
| 5 | `mailbox` |

Step 3 saves nothing itself; it ticks when the profile is confirmed.

The browser tab title is "{Title} · Step N of 5 · Outbound".

While the step-4 save is running:
- Leaving the page asks for confirmation (`beforeunload`).
- The step buttons, Back and "Later" are greyed out with the tooltip "Wait a moment: your profile and job search are being saved."

### Common layout

- **Left rail (desktop, 200px, sticky) or header dropdown (phones):** the step list.
  - Step 1 "Your workspace" is a plain row, not clickable.
  - Steps 2 to 5 are buttons.
  - Each circle shows the number, a green check (Done), or an attention icon when a required step was skipped behind a ticked one.
  - The line under a step is "Optional" (step 5, not done) or what is missing: "Add your résumé", "Not confirmed yet", "Your name is missing", "Your job search is not saved yet".
  - Legend: "Steps 2 to 4 are needed before any note is written. You can move between steps; what you added stays."
- **Main column:** H1 (focused on step change) and a one-line intro (below), then the step.
- No shared sticky footer. Each step has its own action row.

Counts in the shell: 4 step buttons plus "Save and finish later", so 5 controls.

### Seeker step 1: Your workspace

This step is not part of onboarding. It is done when the workspace is made (`Public.tsx`, another scope). It shows only as a ticked, unclickable row in the step list.

### Seeker step 2: Your résumé (`YourResume` in `SeekerSetup.tsx`, plus `Sources.tsx`)

- H1 "Your résumé".
- Intro: "Upload it, and we read the rest from it: who you are, your work and the jobs to look for. You add what is right with a tap. Nothing is saved until you confirm."

Layout:

1. **Résumé card** (icon, "Résumé"; an **Added** badge in green once counted). About line: "The one thing we need. We read who you are, your work and the jobs to look for from it."
   - Before upload: a file drop box **Choose your résumé, or drop it here**, "PDF or Word (.docx), up to 5 MB". After an error, the label becomes **Try again with another file** and the error line shows. For a scanned file the error adds "…or add two of the other sources."
   - While reading: "Reading your résumé…" (spinner, live region).
   - After upload, an entry row:
     - File name.
     - What was read: "12,400 characters read", or the "We read:" glance: name · "Role at Employer" · "N years" · skills.
     - "Not right? You check every line on the next step."
     - **Remove** (ghost, small).
   - If removing would leave a confirmed profile with too little: inline alert "Your profile is drafted from this. Without it there is too little to draft from." with **Keep** and **Remove anyway** (both ghost).
   - Per entry: "Removing…" or "Reading again…", an error line, and **Try again** (link-button, for a failed URL source).
2. **"Found in your résumé" banner** (`FoundAll`, primary-tinted). Only when the résumé names links not yet added.
   - Text: "Found in your résumé: GitHub, LinkedIn, website. They make the suggestions better: add them in one go, or one at a time under “Add more sources”."
   - **Add all found (N)** (primary, Plus icon). Progress "Adding i of N…"; failure "One could not be added. Try it again under “Add more sources”."
3. **Add more sources (optional)** (`<details>` card; closed unless something is added, or the person pressed Next without a résumé). Summary sub-line: "{n} added", or "GitHub, a website, your LinkedIn PDF or other documents make the suggestions better". Inside, a 2-column grid:
   - **GitHub** card ("What you build and the languages you use, from your public repositories."):
     - "Found in your résumé" list with **+ Add** per link (secondary small).
     - Form **GitHub username** (input, placeholder "e.g. your-username") with **Add** (secondary; disabled when empty; Enter submits).
     - After the first one: **+ Add another** (ghost), which opens the form with **Cancel** (ghost; Escape also cancels).
     - At the limit: "{limit} is the most. Remove one to add another."
     - Entries with Remove, as above. GitHub shows "N public repositories".
     - While adding: "Reading your GitHub profile…"
   - **Website** card ("Your projects and writing in your own words, such as a portfolio or a blog."). Same controls; the input is **Website address** ("e.g. https://your-site.com"); while adding, "Reading your website…"; entries show "We read: {about}".
   - **LinkedIn** card ("Your work history, read from a PDF of your profile."):
     - "Found in your résumé" Add.
     - **LinkedIn address** input plus **Add**.
     - A disclosure **Upload your LinkedIn profile as a PDF** (opens a compact file box "Choose the PDF, or drop it here", "On LinkedIn: your profile → More → Save to PDF.").
     - Note: "We show the address on your proof-of-work page, so a reader can find you. We never open or read it: your profile is drafted from the PDF."
     - While adding: "Saving your LinkedIn…"
   - **Other documents (optional)** (a quieter full-width row):
     - Text: "More detail for your profile, such as a project write-up. They add to your résumé and never stand in for it. Leave out anything an employer keeps confidential."
     - A multi-file box **Choose files, or drop them here** ("PDF, Word, text or Markdown, up to 5 MB each").
     - A queue of files being added, each "Waiting" or "Reading…", or failed with **Dismiss** (ghost).
     - Entries with Remove.
     - Limit note.
4. **Action row:**
   - A status dot (green or amber) and text:
     - "Still reading…"
     - "Upload your résumé to go on. No résumé? Two of the other sources work too."
     - "Your résumé is enough; other sources make the suggestions better."
     - "Ready."
     - The text turns attention-coloured after a press that cannot proceed.
   - **Keep my profile** (secondary). Only when the profile is already confirmed and no unconfirmed draft is kept; goes to step 4.
   - Or **Read again** (secondary). Only when a draft is kept; drafts again.
   - **See what we suggest →**, or **Next: what we suggest →** when a draft is kept. Primary when ready, secondary-looking and `aria-disabled` otherwise. Pressing it when not ready only highlights the reason. When ready, it starts a draft (unless one is kept) and opens step 3.
   - There is no Back button on this step.

Auto behaviour: when a résumé arrives while this step is open and nothing is drafted, it drafts and moves to step 3 without a press.

States: error (`Problem`); skeleton cards while sources load.

Counts on first load, nothing uploaded: 1 file box, 1 closed disclosure, 1 next button, plus the shell (about 8 controls). With the disclosure open: about 6 inputs or file boxes and 6 to 8 Add buttons.

Clutter and confusion:
- **Three ways to add the same found link:**
  - "Add all found (N)" in the banner;
  - "+ Add" in each card's "Found in your résumé" list;
  - typing it into the card's own input.
  The code says it is deliberate ("each card still offers its own").
- **LinkedIn has two inputs in one card** (an address and a PDF upload), and a note saying the address is never read. People will wonder why it is asked.
- **"Keep my profile" has an unclear destination.** It sits beside "See what we suggest" and actually means "skip to Check and confirm". "Read again" means "draft again". Neither label says where it goes.
- **The unready next button stays active-looking.** It is only `aria-disabled`, styled secondary but clickable; the click does nothing except turn the hint amber.
- Many very long helper lines per card (about-lines plus the LinkedIn privacy note plus the documents note).

### Seeker step 3: What we suggest (`Suggest.tsx`, `Found.tsx`)

- H1 "Here's what we suggest".
- Intro: "Read from your sources, each with where it comes from. Tap what is right to add it, or add everything at once. Nothing is filled in for you, and nothing is saved yet."

**Alternative states (whole step):**
- Drafting (`Drafting`):
  - Heading "Reading your résumé".
  - Text: "We are reading your N sources and noting where each fact comes from. This takes about 20 seconds. You can stay here or reload the page: the draft carries on, and what we suggest opens here when it is ready."
  - One spinning chip per source, and a skeleton.
- Draft failed: attention callout "We could not read your résumé this time". The reason is one of:
  - "We could not draft your profile this time. Try again, or fill it in yourself on the next step."
  - "Drafting is not available right now…"
  - "…already drafted five times in the last day…"
  - Actions: **Try again** (secondary; hidden for the daily limit and for no model) and **Fill it in myself** (primary; goes to step 4 with nothing filled).
- Nothing read yet: a card with "Nothing is read yet. Upload your résumé: what we read in it is suggested here, each value with its source, for you to add with a tap." and **Go to Your résumé** (primary).
- Loading: skeleton. Error: `Problem`.

**Main state, top to bottom:**

1. **Sources strip:**
   - One pill per source: icon, name ("Résumé", "GitHub · {user}", a site host, "LinkedIn", "Document") and the count of facts read. Attention-coloured when 0.
   - Link-button **Add more sources (optional)**, which goes back to step 2.
   - Counter "**N** added · **M** to answer".
   - **+ Add everything** (primary). Shown while any field has suggestions waiting.
   - Note when a source gave nothing: "We could use nothing from {source}."
2. **One card per server section.** The labels come from the server (`outbound/domain/suggestions.py::SECTIONS`): **About you**, **Your work**, **Your job search**.
   - Header: section label plus "x of y added".
   - **+ Add all** (secondary small), or the status "✓ All added".
   - Rows, in server order (labels from the server):
     - About you: Name, Headline, Years of experience, Where you live.
     - Your work: What you do, Skills and tools, Achievements, Links.
     - Your job search: Roles you want, Job titles to write to, Where to look, Company size, Kind of company, What to avoid, Notice period, Overlap hours.
   - Short fields sit two to a row on wider screens.
3. **Per-row controls** (`Row`). There can be many per row:
   - Label (h3).
   - Tags:
     - **Pick one** (attention), with "Your sources disagree. “Add all” takes the first, the one more of them give."
     - **Needed** (required and nothing found).
     - **Not in your sources** (neutral).
   - A shared **source chip** (for example "Résumé +2"). Hover or focus shows a popover "Where {field} comes from", with the source, value and an exact quote: "Read word for word in your source. Click to keep this open." A click pins it: "Kept open. Click the chip or press Esc to close." On phones a tap opens a bottom sheet with a **Close (X)** button.
   - **Suggestion chips** (toggle buttons; "+" when off, "✓" when on). One per suggested value; tapping adds or removes. Each may carry its own source chip or a "reason" pill (for example the derived reason text), or a **You** pill for values the person typed.
   - **Roles you want** groups its chips under the sub-headings Your current role, From your résumé, Same line of work, Related. A "Related" chip shows a tooltip with why it is related.
   - **Achievements**: a bordered list. Each row has the sentence (first figure highlighted), a source chip, and an **Add** / **Added** toggle.
   - Long text (What you do): the chip is clamped to 4 lines, with **Show all** / **Show less**.
   - Folding: **Show N more** / **Show fewer** (Links, Achievements: first 3). On phones, **Show N more** after 4 chips for word lists.
   - **From where you live** chips (Where to look; derived from the location, never auto-added), with a reason line.
   - Quick answers (when nothing was found), for example years, notice periods ("Immediately", "15 days", "30 days", "60 days", "90 days"), and overlap as a two-part pick: hours chips, "with", then zone chips (UK, EU, US).
   - "It does not matter" chips: **Anywhere**, **Any size**, **Any kind**, **Nothing to avoid**.
   - **More** (more quick answers; Kind of company and What to avoid show 4 first). **More places** / **More choices** (fixed option sets over 6).
   - **+** (dashed square; aria-label "Add your own {field}"). Opens an inline input with **Add** (secondary small). Or **Type it** (link) when typing is the only way.
   - A reasons line under list fields (for example why titles were suggested).
4. **Still to answer** card (fields nothing could say):
   - Tag **To answer** and the note "Nothing in your sources says. One tap each, or leave them empty."
   - The same row controls; "Needed" only on required ones.
5. **Sticky bottom bar:**
   - Status: "N fields with suggestions to add.", or "M to answer: one tap each, or leave them empty.", or "Everything is added."
   - "Nothing is saved until you tick “Everything here is true” on the next step." (hidden on phones)
   - **← Back** (secondary; hidden on phones).
   - **Next: check and confirm →**: secondary while suggestions are waiting, primary when none are. It puts what was added into the step-4 form (no save).

Storage: picks are kept in `localStorage` per draft (`outbound.seeker-suggest.{workspace}`).

Counts in a typical state (one résumé, sixteen fields): 1 source pill, the "Add more sources" link, Add everything, 3 Add all buttons, about 16 "+" buttons, 40 to 90 suggestion or quick-answer chips, 5 to 15 source chips, several Show more, More and Any buttons, Back, and Next. Easily **80 to 130 interactive elements** on one screen.

Clutter and confusion:
- **Highest density in the app's onboarding.** Every field offers up to seven kinds of control (suggestion chip, source chip, reason pill, quick answer, "any" answer, More, +). Four bulk levels overlap: per value, "Add all" per section, "Add everything", and the per-row "Add all takes the first" rule explained in text.
- **"Pick one" is not enforced.** The field is single-value, but the explanation says "Add all" takes the first: two contradictory instructions side by side.
- **Two confirms for one set of answers.** Nothing on this step is saved, yet it looks like a form to complete; the person then sees the same answers again as open fields on step 4. It is a double pass.
- **Labels change between steps 3 and 4:**

  | Step 3 | Step 4 |
  |---|---|
  | About you | You |
  | Skills and tools | Skills |
  | Where you live | Where you live now |
  | Job titles to write to | Job titles to write to, best first |

  On the gate's form, "Where to look" becomes "Where".
- The step name changes too: the step list says "What we suggest", the H1 says "Here's what we suggest", and the code and comments call it "What we found".
- **The Next button looks wrong when there is work left.** It is secondary while suggestions are waiting, so the most visible primary action is "Add everything", which pushes people to accept every suggestion.
- Three tag vocabularies for missing data: "Needed", "Not in your sources", "To answer". Step 4 adds a fourth: "Not in your sources: add it or leave it empty".

### Seeker step 4: Check and confirm (`Confirm.tsx::CheckAndConfirm`, `Profile.tsx`)

- H1 "Check and confirm".
- Intro: "What you added, in open fields. Correct anything, tick that it is true and save: your notes to companies quote it, and your job search starts from it."

On first open without Next on step 3, the fields are filled from step 3's picks (possibly nothing), never from the raw draft.

Layout (three cards, then the assistant, then a sticky bar). Every field may carry a badge beside its label: an origin chip ("Résumé +1", a reason pill, or **You**), **Required**, or **Not in your sources: add it or leave it empty** (attention).

1. Card **You**:
   - Name (input; error "Write your name.")
   - Headline (input; "e.g. Backend engineer who builds data pipelines")
   - Years of experience (numeric; "Use a whole number from 0 to 60.")
   - Where you live now (input; "e.g. Lisbon, Portugal")
2. Card **Your work**:
   - What you do (auto-height textarea; error "Say what you do, in a few sentences.")
   - Achievements (textarea; "One per line. Only what you can show."; max 30 lines)
   - Skills (tag input; Enter or comma adds, Backspace removes, × per tag; "e.g. Go, PostgreSQL")
   - **Links** (tag input, max 6; "Optional. Your GitHub, website or LinkedIn address.")
3. Card **Your job search**:
   - **Roles you want** (`PickMany`, max 10; badge Required; hint "The jobs you would take."; error "Add at least one role.").
     - Groups: From your profile, Your current role, From your résumé, Same line of work, Related, More in your line of work.
   - **Job titles to write to, best first** (`PickMany`, max 12; Required; "Who we write to at each company, tried in this order."; error "Add at least one job title to write to.").
     - Groups: "Usual for your roles" and "More people to write to", or the generic Engineering leaders / Founders / Recruiting.
   - **Where to look** (checkbox pills; "Pick none to look anywhere. Remote finds remote jobs."). The 14 places: Remote, India, United States, Europe (anywhere), Germany, Netherlands, Ireland, United Kingdom, France, Spain, Portugal, Sweden, Poland, Switzerland.
   - **Company size** (`CompanySize`): chips **All sizes**, **Start-ups** ("Fewer than 200 people"), **Scale-ups** ("200 to 2,000 people"), **Large companies** ("More than 2,000 people or listed"). Note: "We only suggest companies of the sizes you pick. Big companies' engineering teams in India and Europe are included when you choose Large."
   - **Kind of company** (input; "Optional."; "e.g. startups that build developer tools")
   - **What to avoid** (input; "Optional."; "e.g. agencies, gambling")
   - Notice period (input; "e.g. 30 days")
   - Overlap hours (input; "e.g. 4 hours with Europe"; hint "Hours your working day overlaps a team's, e.g. 4 hours with UK time")
4. **Use your own chat assistant** (`OwnAssistant`, a closed `<details>` card; sub-line "ChatGPT, Claude or Gemini fills it; you check it", hidden on phones). Inside:
   - "1. Copy this prompt into your assistant, then paste your résumé or LinkedIn text there. It answers with JSON."
   - A scrollable monospace box with the full prompt (`lib/profilePrompt.ts::PROFILE_PROMPT`, 16 keys with explanations).
   - **Copy the prompt** (secondary small), which becomes **✓ Copied**.
   - "2. Bring its answer back. It fills the form below for you to check; nothing is saved until you save."
   - **Upload JSON** (link-styled file input; error over 100 KB "This file is larger than 100 KB. A profile is much smaller.").
   - **Paste JSON** (textarea; placeholder `{"signature_name": "…"}`).
   - **Fill the form** (secondary small; disabled when empty).
   - Results:
     - "Nothing was filled.", followed by per-key errors ("should be text", "should be a list of text", "should be a whole number from 0 to 60", "This is not valid JSON. Copy the assistant's whole answer, from { to }.", "The JSON must be one object…").
     - Or "Filled N fields. Check each part, then save.", with "Left out, not part of a profile: {keys}."
5. Error area (profile save, search save, brief).
6. **Sticky bar:**
   - Progress line (visible only while busy): "Saving your profile (1 of 3)…", "Saving your job search (2 of 3)…", "Writing what we look for from your answers (3 of 3). It can take up to a minute; please stay on this page. (N s)".
   - **← Back** (secondary; hidden on phones; disabled while busy).
   - Checkbox **Everything here is true**. Line under it: "One save: your profile and your job search. Nothing was saved before this." Error: "Tick this once you have checked every line."
   - **Save and continue** (primary, submit). While busy it reads **Saving…** or **Writing what we look for…** and cannot be pressed again.
   - Enter in a text box does not submit.

On success: the profile is saved (and confirmed), the search saved, the brief written, and the page moves to step 5. A failure stays here and focuses the first invalid field.

Counts: about 15 fields (2 pickers, 3 tag or chip groups, 14 place pills, 4 size chips), 1 closed disclosure, checkbox, Save, Back, and the shell. About **35 to 45 interactive elements**, plus picker suggestion lists (6 shown, then **Show all (N)**).

Clutter and confusion:
- **Repeats step 3.** The same sixteen answers are shown again with different controls (pickers and pills instead of chips). It is the second time the person reviews them.
- **The chat-assistant fallback comes too late.** Its prompt, paste box, upload and "Fill the form" sit on the confirm step, after a draft has already been made. It competes with the save and can overwrite what was just checked.
- **The trust tick is separate from the save.** "Everything here is true" plus "Save and continue" is two actions for one decision. Sellers confirm with the button alone.
- **"Where to look" is long and narrow.** Its 14 fixed places mix one region ("Europe (anywhere)") with European countries. The company-size note mentions India and Europe specifically.
- "Headline" (seeker) is "Your title" for a seller; "Achievements" is "Proof points" for a seller.

### Seeker step 5: Mailbox (`Mailbox` in `SeekerSetup.tsx`, embedding `Mailboxes`)

- H1 "Connect your mailbox".
- Intro: "Each note you approve is saved as a draft in this mailbox. Nothing is sent until you press Send there yourself. You can skip this for now."

Content (job-seeker variant of `Mailboxes`):
- No info callout.
- Card **Connect a mailbox** ("The one you write from. Its password is stored encrypted.") with buttons **Microsoft 365 / Outlook**, **Google Workspace / Gmail** and **Other mail (IMAP)**. With no mailbox yet, the Google button (or the only one offered) is primary.
- An empty list shows nothing.
- Each connected mailbox card has the same actions as a seller's: Test, Pause/Resume, Who signs, Make default, Disconnect.
- For free-mail domains: "Nothing to set up for {domain}: your mail provider looks after it." For other domains, the DNS tiles (MX/SPF/DKIM/DMARC) and Check DNS.
- Dialogs as in seller step 5, with seeker wording:
  - IMAP placeholders "you@example.com" and "imap.example.com".
  - Who signs: "Notes drafted in this mailbox are signed like this. Anything left empty uses Settings → Your profile.", Greeting option "Same as your profile", and the field "Notes you have written".

Footer row:
- **← Back** (secondary).
- **Finish setup** (primary) once a mailbox is connected, else **Do this later** (ghost).
- Either one goes to step 6 when every step is done; otherwise it goes to Today (`/`).

Clutter and confusion:
- **Same management overload as the seller's step 5**, for a job seeker who usually has one Gmail account.
- **"Do this later" has two exits.** The header's "Save and finish later" sits on the same screen; both go to Today.

### Seeker step 6: You are all set

- H1 "You are all set"; line "Outbound works from here. You check every note."
- One control: **Go to Today →** (primary link).
- The header has no "Save and finish later" (`finished`).
- Reachable only through `?step=6` once every step is done.

Note: this is much lighter than the seller's Celebration (no confetti, no tour button, no next-steps list). The two kinds end differently.

---

## Job-seeker gate (`SeekerGate.tsx`), shown in place of app pages

Who: job seekers, inside the app shell (`CampaignGate`). It covers every page except settings, onboarding and campaigns until the job search is saved.

**Before setup reaches step 4** (`earlier`):
- H1 "Finish setting up".
- Small line: "Step N of 5 is next. The rest opens once setup is through Check and confirm."
- A `Steps` row (5 dots with names; names hidden on narrow screens except the current one).
- Non-admin: callout "An admin has to set this up" / "This workspace has no job search yet."
- Admin: card "Next: {step name} ({missing})", with a reason line:
  - Step 2: "Everything is suggested from your résumé. Nothing else can start before it."
  - Step 3: "What we read in your résumé is waiting: add what is right, then confirm it once."
  - Button **Continue setup: {step name} →** (primary), linking to `/onboarding?step=N`.

**Profile confirmed but no job search** (`WantForm`, save label **Save my job search**):
- H1 "What are you looking for?"; line "The rest opens once this is saved."
- **Start from an example** "(optional: it fills the form, and you can change anything)". Three toggle cards (tooltip shows a line):
  - **Funded AI startups, backend, remote**
  - **Indian product startups, Bengaluru or remote**
  - **European startups hiring across borders**
  - A filled card shows a check. Roles already chosen are kept.
- Card:
  - **Roles you want** (`PickMany`; Required; "The jobs you would take. Pick from the list or type your own.").
    - Groups: From your profile, Engineering, AI & data, Leadership.
  - **Where** (the 14 pills; "Pick none to look anywhere. Remote finds remote jobs.").
  - **Company size** (4 chips plus note).
  - **Job titles to write to, best first** (`PickMany`; Required).
    - Groups: Engineering leaders, Founders, Recruiting.
    - Default values: CTO, VP Engineering, Head of Engineering, Founder.
- Fold **More filters (optional)** (closed). Its summary shows the current values, or "Kind of company, stage, stack, what to avoid".
  - Kind of company (input)
  - **Company stage** (pills Seed, Series A, Series B, Series C or later; "None means any stage.")
  - Your stack (tag input)
  - What to avoid (input)
  - Anything else (textarea; only when saved text did not parse)
- Fold **See what we look for** (closed; only once a brief exists; summary is the brief summary). `BriefView` shows the summary and the lists Must have, Good signs and Leave out, with the link **Change any of it** (goes to `/campaigns`).
- Progress line while busy: "Saving what you want (1 of 2)…", then "Writing what we look for from your answers (2 of 2)… (N s)".
- **Save my job search** (primary), which becomes "Saving…" or "Writing what we look for…".

Counts: 3 starter cards, 2 pickers, 14 place pills, 4 size chips, 2 folds, Save. About 25 controls up front.

Clutter and confusion:
- **A second, different form for the same job search.** The gate's `WantForm` and step 4's `CheckAndConfirm` save the same fields with different layouts and labels:

  | Field | Gate | Step 4 |
  |---|---|---|
  | Places | Where | Where to look |
  | Company stage | yes, in More filters | absent |
  | Stack | "Your stack", in More filters | "Skills", in Your work |
  | Starter templates | yes | absent |
  | Progress steps | "1 of 2" | "1 of 3" |

- **The starter templates are region- and stack-specific** (AI backend, India, Europe), so they are irrelevant to most people, and they appear before the form.
- **Two names for the brief:** "See what we look for" here, and "This is who we will look for" on the seller's step 3.

---

## Job-seeker "first companies" panel (`FirstCompanies.tsx` plus `OwnCompany.tsx`)

Where: rendered on the job-seeker **Today** page (`SeekerToday.tsx`), not inside onboarding, although the file sits under `pages/onboarding/seeker/` and its comment still calls it "Step 5". It shares `useFirstSearch` with the seller's step 4.

1. **Search card:**
   - Search icon and "Find up to 10 companies that fit what you want. Each search uses some of your AI credits."
   - Button:
     - **Start search**, or **Search again** after a finished run. Primary, or secondary when `quiet` (something found or running). Disabled with no credit, with the engine stopped, or while a run is working.
     - Or **Confirm your profile first** (primary) when the profile is not confirmed and `onProfile` is given, with the line "Every note is written from your profile, so the search starts once you confirm it." or the server's refusal.
   - "No search can start right now: your AI credits have run out, or the engine is stopped."
   - Error or refusal alert.
2. **Run card** (when a run exists):
   - Title: "Waiting to start", "Searching now" (spinner), "The search has finished" or "The search stopped".
   - Link **See this search** (to `/runs/{id}`).
   - Status line, one of:
     - "The search starts soon."
     - "{phase} N companies checked so far, M added." Phases: "Looking for companies.", "Checking which ones fit you.", "Researching the companies that fit."
     - "The search added N companies."
     - "The search found only companies you already have."
     - "The search found no new companies that fit."
     - "The search stopped before it finished. You can start it again."
   - For an empty result: "Looked at N companies; none fit." plus up to three reasons (for example "4 did not fit your search, 2 you already have, 1 had no website we could find."), and **Widen my search** (secondary small; only when `onWiden` is passed).
   - Company list: the name, the reason or domain, and a verdict chip. The words are:
     - Added
     - Fits, kept for the next search
     - Fits, no website found yet
     - You have it already
     - Does not fit
     - Checked again in the next search
3. **Your own companies** card (`OwnCompany`):
   - Building icon, H2, and the link **Add several at once** (to `/targets`).
   - Input **A company you already have in mind (website)** ("e.g. acme.com"), with **Add** (secondary; busy while adding).
   - Help: "We research it and find who to write to, as we do for a company the search finds."
   - Refusals:
     - "We could not tell which company this is. Check it under Needs attention."
     - "Not added: {reason}."
   - Adding starts a manual run unless one is already running.
   - A list of the last 5 companies added by hand, each with a status chip (job-seeker lead-status words; pulsing while being worked on).

Clutter and confusion:
- **A third verdict vocabulary.** `FirstCompanies.VERDICT` ("Checked again in the next search", "Fits, no website found yet") differs from `status.ts::candidateVerdict` (seller: "Not judged yet, checked again next run", "Fits, no website yet") and from its own seeker override in `status.ts` ("Not judged yet, checked again in the next search").
- **The same link has different names:** "See this search" (seeker) and "Watch this run" (seller); "Start search" and "Find 10 companies now".
- **The file's home is misleading.** It lives in onboarding but is a Today widget.

---

## Job-seeker Settings → Your profile (`SeekerSettings.tsx`), parts shared with setup

Not part of the setup flow, but built from the same parts. Listed so the designer sees the overlap.

- Non-admin: "Your profile is changed by an admin of this workspace."
- `DraftNote`, which can show:
  - "Drafting your profile": "We are reading your sources. This can take a minute; the form opens here when it is ready."
  - "No draft this time", with the reason and **Try again**.
  - "We drafted this from your sources. Correct anything that is wrong.", with **Draft again**.
  - "✓ Confirmed {day}", with **Draft again** or **Draft my profile** (secondary small, Sparkles icon; disabled when the sources are not enough).
- `OwnAssistant` (same as step 4).
- `ProfileParts`: cards **You**, **Your work**, **Looking for**, **More**, **How notes sound**.
  - Each card shows its values as text, with **Change** / **Close** (ghost small; locked open while a field in it has an error or is not found).
  - Looking for: Roles you want, Where you want to work, Notice period, Overlap hours, What you want from the note.
  - More: Your field, Industries you know or want, The work you want in one sentence, Strengths.
  - How notes sound: Greeting select ("Hi Jane," / "Hello Jane," / "Dear Jane,") and 4 "Past note" textareas ("Optional. Read for tone, never copied.").
  - Postal address joins "You" only when country rules are on ("Country rules are on, and some countries' footers print it.").
  - Sticky bar when anything changed or nothing is confirmed: the **Everything here is true** checkbox ("Saving confirms every part.") and **Save my profile**.
  - Toast on success: "Profile saved and confirmed".
- Section **What we read about you** (`Section`, open when sources are not ready; summary "{n} added" or "Add your résumé"), with all `SourceCards` (Résumé, GitHub, Website, LinkedIn, Other documents).

Clutter note: **Settings holds many more profile fields than setup.** Setup shows 4 parts' worth of fields; Settings adds Looking for, More and How notes sound. "Where you want to work" (Settings), "Where to look" (step 4) and "Where" (gate) are three labels for overlapping ideas: one is free text for the note, the others are the search filter.

---

## Shared input components

### `PickMany` (`ui/PickMany.tsx`): roles and job titles

- **Chosen chips, in order** (list "Chosen, best first"). With 2 or more values each chip has:
  - **↑ Move up** and **↓ Move down** (hidden on phones, so order cannot be changed on a phone);
  - **× Remove**.
- **Search box** (combobox). Placeholders: the given one, "Search or add another", or "Up to {max}" (disabled when full).
- **Suggestion list** (always visible under the box when there are options, not a popover):
  - Group sub-headings;
  - option chips with + or ✓ (toggle);
  - **Add “{typed}”** for a new value;
  - **Show all (N)** / **Show fewer** after 6.
- Keyboard: arrows move, Enter adds or removes, a comma adds the typed text, Escape clears the search, Backspace in an empty box removes the last chip.

Clutter: the suggestion list is always open, so each picker is a box plus a block of 6+ chips. On step 4 two pickers stack (Roles, then Titles), so about 12 or more suggestion chips are visible before anything is typed.

### `CompanySize` / `ChoiceChips` (`ui/CompanySize.tsx`)

- Checkbox chips: **All sizes** (exclusive, an empty value), **Start-ups**, **Scale-ups**, **Large companies**, each with a size line.
- Picking all three turns back into "All sizes".
- Fixed note (`SIZE_NOTE`) under it.
- Used on step 4, the gate, and `SeekerJobSearch.tsx`.

### `fields.tsx`

- `FormField`: label, badge on the right, hint or error under it.
- `Required`: muted text "Required".
- `TagInput`: Enter or comma adds; × per tag; placeholder "Add another" once one exists.
- `Pills`: checkbox pills. A saved value no longer offered still shows so it can be removed.
- `FileBox`: a dashed drop zone wrapping a real file input; drag-over highlight.

### `lib/profilePrompt.ts`

- No UI of its own. It supplies the copyable prompt and the JSON checks for "Use your own chat assistant".
- The prompt lists 16 keys, using the file's internal key names (`signature_name`, `case_studies`, `value_propositions`, …). The JSON the person pastes therefore uses internal names that differ from the screen labels ("Achievements" is `case_studies`).
- Error strings are listed under step 4.

---

## Cross-cutting clutter and confusion (scope E)

1. **The two kinds have opposite flows for the same job.**
   - The seller has 5 steps in a rail with a welcome and a celebration. Steps save one by one. There is a global footer with Back and Skip or Continue, and the step is not in the URL.
   - The job seeker has 5 steps where step 1 cannot be clicked. The step is in the URL. Each step has its own action row, nothing saves until step 4, and the end screen is bare.
   - Shared parts (the frame, the mailbox step, the first search) behave differently in each.
2. **Forward actions are duplicated everywhere.** The seller has an in-form save plus the footer Continue or Skip plus the rail. The seeker has "See what we suggest" or "Keep my profile" or "Read again" on step 2, "Add everything" plus Next on step 3, and the tick plus Save on step 4.
3. **Field names change between screens** (with evidence):
   - Where you live / Where you live now
   - Skills and tools / Skills / Your stack / Technologies
   - Where to look / Where / Where you want to work / Where you sell
   - Achievements / Proof points
   - Headline / Your title
   - About you (seller narrative) / About you (seeker section) / You
4. **The brief has many names:**
   - brief
   - "This is who we will look for"
   - "See what we look for"
   - "Who we look for"
   - "What we look for"
   - ideal customer
   - "Who to reach"
   - campaign / job search
5. **Advanced or operational controls appear during setup:**
   - research questions;
   - the 5 legal fields with a per-country footer preview (country rules are off by default);
   - mailbox Test, Pause, Make default, Who signs and Disconnect;
   - DNS records;
   - a JSON import with a copied prompt.
6. **Decorative or untrue elements:**
   - a goal choice that is never used;
   - "Country rules are applied for you.";
   - a fake Approve button;
   - a promise card that rotates every 6 seconds;
   - confetti and an orb;
   - "Save and finish later" on the "Your engine is ready" screen.
7. **Long helper text.** Nearly every field, card and step has a sentence or two. Step intros, promise cards, Pick-one explanations, the LinkedIn privacy note, document confidentiality, and "Nothing is saved until…" lines (repeated on steps 2, 3 and 4) add up.
8. **Links that leave the full-screen setup without a way back:**
   - "Edit the full brief"
   - "Add leads"
   - "Watch this run"
   - "See the leads"
   - "Change any of it"
   - "Add several at once"
   - Settings → Limits and Settings → Sender profile mentions
