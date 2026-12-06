# Outbound's screens, before the redesign

This is a complete inventory of what the Outbound web app shows today: every screen, tab, drawer and dialog, every button and what it does, and every notice and empty state. It is written for whoever redesigns the interface, so that nothing is dropped by accident and the clutter can be removed on purpose.

**What it covers.** The web app (`web3/`) as deployed on 5 December 2026 (release `bae2055b`), for all three kinds of person who use it:

- **Sellers**: companies using Outbound to find customers and write to them.
- **Job seekers**: engineers using it to find employers and write to them. Same app, same pages, different words, plus a few pages of their own (Jobs, the proof page).
- **Staff**: Outbound's own team, in the admin console at `/admin`.

**How it was made.** Six readers each went through one area of the web app, screen by screen, and listed every control with its exact label. Three more covered what has no screen: the chat-app (MCP) tools, the work Outbound does by itself and the emails it sends, and the API with what each role may do. A last reader added all of it into the **Feature catalogue**: 251 features, each with every place it lives today (web screens, chat app, automatic, API or command line). Each list ends with the problems its reader found, quoted from the code.

**How to use it.** For the redesign, start with the **Feature catalogue**: it is the full list of what the new interface has to hold, and it says which features have no screen and which appear in several places. Then read *The problems that repeat* below. Each points to the screens where it shows. Then open a section for its full list of controls. Labels are quoted exactly as the app shows them; where a job seeker sees other words, both are given.

## The app at a glance

### The sidebar

| Group | Seller sees | Job seeker sees | Badge |
|---|---|---|---|
| Work | Today | Today | |
| | Emails ready | Notes ready | drafts waiting |
| | LinkedIn ready | LinkedIn ready | hot leads to message |
| | Hot leads: what to do | Best matches: what to do | |
| | Failed leads | Failed companies | held + failed + waiting |
| Leads / Companies | Leads | Companies | |
| | | Jobs | |
| | Add leads | Add companies | |
| | Discovery runs | Discovery runs | |
| | Campaigns | Job search | |
| Workspace | Reports | Reports | |
| | Policies & privacy | Policies & privacy | |
| | Settings | Settings | |

Around it, on every page: the workspace switcher, a credits meter, the engine chip, the bell, ⌘K search, the account menu (theme, help, sign out), up to eight warning banners and the guided tour.

### Every screen

| Area | Screen | Address | Who | What it is for |
|---|---|---|---|---|
| Daily work | Today | `/` | both | What needs you now, and what the engine did |
| | Emails ready / Notes ready | `/review` | both | Read, edit, approve or reject each draft; for a job seeker, also the proof page |
| | LinkedIn ready | `/linkedin` | both | Hot leads to message on LinkedIn, with a drafted message per person |
| | Hot leads / Best matches: what to do | `/triage` | both | One suggested next step per hot lead |
| | Failed leads / Failed companies | `/attention` | both | Leads that stopped, are held, need a website or wait for credits |
| | Jobs | `/jobs` | job seeker | Open roles at every company found, closest first |
| Leads | Leads / Companies | `/leads` | both | Every lead, with views, filters and sorting |
| | One lead | `/leads/{id}` | both | Overview, People, Journey and Activity tabs |
| Finding companies | Add leads / companies | `/targets` | both | Add one company, upload a list, confirm websites |
| | Discovery runs / Searches | `/runs` | both | Start a run, watch it, see automatic discovery |
| | One run | `/runs/{id}` | both | What a run did: sources, companies found, vendor costs, leads moved |
| | Campaigns / Job search | `/campaigns` | both | Who to look for (the brief), titles, research questions |
| Workspace | Reports | `/reports` | both | Funnel, sources, fit, writing quality, spend |
| | Policies & privacy | `/compliance` | both | Country rules, suppression list, data requests |
| | Settings | `/settings?tab=` | both | Setup, Profile, Mailboxes, Limits, Plan, Team, Integrations, Account |
| Getting started | Onboarding | `/onboarding` | both | Seller: 5 steps. Job seeker: workspace, résumé, what we suggest, check and confirm, mailbox |
| Public | Sign in, reset, invitation, join, connect a chat app, remove my data, proof page | various | anyone | Entry points outside a workspace |
| Staff | Admin console | `/admin/*` | staff | Overview, Customers, one customer, Users, Plans, AI models, Vendors, Directory, Audit, Settings |

## The problems that repeat

The readers found 30 to 40 problems each. Most are one of these twelve, seen in many places.

### 1. One thing has many names

- **What is being worked on** is a *lead*, *company*, *prospect*, *target* or *candidate*. The menu says *Add leads*, its button says *Add company*, Reports says *Prospects*, the webhook says *targets*, and a run's page says *Make a lead*.
- **Things that need the person** are *Failed leads* in the menu, `/attention` in the address, *N leads need you: x held, y failed* in the bell, *Unstick leads* in the tour and *Needs attention* in onboarding. Most of what it lists has not failed: it is held, waits for a website or waits for credits.
- **The brief** (who to look for) has about eight names: brief, *This is who we will look for*, *Who we look for*, *What we look for*, ideal customer, *Who to reach*, campaign and job search.
- **Profile fields change names between screens.** *Skills and tools* is also *Skills*, *Your stack* and *Technologies*. *Where to look* is also *Where*, *Where you want to work* and *Where you sell*.
- **The pipeline's steps have three naming schemes**: the country-rule form (*Write the email*), the Journey (*Copy*) and the statuses (*Ready to approve*).
- **"Notes" means two things.** For a seller it is research notes. For a job seeker it is the messages they send, and their research notes are *Also known*.
- **Suppress** appears as *Suppress*, *Suppress this domain*, *Suppress domain*, *Do not contact* and *Add to the do-not-contact list*.
- **Staff "stop" controls** have about eight names: *Stop automatic work*, *Pause all runs* (its pill says *Engine paused*), *Suspend*, *Stop while Review holds*, *Stop the engine for everyone* and vendor *Pause*.

### 2. The same information is shown in several places

- **Failures appear four times on a seller's Today**: the hero's *N need a decision*, the *Failed leads* section, a tile in *Behind the scenes*, and the sidebar badge.
- **Hot leads are on three pages that overlap**: LinkedIn ready, *Hot leads: what to do* and Today's *LinkedIn ready* strip. "Fit above 75" is explained again on four screens.
- **Each list states its size three to five times**: header chips, *i of n*, the queue label, a status line, tab counts and the badge.
- **One customer's page in the admin console shows credits in five places.**
- **A lead's Journey can be reached three ways** (a header button, a tab, and a link on every list row). The Activity tab opens to one closed card that is also at the bottom of Overview.
- **Some details are typed twice.** The signature, greeting and past emails go in the Sender profile and again in each mailbox's *Who signs*. Job seekers see their 16 suggested answers on step 3 and again as open fields on step 4.

### 3. Several ways to do one thing, and they behave differently

- **Adding a company** sits in the sidebar (*Add leads*), the top bar (*Add leads*) and the ⌘K palette (*Add a company or upload a list*), all on screen at once.
- **Starting a run** has three buttons. *Start a run now* opens the full panel. *Start now* and *Start your first run* quietly start a run on the companies already added. The palette's *Start a discovery run* only opens the Runs page.
- **Changing a draft** has four routes: editing by hand, *Ask for changes → Rewrite with these changes*, *Write it again* (cancels it and leaves it to the next run), and LinkedIn's *Rewrite* (writes a new one at once).
- **Retrying on one lead's page** has about twelve actions: *Retry*, *Research again*, *Find people again*, *Find email again*, *Save and retry the email step*, *Release hold*, *Start now* (in up to three places), *Check again*, *Rewrite* and more.
- **Removing a wrong person** has three overlapping paths: *Doesn't work here* (no confirmation), *Remove* (deletes, with a confirmation) and *Check who works here* (a paid check of everyone). Two different buttons are both labelled *Remove*.
- **Automatic work** has three switches in three places: the engine (Runs, admins only), *Search for new companies by itself* (Settings → Limits), and each campaign's *Pause*.
- **Filtering leads by where they are** has four controls in two vocabularies: saved views (buckets), the status ribbon, the *Status* select and the *Hold* select. *Failed leads* is not the same set as the status *Failed*.

### 4. Too many controls at once

- **The shell** keeps about 18 controls on screen at all times: 12–13 equal-weight menu links, a credits meter that repeats the credits banner, and an account menu with two sign-outs side by side.
- **Job-seeker onboarding step 3 (*What we suggest*)** has about 80–130 interactive elements in a typical state. Each field can carry up to seven kinds of control, and adding in bulk works at four levels.
- **Each person on a lead's page** can carry up to 8 buttons and 2 links.
- **Policies & privacy** opens on the full country-rules table (about 66 controls for six countries), although country rules are off by default.
- **A seller's brief** shows 14 inputs at once. *Quick add* shows 9 fields where one is enough.
- **Settings** has 8 tabs mixing workspace setup, billing, team, developer tools and the personal account. *Setup check* opens first even after setup is done.
- **The admin console's Vendors and keys** has about 100 controls on first load, and AI models are set up in three overlapping places.

### 5. Engineering and legal detail shown to customers

- **A run's page** shows the raw run id and a 9-column vendor table; Reports repeats the vendor data twice.
- **Jargon** such as *catch-all*, *cache hit* and *Blocked by cap* appears on several pages.
- **The stuck-worker banner** tells customers to run `uv run outbound worker`.
- **Mailboxes** shows DNS record tiles (MX, SPF, DKIM, DMARC), and Integrations shows the HMAC signing and `curl` documentation fully open.
- **A lead's page** shows *Your values kept* as raw JSON. The admin Audit log filters on 81 raw action codes and shows raw JSON.
- **Seller onboarding step 2** asks for five legal fields and shows a per-country footer preview with red *[missing …]* tokens. Country rules are off by default, so it usually does not apply.
- **Campaigns** shows a *Follow-up days* field whose own hint says it does nothing yet.

### 6. States that contradict or hide each other

- **The engine chip** says *Engine idle* with a green dot whenever no run is queued, even when the engine is stopped. Today then also shows a red banner and an amber callout, worded differently, saying it is stopped.
- **Only the first warning banner shows**, behind *and N more*. Read-only access, low credits and an unconfirmed profile hide one another.
- **The *Failed leads* count** includes held leads, rows waiting to be added and leads waiting for credits.
- **On the seller's lead page, cards on different sides close each other.** Every collapsible card shares one "one open at a time" group, so opening *Edit* on the right closes *Emails* on the left.

### 7. Labels that promise something else

- **The campaign gate's big *Create your campaign*** only scrolls to a form already on the page. *Save campaign* stays disabled until the description passes 20 characters, and nothing says so.
- **In the admin console, Overview's *Grant* and *Extend*** only open the customer page.
- **The seller welcome's three goal cards**, including the *Recommended* one, are never used.
- **The onboarding example draft** has an *Approve* button that looks real but cannot be pressed.
- **"Country rules are applied for you."** is usually false.
- **The tour counter disagrees with the tour.** The tour says *Seven quick stops*; its counter reads *1 of 9*.

### 8. Every button looks important, and safeguards are uneven

- **Several primary buttons at once.** A seller's person card on LinkedIn ready has three primary buttons, two of them *Copy & open LinkedIn* (pressing both opens the profile twice). On Failed leads every button is primary for a seller.
- **Onboarding steps each have two or three forward buttons**, with different labels and effects (save and move on, only move on, skip).
- **Risky changes are inconsistent.** Some take one click with no confirmation: removing a key or a model, changing roles, turning the engine back on, *Doesn't work here*. Others ask for typed text.
- **Read-only staff viewing a workspace** still see *Research again*, *Retry*, *Edit* and *Delete*, which the server refuses.

### 9. Sellers and job seekers learn different patterns for the same task

- **Review differs by kind.** A seller's Review always shows the rewrite panel, vendor provenance, the opening line, word count, reading grade and the footer under every email. A job seeker's hides most of it.
- **A lead's research tabs are named differently**: *Overview / Research / How well they fit* for a seller, *Fit / How they fit / Must-haves and signs* for a job seeker.
- **The tour remembers itself differently**: "seen" is per browser for sellers and per person for job seekers.
- **Public pages all show the seller's sales pitch**, including *Remove my data* and password reset.

### 10. Filters and choices that are lost

- **Failed leads and Triage keep their tabs and filters out of the address**, so a reload loses them and they cannot be linked to. LinkedIn ready keeps them.
- **The same filter differs between pages.** Fit runs 40–90 on Failed leads but 60–90 on LinkedIn ready, and country is a dropdown on one and a text box on the other.
- **Changing the sort quietly un-highlights the *Hot* view** on Leads, while the hot filter stays on.

### 11. Features with no screen, or hidden in the wrong place

- **Replies are stored but never shown.** There is no inbox or reply list, and no lead ever moves to *Replied*: a sent lead stays *In sequence*.
- **No customer data export**, no log of what the intake webhook received, and no alert when a mailbox needs reconnecting.
- **The bell is the only signal.** Customers get no email about drafts, hot leads or failures, and the bell has no settings.
- **Controls that do nothing.** *Follow-up days*, the automatic-sending switch and the plan allowances (shown but not enforced). Members see admin-only buttons that fail with an error.

### 12. The chat app does more than the screens say, and some of it only there

- **Only in a chat app** can a person preview an edit before saving (including how a new minimum fit score would move current leads), get a briefing grouped by cause, add up to 20 companies at once, or open a lead by its name.
- **The setup screens describe three actions; the server has seven**, including editing the profile and campaigns. The consent page says a connected app can never *Change settings*.
- **Nothing in the web app shows what a chat app changed.**
- **Only workspace admins can connect**, yet members are offered *Use Outbound from a chat app*. All the controls sit in one long card in Settings → Integrations, below the webhook.

## What the redesign should keep in mind

These follow from the problems above. They are aims, not designs.

1. **One name per thing, everywhere.** Agree a glossary first (below) and use it in the menu, buttons, notices, tour, emails and the chat-app answers.
2. **One home per job.** Each task has one place where it is done; other screens link there with the same words instead of repeating the control.
3. **One primary action per view.** Everything else is secondary or tucked away.
4. **Show what is needed now; tuck the rest behind *Details* or *More*.** Vendor tables, run ids, DNS records, signing documentation, country rules (while off), research questions and raw values belong there.
5. **One status model.** A single set of words for where a lead is (working, waiting for you, held, stopped, done), used by the badge, the lists, the filters and Today. Count only what the word says.
6. **One engine state, shown once.** A single indicator that is right in every state, and one notice when it is stopped.
7. **The same safeguards for the same risk.** Every delete, remove or role change confirms the same way; harmless actions never do.
8. **The same pattern for both kinds of workspace**, with only the words changed.
9. **Filters live in the address**, on every list.
10. **Settings grouped by who changes them**: the workspace's setup, the team, billing, developer tools and the personal account.

### A starting glossary to agree on

| Today, many names | Suggested single name |
|---|---|
| lead, company, prospect, target, candidate | **lead** (seller) / **company** (job seeker) |
| Failed leads, Needs attention, Unstick leads, `/attention`, "need a decision" | **Needs you** (and count only what needs the person) |
| brief, ideal customer, who we look for, what we look for, campaign | **who to look for** (inside a **campaign** / **job search**) |
| Emails ready, Review, drafts | **To approve** |
| Discovery run, search, run | **search** for finding companies; **run** for moving leads |
| Suppress, Do not contact, do-not-contact list | **Do not contact** |
| Retry, Research again, Find again, Start now, Check again | one **Try again** per step, saying which step |
| Stop automatic work, Pause, Suspend, Engine paused | **Stop the engine** / **Start the engine** (staff: **Suspend** for an account) |

## The full lists

The **Feature catalogue** adds up every feature. The menu also opens each area's full inventory. Each one goes screen by screen. It gives who sees the screen and how they reach it, its layout top to bottom, then every control with its exact label and what it does. After that come the notices and the loading, empty and error states, a count of controls, and the reader's notes on clutter, with evidence from the code.

- **Shell and public pages**: the frame around every page, the sidebar, menus, banners, notifications, ⌘K, the tours, and every page outside a workspace.
- **Daily work**: Today (both kinds), Emails ready / Notes ready with the proof page, Failed leads, LinkedIn ready, Hot leads, Jobs.
- **Leads**: the leads list and one lead's page, every tab and card.
- **Finding and settings**: Add leads, Runs, one run, Campaigns, Reports, Policies & privacy, Mailboxes, and every Settings tab.
- **Onboarding**: every step for a seller and for a job seeker.
- **Admin console**: every staff screen, with what only a superadmin sees.
- **Chat app (MCP)**: who may connect and how, all 27 read tools, 7 actions, 7 starters, the refusals, and each tool set against the web screens.
- **Automatic work and emails**: the worker, a lead's stages, statuses and holds, automatic discovery and approval, inbox rules, the shared directory, plans and AI credits, every way work stops, every notification and email Outbound sends, the webhook, privacy, and the command-line tools.
- **API and roles**: every route grouped by feature, which screen calls it (or none), and what each role can see and do.

## Files in this folder

| File | What it holds |
|---|---|
| `catalogue.md` | Every feature (251) and where it lives today: screens, chat app, automatic, API or command line |
| `a-shell.md` | The frame around every page, menus, banners, tours, and the public pages |
| `b-daily.md` | Today, Emails ready / Notes ready, Failed leads, LinkedIn ready, Hot leads, Jobs |
| `c-leads.md` | The leads list and one lead's page |
| `d-engine.md` | Add leads, Runs, Campaigns, Reports, Policies & privacy, Mailboxes, Settings |
| `e-onboarding.md` | Onboarding for sellers and job seekers, step by step |
| `f-admin.md` | The staff admin console |
| `g-chat.md` | The chat-app (MCP) tools, actions, starters and connecting |
| `h-auto.md` | Automatic work, stages and statuses, plans and credits, emails Outbound sends, command-line tools |
| `i-api.md` | Every API route by feature, who calls it, and what each role can do |

These files describe the app as of release `bae2055b` (5 December 2026), read from the code. They are a snapshot: regenerate them after big UI changes. Never put a real person's data in them.
