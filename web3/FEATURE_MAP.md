# web3 feature map

Every feature the product has today (web2 screens, the workspace API, the admin console) and
where it lives in web3. Built from `web3/openapi.json` (all `/api/*` paths), `web2/src/router.tsx`,
`web2/src/app/nav.ts`, `web2/src/pages/settingsTabs.ts`, `web2/src/tour/steps.ts` and
`web2/src/admin/`. A row without a web3 home is a gap; there are none — keep it that way when
adding a route.

## Information architecture

```
Public (no sidebar)        Sign in · Forgot / reset password · Invitation accept · OAuth return
                           · Remove my data · Workspace picker / create · Join request
Onboarding (no sidebar)    /w/{slug}/onboarding — 5 steps + "what Outbound does for you" panel
Workspace app  /w/{slug}
  Work        Today · Emails ready (badge) · LinkedIn ready (badge) · Hot leads: what to do
              · Failed leads (badge)
              (a job seeker's Companies group also has Jobs, /jobs, between Companies and Add companies)
  Leads       Leads · Add leads · Discovery runs · Campaigns
  Workspace   Reports · Policies & privacy · Settings
  Everywhere  ⌘K command palette · notifications bell · credits meter · theme (light/dark/system)
              · account menu (tour, account, sign out) · workspace switcher · campaign gate
Admin console  /admin — Overview · Customers · Users · Plans · Settings · Vendors & keys
               · Lead directory · Audit log
```

## Workspace features → web3 home

| Feature | API | web3 home |
|---|---|---|
| Sign in / out, sign out other sessions | `auth/login`, `logout`, `logout-others` | Public · Account menu · Settings → Account |
| Forgot / reset / change password | `auth/password/*` | Public · Settings → Account |
| Delete my account | `auth/account/delete` | Settings → Account (danger zone) |
| Accept invitation (new or existing user) | `auth/invitations/{token}*` | Public: Invitation |
| Public "remove my data" | `auth/remove-my-data*` | Public: Remove my data |
| Who am I, workspaces, roles | `auth/me` | Shell (switcher, role-aware nav, read-only banner for superadmin) |
| Create workspace, join requests | `me/workspaces`, `me/join-requests` | Workspace picker |
| Notifications + mark read | `me/notifications*` | Bell drawer (grouped by run/lead, deep links) |
| Setup checklist | `setup` | Onboarding stepper · Today "finish setup" card · Settings → Setup |
| AI profile draft from website | `setup/profile-draft` | Onboarding step 1 |
| AI campaign draft | `setup/campaign-draft` | Onboarding step 3 · Campaigns |
| Engine status / worker heartbeat | `status` | Today engine strip · shell status dot |
| Pipeline counts | `status`, `companies` | Today pipeline flow (each stage links to filtered Leads) |
| Review queue, show one | `review`, `review/{id}` | Review (3-pane, keyboard J/K/A/E/R) |
| Approve / reject / revise / AI rewrite | `review/{id}/approve|reject|revise|rewrite` | Review action bar + editor with diff; a flagged email lists what the checker said and asks for *I read what the checker flagged…* before **Approve** (editing it also counts), `acknowledge_flag` |
| Failed leads: holds, stopped steps, websites, with fit, tries, person and credits per row | `companies` (`bucket=decision`, `include=summary`), `targets/waiting` | Failed leads (tabs by reason, filters and sort, row details, bulk bar) |
| Retry one / many failed (by step) | `companies/{id}/retry`, `companies/retry` | Failed leads · Lead detail |
| Release one / many holds, policy holds | `release-hold`, `release-holds`, `release-policy-holds` | Failed leads · Policies |
| Find email again (one / all catch-all) | `companies/find-email-again`, `contacts/{id}/retry-email` | Failed leads · Lead detail |
| Resume leads waiting for credits | `companies/resume`, `companies/{id}/resume`, `targets/resume` | Failed leads · credits meter popover |
| Confirm website for uploaded rows | `targets/{row_id}/confirm` | Failed leads → Websites · Add leads |
| Leads list with filters in URL | `companies` | Leads (saved views, filter pills, fit pill, status chip) |
| Sort leads by any column, either way | `companies?sort&direction` | Leads (Sort menu, direction arrow, column titles) |
| Lead website icons | DuckDuckGo icon service (CSP `img-src`) | Leads (`ui/lead.tsx::LeadIcon`, initials if none) |
| Set or remove a person's LinkedIn profile | `PATCH contacts/{id}` (`linkedin_url`) | Lead page: person **Remove**, **Edit** field |
| Find more people by role, with email, LinkedIn, both or neither | `POST companies/{id}/find-people`, `POST companies/find-people` | Lead page (People) · Leads page (the leads shown) |
| Lead detail: status, next actions, edit fields | `companies/{id}` GET/PATCH | Lead detail header + inline edit (manual fields marked) |
| Research again / requalify | `research-again`, `requalify` | Lead detail actions |
| Your plan for a lead (approve, LinkedIn, add a person, retry, wait, skip; note, until date) — ADR 0041 | `PUT companies/{id}/plan`; `plan` on `companies/{id}` and `companies` | Lead detail ("Your plan", under the status row) · plan tag on Leads and Failed leads rows · Activity ("Plan saved") |
| Plans due (a saved plan whose "until" date has come) | `companies?plan=any&plan_due=true` | Today → "Plans due" section (up to 5, "See all" → Leads filtered) |
| Filter leads by plan | `companies?plan=…&plan_due=…` | Leads → Filters → "Plan" (Has a plan · Plan due now · each choice; `?plan=` in the address) |
| Hot-lead triage: one next action per hot lead | `triage/hot-leads` | Hot leads: what to do (`/triage`, sidebar under Work, ⌘K) |
| Qualification breakdown | `companies/{id}` | Lead detail "Why this lead" card |
| People: add, confirm, not here, remove, edit | `people`, `contacts/{id}*` | Lead detail People card |
| Change recipient, check people | `change-recipient`, `check-people` | Lead detail People card |
| Consent record per contact | `contacts/{id}/consents` | Lead detail People card |
| Suppress contact / company, delete lead | `contacts/{id}/suppress`, `companies/{id}/suppress|delete` | Lead detail danger menu |
| Skip / restore email verification | `contact-emails/{id}/skip-verification` | Lead detail email row |
| Email waterfall (which vendor found/verified) | `companies/{id}/waterfall` | Lead detail "How we found the address" stepper |
| Shared directory badge, report, skip | `companies/{id}/directory*` | Lead detail Directory card |
| Country policy skip / revoke | `companies/{id}/policy-skip` | Lead detail Country rule card |
| Timeline / Activity (vendor call detail) | `companies/{id}/timeline` | Lead detail Activity tab |
| Journey (8 stages, how it arrived) | `companies/{id}/journey` | Lead detail Journey tab (was separate page) |
| LinkedIn lookup per person | `contacts/{id}/find-linkedin` | Lead detail People card |
| LinkedIn drafts: write, edit, sent, skip, restore | `contacts/{id}/linkedin`, `linkedin*`, `companies/{id}/linkedin` | LinkedIn ready page (filters, sort; companies on the left with their people grouped, the chosen company's messages on the right, J/K; Today's sideways strip) · Lead detail |
| Add one company | `targets` | Add leads → Single |
| Upload a list | `targets/upload` | Add leads → Upload (drag-drop, column mapping preview) |
| Intake webhook info / rotate secret | `integrations/webhook*` | Add leads → Webhook · Settings → Integrations |
| Chat apps (MCP): server address, personal tokens (make, list, revoke), connected apps (disconnect) | `integrations/mcp*` | Settings → Integrations, *Chat apps (MCP)* card (admins only) |
| Start and stop the engine (automatic work) | `engine`, `engine/stop`, `engine/start` | Discovery runs header (admins); notice on Today and Discovery runs; admin console customer *More* menu (`admin/customers/{id}/engine`) |
| Country rules on or off, set by staff | `admin/settings`, `admin/customers/{id}/country-rules` | Admin console: Platform settings card; customer *More* menu. Compliance says when Outbound has them off |
| A customer's "Stop while Review holds", set by staff | `admin/customers/{id}/review-limit` | Admin console customer *More* menu |
| Connect a chat app: steps per app (incl. Gemini, Gemini CLI), install links, live connection check | `integrations/mcp` | Settings → Integrations, *Chat apps (MCP)* card (`src/ui/ConnectGuide.tsx`); suggestion on Today (`src/ui/ChatAppsNudge.tsx`); account menu; public `/help/chat-apps` |
| Approve a chat app signing in (OAuth consent) | `oauth/sign-ins/{request_id}` | `/connect?request=…` (`src/app/Public.tsx::ConnectApp`, outside a workspace) |
| Runs list, start run, cancel | `runs` GET/POST, `runs/{id}/cancel` | Discovery runs (live-run card with steps; *While it runs* shows `runs/auto-discovery` `waiting_for_review`; a job seeker's *Start a run* has **Where to look**, `RunPlaces`, which sends `places` and re-reads `runs/plan?places=`; a run's row says *In Germany*) |
| Auto-discovery state (paused at 50 drafts) | `runs/auto-discovery` | Discovery runs header · Today engine strip |
| Run detail: leads, calls, searches, candidates | `runs/{id}/*` | Run detail tabs |
| Promote candidate ("Make a lead") | `candidates/{id}/promote` | Run detail Candidates tab |
| Campaigns: list, create, edit, activate, pause | `settings/campaigns*` | Campaigns (one active, gate when none) |
| ICP brief + regenerate | `settings/campaigns/{id}/brief/regenerate` | Campaigns "Who we look for" |
| Reports: funnel, cost, quality, sources | `reports/*` | Reports (charts, date range) |
| Country policies on/off | `settings/policies*` | Policies & privacy |
| Suppression list | `settings/suppressions` | Policies & privacy |
| Forget a person (GDPR) | `privacy/forget` | Policies & privacy |
| Sender profile + JSON template download | `settings/sender-profile*` | Settings → Profile · Onboarding 1–2 |
| Workspace settings (limits, auto-approve cold) | `settings/workspace` | Settings → Limits |
| Mailboxes: list, OAuth, IMAP, test, pause, resume, sender, default, disconnect, options | `mailboxes*` | Settings → Mailboxes · Onboarding 5 |
| DNS check (SPF/DKIM/DMARC) | `settings/mailboxes/{id}/dns-check` | Settings → Mailboxes · Onboarding 5 |
| Plan, usage, request credits | `usage`, `usage/request-credits` | Settings → Plan · credits meter |
| Team: members, roles, invites, join code, join requests | `team*` | Settings → Team |
| Product tour | — | Account menu + `?` key; steps for every web3 screen |

## Job-seeker workspaces → web3 home (phase 6j)

Same pages and paths, other words (`src/lib/words.ts`). Only in a job-seeker workspace:

| Feature | API | web3 home |
|---|---|---|
| Sources: the résumé (enough by itself); websites, GitHub accounts, LinkedIn, other documents behind "Add more sources (optional)" | `candidate/sources*` | Onboarding → Your résumé (`pages/onboarding/seeker/SeekerSetup.tsx::YourResume`) · Settings → Your profile |
| Half-done setup: Today sends to the open step; the gate shows "Continue setup: What we suggest"; the job-search form only for a confirmed profile without a search | `setup` | `app/Shell.tsx` · `pages/onboarding/seeker/SeekerGate.tsx` (`lib/seeker.ts::setupComesFirst`) |
| What we suggest: every setup field as suggestions with sources or a reason; tap to add, Add all, Add everything; a pick where sources disagree; one-tap answers for what no source says; saves nothing | `setup/suggestions` | Onboarding → Here's what we suggest (`?step=3`, `pages/onboarding/seeker/Suggest.tsx`; source chips in `Found.tsx`) |
| Check and confirm: profile and job search in open fields with source chips, one tick, one save | `settings/sender-profile`, `settings/campaigns`, `campaigns/{id}/brief/regenerate`, `setup/profile-draft` | Onboarding → Check and confirm (`?step=4`, `pages/onboarding/seeker/Confirm.tsx`) · Settings |
| Job search | `settings/campaigns` | Onboarding → Check and confirm · Job search · the gate (`JobSearch.tsx::WantForm`) |
| First companies (first search) | `runs`, `targets` | Today, until a company is added (`pages/SeekerToday.tsx::FirstSearch`) |
| Company size (All, Start-ups, Scale-ups, Large) | `settings/campaigns` (`icp_brief.size_classes`) | Onboarding → Check and confirm · Job search (`ui/CompanySize.tsx`) |
| Open roles, check again, filter | `companies/{id}/open-roles`, `companies?matching_roles` | Company → Fit · Companies · Notes ready |
| Jobs: every open role close to what the person looks for, across companies (job seekers only) | `roles` | Jobs page `/jobs` (`pages/Jobs.tsx`: counts line, All/Close/Related chips, search, title opens the posting, company opens its page, Show more by 50; a seller sees "not found"; *More roles on Work at a Startup* links each Y Combinator lead's YC jobs page, `YcJobs`; the lead's Open roles card has the same link, `OpenRoles.tsx::YcJobsLink`) |
| Proof-of-work page: preview, edit, take down | `review/{id}/page`, `companies/{id}/proof-page*` | Notes ready · Company |
| What came of a company: set, clear, filter, count | `companies/{id}/outcome`, `companies?outcome`, `reports/quality` | Company · Companies · Reports |

## Admin console → web3 home

Overview (counts, sellers and job seekers; requests for a new workspace, approved with a chosen
kind); Customers (kind column, filter and invite; plan, access, status, engine, country rules,
review limit, deletion, overrides, grants, resume, dismiss request, members, mailbox reconnect;
*Getting started* card on the Overview tab: setup, first run and counts from
`admin/customers/{id}/progress`, with a playbook message to copy in the customer's words,
`docs/CUSTOMER_PLAYBOOK.md`; job seekers only: More → *Take down a public page*,
`admin/customers/{id}/pages/withdraw`); Users (disable/enable, sign out, delete, platform role);
Plans (default, edit, credit rate; superadmins only); Settings; Vendors & keys (any number of keys,
test, reveal, rollback, pause, cap, LLM settings and model charges, AI models, *Free services*
with their calls and errors); Lead directory (flags, history, entries, companies); Audit log + CSV;
Invitations. The invitation page (`/invite/…`) says "Your workspace is ready" to a job seeker whose
own new workspace it is.
web3 keeps the same eight pages under `/admin`, in the same visual system, with a distinct
header colour so staff always know they are in the console.
