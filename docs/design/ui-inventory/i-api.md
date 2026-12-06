# I. The API as a feature map

What the server can do, grouped by feature, and which screen of the web app (`web3/`) uses each route. Read this beside the six screen inventories (`a-shell` to `f-admin`): they say what a screen shows; this says what the product can do, and where it is missing from or repeated in the screens.

How this was built (2026-12-05, `main` at `bae2055b`):
- Routes come from every `@router.<method>` in `outbound/api/routers/*.py`, plus the routes `outbound/api/app.py::create_app` adds itself.
- Each route's permission is the `require(P.X)` or `require_platform(P.X)` in its decorator or its arguments.
- Callers come from every `client.GET/POST/PUT/PATCH/DELETE("<path>")` in `web3/src` and `web2/src`, plus plain `href`s.

**Counts**
- 242 routes: 234 under `/api`, 4 public page routes under `/p`, and the `/mcp` mount.
- web3 calls 232 of them.
- web2 calls 181 of them. Every one is also called by web3, so **no route is used by web2 alone**.

## 0. Reading the tables

**Permission column.**
- `public`: needs no sign-in.
- `signed in`: needs a session but no workspace.
- A permission name such as `LEADS_READ` is a workspace permission, checked against the workspace named in the `X-Workspace-Id` header.
- `ADMIN_*` permissions are for platform staff only (`require_platform`).
- A workspace whose access date has passed is read-only. Every non-read permission is then refused with `access_ended` (`outbound/api/deps.py::require`), and reads still work.

**Screens column.** Each screen is named as the person sees it, with seller (S) and job-seeker (JS) wording where they differ. The files behind each name:

| Screen name used below | File(s) in `web3/src` |
|---|---|
| Every page (session) | `app/session.ts` |
| Shell (sidebar badges, banners, user menu) | `app/Shell.tsx` |
| Bell | `app/Bell.tsx` |
| ⌘K palette | `app/Palette.tsx` |
| Campaign gate ("Create your campaign") | `app/CampaignGate.tsx` |
| Public pages (sign-in, forgot/reset, invitation, workspace picker, no-workspace, `/connect` consent, remove-my-data, mailbox OAuth return) | `app/Public.tsx` |
| Today (S) | `pages/Today.tsx` |
| Today (JS) | `pages/SeekerToday.tsx`. It reuses Today (S)'s cards (`NeedsYou`, `PlansDue`, `BehindTheScenes`, `ActiveCampaign`, `Sources`, `Activity`, `HotLeads`), so most routes listed for Today (S) are also read here |
| JS guide rows | `pages/SeekerGuides.tsx` |
| Emails ready (S) / Notes ready (JS) | `pages/Review.tsx` |
| LinkedIn ready | `pages/LinkedIn.tsx`, `components/LinkedInDraft.tsx` |
| Hot leads: what to do (S) / Best matches: what to do (JS) | `pages/Triage.tsx` |
| Failed leads (S) / Failed companies (JS) | `pages/Attention.tsx` |
| Leads (S) / Companies (JS) list | `pages/Leads.tsx` |
| Lead page | `pages/LeadDetail.tsx`, plus `components/{LeadPlan,LeadOutcome,OpenRoles,PolicySkip,SkipCheck,DirectoryCard,LinkedInDraft,ProofPage,ProofEditor}.tsx` and `ui/FindPeople.tsx` |
| Journey tab | `pages/LeadJourney.tsx` |
| Jobs (JS only) | `pages/Jobs.tsx` |
| Add leads (S) / Add companies (JS) | `pages/Targets.tsx` |
| Discovery runs | `pages/Runs.tsx`, `ui/compat.tsx` (run button) |
| Run detail | `pages/RunDetail.tsx` |
| Campaigns (S) / Job search (JS) | `pages/Campaigns.tsx`, `pages/SeekerJobSearch.tsx` |
| Reports | `pages/Reports.tsx` |
| Policies & privacy | `pages/Compliance.tsx` |
| Settings → Setup | `lib/setup.tsx` (setup checklist, also read by the Shell, both Todays, Review, the Lead page and Onboarding) |
| Settings → Profile | `pages/Settings.tsx`, `pages/SenderProfileParts.tsx` |
| Settings → Mailboxes | `pages/Mailboxes.tsx` |
| Settings → Limits | `pages/Settings.tsx::Limits` |
| Settings → Plan | `pages/SettingsPlan.tsx`, `lib/usage.ts` |
| Settings → Team | `pages/SettingsTeam.tsx::Team` |
| Settings → Account | `pages/SettingsTeam.tsx::Account` |
| Settings → Integrations | `pages/SettingsIntegrations.tsx`, `ui/ChatAppsNudge.tsx` |
| Onboarding (S) | `pages/Onboarding.tsx`, `pages/onboarding/{Company,Sender,Audience,FirstLeads}.tsx` |
| Onboarding (JS) | `pages/onboarding/seeker/*.tsx` |
| Engine notice | `ui/EngineNotice.tsx` (used on both Todays and Discovery runs) |
| Tour | `tour/Tour.tsx` |
| Admin console | `admin/*.tsx` |

**Chat app.** This is the MCP server at `/mcp` (`outbound/api/mcp/`).
- Its read tools call the same route functions as the web app.
- Its seven write tools call the same services.
- It is for **workspace admins only** (`outbound/api/mcp/access.py::Access.call`). A member, a superadmin viewing a workspace, or platform staff without membership gets no workspace.

**CLI.** The command line is `outbound …` (`outbound/cli/`).

---

## 1. Signing in and your account

| Method | Path | Permission | What it does | Screens |
|---|---|---|---|---|
| POST | `/api/auth/login` | public | Sign in with email and password; starts a session | Public pages (sign-in) |
| POST | `/api/auth/logout` | public | Sign out this session | Shell (user menu), Public pages, Admin console |
| POST | `/api/auth/logout-others` | signed in | Sign out every other session | Shell (user menu) **and** Settings → Account (same action, two places) |
| GET | `/api/auth/me` | signed in | Who I am, my workspaces with my role in each, and my platform role | Every page (session) |
| POST | `/api/auth/password/forgot` | public | Email a reset link | Public pages (forgot) |
| POST | `/api/auth/password/reset` | public | Set a new password from the link | Public pages (reset) |
| POST | `/api/auth/password/change` | signed in | Change password | Settings → Account |
| POST | `/api/auth/account/delete` | signed in | Delete my own account | Settings → Account |
| GET | `/api/auth/invitations/{token}` | public | Read an invitation (workspace, role) | Public pages (invitation) |
| POST | `/api/auth/invitations/{token}/accept` | public | Accept it: create the account or join | Public pages (invitation) |
| POST | `/api/auth/remove-my-data` | public | Anyone asks for their address to be removed from the lead directory; a confirmation link is emailed, and the reply never says whether the address was held | Public pages (remove-my-data) |
| POST | `/api/auth/remove-my-data/confirm` | public | Confirm the removal from the link | Public pages (remove-my-data) |

- **CLI only:** `outbound users create` makes an account without an invitation, for the first admin or for staff.
- **Script:** `scripts/delete_user.py` deletes a user.

## 2. Workspaces, joining, and notifications (`/api/me`)

| Method | Path | Permission | What it does | Screens |
|---|---|---|---|---|
| POST | `/api/me/workspaces` | signed in | Make a workspace; the caller becomes its admin | Public pages (workspace picker / no-workspace) |
| GET | `/api/me/workspace-request` | signed in | My open request to staff for a new workspace (after one was deleted) | Public pages |
| POST | `/api/me/workspace-request` | signed in | Ask staff for a new workspace | Public pages |
| GET | `/api/me/join-requests` | signed in | My requests to join workspaces | Public pages |
| POST | `/api/me/join-requests` | signed in | Ask to join a workspace with its join code; its admins decide | Public pages |
| GET | `/api/me/notifications` | signed in | The bell: notices and activity reports | Bell, **and** Today (S) (Activity card) |
| POST | `/api/me/notifications/read` | signed in | Mark notices read | Bell |

The chat app has `outbound_list_notifications`.

There is no route to leave a workspace yourself. A member is removed by an admin, or by staff.

## 3. Team (workspace members)

| Method | Path | Permission | What it does | Screens |
|---|---|---|---|---|
| GET | `/api/team` | TEAM_READ | Members, open invitations, join code, join requests | Settings → Team |
| POST | `/api/team/invitations` | TEAM_MANAGE | Invite someone as admin or member | Settings → Team |
| POST | `/api/team/invitations/{invitation_id}/resend` | TEAM_MANAGE | Resend an invitation | Settings → Team |
| DELETE | `/api/team/invitations/{invitation_id}` | TEAM_MANAGE | Revoke an invitation | Settings → Team |
| PATCH | `/api/team/members/{user_id}` | TEAM_MANAGE | Change a member's role | Settings → Team |
| DELETE | `/api/team/members/{user_id}` | TEAM_MANAGE | Remove a member | Settings → Team |
| POST | `/api/team/join-requests/{request_id}/approve` | TEAM_MANAGE | Let someone in who asked with the code | Settings → Team |
| POST | `/api/team/join-requests/{request_id}/reject` | TEAM_MANAGE | Refuse a join request | Settings → Team |
| POST | `/api/team/join-code` | TEAM_MANAGE | New join code; the old one stops at once | Settings → Team |

- **Duplicate surface:** staff change a member's role or remove a member from Admin → Customer, using `PATCH`/`DELETE /api/admin/customers/{id}/members/{user_id}`.
- The chat app has `outbound_get_team`, which only reads.

## 4. Chat apps, tokens, and the intake webhook

| Method | Path | Permission | What it does | Screens |
|---|---|---|---|---|
| GET | `/api/integrations/mcp` | INTEGRATIONS_MANAGE | The MCP address, my personal tokens, and connected apps | Settings → Integrations, **and** the "connect a chat app" nudge on Today (`ui/ChatAppsNudge.tsx`) |
| POST | `/api/integrations/mcp/tokens` | INTEGRATIONS_MANAGE | New personal token, shown once (may be read-only) | Settings → Integrations |
| DELETE | `/api/integrations/mcp/tokens/{token_id}` | INTEGRATIONS_MANAGE | Revoke a token | Settings → Integrations |
| DELETE | `/api/integrations/mcp/apps/{client_id}` | INTEGRATIONS_MANAGE | Sign a connected chat app out | Settings → Integrations |
| GET | `/api/oauth/sign-ins/{request_id}` | signed in | The consent page: which app asks, where it returns, which workspaces it reaches | Public pages (`/connect`) |
| POST | `/api/oauth/sign-ins/{request_id}` | signed in | Approve (read and act, or read only) or refuse | Public pages (`/connect`) |
| GET | `/api/integrations/webhook` | INTEGRATIONS_MANAGE | The workspace's intake webhook URL and whether it has a secret | Settings → Integrations |
| POST | `/api/integrations/webhook/rotate` | INTEGRATIONS_MANAGE | New webhook secret, shown once | Settings → Integrations |
| POST | `/api/intake/webhook/{workspace_id}` | public (signed by the secret) | Another system adds targets | **NOT CALLED BY THE WEB APP**; for outside systems |
| (mount) | `/mcp`, `/register`, `/authorize`, `/token`, `/revoke`, OAuth metadata | bearer token / OAuth | The chat-app server and its OAuth 2.1 endpoints (`outbound/api/mcp/server.py`, `oauth.py`) | Chat apps only |

**Gaps.**
- Nothing in the web app shows what arrived through the webhook: no log, last call or failure count. Those targets only appear among the leads.
- Every route here is admin-only, so members do not see Integrations at all. Settings → Integrations checks `workspace.role === "admin"`.

## 5. Setup and onboarding

| Method | Path | Permission | What it does | Screens |
|---|---|---|---|---|
| GET | `/api/setup` | SETTINGS_READ | The setup checklist: what is done and what is next | Settings → Setup (through `lib/setup.tsx`); the same hook feeds the Shell, both Todays, Review, the Lead page, Onboarding and the JS gates |
| POST | `/api/setup/profile-draft` | PROFILE_WRITE | S: read the company website and suggest profile fields. JS: read the person's sources. Saves nothing | Onboarding (S) Company step, Onboarding (JS) Profile |
| GET | `/api/setup/profile-draft` | PROFILE_WRITE | JS: the newest drafted profile (kept 24 h) so a reload does not lose it | Onboarding (JS) Profile |
| GET | `/api/setup/suggestions` | PROFILE_WRITE | JS: every onboarding field with a suggestion, its quote or reason, or "missing" | Onboarding (JS) Suggest |
| GET | `/api/setup/regions-for` | PROFILE_WRITE | JS: places to look that suit where the person lives | Onboarding (JS) Suggest |
| GET | `/api/setup/findings` | PROFILE_WRITE | JS: what each source says, fact by fact, with its source | **NOT CALLED BY THE WEB APP** (left over; Suggest replaced it) |
| POST | `/api/setup/findings/fill` | PROFILE_WRITE | JS: profile form values from picked findings | **NOT CALLED BY THE WEB APP** |
| POST | `/api/setup/campaign-draft` | CAMPAIGNS_WRITE | Suggest job titles, an ideal customer and questions from the profile | Campaign gate, Campaigns |
| GET | `/api/candidate/sources` | SETTINGS_READ | JS: the sources given (résumé, LinkedIn, GitHub, websites, documents) | Onboarding (JS) Sources |
| PUT | `/api/candidate/sources/{kind}` | PROFILE_WRITE | JS: add a website or GitHub account (read now), or set the LinkedIn address | Onboarding (JS) Sources |
| POST | `/api/candidate/sources/{kind}/upload` | PROFILE_WRITE | JS: upload a résumé, LinkedIn PDF or other document | Onboarding (JS) Sources |
| DELETE | `/api/candidate/sources/id/{source_id}` | PROFILE_WRITE | JS: remove one source | Onboarding (JS) Sources |
| DELETE | `/api/candidate/sources/{kind}` | PROFILE_WRITE | Remove every source of a kind | **NOT CALLED BY THE WEB APP** (replaced by delete by id) |

**Where a job seeker manages sources later.** The sources screen appears only inside job-seeker onboarding (`pages/onboarding/seeker/Sources.tsx`). It is reached again through `SeekerSettings.tsx`, but no Settings tab is named for it. Check `e-onboarding.md` to see how a person gets back there.

## 6. Sender profile and workspace settings

| Method | Path | Permission | What it does | Screens |
|---|---|---|---|---|
| GET | `/api/settings/sender-profile` | SETTINGS_READ | The sender profile (S: company and offer; JS: the person) | Shell, Settings → Profile, Onboarding (JS) Profile and Job search |
| GET | `/api/settings/sender-profile/template` | SETTINGS_READ | Download the profile as a JSON file to edit offline | Settings → Profile |
| PUT | `/api/settings/sender-profile` | PROFILE_WRITE | Save (and confirm) the profile, from the form or an uploaded file | Settings → Profile, Onboarding (S) Sender/Company, Onboarding (JS) Profile |
| PATCH | `/api/settings/seeker-preferences` | PROFILE_WRITE | JS: save search wishes without confirming the profile | Onboarding (JS) Job search |
| GET | `/api/settings/workspace` | SETTINGS_READ | Workspace settings: limits, auto-approve cold, country-rule state, kind | Read by 9 files: Shell, setup, Policies & privacy, Reports, Review, Discovery runs, Today (JS), Settings, Onboarding (JS) |
| PUT | `/api/settings/workspace` | SETTINGS_WRITE | Change limits and switches | Settings → Limits, **and** Policies & privacy (the country-rules switch) |

- The chat app can read the profile and the workspace settings. It can edit the profile (`outbound_update_sender_profile`).
- The CLI has `outbound sender-profile show` and `outbound sender-profile review` (confirm every statement).

## 7. Campaigns and the ideal-customer brief

| Method | Path | Permission | What it does | Screens |
|---|---|---|---|---|
| GET | `/api/settings/campaigns` | SETTINGS_READ | Every campaign, with brief and status | Read by 8 files: Campaign gate, Campaigns, Lead page, Discovery runs, Add leads, Today (S), Onboarding (S) Audience, Onboarding (JS) Job search |
| POST | `/api/settings/campaigns` | CAMPAIGNS_WRITE | Create a campaign | Campaign gate, Campaigns, Onboarding (JS) Job search |
| PATCH | `/api/settings/campaigns/{campaign_id}` | CAMPAIGNS_WRITE | Edit a campaign or its brief | Campaign gate, Campaigns, Job search (JS), Onboarding (JS) Job search |
| POST | `/api/settings/campaigns/{campaign_id}/activate` | CAMPAIGNS_WRITE | Make it the one active campaign; the old one pauses | Campaigns |
| POST | `/api/settings/campaigns/{campaign_id}/pause` | CAMPAIGNS_WRITE | Pause it; its leads stop being due | Campaigns |
| POST | `/api/settings/campaigns/{campaign_id}/brief/regenerate` | CAMPAIGNS_WRITE | Redraft the brief with a model | Campaigns, Job search (JS), Onboarding (S) Audience, Onboarding (JS) Job search |

- **Four places create or edit a campaign:** the Campaign gate, Campaigns, Job search, and Onboarding. The chat app is a fifth (`outbound_create_campaign`, `outbound_update_campaign`, with a `check_only` preview of the changes that the web app lacks).
- **Role mismatch.** Members hold `CAMPAIGNS_WRITE`, but the Campaign gate tells a member "An admin has to set this up" (`app/CampaignGate.tsx`, `useIsAdmin`). The server would accept a member's campaign.

## 8. Adding leads

| Method | Path | Permission | What it does | Screens |
|---|---|---|---|---|
| POST | `/api/targets` | LEADS_WRITE | Add one company by name or website | Add leads, Onboarding (JS) Own company |
| POST | `/api/targets/upload` | LEADS_WRITE | Upload a CSV or XLSX; `preview` checks it and saves nothing | Add leads |
| GET | `/api/targets/waiting` | LEADS_READ | Rows waiting: which website is meant, or waiting for credits | Shell (badge), Failed leads, Add leads, Today (S) |
| POST | `/api/targets/{row_id}/confirm` | LEADS_WRITE | Say which website a waiting row means | Failed leads and Add leads ("Websites to confirm" tab): the same `ConfirmRow` component from `pages/Attention.tsx` is used in both, so the same rows show on two screens |
| POST | `/api/targets/resume` | LEADS_WRITE | Let manual rows that waited for credits continue | Add leads |
| POST | `/api/candidates/{candidate_id}/promote` | LEADS_WRITE | Make a lead of a company a discovery run screened out | Run detail |
| POST | `/api/intake/webhook/{workspace_id}` | signed | Other systems add targets | (see §4) |

- The chat app has `outbound_add_targets`.
- The CLI has `outbound targets import|add|pending|confirm` and `outbound import-legacy-xlsx`.

## 9. Discovery runs and the engine

| Method | Path | Permission | What it does | Screens |
|---|---|---|---|---|
| POST | `/api/runs` | RUNS_WRITE | Queue a run (discovery, or work on due leads); the worker picks it up | **5 places:** Discovery runs, the run button in `ui/compat.tsx`, Emails ready, Onboarding (S) First leads, Onboarding (JS) Own company |
| GET | `/api/runs` | RUNS_READ | Recent runs (no paging or filter) | **8 places:** Shell, Onboarding, Emails ready, Discovery runs, JS guide rows, Onboarding (S) First leads, Onboarding (JS) Own company, compat run button |
| GET | `/api/runs/{run_id}` | RUNS_READ | One run's summary | Run detail |
| POST | `/api/runs/{run_id}/cancel` | RUNS_WRITE | Stop a queued or running run | Discovery runs |
| GET | `/api/runs/{run_id}/leads` | RUNS_READ | Every lead the run moved, held, failed or deferred, with its steps | Run detail |
| GET | `/api/runs/{run_id}/calls` | RUNS_READ | Vendor and model calls and their cost, costliest first | Run detail |
| GET | `/api/runs/{run_id}/searches` | RUNS_READ | The searches the run made and what each found | Run detail |
| GET | `/api/runs/{run_id}/candidates` | RUNS_READ | Every company found, ranked, with its verdict and where it stands now | Run detail, Onboarding (S) First leads |
| GET | `/api/runs/{run_id}/screening` | RUNS_READ | JS: how many were screened and why they did not become leads (409 for a seller) | Onboarding (JS) First companies only. **Not on Run detail**, so a job seeker sees this explanation once and never again |
| GET | `/api/runs/plan` | RUNS_READ | Which sources the next run would ask, and why others are skipped (for chosen `places`) | Discovery runs (start drawer) |
| GET | `/api/runs/auto-discovery` | RUNS_READ | Whether and when the worker will discover by itself, or why not | Onboarding, Discovery runs, Today (S), Today (JS), Onboarding (S) First leads |
| GET | `/api/engine` | RUNS_READ | Whether the engine works by itself, or who stopped it (workspace or platform) | Engine notice (Today S and JS, Discovery runs), polled every 30 s |
| POST | `/api/engine/stop` | SETTINGS_WRITE | Stop automatic work; runs started by hand still run, and mailbox upkeep goes on | Discovery runs (`EngineSwitch`, admins) |
| POST | `/api/engine/start` | SETTINGS_WRITE | Start it again; refused while staff hold it stopped | Discovery runs |

- **Duplicate control.** Staff stop and start a customer's engine from Admin → Customer (`POST /api/admin/customers/{id}/engine`). A stop made there can only be lifted there, so the customer's Start button is refused.
- The chat app has `outbound_list_runs`, `outbound_get_run`, `outbound_list_run_leads`, `outbound_list_run_calls` and `outbound_list_run_candidates`, and reads the plan through `outbound_get_report` (`discovery_plan`). Starting a run or the engine gets `web_app_only`.
- The CLI has `outbound run`, `tick`, `retry`, `status` and `worker`.

## 10. Leads: reading

| Method | Path | Permission | What it does | Screens |
|---|---|---|---|---|
| GET | `/api/companies` | LEADS_READ | The lead list. Filters: `status`, `hold_reason`, `campaign_id`, `q`, `waiting_for_credits`, `min_fit`, `hot`, `source`, `country`, `bucket`, `plan`, `plan_due`, `matching_roles`, `outcome`; plus `sort`, `direction`, `include`, `limit`, `offset` | Leads list, Failed leads, Today (S), ⌘K palette, Tour, Onboarding (JS) Own company |
| GET | `/api/status` | LEADS_READ | Counts: where every lead is, what is held and why, what failed | Shell (badges), Policies & privacy, Leads list, Emails ready |
| GET | `/api/companies/{company_id}` | LEADS_READ | One lead with research, fit, people, emails and holds | Lead page, Journey, LinkedIn ready |
| GET | `/api/companies/{company_id}/timeline` | LEADS_READ | Activity: every event | Lead page (Activity) |
| GET | `/api/companies/{company_id}/journey` | LEADS_READ | Stage-by-stage journey | Journey tab |
| GET | `/api/companies/{company_id}/waterfall` | LEADS_READ | Each email-finder and verifier step and its answer | Lead page |
| GET | `/api/triage/hot-leads` | LEADS_READ | Every hot lead with one next action, why, who to contact and what is ready. Built by `outbound/api/triage.py::hot_lead_triage` from the lead list, the review queue and LinkedIn messages | Hot leads: what to do |
| GET | `/api/roles` | LEADS_READ | JS: open roles across every company, closest first (filters `closeness`, `q`) | Jobs |

**Triage wording.** The action words on Hot leads come from the server, in `outbound/api/mcp/present.py::ACTION_KINDS`/`PLAN_LABELS`, and are shared with the chat app: "Approve the email", "Fix the flagged email, then approve", "Send the LinkedIn message", "Add a person", "Retry", "Wait", "Skip (your plan)", "Done". `triage_row` receives the workspace kind, so a job seeker may get other words. A screen change to these labels is a server change.

The chat app has `outbound_search_leads` (every filter of the list), `outbound_get_lead` (also by company name or website), `outbound_get_lead_activity`, `outbound_triage_hot_leads` and `outbound_get_briefing` ("what needs me?" in one answer).

## 11. Leads: acting on one lead or many

| Method | Path | Permission | What it does | Screens |
|---|---|---|---|---|
| PATCH | `/api/companies/{company_id}` | LEADS_WRITE | Edit the lead (website, name, country, notes); the edited fields are kept as the operator's | Lead page (Edit), Failed leads (fix website) |
| POST | `/api/companies/{company_id}/retry` | LEADS_WRITE | Retry at the stage that failed | Lead page, Failed leads |
| POST | `/api/companies/retry` | LEADS_WRITE | Retry many failed leads in one run | Failed leads (bulk) |
| POST | `/api/companies/{company_id}/release-hold` | LEADS_WRITE | Release a hold | Lead page, Failed leads |
| POST | `/api/companies/release-holds` | LEADS_WRITE | Release many leads held only by your choice (messaged on LinkedIn) | Failed leads (bulk) |
| POST | `/api/companies/find-email-again` | LEADS_WRITE | Look again for the email of leads held on a catch-all address | Failed leads (bulk "Find email again") |
| POST | `/api/companies/{company_id}/research-again` | LEADS_WRITE | Research the company from the start | Lead page |
| POST | `/api/companies/{company_id}/requalify` | LEADS_WRITE | Score fit again against the brief | Lead page |
| POST | `/api/companies/{company_id}/change-recipient` | LEADS_WRITE | Write to another person at the company | Lead page |
| POST | `/api/companies/{company_id}/resume` | LEADS_WRITE | Let one lead waiting for credits continue | Failed leads |
| POST | `/api/companies/resume` | LEADS_WRITE | Let every waiting lead and row continue, as far as credits go | Failed leads |
| PUT | `/api/companies/{company_id}/plan` | LEADS_WRITE | My own next step for this lead, with a note and date (the engine never reads it) | Lead page (Your plan bar) |
| PUT | `/api/companies/{company_id}/outcome` | LEADS_WRITE | JS: what came of it (replied, interview, no…) | Lead page |
| POST | `/api/companies/{company_id}/open-roles` | LEADS_WRITE | JS: read the company's job board again now | Lead page, Emails ready, Leads list, Jobs (`OpenRoles` component) |

**At least 12 routes "try again" in some sense.** They are: retry, bulk retry, release-hold, bulk release, find-email-again, research-again, requalify, change-recipient, resume, bulk resume, contact retry-email (§12) and review rewrite (§14). Each stops at a different stage and costs a different amount, but the screen labels do not say how they differ. `c-leads.md` counts about 12 retry-like actions on the Lead page alone.

- The chat app has `outbound_retry_lead` and `outbound_set_lead_plan`. Everything else gets `web_app_only`.

## 12. People and email addresses at a lead

| Method | Path | Permission | What it does | Screens |
|---|---|---|---|---|
| POST | `/api/companies/{company_id}/people` | LEADS_WRITE | Add a person by hand | Lead page |
| PATCH | `/api/contacts/{contact_id}` | LEADS_WRITE | Edit a person | Lead page |
| DELETE | `/api/contacts/{contact_id}` | LEADS_WRITE | Remove a person | Lead page |
| POST | `/api/contacts/{contact_id}/confirm` | LEADS_WRITE | Confirm a person found by the engine | Lead page |
| POST | `/api/contacts/{contact_id}/consents` | LEADS_WRITE | Record consent (for country rules) | Lead page |
| POST | `/api/contacts/{contact_id}/not-here` | LEADS_WRITE | This person does not work here: kept, greyed out, never written to | Lead page |
| POST | `/api/companies/{company_id}/check-people` | LEADS_WRITE | Look again at who works here and set aside people who have left | Lead page |
| POST | `/api/companies/{company_id}/find-people` | LEADS_WRITE | Search again for people (decision makers, or chosen roles), then optionally find emails | Lead page (`ui/FindPeople.tsx`) |
| POST | `/api/companies/find-people` | LEADS_WRITE | The same for up to 20 leads; costs AI credits per lead | Leads list (`ui/FindPeople.tsx`) |
| POST | `/api/contacts/{contact_id}/find-linkedin` | LEADS_WRITE | One search for the person's LinkedIn profile | Lead page |
| POST | `/api/contacts/{contact_id}/retry-email` | LEADS_WRITE | Find this person's email again with fresh vendor answers | Lead page |
| POST | `/api/contact-emails/{email_id}/skip-verification` | LEADS_WRITE | Use an address without verifying it | Lead page, Journey (`SkipCheck`) |
| DELETE | `/api/contact-emails/{email_id}/skip-verification` | LEADS_WRITE | Undo that | Lead page, Journey |

The chat app has none of these. They get `web_app_only` ("find_more_people", "find_email_again").

## 13. The shared lead directory, from a lead

| Method | Path | Permission | What it does | Screens |
|---|---|---|---|---|
| GET | `/api/companies/{company_id}/directory` | LEADS_READ | Whether the address came from the shared directory | Lead page (`DirectoryCard`) |
| POST | `/api/companies/{company_id}/directory/report` | DIRECTORY_REPORT | Report a wrong directory address | Lead page |
| PUT | `/api/companies/{company_id}/directory/skip` | DIRECTORY_SKIP | Do not use the directory for this lead | Lead page |

Staff review reports in Admin → Directory (§21).

## 14. Review: emails ready (S) / notes ready (JS)

| Method | Path | Permission | What it does | Screens |
|---|---|---|---|---|
| GET | `/api/review` | REVIEW_READ | The drafts waiting. Options: `best` (best fit first), `limit`, `slim`. **No search or filter on the server** | Emails ready, Today (S) (ten best), Today (JS) |
| GET | `/api/review/{message_id}` | REVIEW_READ | One draft beside the lead's research | Emails ready |
| POST | `/api/review/{message_id}/approve` | REVIEW_WRITE | Approve, optionally with edited text; the draft goes to the mailbox | Emails ready, **and** Today (S) (approve from the preview) |
| POST | `/api/review/{message_id}/revise` | REVIEW_WRITE | Ask the model to rewrite as instructed; nothing is saved until approved | Emails ready |
| POST | `/api/review/{message_id}/rewrite` | REVIEW_WRITE | Throw the draft away; the next run writes a new one | Emails ready |
| POST | `/api/review/{message_id}/reject` | REVIEW_WRITE | Reject; work on the lead ends | Emails ready |
| PUT | `/api/review/{message_id}/page` | REVIEW_WRITE | JS: edit the proof page beside a waiting note | **NOT CALLED BY THE WEB APP.** Emails ready edits the page through `PUT /api/companies/{id}/proof-page` (§16) instead |

- **Read-only viewers.** A superadmin viewing a workspace gets 403 "A superadmin view is read-only." on Approve, Revise, Rewrite and Reject, because `require` grants a superadmin view `READ` only (`outbound/api/deps.py::require`, `outbound/domain/permissions.py::Principal.permissions`). The services are also built `read_only` (`deps.py::services`). The server is safe, but the buttons stay on screen and fail when pressed.
- The chat app reads with `outbound_list_review_queue` and `outbound_get_draft`. Approving, editing and rejecting stay in the web app by design (`web_app_only`: "A person approves every email in Review").
- The CLI has `outbound review list|show|approve|reject`.

## 15. LinkedIn messages

| Method | Path | Permission | What it does | Screens |
|---|---|---|---|---|
| GET | `/api/linkedin` | LEADS_READ | Messages in one state (`state`, `hot`, `q`, `min_fit`, `no_email`, `country`, sort, paging) | **5 places:** Shell (badge), LinkedIn ready, JS guide rows, Today (JS), Today (S) (Hot leads card) |
| GET | `/api/companies/{company_id}/linkedin` | LEADS_READ | One lead's messages | Lead page, JS guide rows |
| POST | `/api/contacts/{contact_id}/linkedin` | LEADS_WRITE | Write or rewrite the connection note and message for one person | Lead page, LinkedIn draft card |
| PATCH | `/api/linkedin/{linkedin_id}` | LEADS_WRITE | Edit a message | LinkedIn draft card (LinkedIn ready, Lead page, Today S) |
| POST | `/api/linkedin/{linkedin_id}/sent` | LEADS_WRITE | Say you sent it; the lead's email then waits until released | LinkedIn draft card |
| POST | `/api/linkedin/{linkedin_id}/skip` | LEADS_WRITE | Skip it | LinkedIn draft card |
| POST | `/api/linkedin/{linkedin_id}/restore` | LEADS_WRITE | Bring a skipped one back | LinkedIn draft card |

- One component (`components/LinkedInDraft.tsx`) carries every action. It appears on three screens: LinkedIn ready, the Lead page and Today (S).
- The chat app has `outbound_list_linkedin_messages` and `outbound_mark_linkedin_sent`. Editing and skipping stay in the web app.

## 16. Proof-of-work pages (job seekers)

| Method | Path | Permission | What it does | Screens |
|---|---|---|---|---|
| GET | `/api/companies/{company_id}/proof-page` | REVIEW_READ | The page for this company and its state | Lead page and Emails ready (`ProofPage`, `ProofEditor`) |
| PUT | `/api/companies/{company_id}/proof-page` | REVIEW_WRITE | Edit the page in any state; a published page changes at once | `ProofEditor` (from Lead page and Emails ready) |
| GET | `/api/companies/{company_id}/proof-page/choices` | REVIEW_READ | Confirmed achievements the person may add, with limits | `ProofEditor` |
| POST | `/api/companies/{company_id}/proof-page/withdraw` | REVIEW_WRITE (even when access ended) | Take the page down for good | `ProofPage` |
| GET/HEAD | `/p/{workspace_slug}/{token}` | public | The public page itself, server-rendered HTML (`outbound/api/proof_html.py`) | Not a web3 screen; opened from the "View" link |
| GET | `/p`, `/p/{anything}` | public | The same "not found" page for anything else under `/p/` | — |
| GET | (font path) | public | The page's font file | — |

- The page is **published by approving the note** in Emails ready. No separate Publish route exists.
- The privacy text for these pages is on Policies & privacy (`ProofPrivacy`).
- Staff take a page down from Admin → Customer (`POST /api/admin/customers/{id}/pages/withdraw`).

## 17. Reports

| Method | Path | Permission | What it does | Screens |
|---|---|---|---|---|
| GET | `/api/reports/quality` | REPORTS_READ | Share of first emails sent unedited, lint flags, holds | Reports, Today (S) |
| GET | `/api/reports/writing` | REPORTS_READ | Drafts right first time; drafts flagged (`days`) | Reports |
| GET | `/api/reports/sources` | REPORTS_READ | Where discovered companies came from and how many qualified | Reports, Today (S) ("Where good leads come from") |
| GET | `/api/reports/funnel` | REPORTS_READ | From found to draft: what became of each, which vendors fail (`days`) | Reports |
| GET | `/api/reports/cost` | REPORTS_READ | AI credits used per provider and per prospect (`days`) | Reports |
| GET | `/api/reports/daily` | REPORTS_READ | Per-day counts for sparklines, week-on-week and the review streak | Today (S), Today (JS), Emails ready. **Not on Reports** |
| GET | `/api/reports/fit` | REPORTS_READ | How the active campaign's companies spread over fit scores | Today (S), Failed leads. **Not on Reports** |

- The chat app has `outbound_get_report` (every report).
- The CLI has `outbound report quality|funnel|cost`.

## 18. Mailboxes

| Method | Path | Permission | What it does | Screens |
|---|---|---|---|---|
| GET | `/api/mailboxes` | SETTINGS_READ | The workspace's mailboxes, each with its owner | Settings → Mailboxes, JS guide rows |
| GET | `/api/mailboxes/options` | SETTINGS_READ | Which connection types are on (Microsoft, Google, IMAP) | Settings → Mailboxes |
| POST | `/api/mailboxes/oauth/start` | MAILBOXES_OWN | Start connecting Microsoft 365 or Google | Settings → Mailboxes |
| POST | `/api/mailboxes/oauth/finish` | signed in, then MAILBOXES_OWN checked in the body | Back from Microsoft or Google | Public pages (OAuth return) |
| POST | `/api/mailboxes/imap` | MAILBOXES_OWN | Connect any IMAP account with an app password | Settings → Mailboxes |
| POST | `/api/mailboxes/{mailbox_id}/test` | MAILBOXES_OWN | Test the connection | Settings → Mailboxes |
| POST | `/api/mailboxes/{mailbox_id}/pause` | MAILBOXES_OWN | Pause it | Settings → Mailboxes |
| POST | `/api/mailboxes/{mailbox_id}/resume` | MAILBOXES_OWN | Resume it | Settings → Mailboxes |
| PUT | `/api/mailboxes/{mailbox_id}/sender` | MAILBOXES_OWN | Sender name and signature | Settings → Mailboxes |
| DELETE | `/api/mailboxes/{mailbox_id}` | MAILBOXES_OWN | Disconnect | Settings → Mailboxes |
| POST | `/api/mailboxes/{mailbox_id}/default` | MAILBOXES_MANAGE | Make it the workspace default | Settings → Mailboxes (shown to admins only) |
| POST | `/api/settings/mailboxes/{mailbox_id}/dns-check` | MAILBOXES_OWN | Check SPF, DKIM and DMARC for its domain | Settings → Mailboxes |

- `MAILBOXES_OWN` lets a member act only on a mailbox they own. Admins hold `MAILBOXES_MANAGE` and can act on any (`permissions.py::can`). The page follows this rule (`Mailboxes.tsx::MailboxCard`, `may`).
- Staff can force a reconnect: `POST /api/admin/customers/{id}/mailboxes/{mailbox_id}/reconnect`.
- The chat app has `outbound_list_mailboxes`, which only reads.

## 19. Compliance and privacy

| Method | Path | Permission | What it does | Screens |
|---|---|---|---|---|
| GET | `/api/settings/policies` | SETTINGS_READ | Country rules (per country: allowed, needs consent, blocked…) | Policies & privacy, Settings → Profile (`SenderProfileParts`) |
| PUT | `/api/settings/policies/{country_code}` | COMPLIANCE_WRITE | Change a country's rule | Policies & privacy |
| DELETE | `/api/settings/policies/{country_code}` | COMPLIANCE_WRITE | Remove a country's rule | Policies & privacy |
| POST | `/api/companies/release-policy-holds` | COMPLIANCE_WRITE | Release leads held by a country rule | Policies & privacy |
| POST | `/api/companies/{company_id}/policy-skip` | COMPLIANCE_WRITE | Let this one lead past its country rule | Lead page, Journey (`PolicySkip`) |
| DELETE | `/api/companies/{company_id}/policy-skip` | COMPLIANCE_WRITE | Undo that | Lead page, Journey |
| GET | `/api/settings/suppressions` | SETTINGS_READ | Addresses and domains never to contact (no paging) | Policies & privacy |
| POST | `/api/settings/suppressions` | SUPPRESSIONS_WRITE | Add an address or a domain | Policies & privacy |
| POST | `/api/contacts/{contact_id}/suppress` | SUPPRESSIONS_WRITE | Never contact this person; unsent emails cancelled | Lead page |
| POST | `/api/companies/{company_id}/suppress` | SUPPRESSIONS_WRITE | Never contact anyone at this domain | Lead page |
| POST | `/api/companies/{company_id}/delete` | LEADS_DELETE | Delete a lead for good (type the domain to confirm; optionally suppress it too) | Lead page (Danger zone) |
| POST | `/api/privacy/forget` | PRIVACY_FORGET | Erase a person: suppress the address and remove what identifies them | Policies & privacy |

- **Three switches decide whether country rules apply.** The platform setting is in Admin → Settings, the per-customer switch in Admin → Customer, and the workspace's own policies here. Off by the platform, the policy table is unused, but the routes still answer.
- There is **no route to remove a suppression.** Once added from any of the three places, it stays.
- The chat app has `outbound_list_suppressions` and reads policies through `outbound_get_workspace_settings`.
- The CLI has `outbound forget`, `outbound delete-lead` and `outbound suppress`.

## 20. Plan, AI credits, and usage

| Method | Path | Permission | What it does | Screens |
|---|---|---|---|---|
| GET | `/api/usage` | LEADS_READ | Plan, AI credits left, renewal date, access state, waiting leads and rows | `lib/usage.ts`, used by Shell, Settings → Plan, Failed leads, Add leads, Discovery runs, Onboarding, Proof page and JS guide rows; also Today (S) directly |
| POST | `/api/usage/request-credits` | LEADS_READ | Ask staff for more credits (allowed even read-only, so a blocked workspace can ask) | Settings → Plan |
| POST | `/api/companies/resume`, `/api/companies/{id}/resume`, `/api/targets/resume` | LEADS_WRITE | Continue work that waited for credits | Failed leads, Add leads (§11, §8) |

- No customer route changes the plan or buys credits. Billing is not built (6e). Staff change plans and grant credits in Admin → Customer.
- The chat app has `outbound_get_usage`.

## 21. Admin console (platform staff)

Every route is `require_platform`. A workspace role never opens these.

### 21.1 Overview and new-workspace requests
| Method | Path | Permission | What it does | Screen |
|---|---|---|---|---|
| GET | `/api/admin/overview` | ADMIN_READ | Platform totals, worker status, alerts | Admin → Overview |
| GET | `/api/admin/workspace-requests` | ADMIN_READ | People asking for a new workspace | Admin → Overview |
| POST | `/api/admin/workspace-requests/{user_id}/approve` | ADMIN_WRITE | Give them a workspace | Admin → Overview |
| POST | `/api/admin/workspace-requests/{user_id}/dismiss` | ADMIN_WRITE | Dismiss | Admin → Overview |

### 21.2 Customers (workspaces)
| Method | Path | Permission | What it does | Screen |
|---|---|---|---|---|
| GET | `/api/admin/customers` | ADMIN_READ | List (filters `q`, `plan`, `access`, `kind`, `near_limit`, `waiting`, `mailbox_problem`) | Admin → Customers |
| POST | `/api/admin/customers` | ADMIN_WRITE | Create a workspace and invite its first admin | Admin → Customers |
| GET | `/api/admin/customers/{workspace_id}` | ADMIN_READ | One customer: plan, usage, members, mailboxes, notices | Admin → Customer |
| GET | `/api/admin/customers/{workspace_id}/progress` | ADMIN_READ | Getting-started progress | Admin → Customer |
| PATCH | `/api/admin/customers/{workspace_id}/plan` | ADMIN_WRITE | Change plan | Admin → Customer |
| POST | `/api/admin/customers/{workspace_id}/access` | ADMIN_WRITE | Extend the access date | Admin → Customer |
| PATCH | `/api/admin/customers/{workspace_id}/status` | ADMIN_WRITE | Suspend or reopen | Admin → Customer |
| POST | `/api/admin/customers/{workspace_id}/engine` | ADMIN_WRITE | Stop or start their engine (only staff can lift a staff stop) | Admin → Customer |
| PUT | `/api/admin/customers/{workspace_id}/review-limit` | ADMIN_WRITE | How many drafts may wait before discovery pauses | Admin → Customer |
| PUT | `/api/admin/customers/{workspace_id}/country-rules` | ADMIN_WRITE | Country rules on, off, or follow the platform | Admin → Customer |
| POST | `/api/admin/customers/{workspace_id}/pages/withdraw` | ADMIN_WRITE | Take a job seeker's public page down (paste its link) | Admin → Customer |
| PUT | `/api/admin/customers/{workspace_id}/overrides` | ADMIN_WRITE | Set a limit override | Admin → Customer |
| DELETE | `/api/admin/customers/{workspace_id}/overrides/{override_id}` | ADMIN_WRITE | Revoke it | Admin → Customer |
| POST | `/api/admin/customers/{workspace_id}/grants` | ADMIN_WRITE | Grant AI credits | Admin → Customer |
| DELETE | `/api/admin/customers/{workspace_id}/grants/{grant_id}` | ADMIN_WRITE | Revoke a grant | Admin → Customer |
| POST | `/api/admin/customers/{workspace_id}/resume` | ADMIN_WRITE | Let waiting leads continue | Admin → Customer |
| POST | `/api/admin/customers/{workspace_id}/dismiss-request` | ADMIN_WRITE | Dismiss their credit request | Admin → Customer |
| PATCH | `/api/admin/customers/{workspace_id}/members/{user_id}` | ADMIN_WRITE | Change a member's role | Admin → Customer |
| DELETE | `/api/admin/customers/{workspace_id}/members/{user_id}` | ADMIN_WRITE | Remove a member | Admin → Customer |
| POST | `/api/admin/customers/{workspace_id}/mailboxes/{mailbox_id}/reconnect` | ADMIN_WRITE | Force a mailbox to reconnect | Admin → Customer |
| POST | `/api/admin/customers/{workspace_id}/delete` | ADMIN_WRITE | Close and delete after the grace period, or now | Admin → Customer |
| POST | `/api/admin/customers/{workspace_id}/restore` | ADMIN_WRITE | Undo a deletion not yet due | Admin → Customer |

### 21.3 People and staff
| Method | Path | Permission | What it does | Screen |
|---|---|---|---|---|
| GET | `/api/admin/users` | ADMIN_READ | Every account (`q`) | Admin → Users |
| POST | `/api/admin/users/{user_id}/disable` / `enable` | ADMIN_WRITE | Disable or enable an account | Admin → Users |
| POST | `/api/admin/users/{user_id}/sign-out` | ADMIN_WRITE | End all their sessions | Admin → Users |
| DELETE | `/api/admin/users/{user_id}` | ADMIN_WRITE + superadmin checked in the body | Delete an account | Admin → Users |
| PUT | `/api/admin/users/{user_id}/platform-role` | ADMIN_WRITE + superadmin checked in the body | Make or unmake staff | Admin → Users |
| GET/POST | `/api/admin/invitations` | ADMIN_READ / ADMIN_WRITE | Platform invitations (no workspace) | Admin → Users |
| DELETE | `/api/admin/invitations/{invitation_id}` | ADMIN_WRITE | Revoke | Admin → Users |

### 21.4 Plans and credits
| Method | Path | Permission | What it does | Screen |
|---|---|---|---|---|
| GET | `/api/admin/plans` | ADMIN_READ | Plans and the credit value | Admin → Plans, Customers, Customer |
| PUT | `/api/admin/plans/{code}` | ADMIN_PLANS | Edit a plan | Admin → Plans |
| PUT | `/api/admin/plans/default` | ADMIN_PLANS | Default plan for new workspaces | Admin → Plans |
| PUT | `/api/admin/plans/credit-value` | ADMIN_PLANS | What one AI credit stands for | Admin → Plans |

### 21.5 Vendors and AI models
| Method | Path | Permission | What it does | Screen |
|---|---|---|---|---|
| GET | `/api/admin/vendors` | ADMIN_READ | Vendors, key slots, caps, paused state, model settings | Admin → Vendors (also used by Admin → Models) |
| PUT | `/api/admin/vendors/{vendor}/key` | ADMIN_KEYS | Replace a key | Admin → Vendors |
| POST | `/api/admin/vendors/{vendor}/keys` | ADMIN_KEYS | Add keys in new slots | Admin → Vendors |
| DELETE | `/api/admin/vendors/{vendor}/key` | ADMIN_KEYS | Remove a key | Admin → Vendors |
| POST | `/api/admin/vendors/{vendor}/rollback` | ADMIN_KEYS | Go back to the previous key | Admin → Vendors |
| POST | `/api/admin/vendors/{vendor}/reveal` | ADMIN_KEYS | Show a stored key | Admin → Vendors |
| POST | `/api/admin/vendors/{vendor}/test` | ADMIN_KEYS | One small real call | Admin → Vendors |
| PUT | `/api/admin/vendors/{vendor}/paused` | ADMIN_KEYS | Pause a vendor | Admin → Vendors |
| PUT | `/api/admin/vendors/{vendor}/cap` | ADMIN_KEYS | Spending cap | Admin → Vendors |
| PATCH | `/api/admin/vendors/llm` | ADMIN_KEYS | The env-style LLM settings | Admin → Vendors |
| PUT | `/api/admin/models/{code}` | ADMIN_KEYS | Add or change a model | Admin → Models |
| DELETE | `/api/admin/models/{code}` | ADMIN_KEYS | Remove a model | Admin → Models |
| POST | `/api/admin/models/{code}/test` | ADMIN_KEYS | One tiny real call | Admin → Models |
| PUT | `/api/admin/models/default` | ADMIN_KEYS | Default, writer and research models | Admin → Models |

There are **two places for model settings**: `PATCH vendors/llm` on Vendors, and the Models page. When no default model is chosen, the LLM_* settings apply.

### 21.6 Lead directory
| Method | Path | Permission | What it does | Screen |
|---|---|---|---|---|
| GET | `/api/admin/directory` | ADMIN_READ | Reports (flags) to review | Admin → Directory |
| POST | `/api/admin/directory/flags/{flag_id}/resolve` | ADMIN_WRITE | Resolve a report | Admin → Directory |
| GET | `/api/admin/directory/history` | ADMIN_READ | Change history | Admin → Directory |
| GET/POST | `/api/admin/directory/entries` | ADMIN_READ / ADMIN_WRITE | Browse (`q`, `page`) and add addresses | Admin → Directory browser |
| PATCH/DELETE | `/api/admin/directory/entries/{entry_id}` | ADMIN_WRITE | Edit or remove an address | Admin → Directory browser |
| GET | `/api/admin/directory/companies` | ADMIN_READ | Companies in the directory | Admin → Directory browser |
| PUT/DELETE | `/api/admin/directory/companies/{domain}` | ADMIN_WRITE | Edit or remove a company | Admin → Directory browser |

The CLI has `outbound directory backfill`.

### 21.7 Platform settings and audit
| Method | Path | Permission | What it does | Screen |
|---|---|---|---|---|
| GET | `/api/admin/settings` | ADMIN_READ | Platform settings (country rules default, superadmin view on/off, …) | Admin → Settings, Admin → Customer |
| PATCH | `/api/admin/settings` | ADMIN_WRITE | Change them | Admin → Settings |
| GET | `/api/admin/audit` | ADMIN_READ | Audit log (`workspace_id`, `actor`, `action`, `since`, `until`) | Admin → Audit |
| GET | `/api/admin/audit.csv` | ADMIN_READ | The same as CSV | Admin → Audit (plain link, not `client.GET`) |

CLI only: `outbound vendors import-env`, and `outbound secrets new-key` and `secrets rotate`.

## 22. System routes

| Method | Path | Permission | What it does | Screens |
|---|---|---|---|---|
| GET | `/api/health` | public | Liveness for the deploy check | NOT CALLED BY THE WEB APP |
| GET | `/api/openapi.json` | signed in | The API description | NOT CALLED (used to generate `web3/src/api/schema.ts`) |
| any | `/api/{path}` (unmatched) | — | 404 `no_such_endpoint`, telling the operator to restart the server. The text names terminal commands | Seen by customers if the app and server are out of step |
| GET | `/{path}` | public | Serves the web app (`web3/dist`) | — |

---

## End 1. What exists only through the API, the chat app or the CLI

**API only (no screen calls it):**
| Route or feature | Note |
|---|---|
| `PUT /api/review/{message_id}/page` | Duplicate of `PUT /api/companies/{id}/proof-page`; the web app uses the latter |
| `GET /api/setup/findings`, `POST /api/setup/findings/fill` | Job-seeker onboarding moved to `/setup/suggestions`; these remain |
| `DELETE /api/candidate/sources/{kind}` | Superseded by delete by id |
| `POST /api/intake/webhook/{workspace_id}` | For outside systems; Settings → Integrations shows only the URL and secret, never what arrived |
| `GET /api/health`, `/api/openapi.json` | System |

**Permissions no route uses.** `DATA_EXPORT` and `WORKSPACE_DELETE` are defined and held by workspace admins, but nothing checks them. So:
- **A customer cannot export their data.** The only download is the sender-profile JSON.
- **A customer cannot delete their own workspace.** Only staff can (Admin → Customer → delete). A person can delete only their own account.

**Chat app only (no web screen has the equivalent):**
- `outbound_get_briefing`: "what needs me?" in one answer. Today (S) assembles this from about 15 calls.
- `check_only` on `outbound_update_campaign`, `outbound_create_campaign` and `outbound_update_sender_profile`: shows the changes, including the fit impact (`tools_write.py::_fit_impact`), before saving. The web app saves without a preview of what changes.
- `outbound_get_lead` by company name or website (the web app needs the ⌘K palette and a click).
- The seven MCP prompts ("starters") and the model-facing guide (`outbound/api/mcp/guide.py`).

**CLI only:**
- `db upgrade|downgrade|current`
- `seed`
- `import-legacy-xlsx`
- `users create` (the first admin, and staff)
- `secrets new-key|rotate`
- `vendors import-env`
- `directory backfill`
- `tick` (one scheduler pass)
- `serve`, `worker`
- Scripts: `migrate_first_tenant`, `delete_user`, `lead_timings` (where a lead's time goes), `live_check`, `check_hiring_boards`, `fix_discovery_data`, `worker_load`.

None of these are customer features. `lead_timings` could become a staff view later.

**Chat app read tools with no web equivalent:** none. `tests/api/test_mcp.py::ROUTE_TOOLS` maps every web read route to a tool. The chat app is a subset of the web app plus the items above.

## End 2. Screens that call many routes for one job

Counted from distinct `client.*` paths in the file plus the components it always renders.

| Screen | Distinct routes | Reads on load | Why it is a sign of too much |
|---|---|---|---|
| **Lead page** (`LeadDetail.tsx` + 10 components + `FindPeople` + setup) | **about 45** (24 in the page itself, 19 of them writes) | 5–9 (lead, timeline, waterfall, LinkedIn, campaigns, directory, proof page, setup) | One page holds editing, people, emails, LinkedIn, the directory, country rules, the proof page, open roles, plan and outcome, deletion and suppression, plus about 12 retry-like actions (§11–§13) |
| **Admin → Customer** | 22 (18 writes) | 4 | Plan, access, status, engine, review limit, country rules, overrides, grants, members, mailboxes, page takedown, delete and restore: all on one page |
| **Public pages** (`app/Public.tsx`) | 16 | — | Eight separate public screens in one file; fine for users, but there is no shared pattern |
| **Today (S)** | 13 own + engine + chat nudge + setup + LinkedIn card = **about 20** | **12 reads at once** (review, daily, quality, auto-discovery, LinkedIn, usage, waiting, companies, campaigns, fit, sources, notifications) | A dashboard that repeats Review, LinkedIn ready, Failed leads, Reports and the Bell; the chat app answers it with one call (`get_briefing`) |
| **Settings → Team + Account** (`SettingsTeam.tsx`) | 12 | 1 | Team admin and personal account share one file and two tabs |
| **Failed leads** | 12 (9 writes) | 3 | Retry, bulk retry, release, bulk release, find again, confirm website, edit website, resume, resume all: five kinds of "make it go again" |
| **Emails ready** | 11 + proof components | 6 | Also starts runs (`POST /api/runs`) and reads daily counts and status |
| **Settings → Mailboxes** | 11 | 2 | Expected for the feature |
| **Policies & privacy** | 10 | 4 | Country rules, holds, suppressions, forget, proof-page privacy, and a workspace-settings write |
| **Admin → Vendors** | 10 | 1 | Key slots, rollback, reveal, test, pause, cap and LLM settings per vendor |
| **Discovery runs** | 9 | 5 | Runs, plan, auto-discovery, engine switch, campaigns, workspace settings, usage |

**Routes read from many places at once.** These suggest a missing shared "workspace state" read.

| Route | Read in |
|---|---|
| `GET /api/settings/workspace` | 9 files |
| `GET /api/runs` | 8 |
| `GET /api/settings/campaigns` | 8 |
| `GET /api/linkedin` | 5 |
| `GET /api/runs/auto-discovery` | 5 |
| `GET /api/status` | 4 |
| `GET /api/targets/waiting` | 4 |

The Shell alone reads 6 routes (status, LinkedIn, runs, waiting, sender profile, workspace) just for badges and banners.

**One job, several routes or places.**

| Job | Where it happens |
|---|---|
| Start a run | 5 places |
| Create or edit a campaign | 4 places, plus the chat app |
| Suppress | 4 routes: settings list, person, company, and delete-with-suppress (and forget suppresses too) |
| Continue after credits | 3 routes on 2 screens, plus staff |
| Stop the engine | Workspace switch and staff switch |
| Manage members | Settings → Team and Admin → Customer |
| Edit a proof page | 2 routes for one edit |
| Sign out others | Shell user menu and Settings → Account |
| Approve | Emails ready and Today |

## End 3. Permissions and roles

There are **only two workspace roles, admin and member** (`outbound/domain/enums.py::MembershipRole`), and two staff roles, platform admin and superadmin (`PlatformRole`). **No "viewer" role exists.** "Read-only" happens in four other ways:
1. **Superadmin view.** A superadmin opens a workspace they do not belong to. They get the six READ permissions only, the view is audited, and it works only while the platform setting `superadmin_enabled` is on.
2. **Access ended.** Every non-read permission is refused with `access_ended`. Reads, asking for credits and taking down a proof page still work.
3. **Read-only chat-app tokens and apps** (`api_tokens.read_only`; the `outbound:read` scope).
4. **The chat app for members.** Members cannot use the chat app at all.

### Who holds each permission

| Permission | What it unlocks | Workspace admin | Member | Superadmin viewing | Platform admin | Superadmin |
|---|---|---|---|---|---|---|
| LEADS_READ | Lead lists, lead page, status, triage, LinkedIn list, usage, asking for credits | ✓ | ✓ | ✓ | — | — (✓ when viewing) |
| RUNS_READ | Runs, run detail, engine state, auto-discovery, plan | ✓ | ✓ | ✓ | — | (viewing) |
| REVIEW_READ | Review queue, drafts, proof pages | ✓ | ✓ | ✓ | — | (viewing) |
| REPORTS_READ | Reports | ✓ | ✓ | ✓ | — | (viewing) |
| SETTINGS_READ | Settings, campaigns, profile, mailboxes, policies, suppressions, setup, sources | ✓ | ✓ | ✓ | — | (viewing) |
| TEAM_READ | Team list | ✓ | ✓ | ✓ | — | (viewing) |
| LEADS_WRITE | Add targets, every lead and person action, LinkedIn actions, plan and outcome, find people, resume, promote candidates | ✓ | ✓ | — | — | — |
| RUNS_WRITE | Start and cancel runs | ✓ | ✓ | — | — | — |
| REVIEW_WRITE | Approve, revise, rewrite, reject; edit and withdraw proof pages | ✓ | ✓ | — | — | — |
| CAMPAIGNS_WRITE | Create, edit, activate and pause campaigns; redraft brief; campaign draft | ✓ | ✓ | — | — | — |
| SUPPRESSIONS_WRITE | Suppress addresses, people, domains | ✓ | ✓ | — | — | — |
| MAILBOXES_OWN | Connect, test, pause, resume, set sender, disconnect, and DNS-check **their own** mailbox | ✓ | ✓ (own only) | — | — | — |
| DIRECTORY_REPORT | Report a wrong directory address | ✓ | ✓ | — | — | — |
| DIRECTORY_SKIP | Skip the directory for a lead | ✓ | ✓ | — | — | — |
| LEADS_DELETE | Delete a lead | ✓ | — | — | — | — |
| PRIVACY_FORGET | Erase a person | ✓ | — | — | — | — |
| COMPLIANCE_WRITE | Country rules, policy holds, per-lead policy skip | ✓ | — | — | — | — |
| PROFILE_WRITE | Sender profile, seeker preferences, profile drafts and suggestions, candidate sources | ✓ | — | — | — | — |
| SETTINGS_WRITE | Workspace settings (limits, auto-approve, country switch); engine start and stop | ✓ | — | — | — | — |
| MAILBOXES_MANAGE | Any mailbox, and choosing the default | ✓ | — | — | — | — |
| TEAM_MANAGE | Invite, change roles, remove, join code and requests | ✓ | — | — | — | — |
| INTEGRATIONS_MANAGE | Webhook, chat-app tokens and apps | ✓ | — | — | — | — |
| DATA_EXPORT | (no route uses it) | ✓ | — | — | — | — |
| WORKSPACE_DELETE | (no route uses it) | ✓ | — | — | — | — |
| ADMIN_READ | Admin console reads | — | — | — | ✓ | ✓ |
| ADMIN_WRITE | Admin console changes | — | — | — | ✓ | ✓ |
| ADMIN_KEYS | Vendor keys, caps, models | — | — | — | ✓ | ✓ |
| ADMIN_PLANS | Edit plans, the default plan and the credit value | — | — | — | — | ✓ |
| (body check) | Delete an account; change platform roles | — | — | — | — | ✓ |

Staff roles add to a person's workspace role. A platform admin who is also a member of a workspace has that role's permissions there too. A platform admin who is not a member cannot open any workspace; only a superadmin can view one.

### What each role can therefore see and do in the UI

- **Workspace admin.** Everything in the workspace, including Settings → Team management, Integrations, Policies & privacy changes, the engine switch, profile edits, deleting leads and erasing people. They are also the only people who can use the chat app.

- **Member.** Does the daily work: Review, LinkedIn, leads and people, runs, campaigns, suppressions, and their own mailbox.
  - **The UI hides only some admin-only controls.** It checks the role on Settings → Team (invite and roles), Settings → Integrations, the chat-app nudge, the engine switch on Discovery runs, "Make default" on Mailboxes, the Campaign gate, and the JS setup gate and settings.
  - **It does not check on:**

    | Screen | Admin-only control left showing |
    |---|---|
    | Settings → Profile | Save (`PROFILE_WRITE`) |
    | Settings → Limits | Save (`SETTINGS_WRITE`) |
    | Policies & privacy | Country rules, release policy holds, the rules switch (`COMPLIANCE_WRITE`, `SETTINGS_WRITE`), and Forget (`PRIVACY_FORGET`) |
    | Lead page | Danger zone "Delete this lead" (`LEADS_DELETE`), and the per-lead country-rule skip (`PolicySkip`, `COMPLIANCE_WRITE`) |

    A member sees these, presses them, and gets 403 "Your role does not allow this. Ask a workspace admin."
  - **The opposite case.** A member *may* create a campaign on the server, but the Campaign gate tells them to ask an admin.

- **Superadmin viewing a workspace.** Can read every page. Every write is refused with 403 "A superadmin view is read-only." Some screens hide writes when viewing (`isViewing`): Today, LinkedIn ready, the Lead page's danger zone, Mailboxes, Settings → Plan, the Leads list bulk action, the proof-page buttons, open roles, and the Review "connect a mailbox" banner. **Emails ready still shows Approve, Revise, Rewrite and Reject.** The server refuses them, so nothing changes, but the press fails.

- **Platform admin.** Only the console at `/admin`: Overview, Customers, Customer, Users, Plans (read-only, with a callout), Vendors, Models, Directory, Settings and Audit. Never lead content.

- **Superadmin.** The same, plus:
  - editing plans and the credit value;
  - deleting accounts and changing staff roles;
  - opening any workspace read-only, while it is allowed. The workspace picker labels these "view only".

- **A workspace whose access has ended.** Every role sees all pages, and every write fails with the `access_ended` message. The Shell shows a banner for it. Settings → Plan "Request credits" still works.
