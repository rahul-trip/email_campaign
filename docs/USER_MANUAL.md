# Outbound Engine — User Manual

**Covers:** the application as built through Phase 3 (the engine, the command line, and the web app).
**For:** the person who runs the outreach (the operator). You do not need to read code.
**Not covered yet:** follow-up emails, reading replies, bounce handling, automatic sending and multiple users. Those are Phases 4–6; see [phases/](phases/README.md).

---

## 1. What the application does

You give it companies you want to contact. For each one it:

1. **researches** the company's own website;
2. **finds the right person** and works out their email address, checking that it will not bounce;
3. **writes** a short first email, in your voice, with the legally required footer for the country;
4. **waits for you** to read, edit and approve it;
5. **saves it as a draft** in your mailbox. You press Send yourself, from your normal mail program.

Two rules hold everywhere:

- **Nothing is ever sent by the application.** It only places drafts in your Drafts folder.
- **Nothing is drafted until you approve it.** Approval is checked again at the moment of drafting.

It is built for about 5–50 new companies a week. You pay for leads in **AI credits**: 10 credits for a lead that reaches an email or LinkedIn message; 4 for a lead we researched but could not reach; nothing for companies screened out before they become leads.

### What this version does not do

- It writes the **first email only**. There are no automatic follow-ups yet.
- It does **not read replies** or react to bounces.
- It does **not send**. Drafts only.
- Accounts are **invitation only**. There is no sign-up page, no two-step sign-in and no sign-in with Google or Microsoft yet.
- On the sign-in page, **Ask for an invitation** opens the contact form at <https://thehumanfriend.com/#contact>.

See also [section 13](#13-known-limits-in-this-version).

---

## 2. Before you start

You need the following in place once. [README.md](../README.md) has the commands.

| You need | Where it goes | Without it |
|---|---|---|
| Vendor keys: search (Tavily), email finders and verifier (for example Hunter, ZeroBounce, MyEmailVerifier) | `.env` | The run stops with "not configured" and names what is missing |
| A model key (any OpenAI-compatible provider) | `.env` | Research and writing cannot run |
| A connected mailbox | Settings → Mailboxes | The engine works up to "approved" but cannot make drafts or read your Sent folder |
| `SECRETS_KEYS` (encrypts the mailbox passwords and sign-ins; `uv run outbound secrets new-key`) | `.env` | A mailbox cannot be connected |
| An account: `uv run outbound users create` (below), or an invitation from someone who has one | The command line, once | You cannot sign in |
| Email for invitations and password resets: `SMTP_HOST`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `EMAIL_FROM`, `APP_BASE_URL` | `.env` | On your computer the links are printed in the `serve` terminal instead. On the server the app will not start |
| Your **sender profile**: who signs (name and title) | Settings → Sender profile | The writer refuses to produce an email. The legal name and postal address are optional: without them the footer uses your company name and the opt-out line (while country rules are on, a country footer that needs them does stop the email) |
| A **campaign**: wanted job titles and a description of your ideal customer | Campaigns | Contacts cannot be ranked and fit cannot be scored well |

Keep `.env` private. It is never committed to git.

---

## 3. Starting and signing in

Open two terminal windows in the project folder.

```bash
uv run outbound serve      # the web app and API, at http://127.0.0.1:8000
uv run outbound worker     # does the work you start from the browser
```

- **Both must be running.** The web app only *queues* a run; the worker carries it out, for every workspace in the database. Every 15 minutes it also retries failed leads, collects catch-all answers, reads the Sent folder and runs any leads that are due. If you press Start run and nothing happens, the worker is not running.
- Open <http://127.0.0.1:8000> and sign in with your **email and password**, or choose **Email me a sign-in link** to get a single-use link by email (valid for 15 minutes; press **Sign me in** on the page it opens; a newer link replaces earlier ones; platform staff use their password, and at most three links are sent to one address in 15 minutes).
- **The first account** is made on the command line; everyone after that is invited from the app:
  ```bash
  uv run outbound users create --email you@example.com --workspace default
  ```
  It asks for a password: 8 to 128 characters with an uppercase letter, a lowercase letter, a number and a special character (a space inside counts). A longer password is safer than a short one. Add `--platform-role superadmin` to make yourself the platform's staff as well.
- **Moving an install from before Phase 6b** (one shared password): `uv run python -m scripts.migrate_first_tenant --name "Your company" --email you@example.com` shows what it would do; add `--apply` to do it. It renames the `default` workspace and makes you its admin and the platform's superadmin.
- The web app listens only on your own computer. Five wrong passwords in a minute from one computer, or ten in 15 minutes for one account, pause sign-in. A sign-in lasts until you have been away for 24 hours, and at most 14 days (8 hours and 3 days for platform staff).
- **Forgot your password?** Ask for a reset link on the sign-in page. It works once, for 30 minutes, and signs you out everywhere else. When you open the link the page first checks it: a link that was used or has run out shows a card with **Email me a new reset link** at once, before you type a password. At most three links are sent to one address in 15 minutes: after that, wait before asking again. If you were invited but have not accepted yet, asking sends your invitation again with a fresh link (the old one stops working), and the page says the same thing either way.
- The database is the local file `outbound.db` unless `.env` says `DATABASE_BACKEND=postgres`, which uses `POSTGRES_URL` (the Supabase database) instead. Change that one line to switch.
- First time only: `uv run outbound db upgrade` and `uv run outbound seed` create the database, a default workspace, a default campaign and the country rules.
- **On the server** the app and worker run all the time, at the address your team set up (always https). A deploy sets up the database itself and restarts both processes for a few seconds, so avoid deploying while a run is going. Logs, restarts and CLI commands on the server are in the [deployment guide](technical/operations/deployment.md), section 3; when something goes wrong there, see the [runbooks](technical/operations/runbooks/README.md).

### 3.1 Accounts, invitations and workspaces

- **Workspaces.** A workspace is one company's leads, campaigns, settings and people. Its address in the browser starts with `/w/` and its short name, for example `/w/acme-energy/leads`, so a link you send a colleague opens the same workspace. If you belong to several, the workspace name at the top left switches between them. Opening the bare address (`/`) takes you to the one you used last.
- **Invitations.** Two kinds. A platform admin can invite someone to Outbound itself, from the console's **Users** page: the person sets a password and then starts their own workspace or asks to join one (below). Admins invite people into their own workspace from **Settings → Team**. The invitation email has a link that works once, for 7 days: a new person gives their name, chooses a password and accepts the Terms; someone who already has an account signs in with the invited address and presses **Join**. A newer invitation to the same address replaces the old link.
- **Starting or joining a workspace.** Someone invited to Outbound itself, with no workspace yet, sees **Get started**. **Start a workspace** makes one and the person becomes its admin. **Join a workspace** takes the **join code** that the workspace's admins share (shown in **Settings → Team → Join requests**, where an admin can also make a new code; the old one stops working at once). The request waits for an admin, who gets a number on the **bell** at the top right and finds it under **Settings → Team → Join requests**: **Approve** (choosing member or admin) or **Reject**. The person is told on their own bell and on the Get started page, and can open the workspace once approved. A wrong code is not accepted more than 10 times an hour.
- **If your workspace was deleted.** Your account stays. When you sign in, the Get started page says *Your workspace was deleted* and offers **Ask for a new workspace** instead of starting one: give the company name (and, if you like, its website and a note). The platform team sets it up, you become its admin, and you get an email.
- **Roles.** An **admin** can do everything in the workspace. A **member** does the daily work: adding leads, runs, review, campaigns, suppressing an address. Only admins manage the team, the sender profile and limits, country rules, forgetting a person and deleting a lead; members see a message saying so. A workspace always keeps at least one admin.
- **Your account** (the round button at the top right): change your password, sign out every other device, sign out, or delete your account.
- **Superadmin view (alpha only).** The platform's superadmin can open any workspace to help. A red banner, *Superadmin view of …, read-only*, stays at the top the whole time, nothing can be changed, and every such visit is recorded. **Exit** leaves it.

### 3.2 Setting up a new workspace

A new workspace starts **empty**: your company's name and website, the country rules and one empty campaign, nothing else. When an admin accepts the invitation they land on **Set up your workspace**, four steps (open it again any time at `/onboarding`, or from the **Get started** card on the Dashboard):

1. **Your company:** the sender profile (what the writer may truthfully say, the legal name and postal address the footers print, who signs). Nothing is written until you confirm it.
2. **A mailbox:** where approved emails are saved as drafts. You can skip it and connect one later.
   Until a mailbox works, a soft "Mailbox not connected" (or "needs attention") chip with a pulsing dot sits in the top bar (on narrower screens just "Mailbox"; hover for the full text), a dot with a tooltip marks Settings in the menu, and a job seeker's Today shows a slim card with **Connect mailbox**. Nothing is blocked; it all disappears once a mailbox is healthy.
3. **Who to reach:** the job titles you want and your ideal customer. In the guided setup you are first asked three optional questions (example customers, who you never sell to, what makes a buyer act now); your answers go into the brief exactly as you typed them. If the brief has no summary, fewer than two must-haves or no rule-out, setup shows what is missing and asks you to press *Continue anyway* to go on. The company size you serve in step 1 is saved and starts the brief's size. This step cannot be skipped: until the workspace has an active campaign with job titles and an ideal customer, every page except Settings and this setup shows **Create your campaign** (a member sees a note that an admin has to do it). The first campaign is the active one; see 5.8.
4. **Your first leads.** *Find 10 companies now* starts a discovery run (or bring your own list). While it works the step shows **Deep research in progress, check back soon**, with what it is doing (*Looking for companies*, *Checking fit*, *Researching the leads*) and how many companies it has checked and added so far, and lists the companies as they arrive, each with its decision. You do not have to wait on this page. The step says the search is real (no made-up examples) and can take a few minutes; after about 12 seconds it points at **Skip**, which leaves the search running and tells you on the bell when it is done. The phase boxes (*Looking for companies*, *Checking fit*, *Researching the leads*) open a short explanation and fit a phone.

A tick appears as soon as a step is done, wherever you did it. The **Setup check** in Settings shows the same list: *missing* items stop emails being written; *worth a look* items (DNS, country-rule review, no leads yet) do not.

### 3.3 Plans, AI credits and waiting

Your workspace is on a **plan** that gives a number of **AI credits** a month, counted from the day it started: **Free 50, Starter 2,000, Pro 10,000** by default. Your first workspace also starts with **500 welcome credits**, shown under extra credits on the plan page; they expire a month after signup. A lead costs a flat price: **10 credits for a lead that reaches an email or LinkedIn message; 4 for a lead we researched but could not reach; nothing for companies screened out before they become leads** (including a company found by discovery whose own website rules it out). Each lead pays each part once: retries, *Find email again*, *Find more people*, rewrites and LinkedIn lookups on it are included, and a failed lead retried to success pays only the missing 6. Searching for companies, setup and drafting your brief are free, and adding a company uses no credits itself. **Settings → Plan and usage** shows the month's credits, any extra credits you were given, what is used and what is left, and **Where your credits went**: leads reached, leads researched but not reached, and earlier per-call charges (from before per-lead pricing, 2026-12-02), adding up to Used. A run's page says how many leads it reached and researched; later work on those leads is counted on the plan page, not on the run.

When the AI credits run out nothing is lost and nothing fails:

- A company you add is saved as **waiting for AI credits** (on **Add leads**), and becomes a lead when credits are back.
- A lead starts research only with 4 credits left and goes on past qualification only with 6 (unless it already paid that part). Otherwise it stops before that step, keeps its status (an approved email stays approved, and is still saved to your mailbox, which uses none) and appears under **Failed leads → Waiting for AI credits**. A step that had already started finishes, so you may go a little past your allowance (a little more than before, as several leads are worked on side by side).
- Search for new companies waits until 4 credits are back. **Write it again** and **Ask for changes** are included in the lead's price and work even with no credits left.

Waiting work continues **by itself** as soon as credits are back: when the month renews, when the team who runs the service gives you extra credits or a larger plan, or when they extend your access. **Resume** (on a lead, or **Resume all now**) tries at once; without credits it says when they renew. Past the **access date** the workspace is read-only: you can read everything, but nothing can be added or run until access is extended. **Settings → Plan and usage** has **Ask for more AI credits** (say how many if you know), which works even then.

**Asking the team, and where the answer goes.** Requests to the Outbound team (more AI credits, more time, a question, feedback) and their answers are kept in **Settings → Messages**. One request for credits and one for more time may wait at a time: while one waits, the Plan page shows it in place (*You asked for 500 credits on 11 Dec · Waiting*) and its button is off with the reason; once the team answers, the line says *Answered · Read the reply* and links to it. **Ask for more time** is on the banner that says your access ends soon (or has ended) and on the Plan page under **Access**: a short, optional note in a small dialog. After you ask, the banner says *You asked for more time on 11 Dec · Waiting* instead. The team's answer also reaches your bell and your email.

**Set up again.** In Settings → Setup check, **Set up again** reopens the five setup steps from step 1: "Go through the 5 setup steps again. Nothing is deleted." Your leads, notes, outcomes, proof pages, mailbox and answers stay, and every step is filled in from what is saved. Step 4 shows how many companies you already have; its search leaves those out and adds only new ones, using AI credits for each new match that passes, and **Skip for now** leaves it alone and takes you to step 5, and finishing step 5 ends the repeat. Staff can also reopen a customer's setup from the admin console (customer page → **Reopen setup**): until a workspace admin finishes or skips it, every page they open leads back to setup. A reopened setup first asks how to go through it: **Keep what you have** (every step filled in from what you saved; a field you leave empty keeps its saved answer), **Start fresh** (the steps open blank; what you save replaces your old answers) or **Skip setup** (closes it and opens the app). Nothing is deleted by any choice.

**Earlier versions.** Every time your profile or your search criteria are saved, what they said before is kept. Settings → Setup check → **Earlier versions** lists them (the newest first) with **Restore**; restoring keeps what you have now as another earlier version, so you can switch back. On step 3, answers unchanged since last time keep your brief and go straight to step 4.

### 3.4 The guided tour

The first time you open a workspace on a browser, once setup is done (and no campaign gate or read-only staff view is active), a short tour opens by itself on **Today** (never over another page, so opening a link to a company or Settings is never blocked): six steps, one for each place in the menu (**Today**, called **Your desk** in Job Search, **To approve**, **Needs you**, your **Accounts** or **Companies**, **Searches**, and your **ICP brief** or **Target profile**). Each step dims the page, rings the menu item and says what that place is for.

- **Next** (or **→**, **↓**, **Enter**) goes on; **Back** (or **←**, **↑**) goes back; **Skip tour** or **Escape** closes it; the last step says **Done**.
- On a phone it points at the bottom bar; **Searches** and the **ICP** / **Ideal role** place sit under **More**, which opens a sheet. On a computer it points at the sidebar, whether it is full or folded into icons.

It opens once per browser for each kind of workspace (`localStorage` only). To see it again, press **⌘K** (**Ctrl+K**) and choose **Take the tour**, or choose **Take the tour** in your account menu.

**For whoever changes the app:** the tour is data. Its steps are in `web4/src/tour/steps.ts`; the player is `web4/src/tour/Tour.tsx`. Keep it short: one step per screen that matters. Give the element `data-tour="name"` and use that name in the step's `targets` (a fallback like `nav-more` catches phone layouts). A step with none of its targets on screen is skipped, and no browser test walks the tour, so look at it after changing a menu.

---

## 4. A first email, start to finish

1. **Settings → Sender profile:** fill in your signature, and your legal name, postal address, registration details and an optional **privacy policy link** (shown in every email's footer) if you have them (optional while country rules are off). Press **Confirm and save**.
2. **Campaigns:** set the wanted job titles (best first) and describe your ideal customer.
3. **Add leads:** add a company, for example just a website.
4. **Runs:** press **Start run**. Watch the row until it says *Succeeded*.
5. **Review:** read the email, change anything you like, then **Approve**. When Approve is off, the line beside it says why: **Fix the failing checks first**, **Connect a mailbox first**, or both. A note that links a proof page you took down cannot be approved: Approve says to take the address out of the note first (the proof page box has **Take the address out**). In a Job Search workspace the note may still be approved with no mailbox: it waits until you connect one. The **Network** tabs count every message in their state, whatever filters are on. Settings → Profile shows one-tap answers (years, kind of company, deal-breakers) for blank fields, and its "From your roles" About suggestion never names an employer or a private word. Saved Keep private entries that look like job titles are left out quietly.
6. **Runs:** press **Start run** again. This run saves the approved email as a draft.
7. Open your mail program, find the draft in **Drafts**, check it and press Send.

---

## 5. The screens

The menu on the left groups the screens by what you do there, under three headings: **Work** (Your desk, @Email, @Connect, Your call, next steps), **Find** (Target Companies, searches, Open roles in Job Search or Buying signals in Customer Search, the ideal customer or role) and **Learn** (reports); **Settings** is pinned at the bottom. Fold it into a narrow rail of icons with the button at its top or the **[** key (not while you type); hover or focus an icon to see its name. The choice is kept in this browser for you; until you choose, the sidebar is full on wide screens and folded on narrower ones. **⌘K** also has *Collapse sidebar*. In Customer Search: **Your desk**, **@Email**, **@Connect** (LinkedIn messages), **Your call**, **Target Companies**, **Prospect**, **Ideal Customer Profile** (ICP; **ICP** on a phone), **Game plan**, **Scoreboard** and **Settings**. In Job Search: **Your desk**, **@Email**, **@Connect**, **Your call**, **Target Companies**, **Open roles**, **Discover**, **Ideal role**, **Game plan**, **Scoreboard** and **Settings**. The numbers next to **@Email**, **@Connect** (messages not yet sent), **Your call** and **Target Companies** (added since you last opened that page; kept in this browser, and shown as 99+ past ninety-nine) are how many items wait for you there; the second counts only what a person can unblock, so a company the engine screened out is never in it.

**Customer Search matches Job Search on the daily screens.** On **Your desk** a slim card asks you to connect (or reconnect) a mailbox so approved emails can be saved as drafts, and the next step walks you through writing your Ideal Customer Profile (ICP), adding targets or running a first search, approving, and connecting a mailbox. LinkedIn messages ready are grouped by account, the chat-app suggestion is one quiet line, and each top card shows the account name with its fit score. In setup, the preview shows account cards with the sample email below, Skip is offered when you set up again, and the search tiles read Finding accounts, Qualifying and Reading websites. On the Ideal Customer Profile page, tap-to-fill chips offer common titles, regions and employee-size bands; they only fill the field, and nothing is saved until you press Save. **Prospect** lets you choose regions for one search, **Account list** has a **Run search** button, and in **Approve** an edited email is re-checked live (length, placeholders, footer, banned phrases) and says what still fails before Approve turns on. **Set up again** (Settings → Setup check) is offered to Customer Search too: it reopens the five steps (company, Ideal Customer Profile, proof and call to action, preview, mailbox and safety) from step 1, filled from what is saved, and nothing changes until you save a step.

**Fact-checked fit (2026-12-11).** A strong lead (fit of 75 or more) has more of its own site read and its criteria checked again against those pages. The fit card then says *Fact-checked against 5 more pages · was 78*; criteria that the new pages settled link to them, and the score may go up or down (a lead can cross 75 either way). It happens once per research.

**Same places, same names.** Both kinds of workspace now use the same names for the places (the old Customer Search names To approve, Needs you, Accounts, Searches, ICP brief, What to do next and Reports became Approve, Your call, Account list, Prospect, Ideal Customer Profile, Game plan and Scoreboard). One score is called **Fit score** everywhere (on a customer card, **Customer fit (ICP)**). Customer Search never says "lead": it says account.

**New names (2026-12-12).** In both kinds of workspace, **Approve** is now **@Email**, **Network** is **@Connect** and the list of companies (**Target list**, **Account list**) is **Target Companies**. Customer Search says *company* where it said *account*. Older entries below keep the names of their time.

Across the top:

- **Search** opens the **⌘K** (**Ctrl+K** on Windows/Linux) command palette: jump to any page, search accounts or companies by name or website, not by a person's name (press Enter with nothing selected to search the full list), or run quick actions.
- **Add accounts** (or **Add companies** in Job Search): opens the add page from anywhere (icon-only on medium screens; hidden for read-only viewers, while gated, and in Job Search until sources, profile and search setup are done).
- The **engine chip** (its dot pulses gently while the engine is idle, with no search running or waiting; the mailbox dot stands still) shows whether automatic searching is running (with the next search time, left out while something holds searching back, such as unfinished setup), a search is currently running, the engine is waiting its turn, stuck, or stopped, and opens **Searches** (on a phone it shows only its icon when something needs attention).
- **AI credits** left (and when they renew), opening **Settings → Plan & credits**.
- The **workspace name** and mode badge sit at the top left (and in the top bar on a phone): switch to another workspace you belong to.
- The **bell** and **your account** (your initials): your account settings, **Take the tour**, **Connect a chat app** (or **Use Outbound from a chat app** for members), the **Theme** switch (**Light**, **Dark**, or **System**), **Admin console** for staff, and **Sign out**.
- A banner reminds you while setup steps remain open, when country rules are switched off, when credits are low or access is ending, or when the engine is stopped.

On a narrow screen the sidebar becomes a bottom bar with four places (**Your desk**, **@Email**, **@Connect**, **Your call**) and **More**, which opens a sheet with the rest in the same groups, each with its number, and Settings last. The sheet closes when you pick a place; a mailbox problem shows on **More** and as a line under Settings. The brief shows as **ICP** where space is short.

### 5.1 Dashboard

The first screen after signing in.

**The bell** in the top bar (on every page) lists what the engine did, newest first, and each line opens the page it is about: *drafts waiting for review* (and how many are hot), *a hot lead* (once for each lead), *leads that failed* (a hold, or a step that broke on every try), *cold drafts approved automatically*, *your run finished* (only for runs you started), *a run failed*, *automatic discovery is paused*, and credit and access warnings. A line you have not read is updated instead of repeated, so a busy day is a few lines, not a list. **Mark all read** clears the count; lines older than 90 days are removed.

- **Emails ready:** the big card at the top says how many emails are waiting, and shows the best three (hot leads first) with the subject and the start of the email; on a phone they are a row you swipe sideways, up to ten emails. **Approve** approves one on the spot (it is saved to your mailbox as a draft within 15 minutes); an email with a skipped check says **Check and approve** and opens it in Review. **Start reviewing** opens the whole queue.
- **LinkedIn ready: hot leads to message:** a compact strip of up to ten hot leads (fit above 75) whose LinkedIn message is written. Swipe or use the arrows to scroll sideways. Each card has the fit score, the start of the note and **Copy note & open**, which copies the note and opens the person's profile; **Full message** opens the LinkedIn ready page, where you can edit, mark sent or skip. Some of these leads have no email we could prove, so LinkedIn is the way in. The strip sits above *Failed leads*, as the sidebar does.
- **This week:** emails approved, how many went out unedited, and new leads.
- **Behind the scenes:** where every company went: *reached you*, *being worked on*, *failed leads*, *screened out*. Most companies are meant to drop out (they do not fit your brief, nobody suitable works there, or no address could be proven), so a long grey *screened out* bar means the engine is working, not failing. Each box opens those leads.
- **Failed leads:** (the tab numbers are each list's real total, even past 200 cards) only what you can unblock: holds (with the reasons), steps that broke on every try, websites to confirm and leads waiting for credits. It is empty on a good day.
- **AI credits** used over the last 30 days, per prospect against your budget; **Quality** (how many sent emails went out without an edit, against the 80% target); and **Engine activity**, the last run and what it did.

### 5.2 Emails ready (Review)

This is where you spend most of your time.

- **Company logos:** each lead is marked by its company's own logo (its website's icon, or its initials when it has none) on the lead's page, on every waiting email in the list and on the email being read, and on the email cards on Today.
- **Left:** the emails waiting, hot leads first (a flame beside the name; see *Hot and cold* below). A *Flagged* tag means the application's own checks found a problem. On a phone or a tablet the list becomes a row of cards above the email: swipe sideways and tap one to read it (the arrows and *1 of N* at the top work too).
- **Centre:** the email, exactly as it will be drafted, **including the footer**. The text box is editable. When you change something, a *Your changes* panel shows additions in green and deletions in red. Above it: who it goes to, whether the address is safe to send (*Not verified: you skipped the check* if you did), where it came from and which vendor checked it.
- **Hot and cold.** A lead's fit score decides how much it needs you: above 75 it is **hot** (a flame and the score) and its email always waits here for you; 75 or lower it is **cold**. A lead can be hot with a must-have not met or not known: that costs its share of the score and no more, and the reason names it, so you decide whether it matters. A lead with no score is neither. With **Approve cold leads' emails automatically** switched on (Settings → Limits and budget, off by default), the engine approves a cold lead's email on its next pass, as *Approved automatically (cold lead)* in that email's history, and the draft is saved in your mailbox like any approved one. It never approves the email of a hot lead, a lead with no score, an email the writing check flagged, or an email that relies on a check you skipped, and nothing is ever sent for you. Emails approved this way are left out of the *sent without edits* figure on Reports, because no person chose them.
- **A flagged email:** an amber panel lists what the checker found (for example *the opening is about another company, not about theirs*). **Approve** stays greyed out until you tick *I read what the checker flagged, and I approve this email anyway*; changing the text yourself also counts as reading it. The engine never approves a flagged email by itself, even with automatic approval of cold leads switched on.
- **Skipped checks:** if the email relies on a check you skipped (the country rule for this lead or for the workspace, an address used without proof, or a person you confirmed works there), an amber panel lists them. **Approve** stays greyed out until you tick *I know these checks were skipped, and I approve this email anyway*. What you confirmed is recorded.
- **Opens with:** above the email, the dated news item it starts from, linked to its source. Open it and check it is real and stated correctly before approving. If research found no dated news about the company, it says the email opens with a fact from their site instead.
- **When:** each waiting email shows *Written 2 h ago* in the list, and above the text the exact time it was written (and when it last changed). When the address was last checked is shown beside it. The right-hand **History of this email** lists each step of its life (written, edited, approved, drafted, sent), when, and by whom (you or the engine).
- **Right, "Why this lead":** the fit score and its reason, what the research found, the answers to your research questions, and any notes you added.
- **Right, "Checks":** each quality check (length, subject, reading level, one question, no links, no address, no banned phrases, footer present) with a tick or a warning and the reason, then the country, the company type and the country rule with the version used.

| Button | Does |
|---|---|
| **Approve** | Accepts the email as written |
| **Approve with my edit** | Accepts your edited text. Both versions are kept, and how much you changed is recorded |
| **Undo my edits** | Puts the original text back |
| **Ask for changes** (box under the email) | Type how to change it: the tone, the length, what to stress, or facts to add (one click on *More formal*, *Shorter* and the like starts you off). **Rewrite with these changes** rewrites the text as it is in the box, with your own edits, and puts the result there; the diff shows what changed. Ask again as often as you like, edit by hand, then approve: approving keeps it as your version, which teaches the writer like any edit. Your facts are used as given; the legal footer is kept exactly. If the rewrite breaks a check (say, too long) it says so, but you can still approve. Nothing is saved until you approve; what you asked for is kept in the email's history |
| **Write it again** | Throws this email away and has the next run write a new one to the same person, under the current rules and news. Use it when the email misses the point |
| **Reject…** | Ends work on this company. A reason is required and is kept |

Keyboard: **J** and **K** move through the queue, **Ctrl+Enter** in the text approves, **?** lists the shortcuts.

Good to know:

- **Do not remove the footer.** It is the legal text for the country. An edit that deletes it is refused.
- Approving does not draft the email. The draft is made by the **next run**.
- Your edits teach the writer: your most recent corrected emails in the same campaign are shown to it as examples (the number is set in Settings → Limits and budget).
- A *flagged* email is not an error. It means "look carefully here".

### Where a lead goes

Every lead is in one of five groups, and the app words them calmly:

| Group | What it holds | Where you see it |
|---|---|---|
| **Ready for you** | an email waiting for approval; a hot lead nobody could email, with its LinkedIn message | Emails ready, LinkedIn ready |
| **Working on it** | still being researched, or tried again by itself (*Trying again, try 2 of 5*), or a catch-all being resolved | Leads → Working on it |
| **Failed leads** | a hold only you can resolve, or a step that broke on every try (*Stopped after 5 tries*) | Failed leads |
| **Approved & sent** | approved, in your mailbox, in a sequence, replied | Leads → Approved & sent |
| **Screened out** | does not fit, rejected, suppressed, or nobody to write to (*No decision-maker found*, *No email we could prove*) | Leads → Screened out (grey) |

*Nobody to write to* is an answer, not a breakage: the engine asks again **3 times, a day apart**, in case people or addresses turn up, and then the lead is screened out. A step that really broke (a timeout, a refused key) is tried again soon, up to **5 times**. You can always press **Find people again** or **Find email again** on a screened-out lead. A hot lead (fit above 75) that ends this way moves to *Ready for you* so you can message the person on LinkedIn.

### 5.3 Failed leads

*(Called Needs a decision until 2026-11-20. You never have to press Retry: the engine retries a broken step by itself, waiting 15 minutes, 30, 1 hour, 2 and 4 between its five tries. When no vendor can answer (out of credit, or down), a lead waits two hours, then four, eight, sixteen and a day at most, and no try is counted. Retrying a lead costs AI credits, so the page is named for what it holds and the engine retries by itself, with longer waits each time.)*

A lead that stopped for want of an address, or whose last step broke, but has a LinkedIn message written for someone there, is **not** listed here: it counts as a success (*Message on LinkedIn*) and is on **LinkedIn ready**, whatever its fit.

**Filters and sort.** Under the tabs: search by company, website or person; **Hot only**; minimum fit; the step a lead stopped at; its source (found by discovery, added by you, imported, referral); country (when leads are in more than one); and **Sort** by best fit, waiting longest, newest or company, with a button to reverse it. *Showing N of M leads* says how many are left; **Clear** removes every filter.

**What each row tells you, so you can decide whether to retry.** The fit ring and a *Worth checking* flag on hot leads (fit above 75), which are the ones to look at first; the person who would be written to; *Try 3 of 5* and the step that stopped; where the lead came from; the AI credits spent on it so far; and a hint: *Fit 34 is below your minimum (60): probably not worth retrying*, or *A hot lead (fit above 75): worth a look before the others*. **Details** opens why it fits, the full error and the criterion-by-criterion qualification.

Only what waits on a choice of yours, apart from review, grouped by reason, each group saying in plain words why and what fixes it. A lead that is still being tried again, or that the engine screened out, is not here: see *Where a lead goes* below.



- **Held** leads, one group per hold reason (section 7.1). Each row offers the action that resolves it: **Use XX and release** when the research suggested a country, **Add a person with consent** for consent and company-type holds, or *Waiting for the resolver* for catch-all addresses. A lead held on a catch-all address the resolver could not prove has **Find email again** (searches that person's address afresh, with new answers from the vendors, in one run started now); **Find again for all (N)** on the group does the same for every lead in it after you confirm that each lookup uses AI credits.
- **Stopped** leads: a step that broke on every try (5 tries, with longer waits), one group per step (research, qualification, people, the email address, writing the email, the mailbox), with the reason. **Retry now** retries one lead at once; **Retry all (N)** on a group retries every lead in it, and **Retry every stopped lead** (shown when more than one step failed) retries them all. Each lead goes back to its own failed step, in one run started now, after you confirm; a step that pays vendors costs again, while what was already found is reused. A lead that moved on since the page loaded is skipped and counted.
- Leads held because you **messaged them on LinkedIn** have **Release all (N)**: each goes back to finding and writing its email, in one run.
- Country, consent and company-type holds have no button for all of them: each needs its own fix first (a country, a person with consent), and releasing them without it would only hold them again.
- **Websites to confirm:** companies added by name where the website found is not certain. Press **Yes, domain** if the guess is right, or type the right website and press **Use this website**.

The buttons at the top show one kind at a time.

### 5.4 Add leads

Three tabs.

**Add one company.** Fill in whatever you know; one of these is enough:

| You know | Fill in | What the application does |
|---|---|---|
| The website | Website or domain | Uses it directly |
| Only the name | Company name | Searches the web once for the official site. If it is not sure (below 80%), it **asks you** under *Websites to confirm*. A site whose name holds only part of the company's (the group's site for one of its companies) always asks |
| A work email | Known work email | Takes the company from the address; still verifies the address |
| A person and a company | Person + Company name | Finds the company; keeps the person as your first choice |
| A LinkedIn profile | LinkedIn profile URL | Never opens it. A public search of the profile finds the name and company |

Other fields: job title, country (for example `UK`, `DE`, or a name like `Germany`), priority (1 is handled first, 9 last), a campaign, and **notes for the copywriter**. Notes are read by the writer and by the fit judgement, so use them for things like "met at the expo". Tick **Check only, do not save** to see what would happen without adding anything.

**Upload a file.** A CSV or Excel file, up to 2 MB. Column names are matched loosely (for example `Company`, `Website`, `Email`, `Person`, `Title`, `LinkedIn`, `Country`, `Notes`, `Priority`). Press **1. Preview** first: it shows what each row would become and saves nothing. Then **2. Import**.

**Websites to confirm.** The same list as on Failed leads.

**Results for each row**

| Result | Meaning |
|---|---|
| Accepted | A new company was created |
| Merged | The company already exists. Your notes were added to it; nothing was duplicated |
| Needs confirmation | The website is a guess. It waits under *Websites to confirm* |
| Rejected | Not usable. The note says why: no company or website, a free-mail address, a social-media site, or on your do-not-contact list |
| Pending | Only in a preview: the row needs a web search that a preview does not make |

Things that always apply: a company or address on the do-not-contact list is never added; the same website is never added twice; values you type (name, country, priority) are marked as yours and the engine will not overwrite them.

### 5.4a LinkedIn ready

For each confirmed decision-maker who has a LinkedIn profile, the engine writes two texts **right after people are found and before any email address is looked for**, so you can reach them without waiting for an email to be found and checked: a **connection note** (200 characters at most, LinkedIn's own limit; it starts with their first name, names one fact about their company, and asks for nothing) and a **first message** of 40 to 90 words in two short paragraphs to send once they accept (it takes a different angle from the email and ends with one question about their situation: no pitch and no meeting ask). Only people confirmed to work at the company get one, and only decision-makers (the campaign's job titles, a founder, a C-level, a vice president, a director, or someone you added). A person you want to write to who is not on the list: **Write LinkedIn message** on the lead page.

**Nothing is ever sent from this application**: you copy the text into LinkedIn yourself.

- **Laid out like Emails ready, with the people grouped by company (2026-11-19).** On the left, **Companies** (on a phone, one search row with **Filters** and **Sort** sheets, state tabs and a list of company cards; see *On a phone* under Lists): one card per company with its logo, a flame if it is hot, its fit score, and the people written to there (*Name · Title*, three at most, then *and 2 more*), with *N people*, *no email* and the country under them. On the right, the company you picked: why it fits, an **Open lead** link, and then a message card for **every person** there, one under another, each with its own **Copy & open LinkedIn**, **Mark sent**, **Edit**, **Rewrite** and **Skip**. **J** and **K** (or the arrows) move to the next or previous company; **?** lists the keys. When every message at a company is sent or skipped, the company leaves *To send* and the next one opens. The counts above the page are messages; the line under the filters also says how many companies. **One company open at a time (2026-12-11):** on a computer each company in the list folds; opening one closes the others and shows its first message. A company's name or logo opens its page. On **Approve**, in both kinds of workspace, **Peer-to-peer**, **Warmer** and **Shorter** each rewrite the draft once; clicking a tone already applied does nothing. The starting **Ideal role** or **ICP** no longer reads *default*: setup names it from the roles you seek, or *<company> outreach*, and so does **Draft it again**; an older one offers that name in the editor with **Use this name**. The **Name** box is now at the top of the page, always open; the summary has its own **Summary** section.
- The **LinkedIn ready** page (named LinkedIn in the address; it was called *Hot leads* until 2026-11-19) lists every message in three tabs: *To send*, *Sent* and *Skipped*. Above the list: search (company, website or person), **Hot only**, **No email** (leads nobody could find a provable address for) and **Has email**, minimum fit, country, and **Sort** (best fit, newest, company A to Z, with a reverse button). The choices are kept in the address, so a filtered view can be bookmarked. The header counts the messages to send, how many are hot and how many have no email we could prove. Each message is a **folding row**: collapsed, it shows the company, person, fit ring, *Hot* and *No email we could prove* flags, the start of the note and **Copy note & open**; opened, it shows the full note and message, why the lead fits and the buttons below. The first row starts open; **Expand all** and **Collapse all** are above the list. 50 rows load at a time (**Show more**). **On a phone** (2026-12-09) the page is one row of controls (search, **Filters** with a count of what is on, **Sort**), one row of tabs (*Drafted*, *Sent*; *Skipped* only when something is in it), and a chip for each filter that is on, which a tap removes; **Filters** opens a sheet from the bottom (country, minimum score, with or without an address, best matches) and **Sort** another (best score, newest, name; each with its two orders). Open roles (Job Search) works the same way, without Sort: tabs *All*, *Close match* and *Related*, and one **Filters** sheet (where, posted within, a person to write to). Failed leads works the same way, and the leads are cards in a row: swipe sideways from one to the next (each snaps into place, and the next one peeks in from the right); from a tablet up they are a list. By default waiting messages list the best fit first (hot leads on top). For each, **Copy & open LinkedIn** beside the note copies it and opens the person's profile in a new tab, ready to paste; the same button beside the message does the same once they accept. Then **Mark sent on LinkedIn**. Without a profile link the buttons only **Copy**; **Open their LinkedIn** still opens the profile on its own. The lead's name links to the lead page.
- **Everything folds, and opens itself only when that helps (2026-11-19).** On the chosen company, **What they do**, **Worth mentioning** and **In the news** are sections with a one-line summary when folded and a count chip; each opens by itself only when it is short, so long research never pushes the messages off the screen. Each **person** is a section too: the first person to write to is open, and so is anyone whose draft needs a look (*Check wording*); the others are folded to their name, title and the first words of their note, with *Sent*, *Skipped* or *Check wording* shown first when it applies (on a phone the state is in that line). What you open or close is remembered for next time, and **Expand all / Collapse all** is above the sections. The note about an email already waiting or sent is not folded: it can change what you send.
- **Before you send (2026-11-19):** the company's name (and, on Emails ready, the name in the email's heading) is a link to its lead page. On LinkedIn ready the chosen company shows what research found that helps you write: what they do, **Worth mentioning**, **Why now**, **In the news** (links), and **Hiring**; and a yellow note when an email to someone there is already waiting for you (with a link into Emails ready) or was already sent, so you do not contact them twice without knowing. Each person shows **First choice** (the engine's pick at that company), their seniority, who found them (*Found by search*, or *Added by you*), **Unconfirmed: check they work here** with the reason, their email address and its check status if there is one, and the state of any email to them.
- The lead page has the same messages in its **LinkedIn** card, under *People and addresses*.
- **Everything about one person is linked (2026-12-11).** Under the person's name, on Approve, on Network and on the company's page, a line of links shows what else exists for them: **Email: waiting for you** (or *sent 2 days ago*, *in your drafts*…) opens their email, **LinkedIn: ready to send** (or *sent*, *skipped*) opens their LinkedIn message, and **{name} at {company}** opens the company's page at that person, marked. A job seeker also sees *3 open roles* at the company, a seller *2 buying signals*, each opening that list for the company. On Open roles and Buying signals, **People at {company}** shows everyone there with the same links. On Your call, **Use LinkedIn path** opens Network on that company.
- **Where a company came from, and what you planned (2026-12-11).** Under those links, on Approve, Network and the company's page, a second line shows **Found by a search · 3 Dec** (opens that search; a company you added yourself has none), **ICP: {campaign}** (Job Search: **Ideal role: {campaign}**; opens it, marked *(paused)* if it is) and **Game plan: Wait until 20 Dec** (opens your plan on the company's page). On a search's page, **People at {company}** shows each person found there with their email and LinkedIn links. On the ICP (or Ideal role) page, **See its accounts** (Job Search: **See its companies**) opens the list filtered to that campaign; remove the filter with its chip.
- **Edit** changes the words; what you save is yours and the checks no longer apply. **Rewrite** writes a fresh pair. **Skip** sets one aside (**Use it again** undoes it).
- A message the checks still object to (too long, a link, a leftover placeholder, wording that reads like a template) shows what is wrong in a yellow note, so you edit it before you use it.
- **Mark sent on LinkedIn** is final and holds the lead's email: the lead goes on hold as *Messaged on LinkedIn*, so the person is not contacted twice at once, and an email waiting for review is withdrawn. Release the hold (on the lead page, or under Failed leads) when you want the email found and written as well; it then says in one clause that you already wrote on LinkedIn. A lead whose email is already in the mailbox or sent is not held: the message is only recorded.
- Forgetting a person (Policies and privacy) deletes their messages.

### 5.5 Leads (Accounts / Companies)

Every account (Customer Search) or company (Job Search), 25 to a page, each with its website's icon. Search by name or domain; filter by status tab (*All*, *Working*, *Waiting for you*, *Needs a decision*, *Screened out*, *Done*, *Archived*), hold reason, fit, country, source, outcome, or saved view (outcome in both kinds of workspace). Sort by newest, best fit first, last changed, name, status, country, source or priority, and reverse the order with the arrow button. The filters are part of the page address, so a filtered view can be bookmarked or shared. Each row shows the company logo, name (with a flame when hot / best match), matched role in Job Search, website and country, the current contact name and email status, status badge (or error / *Use LinkedIn path*), fit score, your plan note, outcome, AI credits used, and **Archive** / **Restore**. Ticking rows lets you **Archive**/**Restore**, **Try again**, or **Find more people** (up to 20 selected records at once).

**An account or company's page** (click its name) shows:

- **Top header and pipeline stepper:** status, match, country-rule and archived badges, action buttons (**Archive**/**Restore**, **Research again**, **Edit**, **Review draft**/**Review intro note** or **Write LinkedIn message**), any attention strip with a one-click fix, and the seven-step **pipeline stepper** (`01` to `07`). Clicking any step in the pipeline stepper scrolls down to and opens that stage in **Journey**.
- **Left column, top to bottom:** (**Outcome**, and in Job Search **Open roles**), **Research**, **Fit / Qualification score** (with criterion-by-criterion breakdown and rule-outs), **LinkedIn**, **Journey**, the collapsed **Details** fold (*Vendor and model calls*, *Your values kept*, *Next automatic retry*, *Outreach drafts*/*Intro notes*, and *Activity*), and the **Danger zone**; **Right column:** (in Job Search, your **Proof page**), **People**, **Country rule**, **Notes** / **Also known**, **Your plan** (what you type is kept in this browser until saved; choose a next step to save it), and the **Shared directory**. Services are named by the job they do (*Email finder*, *Web search and page reading*), not by vendor.

- the status, hold reason, company type, country, fit score (a flame when it is above 75) and priority, and which values you set yourself;
- buttons that appear when they apply: **Journey**, **Research again** (any researched lead whose email has not left: the next run reads the site and searches the news afresh, then checks fit, people and address and writes the email again; an email waiting for review or approved is cancelled; what you set yourself is kept and addresses already found are reused at no cost), **Retry** (failed), **Override and qualify** (disqualified, except where a country rule blocks contact: record a person's consent instead);
- for a **held** lead, a panel that says why and what fixes it, with **Release hold**. If the research only *suggested* a country, **Use XX and release** sets it and releases in one step. A hold that needs your decision asks where to resume. For consent and company-type holds it points you to **Add a person with consent**;
- **People and addresses:** each person in rank order, each address with its status, where it came from (a person, the site or a search) and whether it was checked. *The email is to this person* marks who the waiting email is written to. A person you added, gave an address to, or recorded consent for always comes first, whatever the campaign's job titles prefer, and only that person's own consent lets them be written to. Each person has:
  - **Edit:** correct the name or title, or give a work email. A new address replaces the old one as the one written to; the old one stays as history. On a lead whose email step failed, saving also retries that step;
  - **Confirm they work here:** shown on a person marked *Unconfirmed: check they work here*. A public search found them, but their profile does not clearly say they work at this company, so they are never looked up or written to until you confirm them. The small line under their name says why (for example, only their own name matches the company's). Open their LinkedIn link to check;
  - **Doesn't work here:** for a person you found does not work at this company (a namesake, or they moved on). They are kept on the lead, set aside under *N found who work elsewhere*, and never looked up or written to; a new search does not add them again. **They do work here** brings them back. It is refused once anything has been written to them (suppress them instead);
  - **Record consent:** choose the basis and write where it came from. Recording the same basis twice keeps one record;
  - **Write to this person instead:** when the email is going to the wrong person. The waiting (or approved, not yet drafted) email is cancelled, this person is put first and the lead goes back to the email step;
  - **Remove:** for someone who does not work here, such as a wrong match from a search. It is refused once anything has been written to them;
  - **Skip the check** (next to an address the check could not prove: *unknown*, *invalid*, a catch-all, or not checked yet): if you know the address works, write why and confirm. It becomes the address written to, no more checks are paid for it, and a lead stopped at the email step goes on. An *invalid* address will probably bounce, so use it only when you are sure. **Check it again** undoes it until the email is approved. The same button is in the journey's *Email address* stage when the lead is stuck there;
  - **Suppress:** never contact them again; their unsent emails are cancelled;
  - **Check who works here** (under the list): look again at who a search found. One search per person reads their current profile headline, free rules place the clear cases, and one model call reads the rest; people whose profile says they work elsewhere are set aside. Anyone you confirmed, added or wrote to is never touched. Research does the same check by itself when it finds people, so a person shown as *Works elsewhere* was set aside because their profile names another company, or only their own name matches the company's;
- **Shared directory:** not shown. Which service or list an address came from is not part of the customer's pages (ADR 0057); only Outbound's staff see it, in the admin console. A person's removal from the shared lead directory is still honoured everywhere (section 14c).
- **Find LinkedIn:** on a person with no profile link, one search for their LinkedIn profile. The link is kept only when the profile names the same person (a one-letter spelling difference in the first name is allowed) and names this company; otherwise nothing is saved and it says so. Research also looks for each person it finds (up to ten per lead).
- **A wrong or missing LinkedIn profile:** **Remove** beside a person's LinkedIn link takes it off. To add or correct one, open **Edit** on the person and paste their profile link; it is kept as yours, so research does not replace it.
- **Find more people** (called *Find people again* when nobody at the lead can be written to, or the lead failed at the people or email step): under the list on the lead page, and on the Leads page for the leads shown (the first 20). It opens a small form. **Who to look for:** tick roles (Founder, Co-founder, CEO, CTO, Head of Engineering, Recruiter, Head of Talent, Head of Sales) or add your own, up to four; leave it empty to use the campaign's job titles (Founder, CEO and CTO for a lead with no campaign). **What to do with them:** *Just add them*, *Find their email*, *Write a LinkedIn message*, or *Both*. A search is up to two searches and one model call per lead (a few AI credits), and a LinkedIn message is one more call per person. People are added to the lead (people already there are not touched); only those who work at the company are written to, and the rest wait under *To confirm* until you confirm them. When you search for the default job titles and someone new can be written to, a failed lead goes on at the next run; a search for other roles never restarts the lead. A recruiter is not a decision-maker, so their email is looked for only because you asked for it here.
- **Find email again:** on a person, searches for their address afresh, with new answers rather than stored ones, and starts a run. It is offered while no email has been written to the lead (it failed at the email step, is waiting at it, or is held on a catch-all address). Once an email exists, use *Write to this person instead*.
- **Add a person:** someone you know at the company (a first **and** last name, or their work email; optional title). Tick *has given consent*, choose the basis and write the evidence, and the consent is recorded with them; on a lead held for consent the hold is released as well. If the person is already on the lead (the same name, ignoring case and accents, or a first name you added earlier), their card is updated instead of a second one being made;
- **Emails:** each email written, its state, how much you edited it and when it was sent. One waiting for review has **Open in Review**, which opens Review on that email;
- **Research** (the first card, always open): a header with the fit score, a *Hot* flag, the sector and the fit reason, and chips for how many must-haves are met, how many signs they may buy were seen, how many things are worth mentioning and how many news items there are. Then four blocks that fold (the first is always open, a later one opens by itself only when it is short, about five items or fewer; closed, each shows a line saying what is inside, and **Expand all** and **Collapse all** are above them): **How well they fit** (each criterion of the campaign's brief as a card, grouped as must-haves, signs they may buy now and rule-outs, with the verdict, the evidence and a link to the page that shows it (a link appears only when it points to a specific page, never a bare front page; evidence read on their front page says "their website" instead); *Why now* and *Risks* beside them), **What we learned** (what they do, worth mentioning in an email, products and services, hiring, the technology they use, and what their own site said), **In the news** (recent news about the company and market news that may matter to it, each a dated link to its source) and **Your research questions**. The country rule is the last line;
- **Calls:** staff only. A customer's lead page lists no per-call rows (which service, what it asked, what it cost); it shows each stage's summary, facts and AI credits. Platform staff who open a workspace still see the calls.
- **Your values kept:** only appears if the engine found a different value for something you set. Yours was kept; theirs is shown;
- **Activity:** what happened to the lead in plain sentences, newest first, grouped by day (*Draft written*, *Held: Catch-all unverified*, *Email approved*, *Draft saved to the mailbox*). It says *by you* only when you did it. **Show details** adds the small events, and the same event repeating (a step waiting again) shows once with a count;
- **Its campaign is paused:** a note appears when the lead's campaign is not the active one. The lead waits where it is until that campaign is switched on;
- **Edit this lead** (right): name, country, priority and campaign. What you save is marked as yours and kept. If something changed the lead meanwhile, you are asked to reload;
- **Danger zone** (right, red): **Suppress this domain** for everyone at the company, and **Delete permanently…**, which removes the lead for good with its people, addresses, emails, notes and history, and any draft waiting in your mailbox. You must type the lead's domain before the button works, and the server checks it again. You can tick *Also never contact this domain again*. A lead that has already been emailed **cannot** be deleted: suppress it instead. Money already spent stays in the cost totals.

**Journey** (`#journey` on the account or company's page; old `/leads/{id}/journey` links redirect here, and clicking any step in the pipeline stepper at the top jumps straight to that stage) tells the whole story of one company:

- a headline and **What happens next** (and whether the next move is yours), plus four summary tiles: **Stages done**, **Credits used on this account/company**, **Per-account/Per-company charges**, and **Credits on calls**;
- collapsible stages (`01` to `08`, opening automatically on the stage that is blocked or next, or the last finished one): each stage shows its summary, any *Holds, failures and overrides*, *What happened* facts, and its vendor/service and model calls with their credits;
- inside the **Email address** stage, **How the email was found, in order** (or **How the address was found, in order** in Job Search) lists every address lookup, verification, and catch-all check in the exact order tried, tagging the lookup that found the active address with **Found the address**, alongside the total tries and credits;
- **How this account/company was added**: how it arrived (typed in, imported from a file, webhook, or search), when, by whom, and the origin facts.

To see the full call table, your kept values, drafts/notes, and the day-by-day activity log, open the **Details** fold directly beneath **Journey** (its *How the email/address was found* link also jumps straight to the email waterfall inside **Journey**).

### 5.6 Runs

- **Start and stop the engine.** Admins see **Stop the engine** beside *Start a run now*. Stopped, nothing moves by itself: no research, writing, retries or discovery, and cold drafts are not approved automatically. A run you start still runs, so you decide when work happens; approved emails reach your mailbox on the next run you start. Opt-outs and bounces are still handled and sent mail is still recorded. Everyone in the workspace sees *The engine is stopped* on Today and on this page. **Start the engine** turns it back on. If Outbound's staff stopped it, the notice says so and only they can start it again.

- **What to run.** *Only my targets* (the usual), *Discover new companies* (the active campaign; choose how many), or both. A run works on up to 50 leads at each step; the rest wait for the next run. Discovered companies must pass the fit minimum; ones you added by hand skip it.
- **How discovery finds companies.** It works from the campaign's brief (**Who we look for** on the Campaigns page; the first run drafts it if nobody has):
  1. **Company lists.** When the brief is after start-ups (or any kind of company), it reads public lists of active companies and matches the brief's words, regions and founding years, leaving out companies found on earlier runs, so each run brings new ones. This costs nothing.
     - **For a job seeker** it first searches the web for the roles you want, in your places, on companies' job boards and careers pages, and keeps a company only when its own board or careers page lists a role that suits you. It also reads public lists of companies that are hiring now, in the places the search names (or remote), and keeps only the company sizes you picked. These only name companies that are hiring.
  2. **Company registers.** When the brief's regions include the UK and it has industry (SIC) codes, it looks up active companies, plcs and LLPs with those codes, founded since the brief's year. This costs nothing. A register has no websites, so each fit needs one search to find its website before it becomes a lead.
  3. **Company search** (when your platform has it switched on). It searches company websites for the brief's summary, and finds companies like your example customers and like this campaign's leads that passed the fit check.
  4. **Pages that list companies.** A model plans up to four web searches for pages that name many companies like the ones you want: rankings, funding round-ups, accelerator cohorts, association members, award lists (for example *energy forecasting start-ups in Europe*). It reads the best pages and notes every company each one describes and what it says about it. Every search takes a new angle, and no page is read twice. Each of the brief's regions gets at least one search aimed at it (a brief for the US and India also looks for lists of Indian companies). Without a model, the searches come from the brief's own words and no page is read.
  5. **Screening.** A company named in two places counts once, as found twice. Companies already screened for this campaign, and companies that are already your leads, are set aside. The model says what each one is to you (a buyer, a vendor to your buyers, a competitor, an investor, an adviser or publisher, or unclear) and scores it against the brief. Only a buyer is added, and only with a score of 50 or more (60 when the text does not make clear what it is); one that hits a *Rule out* line is not added. A company that sells software or services to your buyers is a vendor, not a buyer. If the model cannot answer for a company (its reply fails twice), the company is kept as *Not judged yet, checked again next run* instead of being turned down, and the next run judges those first, before it searches for more. Without a model at all, a company fits when its description uses the brief's words.
  6. **Adding.** The best fits are added as leads, up to the number you asked for (while AI credits are left). A company's website comes from its source, from a link on the page that named it, or from searching its name and then its homepage; when no site's address is the company's name, a model picks its own site from the likeliest results, or none. If no website can be confirmed it is kept as *Fits, no website yet*, looked for once more by the next run, and dropped if it is still missing. Fits beyond the number you asked for wait, and the next run adds them first without searching again.
- **The best places first.** Places whose leads passed the fit check most often are asked first and for more; one whose leads rarely pass is asked for half as many (never none). This is handled for you; the per-place figures are for Outbound's staff, not shown here.
- A discovered company is renamed from its own website during research. The run's summary says `Discovery added N new leads in M searches`.
- **How many leads a run handles.** A run works on up to 50 leads at each step; the rest wait for the next run. There is nothing to set.

**Above the list**, one line says whether the worker searches for new companies by itself: *on, about every 6 hours, next search around 14:00*, or why it is paused (switched off, no active campaign, no AI credits left, a run in progress, *waits a few hours after a search you started, so its leads are worked first*, *Review holds 52 drafts, it resumes below 50*, or the leads already found are still being worked on).

The Runs page lists every run you started, every file import, and the discovery runs the application started for you (see *Finding companies by itself* below), newest first (the last 200). The application's own timer work is not listed: its housekeeping runs, every few minutes, and the passes that move leads along on their own. It opens with the week at a glance (runs, steps completed, new leads found, held or failed, spend). A run moves every company as far as it can go and the list shows, in words, how many moved on, were held, failed or are waiting for credits, how many new companies discovery found, a progress bar while it is going, the time it took and the money spent. **Cancel** stops a run between companies. Click a run's time, or **Open**, for its own page, which has the numbers at the top (time, steps completed, held, failed, spend and cost per step), a step-by-step table, **Where it looked** (each directory and search, with its angle, the pages read and how many companies each named), **Companies it found** (every company, best fit first, where it was found, what the source said, its fit score and the decision: *Added as a lead*, *Does not fit*, *Fits, no website yet*, *Fits, waiting for the next run*, *Not judged yet, checked again next run* or *A lead already*, with the reason; **Make a lead** adds one the screening left out, asking for its website when none is known, as a lead you chose, so it skips the fit check), a table of what each vendor cost (calls, found, reused, errors, average time), and the leads it touched: what it was asked to do, its counts per step and spend, and **every lead it moved on, held, failed or will retry**, with each step it took and the reason or error, failures first. Each lead's name opens the lead, and **Journey** its journey. A lead the run looked at and left alone is not listed. The page fills in while the run is going. A discovery run says what it is doing (*Looking for companies*, *Checking fit*, then *Researching the leads*) on the Runs page and on its own page, and each source's companies appear under **Companies it found**, with their decision, as soon as they are checked. **A job seeker chooses where a run looks.** In *Start a run*, after *Find new companies* or *Mine and new ones*, **Where to look** starts at *Everywhere in your job search*. Pick one or more of your job search's places, *Remote*, or type another place (*Another place*, then **Add**), up to eight, and that run searches only there; your job search keeps all its places, and the next run offers everywhere again. The Runs list shows where a run looked (*In Germany*). Searches that run by themselves always look everywhere. Once it has the number of leads it was asked for, it stops looking: it takes the first good fits rather than waiting to compare every source. **Cancel** during discovery stops it between sources or batches; companies already checked stay listed and no research is started. The list updates by itself while a run is queued or running.

Run states: *Queued* (waiting for the worker), *Running*, *Succeeded*, *Failed* (the run itself broke; individual companies failing does not make a run fail), *Cancelled*.

### 5.7 Reports

**Writing quality** (last 30 days): *First try*, the drafts the writer got right without a rewrite (counted only for drafts written since this was tracked), and *Needed your tick*, the drafts that reached Review flagged for you to check; when some were flagged, a link opens Emails ready. Job seekers see notes and Notes ready.

Quality since the start (sent without an edit against the 80% target, flagged share, catch-all share), spend for the period you choose (7, 30 or 90 days, or a year: total, per prospect against your budget, and how many calls were answered from the cache), where leads are held. The AI credits a report shows for a period are counted the way Settings → Plan counts *Used*: each lead's flat price (10 for a lead reached, 4 for one researched but not reached), on the day it was charged, plus per-call credits from before per-lead pricing. **From a company found to a draft** follows the period you chose: the companies discovery named (and how many of them the model read), what screening decided, where the leads added in that time are now (waiting, disqualified at the fit check, failed at a step, held and why, or ready for review) and so on. The same table is `outbound report funnel --days 30`. Figures per service or per place discovery looks are not shown to customers (ADR 0057); Outbound's staff read them in the admin console.

### 5.7a What the lead page shows from research

The **Research** card at the top of a lead's page lists everything research found, in blocks: how well they fit (a card for each criterion of the brief, with its evidence and source), what we learned (what the company does, findings worth mentioning in an email, products and services, hiring, the technology they use and their own site's news), the news (recent news about them and market news, each a link to its source with its date) and the answers to your research questions. Nothing is cut short: research no longer limits how many products, findings, news items or people it keeps.

When the lead's campaign has a brief (*Who we look for*), **How well they fit** lists every must-have, sign they may buy now and rule that rules a company out, each with *Yes*, *No* or *Not known*, the words research found for it and a link to its source, then **Why now** and **Risks**. The score is worked out from those answers, not guessed: must-haves give up to 80 (a must-have that counts 3 weighs three times as much, and one that is not known counts half; a brief with no must-haves of its own is judged against its summary, its kind of company and its size, so a company that does not match them scores low instead of 60), each sign adds 10 up to 20, and a rule that rules them out makes it 0. A company discovery found whose own site already shows it meets a rule-out is stopped there, at a fraction of the cost of full research (no news, people or company checks), with the rule and the words that showed it as the reason. A lead you added, imported or were referred to is always researched in full. The lead's header shows when it was added and last changed, and each email shows when it was written.

### 5.8 Campaigns

If you change your profile after a campaign's brief was drafted, the campaign page shows *Your profile changed after this was drafted. Draft it again?* with **Draft it again** (it asks first, because the new draft replaces the fields on the page; your company size choices are kept) and **Keep it as it is** (remembered until the profile changes again). Nothing is redrafted by itself, and editing the brief yourself does not remove the notice.

A workspace can keep several campaigns, but **one is active**. The first you make is active; a later one starts paused. **Switch on** (after you confirm) makes a campaign the active one and pauses the previous one, whose leads then wait where they are and lose nothing until it is switched on again; **Pause** stops the active one. Discovery, the Runs page and new targets follow the active campaign, and a paused campaign's cards are closed. Each campaign has its wanted job titles (one per line, best first), the ideal customer, the minimum fit score (0–100), up to 3 research questions and the follow-up days (stored for a later phase). **New campaign** adds one.

Under each campaign, **Who we look for** is its brief: the ideal customer broken into parts the engine can use.

- **What it holds:** a short summary; the kind of company (any, start-ups, small and mid-sized, enterprises, public sector); what must be true (add `(3)` after an essential line, `(2)` after one that matters); what they do; kinds of company; where; what rules a company out (a competitor, for example); signs they may buy now; where such companies are listed (accelerator cohorts, funding round-ups, association members); funding stages; UK SIC codes; and example customers.
- **Draft from the campaign** (later **Regenerate brief**) asks the model to write it from the ideal customer, job titles and research questions above and from section 3 of your sender profile, *What the writer may use*. Regenerating replaces the brief, so save your own changes somewhere first if you want to keep them. Without a model, a plainer brief is made from the ideal customer, where you sell and your target industries.
- **Save brief** keeps your edits. Lists are cleaned the same way as a drafted brief: blank and repeated lines go, and each list keeps at most 12 lines.
- Discovery searches from the brief and research checks every lead against it. The first discovery run for a campaign drafts the brief if nobody has. If a brief has neither *what they do* keywords nor *must haves* (as when the first drafting failed), the next discovery run drafts it once more and fills only the empty parts; what you wrote is kept.
- **A thin brief says so.** A yellow note above the brief lists what is missing: no summary, no must-haves (leads are then judged only against the summary, kind of company and size), no rule-outs (vendors, competitors and companies that are too big are not turned away) and no keywords. A campaign's job titles are checked too: an entry that is not a job (*BESS integrators*) is flagged, and is left out of the people search.
- **Finding companies by itself.** The active campaign, when it says who it is after (the *ideal customer* text or a brief), is searched for new companies about **four times a day** (every 6 hours; Settings → Limits and budget sets 1 to 6 a day) without you pressing anything: the application queues a discovery run for 10 companies and it shows on the Runs page like one you started. It waits when a run is already queued or going, when the last search was less than a gap ago, **for 6 hours after a discovery run you started began or ended** (any campaign; the Discovery card on Today says *Waiting a few hours after your own search*), when the campaign already has 10 leads still waiting for their emails, when the workspace has no AI credits left, **when nobody has used the workspace for 6 days** (the Runs page says automatic searching is paused for that reason; it resumes on its own when someone opens the workspace or uses it from a chat app; searches you start yourself always run), and **when Review already holds 50 emails** (set under *Stop while Review holds*; it resumes as you work them off). A campaign with no ideal customer is never searched. It costs the same as a run you start yourself. *Search for new companies by itself* in Settings switches it off.

### 5.9 Mailboxes

Mailboxes are connected in **Settings → Mailboxes** (the old Mailboxes address opens it). Approved emails are saved as drafts in a mailbox you connect; you read them there and press Send yourself.

- **Connect** with *Microsoft 365 / Outlook* or *Google Workspace / Gmail* (you sign in on the provider's page and allow access to drafts and the Sent folder), or with *Any other (IMAP)*: the server, your address and an **app password**. The IMAP login is tested, and the Drafts and Sent folders found, before anything is saved. A server on a private network address is refused. The Microsoft and Google buttons appear only when the server has those sign-in apps set up.
- Each mailbox shows whether it works, who **signs** from it (name, title, greeting and voice examples; empty fields use the company profile), and its **DNS check**: mail servers (MX), SPF (including how many DNS lookups it needs, at most 10), DKIM (at the provider's own selector first) and DMARC (policy and whether reports are requested), each with what to fix in plain words.
- The **default** mailbox is used by campaigns that do not name one. Members look after the mailboxes they connected; admins look after all of them and choose the default.
- **Test** uses the mailbox once and records the result. **Pause** stops drafting in it (approved emails wait). If access is withdrawn or runs out the mailbox says *Connect again* and emails wait until you connect the same account again. **Disconnect** deletes the stored password or sign-in; drafts already saved stay in the mailbox.

### 5.10 Policies and privacy

| Tab | What it holds |
|---|---|
| **Country rules** | **Off by default:** Outbound's staff decide whether country rules are used. When they are not, the page says **Country rules are not used**, there is no switch, and only the footers below are used; ask Outbound if you want the rules on. When they are: at the top, the switch for the whole workspace: **Switch country rules off…** (it asks first) means no lead is held, blocked or asked for consent because of its country; a red banner then shows on every page, and **Switch country rules back on** undoes it. The do-not-contact list still applies either way. **Release leads the rules no longer hold** lets held leads go on once nothing holds them. Below, the rule (allow, allow with footer, consent required, block) and footer for each country, *Incorporated companies only*, *Only addresses from* (where an address must have come from; none ticked means any), and who reviewed it. A change saves a new version, and every decision records the version it used. **Add country** takes its two letters and a rule; **Remove** deletes a rule, after which that country's leads are held for you. Every change is recorded |
| **Do not contact** | Add an address or a whole domain. It is stored only as a fingerprint, never as text, and asks you to confirm because it cannot be removed (members may add; only admins erase people) |
| **Forget a person** | Erases a person on request (section 10): the address goes on the do-not-contact list, unsent emails are cancelled, drafts are deleted, and their name, title and address are removed |

### 5.11 Settings

Every Save shows what happened next to it: *Saving…*, then a green tick, or the error. In the boxes marked *one per line* press Enter for a new line; blank lines are dropped when you save.

| Tab | What it holds |
|---|---|
| **Setup check** | What is missing before the engine can work well: the confirmed sender profile, the legal name and address (a warning, not a block, while country rules are off), the signature, a campaign with titles and an ideal customer, a mailbox with its DNS checked, and country rules with a named reviewer. Each item links to where it is fixed |
| **Sender profile** | Who you are, in four parts: the legal identity printed in footers, your signature, what the writer may use (*About you*, value propositions, proof points), **so only put true statements there**, and *How you write*: the greeting (Hi, Hello or Dear), what you want from these emails (the closing ask follows it), and up to four emails you have sent before. Those are read for what you offer and how direct you are, never copied: their wording, greeting and bullet lists are not reused. A preview shows the footer for each country as your profile fills it, with any missing field marked. Until you press **Confirm and save**, no emails are written |
| **Sender profile from a file** | At the top of the Sender profile tab: **Download empty file** gives a JSON file with every key (it keeps the format fixed), **Download my current profile** gives the same file filled with what is saved, and **Upload a file** fills the whole profile from a file you edited. Keep the keys exactly; a file with other keys, a wrong greeting (only Hi, Hello or Dear) or too-long text is refused with the reason. Lists are lists of text. An upload replaces what is saved and counts as confirming the profile, so read it afterwards |
| **Mailboxes** | Connect Microsoft 365, Google or an IMAP mailbox, check it, pause it, choose the default and who signs from it (see 5.9) |
| **Plan and usage** | Your plan's AI credits a month, extra credits you were given, what is used and left with a meter, when they renew and until when you have access, **Ask for more AI credits** and **Ask for more time** (the team who runs the service sees the request; while one waits, its line shows here and the button is off). Banners appear everywhere when 80% or all of the credits are used, access is about to end or has ended, or the engine is stopped |
| **Messages** | Under *Your account*: your requests, feedback and questions to the Outbound team, with **All**, **Waiting**, **Answered** and **Done**, each opening its thread. The team's replies are signed *Outbound team*. **Write back** answers in the thread (it waits for the team again; writing in a done one opens it again), and **Ask the team** sends a new question. The menu shows how many answers wait for you. A link in the bell or an email opens the thread itself |
| **Integrations** | **Chat apps (MCP)** at the top: see 5.12. Below it, the intake webhook: the address other systems POST targets to, and a signing secret you make here (shown once; a new one replaces the old at once). Below it are the **request body** (copyable templates for one target or several, with every field explained) and a complete **example**: a body, a signed curl command and the answer. Admins only |
| **Team** | Who works in this workspace, their role and when they last signed in, and invitations not used yet. Admins invite people (email and role), change roles, remove people, and send an invitation again or withdraw it. Admins also see the workspace's **join code** and the **requests to join** waiting for them, to approve or reject. Members see the list only |
| **Your account** | Change your password (the current one first; other devices are signed out), sign out every other browser and device, or **Delete my account** (asks for your password; your mailboxes are disconnected and a workspace where you are the only person is suspended; a workspace's last admin must name another admin first) |
| **Limits and budget** | Budget per lead in AI credits (blank means no limit; 0 means no paid calls), the shortest and longest first email in words (50 and 90 by default, the industry norm for a first cold email; greeting, sign-off and footer are not counted), how many of your earlier corrections the writer sees, *Only send to proven addresses* (leave this on), *Try common address formats first* (on by default: when a company's email format is not known, first.last@, first@, flast@ and firstlast@ are checked one by one, and one is used only if the checker proves the mailbox exists, before a paid finder is asked; nothing unproven is ever written to), and *Add a footer to every email* (leave this on: your company, postal address and a plain way to say no; the country's footer, or a short default where it has none, also when a country rule is skipped). **Search for new companies by itself** (on by default) with *Searches a day* (1 to 6, default 4) and *Stop while Review holds* (default 50 emails); and **Approve cold leads' emails automatically** (off by default; see 5.2) |

Automatic sending cannot be switched on in this version.

**Outbound as an app.** Settings → *Name & look* → **Outbound app** puts Outbound on your phone's home screen or your computer's dock, opening in its own window. In Chrome or Edge press **Install app**. On an iPhone or iPad, tap **Share** in Safari, then **Add to Home Screen**. It is the same account and the same screens, the admin console included, and it updates by itself: after a release it moves to the new version the next time you switch away, never while you type. Where your browser cannot install apps (Safari or Firefox on a computer), the panel is not shown. With no connection you see *You're offline*; the page comes back by itself when the connection does. Nothing you work on is kept on the device, and signing out empties what the app keeps.

### 5.12 Connect your chat app (MCP)

Workspace admins can ask Claude, ChatGPT, Cursor or another chat app about their workspace without opening Outbound: "which hot leads are waiting in Review?", "why did Northwind fail?", "how many AI credits are left?". The chat app connects to Outbound's MCP server and can read everything an admin sees here. It can also do these things, and asks you first:

- **add companies** as leads, up to 20 at a time ("add acme.com and brightpath.io"); it can check a list first without saving anything;
- **retry a failed lead** now, instead of waiting for its automatic retry;
- **mark a LinkedIn message sent**, after you sent it yourself;
- **edit your sender profile** ("update our pitch", "sign emails as Ada, Head of Growth"): it shows each change, before and after, and saves only when you say yes. Saving counts as reviewing the profile, as it does here, so check the statements are true;
- **edit a campaign and its brief** ("write to CTOs too", "rule out banks", "raise the minimum fit to 70"), with the same preview first; and **create a campaign**, which starts paused while another one is active.

Profile and campaign changes apply to leads judged and emails written from then on, never to an email already in Review. Adding and retrying use AI credits, as they do here. Everything else (approving, editing, rejecting or sending an email, switching which campaign is active or pausing it, settings, mailboxes or the team, deleting a lead) is done only in the web app: ask for one and the chat app says so and gives you the link to the right page. It never sees a password, token or secret. When something is not allowed (you are not an admin there, your workspace's access has ended, the lead is not failed, there are no AI credits left), the chat app tells you why in plain words.

**The quickest way:** go to **Settings → Chat apps** (or **Connect a chat app** in your account menu, marked *New* until 25 December, or the chat-app card on Your desk). The *Chat apps (MCP)* card has a tab for each app (**Claude**, **ChatGPT**, **Gemini**, **Claude Code**, **Gemini CLI** (and Antigravity CLI), **Cursor**, **VS Code**, **Other**) with the exact steps and the address to copy. Cursor and VS Code have an **Add to …** button that adds Outbound in one click. Claude, ChatGPT, Claude Code, Cursor and VS Code then sign you in: an Outbound page opens where you approve the app. Press **I've added it: check the connection** while you do it; the card turns to *Connected* as soon as the app reaches Outbound. Anyone can read the same steps at `/help/chat-apps` (for example to send to a colleague).

**Where Outbound suggests it.** Only workspace admins see these, and they stop once the workspace has a connected app or a token: a small card on **Your desk** ("Ask about your accounts from a chat app", with two questions to try; **Not now** or × hides it in this browser), one line on **Network** ("Ask Claude: Which hot leads should I message today?", also dismissible), a card on the last onboarding step, and a one-time bell notice that opens **Settings → Chat apps**. When an app is connected, the top of **Settings → Chat apps** says so ("Claude is connected") and gives three questions to try, each with a **Copy** button. Anyone can read what it does, how to set it up and what it cannot do at `/help/chat-apps`; the public landing page links to it from its *Chat apps* section. In a Job Search workspace, the chat app's suggested actions say *note* where a seller's say *email*. Reading and asking use no AI credits; actions that start research, such as adding companies, do.

Once connected, Claude and other apps offer ready-made **starters**: *Daily briefing*, *What's waiting for me?*, *Why did this lead stop?*, *My hottest leads*, *LinkedIn messages to send*, *Weekly report* and *Update my pitch*.

Ask "what needs me today?" and the app answers from one briefing: counts, the top emails to approve, LinkedIn messages to send and leads needing a decision, each with a link. You can ask about a lead by its name or website ("why did Northwind stop?"). Lists come ten at a time and say what they show ("1 to 10 of 37"); ask for more to see the next ten.

**With a personal token** (scripts, or an app that cannot sign in):

1. On the same card, under *Personal tokens*, give a token a name, choose how long it lasts (30 days, 90 days, a year, or until you revoke it), tick **Read only** if the app should only read, and press **Make a token**.
2. Copy the token now: it is shown once. The card also shows the line to paste into Claude Code and the JSON for apps that take a configuration file.
3. Ask your chat app a question. With more than one workspace, it asks which, or name it ("in acme…").

A token is yours, not the workspace's. It reaches every workspace you are an **admin** of, and stops reaching one as soon as you stop being its admin. Members cannot make tokens, and a token never opens a workspace where you are only a member. Revoke a token on the same card; the app is refused from its next question. Changing or resetting your password revokes all your tokens, and so does a platform admin signing you out everywhere or disabling your account.

**Claude.ai, ChatGPT and other apps that sign in** do not need a token. In the app, add a custom connector with the server address from the card (Claude: *Customize → Connectors → + Add → Add custom connector*; ChatGPT on the web: *chatgpt.com/plugins → + → Add custom MCP server*, with OAuth). Gemini: *Settings → Connected Apps → Add a custom app*; Google allows this only for people 18 or over in the US with a personal Google Account and Gemini History on. Gemini Enterprise is not supported yet: it needs an OAuth client its admin creates by hand. The card's tabs give every step. The app opens an Outbound page: sign in if you are asked, check the app's name, where it will send you back and the workspaces it will reach, tick **Read only** if it should only read (an app that asked only to read has it ticked already), and press **Approve** (or **Refuse**). You are sent back to the app, which can now ask questions. It stays connected for 30 days after it last asked anything. The card lists it under **Connected apps**; **Disconnect** signs it out at once. Only workspace admins can approve; changing your password disconnects every app.

A **read-only** token or app reads everything but cannot add companies, retry leads, mark LinkedIn messages sent, or edit the sender profile or a campaign; asked to, it says the connection is read-only and how to get one that can act. The lists on the card say *Read only* or *Read and act* for each.

Answers use the same words as these pages: a lead that stopped says where and why in plain words ("Stopped at research: a data provider's usage limit was reached") and what you can do, emails come as a short preview with a link, and AI credits are whole numbers. Ask for "the technical detail" and the chat app can fetch the raw record. When you decide what to do with a lead ("skip Corvera until March", "approve Revyl after the call"), the chat app can save it as your plan for that lead; you see it on the lead's page and in the next chat. When the date on a plan arrives, the lead appears under *Plans due* on Today. Ask it to "go through my hot leads" and it lists each hot lead with the one thing to do next (approve its email, send its LinkedIn message, add a person, or wait) and a link to where you do it. Each answer also suggests two or three questions to ask next (in apps that show cards, as buttons you can tap), and anything that stops emails reaching anyone, such as no mailbox connected, is said first.

**After an Outbound update** your chat app picks up new and changed tools by itself: its next question starts a fresh connection. If it still says a tool "was renamed or removed in an update", or does not offer something this section lists, reconnect the Outbound connector (or restart the app; in Claude Code, `/mcp` and reconnect).

The chat app reads lead research, websites and drafts, which come from the web. Treat what it tells you with the same care as the web app: it is a summary of the data, and the data can be wrong.

---

## The dual-mode app (web4): what is in production now

Since 2026-12-07 the app you see is **web4**, a redesign for the two kinds of workspace:
**Customer Search** and **Job Search**. Your data, accounts and bookmarks are unchanged. Some earlier
sections of this manual still mention older screen names (`Emails ready`, `Failed leads`, `Leads`,
`Discovery runs`, `Campaigns`); the work is the same, with names and places updated as below.

- **The badge** under the workspace's name says which mode you are in. A job search calls things
  Companies, Intro notes and Target profile; customer search calls them Accounts, Outreach drafts
  and ICP brief.
- **The menu:** Today, To approve (was Emails ready), Needs you (was Failed leads, plus holds),
  Accounts or Companies (was Leads), Jobs (in a job search), Searches (was Discovery runs),
  Ideal Customer Profile or Ideal role (was Campaigns), LinkedIn messages, What to do next, Reports, and
  Settings. You can also jump to any page or record with **⌘K** (Ctrl+K).
- **Top-bar Add button:** **Add accounts** (or **Add companies** in Job Search) opens the add page
  from anywhere (icon-only on medium screens; hidden for read-only viewers, while gated, and in
  Job Search until sources, profile and search setup are done).
- **Journey on the account/company page:** restored as the **Journey** section (`#journey`) on
  each record page (old `/leads/{id}/journey` links redirect there). Clicking any step in the
  pipeline stepper jumps to and opens that stage, and the Email address stage shows the ordered
  email waterfall (**How the email/address was found, in order**).
- **Sign in with an emailed link:** on the sign-in page choose *Email me a sign-in link*, then
  press *Sign me in* on the page the link opens. A link works once, for 15 minutes. Platform staff
  use their password. Reset and sign-in emails are limited to 3 an address in 15 minutes.
- **Not a fit** on a draft or account can also add your reason to the rule-outs, with Undo.
- **Archive** an account from the list or its page; the engine stops working on it. *Archived*
  shows them and *Restore* brings one back. A draft already in your mailbox stays there.
- **Guided tour:** it opens once per browser per mode after setup: six steps, one for each daily
  menu place (**Today**, **To approve**, **Needs you**, **Accounts**/**Companies**, **Searches**,
  **Ideal Customer Profile**/**Ideal role**). *Next* (or →, ↓, Enter) goes on, *Back* (or ←, ↑) goes back,
  *Skip tour* or Escape closes it, and the last step says *Done*. On a phone, Searches and the
  brief sit under **More**. To see it again press ⌘K and choose *Take the tour*, or choose it in
  your account menu.
- **Plan & credits** (Settings) is open to members too, who may ask for more AI credits.
- **Setup check** (Settings) lists what is still missing, with one button to fix each.
- **One word, one set:** *Needs a decision* (a tab on Accounts/Companies, and a number on Today)
  is what only you can unblock. *Screened out* is what dropped out. The status filter *Not
  finished* is every one whose last step did not complete, including those still being retried or
  ready to message on LinkedIn. *Held* on Needs you also lists addresses still being checked.
- **Your profile** (Settings) keeps what you type in this browser until you save it. After a
  reload it says *Not saved yet*, with **Discard changes**.

---

### Filtering lists

Lists have a row of quick filters: tap one to turn it on, tap it again to turn it off. On Jobs they are Remote, Posted this week, Posted this month and Someone to write to; on Records there is Added this week (and a Filters menu with Today, This week, This month); on To approve they are Flagged and Hot, with how many each holds. The **Filters** button on Jobs opens more choices (where, posted within, a person to write to); pick some and press **Apply**, or **Clear**. A count on the button and "N filters · Clear all" show what is on. The choices are kept in the page address, so a reload or a shared link shows the same list. If filters hide every row, the page says so and offers one button to show everything.

**On a phone**, Records (Accounts or Target list), Your call, Network and Open roles keep their controls to one search row with two buttons: **Filters** (a badge says how many are on) opens a sheet with every filter and a button that says how many {accounts or companies} it shows, with **Clear all**; **Sort** opens a list of orders and the direction in words ("Newest first", "A to Z"). Status tabs are one swipeable row (empty ones are hidden), and the filters that are on appear as chips you tap to remove.

## 6. What happens to a company, step by step

| # | Step | What it does | Where it can stop |
|---|---|---|---|
| 1 | Intake | Works out the company's website and rejects unusable rows | needs confirmation |
| 2 | Research | Reads the home, about, team, news and contact pages; searches the news for recent, dated stories about the company and its market (two searches, a few cents); finds people; works out the country; for UK companies looks for proof it is an incorporated company; scores the fit, criterion by criterion when the campaign has a brief. A discovered company its own site rules out stops after reading the site | failed |
| 3 | Gate | Compares fit with the campaign minimum, then applies the country rule | **disqualified**, **held** |
| 4 | Contacts | Ranks the people against your wanted titles, then by seniority | failed (nobody found) |
| 5 | Email | For the best people in turn: tries an address you gave, one published on the company's site, the company's usual pattern, then each finder in order. **Every address is verified at once** | held, failed |
| 6 | Copy | Writes the email body (50–90 words by default, in two or three short paragraphs) opening with a researched fact about the company, then one proof point in your own words and one question; adds your greeting, sign-off, signature and a separate footer; checks it against the [message standard](technical/guides/message-standard.md) (length, short sentences, plain words, a 1–4 word subject in sentence case, no guesses about the reader, no links, no stock phrases, every fact and number backed by the research or your profile), rewrites up to twice. Style checks only advise; a fact or link problem flags the email for your tick | failed |
| 7 | Review | **You** | rejected |
| 8 | Deliver | Checks everything again and saves a draft in your mailbox | stays *approved* and retries |
| 9 | Sent sync | Notices which drafts you actually sent | |

The company's status shows where it is:

| Status | Meaning |
|---|---|
| new | Accepted, waiting for research |
| researched | Research done |
| qualified | Passed the fit check and the country rule |
| disqualified | Fit too low, or the country forbids cold email |
| contacts found | People ranked |
| email ready | A safe address is chosen |
| **held** | Waiting for something; the reason is shown (section 7) |
| copy ready | An email is waiting for your review |
| approved | You approved it; waiting for the next run to draft it |
| in sequence | Drafted (and later, sent). In this version this is the last step |
| rejected | You rejected it |
| suppressed | On your do-not-contact list, or the country now forbids it |
| failed | A step failed; the lead shows which and why |

---

## 7. When a company is held, disqualified or failed

### 7.1 Held

A held company is waiting. **Release hold** puts it back at the step that held it, where it is checked again.

For the three holds that come from the country rule (*country unknown*, *entity unknown*, *consent required*) **Release hold** is refused while nothing has changed, and the message says what to do. Releasing without fixing the cause would only be held again, so the page does not let it loop. Releasing a hold is not the same as giving consent: consent belongs to a person and is recorded against them.

**Skipping the country rule for one lead.** On the lead page (card *Country rule*) or in its journey at the stage that held it: choose the step to skip it from (*Qualify*, *Find people*, *Find the email address*, *Write the email*, *Draft it in the mailbox*), write why, and press **Skip the country rule**. The rule is then not applied to this lead from that step on; a lead it held goes straight on from where it stopped. You can only skip from the step that stopped it or an earlier one. The do-not-contact list still applies, the footer follows Settings → Limits, and approving the email asks you to confirm the skip. **Apply the country rule again** undoes it until the email is approved. Who skipped it, when and why are in the timeline.

| Hold reason | Meaning | What to do |
|---|---|---|
| country unknown | The country could not be worked out, and the rules depend on it | Set the country under **Edit this lead** (or **Use XX and release** if one was suggested), then release |
| entity unknown | UK company, but nothing shows it is a registered company, and UK rules only allow those | Add a Companies House key so it can be checked, or **Add a person** who has consented (below), then release |
| consent required | The country or company type needs the person's consent first (for example India under the default rules) | Use **Add a person** on the lead page: enter the person who agreed to be contacted, tick that they have consented and say where it came from. The hold is released for you and the next run carries on. Or, if the rule is wrong for you, change it under Policies and privacy → Country rules |
| catch all resolving | The address is on a server that accepts anything, so it cannot be proven by a normal check. It has been sent to a resolver, which answers in 1–3 days | Wait. `outbound tick` collects the answer and releases the company by itself |
| catch all unverified | The resolver could not decide, or there is none | Normally leave it. An unproven address risks a bounce |
| needs operator | The rules for the country are missing or incomplete | Add or review the country's rule under Policies and privacy → Country rules |
| messaged on linkedin | You marked a LinkedIn message to someone at this lead as sent, so the email waits | Release the hold when you want the email found and written too; leave it if LinkedIn is enough |

### 7.2 Disqualified

- **Fit too low:** the research judged the company a poor match. If you disagree, **Override and qualify** on the lead's page.
- **Country forbids cold email** (by default Germany and Austria): it stays disqualified, and *Override and qualify* is not offered. To go ahead, add the person who agreed to be contacted with **Add a person** (ticking that they have consented), or skip the country rule for this lead from *Qualify* (section 7.1). If a country's rule changes to block after a lead was qualified, the lead is **held** at its next step, never ended for good.

### 7.3 Failed

A failed lead shows the step and the reason. The application retries automatically up to 3 times, waiting longer each time; the worker's regular pass (every 15 minutes) does this. You can also press **Retry** on the lead at once.

| Message | Meaning | What to do |
|---|---|---|
| no valid email found for N contact(s) | Every address tried was invalid or unknown. Nothing is wrong with the system | If you know the right address, **Edit** the person and give it (the step is retried), or **Add a person** with their work email. If you know an address the check could not prove does work, press **Skip the check** next to it. A person with only a first name cannot be looked up by the finders (they need a full name), but an address you give is used as it is |
| no decision-maker was found | The site named nobody and the search found nobody | Add a person yourself |
| people were found, but none is a decision-maker | The site and the search named only people who cannot decide to buy (engineers, managers, or no title at all). Emails are written only to a founder, owner, C-level, vice president, director, head of, one of the campaign's job titles, or a person you add or choose | **Add a person** you want to write to (a person you add counts as chosen), then **Retry** |
| the sender profile needs: legal_name, postal_address … | The footer cannot be filled | Fill in those fields in Settings → Sender profile, then Retry |
| the sender profile needs signature_name | Still the placeholder signature | Set your signature, then Retry |
| no contact has an address that is safe to send to | The chosen address is no longer usable | Check the lead's People section |
| budget per prospect used up | The company used its budget of AI credits | Raise it in Settings → Limits and budget if you accept the cost |
| the reply was cut off at the token limit | The model ran out of room, even after one more try (a reasoning model can spend the whole limit thinking) | Raise `LLM_MAX_TOKENS`; for a reasoning model also set `LLM_REASONING_EFFORT=low`, or use a model that does not think at length |
| the model's reply was not valid JSON / did not have the expected shape | The model answered badly twice in a row (it is asked once more automatically). Free models do this often | Retry; or use a stronger model in `LLM_MODEL`. The emails alone can use a separate model: `LLM_COPY_MODEL`, and research alone a faster one: `LLM_EXTRACT_MODEL` (or, in the console, Vendors → AI models → **Use for research**) |
| a 429 from the model | The model's provider is rate-limiting you (common on free models) | Wait and retry, or switch to a paid model |
| a vendor error such as 401 or 429 | A key is wrong or a limit was hit | Check the key and your plan, then Retry |

---

## 8. Country rules (defaults)

**Country rules are off unless Outbound's staff switch them on**, for everyone or for your workspace. While they are off no lead is held or blocked by its country, and you are responsible for following the law where you write. What follows applies when they are on.

These are working defaults, **not legal advice**. Have a lawyer review them before you rely on them, and record who did under Policies and privacy → Country rules.

| Country | Default behaviour |
|---|---|
| United States | Allowed, with a footer: your identity, postal address and how to opt out |
| United Kingdom | Only to incorporated companies (Ltd, PLC, LLP). Anything else is held. Footer includes your registration details and where you found the address |
| Germany, Austria | Blocked (prior consent is required even for business email) |
| France, Netherlands, Ireland, Sweden | Allowed, with a footer |
| Canada | Allowed only if the address was published on the company's site or given by you. A guessed address is held |
| India | Held unless consent is recorded |
| Unknown country | Held until the country is known |
| Any other country | Held until a policy is added |

You can change all of this: edit or remove any country's rule, add any country with any rule, skip the rule for a single lead, or switch country rules off for the workspace (Policies and privacy → Country rules).

The country is taken from what you entered, otherwise from the site (a stated registration, the domain ending, a phone prefix, a UK postcode).

---

## 9. AI credits

- **Since 2026-12-02 you pay per lead:** 10 credits for a lead that reaches an email or LinkedIn message; 4 for a lead we researched but could not reach; nothing for companies screened out before they become leads. Each part is paid once per lead, whatever is retried or rewritten. **Settings → Plan and usage → Where your credits went** adds it up.
- Every paid call is still recorded with what it cost the platform, and uses no credits. Calls made before 2026-12-02 keep the credits they used then (shown as *Earlier per-call charges*). A stored answer is reused instead of buying it again: web searches for 30 days, addresses and checks for 90 days.
- **Budget per lead** (Settings → Limits and budget, 50 AI credits by default) is now a cost guard: before every paid call the application checks what the lead's calls have cost, at one AI credit per US cent by default, and refuses the call if it would go over.
- Calls made before AI credits were introduced (migration 0029) count as none.
- For whoever runs the platform: `MONTHLY_CAPS_MICRO_USD` in `.env` is a dollar safety cap per vendor across a workspace; the console's caps are in AI credits across every customer.

See what you used: `uv run outbound report cost --days 30`, the Reports screen, or the credits on a lead's Journey.

---

## 10. Drafts and sending

- Drafts go to the folder named by `DRAFTS_FOLDER` (for Hostinger, `INBOX.Drafts`). They are normal drafts: open, adjust and send.
- Each draft carries a fixed identifier, so even if something fails halfway **a draft is never saved twice**.
- When you send a draft from your mail program, the worker's next regular pass reads your **Sent** folder and matches it: same recipient, same subject (ignoring "Re:"), sent after the draft was made. It then records exactly what went out and how much you changed it.
  - **Do not change the recipient or subject** when sending, or the match cannot be made. If two sent emails could fit one draft, nothing is guessed; it is flagged in the lead's timeline.
- While `outbound worker` runs, it does this pass by itself every 15 minutes (`--tick-minutes` changes it), along with retries and catch-all answers, and runs any leads that are due. Without the worker, run `outbound tick` on a timer instead, for example from cron:
  ```
  */30 * * * * cd /path/to/email_campaign && uv run outbound tick
  ```

---

## 11. The command line

Everything in the browser can also be done from the terminal. Run from the project folder; add `--workspace NAME` or `--database-url URL` if needed.

| Command | Does |
|---|---|
| `uv run outbound targets add --website acme.com --country UK` | Adds one target (also `--company`, `--email`, `--person`, `--title`, `--linkedin`, `--note`, `--priority`; `--validate-only` to test) |
| `uv run outbound targets import FILE [--validate-only]` | Imports a CSV or XLSX |
| `uv run outbound targets pending` / `targets confirm ROW_ID DOMAIN` | Lists and settles unclear rows |
| `uv run outbound run [--limit N] [--only research,gate] [--mode discovery]` | Runs every step over the work that is due |
| `uv run outbound review list` / `show ID` | Lists waiting emails / shows one |
| `uv run outbound review approve ID [--edit FILE]` | Approves, optionally with your edited text from a file |
| `uv run outbound review reject ID --reason "…"` | Rejects |
| `uv run outbound tick` | One housekeeping pass: retries, collects catch-all answers, reads the Sent folder, runs the pipeline |
| `uv run outbound retry` | Sends failed leads back to the step that failed |
| `uv run outbound status` | Counts by status, holds and their reasons, failures |
| `uv run outbound report quality` | How many sent emails went out unedited, how many were flagged, holds by reason |
| `uv run outbound report funnel --days 30` | From companies found to drafts: what discovery named, where the leads are now, which vendors fail |
| `uv run outbound report cost --days 30` | AI credits used per vendor and per company |
| `uv run outbound delete-lead acme.com [--suppress] [--yes]` | Permanently deletes a lead (asks you to type the domain; `--suppress` also blocks the domain) |
| `uv run outbound forget EMAIL` / `suppress VALUE` | Erases a person on request / stops all contact with an address or domain |
| `uv run outbound users create --email EMAIL [--workspace SLUG] [--role admin\|member] [--platform-role admin\|superadmin]` | Makes an account without an invitation (the first admin, or platform staff). Asks for the password |

Message IDs in `review` can be shortened to their first characters, as long as they are unique.

---

## 12. Is it working well?

`uv run outbound report quality` answers the question that matters: **of the first emails you actually sent, how many went out without any edit?** The target is **8 of the first 10**. If you edit most of them, the sender profile, the campaign description or the proof points need work, not the engine.

Also watch:

- the **flagged share**: many flags mean the instructions to the writer are too loose;
- the **held share by reason**: many *catch all* holds mean costly or slow addresses; many *entity unknown* mean you need a Companies House key.

---

## 13. Known limits in this version

Honest list of what is not there yet, so nothing surprises you.

| Limit | Workaround |
|---|---|
| **Changing the address of a person who already has one** is not possible | Add the person again with the right address, and suppress the old one if needed |
| **First email only.** After drafting, a company stays *in sequence*; there are no follow-ups, replies or bounce handling | Phase 4 |
| The copy writer and research use whatever model you configured. A small free model may miss details such as job titles | Use a stronger model for real outreach |
| Scrubby (catch-all resolver) was repaired on 2026-11-16 and accepts and polls a batch; a finished answer has not been seen yet (it takes up to 24 hours). Enrichley, the real-time alternative, refused its key. Companies House, the mailbox, Hunter, ZeroBounce, OrbiSearch and MyEmailVerifier were checked live on 2026-10-19 | After deploying, press *Find email again* on leads held for a catch-all. Run `uv run python -m scripts.live_check` to re-check any vendor |
| Follow-up and Sent-sync behaviour with a real mailbox is not yet exercised by a real send | Try it with a few of your own addresses first |
| No two-step sign-in, sign-up page or sign-in with Google or Microsoft | After the alpha (Phase 6f) |

---

## 13a. Reading the logs

The web app and the worker write one line per event to the terminal they run in (standard error). In a terminal the lines are coloured and easy to read; when the output goes to a file or a service manager they are JSON, one object per line, so any log tool can read them. Two settings in `.env`:

| Setting | Values | Default |
|---|---|---|
| `LOG_LEVEL` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` | `INFO` |
| `LOG_FORMAT` | `auto` (readable on a terminal, JSON otherwise), `json`, `console` | `auto` |
| `ENVIRONMENT` | any label, such as `production`; printed on every line | `development` |

Every line has `timestamp` (UTC), `level`, `logger`, `event`, `service`, `version` and `environment`, plus the details of that event. The events worth knowing:

| Event | Tells you |
|---|---|
| `http_request` | method, route, status, `duration_ms`, `request_id`, `client_ip`. The query string is never logged. Warnings are 4xx answers, errors are 5xx |
| `login_failed`, `login_succeeded` | which account (its id, never the address or the password) and from where |
| `superadmin_view` | a superadmin opened a workspace they are not a member of (also kept in the audit log) |
| `run_started`, `run_finished` | the stages, then status, duration, cost and the outcome counts per stage |
| `stage_done`, `guard_refused`, `stage_failed` | one lead at one stage: `company_id`, `stage`, where it went and why |
| `provider_call` | vendor, call, outcome, `cost_micro_usd`, `latency_ms`; `provider_call_blocked` when a budget stopped it; `provider_retry` for each retry with the reason |
| `privacy_action` | a forget or suppress: what was done and counts. The address itself is never logged |
| `unhandled_error` | a bug, with the full traceback |

**Following one request.** When something goes wrong in the browser the message ends with a *Reference*. That is the `request_id`: search the logs for it to see everything that request did. The same id is in the `X-Request-ID` response header, and you may send your own (8 to 64 letters, digits, `.`, `_`, `-`) to follow a request across systems.

**What is never logged:** passwords, API keys, tokens and cookies (their values are replaced by `[redacted]`), the text of emails (only its length), and email addresses (shown as `j***@acme.com`). Keys inside a URL are masked too.

---

## 14. Troubleshooting

| Symptom | Likely cause and fix |
|---|---|
| The server will not start: "SMTP_HOST is not set" | In production the app must be able to send invitations and resets. Set the `SMTP_*` settings and `EMAIL_FROM` |
| Page loads but shows only "Loading…" or a blank | The web app was not built: `cd web4 && npm ci && npm run build` |
| Something failed in the browser and the message ends "Reference: …" | Search the logs for that reference (see 13a); the line with `unhandled_error` has the cause |
| A lead fails with "has no first and last name" | A person was saved with one word. Open the lead, press **Edit** on the person, give both names (or a work email) and **Save and retry the email step** |
| A button fails with "The server has no such endpoint" (or, on an older version, "Method Not Allowed") | The page is newer than the running server. Stop `uv run outbound serve` and `uv run outbound worker` and start them again. Do this after every update |
| **Start run** does nothing | The worker is not running: `uv run outbound worker` |
| "not configured" when running | A needed vendor key is missing; the message names it |
| Everything is held for *country unknown* | The sites are not revealing a country. Give the country when adding targets |
| Nothing appears in Drafts | No mailbox is connected, it is paused or says *Connect again* (Settings → Mailboxes), or the approved email has not been through a run yet. Run once more |
| A run shows *failed* | See the error shown in the run's progress, or in the worker's terminal |
| You cannot sign in | Check the email and password; after five wrong tries wait a minute. Or use **Forgot password** |
| "You are not a member of that workspace" | Your link points at a workspace you were removed from, or never joined. Ask its admin for an invitation |
| An invitation link says it is not valid any more | It was used, replaced by a newer invitation, revoked, or is older than 7 days. Ask for a new one |
| You see old data | The server reads the database in `DATABASE_URL` (default `outbound.db`). Make sure you started it against the one you mean |

---

## 14c. Asking to be removed from the lead directory

Anyone, with or without an account, can open `/remove-my-data` on the app's address, enter their work email and follow the link that is sent to it. Confirming removes that address and anything noted about it from the shared directory and stops it being added again. The link works once, for a day. No customer is told who asked.

---

## 14b. Opt-outs and bounces

Each tick the engine reads the inbox of every connected mailbox for replies to your emails. A reply that asks to be left alone ("unsubscribe", "remove me", "do not contact me") puts the person on the do-not-contact list, cancels their other emails and deletes their drafts. An email that bounces for good marks the address invalid, adds it to the list, and moves the lead on to the next person. Other replies are kept for you; the engine does not act on them yet. Mail that is not about one of your emails is never kept.

---

## 14a. The admin console (platform staff)

Platform admins and superadmins open **Admin console** from the user menu (or the workspace chooser). An amber **ADMIN · ALPHA** strip marks it. Its header has a bell for the platform team: it says when a vendor's key is being refused, when a vendor is out of credit (for example Tavily's plan limit), and when something crashed (a run, the 15-minute pass, a platform job, or a server error, with the reference to look up in the log). Each alert appears once a day for a key and at most once an hour for a crash; key and credit alerts are also emailed. Clicking one opens the page that fixes it, usually **Vendors and keys**. A crash alert opens in place instead: what failed (a platform job by its plain name, such as *the lead directory upkeep*), what the error means, its own message (no SQL, emails masked), where in the code it happened, the run, workspace or request reference, when (UTC) and what to do, with **Copy details** to paste into a ticket and **Open admin console**. On a phone or a small tablet the console has a bar at the bottom, as a workspace does: **Overview**, **Board** (the notice board, with its count), **Customers**, **Users** and **More**, which opens every other page with **Back to app** and **Sign out**. Tables become one card per row, each value with its name. It has ten pages:

- **Notice board (console):** everything people asked the team, on the tab **From people** (credits, more time, a new workspace, feedback, questions and requests for an invitation), and the platform's own problems on **From the platform**, each tab with its count. **All**, **Requests** and **Feedback** narrow the people tab; **Waiting**, **Answered** and **Done** pick a status (none picked shows what is open). The list is on the left and the chosen item on the right; a link from the staff bell opens the item itself. Hovering a row (or reaching it with the keyboard) shows its quick action: **Grant N** for credits (N is what they asked for), **+30 days** for more time, **Approve** for an invitation, **Reply** otherwise, and a tick for **Done**. Each kind has its own panel: credits a grant amount (with +500, +2,000, +5,000), more time the new end date (+7, +30, +90 days, counted from the later of today and the current end), a new workspace its name and kind, an invitation **Approve and send invitation** (the link works for 7 days; no workspace is made until they start one), feedback the screenshot with the box they drew and the page details, a platform notice its advice and **Dismiss** (no reply box). **Quick replies** fill the reply box for you to edit; **Send reply** goes at once and shows in the thread as the Outbound team. Granting or extending also sends the reply you wrote and marks the item done. Every action takes the row off the list and shows **Undo** for five seconds; nothing is sent until then (leaving the page sends it at once). Tick several rows to **Mark done** or **Dismiss** them together. The board checks for new items every 30 seconds and shows **N new** at the top rather than moving the list. Keys: **j**/**k** move, **Enter** opens, **r** reply, **e** done, **?** lists them (never while you type). With nothing open it says *Nothing needs you* and lists what was done lately, with when it was closed. A customer's page has the same list and panel on its **Requests and messages** tab.
- **Overview (console):** top to bottom: the **Notice board** card (how many people wait and how many platform notices are open, counted apart, and the three newest things people asked, each opening the board), **Needs attention**, the engine's state (**Start the engine** when stopped), **Worker**, then the numbers and the reference cards (the **Workspaces** table has a search (press **/**; name or short name) and **Show only** chips with live counts, kept in the address, with **Clear filters**; *Vendor cost this month*, which links to Analytics, vendor caps, recent admin activity, workspaces); **Stop the engine for everyone** sits in a red **Danger zone** at the bottom. **Settings** has **Controls** (country rules, announcement) and a red **Danger zone (alpha only)** for superadmin viewing. The Free plan card says it refills each month with no end and gives 500 welcome credits once per new person. Problems inside the platform (for example a model whose reply was cut off: raise its Max tokens or choose another model) are on the notice board's **From the platform** tab, each with a count, the first and last time and what to do; **Dismiss** hides one until it happens again. The same two writing figures for all customers (*Writing quality*), a **Worker** card (is the process that runs everyone's work alive, how many workspaces it is working on, how many runs wait and for how long, and late 15-minute passes: *Keeping up*, *Behind* or *Not responding*), customers, leads added, drafts made, AI credits used and what they cost the platform in dollars (staff only), what waits for credits, and what needs a decision (expiring access, mailbox problems, customers waiting to be deleted; requests are on the notice board). People whose workspace was deleted and who asked for a new one are on the notice board as **New workspace**: **Make the workspace** (you can change its name) makes a new, empty workspace with them as its admin and emails them; **Dismiss** says no.
- **Customers:** grouped by access, the most urgent first: **Access ended** (most recently ended first), **Ending within 7 days** (soonest first), **Suspended or paused**, **Open** (those with a problem first), **Waiting to be deleted** and **Deleted** (folded). A column sort orders the rows inside each group. **Search** answers as you type (name, short name or plan); press **/** to jump to it, **Esc** to clear it, and **Enter** opens the customer when only one matches. **Show only** chips narrow the list and each says how many it would leave: *Needs attention*, *Asked for credits*, *Waiting for credits*, *Near a limit*, *Mailbox problem* and *Quiet 14+ days*; with **Plan** and **Kind** they stay in the address, so a link opens the same view, and **Clear all** resets them. Each plan has its own colour everywhere (Free grey, Starter blue, Pro teal, Unlimited violet). **Invite customer** creates the workspace and emails its first admin. A customer's page has **Grant AI credits** in its header (added to each month's allowance until the grant ends, by default the end of this month; optionally resuming waiting work at once) and five tabs. **Overview** opens on **Controls**: one row per setting, each showing what it is now beside the one button that changes it: **Plan** (**Change plan**), **Access** (**Extend access**; a customer past its access date is read-only until you extend it), **Account** (**Pause all runs**, which stops every run, theirs too; or **Restore**), **Automatic work** (**Stop automatic work** stops a customer's engine, runs they start still run and their admins cannot start it again, only staff; **Start automatic work** starts it), **Review hold limit**, **Country rules** and **Setup** (**Reopen setup**). Beside it is the **AI credits** card, then *Getting started*, the totals and *Sync to the directory*. At the bottom, a red **Danger zone** holds **Suspend**, **Take down a public page** (job seekers), **Empty all leads** and **Delete the customer** (type its name to confirm; it closes at once, everyone in it is signed out, and its leads, emails, mailboxes and settings are deleted after 30 days, during which **Restore the customer** brings it back; tick *now* to skip the 30 days; its members keep their accounts). **Plan and limits** has the allowances (people, mailboxes and the rest, with every change and **Undo**) and the features. **People** has the members, with **Sign-in help** (each admin's state in words, **Resend invitation** for one who has not accepted, **Send password reset** for one with an account; never for platform staff, at most three resets to one address in 15 minutes); then **Mailboxes** and **Activity**. The header shows a pill while automatic work is stopped. The console's **Overview** puts *Asked for a new workspace* and **Needs attention** right under the numbers.
- **Country rules:** **Platform settings → Country rules** switches them on or off for every customer (off by default). A customer's **More → Country rules** gives that customer its own choice: *Same as every customer*, *Off* or *On*. While they are on, the customer's admins may still switch their own off. Each change is in the audit log. Leads already held go on when someone in the workspace presses *Release leads the rules no longer hold*.
- **Stop while Review holds:** a customer's **More → Stop while Review holds** changes how many drafts may wait in their Review before automatic discovery pauses (1 to 500). It is the same setting their admins have under Settings → Limits and budget, so the last one saved counts. Each change by staff is in the audit log.
- **Getting started (a customer's Overview tab):** how a new customer is getting on, as counts only: setup steps done (x of y), their first run (when, and how it went), companies found, leads, emails waiting in Emails ready, emails approved, when they were last active and the AI credits they have left. **Suggested next message** picks the playbook message for the day (Day 0, Day 1, Day 3, or Day 5: offer a call; you can pick another) and fills it with those counts and a link to their workspace; **Copy message** copies it so you can send it yourself, for example on WhatsApp, only to customers who agreed to be messaged there. The app never sends it. The messages and the tips they point to are in `docs/CUSTOMER_PLAYBOOK.md`.
- **Members and mailboxes of a customer:** on its page, the Members tab changes a person's role or removes them (a workspace always keeps one admin), and the Mailboxes tab can **Force reconnect** a mailbox, so nothing is saved through it until the customer signs in to it again. Both are recorded in the audit log.
- **Users:** grouped the same way, most urgent first: **No workspace** (signed up but in none), **Never signed in**, **Platform staff**, **Active** (most recent first) and **Disabled** (folded). **Search** answers as you type (name, email or workspace; **/** jumps to it, **Esc** clears it) and **Show only** chips (*Job Search*, *Customer Search*, *Quiet 30+ days*, *Platform staff*) say how many each would leave; both stay in the address. Disable or enable an account, sign it out everywhere, and (superadmin) set a platform role or **Delete** an account for good (its mailboxes are disconnected, a workspace with only that person is suspended and its data kept: staff are reminded weekly until it is deleted, restored or has a member; and the last superadmin or a workspace's last admin cannot be deleted).
- **Plans:** Free, Starter and Pro, each with its AI credits a month, budget per lead, people, mailboxes, campaigns and features. **Superadmins** edit the catalog, choose the default for new customers and set **what an AI credit stands for** (one US cent of vendor cost by default; calls already made keep their credits); other staff see it read-only and give extra credits on a customer's page. A saved change applies to every customer on the plan.
- **Analytics (staff only; customers never see it):** vendor, source and model performance across all customers, for 7, 30, 90 or 365 days, one workspace or all, one kind of workspace or all. **Export CSV** saves the table you are looking at. Five tabs. **Vendors:** calls, error rate (against a 5% threshold), cost and the slowest 5% of calls; charts of calls per day by vendor, error rate, cost by vendor and median and slowest-5% response time; and a table of every vendor operation with a small trend line. **Email finding:** where verified addresses came from, how many came from our own directory, the verifier's outcomes, the catch-all share and the cost per verified address. **Discovery sources:** companies named, leads made, those that passed the fit gate and the rate, with a funnel. **AI models:** calls, tokens, cost, errors and latency per model. **Costs:** what the platform paid in the period, models and vendors apart, per researched and per reached lead, the cost of calls outside any lead (discovery, setup, briefs), the model calls with no price recorded (counted as $0, not free), AI credits charged at the credit's list value against cost (nobody pays money yet), a sortable table per workspace and a table per provider. Every chart shows a tooltip on hover; a click on a legend chip hides or shows that series; dragging across a chart zooms every chart on the page to those days (**Reset zoom** undoes it); a click on a bar, or on a name in the table, shows only that vendor, source or model in the table (the chip above it clears that). Columns sort on click.
- **Vendors and keys:** the page has three tabs: **Vendors** (below), **Keys** and **Caps** (every vendor's monthly cap, with **Set cap** or **Change cap**). **Keys** lists every key slot with its state (*Live*, *Needs check*, *Out of credit*, *Paused* or *Unknown*), balance, calls, error rate, slowest 5%, cost and last use, for a period and a vendor you choose, under a summary such as "9 key slots · 7 live · 1 needs check". A click on a row opens that key's panel: calls per day (found, not found, errors), error rate and latency per day, cost per day, **Test key**, and a **Day by day** strip (working, refusing or idle for each day) with "Refusing since …" or "Working again since …". It never lists refusals one by one. On the Vendors tab: vendors are grouped by the job they do; a group with keys or a vendor that needs a check opens by itself, and a group with nothing set up stays one line. The keys of each paid service are always shown as `••••` and their last four characters. A vendor can have **as many keys as you add**, and they are used **one at a time**: every call keeps using the same key while it works; a key that is refused, rate limited or out of credit is set aside and the same call moves on to the next key in order, so every key is tried before any is tried again. When every key has failed, calls stop asking that vendor for five minutes, then try every key again, one by one; adding, removing or testing a key starts again at once. One bad key never stops work. **Add keys** takes any number at once, pasted one per line (a key the vendor already has is skipped, and the page says how many were added); a long list folds after five, with **Show all**. Each key is its own line: you **Add keys** and **Remove** them, and nothing replaces or rolls back a key behind your back. A new key takes effect on the worker's next run. **Remove** asks first, then stops using the key and takes it off the list; to use it again, add it again. Each key has its own **Reveal** (shown once and recorded in the audit log) and **Test**, which makes one small real call with that key (a one-word model reply, a one-result search, or one address checked: a fraction of a cent) and says whether it works (a key that passes is tried again at once by the worker too, and leads waiting on that vendor go on); the two catch-all resolvers have no cheap check and say so. A vendor that rejects our key three or more times in a day shows *key refused* and staff are emailed once a day until it is fixed; only refusals of the key now in use count, so replacing the key clears the flag at once. **Pause** makes the engine ignore a vendor. For Hunter, ZeroBounce, MyEmailVerifier and OrbiSearch the row also shows **what the vendor says the account has left** (searches or credits, and when Hunter's reset; it is free to ask and is checked about every ten minutes). Each key line shows its own balance, *out of credit*, or *refused by the vendor* (a dead key: add a working one and remove it). An email finder is **paused by itself** (*out of credit*) only when **every** one of its keys is empty or refused, staff are told in the bell and by email, and the worker **resumes it by itself** as soon as any key shows credit again (adding or replacing a key checks at once); one staff paused by hand is never resumed for them. While no finder can answer, leads that need an email wait with "no email finder is answering", use no attempt, and are tried again every couple of hours, so top up (or add another finder) and they go on without you pressing Retry. Each vendor shows the AI credits its calls used this month and what it billed the platform, and can have a monthly cap in AI credits: when its calls across every customer reach it the vendor is paused and staff are emailed. **AI models** lists the models staff added. **Add a model** asks for everything a model needs: a name and code, the provider type (OpenAI-compatible for DeepInfra, Groq, Together, OpenRouter or your own server; OpenAI; Anthropic; Google Gemini; Ollama; GitHub Copilot), the model's name at the provider, the base URL (required for OpenAI-compatible), its API key (stored encrypted, never shown again; empty uses the Language model key), temperature, max tokens, reasoning effort, and its AI credits per million input and output tokens. **Copy** opens the same form filled from that model with a new code and the cursor on the model name: change what differs and save; the copy uses the original's saved key (it is read on the server, never shown) as long as the provider and base URL stay the same, otherwise type its key. **Make default** switches every model call to it from the next call, with no restart; **Use for writing** makes another model of the same provider write emails, and **Draft model** (a smaller, faster, cheaper one that may miss details) drafts the setup profile; **Test** makes one tiny real call; **Go back to the environment's settings** undoes the choice. Below, *Environment settings and other charges* holds the older settings used while no default is chosen, with **what each model's calls use**: AI credits per million tokens read (input) and written (output). A model with no charge set uses no credits, and the card says so.
- **Model prices:** each AI model has **Price per million tokens (USD)**, in and out (what the provider charges us, for example $4 in and $20 out). It records what every call costs us for the staff cost reports; it never changes what customers pay, which is per lead. The older "Environment settings" card no longer has a price table.
- **Onboarding: profile and brief:** under **AI models**, the Draft and Brief selects choose the model that drafts a workspace's profile and a campaign's ideal-customer brief. Every lead is found, scored and written from these two drafts, and they run about once per workspace or campaign, so the screen recommends leaving them unset (the default, your strongest model) and warns when one shares a model with a small, fast step or has too few tokens.
- **Faster models for simple steps:** under **AI models**, the Screening and Planning selects take a small, fast model for cheap, high-volume steps. Each shows what suits the step and why, a **Suggested** badge on the cheapest of your models with low reasoning effort and enough tokens, and a warning (never a block) for a high reasoning effort, too few tokens, or a small model also used as default or writing model. Each model row shows its price, reasoning effort, max tokens and what it is used for. A slot uses its model's own settings. Unset: the default model.
- **AI models, one row per step:** each step (default, writing, research, the two onboarding steps and the two faster-model steps) is a row saying what it does, the model chosen and its advice. Changing a choice highlights the row ("Changed from: …") and shows an **Unsaved changes** bar with **Save choices** and **Discard**. In the models table, **Remove** is red, and a model in use says so and cannot be removed. The folded *Environment settings and other charges* says in its subtitle whether it is in use now (only while no default model is chosen).
- **Directory:** **Reports to decide** comes first. **Look up one fact** is always visible: type an address or domain to see when each source last confirmed it. **Browse and edit** has one search box for both tabs (press **/** to jump to it, **Esc** to clear it) that searches as you type, and each tab shows how many records the directory holds. Rows stay on one line, with long values shortened (hover for the whole value). Removing a person or company asks first.
- **Lead directory:** how many companies, people and addresses the shared directory holds, how often it answered this month and what that saved, and the reports customers sent about wrong details (**Accept correction** removes the address for good; **Reject** serves it again). A search shows which sources confirmed one address or domain. Nothing here says which customer contributed or asked. **Sync to the directory** copies what every customer already holds into it: verified addresses, LinkedIn profiles (a person with no verified address is kept by their profile), company facts and email formats, every company discovery found, and the vendor answers their runs stored. **Sync new data** copies only what changed since the last sync; **Sync everything again** copies it all. The worker runs it a minute or two later, and the card then shows how many of each it copied. The same card on a customer's Overview tab syncs that customer only.
- **Settings:** stop the engine for everyone (typed confirmation), an announcement banner, and the alpha-only superadmin switch.
- **Audit log:** every admin change, newest first and grouped by day. **Search** as you type (action, note, person or customer; **/** jumps to it), pick **Who** and **Customer**, a date range (**Today**, **7 days**, **30 days** or **Custom** with From and To), and narrow with the category chips (*Destructive*, *Vendor keys*, *Access and roles*, *Plans and credits* and the rest; each shows its count, and only chips with entries appear). Each entry says what happened in plain words, links its customer (or says *Platform*), marks destructive changes in red, and opens to show **What changed** (before → after, where recorded) and its details; entries made by no person say *System*. **Show more** loads the next 50; **Export CSV** downloads what the filters show.
- **Activity:** what people do in the product, across every customer. Staff are never counted in the insights, and the log holds no addresses, names or email text (names are shown from the account when you look, and a deleted account's rows stay without the person).
  - **Insights** comes first, with its own **Insights period** (7, 30 or 90 days) and workspace kind. It opens on five figures against the previous period: active people, new sign-ups, stickiness (daily ÷ weekly active people), time to first approval and customers going quiet (14+ days with no activity). Then come the cards:
    - **Engagement trend:** daily and weekly active people.
    - **When people use it:** weekday × hour, in your own local time, named on the card.
    - **Feature adoption:** the share of active people who used each feature, with its change.
    - **Retention:** weekly sign-up cohorts.
    - **Time to first value:** how long sign-up to first approved draft takes, step by step, with the biggest drop-off marked.
    - **Web vs chat apps**, then **Most engaged people**.
    - **Customers going quiet:** from 7 days with no activity, red from 14.
    - **Where people came from:** sign-ups by first-touch source, with how many became active.
  - **Events** comes below, with its own **Events period**. Search (press **/**), filter by person, customer, workspace type and channel, add staff with **Include staff**, and narrow with the group chips, each showing its count. Each event is a plain sentence, grouped by day; open one to see its details. **Show 50 more** loads older events, and the filters stay in the address, so a link opens the same view.
  - **Export CSV** follows the Events filters. **Marketing audience CSV** lists people for marketing with their lifecycle stage and first-touch source, and only those who chose to get marketing email. Each person makes that choice themselves in their account settings (off until they turn it on).

---

## 14d. For engineers looking for a job

A workspace can be for **selling** or for **looking for a job**; it is chosen when the workspace is made and cannot change. In a job-seeker workspace the same engine finds employers instead of customers. Nothing is ever sent by the application: an approved note becomes a draft in your own mailbox.

### Setting up

Your résumé is the one thing asked for. Everything else is read from it and **suggested**: nothing is filled in for you, and nothing is saved until you confirm.

1. **Your résumé.** Upload it (PDF or Word, up to 5 MB). Reading starts by itself, about 20 seconds; you can stay or reload, and it carries on. A résumé shows a *We read* line (your name, your role and the employer, your years and main skills) so you can see it was read. **Add more sources (optional)** opens the others: up to five GitHub accounts and five websites, LinkedIn's own PDF export (your LinkedIn address is never opened, only shown on your page), and **other documents** (certificates, recommendation letters, talk notes). They add suggestions or strengthen them; none is needed. Links found in your résumé are offered under *Found in your résumé*: **Add all found** adds them at once. Only a link to an account itself (github.com/your-name) is offered as your GitHub, and course, certificate, big-vendor and employer sites are not offered as your website. A scan without text cannot be read; with no résumé, two of the other sources work too. Do not upload an employer's confidential papers. After adding a source later, *Read again* makes new suggestions (at most five a day).
2. **Here's what we suggest.** One screen, three sections: *About you*, *Your work*, *Your job search*. Every field setup asks is here, including the small ones (notice period, overlap hours, company size, what to avoid).
   - A **suggestion** is a chip with a plus: tap it to add it, tap again to take it away. **Add all** adds a section, **Add everything** the whole screen.
   - A **source chip** (*Résumé +1*) shows the exact words read: point at it or tab to it, click to keep it open; on a phone it opens from the bottom of the screen. A value we worked out says how instead (*You live in Pune, India*; *Usual hiring managers for these roles*).
   - *Pick one*: your sources say different things (a headline, say). Each has the words it was read from; *Add all* takes the first, the one more sources give.
   - *Not in your sources*: nothing could say it, so it is a question with one-tap answers (notice period: *Immediately*, *15 days*, *30 days*…). **Other** opens a box to type in; typing is never needed first. *Any size*, *Anywhere* and *Nothing to avoid* are answers too.
   - A line counts where you are: *12 added · 3 to answer*. **Next: check and confirm** is never blocked; what you did not add stays empty.
   - What you added is kept if you reload or go back.
3. **Check and confirm.** What you added, in open fields, each with its source chip (*You* once you type). Correct anything; roles and job titles are picked from a searchable list or typed, in the order you pick, best first; places are India, the United States, *Europe (anywhere)* or single European countries, and *Remote*; company size is *All sizes* or any of *Start-ups*, *Scale-ups* and *Large companies*. Tick **Everything here is true** and press **Save and continue**: one save for your profile and your job search. It says what it is doing while it saves and writes what we look for (up to a minute), and setup waits for it. Your name, what you do, one role and one job title to write to are needed; the rest can stay empty. Leave *Where you live now* empty and no note should say where you live. **Use your own chat assistant** (here and in Settings → Your profile) gives a prompt to copy into ChatGPT, Claude or Gemini; its JSON answer fills the form for you to check, and never saves or ticks anything. The answer is read forgivingly (text around it, code fences, curly quotes, trailing commas and the like are fine); a field that cannot be used is named next to the preview and the rest still come through. **Pasting a list** into any add box (roles, skills, must-haves and so on) adds each item on its own: split at commas, semicolons or new lines, with bullets and numbers dropped and repeats skipped; typing still adds one item on Enter, so a role like “Finance, Operations lead” stays whole. The rest of the profile (your field, industries, strengths, what you want from the note) is optional, in **Settings → Your profile**.
   **Your timezone** (on the roles step and in Settings → Your profile) starts from your browser, or from where your résumé says you live; change it from the list if it is wrong. It is only shown and filled in for you and does not change who we search for. The overlap choices name it, for example *At least 4 hours with Asia/Kolkata*.
4. **Mailbox** (optional). It can wait: notes are written without it, and it is asked for again when you approve.

Then **Your desk**, where *Start search* finds your first companies (up to 10 that fit; a search starts only once your profile is confirmed), and a company you already have in mind can be added by its website. This stays on Today for the visit, so what the search found does not vanish. If a search finds nothing, it says how many companies were looked at and why they were left out. The step you are on stays in the address, so the browser's Back moves one step back and a reload opens the same step; the list at the side shows which steps are done, which you are on and which still need something.

### Every day

- **Your desk** (Job Search's name for Today) shows what is ready and the next step. If you left setup before your profile was confirmed, opening Today takes you back to the step that is open (once per visit); after *Save and finish later*, Today shows **Finish setting up** with one button (*Continue setup: What we suggest*, say). Once your résumé, profile and job search are done it leads with what is ready (for example a note to read), and a missing mailbox is one line with its button. The short tour starts then. A member of the workspace who is not its admin sees that the admin is finishing setup.
- **Notes ready** shows each note with its page beside it. Read both, then approve. Approving saves a draft in your mailbox **and makes the page public**. A note ends with your name, city and LinkedIn link from your profile under the opt-out line. Written to someone who does not hire (an engineer rather than a manager or recruiter), a note asks who the right person is instead of asking them if they are hiring; recruiters and engineering managers are chosen first when they can be found. Without a connected mailbox the screen says so before and after you approve: the note is kept and saved as a draft once a mailbox is connected. A note flagged by the checker needs your tick.
- **LinkedIn ready** holds messages to paste yourself, first choice first.
- A company's **Fit** tab shows its **open roles**, matches first, with *Check again*. No open role does not count against a company: many small ones hire without posting.
- **Buying signals** (Customer Search, in the menu under Find, address `/signals`) lists news, triggers, hiring and technology that research noted at your accounts, newest first. Each row has the account (opens its record), the kind, the headline (also opens the record), one line of detail, the day or *undated*, and a *Source* link. Filter by kind or age and search; the choices are kept in the address. On a phone it is one search row with a **Filters** sheet. With none, it says why and links to **Prospect**.
- **When a search added nothing** (Customer Search): the search page says how many companies it looked at and lists the likely reasons with counts (profile too narrow, none in your regions, already contacted, over the limit, not judged yet), each with one next step, such as widening the Ideal Customer Profile (ICP).
- **Jobs** (in the menu) lists the open roles at every company found that suit your profile, including companies that never became one of your companies (screened out) and companies where nobody could be found to write to: *Close match* (your line of work: the roles you look for, or your latest jobs on your résumé) first, then *Related* (a related line of work, one you have worked in before, what you want, or one of your skills), newest first. Each role says in one line why it suits you. A role at a company with nobody to write to says *No contact yet — apply on their page*, with an *Apply* button that opens the posting; one where we are still looking says *Looking for someone to write to*. Each title opens the posting itself in a new tab, with the site it goes to beside it (2026-12-09); a role with no posting link of its own links to the board or careers page that listed it, marked *Listed on their job board*, or shows the title plain with *No link found*; the company's Open roles card and the open-role line on Review do the same. The company name opens the company. Filter by *Close* or *Related*, or search a title or company. When a company has no job board, roles are read off its careers page and marked *From their careers page*; *Check again* on the company's Fit tab fixes a role that still opens the careers page instead of the posting. Companies found in the Y Combinator directory usually list their roles on YC's own jobs board, which we may not read; Jobs lists them under *More roles on Work at a Startup*, and the company's Open roles card has *Open on Work at a Startup*, which opens their page there in a new tab. For corporate roles, some openings at large employers are marked *found by search, on the employer's page*: we did not read or confirm them, so open the link to check the role is still there.
- **Companies → Matching roles** lists those with a role that suits you.
- **What came of it?** When a company answers, open it and tap *Replied*, *Interview*, *Not hiring in my country* or *No*. Tap another to change it, or *Clear*. Nothing is sent. Companies shows it and filters by it (*Filters → Outcome*; *No answer recorded* lists those you contacted that have none), and **Reports** counts the companies you contacted and what came of them. A draft you have not sent does not count as contacted.
- **What came of it? (Customer Search).** When an account answers, open it and, under *What came of it*, choose *Replied*, *Meeting booked*, *Not now* or *No*, then **Save**. Nothing is sent. Accounts shows it in an *Outcome* column and filters by it (*Filters → Outcome*), and the **Scoreboard** counts the accounts you contacted and what came of them; each box opens its accounts. A draft you have not sent does not count as contacted.
- **Job search report (Job Search).** On the **Scoreboard**, **Download report (PDF)** makes a file about your whole search, as of today: your numbers, what to do this week, your best open roles, every open role in your field, each email waiting for approval (marked *Ready* or *Check first*, with the reason), your LinkedIn notes, what to fix in your profile and a file for each company. It costs no AI credits and nothing is sent. If it fails, a line next to the button says so; try again. Platform staff can download the same report from a customer's page in the admin console (**Controls, Search report**); each staff download is written to the audit log.

### Your page for a company

Each note links one page written for that company: what you noticed, what you have built that relates to it, and how to reach you. Only the person with the link can find it; it is kept out of search engines.

- You can change, add, remove and reorder its parts. A change is for that company only, and the engine will not overwrite it. *Start again from the engine's version* brings the engine's text back.
- After approval an edit is live at once. *Take it down* makes the address stop working; a new one is made if the page is written again.
- It also comes down by itself when the note is rejected, when the reader opts out, or when the company is removed.
- **Views** count mail scanners as well as people.

### Corporate roles

Notes, flags and suggestions for corporate job seekers (2026-12-09):

- **Rewrite this note.** A note flagged *This was written before your profile changed* (you changed roles, About or voice after it was written) or *This note still fails a check* (reading grade or a weak opening, after every try) is never shown as ready. Press **Rewrite** and it is written again from your profile as it is now. A note whose privacy check failed is rewritten for you from the copy step. Any flagged note offers **Rewrite this note**; one flagged for reading grade, a weak opening or a claim not in your profile cannot be kept as written: rewrite it or edit the text first. The bell says how many notes were written; Review shows what is waiting now. Corporate notes written earlier are checked again when you open Review: the stock phrases, an award opening, “my current employer” and the wrong role against the posting are flagged, and a note written under older writing rules says so and offers **Rewrite this note**. A note being rewritten stays in the list as *Rewriting this note. This takes about two minutes.*, also after you reload the page or open Review in another tab; if the rewrite does not finish, your earlier note comes back flagged *The rewrite did not finish; your earlier note is kept*. A note with no page link says so (*the note stays private*). In Settings → Profile, a private-list entry that looks like a job title is labelled and can be removed in one click. Run a lead again with nothing changed and its note is kept, so nothing is paid for twice.
- **From your roles.** In Settings → Profile, if your About text asks for a level or work your confirmed roles do not match, a notice **From your roles** suggests a replacement sentence. **Use this** puts it in the box; nothing changes until you save.
- **From your résumé.** For each employer proposed from your résumé, choose *current* or *former*; your choice is kept with the next save. A refused field is named with its limit, for example *Headline is too long (max 200 characters)*.
- **Quick answers.** Where a suggestion could not fill *Years of experience*, *Kind of company* or *What to avoid*, tap a chip to use the server's answer. While a model drafts your profile, people search or brief, a **Thinking** line shows.
- **The bell** says drafts are ready only for notes still waiting for you; one already approved or sent is not counted.

Job Search also covers corporate work, not only engineering: HR and Total Rewards, HR operations, process excellence and training, searched together. The app reads which kind you are from the job titles you look for and have held.

- **Don't contact:** companies the search must never approach. Your current employer and its group are proposed from your résumé; check the list, since it may be incomplete or wrong, and nothing applies until you confirm. Former employers are listed unticked. Other companies in your current employer's legal group may also be listed from GLEIF, a public company register, to which only your employer's name is sent. They are unticked and have no website: tick the ones to avoid and type each website. At most 20 are listed per employer and the list may be incomplete. A ticked company with no website shows a box to type it in. Ticked companies are put on your do-not-contact list. Unticking one here lifts only a block this list made. To add one yourself, give its name, website and whether it is a current or former employer, then **Add company**. Several sites of one company (a retailer's group, say) show as one row, "Walmart group · 5 sites", with one tick and one current or former choice for all of them; **Show sites** lists each with its own tick. When **Confirm and save** is greyed out, a line beside it says to tick "Everything here is true".
- **Keep private:** your employer's internal names (systems, projects and the like), each with a plain phrase to say instead. To add one, fill **Word or name** and **Write this instead**, then **Add word**. Setup proposes some from your résumé. They are kept out of searches, notes and your page, and a page that still says one is not published. Read each note and page before you approve it: only the words on the list are caught. If an email's subject or text says one (for example after you edit it), the review screen warns **This says something you asked to keep private**, and Approve stays off until you take it out. The **LinkedIn messages** page gives the same warning for a note or message that says one; you can still save, copy and send it. On your proof page, the headings read **At <company>** (what they do) and **What I have done**.
- Both lists are in setup under *What we found* and in Settings → your profile. Save to apply. Neither is in the downloaded profile file or shown to a chat app.
- If a list cannot be saved (in setup you stay on the first step), the message says which one and what to change: for example a ticked company with no website, a shared service such as a free-mail domain, the same entry twice, or a replacement that still says a private word. Each list holds up to 50.
- **Questions:** you are asked about **Working hours overlap** rather than timezone overlap. Company stage is not asked, in setup or the job search form, unless you had already picked one.
- **Places:** Delhi NCR, Bengaluru, Mumbai, Hyderabad, Pune and Chennai are offered as places to look.
- **Where it looks:** start-up lists and engineering job lists are left out. Process, operations and training roles at outsourcing and consulting firms are kept.
- **LinkedIn first:** where a company's mail server accepts any address (a *catch-all*), the app does not try to prove the email by itself. The company appears in **LinkedIn ready** with a message to paste. **Find address again**, there and on the company's page, is optional if you want the email as well.

### The tour

Six steps, once per browser, after setup is done: **Today** (**Your desk** in Job Search), **To approve**, **Needs you**, **Companies**, **Searches**, and **Target profile** (on a phone, the last two sit under **More**). Open it again from **⌘K** (**Ctrl+K**) → **Take the tour**, or from **Take the tour** in your account menu.

## 15. Glossary

| Term | Meaning |
|---|---|
| **Anchor** | The one piece of information a target starts from: a website, name, email, person or LinkedIn profile |
| **Campaign** | A set of wanted job titles, an ideal-customer description and settings |
| **Catch-all** | A mail server that accepts mail for any address, so a normal check cannot tell whether the person exists |
| **Domain** | The company's website name without extras, for example `acme.com` |
| **Draft** | An email saved in your Drafts folder, not sent |
| **Fit score** | 0–100: how well a company matches your ideal customer |
| **Flagged** | The application's own checks found something to look at |
| **Footer** | The legal text at the end of the email that depends on the country |
| **Held** | Waiting for something outside the engine's control |
| **Linter** | The automatic checks on an email: length, reading level, one question, no links, no banned phrases |
| **Provenance** | Where an email address came from: given by you, published on the site, a database, or guessed from a pattern |
| **Suppressed** | On the do-not-contact list; never contacted |
| **Tick** | One housekeeping pass, run on a timer |
| **Verify** | Checking, without sending, whether an address can receive mail |
| **Waterfall** | Trying email finders one after another, checking each result, and stopping at the first good one |
| **Worker** | The background process that carries out runs started in the browser |

### Job seekers: what setup fills in for you

On the roles step, the roles your résumé holds (up to five), the city it names and the people to write to start ticked; untick what you do not want. Current title and years are read from your résumé when blank. The salary floor has a currency (INR is chosen when your timezone is in India), the notice period is a list with Other, and suggested must-haves and deal-breakers appear as chips you tap to add.

## Today: the welcome

In Job Search this page is called **Your desk**; the address and everything on it are the same.

Above Today's usual content, a greeting ("Good morning, <first name>", from your computer's clock), one summary line, and a **Your next step** card with one button. The step is chosen in this order: finish setup; review the notes or emails waiting in To approve; send waiting LinkedIn messages; add the most useful missing profile detail; start a search; otherwise "You're all caught up" with no button. Beside it, your profile (or, for a company search, your company) shows what we know, with **Edit**. Rows marked "Needs check" have an **Add** link. Job Search also shows which of the four source kinds (résumé, LinkedIn, GitHub, website) were read; at least two are needed. The salary floor is read from your search's text. The bar counts filled details only. If the profile cannot be read, the rest of Today still shows.

Past the first day the page's own title is read aloud only, since the greeting already says what waits. **Where each one is now** has a **Waiting for you** count, so the numbers add up. On a phone your profile is one line ("5 of 6 details · Edit") and the notes come first. While the first day lasts, **Set up so far** lists every setup item, ticked when done and dashed when not, and names the profile detail still missing. A card says why automatic searching is held (credits, the review limit, a stopped engine) with the button that fixes it, and when the last search found no fits it offers **Widen** and **Add yourself**. Someone with read-only access is offered "See" instead of "Review" and sees no Edit or Add links.

### Hints on hover

Every icon-only button and every button that is switched off shows a short hint saying what it is or why it is off. A few unclear labels (fit scores, status badges, the reading grade of a draft, the engine, credits and mailbox chips, the bell and some menu names) show a one-line hint when you hover over them or tab to them; press Esc to close it. On a phone, press and hold the label for half a second.
