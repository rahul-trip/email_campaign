# Scope F: the staff admin console (`/admin`)

Source: `web3/src/admin/*.tsx` (plus `whatsapp.ts`, and the shared `ui/WritingQuality.tsx` and `app/Bell.tsx` that the console mounts). Everything below is read from the code as of `main` @ `bae2055b`.

**Who sees the console.** Only platform staff: a user whose `platform_role` is `admin` (platform admin) or `superadmin` (the alpha-only role). Anyone else who opens `/admin` gets the "not staff" screen. The console does not depend on the workspace kind (seller or job seeker). Wording changes by kind only where a screen shows one customer (`sayFor(row.kind)`), and those changes are listed below.

**Roles in this document**
- **Staff** means both roles.
- **Superadmin only** marks a control that `platform_role === "superadmin"` gates in the client. Some other controls are gated on the server: plans need the `admin.plans` permission, which superadmins have (`can_edit`); deleting an account and changing a platform role are superadmin-only on the server too.

**How to get in**
- In the workspace app, the account menu in the top bar has **Admin console** (`app/Shell.tsx`, shown only to staff).
- The workspace picker page (`app/Public.tsx`) has an **Admin console** button, shown only to staff.
- Staff notifications in the bell link to `/admin` or to a deeper `/admin/...` link.
- Typing `/admin` directly also works.

The console is a separate router with base path `/admin` (`AdminApp.tsx`). No route takes `?search` params; all filters are held in component state and are lost on reload.

---

## Shell: console frame (every `/admin` page)

**Route:** every `/admin/*` path. **Who:** staff.
**Purpose:** a frame that looks clearly different from a customer's workspace, so staff know they are changing customer accounts.

### Layout, top to bottom
1. **Staff banner** (fixed, gradient, `role="status"`): shield icon, "ADMIN CONSOLE · PLATFORM STAFF". On `sm` and wider it adds "— you are changing customers' accounts".
2. **Top bar** (glass header):
   - **Logo + "Outbound"**: a link to `/admin` (Overview).
   - On the right:
     - **Notification bell**: the shared `NotificationBell`; staff notices link into the console.
     - Your email and role ("`{email} · admin|superadmin`"), hidden on mobile.
     - **Back to app**: a link to `/`.
     - **Sign out**: a button whose label is hidden below `md`, so only the icon shows.
3. **Left sidebar** (`lg` and wider; 8 links with icons):
   1. Overview
   2. Customers
   3. Users
   4. Plans
   5. Settings
   6. Vendors & keys
   7. Lead directory
   8. Audit log

   The active link has a soft fill and a left accent bar.
4. **Mobile section bar** (below `lg`): the same 8 labels as a horizontally scrolling chip row, without icons.
5. **Main**: the page, at most 1280px wide.

### Other states
- **Loading** (before `me` arrives): a full-screen "Loading…".
- **Not signed in, or the session ends:** a redirect to `/sign-in?next=/admin` (or `next` set to the current path).
- **Not staff:**
  - Empty state "This is for the platform's own team", with the text "Your account is not platform staff."
  - Secondary button **Back to the app** (goes to `/`).
- **Unknown admin path:** empty state "This admin page does not exist", with a link **Back to the overview**.

### Controls
| Label | Type | Does | Notes |
|---|---|---|---|
| Logo "Outbound" | link | to Overview | same target as the Overview nav item |
| Notification bell | icon button + popover | staff notices | shared component |
| Back to app | link (ghost) | full reload to `/` | |
| Sign out | ghost button | logs out → `/sign-in` | icon-only below `md` |
| Overview … Audit log (8) | nav links | change page | duplicated as the mobile chip bar |

**First-load count:** 12 interactive elements on desktop (logo, bell, Back to app, Sign out, and 8 nav links).

### Clutter and confusion
- The logo, "Back to app" and the Overview nav item are three "home" targets in the same frame, and "Back to app" goes to another app entirely.
- **"Settings" in the nav and "Platform settings" as the page title name the same page**, and a customer's own "Settings" exists in the workspace app. Staff may mistake one for the other.
- Nav order mixes customer operations (Customers, Users), catalog (Plans), the platform (Settings, Vendors), data (Lead directory) and logs (Audit log) with no grouping.
- **There is no "Models" nav item.** AI models live inside "Vendors & keys" (see Vendors), so they are hard to find.
- Several pages carry `data-tour` hooks: `admin-worker`, `admin-figures`, `admin-attention`, `admin-filters`, `admin-customer-actions`, `admin-limits`, `admin-invite`, `admin-kill`, `admin-vendors`, `admin-models`, `admin-directory`, `admin-directory-browse` and `admin-user-delete`. No tour step outside `admin/` references them, so there is no console tour; these are dead hooks.

---

## Overview (`/admin`)

**Route:** `/admin`. **Who:** staff. **Reached from:** the logo, the nav item "Overview", and the "Back to the overview" link on unknown paths.
**Purpose:** what needs a staff decision today, plus platform-wide figures. Its subtitle promises "Counts and sums only: you never see a customer's leads here." It refreshes every 30 seconds.

### Header
- **Title:** "Overview".
- **Subtitle:** "What needs a decision today. Counts and sums only: you never see a customer's leads here."
- **Header actions:** none.

### Sections, top to bottom (none of them fold)
1. **Figures row** (6 stat tiles, not interactive):
   - **Active customers**: the hint is "N sellers · N job seekers · N end within 7 days". It turns amber (attention) when some customers' access is expiring.
   - **Leads added**: hint "this month".
   - **Drafts made**: hint "this month".
   - **AI credits used**: hint "this month, all customers".
   - **Platform cost** (USD): hint "what vendors and the model billed, this month".
   - **Waiting for credits**: the hint is "N customer(s)". It turns amber when above 0.
2. **Card "Worker"**
   - **Subtitle:** "The one process that runs every customer's research and drafts."
   - **Header pill:** one of these states.
     - "Keeping up" (good).
     - "Behind" (attention): a queued run is older than 10 minutes, or some ticks are overdue.
     - "Not responding" (error).
     - "Never reported" (error).
   - **Facts:**
     - Last report (e.g. "2 min ago", or "never").
     - Working on ("N of N workspaces", or "—").
     - Runs waiting ("none", or "N, the oldest 12 min"; amber when slow).
     - Late 15-minute passes (amber when above 0).
   - **When the worker is down**, it also shows: "Nothing is being worked on until it reports again. See the runbook "work is not being picked up"."
3. **Card "Writing quality"** (the shared `WritingQualityCard`)
   - **Subtitle:** "All customers: drafts and notes the writer got right first time, and those that reached Review flagged for someone to check."
   - **Header text:** "Last 30 days".
   - **Rows:**
     - "First try: N of N drafts" with a percentage and a bar.
     - "Needed a tick: N of N" with a percentage and a bar.
   - **Notes:**
     - Untracked: "Drafts written before this was tracked aren't counted."
     - Empty: "No drafts written in the last 30 days."
4. **Card "Asked for a new workspace"**. It shows **only when there are requests**.
   - **Subtitle:** "Their workspace was deleted. Approving makes a new, empty workspace with them as its admin."
   - **Each request row:**
     - The person's email and the date, plus their quoted note if they left one.
     - **Workspace name**: a text input, prefilled.
     - **Kind**: a select between Seller and Job seeker. It shows "Choose…" when the kind is not known, and it is required.
     - **Make the workspace**: a primary button, small. It is disabled until there is a name and a kind.
     - **Dismiss**: a secondary button, small.
     - **Help:** either "The kind comes from their request or their last workspace. It cannot be changed later." or "Ask them which kind they need. It cannot be changed later."
     - An inline error, when there is one.
5. **Two-column row:**
   - **Card "Needs attention"**: a list with one row per item.
     - **Each row:**
       - The customer name in bold.
       - The kind and detail: "Asked for more credits", "Access ending", "Mailbox needs attention" or "Waiting to be deleted".
       - A link button whose label depends on the kind: **Grant**, **Extend** or **Open**.
     - **Every one of these buttons only opens `/admin/customers/{id}`.** "Grant" does not grant and "Extend" does not extend.
     - **Empty:** a green check, "Nothing needs you", and "Credit requests, access that is about to end and mailbox problems show here."
   - **Card "AI credits by vendor"**
     - **Subtitle:** "This month, all customers, with what each vendor billed the platform."
     - **Each row:** vendor name, then "credits · $cost", then a bar.
     - **Empty:** "No vendor calls yet this month."
6. **Card "Recent admin activity"**
   - **Header action:** link **Audit log** (goes to `/admin/audit`).
   - **Each row:** the time, then the raw action code with underscores turned into spaces (e.g. "credits granted"), then the workspace and the quoted note.
   - **Empty:** "Nothing yet."

### States
- **Loading:** a 6-row skeleton (`QueryState`).
- **Error:** the shared `QueryState` error.
- **Status pills:** the worker pill described above.

### Counts (typical first load)
- **No workspace requests:** about 2 + N interactive elements: the "Audit log" link plus one fix button per attention row (usually 0–5).
- **With requests:** add 4 controls for each request (name, kind, Make, Dismiss).

### Clutter and confusion
- **The fix buttons promise an action they do not do.** "Grant" and "Extend" just open the customer page (`FIX` in `Overview.tsx`), where staff must find "Grant AI credits" or "Extend access" again.
- **"AI credits by vendor" contradicts the credit model.**
  - Plans says customers pay per lead (4 + 6 credits), and Models says model calls "use no AI credits".
  - Yet this card, and the Vendors column "AI credits this month", show credits per vendor.
  - Two money units (credits and USD) appear side by side on every row.
- **Two similar figures sit side by side:**
  - "AI credits used" (customer-facing units).
  - "Platform cost" (USD).
- **"Waiting for credits" appears in several places:**
  - The figures row.
  - The Customers filter "Waiting for credits".
  - The Customers column pill "N waiting".
  - The customer page "Waiting work" card.
  - The Grant dialog checkbox.
- **Raw action codes** ("override set", "sessions revoked by admin") appear in "Recent admin activity", with the same raw form as the Audit log.
- **"Needs a tick" vs "Needs your tick":** the writing-quality card changes its label per audience ("Needed a tick" here). The concept "flagged for someone to check" is jargon for staff.
- **New-workspace requests appear here, not under Users or Customers**, and only when there are some.

---

## Customers (`/admin/customers`)

**Route:** `/admin/customers`. **Who:** staff. **Reached from:** the nav item "Customers", and the "← Customers" back link on a customer page.
**Purpose:** a list of every customer workspace with filters. Staff open a customer here, or invite a new one. The list refreshes every 30 seconds.

### Header
- **Title:** "Customers".
- **Subtitle:** "Every customer on the platform. Open one to change its plan, limits, credits or access."
- **Header action:** **+ Invite customer** (primary button). It opens the "Invite a customer" dialog.

### Filter bar (one row, always visible, 7 controls)
| Label | Type | Options |
|---|---|---|
| Search | text input, placeholder "Name or address" | — |
| Plan | select | All · each plan name · Unlimited |
| Access | select | All · Open · Ended (read-only) · Closed |
| Kind | select | All · Seller · Job seeker |
| Near a limit | checkbox | — |
| Waiting for credits | checkbox | — |
| Mailbox problem | checkbox | — |

### Table (`StackTable`: a table on desktop, stacked cards on mobile)
| Column | What it shows |
|---|---|
| Customer | the name as a link to `/admin/customers/{id}`, with the slug in mono below |
| Kind | Seller / Job seeker |
| Plan | the plan name |
| Access | the `AccessPill`: one of "Suspended" (error), "Engine paused" (attention, when status is `paused`), "Ended {date}" (error, read-only), "No end" (good), or "Until {d Mon}" (attention within 7 days, otherwise good) |
| AI credits this period | the `UseBar` "used/total" with a bar (amber at 80% and above, red at 100%), plus the pill "N waiting" (attention) |
| Used this month | credits, with "$N cost" below |
| Mailboxes | "none", the pill "N need care" (error), or the pill "N ok" (good) |
| Skips directory | "allowed" / "off" |
| Active | "N ago" / "never" |

**States**
- **Loading:** a table skeleton, 6 rows.
- **Empty:** "No customer matches", with "Change the filters, or invite the first one."

### Dialog: Invite a customer
Opened by **Invite customer**.

**Fields, top to bottom**
1. **Kind**: a select (Seller, the default, or Job seeker). Hint: "What they will use Outbound for. It cannot be changed later."
2. A name field:
   - Seller: **Company name**.
   - Job seeker: **Their name**.
3. **Website**: sellers only. Placeholder "company.com"; hint "Optional. Fills in their profile."
4. An email field:
   - Seller: **First admin's email**.
   - Job seeker: **Their email**.
5. An error, when there is one.

**Footer**
- **Cancel**: secondary. It becomes **Close** after success.
- **Create and invite**: primary. It is disabled until there is a name and the email contains "@". It is hidden after success.

**Success:** "Created. {email} has an invitation by email; they set a password and start the guided setup. The new workspace is on the default plan."

### Counts
- **First load:** 1 header button, 7 filters, and one link per row. With 20 customers that is about 28 controls.
- **Invite dialog:** 4–5 inputs and 2 buttons.

### Clutter and confusion
- **Access is named three different ways.**
  - The filter "Access" has "Open / Ended (read-only) / Closed".
  - The pill vocabulary is "No end / Until / Ended / Suspended / Engine paused".
  - "Closed" (`locked`) has no matching pill.
  - The pill "Engine paused" is about status (`paused`), not access.
- **"Engine paused" (pill) vs "Pause all runs" (menu) vs "Automatic work stopped" (engine-stop pill)** name overlapping states, all of which can appear for one customer (see Customer).
- Nine columns, two of them about credits ("AI credits this period" and "Used this month") in different units: one shows used/allowance, the other shows credits and cost.
- **"Skips directory" is a column for a rarely-used feature flag**, shown on every row.
- **Two invite flows have similar names:**
  - Customers → "Invite customer" makes a workspace.
  - Users → "Invite someone to Outbound" makes no workspace.
- The search placeholder "Name or address": "address" means an email address, but reads like a postal address.
- Filters are not kept in the URL, so they cannot be shared or bookmarked.

---

## Customer (`/admin/customers/$id`)

**Route:** `/admin/customers/{workspace_id}`. **Who:** staff; one link is superadmin-only (see the header). **Reached from:**
- a customer name on Customers;
- the Overview "Needs attention" buttons;
- a staff notification.

**Purpose:** one customer's account. Staff change its plan, credits, limits, access, features, members and mailbox state, and read its activity. Every change takes an optional note and is audited.

**Kind wording:** this page uses `sayFor(row.kind)` and `wordsFor(row.kind)`. Seeker variants are given inline as *(seeker: …)*.

### Header (always visible above the tabs)
- **Back link:** "← Customers".
- **Title:** the customer name, with the slug in mono.
- **Subtitle row:**
  - **Pills:**
    - the kind (Seller / Job seeker);
    - the plan name;
    - the `AccessPill` (see Customers);
    - "Automatic work stopped by staff" or "…by the customer" (attention), when the engine is stopped;
    - "Country rules on/off", when the customer has its own choice.
  - **Inline text:** "N member(s) · N mailbox(es) · {credits} used this month ($N platform cost)".
- **Header actions:**
  | Label | Type | Does | Shows |
  |---|---|---|---|
  | Grant AI credits | primary button | opens the Grant dialog | always |
  | Extend access | secondary button | opens the Extend dialog | always |
  | Open workspace ↗ | outline link | opens `/w/{slug}/` (read-only support view) | **superadmin only**; shown even when Platform settings has switched "A superadmin may view any workspace" off |
  | More ▾ | menu button | opens the action menu below | always |

- **"More ▾" menu items** (the conditions are exact):
  1. **Change plan**: always.
  2. **Stop while Review holds**: always.
  3. **Country rules**: always.
  4. **Take down a public page** (danger): job seeker, and not deleted.
  5. **Stop automatic work**, or **Start automatic work** when already stopped: status `active`.
  6. **Pause all runs**: status `active`.
  7. **Suspend the customer** (danger): status `active`.
  8. **Make it active again**: replaces items 5–7 when status is `paused` or `suspended`.
  9. **Delete the customer** (danger): unless the status is `pending_deletion` or `deleted`.

  **For a deleted workspace**, the menu still offers Change plan, Stop while Review holds and Country rules, and the header still shows Grant and Extend.

- **Banners under the header:**
  - **"Waiting to be deleted"** (error callout): "Closed to its members. Everything is deleted on {date}; until then you can restore it." It has the button **Restore the customer** (secondary, small) and an inline error.
  - **"Deleted"** (error callout):
    - Seller: "Its leads, mailboxes and settings are gone."
    - Job seeker: "Their profile, sources, companies, public pages, mailboxes and settings are gone."
    - Both kinds then read: "Its plan, credits, costs and history are kept for the books. Former members keep their accounts and can ask for a new workspace."
  - **"They asked for more AI credits"** (attention callout): the amount (or the step name, or "No amount named"), the quoted note and the time. It has the button **Dismiss without granting** (secondary, small). **There is no "Grant" button in this banner;** staff must use the header button.

### Tabs
1. Overview
2. Limits and credits
3. Access and features
4. Members (N)
5. Mailboxes (N)
6. Activity

The default tab is Overview. The tab is not kept in the URL.

### Tab: Overview
A two-column grid.

1. **Card "Getting started"** (full width; **collapsible, open by default**)
   - **Subtitle** (stays visible when the card is closed): "{stage label} · N of N setup steps · N companies found". The stage label is Day 0, Day 1, Day 3, or Day 5: offer a call.
   - **Stats grid:**
     - Setup steps done (N/N);
     - **Next step** (job seekers only; spans 3 columns);
     - First run (time ago or "Not yet", with the run status as a hint);
     - Companies found;
     - Leads *(seeker: the word for companies)*;
     - Waiting in Emails ready *(seeker: the seeker review word)*, highlighted when above 0;
     - Emails approved *(seeker: Notes approved)*;
     - **Pages live** (job seekers only);
     - Last active;
     - AI credits left ("No limit" or credits).
   - **Check-in message box:**
     - The label "Check-in message".
     - **Which message**: a segmented control with 4 options (Day 0, Day 1, Day 3, Day 5: offer a call). It defaults to the customer's current stage.
     - A read-only textarea (7 rows) holding the WhatsApp text.
     - **Help:**
       - "Starts with {first name}, the first name of their admin." or "Starts with "Hi,": their admin has no name on record."
       - "Your account has no name, so it is signed "the Outbound team"." when that applies.
       - "WhatsApp shows \*words\* in bold."
     - **Status:** "Only to customers who agreed to be messaged there." After copying: "Copied. Send it yourself on WhatsApp."
     - **Copy message**: primary button, small.
   - **Loading:** a 4-row skeleton.
2. **Card "This period"**
   - Subtitle "Renews {date}".
   - A single row, "AI credits", with the `UseBar`.
3. **Card "Waiting work"**
   - **Subtitle:** "Stopped only because the AI credits ran out. It continues by itself when credits are back."
   - **When nothing waits:** "Nothing is waiting."
   - **Otherwise:**
     - "N lead(s) waiting" *(seeker: "N company/companies waiting")*;
     - **Resume all now**: primary button, small;
     - an error (a `no_credits` error shows its message).
4. **Card "Totals"** (definition list):
   - Leads *(seeker word)*
   - AI credits used this month
   - What it cost the platform
   - Last active
   - On this plan since

**Count:** 6 controls on this tab (the fold toggle, a segmented control with 4 options, and Copy), plus Resume when work is waiting.

### Tab: Limits and credits
1. **Card "AI credits"**
   - **Subtitle:** "Period {start} to {end}".
   - **One-row table:**
     - Plan, a month
     - Override (or "—")
     - Grants ("+N" or "—")
     - Used
     - Left (red at 0; "No limit")
   - **Change monthly**: ghost button, small. It opens the Override dialog for `monthly_credits`.
2. **Card "History"**
   - **Subtitle:** "Every override and grant. Withdrawing one keeps its record."
   - **The list mixes grants and overrides, newest first.**
     - A grant reads "+N credits (was {step})", then the date, then "expires {date}" or "never expires", then the note.
     - An override reads with its raw key prettified: "old step limit: …" or "feature: …" → value, then "until {date}" or "no end", then the note.
   - Withdrawn items are struck through.
   - **Each live item has a danger-ghost button:** **Revoke** for a grant, **Undo** for an override. There is no confirmation.
   - **Empty:** "Nothing yet."
3. **Footnote:** "N active override(s) apply on top of the plan."

**Count:** 1 + N buttons.

### Tab: Access and features
1. **Card "Status"**
   - The `AccessPill`, then the raw status word (e.g. `active`, `pending_deletion`).
   - The help text "Pause, suspend or reopen from the More menu above." **There are no controls in this card.**
2. **Card "Features"**
   - **Subtitle:** "Switch a capability on or off for this customer."
   - **4 checkboxes**, each of which saves at once:
     - **Can skip the lead directory**: "May search vendors directly instead of the shared verified directory."
     - **Can find companies by search**: "Discovery from an ideal-customer description." *(seeker: "Discovery from what they want in Job search.")*
     - **Follow-ups**: "Later follow-up emails (not built yet)." *(seeker: "Later follow-up notes (not built yet).")*
     - **Automatic sending**: "Later sending without a person pressing Send (not built yet)."
3. **Card "Allowances"** (full width)
   - **Subtitle:** "From the plan, unless changed for this customer."
   - **5 rows**, each with its value (or "No limit") and an **Edit** ghost button:
     - People (seats)
     - Mailboxes
     - Active campaigns *(seeker: Active job searches)*
     - Leads per run *(seeker: Companies per run)*
     - Most they may set as budget per lead (AI credits) *(seeker: …per company…)*

**Count:** 4 checkboxes and 5 Edit buttons.

### Tab: Members (N)
- **Card "Members"**, subtitle "Who can sign in to this workspace. Changes here are recorded in the audit log."
- **Table:**
  - Person: the name, or the email; the email shows below a name.
  - Role: a **select** (Admin / Member) that **saves on change, with no confirmation**.
  - Last signed in.
  - **Remove**: a danger-ghost button.
- **Error:** "That change was refused: a workspace keeps at least one admin."
- **Confirm "Remove {email}?"**: "They lose access to this workspace at once. Their leads *(seeker: companies)* and work stay." Buttons: Cancel and **Remove**.

**Count:** 2 controls per member.

### Tab: Mailboxes (N)
- **Card "Mailboxes"**, subtitle "Addresses and health only; the customer connects and manages them."
- **Table:**
  - Address (mono).
  - Type: the raw gateway code.
  - Status: a pill, "working" (good) or the raw status with its first underscore turned into a space (error).
  - DNS: "not checked" / "ok" / "problems".
  - Last checked.
  - **Force reconnect**: a ghost button, hidden when the mailbox already needs a reconnect.
- **Empty:** "None connected."
- **Confirm "Make {address} reconnect?"**: "Nothing is saved through this mailbox until the customer signs in to it again. Use it when a token may have leaked." Buttons: Cancel and **Force reconnect**. On error it shows "That did not work."

### Tab: Activity
- **Card "Activity"**, subtitle "Admin actions on this customer and its key events."
- **Each row:** the time, the raw action code with underscores turned into spaces, "by {actor}", and the quoted note.
- **Empty:** "Nothing yet."
- There are no controls.

### Dialogs (all open from the header or the tabs)

All of them except Take down end with the shared optional field **Note** (textarea, hint "Optional. Kept in the audit log.") and an inline error.

#### Grant AI credits · {name}
- **AI credits**: a number input (default 500, step 100). Hint: "Added to each month's allowance while the grant lasts."
- **Expires**: radio buttons.
  - "End of this period ({date})" (default).
  - "On a date": picking it shows a date input.
  - "Never".
- Note.
- **Set waiting work going now (N waiting)**: a checkbox, on by default.
- A preview: "Left after: N this month."
- **Footer:**
  - Cancel.
  - **Grant {N credits}**: primary. It is disabled when the amount is below 1, or when "On a date" is chosen with no date.
- **Success:**
  - The text "Granted N. M waiting added as leads *(seeker: companies)* and K lead(s) set going." or "Nothing was waiting."
  - The button **Done**.

#### Extend access · {name}
- When access has ended, a callout: "Access has ended, so the workspace is read-only. Extending reopens it at once and the worker continues where it stopped."
- **Add**: a select with 7 days · 14 days · 30 days (default) · 90 days · Until a date…
- **Until**: a date input, shown only for "Until a date…".
- A preview: "New end: {date}".
- Note.
- **Footer:** Cancel, and **Extend** (primary; disabled without a preview).

#### Change plan · {name}
- **Plan**: a select with each plan and "Unlimited".
- A summary: "{Plan}: N a month; N people, N mailboxes. Their own overrides and grants stay."
- Note.
- **Footer:** Cancel, and **Change plan** (disabled while the current plan is chosen).

#### Start / Stop automatic work · {name}
- **Stopping:** "Nothing moves by itself: no research, writing, retries or discovery. Runs they start still run, and their mailboxes are still looked after. Their admins cannot start it again; only staff can." For a job seeker there is also an info callout: "Their public pages stay online."
- **Starting:** "The engine does their work by itself again: research, writing, retries and discovery."
- Note.
- **Footer:** Cancel, and **Confirm** (primary).

#### Stop while Review holds · {name}
- **Stop while Review holds**: a number input (1–500). Hint: "No automatic search while this many drafts *(seeker: notes)* wait for them; it resumes below. 1 to 500."
- The help "This is the same setting their admins see under Settings, Limits and budget. They may change it again."
- Note.
- **Footer:** Cancel, and **Save** (disabled when the value is invalid or unchanged).

#### Country rules · {name}
- **Country rules for this customer**: a select.
  - "Same as every customer (now on|off)"
  - "Off"
  - "On"
- **Help:**
  - Seller: "Off: no lead is held or blocked by its country. Leads already held go on when someone there presses Release on their Compliance page. On: leads are checked, and their admins may still switch the rules off."
  - Job seeker: the same text with "company/companies".
- For a job seeker with "On", an attention callout: "Some countries' footers need a postal address. A job seeker's setup does not ask for one, so notes to those countries stop until they add it under Settings, Profile."
- Note.
- **Footer:** Cancel, and **Save** (disabled when unchanged).

#### Take down a public page · {name}
Danger tone; job seekers only.
- **Link to the page**: a URL input. Hint: "Paste the whole address, as it was sent."
- The text "Only this page goes down, at once. It is recorded in the audit log."
- The footnote "They can publish a new one. To stop that, suspend the customer."
- **Footer:** Cancel, and **Take it down** (danger; disabled while the link is empty).
- **Success:** "The page for **{company}** is down. Its link no longer opens." The button **Done**.
- This dialog has **no note field**.

#### Pause all runs / Suspend / Make active · {name}
A single `StatusDialog`.
- **The title:** "Pause all runs", "Suspend" or "Make active".
- **The effect text:**
  - Paused: "Nothing runs for them, not even a run they start (no research, no drafts). They can still sign in and read everything. To stop only the automatic work, use Stop automatic work."
  - Suspended: "Nobody in it can use the workspace, and everyone is signed out now. Nothing is deleted."
  - Active: "The engine runs again and people can work normally."
- **Job seekers also get a pages callout:**
  - Paused: "Their public pages go offline too: a link already sent shows "not found" until you make the customer active again."
  - Suspended: "Their public pages go offline now. They come back when you make the customer active again, so take down a bad page first."
  - Active: "Their published pages are online again, at the same links."
- Note.
- **Footer:** Cancel, and **Confirm**. Confirm is the danger style for Suspend and primary otherwise.

#### Delete · {name}
Danger tone.
- **Body:** "The workspace closes now and everyone in it is signed out. After 30 days its leads, emails *(seeker: profile, sources, companies, notes)*, mailboxes and settings are deleted for good; until then you can restore it. Members keep their accounts and can ask you for a new workspace."
- Job seekers also get: "Their public pages stop answering now and are deleted with the rest. Restoring the customer in time puts them back online at once."
- **Type "{name}" to confirm**: a text input.
- **Delete everything now, without the 30 days to restore it**: a checkbox.
- Note.
- **Footer:** Cancel, and **Delete in 30 days** (danger). The checkbox changes that label to **Delete now**. The button is disabled until the typed name matches.

#### Override dialog: "{limit label} · {name}"
Opened by "Change monthly" (Limits tab) and each "Edit" (Allowances).
- The line "Now: {value or unlimited}. This replaces the plan's value for this customer only."
- **No limit**: a checkbox.
- **New limit**: a number input, hidden when "No limit" is ticked.
- **Until**: a date input. Hint: "Optional. Empty: no end."
- Note.
- **Footer:** Cancel, and **Set** (primary).

### Counts (first load, Overview tab, an active seller)
- **Header:** back link, Grant, Extend, More, plus Open workspace for a superadmin. That is 4–5 controls; the menu adds 8 items.
- **Tabs:** 6 tab buttons.
- **Overview tab:** about 7 controls.
- **Total:** about 17 visible interactive elements. The More menu hides another 8.

### Clutter and confusion
- **Four names for stopping work, all on one page:**
  - "Stop automatic work" (`engine_stop`; the pill says "Automatic work stopped by staff").
  - "Pause all runs" (status `paused`; the access pill says **"Engine paused"**).
  - "Suspend the customer".
  - "Stop while Review holds" (a discovery throttle).

  The pause dialog itself has to explain the difference ("To stop only the automatic work, use Stop automatic work"). On top of that, Platform settings has "Stop the engine for everyone" and Vendors has its own "Pause".
- **Limits are split across two tabs, and both use the same dialog.**
  - "Change monthly" (credits) sits in *Limits and credits*.
  - Seats, mailboxes, campaigns, leads per run and budget sit in *Access and features → Allowances*.
  - The *Limits and credits → History* card lists all of these overrides together, including feature toggles ("feature: discovery").
- **The "Status" card in Access and features is empty of controls.** It only points to "the More menu above".
- **The same numbers repeat across the page.**
  - Credits appear five times:
    - the header subtitle ("used this month");
    - Overview → This period;
    - Overview → Totals;
    - Getting started → "AI credits left";
    - Limits → AI credits.
  - "Last active" appears twice (Totals and Getting started).
  - The member and mailbox counts appear in the header text and again in the tab labels.
- **The credit request banner has only "Dismiss without granting".** The grant itself is the header's "Grant AI credits", so the main action is away from the request it answers.
- **Destructive and benign items mix in one unordered "More ▾" menu** (Change plan next to Suspend and Delete).
  - Delete, Suspend and Pause each have a confirmation dialog.
  - Revoking a grant, undoing an override, changing a member's role and toggling a feature have **no** confirmation.
- **Jargon:**
  - "old step limit:" and "feature:" prefixes in History;
  - the raw `status` word on the Access tab;
  - the raw `gateway` and `status` codes in Mailboxes;
  - raw action codes in Activity;
  - "Stop while Review holds" (named after the customer's Review page, which sellers now see as "Emails ready").
- **"Open workspace" ignores the platform switch.** The link shows for any superadmin, even when Platform settings has "A superadmin may view any workspace" off.
- **Getting started packs a dense block into one card:** 8–10 stats plus a WhatsApp copy tool with a 4-way segmented control and three lines of help.
- **Labels differ for one concept across screens:**
  - "Budget per lead, at most" (Plans) = "Most they may set as budget per lead (AI credits)" (customer).
  - "People" (Plans) = "People (seats)" (customer).
  - "Campaigns" (Plans) = "Active campaigns" (customer).
  - Feature names "directory bypass" / "auto send" (Plans) = "Can skip the lead directory" / "Automatic sending" (customer).

---

## Users (`/admin/users`)

**Route:** `/admin/users`. **Who:** staff; some controls are superadmin-only. **Reached from:** the nav item "Users".
**Purpose:** every account on the platform. Staff invite people to Outbound, sign them out, disable or enable them, and (superadmin only) delete them or set their platform role.

### Header
- **Title:** "Users".
- **Subtitle:** "Everyone with an account. Disabling signs them out everywhere at once."
- **Header actions:** none.

### Sections
1. **Card "Invite someone to Outbound"**
   - **Subtitle:** "They get an email with a link that works once, for 7 days. After setting a password they start their own workspace or ask to join one with its code."
   - **Email**: an email input, placeholder "name@theircompany.com". Pressing Enter submits.
   - **Send invitation**: primary submit button, disabled until the email contains "@".
   - Any errors.
   - **Pending invitations** (shown when there are some): one row per invitation, with the email and **Withdraw** (secondary, small).
2. **Search**: an input with placeholder "Search by name or email" (no visible label).
3. A shared error line: an enable, sign-out or role error, e.g. "That role change was refused: there must be at least one superadmin, and only a superadmin may change roles."
4. **Table** (`StackTable`)

   | Column | What it shows |
   |---|---|
   | Person | the name, or the email; the email shows below a name |
   | Workspaces | a comma list, or "none" |
   | Platform role | **superadmin only, and not your own row:** a select (None / Admin / Superadmin) that saves on change with no confirmation. Everyone else sees the plain text `admin`, `superadmin` or "—" |
   | Last signed in | the date and time |
   | Status | the pill "active" (good) or "disabled" (error) |
   | (actions) | the controls below |

   **Action controls per row**
   - **Sign out everywhere**: a ghost button, on every row.
   - **Disable**: a danger-ghost button. It shows when the user is active and is not you, and opens a confirmation.
   - **Enable**: a secondary button. It shows when the user is disabled, and acts with no confirmation.
   - **Delete**: a danger-ghost button. **Superadmin only**, and not on your own row. It opens a confirmation.
5. **Confirm "Delete {email}?"**: "Their account is erased for good and their mailboxes are disconnected. A workspace where they are the only person is suspended. This cannot be undone; to stop someone signing in for now, disable them instead." Buttons: Cancel and **Delete**.
6. **Confirm "Disable {email}?"**: "They are signed out everywhere now and cannot sign in until you enable the account again." Buttons: Cancel and **Disable**.

**States**
- **Loading:** a 5-row table skeleton.
- **Empty:** "No one matches".

### Counts
- **First load:** 2 (invite email and Send) + 1 search + 2–4 per user row.
- **20 users, seen by a superadmin:** about 80 buttons and selects.

### Clutter and confusion
- **"Sign out everywhere" is on every row,** including your own. Combined with Disable and Delete, the action column can hold 3 buttons per row.
- **Two invitation concepts on two pages:**
  - Here, "Invite someone to Outbound" (an account with no workspace).
  - On Customers, "Invite customer" (a workspace plus its first admin).
  - New-workspace *requests* are on Overview.
  - Workspace membership changes are on each Customer → Members.
- **Platform-role changes save the moment the select changes, with no confirmation,** while Disable needs one.
- **"Withdraw" (an invitation) vs "Revoke" (a grant) vs "Remove" (a member) vs "Dismiss" (a request)** are different verbs for similar "take back" actions.
- The search field has no visible label (only `aria-label`), unlike the Customers search.

---

## Plans (`/admin/plans`)

**Route:** `/admin/plans`. **Who:** staff can view; **editing is superadmin only** (`can_edit`, from the server permission `admin.plans`). **Reached from:** the nav item "Plans".
**Purpose:** the plan catalog in AI credits, the default plan for new customers, and what one AI credit is worth in vendor cost.

### Header
- **Title:** "Plans".
- **Subtitle:** "The catalog, in AI credits. A change applies to every customer on the plan at once."
- **Header action:** **New plan** (primary). **Superadmin only.**

### Sections
1. A shared error line (for "Make default").
2. **When you cannot edit,** an info callout: "Only a superadmin can change plans and the value of an AI credit. You can give a customer extra AI credits on their page."
3. **Card "What an AI credit stands for"**
   - **Subtitle:** "Customers pay per lead, not per call: 4 AI credits when it is researched and 6 more when it is reached. This rate only turns what vendors billed for a lead into AI credits, to hold it to the budget per lead."
   - **One AI credit equals this much vendor cost, in US cents**: a number input, disabled for non-superadmins.
   - **Save rate**: a secondary button. **Superadmin only.**
4. **Plan cards** (a 3-column grid, one card per plan)
   - **Title:** the plan name, plus the pill "default for new customers" (good) on the default plan.
   - **Subtitle:** "N customer(s) · N days of access" or "no end date".
   - **Actions (superadmin only):**
     - **Make default**: secondary, small, not on the default plan.
     - **Edit**: primary, small.
   - **Body:**
     - A large figure: "N credits a month".
     - A small table:
       - Budget per lead, at most.
       - People · mailboxes · campaigns (∞ means no limit).
       - Features, as raw codes with spaces (e.g. "discovery, directory bypass"), or "none".

### Dialog: Edit {plan} / New plan
- **Code**: a text input.
  - New plan: hint "Letters, digits, - and _".
  - Existing plan: disabled, hint "Fixed.".
- **Name**.
- The note "Leave a number empty for no limit."
- **AI credits a month**: hint "A lead or company uses 4 when researched, 6 more when reached."; placeholder "No limit".
- **Budget per lead, at most**: hint "The most a customer may set, in AI credits."
- **People**, **Mailboxes**, **Campaigns**: number inputs, placeholder "No limit".
- **Days of access for a new customer**: hint "Empty: no end date."
- **Features**: 4 checkboxes labelled with raw codes:
  - discovery
  - directory bypass
  - follow ups
  - auto send
- **Footer:**
  - Cancel.
  - **Save**. On a plan in use, the label reads **Save · applies to N customer(s)**. It is disabled without a code and a name.

### Counts
- **Superadmin with 3 plans:**
  - 1 header button;
  - credit-rate input and Save rate;
  - 2 buttons per plan.

  About 9 controls.
- **Platform admin:** 0 enabled controls (the rate input is shown disabled).
- **Edit dialog:** 9 inputs and 4 checkboxes.

### Clutter and confusion
- **The credit-rate card explains the pricing model in a dense paragraph.** It also implies vendor cost per lead is converted to credits, while other screens show "AI credits" per vendor and per model.
- **Feature labels are raw codes** ("directory bypass", "auto send", "follow ups"). The Customer → Features card names the same switches in plain words, and two of them are "not built yet" but still offered here without saying so.
- **Plan editing does not expose "Leads per run"** (`max_leads_per_run` passes through unchanged), yet each customer can override it.
- **A platform admin sees a disabled rate input and read-only cards.** The callout repeats that they cannot edit; the page is mostly view-only for them.
- **"Make default" is the label for both a plan here and an AI model on Vendors.**

---

## Platform settings (`/admin/settings`)

**Route:** `/admin/settings`. **Who:** staff. These switches are not gated in the client, and the server needs only `admin.write`, so **a platform admin can switch the superadmin view on or off too**. **Reached from:** the nav item "Settings".
**Purpose:** switches that affect every customer: the engine kill switch, country rules, the announcement banner, and the superadmin's read-only view.

### Header
- **Title:** "Platform settings". The nav calls the page "Settings".
- **Subtitle:** "Switches that affect every customer."

### Cards, top to bottom (none of them fold)
1. **"Stop everything"**
   - **Subtitle:** "The kill switches. Customers can still sign in and read." There is only one switch.
   - **When stopped,** an error callout "The engine is stopped for every customer": "No research, no emails, no drafts anywhere until you switch it back on."
   - **Buttons:**
     - Running: **Stop the engine for everyone…** (danger). It opens a confirmation.
     - Stopped: **Switch the engine back on** (primary). It acts at once, with no confirmation.
   - An error line.
2. **"Country rules"**
   - **Subtitle:** "Rules that hold or block leads because of their country (consent, companies only, no cold email). This applies to every customer without a choice of their own; change one customer from their page, More."
   - **Apply country rules**: a checkbox that saves at once, with no confirmation.
   - **The help changes with the state:**
     - On: "On: each customer's admins may still switch their own off."
     - Off: "Off: no lead is held or blocked by its country, and the sender is responsible for following local law. The do-not-contact list, opt-outs and email footers still apply."
   - An error line. **This is the same error object as card 1, so one failure shows in both cards.**
3. **"Announcement"**
   - **Subtitle:** "Shown at the top of every workspace. Empty: none."
   - **Message**: a textarea, 2 rows.
   - **Save**: primary, disabled until the text changes.
   - The save note "Saved.".
4. **"Superadmin (alpha only)"**
   - **Subtitle:** "Lets a superadmin open any workspace, read-only, for support. Every visit is audited. Switch it off once a proper support role exists."
   - **A superadmin may view any workspace**: a checkbox that saves at once.
5. **Confirm "Stop the engine for everyone?"**
   - **Body:** "Every customer's research, email finding, writing and drafting stops at once. Leads are kept and continue when you switch it back on."
   - The person must **type "STOP"**.
   - **Buttons:** Cancel and **Stop everything**.

**States:** while loading, the shared `QueryState`.

**Counts:** 5 controls (the Stop button, 2 checkboxes, the textarea and Save).

### Clutter and confusion
- **The stop actions overlap in name:**
  - The card is "Stop everything".
  - The button is "Stop the engine for everyone…".
  - The confirm button is "Stop everything".
  - The callout says "The engine is stopped".

  These sit beside per-customer "Stop automatic work" and "Pause all runs". "Kill switches" (plural) heads a card with one switch.
- **Asymmetric guarding:**
  - Stopping needs "STOP" typed in.
  - Switching back on is one click.
  - The global country-rules checkbox is one click too, and it changes compliance for every customer.
- **The same error shows twice:** the shared `patch.error` appears under both the Stop and Country rules cards.
- **The country-rules subtitle points staff to "their page, More",** a path written in prose.
- **"Superadmin (alpha only)" is a platform-level switch that plain admins can flip,** while only superadmins benefit from it. Customer → "Open workspace" does not reflect it.

---

## Vendors and keys (`/admin/vendors`), with the AI models card

**Route:** `/admin/vendors`. **Who:** staff. **Reached from:** the nav item "Vendors & keys".
**Purpose:** the paid third-party services. Staff manage each vendor's keys, see each vendor's monthly use and cost, set monthly caps and pause vendors. The page also lists the free services, chooses the AI models (`Models.tsx`), and edits the environment's LLM settings and model charges.

### Header
- **Title:** "Vendors and keys". The nav says "Vendors & keys".
- **Subtitle** (long): "The third-party services the platform pays for. A vendor can have as many keys as you add: each call uses one at random and skips a key that is refused, rate limited or out of credit. A new key reaches the worker on its next run; no restart."
- **Header actions:** none.

### Sections, top to bottom
1. **Success callout**, after adding keys: "{Vendor}: N key(s) added; N was/were already there."
2. **A shared error line** for rollback, remove, pause, reveal and test errors.
3. **Vendors table** (`StackTable`, one row per vendor)

   | Column | What it shows |
   |---|---|
   | Vendor | the name |
   | Does | the role text, muted |
   | Keys | **With no stored keys:** the masked key (mono), "from the environment" when that is its source, and **Test** (ghost; environment key and testable). **With stored keys:** "N keys · each call uses one at random" when there are several, then per key (the first 5; **Show all N keys / Show fewer** toggles the rest) the masked key, "key {slot} · {date}", the vendor balance text (red unless state is ok), and the per-key buttons below, plus a test result line (green, red or muted) |
   | AI credits this month | "{credits}" plus " of {cap}" when there is a cap, "$N billed", the balance "N {unit} left, {note}" (red at 0 or below; the tooltip explains it is checked about every 10 min), and **Set cap** / **Change cap** (a text link) |
   | Status | one pill: "out of credit", "paused", "off", "key refused" (3 or more refusals) or "live". It can add "refused N× in the last day" and "paused by itself; resumes when it has credit" |
   | (actions) | **Add key** / **Add keys** (secondary), and **Pause** / **Resume** (ghost; hidden when the vendor is off) |

   **Per-key buttons**
   - **Replace**: ghost.
   - **Test**: ghost; only for testable vendors. Tooltip: "Makes one small real call to check the key works".
   - **Reveal**: ghost.
   - **Roll back**: ghost; only when a previous key exists.
   - **Remove**: ghost. Tooltip: "Stops using this key. It can be rolled back for 30 days." **There is no confirmation,** and it is not styled as a danger button.
4. **Card "Free services"**
   - **Subtitle:** "They cost nothing and have no key to manage here. The last 24 hours, all customers."
   - **Table:** Service · Calls · Errors (red when above 0).
   - **The service names:**
     - GitHub (job seekers' accounts)
     - Job boards (open roles)
     - Y Combinator directory
     - Tech.eu
     - HN Who is hiring
     - Company job boards
     - Our lead directory
   - It has no controls.
5. **Card "AI models"** (`ModelsCard`)
   - **Subtitle** (long): "Every model call uses the default model unless another is chosen for research or writing. The writing model writes emails, and job seekers' notes, profiles and public pages: it is sent their résumé. A change applies from the next call; no restart."
   - **Header actions:**
     - **Add the current model**: secondary, small. It shows only when no models exist.
     - **Add a model**: primary, small.
   - **With no default model,** an info callout: "No default chosen: the environment's settings are used ({provider · model}). Add a model and make it the default to manage it here."
   - **Table:**

     | Column | What it shows |
     |---|---|
     | Model | the label, with pills "default" (good), "writes emails, notes, profiles and public pages" (muted) and "reads sites and news" (muted); the model id in mono; "temperature N · max N tokens · reasoning X"; a test result |
     | Provider and address | the provider code with spaces, and the base URL truncated, or "the provider's own address" |
     | Price per million tokens (USD) | "$N in · $N out", or "price not set" |
     | Key | the masked key, or "the Language model key" |
     | (actions) | the buttons below |

   - **Per-row buttons:**
     - **Make default** (secondary): not on the default.
     - **Use for writing** (ghost): there is a default, and this row is neither the default nor the writer. Tooltip: "...Must use the same provider and address as the default".
     - **Use for research** (ghost): the same kind of condition, for the research model.
     - **Stop reading** (ghost): on the research model.
     - **Stop writing** (ghost): on the writer.
     - **Test** (ghost).
     - **Edit** (ghost).
     - **Remove** (ghost): only on a model with no role. **There is no confirmation.**
   - **Below the table** (when a default exists): **Go back to the environment's settings** (ghost).
   - An error line.
6. **Card "Environment settings and other charges"** (**collapsible, closed by default**)
   - **Subtitle:** "Used only while no default model is chosen above, and for charges of models not in the list. The key is the Language model row above."
   - **7 text inputs:**
     - Provider
     - Base URL
     - Model
     - Writer model (blank: same)
     - Research model (blank: same)
     - Temperature
     - Max tokens
   - **Sub-heading "Each model's charge, in AI credits"**, with the help "Per million tokens sent to the model (input) and written by it (output). Kept for reference: customers pay per lead, so model calls use no AI credits."
   - **An editable table:** Model (input) · Input, per million tokens (number) · Output, per million tokens (number) · **Remove** (ghost).
   - **Add a model**: secondary, small. It adds a blank row.
   - **Save**: primary. On success: "Saved. The worker uses it on its next run."
   - An error line.

### Dialogs

#### Add {vendor} keys
- **Keys, one per line**: a mono textarea, 8 rows. Hint: "Each key gets its own slot, stored encrypted. There is no limit; a key the vendor already has is skipped. Each call uses one key at random."
- **Footer:** Cancel, and **Add key** / **Add N keys** (disabled while empty).

#### Replace / Add {vendor} key {slot}
- **New key**: a password input. Hint: "Stored encrypted. The previous key is kept for 30 days so you can roll back."
- **Footer:** Cancel, and **Save key** (disabled under 8 characters).

#### Monthly cap for {vendor}
- **Cap in AI credits**: a number input. Hint: "When this month's calls to it reach it, across every customer, the vendor is paused and staff are emailed. Empty: no cap."
- **Footer:** Cancel and **Save**.

#### {vendor} key {slot} (reveal)
- An attention callout: "This view is recorded in the audit log."
- The full key in a code block.
- The button **Done**.
- The key is fetched as soon as **Reveal** is clicked, with no step in between.

#### Add a model / Edit {model}
- **Name shown here**: placeholder "DeepSeek V3 on DeepInfra".
- **Code**: hint "Fixed." / "Already used." / "Letters, digits, . - _"; disabled when editing.
- **Provider type**: a select with these options:
  - OpenAI-compatible (DeepInfra, Groq, Together, OpenRouter, vLLM…)
  - OpenAI
  - Anthropic
  - Google Gemini
  - Ollama (on your own server)
  - GitHub Copilot

  Hint: "How the engine talks to it. Most hosted open models use the OpenAI-compatible type with the host's base URL."
- **Model name at the provider**: hint "Exactly as the provider spells it."
- **Base URL**, or **Base URL (required)**: the hint changes with the provider.
- **API key**: a password input. The hint is one of:
  - "This provider needs no key."
  - "Stored (…). Leave empty to keep it."
  - "Stored encrypted and never shown again. Empty: the Language model vendor key above is used."
- **Remove its own key (use the Language model vendor key)**: a checkbox, shown when editing a model that has its own key.
- **Temperature** (0 to 2), **Max tokens** ("Reasoning models need room"), and **Reasoning effort** (a select: none / low / medium / high; "Only for models that think").
- **Price per million input tokens (USD)** ("What it reads") and **Price per million output tokens (USD)** ("What it writes"), in dollars.
- The footnote "These two are kept for reference: customers pay per lead, so model calls use no AI credits."
- **Footer:** Cancel, and **Save model** (disabled until it is ready).

### Counts (typical: ~10 vendors, 1–2 keys each, 3 models)
- **Vendors table:**
  - each key: 4–5 buttons;
  - each vendor: Add keys, Pause and the cap link.

  That is about 10 × (5 + 3) ≈ **80 buttons**.
- **Models card:**
  - 2 header buttons;
  - 4–6 per row;
  - the "Go back" button.

  About 18.
- **The collapsed environment card:** 1 toggle; opened, it adds 7 inputs, 4 per charge row, Add and Save.
- **Total on first load:** about **100 interactive elements**. This is the densest screen in the console.

### Clutter and confusion
- **There are three places for the language model:**
  - the "Language model" row in the vendors table, which holds the shared key;
  - the "AI models" card, where each model has its own key and credit charge;
  - "Environment settings and other charges", which has *another* model list with per-million charges.

  The help text cross-references them ("The key is the Language model row above", "Empty: the Language model vendor key above is used"). There are two "Add a model" buttons on the page, one in each model card, and they do different things.
- **The charges are labelled "kept for reference … use no AI credits",** yet the vendor column and the Overview card count "AI credits this month" per vendor. It is unclear what counts.
- **Per-key button walls:** Replace, Test, Reveal, Roll back and Remove, all ghost buttons in a single line, repeated for up to 5 keys before folding. The destructive "Remove" looks the same as "Test".
- **Status vocabulary:** "out of credit", "paused", "off", "key refused" and "live" in pills, plus the balance and refusal text spread across two different columns. The Status column and the credits column both carry health signals.
- **Model row buttons depend on role combinations** (Make default, Use for writing, Use for research, Stop reading, Stop writing), with up to 8 buttons in one row. "Make default" also clears the writer and research choices, with no warning.
- **The "Set cap" / "Change cap" text link sits inside a data column,** styled differently from every other action.
- **The page mixes paid vendors, free services, AI models and environment overrides,** with no tabs or anchors.
- **The header subtitle explains key rotation in three sentences,** where one would do.

---

## Lead directory (`/admin/directory`)

**Route:** `/admin/directory`. **Who:** staff. **Reached from:** the nav item "Lead directory".
**Purpose:** the shared, cross-customer directory of verified contact facts. Staff decide on reports of wrong facts, browse and edit people and company patterns, and look up the confirmation history of a single fact.

### Header
- **Title:** "Lead directory".
- **Subtitle:** "Verified facts shared between customers. Nothing here shows who contributed or looked something up."

### Sections, top to bottom
1. **Figures** (5 tiles):
   - Companies
   - People
   - Addresses
   - Hits this month ("N of N")
   - AI credits saved this month
2. **Card "Reports to decide (N)"**
   - **Subtitle:** "Until you decide, the reported address is not served to anyone."
   - **Table:** Fact (mono key) · What is wrong (the raw field name with spaces) · Reported (date and time) · buttons.
   - **Buttons per row:**
     - **Accept correction**: secondary.
     - **Reject**: ghost.
     - Neither asks for confirmation, and neither takes a note (the note is sent as `""`).
   - **Empty:** "Nothing waiting".
   - An error line.
3. **Card "Browse and edit"** (`DirectoryBrowser`)
   - **Subtitle:** "Everything the directory holds. A change here is served to every customer at once."
   - **Tabs:** "People and addresses" (the default) · "Companies and patterns".
4. **Card "Look up one fact"**
   - **Subtitle:** "An address or a domain: when each source last confirmed it."
   - **Address or domain**: a text input. It searches after 3 or more characters, with no button.
   - **Results:** "{time} · {target} · from {source}", or "Nothing observed."
5. **Footnote,** when some observations are unfolded: "N new observations are waiting for the next pass."

### Tab: People and addresses
- **Search**: placeholder "Search address, name or company".
- **Add a person**: primary button.
- **Table:**

  | Column | What it shows |
  |---|---|
  | Person | the full name, with the title (or "no title") below |
  | Address | mono |
  | Company | the domain |
  | Status | the pill "verified" (good), "invalid" (error) or "disputed" (attention); plus "left the company" |
  | Verified | the date · the source |
  | (actions) | **Edit** (ghost) and **Remove** (danger-ghost) |

- **Pager:** "N in all · page X of Y", with **Previous** and **Next** (secondary). The page size is 25.
- **Empty:** "Nothing matches", or "The directory is empty".
- **Confirm "Remove {email}?"**
  - "It stops being served to every customer, with anything noted about it."
  - The checkbox **Also never add this address again**, with the hint "Use it when the person asked to be removed."
  - Buttons: Cancel and **Remove**.

#### Dialog: Add a person / Edit {name}
- **First name**
- **Last name**
- **Work email**
- **Company website**: new only; hint "For example acme.com."
- **Job title**
- **LinkedIn profile**
- **Edit only:**
  - **Address status**: Verified / Disputed / Invalid; hint "Only verified is served."
  - **Still at the company?**: Unknown / Yes / Left.
- **Footer:** Cancel, and **Save** (disabled without a valid email and both names, or, for a new person, a domain).

### Tab: Companies and patterns
- **Search**: placeholder "Search by domain".
- **Add a company**: primary button.
- **Table:**
  - Company: the domain, with the name below.
  - Country.
  - Email pattern (mono).
  - **Agreeing**: the raw `pattern_confidence` number.
  - **Edit** (ghost) and **Remove** (danger-ghost).
- **Pager**, as on the People tab.
- **Empty:** "Nothing matches", or "No company patterns yet".
- **Confirm "Remove {domain}?"**: "Its stored pattern stops being used. People and addresses at it are not removed."

#### Dialog: Add a company / Edit {domain}
- **Website**: disabled when editing.
- **Name**.
- **Country code**: hint "Two letters, for example GB."; at most 2 characters.
- **Email pattern**: hint "For example {first}.{last}. A pattern set here is trusted."
- **Footer:** Cancel and **Save**.

### Counts (first load)
- Report buttons: 2 per report.
- Browser:
  - 2 tabs;
  - search;
  - Add a person;
  - Edit and Remove for each of 25 rows (50 buttons);
  - Previous and Next.
- Look-up input.

That is about **58 + 2 × reports** controls.

### Clutter and confusion
- **One long page stacks four jobs:** figures, the moderation queue, a full CRUD browser with two tabs, and a history look-up. The look-up sits *below* a 25-row table, so it is easy to miss.
- **Jargon:**
  - "Agreeing" (pattern confidence);
  - "Hits this month: N of N";
  - "observations … waiting for the next pass";
  - "Fact";
  - the raw field name in "What is wrong".
- **"Accept correction" and "Reject" act at once, with no confirmation and no note,** even though most other console changes ask for a note "kept in the audit log".
- **"Remove" is used for both a person and a company pattern,** with different consequences.
- **Three similar search fields on one page:**
  - the People search;
  - the Companies search;
  - "Address or domain" (Look up one fact).
- **The browser uses "Company website" and "Website" for what the table calls "Company" / domain.**

---

## Audit log (`/admin/audit`)

**Route:** `/admin/audit`. **Who:** staff. **Reached from:**
- the nav item "Audit log";
- the Overview card "Recent admin activity" → **Audit log** link.

**Purpose:** every change staff make, every superadmin visit to a workspace, and many account and security events, filterable and exportable.

### Header
- **Title:** "Audit log".
- **Subtitle:** "Every change an admin makes, and every time a superadmin opens a workspace."
- **Header action:** **Export CSV** (an outline link with a download icon). It downloads `/api/admin/audit.csv` with the current filters.

### Filters
- **Action**: a select. It has "All" plus **81 options**: raw codes with underscores turned into spaces, ungrouped in the UI (the code groups them only in comments). For example: "customer created", "workspace request dismissed", "sessions revoked by admin", "vendor key rolled back", "directory removal confirmed".
- **Since**: a date input.

### Table (at most 300 rows; there is no paging)
| Column | What it shows |
|---|---|
| When | the date and time |
| Who | the actor, or "—" |
| Customer | the workspace, or "—" |
| Action | the raw code with spaces |
| Note | the note |
| Details | **raw JSON** of `data`, truncated, with the full JSON in a tooltip |

**States**
- **Loading:** a 6-row skeleton.
- **Empty:** "Nothing recorded for that".

### Counts
3 controls: Export, Action and Since.

### Clutter and confusion
- **An 81-item flat dropdown of developer codes** with no grouping or search.
- **The Details column shows raw JSON.**
- **The table caps at 300 rows silently,** with no "showing 300 of N".
- **The subtitle undersells the scope.** The log also records customer-side events (join requests, password resets, MCP apps), not just "every change an admin makes".
- **The same raw-code rendering appears in Overview "Recent admin activity" and Customer → Activity.**

---

## Cross-console patterns (for the redesign)

### Vocabulary drift
| Concept | Names used |
|---|---|
| Stopping work | Stop automatic work · Pause all runs · Engine paused (pill) · Suspend · Stop while Review holds · Stop the engine for everyone · Stop everything · Pause (vendor) |
| Taking back | Revoke (grant) · Undo (override) · Withdraw (invitation) · Dismiss / Dismiss without granting (request) · Remove (member, key, model, entry) · Reject (report) |
| Access state | Open / Ended (read-only) / Closed (filter) vs No end / Until / Ended / Suspended / Engine paused (pill) |
| Plan limits | People = People (seats) · Campaigns = Active campaigns · Budget per lead, at most = Most they may set as budget per lead (AI credits) |
| Features | raw codes on Plans vs sentence labels on Customer |
| The settings page | "Settings" (nav) vs "Platform settings" (title) |
| Vendors | "Vendors & keys" (nav) vs "Vendors and keys" (title) |

### Confirmation is inconsistent
- **Typed or dialog confirmation:**
  - Delete customer;
  - Stop engine (typed "STOP");
  - Suspend, Pause, Engine stop/start;
  - Disable or delete a user;
  - Remove a member;
  - Force reconnect;
  - Remove a directory entry.
- **One click:**
  - switching the engine back on;
  - global country rules;
  - the superadmin view switch;
  - platform-role change;
  - member-role change;
  - Revoke a grant, Undo an override;
  - Remove a vendor key, Reveal a key;
  - Remove a model, Make default (which clears the writer and research models);
  - Accept or reject a directory report;
  - feature toggles.

### Superadmin-only controls in the client
- Customer header → **Open workspace**.
- Users → **Platform role** select, and **Delete**.
- Plans → **New plan**, **Make default**, **Edit**, and **Save rate** (with an enabled rate input).

The platform "Superadmin (alpha only)" switch is *not* superadmin-only.

### Things kept out of the URL
No console filter, tab or search is kept in the URL. That covers:
- the Customers filters;
- the Customer tab;
- the Users search;
- the Directory tab and page;
- the Audit filters.
