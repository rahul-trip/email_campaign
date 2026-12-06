# Outbound feature catalogue

## 1. About this catalogue

This catalogue lists every distinct feature of Outbound — what a person or the system can do, not each button — gathered from the nine inventories (a–i) in this folder, so that a redesign can give each feature one clear home. Areas run in the order a person meets them; each row says what the feature does, who has it (Seller, Job seeker, Both, Admin = workspace admin, Staff = platform staff, System = nobody presses anything), where it is seen or done on the web, which chat-app tool covers it (every tool name really starts with `outbound_`, left off here), what triggers it automatically, and where it is duplicated or confusing. Screen names are the ones the app shows (seller name first, job-seeker name after a slash); "none" means no web screen, "no" means no chat tool or no automatic trigger.

---

## 2. The catalogue

### 1. Accounts and workspaces

| Feature | What it does | Who | Web screen(s) | Chat app | Automatic | Duplicates / notes |
|---|---|---|---|---|---|---|
| Sign in | Email and password into a revocable session. | Both | Sign in | no | no | Subtitle "Use the email address your invitation was sent to." assumes an invitation; "Ask for an invitation" leaves for an outside site. |
| Reset a forgotten password | Emails a link that works once for 30 minutes, then sets a new password and signs out other devices. | Both | Forgot password; Reset password | no | no | Reset page with no token shows a button that can never enable. |
| Change password | Changes the password; other devices are signed out and chat apps disconnected. | Both | Settings › Your account | no | no | Personal setting inside workspace Settings. |
| Sign out, and sign out everywhere else | Ends this session or every other one. | Both | Account menu; Settings › Your account; Get started page; admin console top bar | no | no | "Sign out everywhere else" is in two places with the same icon as "Sign out". |
| Delete my account | Erases the account after the password; a workspace with nobody else in it is suspended. | Both | Settings › Your account | no | no | Same weight as the password form; differs from "Leave" on Team. |
| Accept an invitation | Opens an invitation, creates the account (name, password, terms tick) or signs in as the invited address. | Both | Invitation | no | no | Terms checkbox has no links to the terms. Three title variants by invitation kind. |
| Create a workspace and choose its kind | Makes a new workspace, seller ("I sell to companies") or job seeker ("I am looking for a job"); the kind can never change and sets all wording. | Both | Get started | no | no | Permanent choice asked before the person sees they may only need to join a team. |
| Ask to join a workspace with a code | Sends a join request; the page waits and opens the workspace once approved. | Both | Get started ("Ask to join"; for a job seeker behind "I have a join code") | no | no | A member of one workspace is redirected away from this page, so cannot make or join a second one. |
| Switch workspace | Moves between the workspaces a person belongs to. | Both | Workspace switcher; "Choose a workspace" page; bell notices from another workspace | `list_workspaces` (admin workspaces only) | no | Switcher shows the brand "Outbound" bold and the workspace small; no create or join item. |
| Ask for a new workspace after deletion | A person whose workspace was deleted asks staff for a new empty one. | Both | Home ("Your workspace was deleted") | no | no | Staff approve it on admin Overview. |
| Theme | System, light or dark. | Both | Account menu ("Theme … change"); ⌘K palette ("Switch theme") | no | no | Two toggles, both cycle instead of offering a choice. |

### 2. Getting started

| Feature | What it does | Who | Web screen(s) | Chat app | Automatic | Duplicates / notes |
|---|---|---|---|---|---|---|
| Welcome and end screens | Seller: a welcome with a goal choice and an example draft, and a "Your engine is ready" celebration; job seeker: "You are all set". | Both | Onboarding Welcome; Celebration; Seeker step 6 | no | no | Goal choice ("Book meetings in a new market" …) is stored but never used; example draft has a fake Approve; welcome says "Country rules are applied for you." though they are off by default. |
| Draft the company profile from the website | Reads up to a few pages of the seller's site and fills the profile form for checking. | Seller | Onboarding "What you sell" | no | no | Website asked twice (box and field). Limit five reads a day. |
| Who signs step | Name, title, what the emails ask for, and legal lines with a country footer preview. | Seller | Onboarding "Who signs" | no | no | Heavy legal block though country rules are off by default; greeting and past emails live in Settings instead. |
| Who to reach step | First campaign with titles and ideal customer, auto-suggested, then the brief drafted by itself. | Seller | Onboarding "Who to reach" | no | yes: suggestion runs once on an empty form; brief drafts once titles and ideal customer are saved | Same thing under six names (who to reach, campaign, ideal customer, brief, "This is who we will look for", "Who we look for"). |
| First leads step | "Find 10 companies now" or go to Add leads; watch the first search. | Seller | Onboarding "Your first leads" | no | no | Two callouts at once while running; three forward buttons. |
| Mailbox step | Connect a mailbox during setup (the whole Mailboxes panel). | Both | Onboarding "A mailbox" / "Connect your mailbox" | no | no | Embeds Test, Pause, Make default, Disconnect and DNS tiles where only "connect one" is needed. |
| Sources for a job seeker's profile | Upload a résumé (the one must-have), and add GitHub accounts, websites, a LinkedIn PDF or address, and other documents; add every link found in the résumé at once. | Job seeker | Onboarding "Your résumé"; Settings › Your profile ("What we read about you") | no | yes: drafts and moves to the next step when a résumé arrives | Three ways to add one found link ("Add all found", "+ Add" per card, typing it). LinkedIn address asked though "never opened". |
| What we suggest | Shows each suggested value with its source quote; the person taps what is right. | Job seeker | Onboarding "What we suggest" | no | no | 80–130 controls on one screen; four levels of "add all"; nothing saved here, then everything shown again on the next step. |
| Check and confirm | One save of the profile, the job search and the brief, after ticking "Everything here is true". | Job seeker | Onboarding "Check and confirm" | no | no | Repeats step 3 with other controls; field names change between steps. |
| Fill the profile with your own chat assistant | Copy a prompt, paste the assistant's JSON back, and the form fills for checking. | Job seeker | Onboarding "Check and confirm"; Settings › Your profile ("Use your own chat assistant") | no | no | Comes after a draft already exists and can overwrite it. |
| Setup check | The server's list of setup items with a fix button each, and the way back into onboarding. | Admin | Settings › Setup check; Today "Finish setting up" card; job-seeker Steps row; Settings guide row ("Continue setup") | `get_overview` | no | Several entry labels: "Continue setup", "Guide me through it", "Continue setup: {step}". Setup check is the default Settings tab even when done. "Save and finish later" leaves setup with no autosave. |
| Campaign / job-search gate | Blocks every page but Settings and Campaigns until a ready active campaign (seller, with three templates) or a saved job search (job seeker) exists. | Both | Campaign gate; Job-seeker gate | no | no | Hero "Create your campaign" only scrolls; templates are fixed and regional; job-seeker steps said to be "six" in one place and five elsewhere. |
| First search and "your own companies" | A job seeker starts a first search of up to 10 companies and can add one company by website. | Job seeker | Today (job seeker); Job-seeker gate | no | no | Next to a Guide button "Start a search" that only opens Discovery runs. Text sends people to "Needs attention", an old name. |

### 3. The profile and the campaign / job search (who to look for)

| Feature | What it does | Who | Web screen(s) | Chat app | Automatic | Duplicates / notes |
|---|---|---|---|---|---|---|
| Seller company profile | Company name, website, industry, where you sell, mission, value propositions, proof points, technologies, target industries, "About you". | Seller | Settings › Sender profile; Onboarding "What you sell" | `get_sender_profile`, `update_sender_profile` | no | "the writer" / "the copywriter"; "Proof points" vs "case studies". |
| Legal identity and footer preview | Legal name, postal address, registration, contact, privacy link, and a per-country footer preview. | Seller | Settings › Sender profile ("1. Legal identity", "Footer preview"); Onboarding "Who signs" | `get_sender_profile`, `update_sender_profile` | no | Shows country footers with red "[missing …]" chips even when country rules are off. Footer behaviour also in Limits and Compliance. |
| Signature | The name and title that end every email. | Seller | Settings › Sender profile ("2. Signature"); Onboarding "Who signs"; Mailboxes "Who signs" dialog | `get_sender_profile`, `update_sender_profile` | no | Entered twice: profile and per-mailbox dialog. |
| Writing style | Greeting, what the emails ask for, and up to four past emails. | Seller | Settings › Sender profile ("4. How you write"); Onboarding "Who signs" (ask only); Mailboxes "Who signs" | `get_sender_profile`, `update_sender_profile` | no | Past emails typed in four boxes here and as one `---`-separated box per mailbox. |
| Confirm the profile | Nothing is written until the profile is read and saved; saving again re-confirms. | Both | Settings › Sender profile ("Confirm and save"); Settings › Your profile ("Everything here is true"); banner "Your sender profile is not confirmed" | `update_sender_profile` | no | Two confirm patterns (button alone vs tick plus save). Banner link opens Settings without a tab for a seller. CLI `sender-profile review` too. |
| Profile file round-trip | Download an empty or current profile as JSON, fill it anywhere, upload it back. | Seller | Settings › Sender profile ("Fill it in from a file") | no (refused: `upload_sender_profile`) | no | Power-user tool placed above the form. Same idea as the job seeker's "own chat assistant" JSON. |
| Job seeker profile | You, Your work, Looking for, More, How notes sound. | Job seeker | Settings › Your profile; Onboarding steps 3–4 | `get_sender_profile`, `update_sender_profile` | no | Read-mode cards with "Change", unlike the seller's one big form. Members see only "Your profile is changed by an admin". |
| Draft the job seeker profile from sources | Writes the profile from résumé, GitHub, websites and documents. | Job seeker | Settings › Your profile ("Draft my profile" / "Draft again"); Onboarding "What we suggest" | no | yes: on résumé upload during setup | "Draft again" also means redrafting the job search on Campaigns. Sources sit below the profile though it is drafted from them. |
| Claims check | Claims about the person that the profile does not support are cut or flagged. | Job seeker | Proof page editor ("Your profile does not say this. Keep it only if it is true.") | no | yes: when notes and pages are written | Mostly invisible. |
| Campaign | Name, wanted job titles, up to 3 research questions, ideal customer, minimum fit score. | Seller | Campaigns; Campaign gate; Onboarding "Who to reach" | `list_campaigns`, `create_campaign`, `update_campaign` | no | Minimum fit set twice (slider and number). Two Save buttons per campaign (campaign and brief). |
| Suggest a campaign from the profile | A model fills empty campaign fields from the profile. | Seller | Campaigns ("Suggest from my profile"); Campaign gate; Onboarding | no | yes: once on an empty onboarding form | Different name from the brief's "Draft from the campaign". |
| Campaign templates | Three ready campaigns that fill the form. | Seller | Campaign gate ("Start from a template") | no | no | Gate only; fixed UK/Dutch examples. |
| Ideal-customer brief | Must-haves with weights, signs they may buy, rule-outs, where, kinds and size of company, keywords, listings, funding stages, UK SIC codes, example customers, founded after. | Both | Campaigns ("Who we look for"); Job search (chips with pencils, "Advanced"); Today "Active campaign"; Onboarding brief summary | `update_campaign` | no | 14 inputs open at once for a seller; "Ideal customer" and "In short" overlap. Called brief, ideal customer, who we look for, what we look for. |
| Draft the brief with AI | Writes the brief from the campaign and profile (or the job seeker's answers). | Both | Campaigns ("Draft from the campaign" / "Draft again"); Job search ("Draft it" / "Draft again") | no (refused: `redraft_brief`) | yes: in onboarding, and by the first discovery run if never drafted | |
| Brief gaps and title warnings | Says when the brief is thin or titles look wrong. | Both | Campaigns ("This brief is thin…", "Check the job titles"); Job search ("Make this clearer"); Onboarding | returned by `update_campaign`, `create_campaign` | no | |
| One active campaign: switch on or pause | Only one campaign runs; switching another on pauses the first and its leads wait. | Both | Campaigns ("Switch on", "Pause") | no (refused: `switch_campaign`) | no | Another on/off beside the engine switch and the auto-discovery checkbox, never explained together. "+ New campaign" is primary though most never need two. |
| Job search | Roles you want, titles to write to, where (14 places, Remote), company size classes, kind of company, what to avoid, notice period, overlap hours. | Job seeker | Job search; Job-seeker gate ("What are you looking for?"); Onboarding "Check and confirm" | `list_campaigns`, `update_campaign` | no | "Where to look" / "Where" / "Where you want to work" across screens. |
| Follow-up days | Business days for later follow-ups. | Seller | Campaigns ("Follow-up days") | no | no | Dead field: its hint says follow-ups arrive in a later phase. |
| Preview an edit before saving | Shows each changed field before and after, and how a new minimum fit would move current leads. | Admin | none | `update_campaign`, `create_campaign`, `update_sender_profile` with `check_only` | no | Chat only; the web saves forms with no preview. |

### 4. Finding companies (discovery, sources, adding by hand, imports, webhook)

| Feature | What it does | Who | Web screen(s) | Chat app | Automatic | Duplicates / notes |
|---|---|---|---|---|---|---|
| Add one company by hand | Website, name, known email or LinkedIn address (one is enough), plus person, title, country, priority, campaign and notes. | Both | Add leads / Add companies ("Add one company"); Today (job seeker, "A company you already have in mind") | `add_targets` (up to 20 per call) | no | Nine fields when one is enough. Three names: "Add leads", "Add company", "Add a company or upload a list". Campaign select defaults to "Default". |
| Check rows without saving | Validates what would be added, nothing saved. | Both | Add leads ("Check only, do not save") | `add_targets` with `check_only` | no | Upload uses a different pattern ("1. Preview / 2. Import"). |
| Upload a file | CSV or Excel up to 2 MB: preview, then import, with a per-row report (Pending, Needs confirmation, Accepted, Merged, Rejected). | Both | Add leads ("Upload a file") | no (refused: `upload_targets`) | no | CLI `targets import` too. |
| Confirm uncertain websites | Rows added by name whose website is below 80% sure wait for a person to confirm or correct. | Both | Add leads ("Websites to confirm"); Failed leads ("Websites to confirm" tab and section); job-seeker guide ("Confirm websites") | no | no | Three places. Tab not in the URL. |
| Same website never added twice | A repeat merges into the existing lead and its notes are kept. | System | none (shown as "Merged" in the import report) | no | yes: on every intake | |
| Intake webhook (receiving) | A CRM, form or script posts signed targets; they become manual leads. | System | none (Settings › Integrations shows only the address and secret) | no | yes: on each signed request | No log of what arrived or failed. Covered under Integrations for setup. |
| Start a run | Manual ("Only the leads I added"), discovery ("Discover new companies") or both, now. | Both | Discovery runs ("Start a run now" drawer); "Start now" after adding, importing, approving or releasing; "Start your first run"; Onboarding "Find 10 companies now"; Today job seeker "Start search" | no (refused: `start_run`, `start_discovery`) | no | Five places, different behaviour: the drawer offers the choice, "Start now"/"Start your first run" silently start a manual run, "Start a search"/"Start a run" links only open the page. |
| Run options | How many companies (10/25/50) and, for a job seeker, places to search this time only. | Both | Discovery runs drawer ("How many companies to find", "Where to look") | no | no | |
| Sources chosen for the brief | Shows which sources a run will ask, their 90-day pass rate and share, skipped sources, and an estimate of likely fits. | Both | Discovery runs drawer ("Sources it will ask"); Reports and Today ("Where good leads come from") | `get_report` (plan) | yes: sources are planned from the brief | Jargon: "pass rate", "discovery credit" beside "AI credits". |
| Discovery sources | Y Combinator directory, Companies House, Exa, web list pages, Tech.eu, open-roles web search; for job seekers also Hacker News "Who is hiring?" and company job boards. | System | Discovery runs drawer (listed); Run detail ("Where it looked") | `get_run` | yes: during discovery runs | Source names shown raw to customers. |
| Screening and candidate verdicts | Every company found is merged, judged against the brief and kept with its verdict; only fits become leads. | Both | Run detail ("Companies it found"); Onboarding "Companies found"; Today job seeker run card | `list_run_candidates` | yes: in every discovery run | Verdict words differ between seller and job seeker screens. |
| Make a lead from a candidate | Promotes a company the screening left out. | Both | Run detail ("Make a lead" / "Add company") | no | no | "Make a lead" vs "Add leads". |
| Automatic discovery | Queues a 10-company discovery run about N times a day for the active campaign, and says why it waits. | Both | Discovery runs (automatic discovery line); Today ("Discovery" card, "Next discovery in …"); Settings › Limits and budget | `get_overview` | yes: on each worker pass when due | The Discovery card has no link to Runs. "no discovery credits are left" is stale wording. |
| Pause discovery while drafts wait | Stops automatic discovery while the review queue holds N drafts (default 50). | Both | Today ("Drafts in Review {n} / {limit}"); Discovery runs line; Settings › Limits ("Stop while Review holds"); bell | `get_overview` | yes: on each pass; bell at most once a day | Staff can set the same value per customer; last save wins. Old name "Review". |
| Live run progress | Queued or running run with step, phase, credits so far and what waits for review. | Both | Discovery runs (live panel); top bar engine chip; Run detail; Onboarding callouts | `get_run` | no | "Run", "discovery run" and "search" for one thing. |
| Cancel a run | Stops a queued or running run between batches. | Both | Discovery runs (live panel "Cancel run", row "Cancel", toast action) | no | no | Three copies for one live run. |
| Run history and week figures | Recent runs with state, what each did, time and credits; five week tiles. | Both | Discovery runs ("Recent runs", stat tiles) | `list_runs` | no | Row has two links to the same run. "Held or stopped" tile vs "Failed leads". |
| Run detail | What one run was asked, step-by-step table, where it looked, leads it touched, and credits by vendor. | Both | Run detail | `get_run`, `list_run_leads`, `list_run_calls` | no | Raw run id shown; 9-column vendor table; "Could not continue" vs red "failed" column. |

### 5. Research and fit

| Feature | What it does | Who | Web screen(s) | Chat app | Automatic | Duplicates / notes |
|---|---|---|---|---|---|---|
| Company research | Reads the company's site, news, products, hiring and technology. | Both | Lead page ("Research" / "How they fit", "What we learned", "In the news"); LinkedIn ready research sections; Emails ready "What research found" | `get_lead` | yes: Research stage for every new lead | Research shown in three different layouts. |
| Research questions | Answers up to three campaign questions for every company. | Both | Lead page ("Your research questions"); Emails ready | `get_lead` | yes: in research | Asked in the onboarding essentials form though advanced. |
| Fit score with evidence | Scores 0–100 from weighted must-haves, signs and rule-outs, each with a quote and source; also why now and risks. | Both | Lead page Research card; Emails ready "Why this lead"; Failed leads "Details"; LinkedIn ready "Why it fits" | `get_lead` | yes: in research | Drawn two ways (lead page criteria vs `FitBreakdown`). "Signs they may buy" has four wordings. |
| Fit gate | Discovered leads below the campaign minimum are screened out; leads a person added skip it. | System | Lead page notice ("Fit too low for the campaign"); Leads "Screened out" view | `get_lead` | yes: after research | "fit gate" / "fit check" jargon. |
| Override and qualify | Lets a person keep a lead the gate screened out. | Both | Lead page header ("Override and qualify") | no | no | |
| Hot lead | A fit above 75: always waits for a person, listed first, flagged with a flame. | Both | Everywhere (flame chips, "Hot" view, Triage, LinkedIn "Hot only", Failed leads "Worth checking") | `triage_hot_leads`, `search_leads` | yes: when scored; bell "Hot lead" | Nine labels: hot, Hot, hot lead, Worth checking, best match, Best matches, Hot only, flame, "fit above 75" repeated on four screens. |
| Early stop on a rule-out | A discovered lead whose own site meets a rule-out stops after the site read. | System | none | no | yes: in research | Invisible except as "Screened out". |
| Research again | Sends a lead back to New; research, people, address and writing run afresh; a waiting draft is cancelled. | Both | Lead page ("Research again") | no | no | One of about 12 retry-like actions on the lead page. |
| Country and company type | Works out the country and, for UK, whether the company is incorporated. | System | Lead page header and status strip ("company type: …") | `get_lead` | yes: in research | Company type shown to sellers even with country rules off. |
| Fit-score spread | Histogram of the active campaign's scores against the minimum. | Both | Today ("Active campaign" section, "Fit scores … keep at {min}+") | `get_report` (fit) | no | |

### 6. People and email addresses (finders, verification, directory)

| Feature | What it does | Who | Web screen(s) | Chat app | Automatic | Duplicates / notes |
|---|---|---|---|---|---|---|
| Find and rank people | Finds people on the site and ranks them by the campaign's titles; the first usable one is written to. | Both | Lead page ("People and addresses"; People tab for job seekers) | `get_lead` | yes: Contacts stage | |
| Confirm who works here | Confirm a person, set one aside ("Doesn't work here"), or check everyone with one paid search ("Check who works here"). | Both | Lead page People card | no | no | Three ways to remove a wrong match, plus "Remove". "Confirm they work here" / "They do work here" for one action. |
| Find more people by role | Searches one company, or the first 20 leads on the list, for chosen roles; adds them, finds addresses, writes LinkedIn messages, or both. | Both | Lead page ("Find more people" / "Find people again"); Leads list header ("Find more people (20)") | no (refused: `find_more_people`) | no | Bulk scope depends on the current sort, with no row selection. |
| Add a person by hand | Name, title, work email and optional consent; tried first when writing. | Both | Lead page ("Add a person"); hold panel link "Add a person with consent" | no | no | On a job seeker's page it is on the People tab, which the hold link must switch to. |
| Edit a person | Name, title, a new work email (old kept as history), LinkedIn address; can retry the email step. | Both | Lead page ("Edit", "Save and retry the email step") | no (refused: `edit_lead`) | no | No Cancel; press Edit again to close. |
| Record consent | Basis and evidence kept with the person. | Both | Lead page ("Record consent"); Add a person | no | no | |
| Write to this person instead | Puts another person first; a waiting draft is cancelled and the address step reruns. | Both | Lead page | no | no | |
| Remove a person | Deletes a wrong match with their addresses and consents (no suppression). | Both | Lead page ("Remove") | no | no | A second "Remove" on the same row removes only the LinkedIn address, with no confirm. |
| Find a LinkedIn profile | One search for a person's profile; remove a wrong one. | Both | Lead page ("Find LinkedIn", "Remove") | no | no | |
| Address-finding waterfall | Tries a given address, one on the site, the learned pattern, common formats, the shared directory, then paid finders; every candidate is verified. | System | Lead page ("Vendor and model calls"); Journey | `get_lead_activity` | yes: Email stage | Vendor names shown raw. |
| Address verification and catch-all checking | Each address is proven or not; a server that accepts every address is checked over 1–3 days. | System | Status chips on Review, Leads, lead page; Failed leads holds | `get_lead` | yes: Email stage; poller every 6 h | "Catch-all resolving/unverified/resolved" jargon; job seekers get plain words ("Address being checked", "Proven"). |
| Find email again | Searches again for one person, or for every lead whose address could not be proven. | Both | Lead page ("Find email again" / "Find address again"); Failed leads ("Find again for all") | no (refused: `find_email_again`) | no | |
| Skip the check | Write to an address without proof, with a reason kept; approval asks to confirm. | Both | Lead page People card and Journey ("Skip the check", "Check it again"); Emails ready warning | no | no | Shown in two places on one lead. |
| Shared verified directory | Addresses other customers already verified are used first, free; runs feed it and it is cleaned every 15 minutes. | System | Lead page ("Shared directory") | `get_lead` | yes: first finder; folding every 15 min | Contributors are never shown. |
| Report a wrong directory detail | Flags an address, employment, title, LinkedIn, name or country; it stops being served until staff decide. | Both | Lead page ("Report wrong detail") | no | no | |
| Skip the directory | Find with paid vendors instead, for one lead or one run (plan feature). | Both | Lead page Shared directory checkbox; Discovery runs drawer toggle | no | no | |
| Calls made for a lead | Every vendor and model call, what it asked, the result and credits. | Both | Lead page ("Vendor and model calls"); Journey stage panels | `get_lead_activity` | no | Shown twice per lead; "Cache hit, free", "Blocked by cap". |
| Your values kept | When the engine finds a different value for a field a person set, it keeps theirs and records its own. | Both | Lead page ("Your values kept"); status strip "Set by you, kept as you set it" | no | yes: whenever research disagrees | Shows raw JSON. |
| Address settings | "Only send to proven addresses" and "Try common address formats first". | Admin | Settings › Limits and budget | `get_workspace_settings` | no | Jargon hints ("finder", "verifier", "first.last@"). |

### 7. Writing (emails, notes, LinkedIn messages, proof page)

| Feature | What it does | Who | Web screen(s) | Chat app | Automatic | Duplicates / notes |
|---|---|---|---|---|---|---|
| First email or note | Writes the first email (50–90 words) or note (50–125), opening with real news when there is some. | Both | Emails ready / Notes ready; Lead page ("Emails" / "Notes") | `get_draft` | yes: Copy stage | "Notes" also means research notes and plan notes for a job seeker. |
| Writing checks | 15 rules (length, subject, reading grade, links, invented facts …); a failing draft is flagged. | Both | Emails ready ("Checks"); Reports ("Flagged by the checks") | `get_draft` | yes: on every draft | All 15 rules printed even when all pass. |
| Writing settings | Shortest and longest first email and how many earlier edits the writer learns from. | Admin | Settings › Limits and budget | `get_workspace_settings` | no | Mixed into one card with money and discovery settings. |
| Footer or way to say no | Adds the legal footer (seller) or a line to opt out (job seeker); an edit that removes it is refused. | Both | Settings › Limits ("Add a footer to every email"); Emails ready note; Policies and privacy country footers | `get_workspace_settings` | yes: on every draft | Spread over three screens. |
| LinkedIn messages | A connection note (200 characters) and a first message for each confirmed decision-maker with a profile, even without an email. | Both | LinkedIn ready; Lead page ("LinkedIn"); Today ("LinkedIn ready: hot leads to message") | `list_linkedin_messages` | yes: Contacts stage, up to 3 people | |
| Change a LinkedIn message | Edit it by hand, "Rewrite" it at once, or "Write LinkedIn message" for an unwritten person. | Both | LinkedIn ready; Lead page | no (refused: `edit_linkedin_message`) | no | "Rewrite" writes now; "Write it again" on Review queues for the next run. |
| Proof-of-work page | A public page per company, written beside each note, showing the person's work against what the company builds. | Job seeker | Notes ready ("Your page"); Lead page ("Your proof-of-work page") | `get_draft` (read only) | yes: Copy stage | Page shown three times on Review (inline, Preview, editor). |
| Edit and preview a proof page | Edit every part for one company, preview it, and go back to the engine's version. | Job seeker | Proof page editor ("Edit your page for {company}"); "Preview" sheet | no | no | Ten part types and eight "Add …" phrasings. |
| Take a page down | Stops a published page for good. | Job seeker | Lead page ("Take it down…") | no | no | Staff can also take one down. |
| Page views | How often a published page was opened. | Job seeker | Lead page ("{n} views") | no | no | Mail scanners inflate it. |
| Signer per mailbox | Name, title, greeting and voice for drafts from one mailbox. | Both | Settings › Mailboxes ("Who signs") | no | no | Duplicates the profile's signature and style. |

### 8. Review and approval

| Feature | What it does | Who | Web screen(s) | Chat app | Automatic | Duplicates / notes |
|---|---|---|---|---|---|---|
| Review queue | Every written email or note, hot first, with "i of n", J/K keys and a reviewed-today count and streak. | Both | Emails ready / Notes ready; Today (best three, "Reviewed today", streak) | `list_review_queue`, `get_draft` | no | Size stated five times (subtitle, chip, "i of n", queue label, sidebar badge). |
| Approve | Approves; within 15 minutes it is saved as a draft in the mailbox (nothing is sent). | Both | Emails ready ("Approve", "Approve with my edit", Ctrl+Enter) | no (refused: `approve_email`) | no | Read-only viewers still see Approve. |
| Approve from Today | Approves a draft after seeing two lines of it. | Seller | Today hero ("Approve") | no | no | Second approval path with fewer safety cues. |
| Edit by hand | Edit the text, see a word diff, undo. | Both | Emails ready ("Undo my edits", "Your changes") | no (refused: `edit_email`) | no | |
| Ask for changes | AI rewrites the draft from instructions and suggestion chips; nothing saved until approved. | Both | Emails ready ("Ask for changes", "Rewrite with these changes"; job seeker behind "Change it") | no | no | Always open for sellers, hidden for job seekers. |
| Write it again | Cancels this draft; the next run writes a new one. | Both | Emails ready ("Write it again") | no | no | Sounds like LinkedIn's "Rewrite", which writes at once. |
| Reject | Ends work on the company, with a reason. | Both | Emails ready ("Reject…") | no (refused: `reject_email`) | no | |
| Acknowledge warnings | Ticks to approve a flagged draft or one relying on skipped checks. | Both | Emails ready | no | no | |
| Context for a draft | Why this lead, what research found, checks, and the history of the draft. | Both | Emails ready (context sections) | `get_draft` | no | Provenance line names vendors; lots of meta text above the email. |
| Approving publishes the page | For a job seeker, approval makes the proof page public; the page must be seen first; links to a removed page can be put back or taken out. | Job seeker | Notes ready ("See the page first", "Put the address back", "Take the address out") | no | no | Approve disabled with the reason only in a small hint line. |
| Automatic approval of cold drafts | Approves sellers' drafts for fit 75 or lower (never hot, flagged, skipped-check or job seekers' notes). | Seller | Settings › Limits ("Approve cold leads' emails automatically"); bell ("cold drafts approved automatically") | `get_workspace_settings` | yes: worker pass, off by default | Bell says "saved to your mailbox" even with no mailbox. |
| Save approved drafts now | Starts a run so approved drafts reach the mailbox without waiting. | Both | Emails ready empty state ("Start now") | no | no | One of five "start a run" places. |

### 9. Sending, mailboxes and replies

| Feature | What it does | Who | Web screen(s) | Chat app | Automatic | Duplicates / notes |
|---|---|---|---|---|---|---|
| Connect Microsoft 365 or Google | Sign in to the mailbox provider; returns to Outbound. | Both | Settings › Mailboxes; Onboarding mailbox step; Mailbox OAuth return page | no (refused: `connect_mailbox`) | no | |
| Connect any IMAP mailbox | Server, port, user and app password, tested before saving. | Both | Settings › Mailboxes ("Connect an IMAP mailbox") | no | no | |
| Manage a mailbox | Test it, pause or resume it, make it the default, disconnect it. | Both (members their own; default for admins) | Settings › Mailboxes; Onboarding mailbox step | no | no | Five or six buttons per mailbox at once. |
| Mailbox list and status | Each mailbox's provider, status (Working, Paused, Problem, Connect again), last check and signer. | Both | Settings › Mailboxes | `list_mailboxes` | no | Subtitle mentions "the campaign's mailbox", which no screen lets you choose. |
| DNS check | Checks MX, SPF, DKIM and DMARC for the sending domain. | Both | Settings › Mailboxes ("Check DNS") | no | no | Raw record detail to non-technical users. |
| Keep sign-ins fresh | Refreshes Microsoft and Google tokens; a revoked grant marks the mailbox "Connect again". | System | Settings › Mailboxes (status, reconnect callout) | `list_mailboxes` | yes: every worker pass, even when the engine is stopped | Customers get no email or bell when a mailbox needs reconnecting. |
| Save approved emails as drafts | Re-checks every safety rule, then saves the email as a draft in the right mailbox; never sends. | System | Lead page status "In sequence" / "Draft in your mailbox"; Emails ready hints | `get_lead` | yes: Deliver stage when a mailbox exists | A mailbox error defers by an hour and leaves the lead Approved. |
| Sent sync | Notices when a draft was sent from the mailbox and keeps what went out and how much it was edited. | System | none (seen only as a message state and Reports figures) | no | yes: every worker pass | Feeds "sent unedited". |
| Opt-outs and hard bounces | Reads inboxes by rules: an opt-out suppresses the person and deletes their drafts; a hard bounce invalidates the address and moves to the next person. | System | none (results on Policies and privacy › Do not contact and lead Activity) | no | yes: every worker pass, even when the engine is stopped | |
| Replies | Replies are matched to emails and stored. | System | none | no | yes: inbox pass | No screen shows replies; "Replied" status is never set. |
| Automatic sending | Sending without a person pressing Send. | Seller | Settings › Limits (info line "cannot be switched on until the sending phase"); admin feature switch | no (refused: `send_email`) | no | Not built. |

### 10. Follow-up and outcomes

| Feature | What it does | Who | Web screen(s) | Chat app | Automatic | Duplicates / notes |
|---|---|---|---|---|---|---|
| Your plan for a lead | A next step (approve, LinkedIn, add a person, retry, wait, skip), a note and an optional date; the engine ignores it. | Both | Lead page ("Your plan"); Leads ("Plan" column chip and filter); Failed leads row chip | `set_lead_plan`, `get_lead` | no | Chat's `add_note` and `reminder` refusals still say no such thing exists. |
| Plans due | Leads whose plan date has come. | Both | Today ("Plans due"); Leads (`plan=due`, "Plan due now") | `search_leads` (`plan_due`) | no | |
| Mark a LinkedIn message sent | Records that the person sent it; the email to that lead waits (a waiting draft is withdrawn). | Both | LinkedIn ready ("Mark sent on LinkedIn"); Lead page | `mark_linkedin_sent` (also a button on the chat card) | no | |
| Skip a LinkedIn message | Skip or use again. | Both | LinkedIn ready; Lead page ("Skip", "Use it again") | no (refused: `skip_linkedin_message`) | no | |
| Release the LinkedIn hold | Lets the email be written after a LinkedIn message. | Both | Lead page hold panel ("Release hold"); Failed leads ("Release all") | no | no | No per-row release on Failed leads. |
| What came of it | Replied, Interview, Not hiring in my country, No; the engine never reads it. | Job seeker | Lead page ("What came of it?"); Reports ("What came of it"); Leads (outcome filter and chip) | no | no | |
| Hot leads: what to do | Every lead above fit 75 with one next action and a link to where it is done. | Both | Hot leads: what to do / Best matches: what to do | `triage_hot_leads` | no | Duplicates Emails ready, LinkedIn ready and Failed leads; "Send the LinkedIn message" opens the lead page, not LinkedIn ready; every button says "Open". |
| Follow-up emails | Later touches after the first email. | Seller | Campaigns ("Follow-up days"); admin feature "Follow-ups (not built yet)" | no | no | Not built. |

### 11. Jobs and open roles (job seekers)

| Feature | What it does | Who | Web screen(s) | Chat app | Automatic | Duplicates / notes |
|---|---|---|---|---|---|---|
| Read open roles | Reads each company's Ashby, Greenhouse, Lever, Workable or Keka board or careers page, and marks roles close to the wanted roles. | Job seeker | Jobs; Lead page ("Open roles", "Check again") | no | yes: during research | "Close match" vs "best match" are different ideas with similar words. |
| Jobs page | Every open role, close matches first, with search, Close/Related filter, "Apply" when no contact exists, and Y Combinator "Work at a Startup" links. | Job seeker | Jobs | no | no | Sits under "Companies" in the sidebar, not "Work". No chat tool. |
| Matching roles filter | Shows only companies with a matching role. | Job seeker | Leads ("Matching roles"); company row chip "{n} matching roles" | no | no | |
| Open role in a note | Names the best open role beside the note. | Job seeker | Notes ready ("Open role: …") | no | yes: when writing | |

### 12. Reports and activity

| Feature | What it does | Who | Web screen(s) | Chat app | Automatic | Duplicates / notes |
|---|---|---|---|---|---|---|
| Today | Home page: what is ready, the best drafts, hot leads, week figures, then folding sections. | Both | Today (seller layout; calmer job-seeker layout with "More") | `get_briefing`, `get_overview` | no | Repeats Emails ready, LinkedIn ready, Failed leads, Reports and the bell; failures shown four times. Chat answers it in one call. |
| Behind the scenes | How many companies were looked at, reached you, are being worked on, failed or were screened out. | Both | Today ("Behind the scenes") | `get_overview` | no | Open by default although least useful. |
| Week and quality figures | Emails approved this week, approved without edits (target 80%), new leads; flagged %, catch-all %, companies. | Both | Today (KPI cards); Reports ("Quality, since the start") | `get_report` | no | KPI cards look clickable and are not; "target 80%" is an internal gate. |
| Writing quality | First-try drafts and drafts that needed a tick, last 30 days. | Both | Reports ("Writing quality") | no | no | Overlaps "Flagged by the checks" with another period and name. |
| AI credits spent | Totals, per company, cache reuse, and by vendor as bars and as a table. | Both | Reports | `get_report` (cost) | no | Same numbers twice (bars and table) and a third time on Run detail. |
| Where leads are held | Hold reasons with counts. | Both | Reports | no | no | Seller hint "a Companies House key would help" is a staff matter. |
| Funnel from found to draft | Companies named, read, became leads, where they are now, vendors that failed. | Both | Reports | `get_report` (funnel) | no | |
| Where good leads come from | Each source's named, became leads, passed the fit check. | Both | Reports; Today; Discovery runs drawer | `get_report` (sources) | no | Fixed 90 days while the page selector says otherwise. |
| Leads list | Every company, 25 a page, with saved views, a stage ribbon, status, hold, source, fit, plan, outcome and country filters, and sort. | Both | Leads / Companies | `search_leads` | no | Four overlapping "where is it" filters (views, ribbon, status, hold); unlabelled ribbon; sort twice; Journey link on every row. |
| Lead page | Everything about one company: research, emails, people, LinkedIn, directory, calls, country rule, edit, notes, danger zone. | Both | Lead page (seller: Overview, Journey, Activity; job seeker: Fit, People, Activity) | `get_lead` (accepts a name or website) | no | About 45 routes; cards share one "one open at a time" group across columns and tabs. |
| Edit a lead | Name, country, priority, campaign; kept as the person's. | Both | Lead page ("Edit this lead" / "Edit this company") | no (refused: `edit_lead`) | no | Priority and country also in the header. |
| Research notes | Notes given at intake or found by research. | Both | Lead page ("Notes" / "Also known"); Emails ready "Your note" | `get_lead` | no | "Notes" means written messages for a job seeker. |
| Lead activity | Day-grouped timeline of what happened, by whom. | Both | Lead page ("Activity" card and tab) | `get_lead_activity` (repeats folded) | no | Seller's Activity tab shows one collapsed card. |
| Lead journey | Eight stages with state, credits, holds and what happens next. | Both | Lead page ("Journey" tab, header button, list row link) | `get_lead_activity` | no | Three ways in for a seller, hidden tab for a job seeker; repeats Skip the check, the country-rule form and the calls table. Stage names differ from status names. |
| Report period | 7 days to 1 year for credits, funnel and vendors. | Both | Reports | `get_report` (`days`) | no | Other cards use fixed periods. |

### 13. Notifications and emails Outbound sends

| Feature | What it does | Who | Web screen(s) | Chat app | Automatic | Duplicates / notes |
|---|---|---|---|---|---|---|
| Bell | Notices from every workspace, newest first, kept 90 days. | Both | Bell panel; Today ("What happened") | `list_notifications` | no | Mixes workspaces; a click can switch workspace with a full reload; no loading or error state. |
| Mark notices read | One by clicking, or "Mark all read". | Both | Bell | no | no | |
| Engine news notices | Drafts ready, hot lead, leads need you, cold drafts auto-approved, run finished (person-started only), run failed, discovery paused. | Both | Bell | `list_notifications` | yes: after runs and passes | Customers are never emailed about these. |
| Account notices | Credits at 80% and 100%, access ending or ended. | Admin | Bell; banners | `list_notifications` | yes: notice pass every 15 min | |
| Join notices | Someone asks to join; you were accepted or not. | Both | Bell | no | yes: on join requests | |
| Workspace banners | Announcement, read-only, access ending, engine stopped, credits, stuck run, country rules off, profile not confirmed. | Both | Every workspace page (banner stack) | no | yes: from workspace state | Only the first shows; the rest hide behind "and N more". |
| Engine chip | Idle, queued, running or waiting for a worker. | Both | Top bar | no | no | Says "Engine idle" in green while the engine is stopped. |
| Toasts | Short confirmations after actions. | Both | Every page | no | no | |
| Account emails | Invitations (workspace, platform, job-seeker workspace ready, new workspace ready), password reset and changed, account deleted. | Both | none (email; links into Invitation, Reset password) | no | yes: on the triggering action | |
| Credit and access emails | Credits running low or out, credits added, access ending or ended. | Admin | none (email) | no | yes: notice pass, once per period | Action link "View plan and usage" goes to `/`, not the plan page. |
| Data removal email | Confirms a public "remove my data" request; works once for a day. | Anyone | none (email; link to Remove my data) | no | yes: on request | |
| Staff alerts | Crashes, refused or out-of-credit keys, paused vendors, credit requests, customers with nobody left. | Staff | Bell (staff); admin console | no | yes: platform jobs; crashes once an hour | Crash alerts are bell only, the rest also email. |

### 14. Policies, privacy and suppression

| Feature | What it does | Who | Web screen(s) | Chat app | Automatic | Duplicates / notes |
|---|---|---|---|---|---|---|
| Country rules | Per country: allow, allow with footer, consent required or block, incorporated-only, address sources, footer template, reviewer and version; add or remove countries. | Admin | Policies and privacy › Country rules | `get_workspace_settings` | no | About 66 controls shown open for sellers even though rules are off by default; folded only for job seekers. "Policies & privacy" vs "Policies and privacy". |
| Switch country rules off or on | The workspace's own switch, which counts only when staff have the rules on. | Admin | Policies and privacy ("Switch country rules off…", "Switch country rules back on"); banner when off | `get_workspace_settings` | no | Three switches combine (platform, staff per customer, workspace). |
| Release leads the rules no longer hold | Lets held leads go on after a rule change. | Admin | Policies and privacy | no | no | |
| Release a country hold on one lead | Use the suggested country, release, or choose where to resume. | Both | Lead page hold panel ("Use {code} and release", "Release hold", "Resume at"); Failed leads rows | no | no | |
| Skip the country rule for one lead | From a chosen step onward, with a reason. | Admin | Lead page ("Country rule" card); Journey | no | no | Shown twice per lead; shown to members, who are refused. |
| Do-not-contact list | Addresses and domains never added or contacted, kept as one-way fingerprints, never removable; opt-outs added by themselves. | Both | Policies and privacy › Do not contact | `list_suppressions` | yes: opt-outs and bounces add to it | Empty state says the form is "above" when it is beside. "Fingerprint" column means nothing to people. |
| Suppress a person or a company | Never contact this person or anyone at this domain; unsent emails cancelled, drafts deleted. | Both | Lead page (person "Suppress" / "Do not contact"; Danger zone "Suppress this domain"); Policies and privacy ("Add to the list") | no (refused: `suppress_address`) | no | Four routes and several labels for one idea. |
| Forget a person | Erases what identifies someone who asked, suppresses the address, deletes drafts. | Admin | Policies and privacy › Forget a person | no | no | CLI `forget` too. Shown to members, who are refused. |
| Delete a lead | Removes a lead never emailed, with its people, emails and history; optionally suppress the domain. | Admin | Lead page ("Danger zone", typed confirm) | no (refused: `delete_lead`) | no | CLI `delete-lead`. Shown to members and viewers. |
| Remove my data | Anyone in the shared directory asks by email to be removed and blocked. | Anyone | Remove my data (public) | no | no | Shows the seller sales pitch beside it; no way back. |
| Proof-page privacy | Explains what a public page shows, when it goes live and how to take it down. | Job seeker | Policies and privacy ("Your proof-of-work pages") | no | no | |
| Safety re-checks | The do-not-contact list, access, credits, country rule and budget are checked again before every step and right before a draft. | System | none | no | yes: before every stage | |
| Share typed addresses with the directory | Whether addresses a person typed are shared. | System | none | no | no | Setting with no screen; default off. |
| Data export | Download your leads, people or emails. | Admin | none | no (refused: `export_leads`) | no | Does not exist; the permission exists but nothing uses it. Only the profile JSON downloads. |

### 15. Plans, AI credits and limits

| Feature | What it does | Who | Web screen(s) | Chat app | Automatic | Duplicates / notes |
|---|---|---|---|---|---|---|
| AI credit balance | Monthly allowance, extra given, used, left, renew date, and credits used per lead. | Both | Sidebar credits meter; Settings › Plan and usage; Leads ("AI credits" column); Journey tile; Run detail | `get_usage` | no | Meter and the 80% banner say the same with different words. |
| Price per lead | 4 credits when researched, 6 more when reached; nothing for screened-out companies; where credits went. | Both | Settings › Plan and usage; Run detail | `get_usage` | yes: charged per lead | Explanation repeated almost word for word in two places; "Earlier per-call charges" legacy row. |
| Ask for more AI credits | Sends a request with an amount and a note to staff. | Both | Settings › Plan and usage | no (refused: `change_plan`) | no | The customer hears nothing back but "Sent". |
| Waiting for AI credits | Leads and added rows pause where they are and continue when credits return, or on "Resume". | Both | Failed leads ("Waiting for AI credits" tab, "Resume all now"); Add leads callout ("Resume"); Settings › Plan and usage; Discovery runs chip; admin Customer | `get_usage` | yes: resumes on the next pass when credits return | Listed on four screens; counted inside "Failed leads" though nothing failed. |
| Budget per lead | The most credits one lead may use; blank no limit, 0 no paid calls. | Admin | Settings › Limits and budget | `get_workspace_settings` | no | A running worker reads it only at start. |
| Plan allowances | People, mailboxes and active campaigns on the plan. | Both | Settings › Plan and usage ("Also in your plan") | `get_usage` | no | Shown but not enforced (except one active campaign for everyone). |
| Extra credits given | Grants from staff with amount, dates and note. | Both | Settings › Plan and usage | `get_usage` | no | |
| Access end date | After it passes the workspace is read-only: nothing added or run. | Both | Banners; Settings › Plan and usage | `get_usage` | yes: worker stops; emails and bell | |

### 16. Team and roles

| Feature | What it does | Who | Web screen(s) | Chat app | Automatic | Duplicates / notes |
|---|---|---|---|---|---|---|
| Invite someone | Email and role; the link works once for 7 days; send again or withdraw. | Admin | Settings › Team ("Invite someone", "Waiting to join") | no (refused: `manage_team`) | no | Withdraw has no confirm. |
| Join code | A code people use to ask to join; copy it or make a new one. | Admin | Settings › Team ("Join requests") | no | no | Sits above Members even when nobody waits. |
| Join requests | Approve with a role, or reject. | Admin | Settings › Team; bell | no | no | |
| Members | List with last sign-in; change role at once; remove; leave. | Both (changes: Admin) | Settings › Team ("Members") | `get_team` (without the join code) | no | Role changes with no confirm while Remove asks. Staff can do the same on admin Customer. |
| Workspace roles | Admin (everything) and member (daily work); the server refuses what a role may not do. | Both | Across the app | no | no | The UI hides only some admin-only controls; members see Save on Profile, Limits, country rules, Forget and Delete, and get 403. Sidebar never adapts to role. |
| Superadmin read-only view | A superadmin opens any workspace to read, audited, while the platform allows it. | Staff | Viewing banner ("Superadmin view of {name}, read-only", "Exit"); "view only" in the switcher | no | no | Emails ready still shows Approve and Reject to viewers. |

### 17. Integrations (chat apps, tokens, webhook)

| Feature | What it does | Who | Web screen(s) | Chat app | Automatic | Duplicates / notes |
|---|---|---|---|---|---|---|
| Connect a chat app | Step-by-step guide for Claude, ChatGPT, Gemini, Claude Code, Gemini CLI, Cursor, VS Code or other, with copy and install buttons. | Admin | Settings › Integrations ("Chat apps (MCP)"); Today nudge ("Connect a chat app", "Ask about your companies from a chat app"); account menu | no | no | Three labels for the entry; nudge gone for good once dismissed; members are pointed at it but cannot connect. |
| Approve a chat app | Consent page naming the app, the workspaces it reaches, and "Read and act" or "Read only". | Admin | Connect {app}? (`/connect`) | no | no | Lists three actions and says it can never "Change settings"; the server has seven actions including profile and campaign edits. |
| Check the connection | Waits for the app's first call and shows sample questions. | Admin | Settings › Integrations ("I've added it: check the connection") | no | no | |
| Connected apps | Name, read only or act, connected and last used; disconnect. | Admin | Settings › Integrations | `get_integrations` | no | |
| Personal tokens | Make a token (name, lifetime, read only), shown once; revoke. | Admin | Settings › Integrations | `get_integrations` | no | "Ends in" means the last four characters. |
| Help page for chat apps | Public page with what it does, the guide, example questions and starters. | Anyone | Use Outbound from your chat app (`/help/chat-apps`) | no | no | Names six starters; there are seven. |
| Ask about the workspace from a chat app | 27 read tools: overview, leads, drafts, runs, reports, usage, settings, team, notices; concise answers with suggested next questions. | Admin | none | `get_overview`, `search_leads`, `get_lead` … (27) | no | Admins only; members and staff cannot use it. |
| Starters | Seven ready requests (daily briefing, what's waiting, why did this lead stop, hottest leads, LinkedIn to send, weekly report, update my pitch). | Admin | none | MCP prompts | no | |
| Chat guide | The model-facing guide to Outbound. | Admin | none | `get_guide` | no | |
| Cards in the chat | Eleven tools also render a card; the LinkedIn card's "Mark sent" button changes data. | Admin | none | `app.html` card | no | |
| Refusals with a link | Says why something is web-only and links to the screen. | Admin | none | `web_app_only` | no | Some answers are out of date (notes, reminders). |
| One connection, every admin workspace | A sign-in reaches every workspace the person administers. | Admin | none | all tools (`workspace` argument) | no | The web shows one workspace at a time. |
| Briefing grouped by reason | Every lead needing a decision grouped by shared cause with the next step. | Admin | none | `get_briefing` | no | Failed leads groups by step instead. |
| Find a lead by name or website | Opens a lead without searching and clicking. | Admin | none | `get_lead`, `get_lead_activity`, `set_lead_plan` | no | Web needs ⌘K and a click. |
| Add many companies in one message | Up to 20 companies at once. | Admin | none | `add_targets` | no | Web has one-at-a-time or a file. |
| Who did what from a chat | Chat actions run as the person. | Admin | none | no | no | No screen tells a teammate a change came from a chat app. |
| Intake webhook setup | Turn it on, make a new secret (shown once), read the signing rules, body fields and a curl example. | Admin | Settings › Integrations ("Intake webhook", "Request body", "Example") | `get_integrations` | no | Developer documentation open in customer settings. Calls companies "targets". |

### 18. Engine and automation

| Feature | What it does | Who | Web screen(s) | Chat app | Automatic | Duplicates / notes |
|---|---|---|---|---|---|---|
| Stop or start the engine | A workspace admin stops all automatic work (research, writing, retries, discovery); runs started by hand still run; mailbox upkeep continues. | Admin | Discovery runs ("Stop the engine" / "Start the engine"); callout "The engine is stopped" on Today and Discovery runs | `get_overview` (read); no (refused: `start_or_stop_engine`) | no | Callout names Discovery runs without linking; staff pause shows a different banner; chip still says idle. |
| Worker passes | Every 15 minutes per workspace (retries, catch-all answers, Sent sync, inbox, token refresh, auto-approve, then the pipeline) and a 2-minute check for due leads. | System | Discovery runs (appear as "sync" runs) | no | yes: always | Empty passes are hidden; no screen explains the jobs. |
| Automatic retries | Failed steps retry with growing waits (5 tries for errors, 3 for no person or address; vendor limits wait without counting). | System | Failed leads ("automatic retry at {time}", "Try {x} of {max}") | `get_lead_activity` | yes | |
| Retry now | Retry one lead, every lead stopped at a step, or every stopped lead. | Both | Lead page ("Retry"); Failed leads ("Retry now", "Retry all ({n})", "Retry every stopped lead ({n})") | `retry_lead` | no | Three levels with near-identical labels; overlaps "Find people again" and "Find email again". |
| Holds | A lead waits for a person: country unknown, company type unknown, consent required, address being checked, address not proven, messaged on LinkedIn, needs you. | Both | Failed leads ("On hold"); Lead page hold panel; Leads hold filter; Today "Failed leads" section | `search_leads` (hold), `get_briefing` | yes: set by stages | Hold labels are jargon for sellers ("Catch-all unverified"); two holds have no per-row fix. |
| Failed leads page | Everything that stopped and needs a person: stopped steps, holds, websites to confirm, credit waits; tabs, filters and bulk actions. | Both | Failed leads / Failed companies | `get_briefing`, `search_leads` (`bucket=decision`) | no | Most of it is not failures; split three ways (tabs, sections, filter); tabs and filters not in the URL; every button primary for sellers. Called "need a decision", "to decide", "Needs attention", "Held or stopped". |
| Automatic discovery settings | On or off, searches a day (1–6), stop while N drafts wait. | Admin | Settings › Limits and budget | `get_workspace_settings` | no | A second on/off for discovery besides the engine switch. |
| Stuck-run warning | Says when a queued run has not been picked up for 45 seconds. | Both | Banner; Discovery runs ("Nothing is picking up queued runs") | no | yes | Tells customers to run `uv run outbound worker`; also fires for paused workspaces, where it is wrong. |
| Paused campaign holds its leads | Leads of a paused campaign wait where they are. | Both | Lead page notice ("Its campaign … is paused"); Campaigns | no | yes | |
| Worker self-care | Runs with no heartbeat for 30 minutes are failed; a broken mailbox defers drafts by an hour; mailbox upkeep runs while stopped. | System | none (seen as failed runs and Activity lines) | no | yes | |

### 19. Staff administration

| Feature | What it does | Who | Web screen(s) | Chat app | Automatic | Duplicates / notes |
|---|---|---|---|---|---|---|
| Platform overview | Active customers, leads, drafts, credits, platform cost, customers waiting for credits; writing quality for all customers; recent admin activity. | Staff | Admin Overview | no | no | |
| Worker health | Last report, workspaces worked on, runs waiting, late passes. | Staff | Admin Overview ("Worker") | no | yes: heartbeat every minute | Points to a runbook by name. |
| Needs attention | Credit requests, access ending, mailbox problems, customers waiting to be deleted. | Staff | Admin Overview ("Needs attention") | no | no | "Grant" and "Extend" only open the customer page. |
| New-workspace requests | Make a new empty workspace (name, kind) or dismiss. | Staff | Admin Overview ("Asked for a new workspace") | no | no | |
| Customers | List with plan, access, kind, near-limit, waiting-for-credits and mailbox filters; invite a customer. | Staff | Admin Customers | no | no | Filters not in the URL. |
| Customer overview | Getting-started stage and figures, a copyable WhatsApp check-in message, this period, waiting work ("Resume all now"), totals. | Staff | Admin Customer › Overview | no | no | |
| Grant AI credits | Add credits for a period; revoke a grant; dismiss a credit request. | Staff | Admin Customer (header "Grant AI credits"; Limits and credits › History "Revoke"; request callout "Dismiss without granting") | no | no | Revoke has no confirm. |
| Extend access | Add days or set a date; reopens a read-only workspace. | Staff | Admin Customer ("Extend access") | no | no | |
| Plan and overrides | Change a customer's plan; override monthly credits, people, mailboxes, campaigns, leads per run, max budget per lead, with an end date; undo. | Staff | Admin Customer ("More ▾ › Change plan"; Limits and credits; Access and features › Allowances) | no | no | Undo has no confirm; allowance names differ from Plans. |
| Feature switches | Skip the directory, find companies by search, follow-ups, automatic sending. | Staff | Admin Customer › Access and features | no | no | Two of four are not built; save at once. |
| Work controls for one customer | Stop or start automatic work, pause all runs, change "Stop while Review holds". | Staff | Admin Customer ("More ▾") | no | no | Five stopping mechanisms with overlapping names across the product. |
| Account status | Suspend, make active again, delete (30-day restore or now), restore; purged after 30 days. | Staff | Admin Customer ("More ▾", "Restore the customer") | no | yes: purge by the platform job | Customers cannot delete their own workspace. |
| Country rules for one customer | Follow the platform, off, or on. | Staff | Admin Customer ("More ▾ › Country rules") | no | no | |
| Take down a public page | Stops one job seeker's page by its address. | Staff | Admin Customer ("More ▾ › Take down a public page") | no | no | No note field, unlike every other dialog. |
| Customer members and mailboxes | Change a member's role, remove a member; force a mailbox to reconnect. | Staff | Admin Customer › Members, Mailboxes | no | no | Role change saves with no confirm. |
| Customer activity | Admin actions and key events for one customer. | Staff | Admin Customer › Activity | no | no | Raw action codes. |
| Open a workspace read-only | Look into a customer's workspace for support. | Staff (superadmin) | Admin Customer ("Open workspace ↗") | no | no | Shown even when the platform switch forbids it. |
| Users | Invite to Outbound, withdraw invitations, sign someone out everywhere, disable or enable, delete, set platform role. | Staff (delete and role: superadmin) | Admin Users | no | no | Role select saves with no confirm; Enable has no confirm. |
| Plans catalog | Plans with monthly credits, budget limit, seats, mailboxes, campaigns, access days and features; the default plan; what one credit is worth. | Staff (edit: superadmin) | Admin Plans | no | no | Features shown as raw codes. |
| Platform switches | Stop everything (typed "STOP"), country rules for everyone, an announcement banner, allow the superadmin view. | Staff | Admin Platform settings ("Settings" in the nav) | no | no | Switching back on and country rules save with no confirm; one error shows in two cards. |
| Vendor keys and caps | Add, replace, test, reveal, roll back or remove keys; pause or resume a vendor; monthly caps; balances and refusals. | Staff | Admin Vendors & keys | no | yes: pause at cap, pause and resume on vendor credit | Remove a key has no confirm and no danger style. |
| Free services health | Calls and errors of free services (GitHub, job boards, YC, Tech.eu, HN, directory). | Staff | Admin Vendors & keys ("Free services") | no | no | |
| AI models | Add models with their own keys and charges; choose the default, writing and research models; test; environment fallback settings. | Staff | Admin Vendors & keys ("AI models", "Environment settings and other charges") | no | no | No "Models" nav item; Remove has no confirm. |
| Lead directory admin | Figures, reports to accept or reject, browse and edit people and company patterns, look up one fact. | Staff | Admin Lead directory | no | no | Accept/Reject take no note and no confirm. |
| Audit log | Every staff change and superadmin visit, filtered by 81 raw action codes and date; export CSV. | Staff | Admin Audit log | no | no | Raw JSON details; at most 300 rows. |
| Operator command line and scripts | Database upgrade, seed, create users, rotate secrets, import vendor keys, backfill the directory, one pass, status, reports, lead timings, live vendor checks. | Staff | none | no | no | `lead_timings` could become a staff view. |

### 20. Help, tours and search

| Feature | What it does | Who | Web screen(s) | Chat app | Automatic | Duplicates / notes |
|---|---|---|---|---|---|---|
| Command palette | ⌘K: find a lead, open any page, add a company, open Discovery runs, switch theme. | Both | Palette (sidebar "Search or jump to…") | no | no | "Start a discovery run" only opens the page; "Add leads" listed twice. |
| Guided tour | Seller: 7 sections, 9 steps; job seeker: 4 steps; opens once by itself, replay from the account menu. | Both | Tour card over the pages | no | yes: once after setup | "Seven quick stops" vs "1 of 9"; skips LinkedIn ready, Triage, Reports and Settings; seen flag per browser for sellers. |
| Guide rows | A one-line status with one button at the top of each job seeker page. | Job seeker | Most pages (job seeker) | no | no | Sellers have no equivalent. |
| Keyboard shortcuts | J/K to move, Ctrl+Enter to approve, ? for the list. | Both | Emails ready; LinkedIn ready ("Shortcuts" dialog) | no | no | A header button and a dialog for four keys. |
| Folding sections | Sections remember open or closed; "Expand all / Collapse all". | Both | Today, Failed leads, LinkedIn ready, Emails ready, lead page | no | no | Defaults differ between seller and job seeker for the same components. |
| Sidebar with live counts | 12 (seller) or 13 (job seeker) pages in three groups with badges. | Both | Every workspace page | no | no | Group "Leads" repeats its first item; rare pages weigh the same as daily ones. |
| Phone layout | Drawer menu, swipe strips, folded filter bar. | Both | Every page | no | no | "Add leads" hidden on phones; "Engine idle" hidden below `md`. |
| Not found | Explains an old or wrong address. | Both | Not found; "You cannot open this workspace"; admin "This admin page does not exist" | no | no | |

---

## 3. Features with no screen

Each exists only through the chat app, the API, the command line, automatically, or by email.

**Chat app only**
- Preview an edit before saving (fit impact, before → after): **yes, worth a web home** — the Campaigns and profile forms save with no preview, and lowering the minimum fit can silently drop leads.
- Ask about the workspace from a chat app (27 read tools): no — the web already shows the same data.
- Starters: no.
- Chat guide: no.
- Cards in the chat: no, but the "Mark sent" card button should be named in the consent page.
- Refusals with a link: no, but their wording needs updating (notes and reminders now exist as lead plans).
- One connection, every admin workspace: no.
- Briefing grouped by reason: **yes** — the web's Failed leads should group by shared cause ("31 leads behind one provider limit").
- Find a lead by name or website: partly — ⌘K already does it with one click.
- Add many companies in one message: **yes** — a paste-a-list box between "one company" and "upload a file".
- Who did what from a chat: **yes** — Activity should say "from {app}" so teammates can tell.

**Automatic only (the system does it; a person sees at most its result)**
- Same website never added twice: no; the import report is enough.
- Early stop on a rule-out: maybe — "Screened out after reading their site" as a reason on the lead.
- Sent sync: no control needed; the "sent" state is enough.
- Opt-outs and hard bounces: **yes, a little** — a short list "handled for you this week" would build trust.
- Replies: **yes** — they are stored but invisible; at least a "replied" mark on the lead.
- Safety re-checks: no.
- Worker self-care: no for customers; staff see it on the Worker card.

**API only**
- Intake webhook (receiving): **yes** — a delivery log with accepted and refused requests.

**Email only**
- Account emails, credit and access emails, data removal email: no controls needed; fix the credit email's link to open Plan and usage.

**Command line only**
- Operator command line and scripts: staff only; `lead_timings` could become a staff view.

**Settings with no screen**
- Share typed addresses with the directory: maybe a workspace privacy setting.
- Data export: does not exist at all; **yes**, a customer will expect it.

---

## 4. Features shown in more than one place

| Feature | Every place it appears | Suggested single home |
|---|---|---|
| Things that need a person (stopped, held, websites, credit waits) | Failed leads page; Today hero link "{N} need a decision"; Today section "Failed leads"; Today tile in Behind the scenes; sidebar badge; bell "leads need you"; Leads view "Failed leads"; Runs tile "Held or stopped"; Run detail "Could not continue"; chat `get_briefing` | One "Needs you" page grouped by cause; Today shows one line linking to it. |
| Hot leads | Today hero fallback and "LinkedIn ready: hot leads to message" strip; LinkedIn ready; Hot leads: what to do; Leads "Hot" view; Failed leads "Worth checking"; bell; chat `triage_hot_leads` | One "Hot leads" list whose rows carry their real action (approve, copy message, retry) in place. |
| Approve a draft | Emails ready; Today hero cards; (refused in chat) | Emails ready only; Today links to it. |
| Change a draft | Hand edit; "Ask for changes"; "Write it again" (Review); "Rewrite", "Edit", "Write LinkedIn message" (LinkedIn) | One "Change" menu with "Edit", "Rewrite with instructions", "Start over", same words on both message kinds. |
| Copy and send a LinkedIn message | LinkedIn ready (two "Copy & open LinkedIn" buttons per person); Today strip "Copy note & open"; lead page LinkedIn card; chat card "Mark sent" | LinkedIn ready, with one copy action per message. |
| Start a run | Discovery runs drawer; "Start now" after add, import, approve, release, hold; "Start your first run"; onboarding "Find 10 companies now"; job seeker "Start search"; palette and guide links that only open the page | Discovery runs drawer; elsewhere a quiet "Run now" that says it runs only what is due. |
| Add a company | Sidebar "Add leads"; top bar "Add leads"; palette "Add a company or upload a list"; Leads empty state; Today activity empty state; job seeker Today; onboarding; chat `add_targets` | One "Add companies" page (one, paste many, file); one global button. |
| Confirm a website | Add leads tab; Failed leads tab and section; job seeker guide | Inside the "Needs you" page. |
| Waiting for AI credits | Failed leads tab; Add leads callout; Settings › Plan and usage; Runs chip; banner; admin Customer | Plan and usage, with one banner linking to it. |
| AI credits and pricing | Sidebar meter; credits banner; Plan and usage; Run detail charge paragraph; Reports (tiles, bars, table); Leads column; Journey tile | Plan and usage for money; Reports for analysis; drop vendor tables for customers. |
| Engine state | Top bar chip; engine banner (staff pause); "The engine is stopped" callout (Today, Runs); Runs auto-discovery line; Today Discovery card; Limits checkbox; campaign Pause; chat `get_overview` | One engine status control in the top bar that tells every reason truthfully. |
| Automatic discovery on/off | Limits ("Search for new companies by itself"); engine switch; campaign "Pause"; Review-full limit (Limits and admin) | One "Automatic work" settings group. |
| Fit and research detail | Lead page Research card; Review "Why this lead"; Failed leads "Details"; LinkedIn ready research sections; FitBreakdown | One fit component used everywhere. |
| Lead journey and activity | Lead page Activity card; Activity tab; Journey tab; header "Journey" button; Leads row "Journey" link; Run detail "Journey" link | One timeline tab on the lead page. |
| Calls and costs per lead | Lead page "Vendor and model calls"; Journey stage tables | One place, folded, on the lead page. |
| Skip the check / country-rule skip | Lead page People card and Journey; Country rule card and Journey | Next to the person or hold they fix. |
| Suppress | Person "Suppress"; Danger zone "Suppress this domain"; delete-with-suppress; Policies and privacy "Add to the list"; Forget | Policies and privacy for the list; one "Do not contact" action on a person and a company. |
| Signature and writing voice | Sender profile; onboarding "Who signs"; Mailboxes "Who signs" | Sender profile, with a per-mailbox override shown as such. |
| Footer | Limits checkbox; Compliance country footers; Sender profile footer preview; onboarding preview | Policies and privacy. |
| Campaign and brief | Campaigns (two cards, two Saves); Campaign gate; onboarding; Today "Active campaign"; Runs drawer link; chat `update_campaign` | One campaign page with one Save. |
| Profile fill-in helpers | Seller JSON file; job seeker "own chat assistant" JSON; draft from website; draft from sources | One "Fill it in for me" entry per kind. |
| Setup progress | Settings › Setup check; Today card; job seeker Steps row; gate; Settings guide row; chat `get_overview` | Onboarding itself, plus one Today line until done. |
| Sign out everywhere else | Account menu; Settings › Your account | Account menu. |
| Members | Settings › Team; admin Customer › Members | Settings › Team (staff keep theirs). |
| Chat-app connection | Today nudge; account menu (two labels); Settings › Integrations; help page; consent page | Settings › Integrations, renamed "Chat apps". |
| Theme | Account menu; ⌘K palette | Account menu, as a three-way choice. |
| Writing quality | Reports tile "Flagged by the checks"; Reports "Writing quality"; Today KPI "Approved without edits"; admin Overview | Reports. |
| Retry-like actions on a lead | Retry, Research again, Override and qualify, Find people again, Find more people, Check who works here, Find email again, Find LinkedIn, Save and retry, Release hold, Start now (3), Check again, Rewrite | One "What next" control per lead showing only the action that fits its state. |

---

## 5. Roles and what each sees

**Workspace admin**

| Sees | Does | Cannot |
|---|---|---|
| Every workspace page, Settings tabs with content, the chat-app nudge | Everything in the workspace: team, integrations, engine switch, profile, limits, country rules, forget, delete leads, default mailbox; the only role that can use a chat app | Delete the workspace, export data, change the plan |

**Member**

| Sees | Does | Cannot |
|---|---|---|
| The same sidebar and pages as an admin; Team and Integrations show "only admins" | Daily work: review, LinkedIn, leads and people, runs, campaigns, suppressions, own mailbox | Profile, limits, country rules, forget, delete a lead, team, integrations, chat apps — but most of these buttons still show and fail with 403; the campaign gate tells them to ask an admin though the server would let them create one |

**Superadmin viewing a workspace**

| Sees | Does | Cannot |
|---|---|---|
| Every page with a red "read-only" banner; "view only" in the switcher | Read | Any write; some screens hide actions, but Emails ready still shows Approve and Reject |

**Platform admin (staff)**

| Sees | Does | Cannot |
|---|---|---|
| The admin console only; never lead content | Customers, credits, access, plans per customer, users (not delete or roles), vendors, models, directory, platform switches, audit | Edit the plan catalog or credit value, delete users, change roles, open workspaces, use the chat app |

**Superadmin (staff, alpha only)**

| Sees | Does | Cannot |
|---|---|---|
| The console plus any workspace read-only | All platform admin work plus plans, credit value, deleting users, platform roles | Write inside a customer's workspace |

**Workspace whose access ended (any role)**

| Sees | Does | Cannot |
|---|---|---|
| Every page with a read-only banner | Read; ask for credits; take down a proof page | Add, run, approve or change anything |

**Job seeker vs seller** — same roles, different wording and several different screens for the same feature (onboarding, profile, job search, Today); a job seeker never gets automatic approval, and gets Jobs, proof pages and "What came of it?".

---

## 6. Counts

### Features per area

| Area | Features |
|---|---|
| 1. Accounts and workspaces | 11 |
| 2. Getting started | 13 |
| 3. The profile and the campaign / job search | 19 |
| 4. Finding companies | 18 |
| 5. Research and fit | 10 |
| 6. People and email addresses | 19 |
| 7. Writing | 11 |
| 8. Review and approval | 12 |
| 9. Sending, mailboxes and replies | 11 |
| 10. Follow-up and outcomes | 8 |
| 11. Jobs and open roles | 4 |
| 12. Reports and activity | 15 |
| 13. Notifications and emails Outbound sends | 12 |
| 14. Policies, privacy and suppression | 14 |
| 15. Plans, AI credits and limits | 8 |
| 16. Team and roles | 6 |
| 17. Integrations | 17 |
| 18. Engine and automation | 10 |
| 19. Staff administration | 25 |
| 20. Help, tours and search | 8 |
| **Total** | **251** |

### By surface

Counted from the Web screen(s) and Chat app columns above. A feature that the system does by itself but whose result shows on a screen counts under that screen.

| Surface | Features | Notes |
|---|---|---|
| Web only | 140 | By who: 72 both kinds, 26 staff (console, staff alerts, superadmin view), 18 job seeker only, 11 seller only, 10 workspace admin only, 3 other (public pages, system). |
| Both web and chat | 86 | Mostly reading; the chat app acts on only 7 of them (add companies, retry, mark LinkedIn sent, edit profile, edit or create a campaign, save a lead plan). |
| Chat only | 10 | All are listed under "Features with no screen". |
| No screen (automatic, API, CLI or email only) | 15 | Includes "Who did what from a chat" and "Data export", which are gaps rather than working features. |
| **Total** | **251** | |
| *Of these, started automatically (any surface)* | *61* | *Have something other than "no" in the Automatic column.* |
