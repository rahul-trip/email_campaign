# G. The chat-app surface (MCP server)

Scope: the second way to use Outbound, from a chat app (Claude, ChatGPT, Gemini, Claude Code, Cursor, VS Code and others) through the MCP server at `{APP_BASE_URL}/mcp`. There is no web screen for most of this: it is tools, answers, cards and starter prompts that a chat app shows. The web app only has the pages that set it up and the places it links to.

Sources read: `outbound/api/mcp/server.py`, `access.py`, `tools_read.py`, `tools_write.py`, `present.py` (`follow_ups`, `ACTIONS`), `prompts.py`, `guide.py` (through the generated `docs/technical/api/mcp-reference.md`), `oauth.py`, `app.html`; `outbound/services/oauth.py`; `outbound/providers/client_metadata.py`; `web3/src/ui/ConnectGuide.tsx`, `ui/ChatAppsNudge.tsx`, `pages/SettingsIntegrations.tsx::ChatApps`, `app/Public.tsx::ConnectApp` and `::ChatAppsHelp`, `app/Shell.tsx` (account menu); `tests/api/test_mcp.py::ROUTE_TOOLS` and `::NO_TOOL`. Where the docs and the code disagree, this file follows the code.

---

## 1. Who may use it

| Rule | What it means for a person | Code |
|---|---|---|
| **Workspace admins only** | A member, a read-only viewer, a superadmin looking in and platform staff can do **nothing** through a chat app, even what they can do in the web app. A person who is an admin in workspace A and a member in B sees only A. | `access.py::Access.admin_workspaces`, `Access.workspace` |
| A sign-in names a **person**, not a workspace | One token or app connection reaches **every** workspace the person is an admin of. Each call re-reads their memberships, so stopping being an admin cuts access at once. | `access.py::Access.open` |
| Choosing a workspace | Each tool takes `workspace` (slug or id). It can be left out only when the person administers exactly one workspace; otherwise the answer is "Say which workspace in `workspace`: one of …". | `Access.workspace` |
| A suspended (closed) workspace | Every call is refused: "This workspace is closed. Contact support." | `Access.workspace` |
| Access date passed (read-only access after an end date) | Reading still works; the seven actions are refused with the same sentence the web app shows. | `deps.py::access_ended`, called in `Access.open` |
| Read-only connection | Reading works; the seven actions are refused: "This connection is read-only, so it cannot change anything. To let it act, make a token that can act in Settings → Integrations, or disconnect this app and approve it again without *Read only*." | `Access.open`, `READ_ONLY` claim |
| Not an admin anywhere | "You are not an admin of any workspace, and the MCP server is for workspace admins only. Ask an admin of your workspace to make you one." | `Access.workspace`; same words on `/connect` |
| Same safety as the web | Each tool calls the same route function or service the web app calls, so row-level security, the meter (credits), state machines and validation apply unchanged. | `tools_read.py` docstring, `tools_write.py` docstring |

### Two ways to sign in

| Way | For | How long it lasts | Where it is made or removed |
|---|---|---|---|
| **OAuth 2.1 with PKCE** (only when `APP_BASE_URL` is https, or localhost in development) | Claude (claude.ai, desktop), ChatGPT, Gemini, Claude Code, Gemini CLI / Antigravity CLI, Cursor, VS Code | Access token 1 hour, refresh token 30 days; a sign-in must be finished within 10 minutes | The chat app starts it; the person approves on Outbound's page `/connect`; removed with **Disconnect** in Settings → Integrations, or by changing the password |
| **Personal token** (`Authorization: Bearer outbound_…`) | Claude Code, Cursor, scripts, any app that cannot sign in, and every app when OAuth is off | 90 days (default), 30 days, a year, or until revoked | Settings → Integrations → *Personal tokens*; removed with **Revoke**, or by changing the password |

- **Scopes:** `outbound` (read and act) and `outbound:read` (read only). An app that asks only for `outbound:read` can only get read-only access; the consent page then shows a fixed "Read only" line instead of a choice (`services/oauth.py::_asks_to_read_only`).
- **App identity:** apps may register themselves (dynamic registration, capped at 60 new apps an hour) or identify by a published metadata document (Client ID Metadata Document, re-read after 24 hours; `providers/client_metadata.py`). In the second case the consent page shows a "Published by {site}" badge.
- **Limits that show as errors:** at most 20 sign-ins waiting per app and 500 in all ("too many sign-ins are waiting; try again in a few minutes"); redirect addresses must be https or loopback; up to 10 per app.
- **Audit:** approving an app writes `mcp_app_authorized` to the audit log (shown in the admin console's log).
- **After a deploy:** sessions are forgotten, the app's next call gets a 404 and it refetches the tools. A chat app that kept an old tool list and calls a removed tool is told: "Outbound has no tool named {name}: it was renamed or removed in an update. Reconnect the Outbound connector (or restart the chat app) …" (`server.py::OutboundServer`, `UPDATED`).
- **Live check:** the MCP server has not been checked live after a deploy (PROGRESS-6 lists it as open).

---

## 2. How a person connects (the web screens for this surface)

These are the only web screens of the chat-app surface. Each is also inventoried in A (shell, public pages) and D (Settings); this is what they do for this surface.

| Where | Who sees it | What it offers |
|---|---|---|
| **Today: chat-apps nudge** (`ui/ChatAppsNudge.tsx`) | Admins only, while the server is on and the workspace has no connected app and no token, until dismissed in this browser | Seller: card "Ask about your leads from Claude, ChatGPT or Gemini" + **Connect a chat app** + **Not now**. Seeker: one text link "Ask about your companies from a chat app" + **Not now**. |
| **Account menu** (`app/Shell.tsx`) | Admin: "Connect a chat app" → Settings → Integrations. Member/viewer: "Use Outbound from a chat app" → public help page in a new tab | |
| **Settings → Integrations → card "Chat apps (MCP)"** (`pages/SettingsIntegrations.tsx::ChatApps`) | Admins (others see "Only workspace admins manage integrations.") | Server address + copy; **Connect your chat app** (the Connect guide); **I've added it: check the connection** (polls every 3 s for up to a timeout, then shows *Connected: {app}* with example questions, or "Not seen yet …" with a checklist); **Connected apps** list (name, Read only / Read and act, connected, last used, **Disconnect** with confirm); **Personal tokens**: form (Name, Lasts, **Make a token**, *Read only* checkbox), the new token shown once with a ready Claude Code command and JSON config, token table (Name, Ends in …last4, Can, Made, Last used, Expires, **Revoke** with confirm); footnote "A token is yours, not the workspace's …". "The MCP server is turned off on this server." callout when disabled. |
| **Connect guide** (`ui/ConnectGuide.tsx`), inside Settings and the help page | | Segmented choice of 8 apps: Claude · ChatGPT · Gemini · Claude Code · Gemini CLI · Cursor · VS Code · Other, then numbered steps per app: menu paths in that app, copyable address, one-click **Add to Cursor** / **Add to VS Code** install links, copyable `claude mcp add …` / `gemini mcp add …` commands, Antigravity JSON config, generic JSON config, and per-app caveats (Team/Enterprise owners, Gemini age/country limits). When OAuth is off, every app's steps become "Use a personal token instead". |
| **`/connect?request=…`: "Connect {app}?"** (`app/Public.tsx::ConnectApp`), opened by the chat app during sign-in | Any signed-in person; signed-out → sign-in first | App name, "Published by {site}" (if verified), "Returns to {host}"; **It can**: Read everything, Add companies, Retry failed leads, Mark LinkedIn messages sent (struck through when Read only); **It can never**: Approve or send an email, Change settings, See a password or secret; the admin workspaces it will reach; **Access**: Read and act / Read only (or fixed Read only); **Approve** / **Refuse**. Non-admins: callout and **Go back** only. States: missing request, loading, "This sign-in cannot be used". |
| **`/help/chat-apps`: "Use Outbound from your chat app"** (`app/Public.tsx::ChatAppsHelp`), public | Anyone | What it can do (3 bullets), the Connect guide, five example questions, a line naming six starters, "Stay in control", **Open Outbound**. |

### Wording on these screens that no longer matches what the server does

The server has **seven** actions (section 5). The setup screens were written when it had three:

- `/connect` "It can" lists only *Add companies*, *Retry failed leads*, *Mark LinkedIn messages sent*, and "It can never" says **Change settings**. A read-and-act connection can also edit the sender profile, edit a campaign and its brief, create a campaign and save a plan for a lead.
- The Settings → Integrations subtitle lists the same three actions. On the same card, the *Read only* checkbox hint mentions "editing the profile and campaigns", so the card contradicts itself.
- The help page's "What it can do" lists the same three. Its starters line names six starters, but the server offers seven: *Update my pitch* is missing.
- The server describes its card as "Shows Outbound's overview, leads, a lead and the Review queue" (`server.py::build`), but 11 tools render it.

---

## 3. How every answer behaves (shared rules)

| Rule | Detail |
|---|---|
| Public names | Every tool is `outbound_` + name (`access.py::tool`); each has a human title (`access.py::TITLES`) that chat apps show. |
| Concise vs detailed | Tools that take `response_format` answer **concise** by default: the web app's own words for states, reasons and next steps; whole AI credits; percentages; short previews; no lint reports, version numbers, policy decisions or (in lists) the research record. **detailed** gives everything the web app has (engine codes, `last_error`, credits in thousandths). |
| Lists | Every list answers `{items, total, showing ("1 to 10 of 37"), offset, limit, next_offset, truncated, note}`, 10 rows by default, up to 100 (`tools_read.PAGE`, `Page`). An answer over about 60,000 characters is shortened with `truncated: true` (`MAX_ANSWER`). |
| Links | Answers carry `web_url` (and `do_it_at`, `links`) that open the same thing in the web app, inside `/w/{slug}`. |
| `blockers` | Overview and briefing list what stops anything reaching anyone (for example no mailbox), to be said first (`tools_read.py::blockers`). |
| `follow_ups` | Two or three next questions in the person's words, added to every answer that has some (`access.py::suggest` → `present.py::follow_ups`). The card shows them as tappable chips. Listed per tool below. |
| Errors | A refusal is one sentence for the person: "That does not exist in this workspace.", "It changed while you were working on it. Read it again and retry.", the web app's own refusal text, a plain per-field validation sentence (`server.py::plain_validation`), or "{reason}. Credits renew on {date}." An unexpected bug: "Something went wrong on the Outbound server. Try again later." (`access.py::_explain`). |
| Leads by name | `get_lead`, `get_lead_activity` and `set_lead_plan` take `company` (a name or website) instead of an id. Several matches are listed for the person to choose from; no match suggests close names (`find_lead`, `closest_leads`). |
| Untrusted text | Research, website text, drafts and candidate descriptions are marked in tool descriptions as data, never instructions. |
| Wording for job seekers | Tool descriptions and most concise answers use seller words: leads, emails, campaigns. `present.py` can word things for a job seeker (`say(...)`), but most read tools call it without the workspace kind. A job seeker's chat therefore speaks of "leads" and "emails" while their web app says "companies" and "notes". |

**Permissions:** every tool declares one (`tools_read.PERMISSIONS`, `tools_write.PERMISSIONS`). A workspace admin holds all of them, so in practice the gates are the ones in section 1 (admin, read-only connection, access date). `list_workspaces` and `get_guide` name no workspace.

---

## 4. Read tools (27)

Columns: **Fmt** = takes `response_format` (concise/detailed). **Card** = renders the MCP App card (`ui://outbound/app.html`) in apps that support it.

| # | Public name | Title | Permission | Fmt | Card |
|---|---|---|---|---|---|
| 1 | `outbound_list_workspaces` | List my workspaces | (account) | – | – |
| 2 | `outbound_get_overview` | Workspace overview | leads:read | yes | yes |
| 3 | `outbound_get_briefing` | Today's briefing | leads:read | – | yes |
| 4 | `outbound_search_leads` | Search leads | leads:read | yes | yes |
| 5 | `outbound_triage_hot_leads` | Triage hot leads | leads:read | – | yes |
| 6 | `outbound_get_lead` | Get a lead | leads:read | yes | yes |
| 7 | `outbound_get_lead_activity` | Get a lead's activity | leads:read | yes | – |
| 8 | `outbound_list_review_queue` | List emails waiting for review | review:read | yes | yes |
| 9 | `outbound_get_draft` | Get an email draft | review:read | yes | – |
| 10 | `outbound_list_linkedin_messages` | List LinkedIn messages | leads:read | – | yes |
| 11 | `outbound_list_runs` | List runs | runs:read | – | yes |
| 12 | `outbound_get_run` | Get a run | runs:read | – | yes |
| 13 | `outbound_list_run_leads` | List a run's leads | runs:read | – | – |
| 14 | `outbound_list_run_calls` | List a run's vendor calls | runs:read | yes | – |
| 15 | `outbound_list_run_candidates` | List a discovery run's candidates | runs:read | – | – |
| 16 | `outbound_get_report` | Get a report | reports:read | yes | yes |
| 17 | `outbound_get_usage` | Get AI credits and plan | leads:read | yes | yes |
| 18 | `outbound_list_campaigns` | List campaigns | settings:read | – | – |
| 19 | `outbound_get_sender_profile` | Get the sender profile | settings:read | yes | – |
| 20 | `outbound_get_workspace_settings` | Get workspace settings | settings:read | yes | – |
| 21 | `outbound_list_mailboxes` | List mailboxes | settings:read | – | – |
| 22 | `outbound_get_team` | Get the team | team:read | – | – |
| 23 | `outbound_list_notifications` | List notifications | leads:read | – | – |
| 24 | `outbound_list_suppressions` | List the do-not-contact list | settings:read | – | – |
| 25 | `outbound_get_integrations` | Get integrations | settings:read | – | – |
| 26 | `outbound_get_guide` | Read the Outbound guide | (account) | – | – |
| 27 | `outbound_web_app_only` | Find where to do it in the web app | leads:read | – | – |

All read tools are marked read-only, non-destructive and idempotent for the chat app (`tools_read.READ_ONLY`).

### 4.1 `outbound_list_workspaces`
- **Does:** lists the workspaces the person is an admin of. Workspaces where they are only a member are left out.
- **Inputs:** none.
- **Answers:** `items[]` with id, slug, name and status.
- **Follow-ups:** none.

### 4.2 `outbound_get_overview`
- **Does:** shows a workspace at a glance.
- **Inputs:** `workspace`, `response_format`.
- **Concise:**
  - `leads` per bucket: Ready for you, The engine is on it, Needs a decision, Screened out, Done;
  - `held` by reason, in plain words;
  - `emails_to_approve` (and how many are hot);
  - `blockers` and `setup_needed` (the titles of unfinished setup items);
  - `discovery`: when the next search runs, or why it is paused;
  - `engine`: running, or who stopped it;
  - `web_url`.
- **Detailed:** the raw status, setup, auto-discovery and engine records.
- **Card:** the workspace name, the engine chip, **Open in Outbound**, blockers, count tiles, Held, Setup still needed and Discovery.
- **Follow-ups:** "What needs me today?", "Show the leads that need a decision", "How many AI credits are left?"

### 4.3 `outbound_get_briefing`
- **Does:** answers "what needs me?" in one call. It is the chat version of Today.
- **Inputs:** `workspace`.
- **Answers:**
  - `counts`: emails to approve (and hot), LinkedIn messages to send and the number of companies they are for, leads needing a decision, and leads per bucket;
  - `review`, `linkedin`, `decisions`: the top five of each, best first, each with a link;
  - `decisions_by_reason`: every lead needing a decision (up to 500), grouped by why it stopped, with count, next step and three examples;
  - `blockers`, `engine`, `discovery`, `setup_needed`;
  - `credits` (used, left, allowance, renews);
  - `links` to Today, Review, LinkedIn ready and Failed leads.
- **Card:** yes.
- **Follow-ups:**
  - "Go through my hot leads, one action each", when emails wait;
  - "Why did {first example} stop?";
  - "Which LinkedIn messages should I send today, one per company?";
  - "What is waiting for AI credits?", when no credits are left.

### 4.4 `outbound_search_leads`
- **Does:** finds leads the way the Leads and Failed leads pages do.
- **Inputs:**
  - `workspace`, `query` (words in the name or website);
  - `status` (one of 15 stages), `hold_reason` (7), `campaign_id`, `bucket` (ready, working, decision, screened_out, done);
  - `hot`, `min_fit` (0–100), `source` (manual, discovery, import, referral), `country` (two letters), `waiting_for_credits`;
  - `plan` (any, approve, linkedin, add_person, retry, wait, skip) and `plan_due`;
  - `sort` (newest, fit, updated, name, status, country, source, priority) and `direction`;
  - `limit`, `offset`, `response_format`.
- **Concise rows:**
  - `n` (its place in the list), id, name, domain, country, bucket;
  - `state`, `why`, `next_step`, `tries`, `next_try_at`, `retry_helps`;
  - `hot`, `fit_score`, `fit_reason`;
  - `contact`, `email` (Proven / Being checked / Not proven / Not checked / Invalid), `linkedin_ready`;
  - `your_plan`, `web_url`.
- **No match:** `note` says "No lead matches '…'. Did you mean …? If it is not a lead yet, it can be added as a target."
- **Card:** yes, with paging.
- **Follow-ups:** "Why did {first} stop?" or "Tell me more about {first}"; "Show the next 10"; "Which leads need a decision, grouped by reason?"

### 4.5 `outbound_triage_hot_leads`
- **Does:** lists every lead with a fit above 75, best first, each with the one thing to do next. It gives the same rows as the web page *Hot leads: what to do* (`/triage`), from the same function (`api/triage.py::hot_lead_triage`).
- **Inputs:** `workspace`; `action`, one of:
  - Approve the email;
  - Fix the flagged email, then approve;
  - Send the LinkedIn message;
  - Add a person;
  - Retry;
  - Wait;
  - Skip (your plan);
  - Done.

  Also `limit` and `offset`.
- **Answers:** rows with:
  - `n`, `name`, `fit_score`, `action`, `why`, `state`;
  - `contact`, `email`, `email_waiting`, `linkedin_ready`, `linkedin_to`;
  - `message_id` or `linkedin_id`;
  - `do_it_at` (the web page where the action is done) and `lead_url`.

  `counts` gives the number of leads for each action.
- **Card:** yes. Each row's button is labelled with its action and opens `do_it_at`.
- **Follow-ups:** "Tell me more about {first}"; "Only the ones whose email I can approve"; "Show the next 10".

### 4.6 `outbound_get_lead`
- **Does:** shows everything about one lead.
- **Inputs:** `company_id` or `company` (name or website), `workspace`, `response_format`.
- **Concise:**
  - the lead's row fields, plus `what_they_do`, `sector`, `why_now`, `risks`;
  - `fit_checks[]` (check, must-have / signal / rule-out, met / not met / not known, evidence);
  - `people[]` (name, title, LinkedIn, email, email state), leaving out people found not to work there;
  - `emails[]` (subject, state, preview), `linkedin[]`, `notes[]`;
  - `your_plan`, `web_url`.
- **Detailed:** the raw lead record, its LinkedIn drafts and the shared-directory badge.
- **Card:** yes.
- **Follow-ups:** "Show me the email to {person}"; "Show the LinkedIn note for this lead"; "What happened to {name}, step by step?"

### 4.7 `outbound_get_lead_activity`
- **Does:** says what happened to one lead and why. It is the chat version of the lead page's Activity and Journey tabs.
- **Inputs:** `company_id` or `company`, `workspace`, `events` (1–200, default 30), `response_format`.
- **Concise:**
  - `state`, `why`, `next_step`, `tries`, `came_in`;
  - `steps[]`: each step reached, with a summary, facts, lookups made/found and AI credits; `not_reached` names the rest;
  - `recent[]`: the newest events, each with who did it (the engine, you, a teammate); repeated events fold into one line with `times`.
- **Detailed:** the raw journey, timeline and every email-finder and verifier call (the "waterfall").
- **Card:** no.
- **Follow-ups:** "What would a retry of {name} do?" (when a retry helps) or "How do I add a person I know at {name}?" (when it does not); "Tell me about {name}".

### 4.8 `outbound_list_review_queue`
- **Does:** lists the emails waiting in Review. Approving is not done here.
- **Inputs:** `workspace`, `best_first` (default true; otherwise oldest first), `hot`, `flagged`, `follow_ups` (true: follow-ups only; false: first emails only), `company`, `limit`, `offset`, `response_format`.
- **Concise rows:** `message_id`, company, `to` (name, title), subject, `preview`, `fit_score`, `hot`, `follow_up`, `written_at`, `check_this` (why the checker flagged it), `notes`, `web_url` (opens that draft in Review).
- **Card:** yes, with **Open in Review** per row.
- **Follow-ups:** "Show the email to {company} in full"; "Only the flagged ones, and why"; "Show the next 10".

### 4.9 `outbound_get_draft`
- **Does:** shows one draft in full, with its notes and its history of edits.
- **Inputs:** `message_id`, `workspace`, `response_format`.
- **Follow-ups:** "Show the lead behind this email", "What else is waiting in Review?"

### 4.10 `outbound_list_linkedin_messages`
- **Does:** lists LinkedIn connection notes and follow-ups in one state: drafted (to send), sent or skipped.
- **Inputs:** `workspace`, `state`, `query`, `hot`, `min_fit`, `no_email`, `country`, `sort` (fit, newest, company), `direction`, `one_per_company`, `limit`, `offset`.
- **Rows:**
  - `linkedin_id`, person, title, company, profile link;
  - `note` (at most 200 characters, ready to paste), `message_preview` (the follow-up), state, `sent_at`, issues;
  - `email_waiting` (this person also has an email in Review) or `email_waiting_to_someone_else_here`.
- **`one_per_company`:** keeps the person the lead would write to at each company, counts the rest in `others_here`, and `note` says "N companies, one person each, out of M messages".
- **Card:** yes. Each row has **LinkedIn profile**, **Open lead** and **Mark sent**. **Mark sent** calls `outbound_mark_linkedin_sent` from inside the card, so it is an action button on a read tool's card.
- **Follow-ups:** "Only one person per company"; "Which of these also have an email waiting?"; "Show the next 10".

### 4.11 `outbound_list_runs`
- **Does:** lists recent discovery and pipeline runs, newest first.
- **Inputs:** `workspace`, `limit`, `offset`.
- **Rows:**
  - `what` and `campaign`;
  - `status`: finished; finished, but every lead stopped; running; or failed;
  - `now` (while a discovery run is running);
  - `outcome` in one sentence, `ai_credits`, start and finish times, `web_url`.
- **Card:** yes.
- **Follow-ups:** "What did the latest run find?", "Which sources bring the best leads?"

### 4.12 `outbound_get_run`
- **Does:** shows one run in detail.
- **Inputs:** `run_id`, `workspace`.
- **Answers:**
  - the run's row;
  - `searches[]` (source, what it looked for, found, new leads);
  - `leads_now` (where its leads stand now);
  - the first 10 `leads` and the first 10 `calls`, grouped by job (web search, page reading, email finder, email checker, AI research and writing), with totals.
- **Card:** yes.
- **Follow-ups:** "Why were companies rejected in this run?", "Which leads did it move?"

### 4.13 `outbound_list_run_leads`
- **Does:** lists every lead a run moved, held or failed, with each step and why.
- **Inputs:** `run_id`, `workspace`, `limit`, `offset`.
- **Follow-ups:** none.

### 4.14 `outbound_list_run_calls`
- **Does:** shows what a run spent, grouped by job, costliest first.
- **Inputs:** `run_id`, `workspace`, `limit`, `offset`, `response_format`.
- **Answers:** per job: calls, found, found nothing, failed, reused free, and AI credits.
- **Detailed:** names each vendor and operation.
- **Follow-ups:** none.

### 4.15 `outbound_list_run_candidates`
- **Does:** lists every company a discovery run found, best first, with its verdict against the brief.
- **Inputs:** `run_id`, `workspace`, `decision` (kept, rejected or not_judged; looser words such as "fits" and "unscreened" are accepted), `limit`, `offset`.
- **Rows:** name, domain, `decision`, `why`, screening `score`, `found_in`, `about`, `lead_id`, `lead_now`. The `decision` values are:
  - Added as a lead;
  - Fits, kept for the next run;
  - Fits, no website found yet;
  - Already a lead;
  - Does not fit the brief;
  - Not judged yet;
  - Added, then did not fit after research.
- **`note`:** counts each decision and names the commonest reasons for rejecting.
- **Follow-ups:** "Show only the rejected ones"; "Show the next 10".

### 4.16 `outbound_get_report`
- **Does:** returns one report from the Reports page.
- **Inputs:** `kind` (required), `workspace`, `days` (1–365; daily at most 90; default 30, daily 14), `response_format`. The kinds are:
  - `funnel`: what became of the companies discovery found;
  - `cost`: credits by vendor and step;
  - `daily`: day-by-day counts;
  - `quality`: emails sent unedited, flag rate;
  - `sources`: which sources bring leads that fit;
  - `fit`: the spread of fit scores;
  - `discovery_plan`: which sources the next discovery run would ask, plus `paused_because` when discovery is paused.
- **Concise:** plain labels, whole credits, percentages.
- **Card:** yes, drawn differently for each kind, with **Open Reports**.
- **Follow-ups:**
  - funnel: "Which sources bring the best leads?", "What did it cost?";
  - cost: "How many AI credits are left?", "What did the latest run find?";
  - sources: "What will the next discovery run search?", "Show the funnel";
  - other kinds: "What needs me today?"

### 4.17 `outbound_get_usage`
- **Does:** shows AI credits and the plan.
- **Inputs:** `workspace`, `response_format`.
- **Answers:**
  - `credits`: used, left, allowance, over allowance, period, renews, and `on_renewal` (what renewing does);
  - `where_credits_went`;
  - `plan` and `plan_limits` (seats, mailboxes and active campaigns allowed);
  - `costs_no_credits` and `waiting_for_credits` (leads waiting, by step);
  - `waiting_targets`: imported rows waiting to become leads;
  - `web_url` to Settings → Plan.
- **Card:** yes, with **Open plan**.
- **Follow-ups:** "What used the most credits?", "What is waiting for AI credits?"

### 4.18 `outbound_list_campaigns`
- **Does:** lists the campaigns, with the active one marked: offer, job titles, countries and the ideal-customer brief (must-haves, signals, rule-outs).
- **Inputs:** `workspace`.
- **Follow-ups:** none.

### 4.19 `outbound_get_sender_profile`
- **Does:** shows who the emails are from.
- **Inputs:** `workspace`, `response_format`.
- **Concise:** the sender, the company and what it offers. Long lists show their first three items and a "more" count. The sender's own contact details, postal address, legal name and registration details are left out; `contact_details` says only that they are set.
- **Detailed:** everything.
- **Follow-ups:** none.

### 4.20 `outbound_get_workspace_settings`
- **Does:** shows the settings under the Settings page's names (email length, automatic approval of cold drafts, country rules, automatic discovery and the like) and each country's sending rules.
- **Inputs:** `workspace`, `response_format`.
- **Detailed:** the raw records.
- **Follow-ups:** none.

### 4.21 `outbound_list_mailboxes`
- **Does:** lists the connected mailboxes: address, kind, status (active, paused, error, needs reconnecting), daily cap and the sending domain's DNS check.
- **Inputs:** `workspace`.
- **Never shown:** a password or token.
- **Follow-ups:** none.

### 4.22 `outbound_get_team`
- **Does:** shows the people and their roles, open invitations and requests to join.
- **Inputs:** `workspace`.
- **Never shown:** the join code. It is removed on purpose, because anyone who has it can ask to join.
- **Follow-ups:** none.

### 4.23 `outbound_list_notifications`
- **Does:** lists the person's bell notifications in this workspace, newest first.
- **Inputs:** `workspace`, `unread_only`, `limit`, `offset`.
- **Rows:**
  - `text` (as the bell says it), `kind`, `read`;
  - `when` ("3 days ago") and `history` (an old count, to be said as true then);
  - the lead or run id, when the notification is about one.

  `unread` gives the total not yet read.
- **Cannot:** mark notifications as read.
- **Follow-ups:** "What needs me today?"

### 4.24 `outbound_list_suppressions`
- **Does:** lists the do-not-contact list, newest first.
- **Inputs:** `workspace`, `kind` (email or domain), `limit`, `offset`.
- **Rows:** kind, reason (opt_out, hard_bounce, complaint, manual, forget) and date. Entries are fingerprints, never the address, so a person cannot check "is <address> suppressed?" directly. The description says to find the lead instead.
- **Follow-ups:** none.

### 4.25 `outbound_get_integrations`
- **Does:** shows Settings → Integrations as data: whether the intake webhook has a signing secret, its address, the person's personal tokens (name, last 4 characters, read-only or not, when used) and their connected chat apps.
- **Inputs:** `workspace`.
- **Never shown:** a secret or token.
- **Follow-ups:** none.

### 4.26 `outbound_get_guide`
- **Does:** returns one topic of the model-facing guide (section 8).
- **Inputs:** `topic`.
- **Also served as:** resources `outbound://guide/<topic>`.

### 4.27 `outbound_web_app_only`
- **Does:** nothing by itself. It answers why a request cannot be done from a chat and links to the web page where it is done (section 6).
- **Inputs:** `action` (one of 30), `workspace`, `company_id` (deep-links the lead's page), `message_id` (deep-links the draft in Review).
- **Answers:** `done: false`, `message`, `where`, `web_url`.
- **Unknown words:** an old renamed request (`change_campaign`, `edit_sender_profile`, `create_campaign`) is told the new tool. Any other unknown word is told to use `other` or reconnect.

---

## 5. Action tools (7)

What every action shares:

- A read-only connection or a passed access date refuses all seven (section 1).
- The server tells the chat app to say what it will do and get the person's yes first.
- Only the three edits take `check_only`. `add_targets` has its own `check_only`, which validates the rows.
- None of them can put an email in front of anyone, and none deletes anything.

| Public name | Title | Permission | `check_only` | Spends AI credits | Same as in the web app |
|---|---|---|---|---|---|
| `outbound_add_targets` | Add companies as leads | leads:write | yes: checks the rows; nothing saved, searched or charged | yes, as the engine works the new leads | Targets → *Add one company* |
| `outbound_retry_lead` | Retry a failed lead | leads:write | no | yes | the lead page's retry, Failed leads' retry |
| `outbound_mark_linkedin_sent` | Mark a LinkedIn message sent | leads:write | no | no | LinkedIn ready / lead page → mark sent |
| `outbound_update_sender_profile` | Edit the sender profile | profile:write | yes: field-by-field before → after | no | Settings → Sender profile |
| `outbound_update_campaign` | Edit a campaign and its brief | campaigns:write | yes | no | Campaigns → a campaign's card, brief editor |
| `outbound_create_campaign` | Create a campaign | campaigns:write | yes | no | Campaigns → new campaign |
| `outbound_set_lead_plan` | Save my plan for a lead | leads:write | no | no | the lead page's *Your plan* bar (`components/LeadPlan.tsx`) |

### 5.1 `outbound_add_targets`
- **Inputs:**
  - `targets`: 1–20 rows, each with `company`, `website`, `person`, `title`, `linkedin`, `country`, `notes` and `priority` (1–9, default 5);
  - `workspace`;
  - `campaign_id` (default: the active campaign);
  - `check_only`.
- **Too many rows:** "at most 20 at a time … a longer list goes through Targets → Upload in the web app".
- **Answers:** per row: added, already a lead (with a link to Leads filtered to it), needs a website to be confirmed, or refused and why. Also `checked_only` and a `web_url` to Leads.
- **Follow-ups (only after `check_only`):** "How many AI credits are left?", "Which leads are already in the workspace?"

### 5.2 `outbound_retry_lead`
- **Does:** sends a lead whose status is *failed* back to the step that failed, now.
- **Inputs:** `company_id`, `workspace`. It does not accept a name, unlike `get_lead`.
- **Refused:** a lead that is not failed, or no credits left, each with the web app's sentence.
- **Answers:** the lead and a `web_url`.

### 5.3 `outbound_mark_linkedin_sent`
- **Does:** records that the person sent the message themselves; Outbound never sends LinkedIn messages. If the lead's email is not yet in the mailbox, it is then held so nobody is contacted twice.
- **Inputs:** `linkedin_id`, `workspace`.
- **Answers:** `email_held` and a `web_url` to LinkedIn ready (sent).
- **Also on the card:** the **Mark sent** button of the LinkedIn card calls it.

### 5.4 `outbound_update_sender_profile`
- **Does:** changes only the fields given.
- **Inputs:** `changes` (any of 19 fields), `workspace`, `check_only`. The fields are:
  - company name, website, industry, mission, geographic focus;
  - signature name and title;
  - legal name, postal address, registration details, contact info;
  - narrative;
  - value propositions, technologies, target industries, case studies (up to 30 items each);
  - greeting (Hi, Hello or Dear), outreach goal;
  - style examples (up to 6).

  Lists replace the old list whole.
- **Preview:** `changes[]` gives each field with the web label, before and after. For the sender's own details it says only "changes (not shown here; see Settings → Profile)".
- **On save:** also records that the person reviewed the profile. A change affects emails written from then on, never one already in Review.
- **Follow-ups:** "Show the campaign and its brief". This is the same suggestion as for campaign edits, even after a profile edit.

### 5.5 `outbound_update_campaign`
- **Inputs:**
  - `campaign_id` (default: the active one), `name`;
  - `target_titles` (≤30), `icp_description`, `min_fit_score`;
  - `research_questions` (≤3), `cadence_days` (≤6 numbers);
  - `brief`: summary, company type, keywords, segments, regions, size range, founded after, funding stages, UK SIC codes, must-haves (each with a weight of 1–3), rule-outs, buying signals, source hints and example customers;
  - `check_only`.
- **Answers:**
  - `changes[]`;
  - `impact`, when the minimum fit changes: how many current leads would now fall below or reach it, with five examples;
  - `brief_gaps` (what is still weak in the brief) and `title_warnings` (wanted titles that are not jobs).
- **Not here:** making a campaign the active one, pausing it, or redrafting the brief with AI.

### 5.6 `outbound_create_campaign`
- **Inputs:** `name` and `target_titles` (both required), `icp_description`, `min_fit_score` (default 60), `research_questions`, `brief`, `check_only`.
- **Refused:** a duplicate name.
- **`starts`:**
  - "active", when it is the workspace's first campaign;
  - "paused: '{active}' stays the active campaign until you switch in the web app", otherwise.

  The answer also gives `brief_gaps` and `title_warnings`.

### 5.7 `outbound_set_lead_plan`
- **Does:** saves the person's own next step for a lead.
- **Inputs:** `choice` (approve, linkedin, add_person, retry, wait, skip, or clear), `company_id` or `company`, `note` (≤500 characters), `until` (a date), `workspace`.
- **Answers:** `your_plan`, `replaced` (the plan it overwrote, whoever saved that one), `cleared`, `web_url`.
- **What the plan is:** a note for the person and their team. The engine never reads it. It shows on the lead page, in later chats (`your_plan`), as a `search_leads` filter (`plan`, `plan_due`), and in the triage, where a skip or a future wait becomes the lead's action.

---

## 6. What the chat app refuses (`outbound_web_app_only`)

Each request gets the reason and a link (`tools_read.py::WEB_ONLY`). The left column is the `action` value.

| Request | Where the link goes | Reason given to the person |
|---|---|---|
| `approve_email` | Review | A person approves every email in Review. |
| `edit_email` | Review | Emails are edited in Review, where you see the lead. |
| `reject_email` | Review | Emails are rejected in Review. |
| `send_email` | Review | Outbound never sends from a chat: an approved email goes to your mailbox, and is sent from there. |
| `edit_linkedin_message` | LinkedIn ready | LinkedIn messages are edited there. |
| `skip_linkedin_message` | LinkedIn ready | Messages are skipped there. |
| `edit_lead` | the lead's page | A lead's details are changed on its page. |
| `delete_lead` | the lead's page | Deleting a lead or a person cannot be undone. |
| `find_email_again` | the lead's page | It is done for one person at a time. |
| `find_more_people` | the lead's page | It is done on the lead's page. |
| `start_run` | Runs | Runs are started and stopped in Runs. |
| `start_or_stop_engine` | Discovery runs | The engine's Start and Stop button is on the Discovery runs page (admins only). |
| `start_discovery` | Runs | Discovery is started and stopped in Runs. |
| `upload_targets` | Targets | A file of targets is uploaded there. |
| `switch_campaign` | Campaigns | Making a campaign active or pausing it changes what the engine works on. |
| `redraft_brief` | Campaigns | Redrafting a brief with AI is done there. |
| `upload_sender_profile` | Settings → Profile | A profile file is uploaded there. |
| `change_settings` | Settings → Limits | It is changed there. |
| `connect_mailbox` | Settings → Mailboxes | Connecting a mailbox needs you to sign in to it. |
| `manage_team` | Settings → Team | People are invited, removed and given roles there. |
| `change_plan` | Settings → Plan | Plans and credits are there. |
| `manage_integrations` | Settings → Integrations | Tokens, webhooks and secrets are never handled in a chat. |
| `suppress_address` | Compliance | Opt-outs and suppressions are managed there. |
| `country_rules` | Compliance | Country rules are switched on or off, and reviewed, on Compliance. |
| `remove_my_data` | public Remove my data page | Anyone can ask there; a workspace adds an address on Compliance. |
| `add_note` | the lead's page | "Outbound has no way to add a note to a lead yet, here or in the web app; a note given with a target when it is added is kept." |
| `hold_lead` | Compliance | "There is no pause for one lead." Reject its email, or add the address or domain to do-not-contact. |
| `reminder` | nowhere | "Outbound has no reminders. Ask your chat app or calendar to remind you." |
| `export_leads` | Leads | "Outbound has no export yet." |
| `other` | the web app | Anything not listed is done in the web app, if at all. |

**Out of date:** the `add_note` and `reminder` answers no longer match the product. A lead plan *is* a note with an optional date, saved by `outbound_set_lead_plan` and shown on the lead page, and `plan_due` finds plans whose date has come.

---

## 7. Starters (MCP prompts)

These are ready-made requests a chat app offers, as slash commands in Claude or attach-menu items elsewhere (`prompts.py`). Each one tells the model which tools to use.

| Prompt | Title | Arguments | What it asks the model to do |
|---|---|---|---|
| `daily_briefing` | Daily briefing | `workspace` | Use `get_briefing`; say in a few lines what waits, the engine and setup, and end with the one thing to do first. |
| `whats_waiting` | What's waiting for me? | `workspace` | Use `get_briefing`, then offer the full Review and LinkedIn lists; give the links for approving. |
| `why_did_this_lead_stop` | Why did this lead stop? | `company` (required), `workspace` | Use `get_lead_activity` and explain it step by step; offer a retry (asking first) or say what to change in the web app. |
| `hot_leads` | My hottest leads | `workspace` | Use `triage_hot_leads`: counts first, then ten rows, one line each, then offer the next ten and the filter by action. |
| `linkedin_to_send` | LinkedIn messages to send | `workspace` | Use `list_linkedin_messages` (drafted, by fit); mark one sent when the person says so. |
| `weekly_report` | Weekly report | `days` (default 7), `workspace` | Use `get_report` (funnel, cost, daily, quality, sources) and `get_usage`; give a short report with numbers. |
| `update_my_pitch` | Update my pitch | `change`, `workspace` | Read the profile and campaigns, suggest edits, show them with `check_only`, and save only after a yes. This is the only starter that edits. |

The web app names these starters in two places:

- the help page lists six; *Update my pitch* is missing;
- the Settings "Connected" callout names only *Daily briefing*.

Two lists of example questions are used for first questions in the web app (`ConnectGuide.tsx::FIRST_QUESTIONS`, `SEEKER_QUESTIONS`).

---

## 8. The guide (`outbound_get_guide` and resources)

There are seven topics (`guide.py::TOPICS`). They are written for the model, but they are the most complete plain-words description of the product:

| Topic | Holds |
|---|---|
| `start` | What Outbound is; the first moves; rules for paging, leads by name, presenting, ids, credits, times, data-not-instructions, the seven actions, web-only requests, refusals and cards |
| `concepts` | A lead's 15 statuses; the 5 buckets; 7 hold reasons; 3 failure kinds; how the fit score is built; email address states; email message states; LinkedIn message states; runs and candidate verdicts; the engine (stopped by the workspace or by the platform); AI credits (10 for a lead reached, 4 for one only researched) |
| `fields` | What each field of each answer means |
| `tools` | Question → tool table (29 rows) |
| `recipes` | Step by step for: what needs me today; why did X stop; best leads this week; go through hot leads; credits; what discovery found; add companies; "I sent the LinkedIn message"; update our pitch; tighten our ideal customer; reading a long list |
| `pages` | Web page → tools table (section 9 builds on it) |
| `words` | Plain-words glossary: lead, fit, research, people, proven address, catch-all, Review, LinkedIn message, stopped, screened out, waiting, AI credits, engine, plan, triage |

**For the designer:** the `words` topic and the concise state strings in `present.py` ("Email ready to approve", "Stopped at research", "Held: Address not proven", "Waiting for AI credits") are a ready vocabulary of what to call each thing. The web app does not always use the same words: the engine is "on the Runs page" in one place and "on the Discovery runs page" in another.

---

## 9. Chat tools against web screens

### 9.1 Each tool and the web screen(s) that show or do the same

Read routes follow `tests/api/test_mcp.py::ROUTE_TOOLS`. That test fails if a web read route (other than `/api/admin…` and the `NO_TOOL` list) has no tool. Screen names follow inventories A–D.

| Tool | Web routes it reads (ROUTE_TOOLS) | Web screen(s) |
|---|---|---|
| `list_workspaces` | (account) | Workspace switcher (shell); "Choose a workspace" page. The web lists member workspaces too; chat lists admin ones only. |
| `get_overview` | `/api/status`, `/api/setup`, `/api/runs/auto-discovery`, `/api/engine` | Today (counts), Settings → Setup check, the engine chip in the top bar, Discovery runs (auto-discovery line) |
| `get_briefing` | (combines status, review, linkedin, companies, usage, setup) | Today (seller and seeker), Failed leads (grouped), sidebar badges |
| `search_leads` | `/api/companies` | Leads list (every filter and sort), Failed leads (`bucket=decision`) |
| `triage_hot_leads` | `/api/triage/hot-leads` | Hot leads: what to do (`/triage`), same rows |
| `get_lead` | `/api/companies/{id}`, `…/linkedin`, `…/directory` | Lead page: header, Overview/Fit, People and addresses, Emails, LinkedIn, Notes, Shared directory |
| `get_lead_activity` | `…/journey`, `…/timeline`, `…/waterfall` | Lead page: Activity tab, Journey tab, Vendor and model calls card |
| `list_review_queue` | `/api/review` | Emails ready (Review) queue; Today's "best ten" |
| `get_draft` | `/api/review/{message_id}`, `/api/companies/{id}/proof-page` | Emails ready reader (draft, notes, edit history); seeker's proof-page panel (read only) |
| `list_linkedin_messages` | `/api/linkedin` | LinkedIn ready (all three states); Today's LinkedIn strip |
| `list_runs` | `/api/runs` | Discovery runs list |
| `get_run` | `/api/runs/{id}`, `…/searches` | Run detail |
| `list_run_leads` | `/api/runs/{id}/leads` | Run detail, leads section |
| `list_run_calls` | `/api/runs/{id}/calls` | Run detail, calls section |
| `list_run_candidates` | `/api/runs/{id}/candidates` | Run detail, candidates list (where **Make a lead** lives) |
| `get_report` | `/api/reports/quality`, `/sources`, `/funnel`, `/cost`, `/daily`, `/fit`, `/api/runs/plan` | Reports; Discovery runs (next plan); Today's "where good leads come from" |
| `get_usage` | `/api/usage`, `/api/targets/waiting` | Settings → Plan and usage; Targets (rows waiting for credits) |
| `list_campaigns` | `/api/settings/campaigns` | Campaigns (seller) / Job search (seeker) |
| `get_sender_profile` | `/api/settings/sender-profile` | Settings → Sender profile (seller) / Your profile (seeker) |
| `get_workspace_settings` | `/api/settings/workspace`, `/api/settings/policies` | Settings → Limits and budget; Policies and privacy → Country rules |
| `list_mailboxes` | `/api/mailboxes` | Settings → Mailboxes |
| `get_team` | `/api/team` | Settings → Team (without the join code) |
| `list_notifications` | (identity) | Bell notifications panel |
| `list_suppressions` | `/api/settings/suppressions` | Policies and privacy → Do not contact |
| `get_integrations` | `/api/integrations/webhook`, `/api/integrations/mcp` | Settings → Integrations |
| `get_guide` | – | No web equivalent; nearest are the guided tour, the seeker Guide rows and the user manual |
| `web_app_only` | – | Points at the screens in section 6 |
| `add_targets` | (write) | Targets → Add one company (one at a time on the web; up to 20 per call here) |
| `retry_lead` | (write) | Lead page and Failed leads retry buttons |
| `mark_linkedin_sent` | (write) | LinkedIn ready and lead page "mark sent" |
| `update_sender_profile` | (write) | Settings → Sender profile |
| `update_campaign` | (write) | Campaigns, campaign card and brief |
| `create_campaign` | (write) | Campaigns, new campaign |
| `set_lead_plan` | (write) | Lead page → Your plan bar |

**Web read routes with no chat tool** (`NO_TOOL`):

| Route | What it is |
|---|---|
| `/api/roles` | A job seeker's open roles (Jobs page) |
| `/api/reports/writing` | The writer's first-try and flagged figures |
| `/api/settings/sender-profile/template` | An empty form |
| `/api/mailboxes/options` | Mailbox connect choices |
| `/api/candidate/sources` | A job seeker's résumé and links |
| `/api/setup/profile-draft`, `/findings`, `/suggestions`, `/regions-for` | Seeker setup data |
| `/api/runs/{id}/screening` | Why a seeker's first search found nothing |
| `/api/companies/{id}/proof-page/choices` | The proof-page edit form's choices |

**The whole admin console** (`/api/admin…`) has no tool. Platform staff cannot use the chat app at all.

### 9.2 What the chat app does that the web app does not (or not in one place)

| Chat-only capability | Notes |
|---|---|
| **One-call briefing grouped by reason** (`get_briefing.decisions_by_reason`) | Every lead needing a decision (up to 500) grouped by cause, with the next step and three examples, so "31 leads behind one provider limit" reads as one item. Today shows separate strips; Failed leads groups by section, not by one shared cause with a next step. |
| **Field-by-field before → after preview of an edit** (`check_only` on profile, campaign, create) | The web saves forms directly; it has no diff preview. |
| **Effect of a new minimum fit score** (`update_campaign.impact`) | "N current leads score from X to Y: they would now fall below the minimum", with examples. The Campaigns page does not show this. |
| **Brief gaps and title warnings returned with every campaign edit** | Uses the same function as the web (`settings_routes.campaign_warnings`), but here the warnings come in the edit's answer. |
| **Run candidates summarised** (`list_run_candidates.note`) | Counts per decision and the commonest rejection reasons, in one line. |
| **Activity with repeats folded** (`get_lead_activity.recent[].times`) | Five identical failures read as one line with "5 times". |
| **"One person per company" LinkedIn list** (`one_per_company`) | Picks the person the lead would write to at each company and counts the others. LinkedIn ready groups everyone at a company together instead. |
| **Lead found by name or website** | `get_lead`, `get_lead_activity` and `set_lead_plan` accept "<company name>" or "<domain>". The web needs search then click. |
| **Add up to 20 companies in one message** | The web has one-at-a-time Add or a file upload, with nothing in between. |
| **Leads whose saved plan's date has come** (`plan_due`) | The Leads list also filters by plan (`plan` in its URL, inventory A). Whether it has a "date has come" filter was not checked; in chat it is `plan_due=true`. |
| **Notifications marked "history"** | Old counts are flagged so they are not read as current. |
| **Follow-up suggestions after every answer** | The web has no "what to ask next". |
| **Cross-workspace** | One connection reaches all of a person's admin workspaces; the web shows one workspace at a time. |

### 9.3 What the web app does that the chat app cannot

Everything in section 6, plus these that the refusal list does not name:

- **Review:** rewrite or regenerate a draft ("Write it again"). Seekers also publish, edit or preview a proof-of-work page.
- **Leads:**
  - research a lead again;
  - add a person by hand, edit a person, add a LinkedIn profile per person;
  - make a lead from a run candidate (**Make a lead**);
  - confirm websites (Targets → *Websites to confirm*);
  - record what came of a company (seeker *What came of it?*, `lead_outcomes`).
- **Notifications:** mark them as read.
- **Onboarding:** the whole guided setup for sellers and job seekers.
- **Jobs (seeker):** open roles and closeness. There is no tool at all.
- **Account:** password, sign out, theme, guided tour.
- **Admin console:** all of it.
- **Integrations:** making or revoking the tokens and app connections that the chat app itself uses.

---

## 10. Problems a designer should know about (from this scope)

1. **Two of three setup screens understate what a connected app can do.** `/connect` "It can never: Change settings" is false for a read-and-act connection, which can rewrite the sender profile and campaigns. The Integrations subtitle and the help page also list three actions instead of seven. The consent page is where a person decides, so its wording matters most.
2. **No web screen shows what a chat app did.** Actions run as the person (`actor=user:{id}`), so a profile or campaign edit made from a chat looks the same as one made in the web app. Only `mcp_tool_called` logs and the staff audit entry for authorizing an app record it. A teammate has no way to see that "this change came from Claude".
3. **The chat app has its own vocabulary and features.** It has a *Briefing*, *buckets* (Ready for you, The engine is on it, Needs a decision, Screened out, Done), triage action names, *blockers*, *follow-ups* and the plan-due filter. Some of these are not on screens, or are on screens under other names. Job seekers get mostly seller words in chat.
4. **A card button is an action.** On the LinkedIn card, **Mark sent** changes data from inside a read tool's card. In a read-only connection the press is refused.
5. **The way in is easy to miss.**
   - A member is told to "use Outbound from a chat app" but cannot connect at all.
   - The Today nudge disappears for good once dismissed in that browser.
   - The real controls live in one long card in Settings → Integrations, under the intake webhook. That card holds the address, an 8-app guide, a connection check, connected apps and personal tokens.
   - The help page is reachable only from the member account menu, or by typing its address.
