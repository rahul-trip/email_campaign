# Outbound Engine — End-to-End Plan

**Status:** approved by the team on 2026-10-16. Every decision below is final.
**Build status (2026-10-18):** Phases 0–3 are code complete and tested with fake vendors; their gates wait on live runs with real keys. See [phases/README.md](phases/README.md). Where the build differs from the original wording, the text below has been updated and each phase document lists the differences.
**SaaS (2026-10-23):** the team approved an invite-only SaaS alpha, Phase 6, split into 6a–6g. Its overview is [phases/phase-6-saas-ready.md](phases/phase-6-saas-ready.md); decisions 14–22 below summarise it.
**Where it lives:** this file is the source of truth for building the engine. The team reviewed the
[plan in Claude Docs](https://claude.ai/code/artifact/4cea76e3-1e09-442e-a719-22299ed78ece); any later change is made here, in the same PR as the code it affects.

Related documents:

- [technical/](technical/README.md) is the engineering documentation: architecture, HLD, per-module LLDs, decision records (ADRs), data, API, integrations, security and privacy, operations and runbooks. It is the source of truth for *how* the system is built; this plan stays the source for *what* it does and *why*.
- [technical/data/schema.md](technical/data/schema.md) is the column-level spec for schema v1.
- [phases/](phases/README.md) holds one document per delivery phase, with tasks, files and exit gates.
- [archive/](archive/README.md) keeps the superseded specs and notes, for history only.

---

## 1. Summary

The engine accepts or finds target companies, researches each one, finds and verifies a decision-maker's email, writes a short personalised email, and drafts it in the mailbox once a human approves it. Later phases add reply handling, follow-ups and automatic sending.

Phase 6 turns the engine into a multi-tenant product, starting with an invite-only alpha:
- each customer has its own workspace, team, mailboxes and limits;
- platform admins have a console;
- a shared, verified lead directory cuts vendor cost.

Development goes in this order: **schema, then relationships and integrity rules, then the backend engine, then the web app.**

Three research findings shaped the design:

- **Catch-all addresses would trip the bounce breaker.** Catch-all mail servers are 20–42% of B2B domains, and unverified catch-alls bounce at about 9%. Only safe-to-send addresses reach drafting; catch-alls go to a resolver first.
- **A fixed monthly data subscription breaks the $0.50-per-prospect budget at low volume.** A pay-as-you-go finder waterfall has no fixed cost.
- **A draft sent by hand gets a new Message-ID.** The engine has to read the Sent folder to time follow-ups correctly and thread them into the same conversation.

## 2. Scope

**Goals**

- Personalised, reviewed cold emails for 5–50 new prospects a week, at no more than $0.50 per prospect.
- Leads come from the operator (any partial detail), from search discovery, or both.
- Never contact a company twice, anyone suppressed, or anyone the country policy blocks.
- Resume after any failure without repeating a paid call.
- Later: follow-ups, reply handling, automatic sending.
- **SaaS alpha (Phase 6):**
  - invited companies, each isolated in its own workspace;
  - AI credits: three plans (Free, Starter, Pro) defined by superadmins, extra credits granted by platform admins;
  - vendor keys owned by the platform;
  - a shared, verified lead directory checked before any paid vendor.

**Non-goals**

- A CRM. Positive replies go out to one by webhook or export.
- In the alpha: payments, MFA, social sign-in and SSO (see Phases 6e and 6f).
- Any channel other than email.
- LinkedIn scraping. Only public search results are read.
- Open or click tracking.

## 3. Decisions (all confirmed)

| # | Decision | Choice |
|---|---|---|
| 1 | Users | One operator until Phase 6. Then an invite-only multi-tenant alpha: one company = one workspace (decisions 14–22) |
| 2 | Store | SQLite through SQLAlchemy 2 and Alembic for development and tests; Supabase Postgres in production, with row-level security and least-privilege roles from 6a; `workspace_id` on every tenant table |
| 3 | Orchestration | A plain Python runner moves each company through its statuses. LangGraph subgraphs run only inside Research and Copy |
| 4 | Targets | A lead can start from one anchor: domain, website, company name, email, person and company, or LinkedIn profile URL |
| 5 | Contact discovery | Persona first: names and titles come from the company's own pages and from public search (Tavily). The email is then found by name and domain |
| 6 | Email finding | Waterfall: finders (Hunter, ZeroBounce) run in order, and each result is verified before the next is tried. A bake-off picks the chain. OrbiSearch has no finder API, so it is a verifier only |
| 7 | Verification | Only `valid` and `catch_all_resolved` addresses are safe to send. Other catch-alls go to a resolver; unresolved ones are held |
| 8 | Copy | The writer model returns the body as 2–4 paragraphs plus the subject and the url of the news item it opens with; code adds greeting, signature and footer. Body 50–90 words by default (a workspace setting; job seekers 50–125), greeting, sign-off and footer excluded; follow-ups 25–50 words; reading grade ≤ 8 (job seekers 9); sentences ≤ 25 words; exactly one question, last; no bullet lists or dashes, no stock or machine-sounding phrases, no guesses about the reader; subject 1–4 words in sentence case (job seekers 2–6); no links in touch 1 except a job seeker's page (decision 61, [message standard](technical/guides/message-standard.md)) |
| 9 | Cadence | Touches on business days 1, 4 and 9. Each follow-up is written just before it is due. Sends go out Tuesday to Thursday, 08:00–10:30, in the prospect's time zone |
| 10 | Mailbox | IMAP with a Sent-folder sync, from one mailbox in `.env`, until 6c. From 6c, each workspace connects its own mailboxes in Settings: Microsoft 365 (Graph, OAuth), Google (Gmail API, OAuth) or any IMAP account (app password). Phase 5 sends through the same adapters, so no separate gateway |
| 11 | Compliance | ISO country codes. UK leads need a confirmed incorporated company; DE and AT are blocked; CA needs a published or operator-given email; IN is held unless the operator gave the contact |
| 12 | Delivery order | Schema, then the engine on the CLI, then the API and web app |
| 13 | Budget | $0.50 ceiling per prospect, enforced before every paid call. From 6d, a plan can lower its maximum, and "no limit" is not allowed |
| 14 | Tenancy (2026-10-23) | Shared database and schema. Composite foreign keys. Postgres row-level security under `outbound_app`. Cross-workspace reads by `outbound_platform` without BYPASSRLS. The owner is used only to migrate. See [phase 6a](phases/phase-6a-tenancy-foundation.md) |
| 15 | Sign-in | Email and password (Argon2id), invitations, password reset, server-side sessions, behind an `IdentityProvider` port. No MFA, social sign-in or SSO in the alpha ([6b](phases/phase-6b-identity-and-access.md)). Platform staff may invite someone to Outbound with no workspace; that person makes a workspace (and is its admin) or asks to join one with its join code, and any admin of it approves or rejects, told by an in-app notification (6h, migration 0017) |
| 16 | Roles | Fixed RBAC. Workspace roles `admin` and `member`. Platform roles `admin` and an alpha-only `superadmin`, who reads every workspace. Every route declares its permission |
| 17 | Plans and AI credits | ~~Credits per pipeline step, charged once per lead~~ (superseded 2026-11-18 by decision 38). Admins grant credits and extend access. A lead stopped because no credits are left waits in place and resumes when credits exist ([6d](phases/phase-6d-plans-limits-and-admin.md)) |
| 18 | Vendor keys | Owned by the platform, stored encrypted in the database from 6d, and seen and replaced by admins in the console without a restart |
| 19 | LLM | DeepSeek served by DeepInfra (OpenAI-compatible), replacing OpenRouter |
| 20 | Admin console | `/admin`, nine screens: customers, limits and credits, users, plans, vendors and keys, directory, settings, audit log |
| 21 | Lead directory | Shared verified facts (companies, people, LinkedIn profiles, emails), all shareable in the alpha. It is the free first link of the email waterfall, and customers may skip it when an admin allows ([6g](phases/phase-6g-lead-directory.md)) |
| 22 | Payments | None in the alpha. Staff assign plans. Billing is [6e](phases/phase-6e-billing.md), after the alpha |
| 23 | Who a campaign looks for (2026-11-06) | Each campaign has an editable ideal-customer brief (`campaigns.icp_brief`, migration 0018): a summary, the kind of company, what they do, where, weighted must-haves, disqualifiers, buying signals, where such companies are listed, UK SIC codes and example customers. A model drafts it from the campaign and the sender profile's *What the writer may use*; the operator corrects it. Discovery searches from it, screening drops companies that do not fit it, and research qualifies each lead against it |
| 24 | A company the model could not judge is kept, not rejected (2026-11-16) | Discovery's model calls have no reply cap of their own and are asked once more after a cut-off or broken reply. A company still not judged is kept as *unscreened* (migration 0020) and screened first by the next run, never turned down on word matching, which now applies only with no model at all. A run can therefore add leads from companies found by earlier runs before it searches again |
| 25 | Directories are searched by word and never return the same companies twice (2026-11-16) | The Y Combinator directory matches the brief's words one by one on stems (labels count more than prose) instead of whole phrases, which matched nothing for a brief without keywords. Every directory leaves out websites already known to the workspace or campaign, so each run brings new companies, and the evidence screening reads carries the directory's size, stage and place |
| 26 | One report follows a company from found to draft (2026-11-16) | `outbound report funnel`, `GET /api/reports/funnel` and a Reports card show what discovery named, how many the model read, what screening decided, where the leads added in the period are now, and each vendor's failure rate. It is the baseline later lead-quality changes are measured against |
| 27 | A thin brief is flagged, and a brief without must-haves is judged by its summary (2026-11-16) | A brief with no must-haves no longer gives every company 60: its summary, company type and size are checked as must-haves. The brief card lists what is missing, discovery drafts a thin brief once more (filling only empty fields), and a wanted "job title" that is not a job ("BESS integrators") is flagged and left out of the people search |
| 28 | Emails go only to decision-makers (2026-11-16) | A lead is emailed only at a founder, owner, C-level, vice president, director, head of, one of the campaign's job titles, or a person the operator added or chose; otherwise it fails at contacts and waits for the operator. Research follows the site's own links to its leadership pages and searches LinkedIn when the site names no decision-maker. A C-level ranks above a vice president |
| 29 | A catch-all resolver that does not answer is a failure to retry, not a verdict (2026-11-16) | Scrubby now uses its documented deep verification (the old endpoints did not exist, so every call failed). A resolver error leaves no verdict on the address; the lead fails with "the catch-all resolver is not answering" and the tick retries it, where it used to be held as unproven for good. A vendor's 202 Accepted on submit is a success, never asked again (it would bill twice) |
| 30 | Copy may read up to grade 12 (2026-11-16) | The linter's reading-grade limit goes from 10 to 12: plain technical copy scores 10 to 11, and the old limit flagged 3 of 7 drafts and cost a rewrite each. Dense text still fails |
| 31 | One campaign is active per workspace (2026-11-16) | A workspace keeps several campaigns and exactly one is active (a partial unique index). Discovery, new targets and runs follow it; switching another on pauses the active one, and a paused campaign's leads wait where they are (they are not due) until it is switched on. A workspace with no active campaign that has job titles and an ideal customer shows one form, "Create your campaign", in place of every page but Settings and onboarding, because nothing can be ranked or scored without it. Migration 0022 pauses all but one where a workspace had several |
| 32 | Hot and cold leads; cold drafts may skip Review, off by default (2026-11-16) | A fit score above 75 is hot (a flame; its email always waits in Review), and a must-have that is not met or not known costs its share of the score and no more (decision 50; from 2026-12-02 to 03 it stopped the score at 80, [ADR 0043](technical/adr/0043-hot-needs-every-must-have.md)); 75 or lower is cold; no score is neither. The workspace setting `auto_approve_cold` (default off) lets the engine approve a cold lead's email by itself through `ReviewService.approve` as the actor `auto`. It never approves a flagged email (since 2026-12-02, [ADR 0042](technical/adr/0042-emails-open-with-the-companys-own-facts.md)), a hot lead, an unscored lead or an email that relies on a skipped check, only saves a draft (nothing is sent), and its approvals are left out of the "sent unedited" quality figure. See [ADR 0033](technical/adr/0033-cold-drafts-may-be-approved-without-a-person.md) |
| 33 | Discovery runs about four times a day and stops while Review is full (2026-11-16) | The worker's search for new companies for the active campaign waits `24 h / auto_discovery_per_day` (default 4, so 6 h) after the last search, and does not run while `auto_discovery_review_limit` (default 50) emails wait in Review. `GET /api/runs/auto-discovery` says when the next search is or why it is paused. Platform staff may change the limit for any customer too (2026-12-03) |
| 34 | Every vendor call records what it asked and got (2026-11-16) | `provider_calls.detail` holds one line each of what was asked (a search text, pages read, a person at a domain, an address, a model) and what came back. It can name a person, so erasing a person blanks it with the stored answer. Older calls show "not recorded" |
| 35 | The bell reports what the engine did (2026-11-16) | Notifications gain kinds for drafts ready, a hot lead, leads needing attention, automatic approvals, a run finished or failed, discovery paused and account notices, written for every active member by the worker after a run or a tick. An unread line of a kind is updated instead of repeated; a hot lead is announced once; "discovery paused" at most daily; lines older than 90 days are removed |
| 36 | Every verifier and resolver with a key is a backup (2026-11-17) | `VERIFIER` and `CATCH_ALL_RESOLVER` name the vendor asked first. When its call fails (a refused key, an outage, a spend cap), the next vendor with a key is asked: verifiers that only verify (OrbiSearch, MyEmailVerifier) before the finders' own verifiers (Hunter, ZeroBounce); Scrubby and Enrichley back each other up. A vendor that answers is the answer, whatever it says. A queued catch-all is saved under the resolver that took it, and polled there. Pausing a vendor or removing its key takes it out of the chain |
| 37 | A vendor may have up to three keys, one used at random per call (2026-11-17) | Staff add up to three keys per vendor in the console (`platform_credentials.slot`, migration 0027). Each call picks one at random; a key that is refused (401/403), rate limited (429) or out of credit at the vendor is skipped for another key of the same vendor in the same call, and only when every key failed does the backup vendor (decision 36) take over. Any other failure is the vendor's, not the key's, and is not retried with another key. A queued catch-all is polled with the key that queued it. Each slot is replaced, rolled back, removed, revealed and tested on its own |
| 40 | A vendor may have any number of keys (2026-11-20) | Replaces the three-key limit of decision 37 (migration 0031: `slot >= 1`). **Add keys** in the console takes many at once, one per line, each in a new slot after every slot the vendor has used (a removed key keeps its slot, so it can be rolled back); a key already live is skipped. Each call still uses one key at random, but tries at most five keys (`keypool.TRIES_PER_CALL`) before the backup vendor takes over, so many dead keys cannot hold a lead for minutes; the next call tries others. A queued catch-all is tagged with a short hash of its key, not its position, so it is polled with the right account however keys change |
| 38 | One balance of AI credits, used by every vendor and model call (2026-11-18; charging superseded 2026-12-02 by decision 48) | Customers see AI credits only, never dollars or per-step counts. Each plan gives AI credits a month: Free 100, Starter 2,000, Pro 10,000 by default; superadmins edit the plans, the default plan and what one credit stands for (default one US cent of vendor cost). Every metered call stamps `provider_calls.credits_milli` when it is made: a model call at its model's charge (AI credits per million input and output tokens, set on the console's Vendors page), any other paid call at its dollar cost divided by the credit rate. A model with no charge uses no credits. Calls made before migration 0029 are not converted. A paying stage starts only while credits are left, else the lead waits in place; a started stage finishes. Discovery does not search and rewrites are refused without credits. Platform admins grant AI credits (added to each period while a grant lasts) and override a customer's monthly credits. The budget per lead and the console's vendor caps are in AI credits; the console also shows staff what calls cost in dollars ([ADR 0034](technical/adr/0034-one-ai-credit-balance-metered-per-call.md)) |
| 40 | Outcomes first: most companies are meant to drop out, so only what a person can unblock is a problem (2026-11-19) | Every lead falls in one **bucket** (`domain/outcomes.py::bucket_of`): `ready` (an email to approve, or a hot lead nobody could email, for LinkedIn), `working` (including a retry in progress and a catch-all being resolved), `decision` (a hold only a person resolves, or a step that broke on every try), `screened_out` (disqualified, rejected, suppressed, or nobody to write to after 3 tries) and `done`. The sidebar reads Emails ready, LinkedIn ready and Failed leads (named Hot leads and Needs a decision until 2026-11-19); the Failed leads badge counts only the `decision` bucket; Today leads with the emails ready (approvable from there) and the hot leads, and says what was screened out in a grey "Behind the scenes" section. Red is for a step that broke on every try, or a mailbox, credit or key that is broken. See [phase 6i](phases/phase-6i-outcomes-first.md) |
| 39 | AI models are added and chosen in the console (2026-11-18) | Staff add models on Vendors → AI models, each with everything needed to call it: provider type (OpenAI-compatible, OpenAI, Anthropic, Gemini, Ollama, GitHub Copilot), the provider's model name, base URL (required for OpenAI-compatible), its own encrypted API key (vendor key `model:<code>`; without one it uses the Language model key), temperature, max tokens, reasoning effort and its AI-credit charge per million input and output tokens. Staff choose the **default model** (every model call) and optionally a **writer model** (emails; same provider and address), applied from the next call with no restart. With no default chosen, the LLM_* settings apply as before. Each model has a Test button (one tiny real call) |
| 43 | More people can be found at a lead by role, and the person chooses what to do with them (2026-11-20) | On a lead page, or for the leads shown on the Leads page (up to 20), you pick up to four roles (recruiters, a head of engineering, founders again, your own words) and one of: just add them, find their email, write a LinkedIn message, both. Only people placed at the company are written to; the rest wait to be confirmed. A recruiter is not a decision-maker, so the email step writes to them only because you asked (`retry_email` marks the contact). Each lead costs a few AI credits; nothing runs by itself. `services/people.py::PeopleSearch`. |
| 42 | A stopped lead with a LinkedIn message is a success (2026-11-20) | A lead whose email step gave up (or whose last step broke) but for whom a LinkedIn message is written or sent is in the `ready` bucket and reads *Message on LinkedIn*, not Failed; it appears on LinkedIn ready whatever its fit. A skipped message does not count. The page that holds what a person must fix or decide is called **Failed leads**, and marks hot leads *Worth checking*. See [ADR 0036](technical/adr/0036-outcomes-are-not-failures.md). |
| 41 | One worker process works on many workspaces and many leads at once (2026-11-19) | Sized for about 10–15 workspaces on one VM ([ADR 0037](technical/adr/0037-one-worker-process-leads-in-parallel.md)): up to 6 workspaces at a time, up to 4 leads in flight inside a stage, each lead carried through research, qualification, people, email and writing before the next is taken, so the first drafts of a batch appear within minutes. New work is looked for every two minutes (the mailbox work stays on the 15-minute pass). Because several leads are in flight, a step that has started still finishes, so the AI-credit balance may go a little further below nothing than it did with one lead at a time. Staff see how the worker is keeping up on the console's Overview, and may choose a faster model for research (Vendors → AI models → Use for research). |
| 44 | Workspace admins can ask a chat app about their workspaces over MCP (2026-12-01) | The API serves an MCP server at `/mcp` (official MCP Python SDK, Streamable HTTP, JSON answers; sessions since 2026-12-02 so chat apps pick up new tools after a deploy). A chat app (Claude, ChatGPT, Cursor, Claude Code) connects with a bearer token that names a person, never a workspace; each call reads the person's memberships again and opens **only the workspaces they are an admin of**. Members, a superadmin looking in and platform staff get nothing through it. Nineteen read tools cover what an admin sees in the web app (overview, leads and their research, activity, Review, LinkedIn messages, runs and candidates, reports, AI credits, campaigns, sender profile, settings, mailboxes, team, notifications); each calls the same route function as the web app and returns its response, and nothing returns a secret. Three small actions (add targets, up to 20 at a time; retry a failed lead; mark a LinkedIn message sent) and three edits (the sender profile; a campaign and its brief; a new campaign, paused while another is active; each shows its changes with `check_only` before saving, and changes only drafts written from then on) go through the same services and checks as their web routes; switching or pausing a campaign stays in the web app; approving, editing or sending an email, settings and the team stay in the web app, and a request for one is answered with why and a link to the page (`web_app_only`). Every refusal is a sentence the chat app relays. A person makes **personal tokens** in Settings → Integrations (shown once, stored as a hash, optional expiry, revocable). Chat apps that sign in (Claude.ai, ChatGPT) use **OAuth 2.1** with PKCE and dynamic registration: a consent page in the web app (`/connect`) where a signed-in admin sees the app, where it returns and the workspaces it will reach, and approves; an access token for an hour, a refresh token for 30 days replaced on each use; connected apps are listed and disconnected on the same card. OAuth needs an https `APP_BASE_URL`. A token or an approved app may be **read only** (the person's choice, or the app's when it asks only for scope `outbound:read`), and then the three actions are refused with a message; a chat app's client secret is kept encrypted; `/authorize` refuses while too many sign-ins wait (20 per app, 500 in all). Changing or resetting the password, a disabled account or staff signing someone out everywhere revokes their tokens. `MCP_ENABLED` turns it off. See [ADR 0038](technical/adr/0038-mcp-server-for-workspace-admins.md), [0039](technical/adr/0039-mcp-sessions-so-apps-refetch-tools.md) (sessions) and [0040](technical/adr/0040-chat-apps-may-edit-profile-and-campaigns.md) (edits). Tools follow current practice for agents: public names start with `outbound_`, each has a title, answers are concise unless `response_format="detailed"`, a page too large to answer whole is shortened with a way on, every list declares its shape, and a guide (`outbound_get_guide`, resources `outbound://guide/…`) explains the data. Chat apps may identify themselves by a Client ID Metadata Document (the MCP spec's preferred way since 2026-07-28), as well as by dynamic registration. In chat apps that support MCP Apps, the overview, lead lists, a lead, the Review queue, LinkedIn messages, runs, AI credits and reports also appear as an interactive card (`ui://outbound/app.html`): paging, links into the web app, questions back to the chat and *Mark sent* on a LinkedIn message, never approving. Connecting is guided: a tab per chat app with its steps and one-click install links (Cursor, VS Code), a live connection check, ready-made starters (MCP prompts), a suggestion on Today, an account-menu link and a public help page. Answers are easy to read: lists come ten slim rows at a time and say what they show, one briefing answers "what needs me?", and a lead can be asked about by name. |
| 45 | A workspace's engine can be stopped and started (2026-12-01) | **Stop the engine** on Discovery runs (workspace admins) stops the workspace's automatic work: no lead work, retries, catch-all polling, automatic approval or discovery. A run a person starts still runs, and the mailbox upkeep (Sent sync, inbox opt-outs and bounces, mailbox health) goes on. Platform staff can stop or start any workspace (admin console, *Stop automatic work*); a stop by the staff can only be lifted by the staff. Different from the staff's *Pause all runs* (workspace status `paused`), which stops runs started by hand too. `workspaces.engine_stop` (migration 0037) |
| 46 | A person can save their own next step for each lead (2026-12-02) | On the lead page or from a chat app (`outbound_set_lead_plan`), a person saves what they decided to do next with a lead: approve its email, send the LinkedIn message, add a person, retry, wait or skip, with a note and an optional date ("skip until 1 March"). It is shown on the lead page, in the Leads and Failed leads lists, in chat answers and in the hot-lead triage, where a skip, or a wait until a date still to come, becomes the lead's action. When a plan's date arrives, the lead is listed under *Plans due* on Today; the Leads page filters by plan and by *Due now*. The hot-lead triage is also a page in the web app, the same rows the chat gives. It is a note for the person and their team: the engine never reads it, and saving it sends nothing and spends nothing. Members and admins may set it; read-only chat connections may not. `lead_plans` (migration 0039), [ADR 0041](technical/adr/0041-a-persons-plan-for-each-lead.md). |
| 47 | Platform staff switch the country rules, off by default for every customer (2026-12-02) | A platform setting (Platform settings → Country rules) is off unless staff switch it on; a customer may be given its own choice (customer page, *More → Country rules*). Off: no lead is held or blocked by its country, with no banner, no acknowledgement at approval and no setup item, and the workspace cannot switch the rules on. On: each workspace's own switch and the skip for one lead work as before. Suppression, opt-outs, bounces, safe-to-send and footers are unchanged. Leads already held go on only when someone releases them. `workspaces.country_rules` (migration 0041), [ADR 0044](technical/adr/0044-staff-switch-for-country-rules-off-by-default.md). |
| 48 | A customer pays a flat price per lead, and sees where credits went (2026-12-02) | 4 AI credits when a lead's research is done (any result except an engine or vendor error; nothing for a discovered lead its own site rules out), 6 more (10 in all) when it first gets an email draft or a LinkedIn message. Each part once per lead, ever: retries, Find email again, Find more people, rewrites and LinkedIn lookups are included. Calls no longer use credits (they keep their dollar cost for the platform); earlier per-call credits stay in Used. Research starts only with 4 credits available and the steps after qualification only with 6, unless the lead paid that part; searching, setup and drafting are free. Settings → Plan shows *Where your credits went* (leads reached, leads researched but not reached, earlier per-call charges), adding up to Used; a run's page says how many leads it reached and researched. Default finder chain Hunter then Icypeas (ZeroBounce's finder removed); vendor prices are best guesses of 2026-12-02. `lead_charges` (migration 0041), [ADR 0045](technical/adr/0045-a-flat-price-per-lead.md). |
| 49 | The postal address is optional while country rules are off (2026-12-03) | A missing legal name or postal address no longer stops an email. With footers on, the country's own footer is used when the sender profile fills it; while country rules are off (the default, decision 47) or skipped, a gap in it falls back to the default footer: the legal name (else the company name), the address if given, and a plain opt-out line. While staff have a workspace's rules on, a country footer with a gap still stops the email. The setup check shows the legal name and address as a warning, not a block, while the rules are off. A product decision for the alpha, not a legal finding: the US (CAN-SPAM), EU and Canada expect a postal address in commercial email; revisit before wider launch. `domain/footer.py::default_footer`, `stages/copy/stage.py::CopyStage.handle`. |
| 50 | Hot starts above 75, an open must-have does not cap the score, and the app is dark by default (2026-12-03) | Few companies match everything, so an unmet or unknown must-have only costs its weighted share; the lead page and the reason name it and the person decides. Scores stopped at 80 were worked out again (migration 0043). Discovery's screen and the gate's minimum are unchanged. [ADR 0046](technical/adr/0046-open-must-haves-do-not-cap-the-score.md). A browser with no saved theme starts dark; light and *follow the computer* stay in the account menu. |
| 51 | A second kind of customer: engineers looking for a job (2026-12-03) | Each workspace has a kind, `seller` (the default) or `job_seeker`, chosen when it is made and never changed. The same pipeline, with its own words, prompts, setup and tour; a seller's prompts, answers and screens are unchanged. Invited engineers first, India and Europe first; country rules stay off by default for them too. [ADR 0047](technical/adr/0047-one-app-two-kinds-of-workspace.md), phase [6j](phases/phase-6j-job-seekers.md) |
| 52 | A public proof-of-work page for each note (2026-12-03) | A job seeker's note links one page about that company, at `/p/{workspace}/{token}`. Only a person publishes it, by approving the note; automatic approval never applies to job seekers. Every part is checked against the confirmed profile, its sources or the research, and the person may add, change or remove anything for that company alone. [ADR 0048](technical/adr/0048-public-proof-of-work-page.md) |
| 53 | Sources for a job seeker's profile (2026-12-03) | At least two of four kinds: résumé, website, LinkedIn, GitHub. Several GitHub accounts (5) and websites (5) are allowed and count once; other documents (10) are read for the profile and never count. The confirmed profile wins when sources disagree |
| 54 | Open roles are shown with the company, not on a page of their own (2026-12-03) | For job seekers, a company's open roles are read from its public job board (Ashby, Greenhouse, Lever), found by a link and never guessed, else from its careers page. They are evidence for the fit, a note may name one, and no open role is never a reason to rule a company out |
| 55 | Three seller fixes made on the way (2026-12-03) | A name shown twice is one person, and a found profile whose name holds another person's name is unconfirmed; "VP Engineering" no longer warns against the rule-out "no engineering team"; in LinkedIn ready a company's first choice comes first |
| 56 | A job seeker records what came of each company (2026-12-03) | One tap on the company page: replied, interview, not hiring in my country, or no. Companies shows and filters by it, and Reports counts it, in companies, against those contacted (an email or LinkedIn message really sent, or an outcome recorded; a draft does not count). It is a record for the person: the engine never reads it, nothing is sent and no credits are used. Sellers have none of it, and chat apps do not set it yet. `lead_outcomes` (migration 0049), built like a person's plan ([ADR 0041](technical/adr/0041-a-persons-plan-for-each-lead.md)). Also: staff are reminded weekly of a suspended customer nobody is left in, because its data stays until staff delete it. |
| 57 | Hiring sources for job seekers, and no Indian index yet (2026-12-04) | Discovery for a job seeker also asks this month's Hacker News "Who is hiring?" thread and a curated list of public job boards (Greenhouse, Lever, Ashby; each board found on the company's own careers page and checked live), both free and never in a seller's plan. An access check found no Indian source whose terms let us read it automatically: Entrackr, Inc42, Cutshort, Wellfound and Naukri forbid it, Startup India has no per-company feed, and YourStory, Instahyre and Foundit could not be confirmed. India stays covered by the Y Combinator directory, Exa, the board list and web lists ([R-72](technical/tech-debt-and-risks.md)) |
| 58 | Company size classes and the US for job seekers (2026-12-04) | Every company on the job-board list is a start-up (fewer than about 200 people), a scale-up (200 to 2,000, private) or a large company (more than 2,000, or listed); big companies stay on the list. A job seeker picks sizes on *What you want* and the Job search page (`icp_brief.size_classes`; none or all three means any size). Without a choice the sizes come from the brief's company type and size range. Discovery's hiring sources keep only the chosen sizes (a Hacker News post without a stated stage is kept). A redraft of the brief keeps the choice. The United States is a place a job seeker can pick, matched by its name and its main tech cities ("San Francisco, CA"); so is *Europe (anywhere)*, and *Remote* (`icp_brief.remote`), which with no place keeps only remote roles and posts. Sellers' briefs, queries and cached requests are unchanged (`domain/company_size.py`) |
| 59 | A smoother job-seeker onboarding (2026-12-04) | The profile tick *Everything here is true* covers two parts, *You* and *Your work* (what notes state as fact); roles wanted, notice period, overlap hours and where to work are asked once, on *What you want*, and saved as the person's own answers without the tick (`PATCH /api/settings/seeker-preferences`, which neither sets nor clears `reviewed_at`); the rest of the profile is optional in Settings. A job seeker's search starts only with a confirmed profile (409 otherwise). The unconfirmed draft is kept across reloads and is not drafted again while the sources are unchanged. Without a mailbox, the screens say approved notes wait for one; Today leads with what is ready once sources, profile and search are done, and the tour starts then. Sellers unchanged |
| 60 | Job-seeker onboarding, second round (2026-12-04) | Links in a résumé (PDF link annotations, DOCX hyperlinks; at most 30, never fetched) are offered as one-click sources; the unconfirmed profile draft is also kept on the server for 24 hours (in the `profile_drafted` event) and matched by a sources signature; an empty first search says how many companies were looked at and why each group was left out (a job-seeker-only route, so sellers' run answers are unchanged), with *Widen my search*; a company the person has in mind is added from setup; the setup step lives in the address; the LinkedIn card says its address is not read |
| 61 | One message standard for everything Outbound writes or sends (2026-12-04) | `docs/technical/guides/message-standard.md`, from published sender rules (Gmail/Yahoo 2024, RFC 8058), law (CAN-SPAM, GDPR Art. 14, PECR), LinkedIn and WhatsApp policies and cold-email data. Sellers' and job seekers' first emails: 50–90 words (job seekers 50–125) in short paragraphs, a researched opener, one proof, one question, a short sentence-case subject, plain text, a `-- ` signature mark and a separate footer with a plain opt-out ("reply 'no'", which the inbox treats as an opt-out). Style rules steer the writer and the critic and only advise on Review; truth and safety checks still flag. LinkedIn: a 200-character note that starts with the first name and asks for nothing; a 40–90 word first message ending with one question. Outbound's own emails: one layout with an HTML and a plain-text part, a greeting, one action, the expiry, a footer with help (`SUPPORT_EMAIL`, `COMPANY_ADDRESS`). Staff WhatsApp messages: "Hi {first}, it's {staff} from Outbound.", 60 words at most, one question. Sellers' stored default limits of 120/200 move to 50/90; limits a person chose stay |
| 62 | Fixes from the live check of the message standard (2026-12-04) | The opener's fact must come from the research (each fact carries an id; a hook idea alone or an unsupported "your site says" is refused); one extra rewrite when the critic still flags a draft, after which it stays flagged for the person; the closing question rotates (8 patterns, the last five asks are not repeated, the stock "something you want to improve this year" is banned); availability claims (overlap, time zone, notice) need the profile's own values; a seller may add a privacy link shown in every footer; a job seeker's footer shows their name, city and LinkedIn; a job seeker writes to recruiters and engineering managers first and asks a peer who the right person is; when research finds no job board, the curated board list is used by domain. Job seekers keep grade 9 and 2–6 word subjects (owner's exception, message standard J9–J10) |
| 63 | Targeting and two writing figures (2026-12-04) | Fit: every brief with segments gets a required check that the company is itself one of those kinds of company (its own business by its own pages, not one that buys from, sells to or serves them); "met" needs direct evidence. Seller contacts rank by the campaign's job titles, then the role's fit to the pitch, then seniority, and a headline naming another business fails the employment check. Reports and the admin overview show *First try* (drafts with no rewrite, of those measured) and *Needed your tick* (drafts flagged at Review) for the last 30 days (`GET /api/reports/writing`) |
| 64 | Each open role links to its own posting; a Jobs tab (2026-12-04) | A role read off a careers page (no Ashby/Greenhouse/Lever/Workable/Keka board) links to its own posting page, matched by the link's words or the last part of its path, with the place telling country variants apart and nothing guessed when several look alike; when the page reader loses a page's links (sites built with Framer, for example), up to two careers pages are read directly (free, public addresses only, two redirects on the same site, `JobBoard.careers_links`); *Check again* re-links roles already stored. Job seekers get a **Jobs** tab (`/jobs`, `GET /api/roles`): every open role at the companies found that suits the profile, close matches (a role they look for) first, then related ones (what they want, or a skill), newest first, measured against the current profile |
| 65 | The shared directory first, and it learns from every step (2026-12-04) | A company's people come from its own site, then the verified lead directory, then the paid search; a directory person who decides for this workspace (a target title, founder or C-level for a seller; a hirer for a job seeker) makes the search unnecessary, and the address is then served free. Every workspace contributes, through folded observations with no contributor: verified addresses with name, title, LinkedIn and employment; a company's name, country, job board and careers page; LinkedIn found and operator corrections; a reply confirms the person; a bounce disputes the address; an opt-out removes the person from the directory for good. People with no verified address are not shared (open decision) |
| 66 | Job-seeker onboarding made smooth (2026-12-04) | A new job seeker opens in the guided setup; the frame never shifts between steps and its header is opaque; saving says what it is doing and cannot be sent twice or lost by leaving; the flow only moves forward, and a step left open (the profile's tick) is named everywhere, with a link; typed answers survive Back and a reload; the kept profile draft loads with a loading state, and a draft cut off by a reload is picked up; résumé links suggest only the person's own GitHub account (never a repository's owner) and never a course, certificate or employer site; roles and job titles are picked in a searchable, grouped list; a ready-made prompt lets the person's own chat assistant write the profile as JSON, which fills the form for review; light mode uses warm paper colours (no white). Proven by `web3/e2e/seeker-onboarding-flow.spec.ts` |

## 4. Research recommendations: verdicts

| # | Recommendation | Verdict | How we apply it |
|---|---|---|---|
| 1 | Plain status router outside; LangGraph inside Research and Copy | Adopt | The companies table is the resumable queue |
| 2 | Research supervisor with four workers | Adopt | The supervisor dispatches only the workers a lead needs: site and trigger, compliance and legal entity, campaign signals, and persona discovery (skipped if the operator gave a contact). Workers run in parallel. With a campaign brief, a discovered lead whose site meets a disqualifier skips the other workers, and fit is judged criterion by criterion (met, not met or unknown, with evidence and source), then scored in code: weighted must-haves worth up to 80 (60 when there are none), an unknown counting half, signals adding up to 20, a met disqualifier giving 0; every must-have met clears the default minimum of 60 |
| 3 | Copy actor-critic, at most 2 rewrites | Adopt | The critic runs the deterministic linter and the source check first (the opening news item must be one research found, and recent news must be used when there is some), then one model check: every fact grounded, and it reads like a person wrote it. A rewrite sees its last draft and the problems |
| 4 | CLI and a read-only viewer before React | Adopt | Datasette during Phases 1–2 |
| 5 | Persona-first discovery | Adopt | Tavily over the company's pages and public search. Apollo free tier is optional |
| 6 | Waterfall with three finders and a verifier | Simplify | Any ordered chain is supported. The research's pay-as-you-go finder (OrbiSearch) has no API, so the candidates are Hunter and ZeroBounce, plus any cheaper API finder the bake-off adds |
| 7 | Safe-to-send gate; split email statuses | Adopt | Part of schema v1 |
| 8 | Catch-all resolvers | Adopt | Real-time resolvers (OrbiSearch, Enrichley) first; Scrubby (pay per use, about 72 h) for what they cannot settle |
| 9 | Never email an unverified guess: the commonest formats are tried only when a verifier proves the mailbox, and each domain's pattern is cached ([ADR 0035](technical/adr/0035-verified-guesses-and-real-time-catch-all-answers.md)) | Adopt | `companies.email_pattern`; workspace setting `guess_verified_addresses` |
| 10 | Bounce breaker: ≥3 hard bounces per 100 sends, or ≥2 in 24 h | Adopt | Hard and soft bounces are handled separately |
| 11 | Copy limits, subject rules, no links in touch 1 | Adopt | Defaults enforced by the linter; the first-email length is a workspace setting |
| 12 | Days 1/4/9, just-in-time follow-ups, send window | Adopt | Stored per campaign |
| 13 | Sent-folder sync for real Message-ID and send time | Adopt | Phase 2, over IMAP |
| 14 | EmailEngine, or Smartlead/Instantly | Superseded (2026-10-23) | Each workspace connects its own mailbox (6c), and Phase 5 sends through that adapter. EmailEngine stays an option if many IMAP connections become a burden |
| 15 | ISO countries, UK legal entity, DE/AT block, CASL provenance, DPDP | Adopt | Columns in schema v1; a lawyer confirms the policy values |
| 16 | Clay patterns: fit gate before paid enrichment, research questions, company/person tables, LinkedIn dedup, waterfall inspector | Adopt | Fits schema v1 with no extra tables |
| 17 | Manual, discovered and effective columns for every field, plus a history table | Simplify | Child rows for facts that can have several values; `manual_fields` protects operator input; every change is an event |
| 18 | Sparse intake with a domain resolver | Adopt | Through `import_rows` |
| 19 | Reply triage into six categories | Adopt | Phase 4 |
| 20 | Learning from operator edits | Adopt | Generated and final bodies are stored; recent edits in the campaign become few-shot examples for the copywriter |
| 21 | Positive-reply webhook, forget endpoint, DNS and warm-up preflight | Adopt | Phases 4–5 |
| 22 | Inbound intake webhook | Adopt | Signed `POST /api/intake/webhook/{workspace_id}` (Phase 3; one URL and one encrypted secret per workspace from 6c, made in Settings → Integrations) |

## 5. Architecture

> **Moved.** The architecture is now described in [technical/architecture/architecture.md](technical/architecture/architecture.md) (arc42 and C4 views, the technology stack, the package layout) and [technical/hld/hld.md](technical/hld/hld.md) (processes, the queue, the multi-tenant worker, tenancy and row-level security, integrations, limits). The decisions behind it are recorded as [ADRs](technical/adr/README.md).

The engine is a modular monolith: one Python package, `outbound/`, in layers that import only downward ([ADR 0001](technical/adr/0001-modular-monolith.md)). It replaced the legacy `agent/` package, deleted after the first live run. A plain Python runner moves each company through its statuses; LangGraph runs only inside research and copy ([ADR 0004](technical/adr/0004-langgraph-only-in-research-and-copy.md)). The companies table is the queue ([ADR 0002](technical/adr/0002-the-table-is-the-queue.md)); from 6a, the worker serves every workspace fairly and the platform-wide view (what is due, admin reads) goes through a separate `outbound_platform` connection that never sees a tenant's rows except what the scheduler needs to pick work ([the tenancy LLD](technical/lld/tenancy-and-isolation.md)).

**How one lead moves.** The runner reads a company due in a stage's input status, runs the guards (suppression, country policy after the gate, per-prospect budget), then calls the stage with no transaction open. The stage may call vendors (always through the meter) and returns a `StageResult`: the next status, engine-written fields, and any child rows to add. The runner writes all of it in one short transaction that checks `row_version`. A failure is recorded on the company with its stage and error, and the run moves on.

**Patterns**

| Pattern | Where | Why |
|---|---|---|
| Ports and adapters (Strategy) | `providers/` | Swapping a vendor means a new adapter and a config line |
| Chain of responsibility | Email waterfall | Each finder tries in turn; verification decides whether to stop |
| Decorator | `Metered*` wrappers (one per port) around a shared `Meter` | Cache, spend cap and cost record live in one place; a stage holds an ordinary port |
| Repository and unit of work | `db/` | Stages never see SQL; each lead gets one short transaction |
| State machine (transition table) | `domain/` | Illegal transitions are impossible, and each transition emits an event |
| Policy objects | compliance, safe-to-send, fit gate | Rules can be tested without a database |
| Command | stage handlers behind one `Stage` protocol, returning a `StageResult` | The runner treats every stage the same way and does all the writing |
| Composition root with constructor injection | `bootstrap.py` | No globals; tests inject fakes |

Each pattern is also an [ADR](technical/adr/README.md); the LLD of the module names which one.

**Two hard contracts**

1. No database transaction stays open across a network call.
2. Every paid call commits its own `provider_calls` row, so its cost is recorded even if the stage then fails.

**Tenant context (Phase 6).** All of 6a–6d are built now; nothing below is still planned. Full detail, verified against the code, is in [technical/hld/hld.md §5](technical/hld/hld.md#5-tenancy), [technical/lld/tenancy-and-isolation.md](technical/lld/tenancy-and-isolation.md) and [technical/lld/identity-and-access.md](technical/lld/identity-and-access.md).
- **Workspace identity on every request:** the SPA sends `X-Workspace-Id`, taken from the `/w/{slug}` URL; the `tenant()` dependency (`api/deps.py`) checks the session, the membership and role (or a read-only superadmin view), and whether access has ended; it then builds that request's services for that workspace.
- **Unit of work:** every tenant unit of work is bound to one workspace, and a Session `after_begin` listener sets `app.workspace_id` in every transaction for Postgres row-level security (`outbound/db/session.py`).
- **Reads across workspaces** (the scheduler's "what is due", the admin console) go through `PlatformUnitOfWork` (`db/platform.py`), on its own `outbound_platform` connection, which has no row-level-security bypass and cannot write a tenant's rows; import-linter keeps tenant code (stages, the runner, services) from importing it.
- **Identity and sessions** (`db/identity.py`) — users, memberships, invitation and reset tokens, sessions, the audit log — are platform tables with no row-level security, reached only through named queries, never through tenant code.
- **The worker** claims runs for every workspace fairly (least-recently-served first, a thread pool), assembles a pipeline per run, ticks each active workspace every 15 minutes, and fails runs whose heartbeat stopped for 30 minutes.

**Deliberately not used:** Celery, Redis or any queue (status plus `next_action_at` is the queue, and the worker polls the `runs` table for runs the API queued), an event bus, CQRS, microservices, a plugin framework, and generic base-repository hierarchies.

**Stack:** Python 3.12 managed with `uv`; SQLAlchemy 2 and Alembic; Pydantic v2 and pydantic-settings; httpx and tenacity; LangGraph (Research and Copy only); Typer; FastAPI and Uvicorn; argon2-cffi and itsdangerous (login); dnspython (mailbox DNS check); structlog logs (JSON, one request id per HTTP request, redaction of secrets and personal data; see CLAUDE.md and the manual, section 13a); tldextract; UUIDv7; pytest, ruff and mypy; pre-commit; GitHub Actions running on SQLite and Postgres. The web app uses React, TypeScript and Vite, with Tailwind, TanStack Query and Router, small hand-written components in the shadcn style, a client generated by openapi-typescript and openapi-fetch, and Playwright for the browser test.

## 6. Schema

Schema v1 started at 17 tables in five areas; the SaaS tables bring it to 35. The company row is the lead. See [technical/data/schema.md](technical/data/schema.md) for every table, and [technical/data/migrations.md](technical/data/migrations.md) for how it got here.

| Area | Tables |
|---|---|
| Tenancy and configuration | `workspaces`, `campaigns`, `mailboxes`, `country_policies`, `suppressions` |
| Intake | `import_batches`, `import_rows` |
| Accounts and people | `companies`, `contacts`, `contact_emails`, `notes`, `consents` |
| Outreach | `messages`, `inbound_messages` |
| Runs, cost and audit | `runs`, `provider_calls`, `events` |

## 7. Lifecycles

Every lifecycle, copied from the code with a diagram, is in [technical/hld/state-machines.md](technical/hld/state-machines.md); the full layered safety model is in [technical/hld/safety-model.md](technical/hld/safety-model.md). This section keeps the product-level summary.

**Workspace status** (Phase 6a; `outbound/domain/enums.py::WorkspaceStatus`): `active` → `paused` (a platform admin stopped its engine; people can still sign in and read) or `suspended` (nobody can use it) → `pending_deletion` (restorable until due) → `deleted` (a tombstone; cost history keeps its key). A workspace past its plan's access date is `active` but read-only (a quota check, not a status).

**Deleting a customer** (2026-11-18): a platform admin types the customer's name to delete it. It moves to `pending_deletion` at once (closed to its members, everyone signed out, the engine stopped) and can be restored for **30 days**, or deleted at once with *now*. When due, the worker purges its leads, people, emails, runs, events, campaigns, mailboxes and their secrets, suppressions, country rules, open invitations, join requests and notifications; the workspace row stays as a `deleted` tombstone with its plan, grants, usage, vendor-call costs (answers and links blanked) and audit log. **Members keep their accounts.** A person whose only workspaces are deleted cannot start one themselves: they ask the platform staff (*Ask for a new workspace*), and staff approve it (a new, empty workspace with them as its admin) or dismiss it, from the console's Overview.

**Company status** (the runner routes on this alone)

| Status | Meaning | Moves to |
|---|---|---|
| `new` | Passed intake with a confirmed domain | `researched`, `failed` |
| `researched` | People, country, legal entity, answers and fit score saved | `qualified`, `disqualified`, `held` |
| `qualified` | Passed the fit gate and the country policy | `contacts_found`, `held`, `failed` |
| `disqualified` | Fit below the campaign minimum. Manual leads bypass this gate, but the score is still recorded | `qualified` on operator override |
| `contacts_found` | 2–3 people ranked against the target titles | `email_ready`, `held`, `failed` |
| `email_ready` | The top usable contact has a safe-to-send email | `copy_ready`, `held`, `contacts_found` (operator picks someone else) |
| `held` | Waiting on someone; `hold_reason` says why | The status it was held from |
| `copy_ready` | Touch 1 passed the linter or was flagged for review | `approved`, `rejected`, `contacts_found` (operator picks someone else; the email is cancelled) |
| `approved` | An operator approved touch 1 | `in_sequence`, `held`, `contacts_found` (operator picks someone else; the email is cancelled) |
| `in_sequence` | Touch 1 drafted or sent; follow-ups scheduled | `replied`, `completed`, `contacts_found`, `suppressed` |
| `replied` / `completed` / `rejected` / `suppressed` | Final states | — |
| `failed` | A stage could not go on; `failed_stage`, `last_error` and `failure_kind` (`error`, `no_person`, `no_email`) are stored | That stage's input status, on retry |

A hard bounce or a referral sends an `in_sequence` lead back to `contacts_found`. Country policy is checked again before every draft or send.

Two rules come from the transition tables in `outbound/domain/state_machines.py`:

- **Releasing a hold** resumes at the stage that held it, fixed by `hold_reason`: `catch_all_resolving` and `catch_all_unverified` go back to `contacts_found`; `consent_required`, `country_unknown` and `entity_unknown` go back to `researched`; `needs_operator` has no default, so the operator chooses.
- **A retry after `failed`** restores the input status of the stage that failed. Only research, gate, contacts, email and copy can fail a lead. Deliver and sync leave the lead where it is and try again an hour later.
- **Back-off and tries.** A step that broke (`failure_kind = error`) waits 15 minutes times the number of attempts so far before a tick (the worker's, every 15 minutes, or `outbound tick`) retries it, at most **5 times** (`domain/outcomes.py::ERROR_TRIES`). "Nobody to write to" (`no_person`: no decision-maker found or confirmed; `no_email`: people found, no address proven) is an answer, not a breakage: it is asked again **24 hours** later, at most **3 times** (`OUTCOME_TRIES`), and then the lead is screened out. The operator can retry at once from the CLI or the lead page, or press Find people again / Find email again.
- **A hold can start at `qualified`, `email_ready` and `approved` too.** If the country rules change after approval, or delivery finds the email is no longer safe (an opt-out, a bounce, a suppressed address), the lead is held with the reason and its approved email is withdrawn; once released it is checked again and gets a fresh first email. Nothing is retried silently.
- **Guards before every stage.** A suppressed domain moves the lead to `suppressed`. A country rule that now blocks or needs a person holds the lead (`needs_operator` for a block) where the lifecycle allows a hold, and otherwise defers it: a rule can come back into force (a skip revoked, the workspace switch turned back on), so it never ends a lead for good. A lead that has used its per-prospect budget fails with that reason.

**Message state:** `generated → approved | rejected → drafted → sent → bounced`. A message can become `cancelled` at any point before it is sent. In Phases 2–4, `sent` is set by the Sent-folder sync.

**Email status:**

| Status | Safe to send? |
|---|---|
| `valid` | Yes |
| `catch_all_resolved` | Yes |
| `unverified` | No |
| `catch_all_pending` | No — the resolver is working; the lead is held as `catch_all_resolving` |
| `catch_all_unverified` | No — held unless `safe_to_send_only` is turned off |
| `unknown` | No |
| `invalid` | No, and never retried |

**The operator can skip the check for one address** (`contact_emails.verification_skipped`, with a reason in the `email_verification_skipped` event): the address is then sendable whatever its status, even `invalid`, and no verifier or finder is called for it. Suppression still applies.

**Revisions on Review.** The operator can ask the writer model to rewrite a waiting email with free-text instructions (tone, length, facts to add; `POST /api/review/{id}/revise`). It revises the text as it stands in the editor, never sees or changes the footer (code puts it back), treats the operator's facts as true, and returns the text and its lint report without saving; approval stores it as the operator's version (`final_body`, with its edit distance). The request is recorded as a `revision_asked` event; the call goes through the meter, attributed to the lead.

**Approval confirms every skip.** An email that relies on a skipped check (the country rule skipped for the lead or switched off for the workspace, an address used without proof, or a person a search could not place and the operator confirmed) is approved only with an explicit acknowledgement (`acknowledge_skips`; the Review screen's tick box, or `--acknowledge-skips` on the CLI), recorded in an `approved_with_skips` event. Approval also refuses a suppressed address. **Automatic sending (Phase 5) must never send a message that relies on a skipped check**; such a message always waits for a person.

## 8. Pipeline stages

Sequence diagrams for every stage, with exact code citations, are in [technical/hld/pipeline-flow.md](technical/hld/pipeline-flow.md) and the stage [LLDs](technical/README.md#low-level-design). The email stage now checks the [verified lead directory](technical/lld/lead-directory.md) first (6g), and pipeline stages are now gated by [AI credits](technical/lld/plans-credits-and-admin.md) as well as by the budget per lead.

| Stage | Moves | What it does | Paid calls |
|---|---|---|---|
| 1 Intake | import row → `new` | A service, not a runner stage: called by `outbound targets`, the Targets screen and the webhook. Resolves the anchor to a root domain, normalises, deduplicates, checks suppression, and keeps operator notes and priority. Searches happen before the transaction; one transaction writes the batch | Tavily, only for rows with no domain |
| 2 Research (LangGraph) | `new` → `researched` | A supervisor dispatches up to four workers. **Site and trigger:** home, about, team and news pages. **Compliance and legal entity:** ISO country; UK incorporation from the site footer, then Companies House. **Campaign signals:** the campaign's research questions plus hiring and tech-stack signals. **Persona discovery:** people with titles and LinkedIn URLs from the team page (never from other sites' pages when the site could not be read), or one public LinkedIn-title search if there is none; skipped if the operator gave a contact. Every person a search finds is *placed* (`domain/placement.py`): *works here* when their profile names exactly this company (not "Five Iron Golf" for "Golf") or the company's own site names them; *not here* when the profile names another company, or only their own name matches the company's (a surname, "Aiir Consulting"); otherwise *unsure*, and one model call per lead reads the unsure ones' public headlines and may say *not here* only when the text names another employer. *Works here* is a candidate, *unsure* is `unconfirmed` (not worked on until the operator confirms them, with the reason shown), and *not here* is kept as `not_here` so a rerun does not add them back, and is never worked on. The operator can set anyone aside or bring them back, and **Check who works here** repeats the check on a lead's people; anyone the operator confirmed, added or wrote to is never re-judged. People without a profile link are looked up on LinkedIn **five names per search** (`find_linkedin_many`, at most ten people, so two searches instead of ten); a hit counts only when its headline is the same person and does not place them at another company. The site worker runs first and returns the company's own name, which the engine saves (unless the operator set one) and the other workers search with. **News:** the site worker also names the company's sector; then two news searches run (Tavily `topic=news`): the company by name over the last 180 days and its market (`<sector>` with regulation, tender, funding, acquisition) over the last 90. Only dated hits that name the company are kept; the model picks up to 3 company items and 2 market triggers by number (headline, date and link always come from the search result, never from the model). A failed news search never fails the lead. News searches are cached for 7 days, other searches for 30. Then fit is scored with a reason. The legal-entity worker is plain code, not a model | 4–6 Tavily credits (two of them news searches), 1–4 LLM calls (site with its people; news with the research questions; fit; and settling unsure people only when a search found some) |
| 3 Gate | `researched` → `qualified` / `disqualified` / `held` | Applies the campaign fit minimum (manual leads bypass it) and the country policy | — |
| 4 Contacts | `qualified` → `contacts_found` | Ranks the people found against the target titles, then by seniority. A person the operator chose (added them, gave their address, or recorded their consent) comes first, in the order the operator left them. Research has already made the one public search. With a model, this step also writes **LinkedIn drafts**: for the top three confirmed (`candidate` or `active`) decision-makers who have a LinkedIn profile and no draft yet, **one model call for all of them** writes each a connection note (at most 200 characters) and a follow-up message (60–100 words), checked by `domain/linkedin.py::lint_linkedin`; one more call rewrites only the pairs that fail; a pair that still fails is kept with its issues. This runs before any email address is looked for. A model error never fails the lead; with nobody to rank, the lead fails with a reason | 0–2 LLM calls |

**Acting on many leads at once** (Needs attention): `POST /api/companies/retry` sends each failed lead given back to its own failed step and `POST /api/companies/release-holds` releases leads held only by the operator's own choice (`linkedin_contacted`); both skip a lead that changed instead of refusing the batch, and queue one run so the work starts now. Holds that need a fix per lead (country, consent, company type) have no bulk release.

**LinkedIn is a manual channel.** The drafts (`linkedin_messages`, one row per person) are for the operator to copy into LinkedIn; nothing is ever sent or automated there. Marking one *sent* is final and holds the lead's email (`hold_reason` `linkedin_contacted`, released to the email step) so a person is not contacted on two channels at once; an email already in the mailbox or sent is not held. The copy step then tells the writer the person was already messaged. Drafts exist only for people who passed the gate and are confirmed to work at the company; forgetting a person deletes them.
| 5 Email | `contacts_found` → `email_ready` / `held` | Per contact, top 3: an address already held, then one published on the company site that fits the person, then the cached pattern (one address), then each finder in order, verifying every result. Invalid: next finder, then next contact. Catch-all: sent to the resolver. The chosen address's provenance is checked against the country policy before the lead moves on | Finder, verifier and resolver credits |
| 6 Copy (LangGraph) | `email_ready` → `copy_ready` | The writer model (`LLM_COPY_MODEL`, else `LLM_MODEL`) writes the body from a brief: open with the company's own news, else a fact from its own site, never industry news or another company's, say what it means for them, one relevant thing the sender has done, one clear ask fitting the sender's `outreach_goal`, in a person's voice. It sees the research, the operator's notes, recent operator edits, and up to four past emails of the operator's as voice reference (labelled not to be copied). Code adds the greeting (`sender_profile.greeting`), signature and the country footer (a blank field the footer needs fails the lead before any model call). The checks allow up to 2 rewrites; a draft that still fails goes to review flagged, and a person approves a flagged email only after saying they read the flag or by editing it. `messages.snippets` keeps the subject, the source url and the news item it opened with, which Review shows | 2–6 LLM calls |
| 7 Review | `copy_ready` → `approved` / `rejected` | By CLI (`outbound review`) or the web review queue. Edits are stored next to the generated text with their edit distance; an edit that removes the footer is refused | — |
| 8 Deliver | `approved` → `in_sequence` | Re-checks the full safe-to-send rule, then drafts over IMAP (Phases 2–4) or sends through the gateway within the send window (Phase 5). The draft's Message-ID is derived from the message and the mailbox is checked first, so a crash cannot leave a duplicate draft | Mailbox |
| 9 Sync and watch | `in_sequence` → final status, or back to `contacts_found` | **Sent sync:** Message-ID, send time and final body. **Inbox:** each message is classified; the next touch is scheduled and written just in time | LLM classifier, only when headers are not enough |

Cross-cutting rules:

- One failing lead never stops a run.
- A rerun repeats no paid call.
- Follow-ups are not drafted automatically until Phase 4.
- Due work is driven by `next_action_at`.
- Work that is not a stage runs as a **tick job**: the catch-all poller (releases leads held as `catch_all_resolving` when the resolver answers) and the Sent sync. `outbound tick` runs retries, then the jobs, then the pipeline.

## 9. Intake

| Anchor | Resolution | Stages skipped |
|---|---|---|
| Domain or website | Reduced to the registrable root domain | None |
| Company name, optionally with country or notes | One Tavily search for the official domain. The website's name must hold the whole company name ("tatapower.com" for Tata Power, not the group's "tata.com"); if confidence is below 0.8, the row waits as `needs_confirmation` | None, once confirmed |
| Contact email | Domain taken from the address; stored as `operator_given`. A free-mail address is accepted only with `allow_personal_domain` | Email finding (the address is still verified) |
| Person and company | Company resolved as above; the person is stored at rank 1 | Persona search |
| LinkedIn profile URL | Stored, never scraped. A public search on the profile slug fills in name, title and company | Persona search |

Channels:

- **Phase 2:** CLI (CSV/XLSX file, `--company`, `--validate-only`).
- **Phase 3:** web quick-add, file upload with preview, domain confirmation, editing saved targets, and the signed intake webhook.

Modes are `manual`, `discovery` and `mixed`. Discovery also starts by itself: every worker pass (15 minutes) queues an ordinary discovery run for 10 companies for the active campaign when it describes its ideal customer and its last discovery run is older than a day divided by `auto_discovery_per_day` (default 4, so 6 hours), unless a run is already queued or running, a discovery run a person started began or ended less than `AFTER_PERSON_HOURS` (6) hours ago (any campaign; reason `recent_run`, so an automatic run never follows a person's own search within minutes), the campaign has 10 or more leads still before their email, the workspace has fewer than 4 AI credits left (one lead's research), Review already holds `auto_discovery_review_limit` (default 50) emails, or the workspace setting `auto_discovery` is off (default on). The run is the same run a person starts, with its page, candidates, cancel button, credits and spend limits, and carries `automatic` in its params. The Runs page lists the runs a person queued or imported and these discovery runs; the worker's sync runs and its own timer pipeline passes (no `mode` in their params) are not listed, though each can be opened by its id. Discovery works from the campaign's brief and looks in every source that suits it: start-up directories when the brief is after start-ups (Y Combinator, matched by place including India's start-up cities; and the Tech.eu Funding Explorer, European start-ups by recent funding round, when the brief's regions include Europe or a European country), the UK register (Companies House advanced search by SIC code, active companies, plcs and LLPs) for a UK brief with industry codes, Exa company search and lookalikes of example customers and qualified leads when its key is set, and pages that list many such companies (rankings, funding round-ups, cohorts, member lists), found by web search and read by a model for the companies they describe; every region of the brief gets at least one of these searches aimed at it (a US and India brief also searches for lists of Indian companies). Sources whose leads passed the fit gate most often in the last 90 days are asked first and for more (half to double the usual), shown on Reports as *Where good leads come from*. Discovery settles as it goes: as each source (and each article search) answers, what it found is merged, set aside if already screened for the campaign, already a lead or already settled by this run (by website or by name), and screened against the brief in batches of ten; each batch's companies are saved with their verdict at once, so a person watches them arrive on the run's page and on the onboarding step. Once the run has added its count it asks no further source: it takes the first good fits, not the best of everything, which is acceptable because sources are asked in order of past yield (ADR 0031). Between sources and batches the run beats its heartbeat (so the worker does not fail a long discovery as stale) and records what it is doing (`phase`: looking, screening, then researching once the pipeline works the new leads); it stops when a person cancels it (the pipeline is then not started and the run stays cancelled) or when AI credits or a spend limit run out (companies not yet screened are not saved, so a later run finds them again). The model says what each company is to the seller (buyer, vendor to the buyers, competitor, investor, adviser or media, unclear) and scores it: only a buyer fits (an unclear one needs 60 or more), so a vendor never gets in on a middling score. Only fits become leads, best first, up to the run's count. Fits over the count wait for the next run. A company's website is taken from its source, from a link on the page that named it (when the link's domain is the company's name, or it says the name and goes to a front page), or from a search for its name and then its homepage: a site whose domain is the company's name is taken; otherwise a model picks the company's own site from the likeliest results by number, or none. A company with no confirmed website is kept but not added, looked at once more by the next run, and dropped if still none ([ADR 0032](technical/adr/0032-discovery-roles-and-website-picks-by-closed-choice.md)). Every company is kept with its verdict and reason, shown on the run's page, where a person can make one a lead ([ADR 0031](technical/adr/0031-multi-source-discovery-screened-before-intake.md)). A source's page title is never a company's name: names come from the directory or the page's text, and research replaces them with the site's own. Suppression always wins. A re-submitted domain merges into the existing company: notes are appended, and conflicting values become events.

## 10. Frontend (Phase 3)

| Screen | Purpose |
|---|---|
| Review queue | Generated email shown next to the research and the lint report; edit, approve or reject (edits are captured) |
| Targets | Quick add from any anchor, upload with preview, confirm domains, edit saved targets, assign a campaign |
| Leads | Filter by status or hold reason; timeline from `events`; waterfall inspector from `provider_calls`; operator and engine values side by side |
| Guided tour | First-visit walkthrough of every screen: Next, Back, Skip section, End tour; restart from the header. Steps are data in `web2/src/tour/steps.ts`; kept current by a rule in CLAUDE.md and an e2e test (`web2/e2e/tour.spec.ts`) |
| Lead page | Research again (back to `new`: research, gate, people, email and copy run again; a waiting or approved email is cancelled; operator values kept), edit (including a new address, kept beside the old one), add a person (with consent; the same name updates the existing person), record consent (once per basis), write to someone else (cancels the waiting email), remove a wrong match (refused once written to), suppress, delete (typed domain, refused once emailed), release. A release of a country-rule hold is refused while the cause is unchanged, so a lead never loops through the same hold |
| Lead journey | One lead's story: origin (import row and batch), eight stages with state, details, incidents and vendor calls, built by `services/journey.py` from existing rows; read-only (`GET /api/companies/{id}/journey`), no schema change |
| Runs | Start, watch or cancel a run; spend against budget |
| Settings | Sender profile, campaigns, country policies, suppression list, mailbox with DNS check |
| Replies (Phase 4) | Inbound messages by category, suggested answers, export of positive replies |
| Sign-in, invitations, onboarding (6b, 6c) | Public pages outside the app shell. A wizard: workspace details, company profile, sender identity, mailbox with DNS health, first campaign, first leads |
| Settings (6c onward) | Sections: Account (profile, password, sessions) and Workspace (general, company profile, mailboxes and senders, deliverability, compliance, team, plan and usage, integrations, data and privacy) |
| Admin console (6d) | `/admin` for platform roles: overview, customers (AI credits, grants, access, features, members, mailboxes, activity), users, plans and the credit rate (superadmins edit), vendors and keys with model charges, directory, settings, audit log. Customer use shows in AI credits, with what it cost the platform in dollars beside it for staff. A customer's *Getting started* card (2026-12-03) shows staff, as counts only, how a new customer is getting on and suggests a playbook message (`docs/CUSTOMER_PLAYBOOK.md`) to copy and send by hand; the app sends nothing |

Rules:

- No business rules in the browser.
- Every write sends the `row_version` it read; a stale one gets HTTP 409.
- The API client is generated from OpenAPI (`npm run gen:api`); CI fails if it is out of date.
- Account deletion: a person deletes their own account in Settings → Your account (with their password), and a superadmin deletes any account in the console. It is a hard delete: memberships, sessions, notifications and join requests go with it, the mailboxes they connected are disconnected and their credentials erased, and a workspace where they were the only member is suspended (its data stays). It is refused for the last admin of a workspace that has other members and for the last superadmin. The audit log keeps the user id, never the name or address.
- Sign-in (Phase 6b): people sign in with an email and password (Argon2id, at least 15 characters) into server-side sessions the server can revoke. The cookie holds only a random token: HttpOnly, SameSite=Strict, and `__Host-` over https. Every write also carries an `X-Requested-With` header. Failed sign-ins are throttled per client and per account, and the answer never reveals whether an account exists.
- Accounts exist only by invitation: platform staff create a customer and invite its first admin (`POST /api/admin/customers`); workspace admins invite their own people. Invitation links last 7 days and reset links 30 minutes; both are single use and stored as hashes.
- Every request names its workspace in an `X-Workspace-Id` header (a person in one workspace may leave it out). Every route declares one permission (`require(...)` in `api/deps.py`); a test fails any route that declares none. App URLs carry the workspace (`/w/{slug}`).
- What a person does is recorded as `user:<id>`; the intake webhook as `integration:webhook`. Both count as operator input (rule 7).
- Errors are problem-details responses (RFC 9457) with stable codes.
- The API never runs the pipeline in a request: it queues a run and `outbound worker` executes it.
- FastAPI serves the built app, so production is two processes: `outbound serve` and `outbound worker`.
- Deployment: one Docker image, run as three containers (`migrate`, `api`, `worker`) in the compose project `outbound` on a shared GCP VM, reaching Supabase Postgres as the least-privilege `outbound_app` (and `outbound_platform` for the worker's cross-workspace reads) rather than the table owner. See [technical/operations/deployment.md](technical/operations/deployment.md) and [technical/operations/release-and-rollback.md](technical/operations/release-and-rollback.md).

## 11. Compliance and deliverability

These summarise the research. They are not legal advice: a lawyer confirms the policy table before automatic sending is switched on.

| ISO | Rule | Engine behaviour |
|---|---|---|
| US | CAN-SPAM opt-out regime | `allow_with_footer`: sender identity, postal address, opt-out |
| GB | PECR: corporate subscribers (Ltd, PLC, LLP) only | Allowed only when `legal_entity_type = corporate_subscriber`; otherwise held. Footer includes registration details and data source |
| DE, AT | UWG §7: prior consent required, even B2B | `block`, unless a consent record exists |
| FR, NL, IE, SE | B2B legitimate interest | `allow_with_footer`, once a lawyer has reviewed the country |
| Other EU | Varies | Held until reviewed |
| CA | CASL: implied consent via conspicuous publication | Only with `publicly_published` or `operator_given` provenance |
| IN | DPDP: consent-based | Held unless consent is recorded (for example, an expo card) |
| Unknown | — | Held as `country_unknown` |

**The operator can switch the country rules.** The platform's staff decide first whether they apply at all (decision 47: off by default). Where they are on: For one lead, `companies.policy_skip_from` skips the rule from a stage onward (`gate`, `contacts`, `email`, `copy`, `deliver`); a tail, never an arbitrary set, so no stage contradicts a later one. A lead the rule stopped resumes at the stage that stopped it; the skip can start there or earlier. For the workspace, `settings.country_policy_enabled` (default on) switches them all off. Either way the decision is ALLOW with `skipped` recorded, suppression still applies, and the footer follows `settings.footer_enabled` (default on): the country's footer, or a short default with the sender's address and an opt-out line. Every country-rule change, removal and skip is an event.

Consent belongs to a person. Before a recipient is chosen (the gate, the runner's guard), anyone's consent at the company keeps the lead moving; once the email, copy or deliver step names the recipient, only *that person's* consent counts, so someone else's consent never allows writing to them.

Operator tasks: keep a legitimate-interests assessment on file, name a grievance contact for India, and record every consent with its evidence.

**As a SaaS (Phase 6):**
- **Roles:** the platform is each customer's *processor*, and the customer is the controller of its prospects' data.
- **Before the first outside customer:** Terms, an Acceptable Use Policy, a Privacy Policy, a click-through DPA (GDPR Art. 28, with SCCs) that names the lead directory, and a sub-processor list (DeepInfra included).
- **Country rules** are off unless the platform's staff switch them on (decision 47); then each customer decides, starting from our defaults.
- **The lead directory (6g)** makes the platform its *controller*, and probably a data broker under some US laws. Before the public launch, counsel signs off on [6f](phases/phase-6f-launch-readiness.md):
  - a legitimate-interests assessment and a DPIA;
  - Art. 14 notices to each person;
  - US broker registration and California DROP;
  - vendor terms, Hunter's first.

**Deliverability**

- Use a separate sending domain.
- Preflight before the send switch can be turned on: SPF valid with at most 10 lookups, DKIM resolves, DMARC set to `quarantine` or `reject` with `rua`, domain isolation, and 14–21 days of warm-up.
- Daily cap ramps from 10–20 to about 50 over roughly four weeks.
- Send window as in decision 9, with 45–120 s random gaps (drafts have none).
- Plain text, no tracking, no links in touch 1.
- Breaker: ≥3 hard bounces per 100 sends, or ≥2 in 24 h. A soft bounce is retried once after 48 h.

## 12. Providers and cost

Each vendor's endpoints, mapping, prices, cache and live-check status are in [technical/integrations/](technical/integrations/README.md), including the two new mailbox gateways (Microsoft Graph, Gmail API) and the platform's own vendor-key store.

The research estimated about $0.06–0.07 per prospect plus LLM tokens, but that assumed a cheap pay-as-you-go finder. The vendors' own docs show no such finder API: **OrbiSearch is verify-only, and ZeroBounce's finder costs 20 credits (about $0.16) per address found.** The $0.50 ceiling should still hold, at roughly $0.17–0.20 per prospect with ZeroBounce finding and a cheap verifier, but the cost of the finding step is now the number to beat. The Phase 0 bake-off measures real accuracy and cost per safe email, and also tests other API finders (Anymail Finder and Findymail advertise one; neither is evaluated yet).

| Role | Candidates | Pricing (vendor pages, 2026-10-16) |
|---|---|---|
| Search, research, persona | Tavily Free | 1,000 credits/month; about 3–4 per prospect |
| Finder | Icypeas, Anymail Finder (pay per address found; adapters built, not checked live); Hunter, ZeroBounce | Icypeas: $19 for 1,000 credits that do not expire. Anymail Finder: $29 a month for 400. Hunter: 50 free credits/month, then a monthly plan. ZeroBounce: 20 credits per address found ($0.39 at its smallest pack) |
| Verifier | MillionVerifier (built 2026-11-20, not checked live), MyEmailVerifier, OrbiSearch, ZeroBounce, Hunter | MillionVerifier: $39 for 10,000 credits that do not expire; catch-all and unknown not charged. MyEmailVerifier: 100 free/day, then $0.0038. OrbiSearch: $0.003 at its $30 pack (0.2 credit a check). ZeroBounce: $0.008 |
| Catch-all resolver | BounceBan (built 2026-11-20, not checked live; needs its written approval for use inside our product), OrbiSearch, Scrubby, Enrichley | BounceBan: one credit a check, price to confirm (about $0.004–0.005). Scrubby: 200 free credits, price otherwise not public. Enrichley: from $59 per 5,000 credits |
| LLM | Any OpenAI-compatible endpoint: Anthropic, OpenAI, Gemini, Ollama, GitHub Copilot, or a custom host. **In use: DeepSeek served by DeepInfra** (`openai_compatible`; prompts held in memory only, no training, per DeepInfra's documentation) | Per token; prices per model in `LLM_PRICES` (3b B5: set them for the DeepSeek model) |
| UK registry | Companies House | Free, rate-limited; optional (without it, UK leads rely on incorporation markers on the site) |

**Vendor review, 2026-11-20.** A research pass on what a few customers can afford, checked against the vendors' own pricing and terms pages, found a chain with no monthly subscription: Icypeas then Anymail Finder to find, MillionVerifier to verify, BounceBan for catch-alls. The same pass read the terms: Icypeas and Anymail Finder allow results to be used inside a customer's own product (Anymail Finder also allows keeping them in our own database to serve other users); BounceBan needs written approval; the research reported that ZeroBounce, Prospeo and Enrichley forbid it (not rechecked by us). OrbiSearch now has a finder API, but it charges for every search, found or not. **The default chain in `outbound/config.py` is unchanged** until the bake-off has run on the new chain. Each vendor's page records what was read and what is still to confirm.

Default prices live in `outbound/providers/pricing.py` (at each vendor's smallest pack since 2026-11-20) and can be overridden with `PROVIDER_PRICES`; monthly caps per provider are set with `MONTHLY_CAPS_MICRO_USD`; the per-prospect ceiling is the workspace setting `budget_per_prospect_micro_usd`. The meter refuses a call before it would cross a cap and records the refusal.

**From Phase 6d:**
- Vendor keys, prices, caps, the finder chain and the model settings move from the environment into the database: `platform_credentials` is encrypted, and `platform_settings` holds the rest.
- Admins see and replace them in the console, and a change applies without a restart.
- Caps become per customer (the plan) and per platform (a tick job pauses a vendor at its cap).

**From 6g:** the verified lead directory is the free first link of the email waterfall, so a verified, fresh address replaces a finder lookup.

## 13. Delivery phases

| Phase | Scope | Gate |
|---|---|---|
| [0 Fix and bake-off](phases/phase-0-fix-and-bakeoff.md) | Stop duplicate drafts, repo hygiene, provider ports and adapters, vendor bake-off | A rerun makes no duplicate drafts; the waterfall chain is chosen from data |
| [1 Schema and persistence](phases/phase-1-schema-and-persistence.md) | 17 tables, migrations, repositories, state machines, policy seeds, legacy import | Migrations pass on SQLite and Postgres; the 10 xlsx rows are imported |
| [2 Engine on the CLI](phases/phase-2-engine-on-cli.md) | Providers, runner, all stages through drafting, Sent sync | 8 of 10 emails sent without edits; a rerun makes zero paid calls |
| [3 API and web app](phases/phase-3-api-and-web-app.md) | FastAPI, React app, intake webhook | Nothing reaches the mailbox without approval in the web app |
| [4 Close the loop](phases/phase-4-close-the-loop.md) | Follow-ups, reply triage, bounces, referrals, opt-outs, forget, reply webhook | A reply stops the sequence; a referral becomes a new contact |
| [5 Automated sending](phases/phase-5-automated-sending.md) | Gateway, send window, breaker, preflight | Switch turns on only after gates 2 and 4, warm-up, and legal sign-off |
| [6 SaaS alpha track](phases/phase-6-saas-ready.md) | Overview of 6a–6g | A second workspace runs with no data crossover, even with application scoping bypassed |
| [6a Tenancy foundation](phases/phase-6a-tenancy-foundation.md) | Composite FKs, row-level security, least-privilege roles, services per request, multi-tenant worker | Isolation holds with scoping patched out; the suite passes as `outbound_app` |
| [6b Identity and access](phases/phase-6b-identity-and-access.md) | Users, invitations, password reset, sessions, roles, superadmin, `/w/{slug}` | Every route tested against every role |
| [6c Onboarding and mailboxes](phases/phase-6c-onboarding-and-mailboxes.md) | IMAP, Graph and Gmail adapters, encrypted credentials, sender identity, onboarding | A customer drafts into its own M365 and IMAP mailbox from the browser |
| [6d Plans, limits and admin](phases/phase-6d-plans-limits-and-admin.md) | Per-step credits, grants, access time, resumable leads, vendor keys, admin console | Free plan 5+5 enforced and resumable; two pilot customers |
| 4a (from Phase 4) | Opt-out and hard-bounce handling, before the alpha | Opt-outs and bounces suppress and cancel |
| [6g Verified lead directory](phases/phase-6g-lead-directory.md) | Shared verified facts, first link of the waterfall, reports and reconfirmation | A verified fact saves another customer a paid lookup |
| [6e Billing](phases/phase-6e-billing.md), [6f Launch readiness](phases/phase-6f-launch-readiness.md) | After the alpha: payments; MFA, support role, CASA, directory legal steps, penetration test | Their checklists |
| [7 Later](phases/phase-7-later.md) | The backlog: everything deliberately left out, each with the need that would pull it in | None until an item is scheduled |

**Order:** 3b → 6a → 6b → 6c → 6d → 4a → **alpha** → 6g in parallel with the rest of 4 → after the alpha, 6e → 6f → 5. Phase 7 items are scheduled only on a measured need.

## 14. Testing and quality bar

How the code is tested, and where each rule below is proven, is in [technical/quality/testing-strategy.md](technical/quality/testing-strategy.md).

- **No network calls in CI.**
- **Layers tested:**
  - schema (migrations up and down on SQLite and Postgres; every constraint);
  - domain (every allowed and disallowed transition; policy per ISO code; linter);
  - repositories (workspace scoping, `manual_fields`, `row_version`, forget);
  - providers (Metered cache, caps and cost; adapters against recorded responses);
  - stages (waterfall order, catch-all path, intake anchors);
  - runner (kill and rerun);
  - mailbox fixtures (Sent matching, reply categories);
  - the whole pipeline end to end with fake vendors (targets to draft, rerun at zero cost);
  - API (every endpoint, auth, the 409 conflict, webhook signature and replay);
  - the browser loop (Playwright against a real server and worker with fake vendors).
- **Copy gate:** 8 of 10 touch-1 emails sent without edits, measured automatically by comparing `generated_body` with the body the Sent sync finds.
- **Enrichment gate:** the share found, the share verified safe, wrong answers, and cost per safe email over 30 known contacts.
- **Code gate:** ruff and mypy clean (strict on `domain`), typed public APIs, CI green before merge.
- **SaaS gates (Phase 6):**
  - an isolation suite calling every route with another workspace's ids;
  - the whole Postgres suite run as `outbound_app`, also with application scoping patched out;
  - a catalog test of every row-level-security policy and grant;
  - a role × route permission matrix, failing any route without `require`;
  - per-step charging and resume tests;
  - mailbox adapter contract tests (IMAP, Graph, Gmail);
  - privacy tests for the lead directory.

## 15. Risks

Known technical defects and gaps (not product risks) are tracked in [technical/tech-debt-and-risks.md](technical/tech-debt-and-risks.md).

| Risk | Mitigation |
|---|---|
| Vendor figures differ from the research | Bake-off first; every vendor sits behind one port |
| Many catch-alls stay unresolved | The resolver handles most; the held share is tracked from Phase 2 |
| Public LinkedIn search is still personal data | Legitimate-interests assessment, no scraping, a forget action |
| The Sent sync matches the wrong message | Match on recipient, subject and time window; an ambiguous match holds the follow-up |
| UK legal-entity detection misses a company | Companies House as a second source; operator can confirm by hand |
| A country rule is misread | Lawyer review before Phase 5; anything unknown is held |
| Scope creep | Deferred items stay deferred until a measured need appears |
| Supabase's Data API exposes the tables (found 2026-10-23) | **Closed:** migration 0009 revokes the `anon`/`authenticated` grants, and `outbound/db/isolation.py` refuses to start in production if they ever come back |
| Row-level security silently bypassed | The app never connects as the owner; a startup self-check; the suite runs as `outbound_app` |
| No MFA in the alpha, and the superadmin can read every workspace | Few platform accounts, long passwords, shorter staff sessions, audit of every view; MFA and the removal of superadmin come first after the alpha (6f) |
| Vendor keys stored in the database | Encrypted, with the key in Doppler; platform-only access; reveals audited; versions kept for rollback |
| Google restricted scopes need verification and CASA | The alpha fits the 100-user cap of an unverified app; IMAP fallback; apply during 6c |
| The lead directory's legal footprint and vendor terms (Hunter) | Accepted for the alpha; source kept per fact; a switch stops sharing; counsel before the public launch (6f) |
