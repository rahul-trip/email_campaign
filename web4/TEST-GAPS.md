# web4 test gaps

Written 2026-12-07 from reading the code. Nothing was run. Another agent was changing CI and web4's
test setup at the same time (uncommitted), so re-check section 1 against what is committed.

## 1. Summary

What checks web4 today:

- `tsc`, `check-tokens`, the build, a stale API client check.
- `web4/scripts/browser-pass.mjs` (CI job `web4-browser`): each listed route loads without a console
  error, failed `/api` call, sideways scroll or missing `h1`, plus six flows (archive + undo, palette
  to Reports, bell opens, review page, job gate, emailed sign-in link).
- `web4/e2e/mcp-app.spec.ts` (`npm run test:mcp-card`): the MCP card.
- Python API and service tests: strong on server rules, silent on what web4 shows or sends.

The main gaps:

- **No web4 test approves, rejects or edits a draft, or does anything destructive.** The "review: open
  first draft" flow returns the page text and asserts nothing, so it passes on an empty or error page.
- **Job Search pages are practically never rendered.** The seeded job workspace has no job search, so
  `Shell` shows the gate in place of every page except Settings, `/campaigns` and `/onboarding`.
- **Never opened:** `/leads/$companyId`, `/leads/$companyId/page`, `/runs/$runId`, every admin page as
  staff (the pass visits `/admin` as a non-staff user), `/invite/…`, `/reset-password`, `/connect`,
  `/remove-my-data`, `/oauth/callback`, `/welcome/*`.
- No role is tested but a workspace admin: no member, no read-only superadmin.
- The tour is stubbed as already seen. No unit test runner. No rules-of-hooks lint (web3 had
  `lint:hooks`).

### MCP app card

Without a browser test, only these touch `outbound/api/mcp/app.html`:
`tests/api/test_mcp.py::test_the_app_page_is_served_as_an_mcp_app` (served, doctype, contains
`ui/initialize`, fetches nothing) and `tests/scripts/test_theme.py` (colours). Neither runs its script.
At the time of writing the other agent had added `web4/e2e/mcp-app.spec.ts` (same 21 test names as
web3's), `web4/playwright.config.ts` and a CI step. So the card **is covered once that is committed**;
if it is not, this is a high-risk gap (the card renders web text and can mark messages sent).
`scripts/affected_tests.py::BROWSER_IGNORED` does not ignore `outbound/`, so a change to `app.html`
alone still runs the job.

## 2. Behaviours

"Server" = Python tests. Where a test function is named, I read its assertions; where only a file is
given, I checked its test names, not each body. "UI: none" = nothing checks what web4 shows or sends.
BP = browser pass.

| Behaviour | web4 file (`web4/src/`) | Covered by | Risk |
|---|---|---|---|
| Unapproved email is never drafted | `pages/Review.tsx` | Server: `test_gate.py::test_the_whole_loop_in_the_browser_api_and_nothing_is_drafted_unapproved`. UI: none | high |
| Approve (edited text is what is sent, `row_version`) | `pages/review/Panel.tsx` | Server: `test_endpoints.py::test_a_stale_message_version_is_a_conflict`. UI: none | high |
| A flagged draft needs its flag read | `review/Panel.tsx` | Server: `test_endpoints.py::test_a_flagged_email_needs_the_flag_acknowledged_unless_the_person_edits_it`. UI: none (bug 2) | high |
| Skipped checks need a tick | `review/Panel.tsx` | Server: `test_verification_skip.py::test_approving_an_email_that_relies_on_a_skipped_check_needs_a_confirmation`. UI: none | high |
| Proof page is seen before approval publishes it | `review/Panel.tsx`, `pages/onboarding/*` | Server publishes on approval: `test_proof_pages_lifecycle.py`. "Seen first" is UI only: none (bug 1) | high |
| Approve from onboarding | `onboarding/{Preview,job/Mailbox,customer/Safety}.tsx` | none | high |
| Keyboard `A` / Ctrl+Enter approve | `review/Panel.tsx` | none (bug 4) | high |
| Reject needs a reason and ends the lead | `review/Panel.tsx` | Server: `test_review_and_deliver.py::test_rejecting_needs_a_reason_and_ends_the_lead`. UI: none | medium |
| Rewrite / ask for changes / write again | `review/Panel.tsx` | Server: `test_endpoints.py::test_the_operator_can_ask_for_an_email_to_be_rewritten`, `…thrown_away_and_written_again…`. UI: none | medium |
| Edits survive reload and offline; skip + undo | `review/local.ts`, `Review.tsx` | none | medium |
| Suppress a company (confirm first) | `pages/records/Danger.tsx` | Server: `test_endpoints.py::test_a_whole_company_can_be_suppressed`. UI: none | high |
| Delete a lead (typed domain) | `records/Danger.tsx` | Server: `…deleted_only_with_its_domain_typed…`. UI: none | high |
| Do-not-contact add (paste, CSV, confirm) | `pages/Compliance.tsx` | Server: `…suppressions_are_add_only…`. Parsing in the browser: none | high |
| Erase a person | `Compliance.tsx` | Server: `…erasure_request_removes_the_person…`, `db/test_forget.py`. UI: none | high |
| Suppression stops an approved draft | server only | `test_review_and_deliver.py::test_a_suppression_added_after_approval_stops_the_draft` | low |
| Read-only superadmin | `app/session.ts::isViewing`, all pages | Server: `test_permissions.py::test_a_superadmin_reads_any_workspace_but_writes_nothing`. UI: none (bug 6) | high |
| Member sees no admin controls | `pages/settings/*`, `finding/EngineCard.tsx` | Server: `test_permissions.py::test_a_member_does_the_work_but_not_the_admin_jobs`. UI: none | high |
| Held leads: release, resume at, find email again, bulk | `pages/NeedsYou.tsx`, `needsyou/*` | Server: `db/test_leads_and_settings.py`, `test_endpoints.py`. UI: none; BP loads the page, mostly empty | high |
| Skip the country rule for one lead | `needsyou/SkipRule.tsx` | Server: `db/test_policy_skip.py`. UI: none | high |
| Consent: add person, release the hold | `records/People.tsx` | Server: `test_endpoints.py::test_a_person_added_with_consent_ends_the_consent_hold`. UI: none (bug 5) | high |
| Other person actions (not here, change recipient, remove, skip address check) | `records/People.tsx` | Server: `db/test_leads_and_settings.py`, `test_verification_skip.py`. UI: none | medium |
| Research again, requalify | `pages/Record.tsx`, `records/Score.tsx` | Server: `…research_again_through_the_api`. UI: none | medium |
| Record page renders (all states, late research) | `Record.tsx`, `records/*` | none: no pass opens it | high |
| Edit a lead (`row_version` conflict) | `records/EditDrawer.tsx` | Server: version tests. UI: none | medium |
| Archive + undo | `records/archive.ts` | BP flow (counts only) and `test_web4_leads.py::test_archive_and_restore_through_the_routes`, `db/test_archived_leads.py` | low |
| Bulk archive / try again | `pages/Records.tsx` | Server only | medium |
| Rule-out ("Not a fit") + undo | `records/ruleOut.tsx` | `test_web4_leads.py::test_a_rule_out_is_added…`. UI: none | medium |
| Views, filters, tabs, zero-result help | `records/{query,ViewMenu,FilterBar}`, `Records.tsx` | Server counts: `test_web4_leads.py::test_each_count_is_what_the_list_would_give`. URL-to-query mapping: none | medium |
| Command palette | `app/Palette.tsx` | BP: finds Reports only. Record search, Enter fallback, actions: none | low |
| Bell | `app/Bell.tsx` | BP: panel opens. Notice text and links: none (`lib/notices.ts`) | low |
| Add targets: check only, upload preview, confirm website | `pages/Targets.tsx` | Server: `test_endpoints.py`. UI: none (`parseAnchor` untested) | medium |
| Run a search, cancel, run page, make a lead | `pages/{Searches,Search}.tsx`, `finding/*` | Server: `test_run_places.py`, `test_candidates.py`. UI: BP loads `/runs` only | medium |
| Stop / start the engine, banner | `finding/EngineCard.tsx`, `app/Banner.tsx` | Server: `test_engine_routes.py`. UI: none | high |
| Credits run out, waiting, resume, ask for more | `pages/settings/Plan.tsx`, `Targets.tsx`, `NeedsYou.tsx`, `Banner.tsx` | Server: `test_usage.py`, `db/test_resume.py`. UI: BP loads the plan tab only | medium |
| Gates | `app/gate/*` | BP: job gate heading shows. Saving either gate: none | high |
| Onboarding, both kinds | `pages/onboarding/*` | Server: `db/test_setup.py`, `test_onboarding_more.py`. BP: first screen loads | high |
| Setup check | `settings/SetupCheck.tsx` | BP load only | low |
| Profile sources, assistant JSON | `settings/profile/*` | Server only; BP loads the tab (job: yes, settings are not gated) | medium |
| Brief editor, switch on / pause | `pages/Brief.tsx` | Server: `…campaigns_can_be_created…`. BP load only | medium |
| Country rules page, policy dialog, workspace switch | `compliance/*` | Server: `…country_policy_is_versioned…`, `test_country_rules_switch.py`. BP load only | high |
| Mailboxes: connect, pause, remove | `settings/Mailboxes.tsx` | Server: `test_mailbox_routes.py`, `db/test_mailbox_service.py`. BP load only | medium |
| Team: invite, role, remove, join code | `settings/Team.tsx` | Server: `test_identity.py`, `test_join_requests.py`. BP load only | high |
| Account: password, sign out others, delete account | `settings/Account.tsx` | Server: `test_identity.py`. BP load only | medium |
| Sign in by emailed link | `app/SignIn.tsx`, `pages/public/Account.tsx` | BP flow + `test_sign_in_link.py` | low |
| Invite, reset password, remove my data | `pages/public/Account.tsx` | Server: `test_identity.py`, `test_directory.py`. `test_web_app.py` serves the path only. UI: none | high |
| Chat-app consent, tokens, disconnect, webhook | `public/Connect.tsx`, `settings/{ChatApps,Webhook}.tsx` | Server: `test_mcp_oauth.py::test_only_a_workspace_admin_can_approve`, `test_mcp.py`. UI: none | high |
| MCP card | `outbound/api/mcp/app.html` | `web4/e2e/mcp-app.spec.ts` (uncommitted, see above) | high if lost |
| LinkedIn messages: edit, mark sent, skip, restore | `pages/LinkedIn.tsx`, `linkedin/*` | Server: `db/test_linkedin.py`. BP load only (job: gated) | medium |
| What to do next, plans | `pages/Triage.tsx`, `records/Plan.tsx` | Server: `test_lead_plans.py`. BP load only | low |
| Reports | `pages/Reports.tsx` | Server tests. BP load only | low |
| Jobs, open roles, outcomes (job) | `pages/Jobs.tsx`, `records/JobExtras.tsx` | Server: `test_open_roles.py`, `test_roles_list.py`, `test_lead_outcomes.py`. UI: none (gated in BP) | medium |
| Proof editor, publish, take down | `pages/ProofEditor.tsx`, `proof/*` | Server: `test_proof_page_edit.py`, `test_public_proof_page.py`. UI: none | high |
| Seller sees nothing job-seeker; modes' words | `mode/dictionary.ts`, `lib/words.ts` | Server golden tests only. UI: none | medium |
| Admin console (customers, grants, keys, models, plans, delete, suspend, kill switch, page takedown) | `admin/*` | Server: `test_admin.py`, `test_vendors.py`, `test_models.py`, `test_customer_deletion.py`. UI: none | high |
| Tour | `tour/*` | none (BP disables it) | low |
| Phone layouts | `app/Shell.tsx` | BP: no sideways scroll at 390 px. `tiny` is recorded but never fails; job pages gated | medium |
| Theme follows the computer, choice kept | `lib/theme.ts` | BP loads both schemes; the stored choice: none | low |
| Favicons served | `web4/public/` | `test_web_app.py` uses stand-in files; real files: none | low |

## 3. Recommended tests, in priority order

Specs go in `web4/e2e/` against `scripts/e2e_server.py` (`playwright.config.ts` needs a second project
with a web server; today it serves the card only). S = under 40 lines, M = 40 to 120, L = more.

1. **Approval loop** (`/review`, M): two leads; approve one with an edit; after a run only it is
   "approved/drafted", the other still waits. Assert the request body (`edited_body`, `row_version`).
   Reject needs a reason and removes the draft.
2. **Approval guards** (`/review`, M): stub the list with `flagged` and with `skips` (both modes): the
   checker's words are visible, Approve disabled until acknowledged, `A` does nothing while blocked,
   `acknowledge_*` sent. A held-down `A` or `A` with the bell open must not approve.
3. **No unseen public page** (`/review`, `/onboarding`, M): in a job workspace, no path sends
   `/approve` for a note with a draft page before the page was opened.
4. **Destructive actions** (record page and `/compliance`, M): delete stays disabled until the domain
   is typed; suppress and erase send nothing on Cancel; CSV/paste adds exactly the parsed entries.
5. **Roles** (all pages, L): as superadmin viewer, walk every route and assert no enabled write control
   and no non-GET request; as member, no admin controls on Settings, engine, policies, erase.
6. **Browser pass fixes** (`browser-pass.mjs`, M): set up the job workspace so its pages render (keep
   one empty one for the gate); add a record, run, proof editor, admin-as-staff and token pages; make
   the review flow assert a draft; fail on missing seed data.
7. **Holds and consent** (`/attention`, record page, M): country hold, Skip needs a reason, approval
   then asks; Resume at sends the chosen status; adding a consenting person releases only a consent or
   entity hold.
8. **Onboarding and gates, both kinds** (`/onboarding`, L): fresh workspace to first draft; reload
   keeps the step; nothing saved to the profile before Continue; each gate saves an active campaign.
9. **Public account pages** (`/invite`, `/reset-password`, `/remove-my-data`, `/connect`, M): happy path
   and dead link; consent page offers nothing to a member and sends `read_only` as chosen.
10. **Proof editor** (`/leads/$id/page`, M): edit, save, reload; 409 keeps the edits; take down needs
    confirmation and the public address then 404s.
11. **Admin** (`/admin`, L): typed confirm for kill switch and customer delete; platform admin sees
    plans read-only; grant credits.
12. **Engine and credits** (`/runs`, plan tab, M): stop asks first and shows the banner; out of credits
    shows waiting rows and Resume.
13. **Unit tests** (add vitest, S each): `listQuery`/`viewName`, `parseAnchor`, `parseEntries`,
    `splitFooter`, `takeOut`/`putBack`, `wordDiff`, `safeNext`, `scoreParts`.
14. **Record page late data + hooks lint** (S): research arrives on a later read with no page error;
    add a rules-of-hooks lint to CI.
15. **Rest** (S each): targets preview and upload, rule-out undo, LinkedIn mark sent, job outcomes and
    open roles, tour (opens once, Escape, each step has a target), phone 44 px targets and a type-size
    floor, theme choice kept, favicons.

## 4. Suspected bugs (seen in code, not reproduced)

1. **Onboarding can publish a proof page nobody saw.** `onboarding/Preview.tsx::useApprove` (also used
   by `job/Mailbox.tsx`) blocks only flagged drafts and skips. It has none of `review/Panel.tsx`'s
   "see the page first" check and these screens never show the page; approval publishes it.
2. **Job Search never shows what the checker flagged.** In `review/Panel.tsx` the issue list is
   `!job` only. A job seeker sees "N claims not in your profile" for any flag rule, with no message.
   With no quoted words, **Remove** only focuses an editor that is not open, so it does nothing.
3. **Remove claim destroys the note's layout.** `Panel.tsx::removeClaim` splits on sentences and joins
   with a space: greeting, paragraphs and any address on its own line merge into one line.
4. **`A` approves with auto-repeat and under open menus.** The key handler does not check `e.repeat`,
   and excludes only fields and `<dialog>`. Holding `A` can approve the following drafts unread; `A`
   with the bell or account menu focused approves too.
5. **Add someone you know releases any hold.** `records/People.tsx::AddPerson` calls `release-hold`
   whenever consent is given and the status is `held`. A LinkedIn or address hold is released unasked.
   Where the release is refused (`needs_operator`, unchanged country hold) the person is already saved
   but an error shows and the form stays filled.
6. **Read-only viewers get live write buttons** on `/targets`, Start search, search again and cancel,
   and "make a lead" on a run (no `isViewing` check). The server refuses, so low.
7. **Onboarding preview may miss the last drafts.** `Preview.tsx::useSamples` polls the review queue
   only while a run is live and does not read it again when the run ends (web3 had a test for this).
8. **Customer onboarding says "You approved your first draft"** (`customer/Safety.tsx`) before any
   approval was sent; "Not now" then leaves it unapproved.

## 5. Not relevant to web4 (safe to drop)

These web3 assertions need no web4 test. Searches were over `web4/src`, leaving out `api/schema.ts`.

| web3 behaviour (spec) | Evidence |
|---|---|
| Company logos (`lead-logos`) | No company logo component: `LogoMark`, `<img`, `duckduckgo` find only the public pages' own mark and the favicon in `onboarding/Frame.tsx` |
| Brand mark in the sidebar (`brand`, that part only) | `app/Shell.tsx` shows the workspace switcher, no mark. Favicons still apply (section 2) |
| Journey page with eight keyboard tabs (`loop`) | No journey route in `router.tsx`; calls are a table in `records/Details.tsx`, progress is `records/Stepper.tsx` |
| Find more people for the leads on the list (`find-people`, second test) | Bulk bar in `Records.tsx` is Archive/Restore/Try again; `/api/companies/find-people` is never called. One lead at a time still applies |
| Swipeable rows on a phone (`review-mobile`, `hotleads-mobile` row) | `swipe`, `snap-x`: nothing. Phone review is one draft with previous/next. Fit on a phone still applies |
| LinkedIn fold and "Expand all" (`hotleads-mobile`) | `expand all`: nothing |
| Reveal a vendor key (`admin`, that part) | `reveal`: nothing in the UI. Masking and the audit are in `test_vendors.py` |
| Invitation to connect a chat app on Today and the account menu (`screens`) | No chat-app mention in `pages/Today.tsx`, `pages/today/`, `app/AccountMenu.tsx` |
| "What we suggest" cards: tap to add, Add all, source quotes, sheet, picks, one-tap questions, folding (`seeker-what-we-found`) | web4 calls no `/api/setup/findings`, `/suggestions` or fill route. `onboarding/job/Resume.tsx` fills blank boxes from `profile-draft` instead (so web3's "nothing filled in unasked" is deliberately not true). "Nothing saved before the person confirms" still applies (test 8) |
| Links read from a résumé become suggested sources (`seeker-onboarding-more`) | Only `/api/candidate/sources` routes are called |
| Job-title rule and offering the profile headline (`seeker-want-polish`) | `isJobTitle`, `headline` in `app/gate`, `pages/onboarding`: nothing |
| Screenshot run (`shots`) | Compares nothing; the browser pass takes screenshots |
| Today asks for ten slim emails (`today-fast`, the number) | `Today.tsx` asks `limit=3, best, slim` |
| Tour of nine steps over seven screens, four for job seekers (`tour`, `seeker-tour`, the counts) | `tour/steps.ts`: six steps on menu items. Opening, closing and targets still apply |
| Parity with web2 (`check:parity`) | web2 and web3 are retired |

Not listed because I am not sure they are obsolete, so they stay gaps: the header search opening a
filtered list (web4 does it through the palette's Enter fallback); the old `/mailboxes` address
(`router.tsx` still redirects); text-size, contrast and "warm paper" checks (`check-tokens` guards
tokens, not rendered contrast); the rules-of-hooks lint and slow-load test (web4 is React too);
bounded review requests (`Review.tsx` and onboarding still read the whole queue).
