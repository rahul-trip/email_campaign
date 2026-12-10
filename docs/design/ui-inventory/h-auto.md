# H. What happens without a screen, and everything Outbound sends

Scope: the background worker and its passes, the path a lead takes and every status and hold, the shared lead directory, plans and AI credits, the ways work stops, the bell, every email Outbound itself sends, the intake webhook, public pages and privacy, and the command-line tools. For each item it says what it does, when it runs or who starts it, which setting controls it and where that setting is in the app, and what a person sees of it.

Screens are named as the other inventories name them: a-shell (shell, bell, banners, public pages), b-daily (Today, Emails ready, Failed leads, LinkedIn ready), c-leads (Leads, lead page), d-engine (Add leads, Runs, Run detail, Campaigns, Reports, Compliance, Settings), e-onboarding, f-admin (the console).

Code is cited as `path::Symbol`. Paths are under `outbound/` unless they start with `web3/` or `scripts/`.

---

## 1. The worker: one background process for every workspace

`worker.py::Worker`, started with `outbound worker` (`cli/serve.py::worker`). The API never runs the pipeline inside a request. It queues a run, and the worker picks it up.

### 1.1 Its loops

| Loop | How often | What it does | Controlled by | What a person sees |
|---|---|---|---|---|
| Queued runs | polled every 2 s | Claims the oldest queued run of a workspace and runs it: discovery first, if the run asked for it, then the pipeline. | Someone starts a run (Runs page, Add leads, onboarding, a chat app), or automatic discovery queues one. | The run on Runs and Run detail; the engine chip in the top bar ("Run queued", "Run in progress"); a bell notice when a run a person started finishes or fails. |
| Tick (the "15-minute pass") | every 15 min per workspace (`--tick-minutes`, default 15) | In order: retries of failed leads → the tick jobs (section 2) → the pipeline, but only if a lead is due. It also queues automatic discovery (section 5) first. | Nothing in the app. Server flag only. | A "sync" run on Runs for the jobs, plus a pipeline run if leads moved. Quiet passes start no pipeline run, so Runs is not flooded with empty runs. |
| Light check | every 2 min per workspace (`--check-minutes`, default 2) | One cheap query: is any lead due? If so, it runs the pipeline. A pass that moved leads is followed by another check at once. | Nothing in the app. | Pipeline runs on Runs; bell notices for drafts, hot leads and leads that need someone. |
| Heartbeat | every 60 s | Logs `worker_status` and saves threads, busy, queued, oldest wait and late ticks. | — | Admin console Overview, **Worker** card (f-admin). Customers see nothing, except the "stuck" banner (1.3). |
| Stale-run recovery | every 60 s | Fails a running run that has sent no heartbeat for 30 minutes, so the queue moves on. | — | That run shows as failed on Runs. |
| Platform jobs | once per tick interval (15 min), for the whole platform | See 1.2. | — | Staff bell and email; customer emails; directory figures. |

Capacity is set on the server only: `WORKER_THREADS` (6 workspaces at once) and `WORKER_LEAD_CONCURRENCY` (4 leads of one stage side by side). The worker carries each lead through every stage before taking the next (`lead_flow`). There is at most one piece of work in flight per workspace, and the workspace served least recently goes first. A workspace whose tick is more than a whole interval late gets its tick before its next queued run, so its mailboxes are still synced.

The worker works only for workspaces that are **active** and **within their access date** (`db/platform.py::_may_run`). A paused, suspended, deleted or expired workspace gets nothing: no runs, no tick and no mailbox upkeep (see the warning in section 10).

### 1.2 Platform-wide jobs (every 15 minutes)

Listed in `cli/serve.py::worker` under `periodic=`:

| Job | What it does | Who hears of it |
|---|---|---|
| `_enforce_caps` | Pauses a vendor that has reached its monthly cap (`platform_settings.vendor_caps`, in AI credits). | Staff: email and bell, "A vendor was paused: its monthly cap was reached". |
| `_credit_check` (`VendorService.handle_credit`) | Pauses a finder whose own account has run out of credit, and resumes it by itself once its balance shows credit again. | Staff: email and bell, "{vendor} ran out of credit and was paused" or "…has credit again and was resumed". |
| `NoticeService.run` | Sends the credit, access and grant emails to customers, and the staff notices (section 13). | Workspace admins by email and bell; staff by email and bell. |
| `DirectoryService.run` | Folds what runs observed into the shared directory, removes suppressed facts and deletes expired ones (section 8). | Nobody directly. The figures appear on admin **Lead directory**. |
| `ActivityNotifier.prune` | Deletes bell notices older than 90 days. | Old notices disappear from the bell. |
| `AdminService.purge_due` | Deletes for good every customer whose 30-day restore window is over. | Nobody is told. It leaves an audit row `customer_deleted`. |

A vendor key or model setting that staff change in the console reaches the worker on its next piece of work, with no restart (`services/vendors.py::LiveProviders`).

### 1.3 What a person sees of the worker

- **Engine chip** (top bar, a-shell): "Engine idle", "Run queued", "Run in progress", or "Run waiting for a worker" (red, once a run has been queued for more than 45 s). It reflects only runs. It does not say whether the engine is stopped or paused.
- **"stuck" banner** (a-shell): "…The worker is probably not running: start it with `uv run outbound worker`." This is a terminal command shown to customers. It also fires for a workspace the worker deliberately skips (one that is paused or expired), where the advice is wrong.
- **Admin Overview → Worker card** (f-admin): the heartbeat figures and "Nothing is being worked on until it reports again".
- Staff get a bell notice "Something broke: {where}" (at most once an hour per place and error type) when a run, a tick, a pipeline pass, a platform job or the worker itself crashes (`services/staff_alerts.py::StaffAlerts.error`). The API's own server errors raise the same alert (`api/errors.py`). The notice carries `facts` (what failed, error type, its message cleaned by `staff_alerts.py::error_message`, the place in our code from `code_location`, context, when, what to do), and the bell lists them when the alert is opened; platform jobs are named in plain words in `cli/serve.py` (the worker's `periodic` pairs).

---

## 2. The tick jobs (per workspace)

`pipeline.py::assemble` builds the list. A job is present only when its prerequisite exists.

| Order | Job (`name`) | Present when | What it does | Runs when the engine is stopped? |
|---|---|---|---|---|
| 1 | `credit_resume` (`services/resume.py::ResumeService`) | always | Releases leads parked for want of AI credits, and manual rows that arrived with no credits, oldest first, once credits exist again (new period, grant, bigger plan, extended access). | No |
| 2 | `catch_all` poller (`stages/email/poller.py::CatchAllPoller`) | a catch-all resolver is configured | Asks the resolver about leads held as "address being checked" whose wake-up time has come. An answer settles the address and sends the lead back to the email step. Polling is free. | No |
| 3 | `sent_sync` (`stages/sync.py::SentSync`) | a mailbox is connected | Reads each Sent folder and matches what was sent to our drafts (section 7.2). | **Yes** |
| 4 | `inbox_sync` (`services/inbox.py::InboxSync`) | a mailbox is connected | Reads each inbox for opt-outs and hard bounces (section 7.1). | **Yes** |
| 5 | `mailbox_health` (`stages/mailboxes.py::MailboxHealth`) | an OAuth mailbox (Microsoft 365 or Google) | Refreshes tokens that are about to expire. A revoked grant marks the mailbox `needs_reconnect` before a draft needs it. | **Yes** |
| 6 | `auto_approve` (`services/autoapprove.py::AutoApprover`) | always (does nothing unless switched on) | Approves cold leads' emails (section 6). | No |
| then | retries, then the pipeline | — | `Runner.retry_failed`, then `Runner.run_pipeline` if a lead is due. | No |

When the engine is stopped, only jobs 3–5 run (`runner/tick.py::UPKEEP`, `Tick.upkeep`).

**What a person sees:** each tick that runs jobs leaves a run of kind *sync* with per-job counts (Runs, Run detail). There is no screen that explains these jobs, and no per-job setting.

---

## 3. A lead's path through the pipeline

### 3.1 The stages

`pipeline.py::assemble`, `domain/state_machines.py`. Each stage takes leads in one status and moves them to the next. Before any stage the runner applies the same guards, in this order (`runner/guards.py::Guards.check`):

1. the do-not-contact list (the domain is suppressed → the lead ends as **Suppressed**);
2. whether the workspace may run (access, paused) → the lead waits, nothing is written;
3. AI credits for the lead's next part → the lead waits in place (3.5);
4. the country rule, re-read (only stages that guard it) → **Held**;
5. the per-lead budget (only stages that spend) → **Failed**.

| # | Stage | Takes leads in | Moves them to | What it does | Paid? |
|---|---|---|---|---|---|
| — | Intake | — | New | A company added by a person, a file, the webhook, a chat app or discovery becomes a lead (`services/intake.py`). Manual rows that arrive with no credits wait as pending import rows. | No |
| 2 | Research (`stages/research/stage.py`, LangGraph) | New | Researched | Reads the site, legal facts, news and people, finds LinkedIn addresses (never fetches profiles), settles who works there, and scores fit against the campaign brief. A discovered lead whose own site meets a rule-out stops after the site read. For a job seeker it also reads the company's job board. It shares what it found with the directory (8). | Yes: 4 credits, the first time research finishes |
| 3 | Gate (`stages/gate.py`) | Researched | Qualified, Disqualified or Held | Fit gate: score against the campaign minimum (default 60). A lead a person chose skips the gate but keeps its score. Then the country rule. | No |
| 4 | Contacts (`stages/contacts.py`) | Qualified | Contacts found (or Failed: nobody to write to) | Ranks the people by the campaign's job titles and seniority; only the top few are worked. With a model, also writes LinkedIn drafts for up to 3 people (`stages/linkedin.py`). | Model calls. The first LinkedIn draft charges the 6-credit "reached" part. |
| 5 | Email (`stages/email/stage.py`, `waterfall.py`) | Contacts found | Email ready, Held (catch-all) or Failed (no proven address) | Tries up to 3 people in rank order. For each: an address the operator gave → one published on the site → the learned pattern → common formats, kept only if a verifier proves them → the shared directory (free, first finder) → each paid finder in order. Every candidate is verified. A catch-all domain goes to the resolver. | Yes |
| 6 | Copy (`stages/copy/stage.py`, LangGraph) | Email ready | Ready to approve (copy_ready) | Writes touch 1 (50–90 words for a seller, 50–125 for a job seeker), lints it, adds the footer, and for a job seeker drafts the proof page. | Model calls. The first draft charges the 6-credit "reached" part. |
| 7 | Review (a person, or auto-approve) | Ready to approve | Approved or Rejected | `services/review.py`. Approving a job seeker's note publishes its proof page (14.1). | Rewrites use model calls |
| 8 | Deliver (`stages/deliver.py`) | Approved | In sequence | Checks everything again, then saves the email as a **draft** in the mailbox it is sent from. It never sends. This stage exists only when a mailbox is connected; without one, approved leads wait. | No |
| 9 | Sent sync and inbox (tick jobs) | In sequence | (no status change) | Marks the message sent when it appears in Sent, and handles opt-outs and bounces. | No |

Nothing in the code moves a lead to **Replied** or **Completed** (only the one-time legacy import writes Completed). A lead stays **In sequence** after it is sent and after the person replies. Follow-ups and automatic sending are not built (Phase 5).

### 3.2 Every lead status in plain words

Statuses are from `domain/enums.py::CompanyStatus`, labels from `web3/src/lib/status.ts`, buckets from `domain/outcomes.py::bucket_of`. The bucket decides which daily list a lead appears on.

| Status | Plain meaning | Seller label | Job-seeker label | Bucket |
|---|---|---|---|---|
| `new` | Added, not researched yet | New | New | Working |
| `researched` | Research done, waiting for the gate | Researched | Researched | Working |
| `qualified` | Fits the campaign and may be contacted | Qualified | Fits | Working |
| `disqualified` | Scored below the minimum | Disqualified | Does not fit | Screened out (a person can override it) |
| `contacts_found` | People ranked; looking for an address | Contacts found | People found | Working |
| `email_ready` | A proven address; writing the email | Email ready | Address found | Working |
| `held` | Waiting on something (3.3) | Held | Held | Decision, except "address being checked" (Working) |
| `copy_ready` | An email waits for approval | Ready to approve | Note ready | Ready |
| `approved` | Approved; waiting to be saved as a draft | Approved | Approved | Done |
| `rejected` | A person rejected the email; work ends | Rejected | Rejected | Screened out |
| `in_sequence` | The draft is in the mailbox (sent or not) | In sequence | Draft in your mailbox | Done |
| `replied` | Never set by the engine | Replied | Replied | Done |
| `completed` | Never set by the engine | Completed | Completed | Done |
| `suppressed` | On the do-not-contact list; never contacted | Suppressed | Do not contact | Screened out |
| `failed` | A step did not succeed (3.4) | Failed | Failed | Working while retries remain; Decision when a broken step ran out of tries; Ready if it has a LinkedIn message (or is hot with nobody to email); Screened out when nobody was found after every try |

Any status before the mailbox can go back to New when a person asks for research again.

### 3.3 Hold reasons

`domain/enums.py::HoldReason`. Where a lead goes when it is released: `state_machines.py::_HELD_RESUMES`.

| Reason | Set by | Plain meaning | UI label (`lib/status.ts`) | Released by | Resumes at |
|---|---|---|---|---|---|
| `catch_all_resolving` | Email stage | The mail server accepts every address, so a resolver is checking this one (1–3 days, polled every 6 h) | Catch-all resolving / Address being checked | The poller, by itself | Contacts found |
| `catch_all_unverified` | Email stage, poller | The resolver could not prove the address | Catch-all unverified / Address not proven | A person: **Find email again** (one lead, or all of them on Failed leads), or leave it | Contacts found |
| `consent_required` | Country rule | The country or company type needs the person's consent | Consent required | A person: add a consenting person, or change the rule | Researched |
| `country_unknown` | Country rule | The country could not be worked out | Country unknown | A person: set the country, then release | Researched |
| `entity_unknown` | Country rule (UK) | Nothing proved the company is incorporated | Company type unknown | A person: add a consenting person (the UI also suggests "add a Companies House key", which only staff can do) | Researched |
| `needs_operator` | Country rule with no or incomplete policy; deliver re-check | The rules for this country are missing | Needs you | A person chooses where to resume | chosen by the person |
| `linkedin_contacted` | A person marked a LinkedIn message sent with "hold the email" (`services/linkedin.py`) | The email waits so the person is not contacted twice | Messaged on LinkedIn | A person releases it (one lead or in bulk) | Contacts found |

With country rules off (the default for every workspace, section 11), only the two catch-all holds and the LinkedIn hold occur. A held lead whose email was already approved has that email withdrawn; it gets a fresh one after release.

### 3.4 Failures, retries and waits

`runner/runner.py::Runner._fail`, `retry_failed`; `domain/outcomes.py`.

| Kind (`FailureKind`) | Meaning | Wait before the next try | Tries |
|---|---|---|---|
| `error` | A step broke (timeout, refused key, bug) | 15 min, 30 min, 1 h, 2 h, 4 h (doubling, at most 24 h) | 5 |
| `no_person` | No decision-maker could be found or confirmed | 24 h | 3 |
| `no_email` | People found, but no address could be proven | 24 h | 3 |
| vendor fault (no kind of its own) | No vendor could answer, or a vendor or platform cap was reached | 2 h, 4 h, 8 h, 16 h, at most 24 h, or until the vendor's limit lifts; **no try is counted** | unlimited |

- **Per-lead budget used up** fails the lead as an `error`.
- **Deliver and Sent sync never fail a lead.** A mailbox error leaves it Approved and defers it by 1 hour. The deferral is written to the lead's Activity once per distinct reason.
- A failure's text is shown to customers only when the code words it for a person. Anything else becomes "Something went wrong on our side. We stopped working on this lead; you can try it again." (`runner/failures.py`).
- **Where it shows:** the lead page status strip and Activity (c-leads); **Failed leads** (b-daily) lists only the Decision bucket; the bell's "needs attention" counts only leads that wait on a person.

### 3.5 Waiting for AI credits (not a failure)

A lead about to start research needs 4 credits available, and a lead about to go past qualification needs 6, unless it already paid that part (`domain/credits.py::credits_needed`). Without them the lead keeps its status and is marked with the step it waits at (`companies.credit_wait_step`). Nothing is lost: an approved email stays approved. It is released by the tick's `credit_resume`, or by a person pressing **Resume** (`POST /api/companies/resume`, `/companies/{id}/resume`, `/targets/resume`).

**Where it shows:** Settings → Plan and usage, "Waiting for AI credits"; the Add leads waiting-rows callout; a "waiting for credits" chip on Runs (d-engine); the banner "No AI credits left, so paid work waits" (a-shell).

### 3.6 Other state machines in brief

- **Email message** (`MessageState`): generated → approved / rejected / cancelled; approved → drafted (in the mailbox) / sent / cancelled; drafted → sent / cancelled; sent → bounced.
- **Address** (`EmailStatus`): unverified / unknown → valid, invalid, catch_all_pending, catch_all_resolved or catch_all_unverified. A hard bounce can turn a valid address invalid. Invalid is final.
- **Person** (`ContactStatus`): unconfirmed (a search found them but their employer is not confirmed; never worked on) · not_here · candidate · active · bounced · referred_away · opted_out · forgotten.
- **LinkedIn message:** drafted → sent (the person says so; nothing is ever sent from Outbound) or skipped (and back to drafted).
- **Run:** queued → running → succeeded / failed / cancelled.
- **Proof page:** draft → published → withdrawn. A withdrawn page can be redrafted only under a new address.
- **Workspace:** active ⇄ paused; suspended; pending_deletion (restorable for 30 days) → deleted.

---

## 4. Discovery runs

`pipeline.py::execute_run`, `discover_companies`, `services/discovery.py::Discoverer`. A run in discovery or mixed mode first asks the sources that suit the campaign brief, merges what they find, screens the companies against the brief in batches, and adds only those that fit as leads. Then it runs the pipeline over them. A run shows its phase while it works: *looking*, *screening*, *researching*. A person can cancel it between batches. Searching is free; a lead added must have its 4-credit research part available.

It refuses to start, with a worded reason shown on the run, when the campaign is paused or has no ideal-customer description. It stops quietly when the workspace may not run or has no credits.

Every company found is kept with its verdict in `discovery_candidates`: accepted, rejected, unresolved, already a lead, over the limit, or unscreened. The list is on Run detail (d-engine), where **Make a lead** promotes one.

---

## 5. Automatic discovery

`services/autodiscovery.py::AutoDiscovery`. On every tick the worker asks whether the active campaign is due a search. If it is, it queues an ordinary discovery run for 10 leads (`COUNT`), marked `automatic`. Nothing in this service searches by itself.

### 5.1 Rules, checked in this order (the first that applies is the reason shown)

| Reason code | When | Text on Runs (`web3/src/pages/Runs.tsx::AutoDiscoveryLine`) |
|---|---|---|
| `off` | The workspace setting `auto_discovery` is false | "Automatic discovery is switched off (Settings, Limits)." |
| `engine_stopped` | The workspace's engine is stopped | "…waits: the engine is stopped." |
| `no_campaign` | No active campaign with a description or brief | "…waits for an active campaign that says who it is after." |
| `no_credits` | Not enough credits for one lead's research part, or the workspace may not run | "…is paused: no discovery credits are left." (stale wording: since migration 0029 these are AI credits) |
| `run_in_progress` | A pipeline run is queued or running | "A run is in progress; the next search waits for it." |
| `review_full` | Emails waiting in Review ≥ the limit (default 50) | "…is paused: Review holds N drafts. It resumes below {limit}." It also writes a bell notice, at most once a day. |
| `recent_run` | A discovery run a person started, started or finished within the last 6 hours | "…waits a few hours after a search you started…" |
| `not_yet` | Less than 24 h ÷ searches-a-day since the last search | "Automatic discovery is on, about every N hours. Next search around HH:MM." |
| `backlog` | 10 or more of the campaign's leads still wait before the email step | "…waits while the leads already found are being worked on." |

### 5.2 Settings

| Setting (workspace) | Default | Where in the UI |
|---|---|---|
| `auto_discovery` | on | Settings → Limits and budget, "Search for new companies by itself" (its hint says "using discovery credits", which is stale) |
| `auto_discovery_per_day` | 4 (1–6) | same card, "Searches a day" |
| `auto_discovery_review_limit` | 50 (1–500) | same card, "Stop while Review holds". Staff can also set it per customer (admin Customer, "Stop while Review holds"). The value saved last wins. |
| Engine stop | running | Runs page, **Stop the engine** (admins) |

The fixed numbers (10 leads a search, a 6-hour wait after a person's search, a backlog of 10) have no setting.

**Where it shows:** the Runs page callout; Today ("Next discovery {when}"; for a job seeker, "Next search …"); onboarding ("Discovery runs by itself about four times a day"); the bell for `review_full`. Automatic runs appear on Runs like any other run, but the bell's "Your run finished" goes only to runs a person started.

---

## 6. Automatic approval of cold leads

`services/autoapprove.py::AutoApprover`, [ADR 0033]. A tick job. It is **off by default** (`auto_approve_cold`).

- **What it approves:** emails in Review whose lead has a fit score of 75 or lower. It uses the same `ReviewService.approve` a person uses, as actor `AUTO`, so the do-not-contact check and both state machines apply.
- **What it never approves:** a hot lead (fit above 75); a lead with no score; an email that relies on a check someone skipped; a flagged email; any job seeker's note (approving publishes the proof page, so only a person may do that). It looks at the first 200 emails in the queue.
- **Nothing is sent.** The deliver stage then saves the email as a draft in the mailbox, provided a mailbox is connected.
- **Setting:** Settings → Limits and budget, "Approve cold leads' emails automatically" (sellers only). Job seekers see "Your notes always wait for you. None is approved by itself."
- **What a person sees:** the bell, "{n} cold drafts approved automatically and saved to your mailbox", linking to Leads. That wording is wrong without a mailbox: the emails stay Approved. Each lead's Activity shows the approval by the system.

---

## 7. Mailbox upkeep: replies, bounces and what was sent

### 7.1 Inbox rules: opt-outs and hard bounces (Phase 4a)

`services/inbox.py::InboxSync`, `domain/inbox.py::classify`. Every tick, including when the engine is stopped, it reads each connected mailbox's inbox since its last pass, with 1 hour of overlap. The first pass looks back 7 days. Mail is matched to one of our emails by its threading headers, then by the address that bounced, then by the sender. Mail that is not about our emails is ignored and never stored.

Classification is by rules only, with no model:

| Category | Rule | Action |
|---|---|---|
| Unsubscribe | "unsubscribe", "remove me", "opt out", "don't email", a bare "no", … | The person is suppressed: every unsent email to them is cancelled, drafts are deleted from the mailbox, and the address goes on the do-not-contact list (`PrivacyService.suppress_contact`). |
| Hard bounce | A sender like mailer-daemon or postmaster, a bounce subject, a 5.x.x status | The address becomes invalid and suppressed; the lead goes back for the next person (`PrivacyService.bounced`). |
| Out of office, soft bounce | Auto-reply phrases, 4.x.x | Stored only. |
| Positive, question, referral, other | A person wrote back | Stored as **other**. If they wrote from the address we used, the directory learns that the address is live and that they work there. |

**What a person sees:** the opt-out on Compliance → Do not contact ("Opt-outs found in replies are added here automatically"); status changes and events on the lead's people and Activity. **Replies are stored (`inbound_messages`) but no screen shows them.** There is no inbox, reply list or "replied" status anywhere in the app. The person reads replies in their own mail client.

### 7.2 Sent sync

`stages/sync.py::SentSync`. Every tick, including when the engine is stopped. A sent mail belongs to a draft when it went to the same address, has the same subject (ignoring "Re:" and spacing) and was sent after the draft was made. Exactly one match marks the message **sent** and keeps the body that went out, with its edit distance from what the engine wrote; this feeds Reports' "sent unedited" figure and the writer's examples. Two or more candidates are left alone and flagged once (`sync_ambiguous` event, lead Activity).

**What a person sees:** the message state on the lead page and the Reports figures. There is no setting.

### 7.3 Mailbox health

`stages/mailboxes.py::MailboxHealth`. For Microsoft 365 and Google mailboxes only, it refreshes tokens close to expiry. If access was revoked, the mailbox is marked `needs_reconnect`. A paused mailbox, or one that needs a reconnect, is never opened: deliver leaves the lead Approved and tries again later. **Where it shows:** Settings → Mailboxes (status and a reconnect action), the admin Customer → Mailboxes tab, and the admin Overview attention list (kind `mailbox`). Customers get no email or bell notice when a mailbox needs reconnecting.

---

## 8. The shared verified lead directory (6g)

`stages/contribute.py`, `stages/email/directory.py`, `services/directory.py`, `domain/directory.py`.

| Part | When | What |
|---|---|---|
| **Learning** (observations) | Written in the same transaction as the step | **Research** shares the company's own name and country (not if typed by a person), its job board and careers page. **Email** shares a verified address (valid, or catch-all resolved) with the person's name, title, LinkedIn address and employment, and the domain's "accepts every address" answer. **A reply** from the address we used confirms it. An address a person typed is shared only if the workspace setting `directory_share_operator_contacts` is on (default off; **no screen**). |
| **Folding** | Platform job, every 15 min | Observations become served facts. Who contributed is not kept: the contributing workspace is stamped on the observation and readable only by the platform. Suppressed facts are removed; a fact not confirmed again within 730 days is deleted; a catch-all answer older than 90 days is not used. |
| **Serving** | Email stage, first finder | Free and never cached. Every served address is still verified before use. Disputed and invalid facts are not served. |
| **Reports** | A person, on the lead page's **Shared directory** card | Report a wrong detail (email, still works, title, LinkedIn, company name, country). The fact stops being served until staff decide on admin **Lead directory**. |
| **Bypass** | A person, per lead or per run | "Find with the vendors instead" (`skip_directory`). Allowed only with the plan feature `directory_bypass` (Starter, Pro). It appears on the lead's Shared directory card and in the Start-a-run drawer. |
| **Removal** | Anyone, on the public page `/remove-my-data` | See 14.2. |
| **Backfill** | Staff, `outbound directory backfill` | Loads addresses recorded since the alpha began. |

**What a person sees:** the lead page's Shared directory card, and directory calls in "Vendor and model calls". Staff see figures, open reports and a browser on admin **Lead directory**.

---

## 9. Plans, AI credits and entitlements

`domain/credits.py`, `domain/entitlements.py`, `metering/quota.py`, `services/quota.py`, `services/usage.py`, [ADR 0034], ADR 0045.

### 9.1 What a customer is charged

Since ADR 0045 a customer pays **per lead**, each part once ever (`lead_charges`):

| Part | Credits | When charged |
|---|---|---|
| Researched | 4 | Research finishes for a lead, whatever it found |
| Reached | 6 | The lead's first email draft or first LinkedIn message |

A lead that is screened out before research costs nothing. Later work on a lead that has paid both parts (rewrites, research again, find email again) costs no more credits. The platform still records each call's dollar cost (`provider_calls.cost_micro_usd`, staff only). Per-call credits (rate `credit_value_micro_usd`, default one cent per credit; model charges per million tokens) survive only on rows from before ADR 0045, shown as "Earlier per-call charges".

A step that started with credits left finishes, even if that takes the balance a little below zero.

### 9.2 Plans (defaults; superadmins edit them on admin **Plans**)

| | Free | Starter | Pro | Unlimited (built in) |
|---|---|---|---|---|
| AI credits a month | 100 | 2,000 | 10,000 | no limit |
| Seats | 1 | 3 | 10 | — |
| Mailboxes | 1 | 2 | 5 | — |
| Active campaigns | 1 | 2 | 5 | — |
| Most "budget per lead" | 50 | 50 | 100 | — |
| Features | discovery | discovery, directory_bypass | discovery, directory_bypass, follow_ups | all |
| Access | 30 days | no end | no end | no end |

- **The period** is a month counted from the day the plan started.
- **Left** = monthly credits + active grants − used this period.
- **Unlimited** applies to a workspace with no plan row (one that existed before plans did).
- **New workspaces** get `default_plan`, which is Free.

### 9.3 What is actually enforced

| Entitlement | Enforced in code? |
|---|---|
| AI credits | **Yes**: runner guards, discovery, resume. |
| Access date | **Yes**: read-only after it passes; the worker stops. |
| `directory_bypass` | **Yes**: the run route and the directory service refuse a skip without it. |
| Seats, mailboxes, active campaigns, max leads per run, most budget per lead | **No**: shown on Plan and usage and in the console, but no code checks them. One active campaign per workspace is enforced for everyone by a database index, whatever the plan says. |
| `discovery` feature | **No**: never read. |
| `follow_ups`, `auto_send` | Not built. The console labels them "(not built yet)". |

### 9.4 Who changes what, and where

| Change | Who | Where |
|---|---|---|
| Plan catalog, credit rate | Superadmin | admin **Plans** |
| Model charges per million tokens | Platform admin | admin **Vendors → AI models** |
| A customer's plan, overrides, grants, access date | Platform admin | admin **Customer** (Limits and credits; Access and features) |
| Ask for more credits | Any member (button hidden while viewing) | Settings → Plan and usage, **Ask for more AI credits**. It writes an audit row; staff get an email and a bell notice within 15 min; the customer gets nothing back except "Sent". |
| Budget per lead (`budget_per_prospect_credits`, default 50; blank = none; 0 = no paid calls) | Workspace (no admin check in the UI) | Settings → Limits and budget. A running worker reads it only at start (risk R-10). |

**What a person sees:** Settings → Plan and usage (d-engine); banners for credits at ≥ 80 % and at 0, access ending and access ended (a-shell); credit emails and bell notices (section 13); credits per run on Run detail; Reports cost.

---

## 10. Every way work stops (one table)

Several mechanisms stop work. They have different scopes, owners and side effects, and different words on screen.

| Mechanism | Set by / where | Scope | Queued and person-started runs | Automatic work (tick, discovery, retries) | Mailbox upkeep (opt-outs, bounces, Sent) | What customers see |
|---|---|---|---|---|---|---|
| Kill switch `kill_runs` | Staff, admin **Platform settings → Stop everything** (typed "STOP") | every workspace | Not picked up | None | **None** | No customer banner (only the engine chip and possibly the "stuck" banner) |
| `kill_drafts` | Stored in platform settings, returned by the admin API | every workspace | — | — | — | **No screen, and nothing in the engine reads it**: it has no effect |
| Workspace **paused** (`WorkspaceStatus.PAUSED`) | Staff, admin Customer | one workspace | Not picked up (the worker skips the workspace) | None | **None** | Banner: "The engine is stopped for this workspace… Ask the team who runs the service." |
| Workspace **suspended** / pending deletion | Staff; or automatically, when the last person deletes their account | one workspace | None | None | None | Locked: nobody can use it |
| **Access ended** (`access_until` passed) | Plan access days; staff extend it | one workspace | Not picked up | None | **None** | Read-only banner; access-ended email and bell |
| **Engine stopped** by the workspace (`engine_stop = workspace`) | Workspace admin, Runs → **Stop the engine** | one workspace | **Still run** | None | **Yes** | Engine-stopped callout on several pages; Runs auto-discovery line |
| **Engine stopped** by staff (`engine_stop = platform`) | Staff, admin Customer | one workspace | Still run | None | Yes | Same callout; **Start the engine** is disabled for the customer ("contact support") |
| **No AI credits** | The balance | one workspace | Run, but leads wait at their next paid part | Discovery stops; leads wait | Yes | Credits banner, emails, Plan and usage |
| **Budget per lead** reached | Settings → Limits and budget | one lead | — | The lead fails ("budget per prospect used up") | — | The lead in Failed leads |
| **Campaign paused** | Campaigns page | its leads | Discovery for it refuses | Its leads are not due | Yes | Campaigns page; campaign gate |
| **No mailbox** | — | one workspace | Approved leads wait | — | Not applicable | Setup check; onboarding |
| **Review full** | `auto_discovery_review_limit` | automatic discovery only | — | Discovery pauses | Yes | Runs line; bell |

Two consequences matter for design:

1. "Paused", "stopped", "suspended", "kill switch" and "access ended" are five different things with overlapping words, and only one of them (engine stop) keeps opt-outs and bounces being honoured.
2. The customer banner "The engine is stopped…" is shown for a staff **pause**, while a workspace's own **engine stop** shows a different callout. The engine chip says "Engine idle" in every one of these states.

---

## 11. Country rules switch

`stages/policy.py::country_rules`, `domain/policies.py::country_rules_state`, [ADR 0044], decision 47.

Three switches combine:

1. the platform-wide `country_rules_enabled`, **off by default**: admin **Platform settings → Country rules**, a checkbox that saves at once;
2. a per-workspace staff override (`workspaces.country_rules`: on, off, or follow the platform): admin **Customer → Country rules**;
3. the workspace's own `country_policy_enabled` (default on), which counts only where staff have the rules on: Compliance → Country rules, **Switch country rules off…** and **Switch back on**.

The result is ON, OFF_BY_WORKSPACE or OFF_BY_PLATFORM. Off by the platform means no banner, nothing to acknowledge and no setup item. Off by the workspace means a red banner on every page. The do-not-contact list always applies.

With rules on: the gate and the contacts, email, copy and deliver stages hold leads by country (3.3). A person can skip the rule for one lead from a stage onward (`policy_skip_from`). An email relying on a skipped check is never auto-approved, and approving it is where the person confirms the skip.

---

## 12. The bell (in-app notifications)

Writers: `services/activity_notices.py::ActivityNotifier` (engine news, to every active member), `services/notices.py::_bell` (account news, to admins only), `services/staff_alerts.py` (staff), and identity (join requests). Read via `GET /api/me/notifications`; the bell polls every 30 s. The texts per kind are in a-shell, "Notifications panel".

| Kind | Who gets it | When it is written | How repeats are handled |
|---|---|---|---|
| `drafts_ready` | every member | after any run or tick that produced drafts | An unread one is updated and the counts added up |
| `hot_lead` | every member | a lead scored above 75 during a run | Once per lead |
| `needs_attention` | every member | leads in the run now wait on a person (Decision bucket only) | Added up while unread |
| `auto_approved` | every member | the tick approved cold emails | Added up |
| `run_finished` | every member | **only** runs a person started (even when empty) | One per run |
| `run_failed` | every member | any run that crashed; carries the customer-safe reason | One per run |
| `discovery_paused` | every member | Review is full | At most once a day |
| `account` | **admins only** | credits at 80 % or 100 %, access ending or ended (the same as the emails) | Once per key and period |
| `join_requested` / `join_approved` / `join_rejected` | the workspace's admins / the person who asked | join requests | — |
| `platform_alert` | staff only | crashes (once an hour per place and error type), refused or out-of-credit keys, paused vendors, credit requests, a suspended customer with nobody left (weekly) | Once per key |

Notices are kept for 90 days. The bell has no settings: no mute, no per-kind choice, no email digest. **Customers are never emailed about drafts, hot leads, failures or runs.** They learn of them only from the bell, the app, or a chat app.

---

## 13. Every email Outbound itself sends

All go through the platform's own relay (`providers/registry.py::build_transactional_email`: SMTP from `SMTP_*` and `EMAIL_FROM`; in development they are only logged), **never through a customer's mailbox**. One layout (`services/email_layout.py`): plain text plus HTML with the same words, one action link built from `APP_BASE_URL`, no tracking, no images, colours from `theme/theme.toml`, and a "You're getting this because…" line. Subjects are at most 50 characters (70 for staff); a long workspace name falls back to a shorter subject.

### 13.1 To customers and people (`services/email_templates.py`)

| Template | Trigger | To | Subject | Action | Expiry |
|---|---|---|---|---|---|
| `invitation` | An admin invites someone (Settings → Team), or presses Send again | the invited address | "Your invitation to {workspace} on Outbound" | Accept invitation | 7 days, once |
| `platform_invitation` | Staff invite a customer (admin Customers → Invite) | the invited address | "Your invitation to Outbound" | Accept invitation | 7 days |
| `seeker_ready` | Staff set up a job-seeker workspace for someone | that address | "Your Outbound workspace is ready" | Set your password | 7 days |
| `workspace_ready` | Staff create a workspace for an existing user | that user | "Your new Outbound workspace is ready" | Sign in | — |
| `password_reset` | Forgot password (public page) | the account | "Reset your Outbound password" | Reset password | **30 minutes**, once |
| `password_changed` | A password change or reset | the account | "Your Outbound password was changed" | Secure your account (→ forgot password) | — |
| `account_deleted` | A person deletes their account, or a superadmin deletes them | the old address | "Your Outbound account was deleted" | none | — |
| `data_removal` | Anyone, on `/remove-my-data` | that address | "Confirm removing your details from Outbound" | Confirm removal | **1 day**, once |
| `credits_notice` | Notice pass: 80 % used, then 100 %, once each per period | **workspace admins** | "Your AI credits are running low" / "…have run out" | "View plan and usage", which links to the app root (`/`), not the plan page | — |
| `credits_added` | Notice pass: staff granted credits (within the last 3 days) | workspace admins | "AI credits were added to your workspace" | View plan and usage (→ `/`) | — |
| `access_notice` | Notice pass: access ends within 7 days, or has ended | workspace admins | "Your access to {workspace} ends on {day}" / "…has ended" | View plan and usage (→ `/`) | — |

Each notice-pass email is sent once, keyed in the audit log (`notice_sent`), so restarts never repeat it.

### 13.2 To staff (`NoticeService.to_staff`: email plus staff bell, action "Open the admin console")

- "A customer asked for more credits" (with the customer's note).
- "The {vendor} key is being refused" (3 or more refusals in a day), or "GitHub is refusing our token".
- "{vendor} is out of credit".
- "A vendor was paused: its monthly cap was reached".
- "{vendor} ran out of credit and was paused" / "…has credit again and was resumed".
- "A customer has nobody left in it" (weekly, until it is resolved).

Crash alerts go to the staff **bell only**, not to email.

### 13.3 What Outbound does *not* send

The prospecting emails themselves. Outbound saves them as **drafts** in the customer's own mailbox (deliver stage), and the customer presses Send in their own mail client. Automatic sending (`send_enabled`) is refused until Phase 5. LinkedIn messages are only ever copied by the person.

---

## 14. Public pages, privacy, export and erasure

### 14.1 Public proof-of-work page (job seekers)

`/p/{slug}/{token}`. Served by the API without sign-in (`api/routers/public.py`, `services/public_pages.py`, `api/proof_html.py`).

- **Drafted** by the copy stage beside the note.
- **Published** only when a person approves the note and the note still carries the page's address. If the person removed the link before approving, the page is withdrawn instead. It is never published automatically.
- **Withdrawn** by the person (lead page or Review), by staff (admin take-down: "taken down by Outbound"), or by the link-removed rule above. A withdrawn address answers 404 for good.
- Every other case (wrong slug or token, a draft, a seller's workspace, a closed workspace) gives the same 404.
- **Where it shows:** Review → "Your page" and the lead page's proof-page card (b-daily, c-leads).

### 14.2 Remove my data (people in the shared directory)

`/remove-my-data` (a-shell). `POST /api/auth/remove-my-data` always answers the same, and emails a link to the address itself. The link is valid for 1 day. Confirming (`IdentityService.confirm_data_removal`) removes the address and any report about it from the directory and blocks it from being added again. The audit log keeps only a hash. It does not touch any workspace's own copy of that person: that is each customer's own erasure duty, done with Forget.

### 14.3 Privacy actions inside a workspace (`services/privacy.py`, `services/forget.py`)

| Action | Who and where | Effect |
|---|---|---|
| **Forget a person** | `PRIVACY_FORGET`; Compliance → Forget a person; CLI `outbound forget` | Suppresses the address, removes what identifies the person, cancels unsent emails, and deletes saved drafts from the mailbox after commit. Drafts that cannot be deleted are listed for the person to delete by hand. |
| **Do not contact** (address or domain) | Compliance → Do not contact; CLI `outbound suppress` | Stored as a one-way fingerprint; cannot be removed. |
| **Suppress a contact / company** | lead page; automatic on an opt-out | Stops everyone at the company; drafts are deleted. |
| **Bounced address** | automatic (inbox rules) | Address invalid and suppressed; the lead moves on to the next person. |
| **Delete a lead** | `LEADS_DELETE`; lead page Danger zone; CLI `outbound delete-lead` | Deletes the lead, its people, emails and history. |
| **Delete my account** | Settings → Your account (password) | Disconnects the person's mailboxes; a workspace they alone belong to is **suspended** (its data stays); sends `account_deleted`. |
| **Delete a customer** | Staff, admin Customer | Pending deletion for 30 days (restorable), then purged by the worker. A deleted customer's name is neutralised. |

### 14.4 Data export

There is **no customer data export**: no CSV of leads, people or emails, and no workspace download. The only downloads are the sender-profile JSON (Settings, Sender profile, `GET /api/settings/sender-profile/template`) and, for staff, `audit.csv` (admin Audit log).

---

## 15. Intake webhook

`api/routers/webhook.py`, `services/webhook.py`. `POST /api/intake/webhook/{workspace_id}`, with no sign-in.

- **Signing:** an HMAC-SHA256 signature over `timestamp.body` (headers `X-Timestamp` and `X-Signature`), valid for 5 minutes.
- **Idempotency:** `event_id` is required; the same event twice changes nothing.
- **Payload:** 1–200 targets, or one target as the top-level body.
- **Without a secret** it answers 503 "webhook disabled". Making a new secret shows it once and stops the old one at once.
- Targets go through the same intake as a file import (`ImportSource.WEBHOOK`) as **manual** leads. Manual leads skip the fit gate, the same as a company a person typed in.
- **Setting:** Settings → Integrations, **Intake webhook** card (admins): **Turn the webhook on** / **Make a new secret**, the URL, the signing explanation, a request-body table and a curl example.
- **What a person sees afterwards:** the new leads in Leads and the import on Add leads; the actor is `integration:webhook` in Activity. There is no list of webhook deliveries and no error log.

---

## 16. Command line and operator scripts

### 16.1 `outbound` commands (`outbound/cli/`)

| Command | What it does |
|---|---|
| `db upgrade` / `db downgrade` / `db current` | Apply, step back or show the schema revision. |
| `seed` | Create the default workspace, campaign and country policies (safe to run again). |
| `import-legacy-xlsx` | One-time import of the old campaign workbook. |
| `serve` | Serve the web app and API. |
| `worker` | Run queued runs and the periodic tick for every workspace (flags: threads, lead concurrency, tick minutes, check minutes). |
| `run` | Run every stage over the work that is due (one workspace). |
| `tick` | One scheduler pass: retries, catch-all answers, Sent sync, then the pipeline. |
| `retry` | Send failed leads back to the stage that failed, once their wait is over. |
| `status` | Where every lead is, what is held and why, and what failed. |
| `review list` / `show` / `approve` / `reject` | The Review queue on the command line. |
| `report quality` / `funnel` / `cost` | Unedited-send share; the funnel from found to draft; AI credits per provider and lead. |
| `targets import` / `add` / `pending` / `confirm` | Add targets from a CSV/XLSX file or one by one; confirm which website a waiting row means. |
| `forget` / `delete-lead` / `suppress` | The privacy actions of 14.3. |
| `sender-profile show` / `review` | Print the profile; confirm that it is true so emails may be written. |
| `users create` | Create an account without an invitation (the first admin, staff). |
| `vendors import-env` | Copy vendor keys from the environment into the database, once. |
| `secrets new-key` / `rotate` | Make a new encryption key; re-encrypt every stored secret with it. |
| `directory backfill` | Load verified addresses recorded since the alpha began (dry run unless `--apply`). |

### 16.2 Scripts a person runs (`scripts/`)

| Script | What it does |
|---|---|
| `migrate_first_tenant.py` | Turn the single-operator install into the first customer (6b.7). |
| `delete_user.py` | Delete one person and everything they own (the platform owner's tool). |
| `live_check.py` | Check each configured vendor against the real service. |
| `bakeoff.py`, `bakeoff_contacts.py` | The Phase 0 vendor bake-off, and its list of known contacts. |
| `check_hiring_boards.py` | Check the curated job-board list by hand. |
| `lead_timings.py` | Where a lead's time goes: slow steps and calls. |
| `flag_borrowed_openers.py` | Flag emails in Review whose opening is another company's news. |
| `fix_discovery_data.py` | One-off clean-up of the first discovery run's leads. |
| `worker_load.py` | Load check for the worker with fake vendors. |
| `mcp_agent_eval.py`, `mcp_docs.py` | Evaluate a chat model against the MCP server; regenerate the MCP reference. |
| `theme.py`, `proof_css.py` | Write every colour from `theme/theme.toml`; build the proof-page preview stylesheet. |
| `e2e_server.py`, `export_openapi.py`, `affected_tests.py`, `pg_tests.py` | Developer tooling (browser-test server, OpenAPI, test selection, Postgres tests). |

Several operator jobs exist **only** on the command line, with no screen: `retry` (the worker does it anyway), `status`, `report funnel` and `report cost` in their CLI form, `secrets rotate`, `directory backfill`, `users create`, `vendors import-env`, and every script above.

---

## 17. Settings with no screen

| Setting | Where it lives | Effect |
|---|---|---|
| `directory_share_operator_contacts` | workspace settings | Shares addresses a person typed with the directory. Default off. |
| `kill_drafts` | platform settings | Stored and returned, but **nothing reads it**. |
| `timezone`, `send_enabled`, `breaker`, `reply_webhook_url`, `catch_all_resolver` | workspace settings | Phase 5/4 placeholders, or unused. |
| Worker cadence (15 min tick, 2 min check), threads, lead concurrency, stale cut-off (30 min) | server flags and environment | — |
| Retry counts and waits (5 or 3 tries, 15 min to 24 h), catch-all poll (6 h), deferral (1 h) | code constants | — |
| Automatic-discovery constants (10 leads a search, 6 h after a person's search, backlog 10) | code constants | — |
| Hot threshold (fit above 75), fit minimum default (60), lead price (4 + 6) | code constants (the minimum fit is per campaign) | — |
| Notice thresholds (80 %, 7 days before access ends, 3 key refusals a day) | code constants | — |
