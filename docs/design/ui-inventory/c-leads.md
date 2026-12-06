# Part C: the leads list and one lead's page

Scope: `web3/src/pages/Leads.tsx`, `web3/src/pages/LeadDetail.tsx`, `web3/src/pages/LeadJourney.tsx`, and the parts they use: `components/OpenRoles.tsx`, `LeadOutcome.tsx`, `LeadPlan.tsx`, `PolicySkip.tsx`, `SkipCheck.tsx`, `FitBadge.tsx`, `StatusBadge.tsx`, `DirectoryCard.tsx`, `ui/FindPeople.tsx`, `ui/lead.tsx`, `ui/WritingQuality.tsx`. The lead page also shows `components/LinkedInDraft.tsx` (`LinkedInDraftCard`) and `components/ProofPage.tsx` (`ProofSection`), and the job seeker's guide rows from `pages/SeekerGuides.tsx` (`CompaniesGuide`, `CompanyGuide`). Those are described here only as they appear on these screens.

How to read the wording: "seller" is a `seller` workspace and "seeker" is a `job_seeker` workspace. Where they differ, the seller's wording comes first and the seeker's follows as **seller / seeker**. Values in `{braces}` are filled from data (for example `{company.name}` and `{domain}`).

Who sees it: no control on these screens is gated by the workspace role (admin or member). The server checks each action's permission. The client hides some controls only for **staff viewing a workspace read-only** (`isViewing(workspace)`, which is true when the person has no role in the workspace, for example a superadmin reading it). This document says where a control is hidden for them. Many destructive or paid controls are **not** hidden for them (see the clutter notes).

Shared visual vocabulary used throughout:

- **StatusBadge** (`components/StatusBadge.tsx`): a pill with a dot and a word in one of five colour families: working (in progress), attention, good, stopped (grey), error. It is never colour alone.
- **Chip** (`ui/core`): a small coloured tag with the same families plus `primary` and `neutral`.
- **FitRing** (`ui/viz`): a ring gauge of the fit score, 0 to 100.
- **FitBadge** (`components/FitBadge.tsx`): the score as a small mono tag. Above 75 it is "hot" and gets a flame on an amber background. Otherwise it is grey. Its tooltip says "Hot lead: a fit score above 75. Its email always waits for you in Review." / "Best match: a fit score above 75. Its note always waits for you in Notes ready.", or "Cold lead: a fit score of 75 or lower." / "A fit score of 75 or lower." It shows nothing when there is no score.
- **LeadIcon** (`ui/lead.tsx`): the company's favicon from DuckDuckGo's icon service. It falls back to an initials avatar when the domain is not plain or the icon fails to load. Size `md` (36 px) is used in rows and size `lg` (48 px) in the page header.
- **Collapsible Card** (`ui/compat.tsx::Card`): the title row is a button with a chevron. The subtitle stays visible when the card is closed, so it acts as a one-line summary. Inside a `Sections` wrapper (the lead page uses one), **collapsible cards open one at a time: opening one closes every other**. `defaultOpen` takes the single open slot only if nothing else has. `forceOpen` takes it when its condition turns true.
- **StartNow** (`ui/compat.tsx`): a small secondary button labelled **Start now**. It starts a manual run so the person does not have to wait for the 15-minute tick. It has three other states. After a click it says "Started. Follow it" (with a link to the run). While a run is already queued or running it says "A run is already working; it, or the next one, picks this up." For staff viewing read-only it shows nothing.
- **Problem**: a red error box built from an API error.
- **Confirm**: a modal with a title, body, a Cancel button and a confirm button. A `typed` variant makes the person type a value first.

Status vocabulary (`lib/status.ts`):

- **Lead status** (`leadStatus`), seller / seeker where they differ: New; Researched; Qualified / Fits; Contacts found / People found; Email ready / Address found; Ready to approve / Note ready; Held; Approved; In sequence / Draft in your mailbox; Replied; Completed; Disqualified / Does not fit; Rejected; Suppressed / Do not contact; Failed.
- A **failed** lead's chip is rewritten by `companyStatus()`:
  - screened out: "No decision-maker found" / "Nobody right to write to", or "No email we could prove" / "No address we could prove" (grey);
  - LinkedIn-ready: "Hot: message on LinkedIn" / "Message on LinkedIn", or "Message on LinkedIn" (green);
  - stopped: "Stopped after {n} tries" (red);
  - still trying: "Looking again (try {a} of {n})" or "Trying again (try {a} of {n})" (working).
- **Hold reasons**, each with a label, a "why" and a "fix":
  - Country unknown;
  - Company type unknown;
  - Consent required;
  - Catch-all resolving / Address being checked;
  - Catch-all unverified / Address not proven;
  - Messaged on LinkedIn;
  - Needs you.
- **Email status**: Valid; Catch-all resolved / Proven; Unverified; Catch-all pending / Being checked; Catch-all unverified / Not proven; Unknown; Invalid.
- **Message state**: Waiting for review / Waiting for you; Approved; Rejected; Drafted; Sent; Bounced; Cancelled.
- **Vendor call outcome**: Hit; Miss; Error; Cache hit, free; Blocked by cap.
- **Journey stage names**:
  - seller: Intake, Research, Qualification, People, Email address, Copy, Review, Draft and outreach;
  - seeker: Added, Research, Fit check, People, Work address, Note, Your check, Draft in your mailbox.

---

## Leads list (Leads / Companies)

**Route:** `/w/{slug}/leads`. Every filter lives in the URL search params (`router.tsx::LeadsSearch`):

| Param | Meaning |
|---|---|
| `q` | search text |
| `status` | lead status |
| `hold` | hold reason |
| `view` | `hot` |
| `bucket` | `ready`, `working`, `decision`, `done` or `screened_out` |
| `sort` | `newest` (default, left out of the URL), `updated`, `fit`, `name`, `status`, `country`, `source` or `priority` |
| `dir` | `asc` or `desc` |
| `source` | `discovery`, `manual`, `import` or `referral` |
| `country` | two-letter code |
| `fit` | minimum: 60, 70, 80 or 90 |
| `plan` | `any`, `due` or a plan choice |
| `outcome` | seeker only: `any`, `none`, `replied`, `interview`, `not_here` or `no` |
| `roles` | seeker only: `true` (has matching roles) |
| `page` | 1-based page number |

**Who:** sellers and seekers, admins and members. Staff viewing read-only see the page but not **Find more people**.

**How a person reaches it:**

- the sidebar, group "Leads" / "Companies", entry **Leads** / **Companies**;
- the breadcrumb on a lead page;
- the **Back to leads** / **Back to companies** button on a lead that fails to load;
- the seeker's run guide, "See companies";
- the ⌘K palette;
- links elsewhere that carry `?bucket=` or `?status=`, such as a deleted lead redirecting here.

**Purpose:** every company the workspace has, 25 to a page, which the person can filter, sort and open. For a seller it also shows how far along the pipeline each lead is.

### Layout, top to bottom

1. **Page header**
   - Title: **Leads** / **Companies**.
   - Subtitle:
     - seller: "{total} companies", "{total} matching companies" when filtered, or "Loading…" while loading;
     - seeker: always "Every company found for you." (no count).
   - Header actions, right side:
     - **Find more people** (secondary button, user-search icon). When more than one row is shown, the label adds the count: "Find more people ({min(rows, 20)})". It appears only when the page has rows, and never for staff viewing. Tooltip: "Search the leads shown here (the first 20) for more people: recruiters, a head of engineering, any role. You choose whether to find their email, write a LinkedIn message, or both" (the seeker's tooltip says "companies" and "work address"). It opens the **Find more people dialog** (below) for the first 20 rows of this page.
     - **Add leads** / **Add companies** (primary link with a plus icon, to `/targets`). **For a seeker this button is hidden at the `sm` breakpoint and above** (`sm:hidden`), so it shows only on phones.
2. **CompaniesGuide** (seeker only, `SeekerGuides.tsx`). This one-row guide shows only while the workspace has no companies at all:
   - while a run is live: "Searching, nothing needed", with a secondary link **See the search** (to `/runs`);
   - otherwise: "No companies yet", with a secondary link **Start a search** (to `/runs`).
3. **Saved views** (a row of pill tabs, `role="tablist"`, "Views"). Pressing one replaces all filters with the view's own filters. The count after a label comes from `/api/status` buckets.

   | Seller label | Seeker label | Filters | Count shown |
   |---|---|---|---|
   | Ready for you | Ready for you | `bucket=ready` | yes |
   | Hot (flame icon) | Best matches (flame icon) | `view=hot&sort=fit` | no |
   | Working on it | Working on it | `bucket=working` | yes |
   | Failed leads | Failed companies | `bucket=decision` | yes |
   | Approved & sent | Approved & sent | `bucket=done` | yes |
   | Screened out | Screened out | `bucket=screened_out` | yes |
   | All | All | none | no |

   The active view is the one whose filters exactly equal the URL's. **All** is active only when nothing at all is filtered.
4. **Stage ribbon** (seller only, and only when at least one lead is in a ribbon status). This is a 12 px bar split into coloured segments, one per status (New, Researched, Qualified, Contacts found, Email ready, Ready to approve, Approved, In sequence, Replied). Each segment's width is its share of leads. Every segment is a **button** with no visible text. Its tooltip is "{status label}: {n}". A click sets `status={that}` and clears `view`. The selected segment gets an inset ring. There are up to 9 buttons, all unlabelled.
5. **List card** (`data-tour="leads-list"`)
   - **Filter bar** (grey strip):
     - **Search** input with a magnifier, placeholder "Search by company or website" (its aria label says "Search by company or domain"). It updates the URL 300 ms after typing stops.
     - **Status** select: "Any status", then all 15 lead statuses in the workspace's words. Choosing anything other than "Held" clears the hold filter.
     - **Filters** button (secondary, sliders icon). It toggles the advanced row. A primary-coloured badge shows how many advanced filters are on. The row starts open when any advanced filter is on.
     - **Matching roles** (seeker only): a toggle button with a briefcase icon, `aria-pressed`. It turns `roles=true` on and off, and is highlighted when on.
     - **Sort** select: "Sort: Date added", "Sort: Last changed", "Sort: Fit score", "Sort: Name", "Sort: Status", "Sort: Country", "Sort: Source", "Sort: Priority". Changing it resets the direction.
     - **Sort direction** (secondary icon-only button, an up or down arrow). Tooltip: "Reverse the order".
     - **Clear** (ghost, small, X icon). It shows only when something is filtered and removes every filter.
     - **Advanced row** (when Filters is open):
       - **Hold reason** select: "Any hold", then the 7 hold labels. Choosing one also sets status to Held.
       - **Source** select: "Any source", Discovery, "Added by you", Uploaded, Referral.
       - **Minimum fit** select: "Any fit", "Fit 60+", "Fit 70+", "Fit 80+", "Fit 90+".
       - **Plan** select: "Any or no plan", "Has a plan", "Plan due now", then "Plan: Approve the email" / "Plan: Approve the note", "Plan: Send the LinkedIn message", "Plan: Add a person", "Plan: Retry", "Plan: Wait" and "Plan: Skip".
       - **Outcome** select (seeker only): "Any or no outcome", "Any outcome", "No answer recorded", "Outcome: Replied", "Outcome: Interview", "Outcome: Not hiring in my country", "Outcome: No".
       - **Country** text input, 2 characters, placeholder "Country". It applies only when exactly 2 letters are typed. Otherwise it silently clears the filter.
   - **Error**: a Problem box when the list fails.
   - **Loading**: an 8-row table skeleton. While the next page or filter loads, the old rows stay in place at 60 % opacity.
   - **Empty state**:
     - filtered: title "No lead matches" / "No company matches", body "Try another search or clear the filters." (no button; the Clear button above is the way out);
     - not filtered: title "No leads yet" / "No companies yet", body "Add a company by website, name, email or LinkedIn profile, or let discovery find some." (the seeker's body says "website, name or LinkedIn profile, or let a search find some"), with the link **Add your first lead** (primary) / **Add your first company** (secondary), to `/targets`.
   - **Table**. Sortable headers are buttons with an arrow icon: pressing one sorts by it, and pressing it again reverses. The visible columns depend on the screen width.

     | Column | Sortable | Visible from | Contents |
     |---|---|---|---|
     | Company | yes (name) | always | LeadIcon; **company name link** (to the lead page); domain in mono; " · {country}"; " · P{priority}" when priority ≠ 5 (tooltip "Priority (1 is first)"). Seeker only: a green chip "{n} matching role(s)" and an outcome chip (flag icon, for example "Replied", "Interview", "Not in my country", "Said no"; tooltip "What came of it, saved {ago}"). Phone only: the status chip and hold text under the name. |
     | Status | yes | sm | status chip (`companyStatus`); hold label in amber; blue chip "Plan: {plan label}" (tooltip: the plan note); for a failed lead, the truncated plain error (red if the step broke; a seeker sees it only when it broke) |
     | Stage | no | lg | **StageBar**: 8 small segments (green = done, blue = current, grey = not reached) and the next stage's name, or "Done". Off the main path (held, failed and so on) it says "off the main path". Tooltip: "Next: {stage}" or "All stages done". |
     | Fit | yes | always | FitRing |
     | Contact | no | md | contact name and title, or "Not found yet" |
     | Email / Address | no | xl | email status chip, or "—" |
     | AI credits | no | xl | credits used, right aligned |
     | Changed | yes (updated) | xl | "{ago}" of the last change; tooltip "Added {date}" |
     | (Links, label for screen readers only) | no | sm | **Journey** link (fork icon, 70 % opacity until the row is hovered), to the lead page with `?tab=journey` |
   - **Pager** (only when there are more than 25 rows): "{from}–{to} of {total}", **Previous** (secondary, small, disabled on page 1), "{page} / {pages}", **Next** (secondary, small, disabled on the last page).
   - The list refreshes every 15 s and the bucket counts every 10 s.

### Find more people dialog (from the list)

This is `ui/FindPeople.tsx::FindPeopleDialog` with up to 20 targets. It is described in full under the lead page's People card below. From the list, the title is "Find more people at {n} leads" / "… {n} companies" and the primary button is "Search {n} leads" / "Search {n} companies".

### Counts on first load

Typical seller, 25 rows, wide screen, filters closed:

| Control | Count |
|---|---|
| Header buttons | 2 |
| View tabs | 7 |
| Ribbon segments (unlabelled) | up to 9 |
| Search input | 1 |
| Status select | 1 |
| Filters button | 1 |
| Sort select | 1 |
| Direction button | 1 |
| Sortable column headers | 4 |
| Company name links | 25 |
| Journey links | 25 |
| Pager buttons | 2 |
| **Total** | **about 79 controls** |

A seeker has no ribbon, gets the Matching roles toggle, and has no Add companies button on desktop: about 70 controls. With Filters open there are 5 more selects or inputs (6 for a seeker).

### Clutter and confusion

- **Four overlapping ways to filter by "where a lead is":** the saved views (buckets), the stage ribbon (statuses), the Status select (statuses), and the Hold reason select (which also forces status to Held). Buckets and statuses are two different vocabularies.
  - "Failed leads" (bucket `decision`) is not the same set as Status = "Failed". The failed status also covers screened-out leads and leads ready for LinkedIn, whose chips read "Message on LinkedIn".
  - A person cannot tell which filter is active. The Status select can still show a value after a view tab is pressed (pressing a view replaces every filter, so it is reset), and pressing a ribbon segment deselects every view tab.
- **Sorting has two controls for one thing:** the Sort select with its arrow button, and the sortable column headers. Sorting also silently breaks the **Hot** view, because that view is defined as `view=hot&sort=fit`. Change the sort (from the select or a header) and the Hot tab is no longer highlighted, although the hot filter is still applied (`Leads.tsx::activeView`).
- **The ribbon is unlabelled:** 9 coloured buttons whose meaning lives only in tooltips. That cannot be discovered on touch screens. It also uses status names ("Contacts found", "Email ready", "Ready to approve") while the Stage column beside it uses stage names ("People", "Email address", "Copy").
- **Three names for the pipeline steps on one screen:** status names (ribbon and Status select), stage names (the StageBar column: "Copy", "Draft and outreach"), and bucket names (the views).
- **The Journey link is duplicated** on every row. The row's name link opens the same page, and the page header and tabs also lead to the journey. That is 25 extra links on first load.
- **"Find more people (20)" acts on 20 of the 25 visible rows.** The label says 20, not "this page", and which 20 depends on the current sort. This is a bulk action with no row selection (no checkboxes), so its scope is implicit.
- **A seeker has no Add companies button on desktop** (`sm:hidden`). It is reachable only from the sidebar or the empty state.
- **The seeker's subtitle drops the count** ("Every company found for you."), so a filtered list never says how many matched, except through the pager.
- **Jargon and rarely needed filters up front:**
  - "P{priority}" in rows;
  - "AI credits" per row;
  - "Source" values such as "Referral";
  - the Plan filter with 9 options, including "Any or no plan" next to "Has a plan";
  - the Outcome filter, where "Any or no outcome" and "Any outcome" are nearly the same words.
- **The Country input looks broken:** typing one letter does nothing, and there is no hint that it takes a two-letter code.
- **Inconsistent search wording:** the placeholder says "company or website" and the aria label says "company or domain".

---

## Lead page (one lead / one company)

**Route:** `/w/{slug}/leads/{companyId}`, with `?tab=overview|people|journey|activity` (overview is the default and is left out of the URL; `people` is seeker only). A hash `#add-person` (or any element id) scrolls to that part. For a seeker, a hash on the overview tab switches to the People tab first.

The old address `/leads/{companyId}/journey` redirects to `?tab=journey`.

**Who:** sellers and seekers, admins and members. Staff viewing read-only lose these controls:

- Find more people / Find people again and Check who works here;
- the LinkedIn Remove and Write LinkedIn message buttons;
- the LinkedIn draft actions;
- Check again (open roles);
- the proof-page edit and take-down buttons;
- Start now.

Everything else (Research again, Retry, Edit, Danger zone, person actions) still shows for them.

**How a person reaches it:**

- the company name in the Leads list, or its Journey link;
- the ⌘K palette;
- links from Today, Review, Failed leads, LinkedIn ready, Triage, Runs and the bell;
- the seeker guide's "Open the first";
- the bulk Find people result list.

**Purpose:**

- **Seller:** everything about one company on one long page: what research found and why it scored as it did, the emails written, the people and their addresses, LinkedIn messages, the paid calls made, and what happened. It also holds every fix for a held or failed lead.
- **Seeker:** the same, under three tabs: Fit, People and Activity.

### States before the page renders

- **Loading:** an 8-row skeleton.
- **Error** (for example a 404): a card with a Problem box and the button **Back to leads** / **Back to companies** (secondary, small).

### Header (both kinds)

- **Breadcrumb:** **Leads** / **Companies** (link), then " / {company name}".
- **Title:** a large LeadIcon and the company name (or the domain).
- **Subtitle row:**
  - the domain as an external link with an icon;
  - "Country {code}", or "Country unknown";
  - "Fit" with a FitBadge, or "Fit ?" when there is no score;
  - "Priority {n}" (seller only);
  - "Added {ago}".
- **Header actions:**

  | Label | Type | Shows when | Does |
  |---|---|---|---|
  | **Journey** (fork icon) | secondary link | seller only | opens `?tab=journey`; duplicates the Journey tab |
  | **Research again** (refresh icon) | secondary button | status is not new, in sequence, replied, completed, rejected or suppressed | opens the *Research again* confirm |
  | **Retry** (refresh icon) | primary button; secondary for a seeker unless the lead is in the "decision" bucket | status = failed | `POST /retry`; shows busy |
  | **Override and qualify** | secondary button | disqualified, and not by a country block | `POST /requalify` |

### Seeker guide row (`CompanyGuide`, seeker only, under the header)

One row with a progress bar (share of the 8 steps done) and at most one action. The cases are checked in order:

| Situation | Row text | Action |
|---|---|---|
| A note waits | "The note is ready" | **Read the note** (primary link to `/review?message=…`) |
| Held | "On hold: {hold label}" | none |
| LinkedIn-ready with a drafted message | "No address proven, message ready" | **Open the message** (primary link to the People tab; hidden when already on that tab) |
| Decision bucket | "A step stopped after every try" | none (failed style) |
| Screened out | "Left out", "Nobody right to write to" or "No address we could prove" | none |
| Approved | "Saving the draft, nothing needed" | none |
| In sequence | "The draft is in your mailbox" | none |
| Done | "Nothing is needed" | none |
| Otherwise | "{n} of 8 steps done", or "Working, nothing needed" | none |

### Confirm: Research {company} again?

Opened by **Research again**.

- **Body:**
  - "The next run, within 15 minutes or when you start one, reads their site and searches the news again (a few cents), then checks the fit, the people, the address and writes the email / note afresh."
  - "An email / A note waiting for review or approved but not yet in your mailbox is cancelled. What you set yourself is kept: the name, country, people, addresses and consent. Addresses already found are reused without using AI credits."
- **Buttons:** Cancel, and **Research again** (confirm).
- **States:** busy while saving; a Problem box on error.
- **After success:** the line "Queued for research again, within 15 minutes, or now:" with **Start now** appears under the status strip, while the status is New.

### Status strip

Shown for a seller always. For a seeker it shows only when the lead is held or has fields the person set.

- StatusBadge (`companyStatus`).
- Hold label pill (amber).
- "company type: {legal entity type}" (seller only; grey pill).
- "Added {ago} ({source})" (seller only).
- "· last changed {ago}" / "last changed {ago}".
- "Set by you, kept as you set it: {fields}".

### Your plan bar (`components/LeadPlan.tsx`, both kinds, always shown)

The bar shows a list-checks icon and the label "Your plan". Then:

- **With no plan:** the text "None yet." and the button **Set a plan** (secondary, small).
- **With a plan:** "{plan label}[ until {date}][ · {note}]" with "saved {ago}", plus **Change** (secondary, small) and **Clear** (ghost, small; saves an empty plan at once, with no confirm).
- **Editing form:**
  - **Next step** select with 6 options: Approve the email / Approve the note, Send the LinkedIn message, Add a person, Retry, Wait, Skip;
  - **Note** input, placeholder "Why, or what to remember", with a counter hint "{n}/500";
  - **Until (optional)** date input;
  - **Save plan** (primary, small, submits) and **Cancel** (ghost, small);
  - help text: "A note for you and your team; the engine works the same."
- **Error:** a Problem box.

### What came of it? (`components/LeadOutcome.tsx`, seeker only)

- A flag icon and "What came of it?".
- A status line:
  - "Saving…" while saving;
  - "saved {ago}" once saved;
  - before anything is saved: "Reports shows what works. Nothing is sent."
- **Clear** (ghost, small, right; shows only when a choice is set).
- A group of 4 toggle buttons (`aria-pressed`, circle or check icon): **Replied**, **Interview**, **Not hiring in my country**, **No**. One tap saves at once. Taps made during a save are queued, and the last one wins.
- **Error:** a Problem box.

### Notices block (under the plan and outcome bars, in this order)

1. "Queued for research again, within 15 minutes, or now:" with **Start now** (after Research again, while the status is New).
2. A Problem box for a failed Retry or Override.
3. **Failed callout** (status = failed):
   - tone: red for a seller; for a seeker, red in the decision bucket and blue otherwise;
   - title: seller "The {failed stage} step failed"; seeker `stoppedWhile(stage)` (from `lib/runs`);
   - body: the plain error. When the email step failed it adds: " Edit a person below to complete their name or give their work email, and the step is retried. If you know an address works even though the check could not prove it, press Skip the check next to it." The seeker's version says ". Under People, complete…".
4. **"This country's rule blocks contact"** (amber; disqualified by the country rule): "To go ahead, add a person who has given consent, skip the country rule for this lead / company under *Country rule*, or change the rule under Policies and privacy."
5. **"Fit too low for the campaign" / "Does not fit your job search well enough"** (blue; disqualified on fit): the fit reason.
6. **Hold panel** (status = held), described in the next section.
7. **"Its campaign / job search, {name}, is paused"** (amber): "This lead waits where it is until that campaign is switched on again under Campaigns." / "This company waits where it is until that job search is switched on again under Job search."

### Hold panel (card, amber border)

- **Title:** "Held: {hold label}".
- **Body:** the hold's "why", then its "fix" in bold. When the fix is to add a person: "Releasing the hold does not give consent, so it would only be held again. Consent belongs to a person and is recorded with them."
- **Buttons, by hold action:**
  - Country (`country_unknown`) with a suggestion from research: **Use {code} and release** (primary, globe icon). It sets the country and releases the hold.
  - Person (`entity_unknown`, `consent_required`): **Add a person with consent** (primary link, user-plus icon). It scrolls to the Add a person card.
  - `needs_operator`: **Resume at** select, with "Resume at researched" and "Resume at contacts found" (seeker: "Resume at people found").
  - Any action except `wait`: **Release hold** (secondary, unlock icon).
- **Help text:**
  - "Suggested from the research: {evidence}. It is a suggestion, not proof." (country holds);
  - footnote "The stage that held it runs again within 15 minutes." When country rules are on it adds: " A country-rule hold is refused while nothing has changed; you can also skip the country rule for this lead under *Country rule*."
- **Start now**, and a Problem box on error.
- Catch-all holds (action `decide`) offer only Release hold. Their fix text points to "Find email again" on a person, which is inside the People card.

### Tabs

The tab bar is underlined (`ui/overlay.tsx::Tabs`), labelled "Lead views" / "Company views".

| Seller tab | Seeker tab | Count badge | Notes |
|---|---|---|---|
| **Overview** | **Fit** | none | the default tab |
| none | **People** | number of contacts | seeker only |
| **Journey** | **Journey** | none | **For a seeker, the Journey tab appears only while it is the current tab.** It is reached through the "See the journey step by step" link on the Activity tab, or through `?tab=journey`. |
| **Activity** | **Activity** | number of timeline events | |

The overview content stays mounted (hidden) under the other tabs, so its collapsible cards belong to the same "one open at a time" group.

---

### Tab: Overview (seller)

The page has two columns: a wide left column and a 360 px right column.

**Left column, in order:** Research, Emails, People and addresses, Add a person, LinkedIn, Shared directory, Vendor and model calls, Your values kept, Activity.
**Right column, in order:** Country rule, Edit this lead, Notes, Danger zone.

### Tab: Fit (seeker overview)

The page has two columns: a wide left column and a 320 px right column.

- **Left:** Research ("How they fit"), Open roles, Notes (the written notes).
- **Right:** Your proof-of-work page (only once a note is written).
- **Below:** a disclosure **More** (chevron, closed by default). Inside, in a 2-column grid: Edit this company, Also known, Country rule, Shared directory, Danger zone.

### Tab: People (seeker)

People and addresses (forced open unless the company is in the "ready" bucket), Add a person, LinkedIn.

### Tab: Activity

- **Seller:** only the **Activity card**. It is collapsible and **starts closed**, so the tab shows a single closed card. The same card is also at the bottom of the Overview.
- **Seeker:** the Activity card (open), then Service and model calls, then Your values kept (when present), then the link **See the journey step by step** (to `?tab=journey`).

### Tab: Journey

See "Journey tab" below.

---

### Card: Research / How they fit

Not collapsible. It is hidden entirely when research found nothing.

- **Header:**
  - a FitRing (64 px);
  - heading **Research** / **How they fit**;
  - an amber chip **Hot** / **Best match** with a flame when hot (tooltip "A fit score above 75");
  - a sector chip;
  - the fit reason paragraph;
  - summary chips:
    - "{met} of {n} must-haves" (green when all are met, grey otherwise);
    - "{n} sign(s) they may buy" / "{n} good sign(s)";
    - "{n} worth mentioning";
    - "{n} in the news";
  - "Updated {ago}" (seller only).
- **Expand all / Collapse all** (two small text buttons, right). Seller only, and only when more than one fold is present.
- **Folds.** Each fold is a button with a chevron, an icon and a title. When closed it shows a one-line summary.
  - **When folds open:** for a seller, the first fold always opens, and any other fold opens if it holds about 5 items or fewer. **For a seeker every fold starts closed.** Once the person toggles a fold, their choice wins.
  1. **How well they fit / Must-haves and signs** (target icon)
     - Summary: "{met} of {n} must-haves met · {n} signs seen · {n} risks".
     - **Criteria**, grouped:
       - **Must-haves**;
       - **Signs they may buy now** / **Good signs**;
       - **Rule-outs**.
     - Each group has a summary chip: "{good} of {n} met", "{good} of {n} seen", "none triggered" or "{n} triggered".
     - Each criterion that research found something for gets a card with a ✓ (good) or ✗ (bad, red background). The card shows the criterion text, "counts ×{weight}" for a weighted must-have, the quoted evidence and a **source** link.
     - Criteria with nothing found are listed in a grey box: "Nothing found either way ({n})".
     - Below the groups: a **Why now** panel (blue) and a **Risks** panel with a count and bullets.
  2. **What we learned** (sparkles icon)
     - Summary: the first 110 characters of the summary, or counts.
     - Panels: **What they do**; **Worth mentioning in an email** / **…in a note** (count); **Products and services** (count); **Hiring**; **Technology they use** (count, as tags); **From their own site** (count).
  3. **In the news** (newspaper icon)
     - Summary: the first headline "· +{n} more".
     - Panels: **Recent news about them** (count) and **Market news that may matter to them** (count). Each item has a headline link, a date, a detail and "Why it matters: …".
  4. **Your research questions** (question icon)
     - Summary: "{n} answered".
     - One panel per question, with its answer or "No answer found."
- **Footer** (when country rules are on and a decision exists): "Country rule: {rule} (version {n}) · {reasons}".

### Card: Open roles (seeker only, `components/OpenRoles.tsx`)

- **Heading:** **Open roles**, with a green chip "{n} match you" / "1 matches you".
- **Right side:** "Checked {date}", and **Check again** (ghost, small, refresh icon; it reads "Checking…" while busy). Check again shows only when a job board is known, and not for staff viewing.
- **Error:** an amber line with the server message (deliberately not the shared Problem box).
- **Status line:**
  - "Not read yet. Research reads them when it finds a job board or a careers page.";
  - "Their job board could not be read last time.";
  - "None open right now.";
  - "{n} open, none in your line of work."
- **List:** the first 3 roles. Each has a ✓ icon when it matches, the **role title link** (opens in a new tab), and "{place} · Remote/On site · {date}".
- **YC row** (when the company is on Y Combinator's jobs board): "They also list roles on Y Combinator's jobs board." with the button-styled link **Open on Work at a Startup** (secondary, small, external).
- **Footer:** **Show all {n}** / **Show fewer** (text button), and "Read from their careers page."

### Card: Emails (n) / Notes (n)

Collapsible. It is open by default when a message waits for review.

- **Subtitle:** "Nothing written yet." or "Latest: {state}, written {ago}."
- **Body:**
  - when empty: "Nothing written yet." (repeats the subtitle);
  - otherwise one `<details>` row per message:
    - summary line: "Email {n}" / "Note {n}", the subject, a state StatusBadge, "edited {n}%", "written {ago}", "sent {ago}", and **Open in Review** / **Open in Notes ready** when the message waits (primary for a seller, secondary for a seeker, small link to `/review?message=…`);
    - expanded: the full body text.

### Card: People and addresses (n)

Collapsible.

- **Forced open when:**
  - the lead failed at the people or email step;
  - it is held for a person;
  - (seeker) it is not in the "ready" bucket.
- **Subtitle:** "The email / note is to {name}. In rank order: the first usable person gets the email / note."
- **Empty:** title "No people yet", body "Research finds people on the company's site; or add someone you know below."
- **Person rows** (`Person`), one per contact who has not been set aside:
  - **Identity line:**
    - a rank number in a circle;
    - the name, or "(no name)";
    - the title;
    - chips:
      - "Unconfirmed: check they work here" (amber; tooltip: the placement note);
      - "Works elsewhere" (grey);
      - another status word (grey);
      - "The email is to this person" / "The note is to this person" (blue);
    - when a LinkedIn profile is known: **LinkedIn** (external link) and **Remove** (small text button, turns red on hover; "Removing…" while busy; tooltip "Wrong person? Remove this profile. You can add the right one under Edit."; hidden for staff viewing);
    - when no profile is known: **Find LinkedIn** (text button; disabled without a name; "Searching…" while busy; tooltip "One search for this person's LinkedIn profile"). If nothing is found it shows "No clear match found: add it by hand under Edit";
    - "found {ago}".
  - **Placement note** under the line, for unconfirmed people and people who work elsewhere.
  - **Addresses**, one line each:
    - a mail icon, then the address (or "(erased)");
    - an email-status StatusBadge;
    - provenance text, " · found by {vendor}", " · checked by {vendor} {ago}";
    - **SkipCheck** (below);
    - "No address yet." when there is none;
    - "Email search queued: it runs within 15 minutes." (blue) when a refresh is queued.
  - **Action buttons** (right side; hidden for a forgotten person). There can be up to 8 at once:

    | Label | Style | Shows when | Does |
    |---|---|---|---|
    | **Confirm they work here** / **They do work here** | primary for an unconfirmed person (seller), otherwise secondary | unconfirmed, or works elsewhere | confirms the person |
    | **Doesn't work here** | ghost | unconfirmed or workable, and not yet written to | sets the person aside (no confirm). Tooltip: "Keep them on the lead, set aside; they are never written to" |
    | **Edit** | ghost | always | toggles the Edit person panel |
    | **Record consent** | ghost | always | toggles the Consent form |
    | **Find email again** / **Find address again** (refresh icon) | ghost | workable person, lead in contacts found, email ready, failed or held, and no refresh queued | queues a new search for the address. Tooltip: "Search for this person's email again, with fresh answers from the vendors" |
    | **Write to this person instead** | ghost | not the current recipient, workable, lead in a status where the recipient can change | opens a confirm |
    | **Remove** | danger-ghost | not written to | opens a confirm |
    | **Suppress** / **Do not contact** | danger-ghost | always | opens a confirm |
  - **Errors:** Problem boxes. For a confirm error the same box is shown twice (once in the combined Problem box and again in its own block).
- **"{n} found who work elsewhere (set aside, never written to)"**: a `<details>` disclosure, closed by default, with the same person rows inside.
- **Find and check strip** (`CheckPeople`, hidden for staff viewing):
  - **Find people again** (when nobody is workable, or the people or email step failed; primary for a seller) or **Find more people** (secondary). Both open the Find more people dialog for this one company. Tooltip: "Search this company for more people: the ones who decide, recruiters, or any role you name…".
  - **Check who works here** (secondary). Tooltip: "One search per person and one model call: sets aside people whose profile says they work elsewhere".
  - Result line: "Nobody to check.", or "Checked {n}: {a} work here, {b} set aside, {c} still unsure."
  - Problem box on error.

#### Panel: Edit person (inline, grey box)

- Fields:
  - **First and last name**;
  - **Job title**;
  - **Work email**, with the hint "Optional; blank means it is looked up.". When the person already has an address the field is **New work email**, with the hint "Replaces {current} as the one written to; the old one is kept as history.";
  - **LinkedIn profile**, placeholder "https://www.linkedin.com/in/…", hint "Paste their profile link; empty removes it. Yours is kept: research will not replace it."
- Button: **Save** (primary for a seller, secondary for a seeker; disabled without a name). When the email step had failed the label is **Save and retry the email step**.
- Problem box on error.
- There is no Cancel button: pressing **Edit** again closes the panel.

#### Panel: Record consent (inline, grey box)

- Fields:
  - **Basis** select: "Express consent (they agreed)", "Address published conspicuously", "They gave you the address", "Existing business relationship";
  - **Evidence** textarea, hint "Where the consent came from. It is kept with the record."
- Buttons: **Save consent** (disabled without evidence) and **Cancel**.
- Problem box on error.

#### Confirm: Write to {name} instead?

- Body: "They are put first. An email / A note waiting for review (or approved and not yet in your mailbox) is cancelled, and the lead / company goes back to the email step, which reuses an address it already has before paying for a new one."
- Buttons: Cancel and **Write to them**.

#### Confirm: Remove {name} from this lead / company?

- Body: "Use this for someone who does not work here, such as a wrong match from a search. Their card, addresses and consents are deleted; nothing goes on the do-not-contact list."
- Buttons: Cancel and **Remove**.

#### Confirm: Never contact {name} again?

- Body: "Their address goes on the do-not-contact list, their unsent emails / notes are cancelled, and any draft waiting in your mailbox is deleted. This cannot be undone here."
- Buttons: Cancel and **Suppress** / **Add to the do-not-contact list**.

#### SkipCheck (per address, `components/SkipCheck.tsx`)

- Not shown for a proven address (Valid, Catch-all resolved) or an empty one.
- When the check was already skipped: an amber chip "Check skipped by you" and **Check it again** (ghost, small).
- Otherwise: **Skip the check** (ghost, small), which opens the confirm **"Write to {address} without proof?"**:
  - "The check said **{status}**. If you know this address works for {name}, the lead / company goes on with it: no more checks are paid for, it becomes the address written to, and approving the email / note asks you to confirm."
  - For an invalid address: "An address the check called invalid will probably bounce, and bounces hurt your sending domain / mailbox's reputation."
  - "The do-not-contact list still applies."
  - **Why** textarea, placeholder "For example: I have written to them at this address before", hint "Kept with the record, with your name.". Until it is filled: "Say why before you confirm."
  - Buttons: Cancel and **Skip the check**. The confirm button is enabled but does nothing while the reason is empty.

#### Dialog: Find more people (`ui/FindPeople.tsx`)

- **Title:** "Find more people at {company}", or "…at {n} leads / companies" in bulk.
- **Who to look for:**
  - hint "Up to 4. Leave empty to use the campaign's job titles / your job search's titles.";
  - toggle chips (`aria-pressed`):
    - seller: Founder, Co-founder, CEO, CTO, Head of Engineering, Recruiter, Head of Talent, Head of Sales;
    - seeker: Founder, Co-founder, CEO, CTO, Head of Engineering, Engineering Manager, Recruiter, Head of Talent;
    - custom roles appear as extra chips;
  - **Another role** input, placeholder "Another role, e.g. Head of Operations" (Enter adds it), and **Add** (secondary, small; disabled when empty or when 4 are chosen). Pressing a fifth chip does nothing, with no message.
- **What to do with them** (radio buttons, each with a hint):
  - **Just add them**: "They are listed on the lead. You choose later what to do for each." (The seeker's hint says "the company's page".)
  - **Find their email** / **Find their work address**: "A run looks for each confirmed person's address with the usual finders and checks."
  - **Write a LinkedIn message**: "A connection note and a first message for each confirmed person with a profile."
  - **Both**: "Their email, and a LinkedIn message." / "Their work address, and a LinkedIn message."
- **Info callout:** "Each lead / company uses a few AI credits (searches and one model call[, and one more for each message]). Only people who work at the company are written to; the rest wait for you to confirm them."
- **Footer buttons:**
  - before running: **Cancel** (ghost) and **Search** / **Search {n} leads** (primary; "Searching…" while busy);
  - after running: **Done**.
- **Result for one company:** "Found {n}, added {m}: {a} work here, {b} to confirm." " The lead goes on at the next run." " A run is looking for their email addresses." Then a list of people with name, title, a "To confirm" chip, and lines such as "looking for their email", "email: {state}", "LinkedIn message written", "confirm they work here first", or "not placed at the company yet: confirm them on the lead". "Nobody new." when none were added.
- **Result in bulk:** "A run is looking for the email addresses asked for." Then, per company, a **company link**, "found {n}, added {m}" (or an error in red), and its people.

### Card: Add a person

Collapsible. Its id is `add-person`.

- **Forced open** when the lead is held for consent or company type, or when the URL hash is `#add-person`. It has an amber tone while held for consent.
- **Subtitle:** "Someone you know at {company}. They are tried first when an email / a note is written[, and their consent is what this lead is waiting for]."
- **Fields:**
  - **Name**, placeholder "First and last name". It warns "First and last name, or give their work email, so the address can be found." when only one word is typed and no email is given.
  - **Job title (optional)**.
  - **Work email (optional)**, hint "Blank means it is looked up and verified."
  - Checkbox **This person has given consent to be contacted**, hint "Only tick this if you can show where it came from."
  - When ticked: a **Basis** select (the 4 bases) and an **Evidence** textarea.
- **Button:** **Add person** (primary for a seller, secondary for a seeker). It is disabled until the name is complete and, if consent is ticked, the evidence is filled. When the lead is held for consent and consent is ticked, the label is **Add person and release the hold**.
- **After saving:** "Person added.", or "Added, and the hold is released. The lead / company carries on within 15 minutes." plus **Start now**.

### Card: LinkedIn (n)

Collapsible.

- **Forced open** when the lead failed with no person or no email and messages exist.
- **Subtitle**, one of:
  - "No email we could prove / No address we could prove, so LinkedIn is the way in. Copy the messages into LinkedIn yourself: nothing is sent from here.";
  - "Messages are written. Copy them into LinkedIn yourself: nothing is sent from here.";
  - "Nothing written yet. A message is written for a confirmed decision-maker who has a LinkedIn profile." (The seeker's version says "…for the right person once they are confirmed and have a LinkedIn profile.")
- **When held by `linkedin_contacted`:** an amber callout "The email waits for you" / "The note waits for you": "You messaged someone here on LinkedIn, so the email / note is on hold. Release the hold above when you want it written as well."
- **Empty:** "Nothing yet. A message is written for a confirmed decision-maker / person who has a LinkedIn profile; use Find LinkedIn on a person, and confirm that they work here, to get one."
- **One LinkedInDraftCard per drafted person:**
  - Header: the name, **Open their LinkedIn** (link), "Sent on LinkedIn {ago}" (green), "Skipped" (grey), "edited by you".
  - When the draft has issues: an amber callout "Check this before you send it" with a list.
  - Two copy blocks: **Connection note**, with the hint "{n} of {limit} characters", and **Message after they accept**. Each has a button **Copy & open LinkedIn** (primary unless the card is quiet) or **Copy**, which turns into "Copied".
  - For a seeker, every card after the first, and every card while the lead is held, in the decision bucket or has a waiting note, is "quiet": all its copy buttons are secondary.
  - Action row (hidden once sent, or for staff viewing):
    - **Mark sent on LinkedIn** (primary for a seller, secondary for a seeker; disabled while skipped);
    - **Edit** (ghost);
    - **Rewrite** (ghost; tooltip "Write a fresh note and message");
    - **Skip** or **Use it again** (ghost).
  - Edit mode: the textareas "Connection note ({n} of {limit} characters)" and "Message after they accept", with **Save** and **Cancel**.
  - **Confirm "Mark this as sent on LinkedIn?"**: a long body about holding the email or note, and the button **Yes, I sent it**.
- **Unwritten people** (confirmed, with a profile, no draft yet; hidden for staff viewing): one row per person, with the name and **Write LinkedIn message** (secondary, small).

### Card: Shared directory (`components/DirectoryCard.tsx`)

Collapsible. It shows only when the directory has this person, or when the lead may skip the directory.

- **Subtitle:** "Addresses other customers' runs already verified are used first, at no cost." / "Addresses other people's searches already verified are used first, at no cost."
- "This person's address is in the directory, last verified in {month}."
- **Report wrong detail** (secondary, small) opens:
  - a select with "The email address", "They no longer work there", "Their job title", "Their LinkedIn profile", "The company name", "The country";
  - **Send report** (primary, small) and **Cancel** (ghost);
  - on success, a green callout: "Thank you. The directory stops using this address until the team has checked it."
- Checkbox **Find this lead's email with the vendors instead** / **Find this person's address with the search services instead**, with the hint "Costs credits at the vendors; what they find still updates the directory." / "Uses AI credits; …". It saves at once.

### Card: Vendor and model calls / Service and model calls

Collapsible. It starts closed.

- **Subtitle:** "{n} calls, {credits} in all. Every call made for this lead / company, in order; a cache hit reused a stored answer and used no credits."
- **Table columns:** When, Vendor / Service, Call, What was asked (with " · for {person}"; "not recorded" when missing), Result (a call-outcome StatusBadge and what came back), AI credits.
- **Empty:** "No vendor calls yet." / "No service was used yet."

### Card: Your values kept

Collapsible. It shows only when the engine tried to overwrite a value the person set.

- **Subtitle:** "The engine found a different value for something you set. Yours was kept; this is what it found."
- **Table columns:** Field, Engine's value, not applied (raw JSON in mono), When.

### Card: Activity

Collapsible. It is open by default only for a seeker. It appears on the seller's Overview **and** on the Activity tab.

- **Subtitle:** the latest line, "{text}, {ago}", or "What has happened to this lead / company".
- **Body:**
  - groups by day, each a heading such as "Today";
  - a vertical timeline of lines, each with a coloured dot (good, error, attention, neutral), the text, "×{n}" for repeats, " · by {person}", and the time;
  - **Show details** / **Hide details** (text button) toggles minor events;
  - "Nothing has happened yet." when empty;
  - a 3-row skeleton while loading, and a Problem box on error.

### Card: Country rule

Not collapsible. It shows only when country rules are on for the workspace (`useNoCountryRules`).

- **Subtitle:** "Rule for {country or 'an unknown country'}. You can skip it for this lead / company."
- **PolicySkip** (`components/PolicySkip.tsx`):
  - **When already skipped:** an amber callout titled "Country rule skipped from "{stage}" on": "You chose to write to this lead without its country's rule. The do-not-contact list still applies, and approving the email asks you to confirm. The timeline says who skipped it and why." Below it, **Apply the country rule again** (secondary, small), unless the lead is approved or finished.
  - **When the lead is finished:** "Nothing is left to check for this lead / company."
  - **Otherwise:**
    - the help text "The country rule stopped this lead at "{stage}". Skip it from there (or earlier) and the lead goes straight on.", or "Skip the country rule for this lead from a step onward. The do-not-contact list always applies.";
    - **Skip from this step on** select:
      - seller: Qualify, Find people, Find the email address, Write the email, Draft it in the mailbox;
      - seeker: Check the fit, Find people, Find the work address, Write the note, Draft it in the mailbox;
      - it is limited to the stopped stage and the stages before it;
    - **Why** textarea, placeholder "For example: they asked us to send details" / "…they asked me to write", hint "Kept with the record, with your name.";
    - **Skip the country rule** (secondary, small; disabled without a reason).

### Card: Edit this lead / Edit this company

Collapsible. It starts closed.

- **Subtitle:** "What you save is marked as yours and kept."
- **Fields:**
  - **Name**;
  - **Country**, hint "Two letters, such as GB";
  - **Priority** (number, 1 to 9), hint "1 first, 9 last";
  - **Campaign** / **Job search** select: "None", then each campaign.
- **Save changes** (primary), with a "Saved" note.
- **On a 409 conflict:** an amber callout "Someone or something changed this lead / company since you opened it. Reload the page and try again."

### Card: Notes (seller) / Also known (seeker)

Not collapsible. It shows only when research notes exist. Each note shows its text and "{source} · {ago}".

### Card: Danger zone

Collapsible, with a red tone and red title. It starts closed.

- **Do not contact this company:** "Everyone at {domain} goes on the do-not-contact list; unsent emails / notes are cancelled."
  - Button **Suppress this domain** / **Add to the do-not-contact list** (secondary, small, shield icon).
  - After success, a green note: "Suppressed. {n} unsent email(s) cancelled, {m} draft(s) deleted." Possibly followed by "{k} draft(s) could not be deleted; remove them from your Drafts folder."
- **Delete this lead / Delete this company:** an explanation paragraph ("Removes the company, its people, emails, notes and history … A lead that has been emailed cannot be deleted: suppress it instead.") and the button **Delete permanently…** (danger, small, trash icon).
- **Confirm "Never contact anyone at {domain}?":** "The domain goes on the do-not-contact list for good…". Button **Suppress domain** / **Add to the do-not-contact list**.
- **Confirm "Delete {company}?"** (typed confirm: the person must type `{domain}`):
  - "This cannot be undone. One line records that the lead was deleted, with no personal detail.";
  - checkbox **Also never contact {domain} again**, hint "So it cannot be added back by mistake.";
  - button **Delete permanently**.
- **Dialog "The lead is deleted" / "The company is deleted":** shown when drafts could not be removed. "{n} draft(s) could not be removed from your mailbox. Delete it / them from the Drafts folder." Button **OK**, which goes to `/leads`.

### Card: Your proof-of-work page (seeker only, `components/ProofPage.tsx::ProofSection`)

It shows only once a note has been written.

- **States:**
  - loading: a skeleton;
  - error: a Problem box and **Try again**;
  - no page: "This note has no page: nothing in your profile or their site was strong enough to show." and "Add your GitHub and your achievements to your profile, so later notes can have one.", with the link **Open your profile**.
- **When a page exists:**
  - a state chip ("Not public", or the page's state);
  - the address (an external link while published; struck through when withdrawn, with "This address does not work any more, and never will again.");
  - a copy icon button ("Copied." or "Your browser did not allow copying. Select the address instead.");
  - **Edit this page** (secondary; hidden for staff viewing) and **Preview** (ghost; opens a full sheet "Preview" with "This page is live." / "This page is down." / "Not public yet.");
  - for a draft whose note waits: "Its note waits for you. **Open the note**" (link);
  - "{n} views" and "Mail scanners open links too, so this can be higher than the number of people.";
  - "Live since {day}." or "Taken down {day}.";
  - **Take it down…** (danger; only while published; hidden for staff viewing). Its confirm "Take this page down?" says "Its address stops working for good…" and its button is **Take it down**.

---

### Journey tab (`pages/LeadJourney.tsx::JourneyView`)

- **Loading:** an 8-row skeleton. **Error:** a Problem box.
- **Headline callout** (amber when any stage is held, failed, stopped or waiting; blue otherwise): the title is the server's headline. The body is "**What happens next:** {next step}".
- **Four tiles:**
  - **Stages done**: "{n} of 8";
  - **AI credits used on this lead / company**;
  - **People found**;
  - **Emails written** / **Notes written**.
- **Stepper** (a card that scrolls sideways, at least 720 px wide):
  - 8 stage buttons (`role=tab`; left and right arrow keys move between them). Each has a coloured circle icon, the stage name and a state word:
    - Done (green);
    - Next up (blue);
    - Your turn, Held (amber);
    - Failed, Stopped (red);
    - Not reached (grey).
  - The stage selected by default is the first one not done and not pending, or else the last one done.
- **Stage panel** (a card):
  - **Title:** the stage name and a state chip. On the right: the stage's AI credits.
  - The summary, or "Nothing recorded for this stage yet."
  - "Reached {date}".
  - **Holds, failures and overrides:** one amber callout per incident, with its time.
  - **Addresses the check could not prove** (email stage, when the lead failed at email or is held for catch-all): each address with "{person} · {status}" and **SkipCheck**. This duplicates SkipCheck in the People card.
  - **Country rule** (when the rule stopped the lead at this stage, or a skip starts here): **PolicySkip** with this stage preset. This duplicates the Country rule card.
  - **Details:** a key and value list.
  - **Vendor calls / Service calls · {credits}:** a table with When, Vendor/Service, Call, Result, AI credits. This duplicates the "Vendor and model calls" card, minus the "What was asked" column.
  - "This stage has not started." (pending with no facts).
- **Card "How this lead arrived" / "How this company arrived":** how, when, " · by {person}", and a facts list.

### Counts on first load: lead page

Typical seller, Overview, a lead at "Ready to approve" with 3 people and 1 email waiting:

| Control | Count |
|---|---|
| Breadcrumb link | 1 |
| Domain link | 1 |
| Header buttons (Journey, Research again) | 2 |
| Set a plan | 1 |
| Tabs | 3 |
| Research card: Expand all / Collapse all | 2 |
| Research card: fold toggles | 2–4 |
| Research card: evidence "source" links (first fold open) | about 3–6 |
| Collapsible card headers (Emails, People, Add a person, LinkedIn, Shared directory, Vendor calls, Activity, Edit, Danger zone) | 9 |
| Inside the open Emails card: message row toggle, Open in Review | 2 |
| **Total** | **about 30–35 controls, with every other card closed** |

Opening **People and addresses** adds about 9–11 controls per person:

- LinkedIn link and Remove, or Find LinkedIn;
- Skip the check per address;
- 5–8 action buttons;
- 2 strip buttons for the card.

With 3 people that is about 30 more.

A seeker's Fit tab has fewer controls:

- header: 2–3;
- Set a plan: 1;
- 4 outcome toggles;
- 4 tabs;
- 2–4 folds (all closed);
- Open roles: up to 3 role links, Check again and Show all;
- Notes card: 1;
- proof page: 2–3;
- More: 1.

That is about 25 controls.

### Clutter and confusion

- **Duplicate Activity:** a seller's Activity timeline is both a card at the bottom of Overview and the only content of the Activity tab. On that tab it is **a single collapsed card**, because `open={seeker}` is false for a seller (`LeadDetail.tsx`, the `tab === "activity"` branch). So the tab shows a closed header that must be clicked again.
- **Journey is reachable three ways from one page:** the header **Journey** button (seller), the **Journey** tab, and the per-row **Journey** link on the list. For a seeker the Journey tab is hidden until it is the current tab, and the only way in is the small "See the journey step by step" link at the bottom of the Activity tab.
- **The journey repeats the overview's controls:** a SkipCheck list (also in People), the PolicySkip form (also in the Country rule card), and a calls table (also in Vendor and model calls, but without the "What was asked" column).
- **Facts shown two or three times:**
  - fit appears in the subtitle (FitBadge), in the Research header (a 64 px FitRing and the "Hot" chip) and in the list;
  - "Added {ago}" appears in the subtitle and again in the seller's status strip ("Added {ago} ({source})");
  - priority and country appear in the subtitle and in the Edit card.
- **"Notes" means two different things:**
  - the seller's **Notes** card is research notes, while the seeker's written messages are **Notes (n)** and the seeker's research notes are **Also known**;
  - add "Your plan" (with its own "Note" field), the "What came of it?" bar, and the proof page's note, and a seeker sees four or five note-like things.
- **Too many retry and refresh actions:**
  - **Retry** (header);
  - **Research again** (header);
  - **Override and qualify**;
  - **Find people again** / **Find more people**;
  - **Check who works here**;
  - per person: **Find email again**, **Find LinkedIn** and **Save and retry the email step**;
  - **Release hold**;
  - **Start now** (up to 3 places: the queued line, the hold panel and Add a person);
  - **Check again** (open roles);
  - **Rewrite** (LinkedIn).

  Several of them overlap: Retry against Find people again when the people step failed, and Retry against Find email again when the email step failed.
- **Per-person button overload:** up to 8 buttons per person plus 2 inline text buttons. **Three of them remove a wrong match in different ways:**
  - **Doesn't work here** sets the person aside, with no confirm;
  - **Remove** deletes them, with a confirm;
  - **Check who works here** does it for everyone, by a paid search.

  Two different controls are both labelled **Remove**: one removes the LinkedIn profile at once, with no confirm, and the other deletes the person. **Edit** and **Record consent** open panels with no close button except pressing the same toggle again (Consent has Cancel; Edit does not).
- **Same action, different labels:**
  - Suppress is "Suppress" (person), "Suppress this domain" (Danger zone button) and "Suppress domain" (its confirm). The seeker's labels are "Do not contact" and "Add to the do-not-contact list". The Danger zone heading itself says "Do not contact this company".
  - "Confirm they work here" and "They do work here" are one action.
  - "Open in Review" and "Open in Notes ready" for one action, and on a seeker's page also "Read the note" (guide) and "Open the note" (proof card).
- **Accordion surprise:** all collapsible cards in both columns, and on hidden tabs, share one "one open at a time" group (`ui/compat.tsx::Sections`). Opening **Edit this lead** in the right column closes the **Emails** card in the left column, and opening a card on the Activity tab closes the Overview card that was open.
- **Rarely needed controls shown up front for a seller:**
  - the Country rule form (whenever country rules are on);
  - "company type: {legal entity type}" in the status strip;
  - the Vendor and model calls table with raw vendor names;
  - Your values kept, which shows raw JSON (`JSON.stringify`) in mono;
  - the Shared directory card, with its "Report wrong detail" control and a vendor-skip checkbox;
  - the Danger zone, always present in the right column.
- **Jargon:**
  - "Catch-all resolved / unverified / pending";
  - "Cache hit, free", "Blocked by cap" and "Vendor";
  - "company type", "provenance" (shown raw by `words(email.provenance)`), "conspicuous publication" and "Override and qualify";
  - "Rule-outs" and "counts ×2";
  - "Draft and outreach";
  - the stage state "Next up" versus the hold label "Needs you".
- **Long help text:** the Research again confirm (two paragraphs), the Mark sent confirm, the failed callout when the email step failed, the hold panel (why, fix, consent note, suggestion line and footnote), the Danger zone delete paragraph, and the Skip the check confirm (three paragraphs and a field).
- **Inconsistent research wording:**
  - the seller's tab is "Overview", the card is "Research" and the first fold is "How well they fit";
  - the seeker's tab is "Fit", the card is "How they fit" and the fold is "Must-haves and signs";
  - for signals, the heading says "Signs they may buy now", the chip "signs they may buy", the fold summary "signs seen" and the group chip "{n} of {m} seen".
  - The same criteria are drawn a second, different way by `ui/lead.tsx::FitBreakdown` on Review and Failed leads, with ? icons for unknowns instead of the "Nothing found either way" box.
- **Stage names differ by place:**
  - PolicySkip: "Qualify", "Find the email address", "Write the email", "Draft it in the mailbox";
  - Journey: "Qualification", "Email address", "Copy", "Draft and outreach";
  - status: "Qualified", "Email ready", "Ready to approve", "In sequence".
- **Staff viewing read-only** still see Research again, Retry, Override, Edit, Danger zone, Add a person and every person button. The server refuses them, so the screen offers actions that will fail.
- **Seeker's Add a person flow:** on desktop, the list's **Add companies** button is hidden for a seeker (a separate issue), and the people controls live on the People tab, which a seeker must find, although the hold panel's "Add a person with consent" link assumes the card is on the page. A hash link switches tabs for this case only.

---

## Shared parts used only elsewhere (inventory for completeness)

### WritingQualityCard (`ui/WritingQuality.tsx`)

It is not on the lead screens. It is used on **Reports** (`pages/Reports.tsx`) and the **admin Overview** (`admin/Overview.tsx`).

- **Card title:** "Writing quality".
- **Subtitle** (default): "Drafts the writer got right first time, and drafts that reached Review flagged for you to check." (The noun can be "notes".)
- **Header action text:** "Last {30} days".
- **Rows**, each with a progress bar and a percentage:
  - "First try: {n} of {measured} drafts" (green);
  - "{tickLabel, default 'Needed your tick'}: {n} of {drafts}" (amber).
- **States:**
  - loading: a skeleton;
  - empty: "No drafts written in the last 30 days.";
  - partial: "Drafts written before this was tracked aren't counted.";
  - an optional action slot when some drafts were flagged.
- There are no controls of its own.
- **Clutter note:** "Needed your tick" is jargon, and the same figure is named differently by each caller through `tickLabel`.

### FitBreakdown and EmailChip (`ui/lead.tsx`)

Used on Review, Failed leads (Attention) and LinkedIn ready, not on these screens.

- **FitBreakdown** groups the criteria under Must-haves, Signs they may buy now / Good signs, and Rule-outs. Each criterion gets a ✓, ✗ or ? icon, "×{weight}", and the evidence with a "source" link (left out in compact mode). It adds a red chip "A rule-out is met, so the score is 0". This is a second rendering of the same data as the lead page's Criteria, with a different look.
- **EmailChip** shows "No address" (grey), or the email-status chip with a dot and the tooltip "Safe to send" / "Not safe to send".
