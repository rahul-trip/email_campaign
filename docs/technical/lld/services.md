---
type: reference
status: draft
owner: "@rahul-trip"
last_verified: 2026-10-21 (6deda34)
applies_to: Phase 3b
---

# Services

**Code:** `outbound/services/` · **Layer:** services (above runner; below pipeline and the entry points) · **Tests:** `tests/db/` (one or more files per service), `tests/api/`, `tests/test_cli.py`

## Purpose

Services are the operator's use cases: add targets, review an email, edit a lead, skip a check, forget a person, change a setting, read a report. The CLI and the API share them, so a rule (such as "approval needs an acknowledgement for skipped checks") is enforced the same way whichever door the operator uses. This is where operator actions become transitions and events.

## Responsibilities

- Validate the operator's request and refuse what is not allowed, with a message that says what to do.
- Make the change in one unit of work, through repositories, writing the events.
- Do outside work (searches, deleting drafts) before or after the transaction, never inside it.

**Not their job:**

- parsing HTTP or the command line ([API](api.md), [CLI](cli.md));
- running the pipeline ([runner](runner-and-worker.md));
- the rules themselves ([domain](domain.md)).

## The services

| Module | Main symbols | Used by |
|---|---|---|
| `intake.py` | `IntakeService` (`run`, `needing_confirmation`, `confirm`), `DomainResolver`, `match_confidence`, `load_rows`, `parse_target` | CLI `targets`, `run --mode discovery\|mixed`; API targets router; webhook; `pipeline.discover_companies` |
| `review.py` | `ReviewService` (`queue`, `resolve`, `show`, `approve`, `reject`), `ReviewError`, `footer_of` | CLI `review`; API review router |
| `leads.py` | `LeadService` (below), `LeadError`; a person's plan for a lead: `LeadService.plans`, `set_plan` (`lead_plans`, ADR 0041; a note the engine never reads, kept apart from the lead so it never bumps its version); what came of a company (a job seeker's or a seller's own set, `SEEKER_OUTCOMES`/`SELLER_OUTCOMES`; `OutcomeNotForWorkspace` for the other kind's): `outcomes`, `set_outcome` (`lead_outcomes`; "contacted" is defined once, in `db/repositories/outcomes_lead.py::contacted`) | API leads, targets and privacy routers; the MCP server (`set_lead_plan`, the triage); data-fix scripts |
| `people.py` | `PeopleSearch` (`find`, `find_many`), `Reach` | API leads router: finds people by role and does what the person chose for each (their email through `LeadService.retry_email`, a LinkedIn message through `LinkedInService.write`); bulk is at most 20 leads, five at a time. If two leads searched at the same moment take the same profile, the second insert fails on a unique key (`IntegrityError`); `find` then looks again, once, and finds that person already placed, instead of reporting a failure |
| `privacy.py` | `PrivacyService` (`forget`, `suppress_contact`, `suppress_company`, `suppress_value`, `delete_lead`) | CLI `forget`, `suppress`, `delete-lead`; API privacy router |
| `forget.py` | `forget_email`, `stop_contact`, `suppress_if_nobody_left` | `PrivacyService` (runs inside the caller's unit of work) |
| `autoapprove.py` | `AutoApprover` (a tick job: approves the emails of cold leads, fit 75 or lower, through `ReviewService.approve` as the actor `auto`, when `auto_approve_cold` is on) | `pipeline.assemble` |
| `setup_draft.py` | `SetupDrafts` and the kept draft (a seller's `profile` reads the five `PAGE_PATHS` with links, then up to `MORE_PAGES` (5) more picked by `domain/site_pages.py::pick_pages` with `OWN_SITE_WORDS` in one more extract: two Tavily credits at most; no links, or a failed second read, keeps the five; the prompt takes 48,000 characters, `prompts/setup.py::TOTAL_CHARS`; the brief prompt shows the profile's narrative up to 3,000 characters, `prompts/brief.py::NARRATIVE_CHARS`): one model call reads the numbered sources and returns the profile and, per fact, candidates `{value, source, quote}`; `domain/findings.py::build_findings` keeps only a candidate whose quote is in its source's text, merges GitHub languages into skills and marks each fact agrees, single, choose or missing. The draft event's `findings` holds the result (dropped when over `MAX_STORED_CHARS`); `fill_from_findings` returns form values and saves nothing. A résumé's *We read* glance is code only: `domain/resume_glance.py::glance` (name, role, employer, years, skills), served as `CandidateSourceOut.glance`; a website's *about* line is `CandidateSourceOut.about`. The screens are under `web4/src/pages/onboarding/job/` (decision 71); `build_findings(prefer=…)` puts the headline the setup prompt prefers first. Rules (decision 72): at most three headline options, near-duplicates merged by `title_key`; every scalar capped at three candidates; years fall back to the résumé (`resume_glance.years_evidence`) when the model's figure fails its quote check | API setup and candidate routers |
| `activity_notices.py` | `ActivityNotifier` (after a run or tick, writes the bell's notifications for a workspace's active members: drafts ready, hot lead, needs attention, run finished or failed, auto-approved, discovery paused; prunes old ones) | the worker |
| `settings.py` | `SettingsService` (sender profile, workspace settings, campaigns, `activate_campaign` and `pause_campaign` (one campaign is active per workspace) and `regenerate_brief`, policies, suppressions, mailboxes, `dns_check`), `SettingsError` | API settings router; CLI `sender-profile` |
| `discovery.py` | `Discoverer`, `ArticleSource`, `plan_queries`, `merge`, `screen`, `screen_batches`, `rank_score`, `domain_resolver`, `Discovery` | `pipeline.discover_companies` |
| `candidates.py` | `CandidateService` (`for_run`, `promote`) | API runs router |
| `brief.py` | `draft` / `draft_brief` (one model call over the campaign and the sender profile's *What the writer may use*, saying whether it `fell_back`; `fallback_brief` without a model; a seller's `size_served` sets the prompt line and `size_classes`; `own` answers go to the prompt and are put in the brief by `domain.brief.with_own_answers`) | `SettingsService.regenerate_brief`; discovery |
| `autodiscovery.py` | `AutoDiscovery.state` (everything that decides whether the active campaign is due a search, and the reason when not, including `recent_run`: no automatic search within `AFTER_PERSON_HOURS` of a person's own discovery run) and `queue_due` (queues a discovery run through `RunService`; see [the tick](runner-and-worker.md#the-tick)) | worker tick |
| `runs.py` | `RunService` (`queue`, `get`, `recent` (the newest `HISTORY` runs of `OPERATOR_KINDS`, `requested_only`: the worker's `sync` runs and its timer pipeline runs, which have no `mode` in their params, are left out), `cancel`), `RunRequest`, `RunMode` (`manual`, `discovery`, `mixed`) | API runs router; worker (`RunRequest.from_params`) |
| `reports.py` | `ReportService` (`status`, `quality`, `funnel`, `sources`, `cost`, `daily`, `fit`, `lead_summaries`, `discovery_plan`) | CLI `status`, `report`; API runs router |
| `journey.py` | `build_journey` (pure), `Journey`, `StageView` | `LeadService.journey` |
| `webhook.py` | `WebhookService.receive`, `sign`, `verify` | API webhook router |
| `seed.py` | `seed_defaults` | CLI `seed` (and the `migrate` service on every deploy) |
| `defaults.py` | `default_sender_profile`, `default_workspace_settings` | `seed`, `SettingsService` |
| `dns_check.py` | `check_domain`, `system_lookup` | `SettingsService.dns_check` |
| `legacy_import.py` | `import_legacy_xlsx` | CLI `import-legacy-xlsx` (one-time, idempotent) |

## Intake

`IntakeService.run(rows, source, company_source, campaign_id, filename, validate_only)`:

1. **Parse** each row into a `Target` and detect its anchor (`detect_anchor`): domain or website, company name, email, person and company, or LinkedIn URL.
2. **Resolve before the transaction.** Rows without a domain are looked up by name with metered searches (`DomainResolver.candidates`, ten results for the plain name, then for `<name> homepage` only if the first gave no site whose domain is the name; `by_name` returns the best). LinkedIn rows are looked up by the profile slug (`by_linkedin`). `match_confidence` scores a site with no model involved:

   | Match | Confidence |
   |---|---|
   | The site's name is the whole company name (`acmeenergy.com` for Acme Energy) | 0.95 |
   | The site's name contains it (`acmeenergy.com` for Acme) | 0.85 |
   | All the name's words appear in the hit's title and snippet | 0.65 |
   | Otherwise | 0.4 |

   **Below 0.8, the row waits as `needs_confirmation`** for the operator (`confirm(row_id, domain)`). The parent group's site (`tata.com` for Tata Power) falls below the threshold.
3. **One transaction for the batch.** Create the batch. For each row, `_decide` rejects it if:
   - its domain or email is suppressed;
   - it uses a free-mail address without `allow_personal_domain`;
   - it points at a platform domain;
   - it points at a placeholder address (`domains.py::is_reserved`: example.com, .org, .net, anything under `.example`, `.invalid`, `.test` or `.localhost`, or a site named just `test` or `example`). Discovery's `_usable_domain` and the website search skip the same addresses.

   Otherwise it creates the company, or **merges** into an existing one with the same registrable domain: notes are appended, and differing values become events rather than overwrites. An operator-given person or address becomes an `active` contact, and an `operator_given` address. Each row is recorded with its status, resolved domain, confidence and reason.
4. With `validate_only`, no search is made and the transaction is rolled back.

**Discovery** (`discovery.py::Discoverer`, [ADR 0031](../adr/0031-multi-source-discovery-screened-before-intake.md)):

1. **The brief.** The campaign's brief is read, or drafted (`brief.py::draft`) and saved if it is empty. A brief with neither keywords nor must-haves (`domain.brief.lacks_substance`) is drafted once more, once per campaign, and only its empty fields are filled (`fill_gaps`); both draftings are `campaign_brief_drafted` events with `redraft` and `fell_back`. A run takes first the fits an earlier run screened and had no room for (`over_limit`), with no new search; `Discovery.from_earlier` counts them and the run's counts say "kept from earlier runs", so a run with `searches` 0 and new leads is explained. A run's candidates list (`GET /api/runs/{id}/candidates`) carries, for each one added as a lead, `lead_status` and `lead_fit`: research's fit can differ from the quick screening score, and the run page shows both. The campaign answer's `brief_gaps` lists what the brief leaves out (`domain.brief.gaps`) and the parts that work against each other (`domain.brief.contradictions`): regions a location must-have rules out (those companies are found, researched and then fail), and a wanted job title that a rule-out turns away.
2. **Fits waiting from earlier runs go first** (`candidates.waiting`, verdict `over_limit`), with no new screening. If they fill the count, the run stops there. Then **companies an earlier run could not screen** (`candidates.unscreened`, verdict `unscreened`, at most `SCREEN_CARRIED` oldest first) are screened and settled in the same rows; if they fill the count, the run stops there too, with no source asked.
3. **Every source that suits the brief is asked** (`domain.discovery.plan_sources`), the ones whose leads passed the fit gate most often in the last `YIELD_DAYS` first (`candidates.source_yield`; a source with fewer than `MIN_HISTORY` companies counts as average). Each is asked for its usual amount times `share` (half to double, by its qualified rate against the average):
   - for a job seeker, first `role_search` (open roles found by web search, `providers/adapters/role_search.py::RoleSearch`): at most `MAX_SEARCHES` (6) searches, each wanted role (two at most; else the résumé's latest job) in each of two places (plus *Remote*), one aimed at the job boards' hosts and one at careers pages; each hit is read once through the metered job board (the board's feed, or the careers page's links) and kept only when the feed or page lists the role and it suits the person (`domain.job_roles.role_match`). A board link names the board exactly (`job_boards.board_of`); the company's website is the curated list's when it holds that board (`hiring_boards.py::domain_for_board`), else found as for any company named without one. Aggregators and platforms are never companies. Its mentions carry the roles (`CompanyMention.roles`), which `merge` keeps (`Found.roles`), `rank_score` rewards (`OPEN_ROLE_BONUS`), and `_keep` stores on the candidate (`discovery_candidates.roles`) whatever the verdict; a lead made from one gets the board in `research.open_roles_board`, which research reads before it looks for one;
     - job sites we may not read (`domain/job_boards.py::link_only_host`) are never requested. On the corporate track they are searched too, and a hit on a host in `providers/data/career_hosts.json` gives a role from its title alone (source `search_link`, evidence says not read or confirmed). The engineering track drops such hits ([ADR 0054](../adr/0054-blocked-job-sites-are-linked-to-never-read.md));
     - when a search fails or finds too few, the optional backup is asked too (`outbound/providers/adapters/role_search.py::RoleSearch._hits`, [mojeek](../integrations/mojeek.md)); research, intake and finding people get the same backup through `BackedUpSearch` (decision 100);
   - the `LeadSource`s (`yc_directory`, `hn_hiring` and `hiring_boards` for a job seeker only, `techeu` for a brief that takes in Europe, `companies_house`, `exa`), for `PER_SOURCE × share` companies, with `source_query(brief, examples=…, known=…)` (`known`: every website already a lead or candidate, left out by the source before it applies its limit), where the examples are the campaign's best qualified leads (`companies.qualified_domains`, at most `EXAMPLES`) for lookalike search;
   - `ArticleSource`, for up to `MAX_SEARCHES × share` list-page searches (planned by `plan_queries`, or by `article_queries` from the brief; `domain/discovery.py::cover_regions` then makes sure each of the brief's regions has a search aimed at it, putting a list search such as *Indian fintech start-ups list* in place of a later search). It reads the best `PAGES_PER_SEARCH` pages of each, never one read before, and makes one model call per page.

   Article searches stop early once there are `ENOUGH` fresh companies per wanted lead. Every search is a `discovery_query` event, recording its source, angle, pages and how many companies it found.
4. **Merge** (`merge`): one entry per company, matched by website, else by `name_key`.
5. **Set aside** companies already screened for this campaign (`candidates.known_keys`) and those that are already leads.
6. **Screen** (`screen`): one model call per `SCREEN_BATCH` companies, each answered with a `role` from the closed list `ROLES` (anything else is `unclear`) a `core` from the closed list `CORES` (`shown`, `not_shown`, `opposite`: whether the description shows what the company does and that it is what the brief describes; anything else is `not_shown`) and a score. A company fits only if it hits no disqualifier, its `core` is `shown`, and it is a `buyer` scoring `SCREEN_MIN` or more, or `unclear` scoring `UNCLEAR_MIN` ([ADR 0043](../adr/0043-hot-needs-every-must-have.md)); a thin description is rejected with "the description does not show what they do", an off-topic one with "what they do is not what the brief describes"; a vendor, competitor, investor or adviser never fits. Every discovery model call goes through `llm_json.ask_object`, with no reply cap of its own (the model's configured limit applies) and one more try after a cut-off or broken reply. A company the model still did not judge (its batch failed, or its answer left the company out) is `UNJUDGED` and kept as `unscreened`, never rejected on words. Only with no model at all are the brief's words matched instead.
7. **Rank** (`rank_score`): the screening score plus a bonus for corroboration.
8. **Add the best fits** through `IntakeService.run` (`company_source=discovery`, which charges the credit), up to the count. A company's website is, in order: its source's; a link on the page that named it (`ArticleSource`, `domain.discovery.website_from_links`); the top `DomainResolver.candidates` result when its domain is the company's name (`MIN_CONFIDENCE`, 0.9) and is not on a country's address (`domains.py::is_country_site`, which may be a namesake there: `scaleai.ca` for Scale AI; with no model it is taken); or the one a model picks by number from the likeliest `WEBSITE_CHOICES` (`Discoverer._picked`; none, junk or an error means none). With none the company is `unresolved`; `_take_waiting` retries unresolved ones with over-limit ones after, and one still unresolved is `rejected` ("no website found after a second look").
9. **Keep a row for every company** (`discovery_candidates`) with its verdict and reason. A company found earlier (`Found.candidate_id`) has its row updated (`candidates.decide`), never a second one added.

**Settling as it goes (streaming discovery).** Steps 4 to 9 run once per group, not once per run: after each `LeadSource` answers, and after each article search, `Discoverer.run`'s `take` merges what just arrived, drops keys in `known_keys` and in the run's own `_Tally.settled` (which holds each settled company's `Found.key` *and* `name_key(name)`, so a later source naming the same company by website or by name is not screened again), and calls `_settle` on that group. `_settle` walks `screen_batches` (the per-batch iterator behind `screen`, which stays as a wrapper): before each batch it calls `_paused`, then sorts the batch by `rank_score` and `_decide`s each company (`_place`, `_keep`), so rows appear with their final verdict while the run works. No early `unscreened` row is written: `unscreened` means the model failed. Once `added >= count` the run asks no further source (the current batch finishes; its other fits are `over_limit`) and screens no further batch: the companies not yet screened are not saved, so a later run finds them again. `screen_batches` asks up to `SCREEN_TOGETHER` (3) batches side by side (`_judged_ahead`, each in a copy of the caller's context so the ledger attributes it to the run) and yields them in order; batches asked ahead and not needed are dropped. `HiringBoards.find` reads its up to `MAX_BOARDS` boards side by side too (`READ_TOGETHER`, 6), each still a metered call. Trade-off: the run takes the first good fits, not the best of the whole pool; sources are already ordered by past yield (ADR 0031).

**Corporate seekers (R-119, decision 122).** For a job seeker on the corporate track `plan_sources` does not pin the role search: it is asked last and `share(..., track)` gives it `MIN_SHARE`, so employer, capability-centre and news lists fill the count first. In `take`, `Discoverer._role_gate` keeps a company that only the role search named only if one of its roles passes `domain.discovery.role_misfit` (the brief's places or remote; not below manager level when `seeks_seniority` of the roles sought), else it is saved as a `rejected` candidate with the reason and never screened. Open roles of list-found companies are read in research from the company's own careers page (a linked Workday board included); there is no Workday web search.

**Beat, cancel, credits.** `Discoverer` takes three optional callables, wired by `pipeline.py::discover_companies` for a stored run: `beat(phase)` (`RunRepository.set_phase` in its own short transaction, which also touches `heartbeat_at`, so `Worker.recover_stale` does not fail a long discovery), `should_stop` (the run is `cancelled`, the same check as `Runner._cancelled`) and `has_credits` (`metering.quota.quota_in(...).has_credits()`). `_paused` asks them between sources and batches: on cancel `Discovery.stopped` is `cancelled` and `execute_run` closes the run `cancelled` with the discovery counts without starting `run_pipeline` (which would mark it running again); with no credits, or when the metered model raises `BudgetExceeded` (a spend or vendor limit; `_judge` lets it through), it is `credits` and the rest of the group is left unsaved for a later run.

**Corporate job seekers (6l).** The run takes the profile's track: sources and searches by track, and ticked `avoid_companies` dropped before screening (`discovery.py::Avoided`). Private terms are scrubbed from the brief first ([domain](domain.md)).

`candidates.py::CandidateService` lists a run's candidates and promotes one: it goes through intake as a **manual** lead chosen by the operator, and the verdict becomes `accepted`.

## Review

`services/review.py::_checked` runs two read-time checks on a queue or shown message: `_privacy_checked` and `_stale_checked`. The latter adds the issue `profile_changed` to a corporate seeker's note written before the profile changed (`domain/profile_lists.py::written_before_profile_changed`); sellers and engineers never get it. A rewrite asked for through `ReviewService` marks the message with `Messages.mark_rewrite_asked` so the writer never reuses it. `services/activity_notices.py` counts a lead as *ready* only while its status is still draft-waiting.

- `queue()` lists `generated` step-0 messages with their lead, contact, address, lint flag and skips.
- `resolve(ref)` accepts a short id prefix and refuses an ambiguous one.
- `approve(message_id, edited_body, expected_version, acknowledge_skips)`, in one transaction:
  1. Refuses if the message changed since it was opened (`ConcurrencyConflict`).
  2. Refuses if the address or its domain is now suppressed.
  3. Refuses if the email relies on skips (`_skips`: `country_policy`, `email_verification`, `works_here`) without `acknowledge_skips`.
  4. If edited:
     - refuses an edit that removed the footer (`_check_footer`);
     - stores `final_body` and `edit_distance`;
     - writes `edited`.
  5. Moves the message to `approved`.
  6. Writes `approved_with_skips` with the kinds, if there were skips.
  7. Moves the company to `approved`.
- `reject(message_id, reason)` requires a reason. It moves the message and the company to `rejected`, which is final, and writes `rejected` with the reason.

See [safety model §5](../hld/safety-model.md#5-human-approval).

**Check and approve (2026-12-09).** `ReviewService::check_text` re-runs the corporate note checks on a person's edited text (`POST /api/review/{id}/check`) and saves nothing; a person's own edits are never refused, only approval is, and the reasons (`too_short`, a failing check, no mailbox) come back in plain words. Stored drafts are linted when read, and a draft from an older writer version carries a flag (`_stale_checked`).

**Seller checks at review time (2026-12-10, decision 90).** A seller's edit is re-checked with no change to the writer's prompt: `_seller_issues` runs `copy_lint.lint` with the workspace's length band and the stored footer, and `check_text` (`POST /api/review/{id}/check`) and `approve` of an edit refuse what fails length, placeholder, footer or banned phrases (`SELLER_BLOCKING_RULES`); `blocking_issues(message, seller=True)` also refuses to "Keep" a flagged draft carrying one of them. Stored drafts are not re-linted when read for a seller, and no personalisation check exists: both would change the seller review answers that `tests/api/fixtures/seller_walk.json` records, so they wait for the owner's golden update. Job seekers' checks are unchanged.

## Leads

Every write goes through `LeadService` and writes events. Refusals raise `LeadError` (API `409 action_not_allowed`), or `InvalidInput` (`422`) for bad input.

| Operation | What it does | Refused when |
|---|---|---|
| `search`, `detail`, `timeline`, `journey`, `waterfall` | Read models for the screens | — |
| `with_linkedin(company_ids)` | Which of these leads have a LinkedIn message written or sent for someone there (a skipped message does not count). The companies routes put it in `CompanyOut.has_linkedin`, and `domain/outcomes.py::bucket_of` reads it: a stopped lead with one is in the `ready` bucket (*Message on LinkedIn*), not `decision`, whatever its fit ([ADR 0036](../adr/0036-outcomes-are-not-failures.md)) | — |
| `update(company_id, changes, expected_version)` | Operator edit of the lead's fields (into `manual_fields`) | Stale version |
| `retry` | `failed` → the failed stage's input status, ignoring the back-off and the attempt limit | Not failed |
| `release_hold(resume_to=None)` | `held` → the hold reason's resume point, or `resume_to` | Not held; `needs_operator` with no `resume_to`; **a country-rule hold whose cause has not changed**, which would only hold it again. The message says how to fix it |
| `requalify` | `disqualified` → `qualified` (operator override of fit) | Not disqualified |
| `add_person(full_name, title, email, consent…)` | Adds an `active` person, or **updates the same person** (`same_person`: case and accents ignored, first name matches full name); optional address (`operator_given`) and consent. Releases a matching hold | A one-word name with no work email (the finders need both names) |
| `update_person` | Edit name or title; a new address is kept beside the old one; retries a failed email step | — |
| `confirm_person` | `unconfirmed` → `candidate` with the reason "confirmed by the operator: works here" | Not unconfirmed |
| `remove_person` | Deletes a wrongly matched person (`ErasureRepository.delete_contact`) | Anything has been written to them |
| `change_recipient(contact_id)` | Cancels the waiting email; the lead goes back to `contacts_found` with that person first | The lead is past the mailbox, or in a status where the recipient cannot change |
| `record_consent` | One active consent per basis per person; the person ranks first | — |
| `skip_policy(from_stage, reason)` | Sets `policy_skip_from`; writes `policy_skip_granted`; a lead the rule stopped resumes where it stopped (`RESUME_AFTER_SKIP`), and a `disqualified` lead goes to `qualified` | No reason; nothing left to check; a start later than where the rule stopped the lead |
| `revoke_policy_skip` | Clears the skip; writes `policy_skip_revoked` | At or after approval |
| `release_policy_holds` | After switching the workspace's rules off, releases every lead held by a country rule | — |
| `skip_email_verification(email_id, reason)` / `restore_email_verification` | Sets or clears `verification_skipped`; a lead failed at email or held on a catch-all goes back to the email step | No reason; a suppressed address; restore after approval |

**Archive** ([ADR 0049](../adr/0049-archived-leads-are-hidden-not-moved.md)): `LeadService.set_archived(company_ids, archived)` sets or clears `companies.archived_at` in one transaction, skipping ids that are unknown or already so; `filter_counts` answers the counts beside the list's filters in one query. `ReviewService.approve` refuses an archived lead, and its queue leaves them out.

## Privacy

Mailbox drafts are always deleted **after** the commit. Drafts that cannot be deleted are returned (`drafts_left`) and logged, never silently dropped.

| Operation | Effect |
|---|---|
| `forget(email)` | `forget_email`: suppress the address; cancel unsent messages; contact → `forgotten`, scrubbed; suppress the company if nobody is left; one `forgotten` event |
| `suppress_contact`, `suppress_company`, `suppress_value` | Suppress, cancel unsent messages, delete their drafts. Records are kept |
| `delete_lead(company_id, confirm_domain, also_suppress_domain)` | Typed domain required; refused if any message was `sent` or `bounced`; `ErasureRepository.delete_company`; optional domain suppression; logs `lead_deleted` |

Details: [data lifecycle](../data/data-lifecycle.md#the-three-ways-out).

## Settings

- **Sender profile:** `update_sender_profile` accepts only known fields. Every save counts as a review and sets `reviewed_at` on the server, never from the client. Writes `sender_profile_reviewed` with the field names.
- **Profile versions ([ADR 0061](../adr/0061-profile-versions-and-a-repeated-setup-that-keeps-what-is-saved.md)):** every save of the sender profile or a campaign's who-we-look-for part keeps what it replaced (`profile_versions`); `profile_versions` lists them and `restore_profile_version` puts one back, keeping what it replaces. While setup is reopened in keep mode, `update_sender_profile` and `update_campaign` drop a blank answer that would replace a saved value (`domain/profile_versions.py::keep_filled`).
- **Reopened setup:** `SetupService.set_reopened(value, mode)` stores `setup_reopened` as `true` (keep) or `"fresh"`; staff reopen any workspace with `AdminService.reopen_setup` (audited).
- **Empty all leads ([ADR 0060](../adr/0060-staff-empty-a-workspaces-leads-and-every-opt-out-survives.md)):** `AdminService.empty_leads`, staff only; needs automatic work stopped and no active run, shares to the directory first, keeps opt-outs (`keep_opt_outs`, by address and LinkedIn profile), then `ErasureRepository.purge_leads`; audited before the purge.
- **Workspace settings:** `update_workspace_settings` accepts only known fields, refuses `send_enabled` before Phase 5, and writes `settings_changed` with the values.
- **Country policies:**
  - `save_policy` creates or edits a rule (the version bumps on a real change) and writes `policy_changed`;
  - `delete_policy` writes `policy_deleted`.
- **Rule-outs from a lead:** `add_rule_out` and `remove_rule_out` change the disqualifiers of the brief of the lead's campaign (`domain/brief.py::with_rule_out`), forget the discovery candidates still waiting (as any brief change does) and write `campaign_rule_out_added` or `_removed` with ids, not the words. Refusals are `RuleOutRefused` (`409` with its own code).
- **Campaigns, suppressions, mailboxes:** create and update. `dns_check` checks SPF, DKIM and DMARC for the mailbox domain through an injectable lookup (tests use no network).

## Runs and reports

- `RunService.queue(RunRequest)` inserts a `queued` run, with `mode`, `limit` (1–500), `discover` (1–50), `campaign` and `only` in `params` (and `automatic` when the worker queued it).
- `cancel` stops a queued run at once, and asks a running one to stop between leads.
- `get` returns live cost while running.
- **Reports** (`ReportService`, over `ReportRepository`):
  - `status`: counts by status, the review queue, holds;
  - `quality`: unedited share of sent touch-1 emails against the 80 % target, flag rate, holds by reason, catch-all share;
  - `funnel(days)`: what discovery named (and how many the model scored), the screening verdicts, where the leads added in the period are now (`outcome`: `waiting`, `failed:<stage>`, `held:<reason>` or the status) and each vendor's calls and failures, cache hits not counted;
  - `cost`: AI credits used over a window, counted as `UsageRepository.credits_used` counts used: lead charges (`ReportRepository.lead_charges`, `CostReport.lead_charges`) plus per-call credits by vendor (`spend_by_provider`, only calls before ADR 0045 carry any); per prospect over the leads with either (`spend_by_company`); the part no run made (`credits_outside_runs`, calls and charges with no run). A lead charge cannot be put on a vendor, so it is its own line.
  - `daily(days)`: per UTC day, leads added, emails approved, emails reviewed by a person, emails sent and AI credits used (lead charges on the day each was charged, plus per-call credits; the part no run made apart); grouped in Python so SQLite and Postgres agree. `review_streak` (a pure function) counts consecutive reviewed days back from today;
  - `fit()`: the active campaign's fit scores in bands of ten, plus the unscored count;
  - `lead_summaries(ids)`: for a page of leads, the first-ranked person the engine works on, their main address status and the AI credits the lead used (its lead charges plus old per-call credits), in four queries;
  - `discovery_plan()`: `domain.discovery.plan_sources` over every known source for the active brief, with each source's share and 90-day record and why an unsuited one is skipped. Nothing is searched.

## Webhook

`WebhookService.receive(payload)`:

- needs `event_id`;
- takes 1 to 200 targets;
- is idempotent: the batch label is `webhook:<event_id>`, and a duplicate, including one racing in at the same moment and caught as an `IntegrityError`, is answered as such;
- runs intake with source `webhook`.

Signature checking (`verify`) happens in the router before this ([webhook integration](../api/webhook-integration.md)).

## Invariants

- No operator action changes a status except through a repository transition, with an event.
- Every refusal says why, and what to do instead.
- No transaction is open during a search, a DNS lookup or a mailbox call.
- Mailbox drafts are deleted only after the database change has committed.

## Transactions and concurrency

One unit of work per operation. Edits to a lead or a message carry the `row_version` the screen read, so the API answers `409 version_conflict` if something changed. Intake runs its searches first, then writes the whole batch in one transaction.

## Observability

- **Log events:** `intake_search_failed`, `lead_deleted`, `privacy_action`, `draft_delete_failed`.
- **`events` rows:** `intake_accepted`, `intake_merged`, `edited`, `approved_with_skips`, `rejected`, `policy_skip_granted` and `_revoked`, `email_verification_skipped` and `_restored`, `consent_recorded`, `person_removed`, `forgotten`, `suppression_added`, `policy_changed`, `policy_deleted`, `settings_changed`, `sender_profile_reviewed`, `legacy_imported`.

See [observability](../operations/observability.md).

## Security and privacy

- Services are where operator intent is checked server-side ([ADR 0012](../adr/0012-server-side-safety-gates.md)).
- Sender-profile text is free text and is not logged.
- Privacy operations never log an address; `lead_deleted` logs the domain ([R-14](../tech-debt-and-risks.md#r-14--p2--privacy-personal-data-in-logs)).

## Tests

| Service | Files |
|---|---|
| Intake | `tests/db/test_intake.py` |
| Review | `tests/db/test_review_and_deliver.py`, `tests/db/test_verification_skip.py` |
| Leads | `tests/db/test_leads_and_settings.py`, `tests/db/test_policy_skip.py`, `tests/db/test_verification_skip.py` |
| Privacy and forget | `tests/db/test_forget.py`, `tests/db/test_privacy.py`, `tests/db/test_delete_lead.py` |
| Seed, legacy import | `tests/db/test_seed.py`, `tests/db/test_legacy_import.py` |
| Data fix | `tests/db/test_fix_discovery_data.py` |
| Through HTTP and CLI | `tests/api/test_endpoints.py`, `tests/test_cli.py` |

## Known limitations

- `release_policy_holds` and other bulk actions run in one transaction without paging.
- Adding a person to a company through intake merges notes but not new people (Phase 3b C4, partly done through **Add a person**).

## Planned

- Phase 4 adds reply handling and follow-up services: [phase-4-close-the-loop.md](../../phases/phase-4-close-the-loop.md).
- Phase 6 adds users and memberships: [phase-6-saas-ready.md](../../phases/phase-6-saas-ready.md).

## How to refresh this page

```bash
grep -n "^class \|^    def [a-z]\|^def [a-z]" outbound/services/*.py
grep -rn "raise LeadError\|raise ReviewError\|raise SettingsError" outbound/services | wc -l
uv run pytest tests/db -q -k "intake or review or leads or privacy or forget or seed"
```

## Legal-group proposals (2026-12-08)

For a corporate draft, `outbound/services/setup_draft.py::_avoid_proposals` ends with the `GroupRegistry`'s companies for up to `MAX_GROUP_LOOKUPS` (2) current employers: unticked, no website, names already proposed left out, `MAX_AVOID` (40) in all. A failed lookup logs `group_lookup_failed` and adds nothing ([gleif](../integrations/gleif.md)).

## What a job seeker reads on a company (2026-12-08)

- Calls, timeline and journey are shaped on read (`outbound/domain/vendor_words.py::plain_call`): no model names, query syntax or codes. A search-found company is added by the engine. Stored rows keep the detail for staff. A seller's answers are unchanged.
- A draft's flag reasons are shortened and addressed to the person (`vendor_words.py::plain_note`).
- The Jobs list drops listing and advice headlines (`outbound/domain/job_roles.py::is_listing_title`, every workspace that reads roles) and shows a company's title and place once.

