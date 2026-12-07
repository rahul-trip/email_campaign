# web4 inventory check

Checked on 2026-12-07 by reading code only: `docs/design/ui-inventory/*.md` against `web4/src`, with `web3/src` used to understand a line. The earlier audit's verdicts were not used. The working tree was being changed while this was written (`records/Danger.tsx`, `finding/StartSearch.tsx`), so re-check a row before fixing it. `pages/` paths in the tables are often written without the `pages/` prefix.

## Summary

| Measure | Count |
|---|---|
| Items checked | about 3,400 list entries and table rows in the six UI files (a to f), including headings of tables and the inventory's own remarks, so the number of distinct elements is lower. g, h and i were checked only in part (see the last section) |
| Present | not tallied item by item |
| Changed on purpose | not tallied item by item; main examples below |
| DROPPED (table rows) | **121**: 10 high, 41 medium, 70 low |

Some rows group closely related elements, so the number of single elements dropped is higher than 121.

Server routes the old app called and web4 does not (found by comparing every `client.METHOD` call): exactly these eight.

| Route | Effect | Row |
|---|---|---|
| `POST /api/admin/vendors/{vendor}/reveal` | no key reveal | M39 |
| `POST /api/companies/find-people` | no bulk find | M2 |
| `DELETE /api/companies/{company_id}/policy-skip` | a skipped rule cannot be restored | H5 |
| `GET /api/companies/{company_id}/waterfall` | replaced by the journey's calls | owner list |
| `POST /api/contacts/{contact_id}/suppress` | no per-person suppress | H4 |
| `GET /api/runs/{run_id}/screening` | no reason for an empty search | M29 |
| `GET /api/setup/regions-for` | went with the suggestion screen | owner list |
| `GET /api/setup/suggestions` | went with the suggestion screen | owner list |

Changed on purpose, not counted as dropped: renamed pages and menu; the Accounts table's columns; no journey page, suggestion cards, swipe rows or "Expand all"; the new Today layout and first day; approve from Today removed; redesigned figures and campaign card; tabs instead of the stage ribbon; new banners and engine chip; new onboarding flows; a six-step tour; theme switch in the account menu; "sign out others" under Security; follow-up days; new Audit categories and Vendor groups.

## Dropped: high

| # | Inventory (file:line) | What it was | Where it should be in web4 | Impact | Size |
|---|---|---|---|---|---|
| H1 | c-leads:15,132,231; a-shell:220; b-daily:67,214,222,505,593,639 | Company logos (site icon from DuckDuckGo with initials fallback, `web3/src/ui/lead.tsx::LeadIcon`). Nothing equivalent anywhere | Today cards, Review queue and header, Records table, Record header, LinkedIn, Triage, Jobs, Palette | high | M |
| H2 | b-daily:223 | Seller's To approve never shows the recipient's email address (only job mode prints it) | pages/review/Panel.tsx header | high | S |
| H3 | c-leads:473 | Company page People card shows a status pill but not the email address | pages/records/People.tsx (Person, AddressPill) | high | S |
| H4 | c-leads:490,528 | Per-person Suppress / Do not contact; `POST /api/contacts/{id}/suppress` is not called | People.tsx, More menu | high | S |
| H5 | c-leads:651 | A skipped country rule is invisible (`policy_skip_from` unused) and cannot be put back; `DELETE .../policy-skip` is not called | pages/Record.tsx | high | S |
| H6 | b-daily:295,299 | "See the page first" shows only headline, noticed, looking for, project title and text, ask. Figures, tech, public record, roles, links, facts, metrics and name are missing, yet approving publishes them. Also affects onboarding Preview and JobMailbox. The full component is `pages/proof/Preview.tsx::PagePreview` | pages/review/ProofPane.tsx::PagePreview | high | S |
| H7 | e-onboarding:167,600 | Truth confirmation gone ("By confirming you say these statements are true"; "Everything here is true"), while saving still confirms the profile | onboarding customer/Company.tsx, customer/Proof.tsx, job/Proof.tsx | high | S |
| H8 | b-daily:267; c-leads:414 | Research talking points (`research.hooks`) shown nowhere; To approve also lost "What research found" (answers and summary) | pages/review/Panel.tsx, pages/records/Research.tsx | high | M |
| H9 | e-onboarding:577; d-engine:387 | Job Search "job titles to write to": onboarding has no input (fixed default), and Target profile labels `target_titles` as "Roles: the job titles you want", the wrong meaning | onboarding/job/Roles.tsx, pages/Brief.tsx | high | S |
| H10 | f-admin:288 | Staff cannot stop automatic work for a customer; the confirm only ever sends `running: true` | admin/Customer.tsx::EngineConfirm | high | S |

## Dropped: medium

| # | Inventory (file:line) | What it was | Where it should be in web4 | Impact | Size |
|---|---|---|---|---|---|
| M1 | b-daily:203; c-leads:17,312; d-engine:69,90,192 | "Start now" (a manual run over what was added, approved or released) is gone everywhere; no `mode: "manual"` is posted, so every start also discovers. The mode choice is gone too | Review empty state, Targets, Record, finding/StartSearch.tsx | medium | M |
| M2 | c-leads:88,146 | Bulk "Find more people" from the list (`POST /api/companies/find-people` not called) | pages/Records.tsx | medium | M |
| M3 | c-leads:553,563 | Find people: no own-role input, no Co-founder or Engineering Manager chips, no result list (only "Search finished.") | People.tsx::FindMore | medium | S |
| M4 | c-leads:467 | No "the email or note is to this person" marker | People.tsx | medium | S |
| M5 | c-leads:471,492 | Placement note never shown; people who work elsewhere are only counted, not listed or restorable | People.tsx | medium | S |
| M6 | c-leads:330 | Company page has no Release for country_unknown without a suggestion, consent or entity holds, or catch_all_unverified; no "Resume at" for needs_operator | pages/Record.tsx | medium | S |
| M7 | c-leads:318 | "This country's rule blocks contact" notice gone; it reads as a low score ("below your minimum") | Record.tsx, records/Score.tsx | medium | S |
| M8 | c-leads:653 | Skip country rule not offered on the company page (only on held cards in Needs you) | Record.tsx | medium | S |
| M9 | c-leads:675 | Research notes ("Notes", "Also known") not shown; `lead.data.notes` unused | Record.tsx | medium | S |
| M10 | c-leads:685,692 | Suppress and delete results not shown, including drafts that could not be removed from the mailbox | records/Danger.tsx | medium | S |
| M11 | c-leads:690 | Delete lost "Also never contact {domain}" (`also_suppress_domain`) | records/Danger.tsx | medium | S |
| M12 | c-leads:428,433 | Open roles card: no "N match you" and no per-role match mark | records/JobExtras.tsx | medium | S |
| M13 | b-daily:640 | Jobs rows lack the Close match / Related badge | jobs/RoleRow.tsx | medium | S |
| M14 | c-leads:640 | Activity lost who did it and the reasons; unknown event types show the bare type and are hidden as small steps | records/activity.ts | medium | M |
| M15 | c-leads:417 | Market news (`research.triggers`) not shown | records/Research.tsx | medium | S |
| M16 | b-daily:214 | Review queue has no "Flagged" mark | review/Queue.tsx | medium | S |
| M17 | b-daily:268 | Checks list (15 rules) and the country, company type and rule facts are gone | review/Panel.tsx | medium | M |
| M18 | b-daily:283 | Proof panel on Review: no copy button or live link for the page address | review/ProofPane.tsx | medium | S |
| M19 | b-daily:527 | LinkedIn: no "Unconfirmed: check they work here" or "No longer here" | linkedin/Reader.tsx, Draft.tsx | medium | S |
| M20 | b-daily:516 | LinkedIn: company research (what they do, worth mentioning, news) gone; only "Why it fits" | linkedin/Reader.tsx | medium | M |
| M21 | b-daily:384 | Needs you has no search, filters or sort | pages/NeedsYou.tsx | medium | M |
| M22 | b-daily:410,416 | Failed cards lack the next automatic retry time and "Try x of y" | needsyou/OtherRows.tsx | medium | S |
| M23 | a-shell:79; b-daily:89 | Menu badge and Today's Needs you card omit websites to confirm and credit waits | lib/usage.ts::useCounts, today/NeedsYouCard.tsx | medium | S |
| M24 | a-shell:207 | `hot_lead` notification opens /triage, not the company (the data has `company_id`) | lib/notices.ts | medium | S |
| M25 | a-shell:52 | "Skip to content" link gone | app/Shell.tsx | medium | S |
| M26 | a-shell:183,270 | Chat apps suggestion on Today gone; members have no in-app link to /help/chat-apps | pages/Today.tsx, app/AccountMenu.tsx | medium | S |
| M27 | d-engine:53 | Add one has a single field, so website, email and name cannot be given together | pages/Targets.tsx | medium | S |
| M28 | d-engine:283,287 | Search detail: candidate source links, "Lead now: status, fit" and the "Where it looked" page links gone | pages/Search.tsx | medium | S |
| M29 | i-api (run screening route) | Why a job seeker's search found nothing is shown nowhere (`GET /api/runs/{id}/screening` not called) | onboarding/Preview.tsx, pages/Search.tsx | medium | S |
| M30 | e-onboarding:36 | Onboarding has no admins-only state for members | onboarding flows | medium | S |
| M31 | e-onboarding:190 | Seller onboarding has no legal fields, yet `resumeStep` waits on "legal" at step 3 when country rules are on | pages/onboarding/customer | medium | M |
| M32 | e-onboarding:268 | Seller onboarding lost "I have my own list" | onboarding/Preview.tsx | medium | S |
| M33 | e-onboarding:423-442 | Job onboarding: no LinkedIn PDF, no other documents, no second GitHub account or website | onboarding/job/Resume.tsx | medium | M |
| M34 | d-engine:679-684 | Job profile settings lack "Where you want to work", "Your field", the one-sentence work wanted and "Strengths" | settings/Profile.tsx | medium | S |
| M35 | d-engine:681 | A job seeker cannot enter a postal address even with country rules on, though the setup list asks for it | settings/Profile.tsx | medium | S |
| M36 | d-engine:696 | Settings sources: no LinkedIn address input | settings/profile/Sources.tsx | medium | S |
| M37 | f-admin:31 | Admin console lost the notification bell | admin/AdminApp.tsx | medium | S |
| M38 | f-admin:289 | Admin "Pause all runs" gone | admin/Customer.tsx | medium | S |
| M39 | f-admin:794,866 | Vendor key Reveal gone (`POST .../reveal` not called) | admin/Vendors.tsx | medium | S |
| M40 | f-admin:370 | Customer overrides other than monthly credits cannot be seen or undone | admin/Customer.tsx::CreditsCard | medium | S |
| M41 | f-admin:108 | Admin Overview "Writing quality" card gone (`o.writing` unused) | admin/Overview.tsx | medium | S |

## Dropped: low

| # | Inventory (file:line) | What it was | Where it should be in web4 | Impact | Size |
|---|---|---|---|---|---|
| L1 | a-shell:347,353 | Sign in: no show-password eye, no "Ask for an invitation" link, no email autofocus | app/SignIn.tsx | low | S |
| L2 | a-shell:121 | Credits are not a link, no renew date, hidden below xl | app/Shell.tsx | low | S |
| L3 | a-shell:133 | Engine chip has no "time ago" and is hidden on phones | app/Shell.tsx | low | S |
| L4 | a-shell:146 | Only two banners show; the others are silently hidden | app/Banner.tsx | low | S |
| L5 | a-shell:169 | Workspace switcher lacks the role and "view only" | app/Switcher.tsx | low | S |
| L6 | a-shell:221 | Palette lacks "Show every X matching" and the Do not contact page | app/Palette.tsx | low | S |
| L7 | b-daily:67,153 | Hot marker and Flagged chip on Today cards | pages/today | low | S |
| L8 | b-daily:75,189 | Review streak and best day | pages/Today.tsx, pages/Review.tsx | low | S |
| L9 | b-daily:88 | Screened-out counts and bucket links | pages/Today.tsx | low | S |
| L10 | b-daily:152 | Job "No mailbox yet" line | pages/Today.tsx | low | S |
| L11 | b-daily:84 | Week change and sparkline | today/Numbers.tsx | low | S |
| L12 | b-daily:224 | Provenance line | review/Panel.tsx | low | S |
| L13 | b-daily:230 | Date of the news the email opens with, and the "no dated news" line | review/Panel.tsx | low | S |
| L14 | b-daily:505 | LinkedIn queue: hot flame, "no email", country | linkedin queue | low | S |
| L15 | b-daily:485-493 | LinkedIn filters: "Has email" chip, fit thresholds other than 70, sort direction | pages/LinkedIn.tsx | low | S |
| L16 | b-daily:475 | LinkedIn previous and next buttons | linkedin/Reader.tsx | low | S |
| L17 | b-daily:593-595 | Triage rows: rank, address state, waiting chips | pages/Triage.tsx | low | S |
| L18 | b-daily:626,645 | Jobs: "at N companies" count; profile link in the empty state | pages/Jobs.tsx | low | S |
| L19 | c-leads:14 | Records: hot marker | records/Table.tsx | low | S |
| L20 | c-leads:133 | Records: failed-error line | records/Table.tsx | low | S |
| L21 | c-leads:113-114,128 | Records: sort by country, source, priority, and sort direction | pages/Records.tsx | low | S |
| L22 | c-leads:119 | Records: fit filters 80 and 90 | pages/Records.tsx | low | S |
| L23 | c-leads:237,281 | Record: added date and source | pages/Record.tsx | low | S |
| L24 | c-leads:280,283 | Record: company type and "Set by you" | pages/Record.tsx | low | S |
| L25 | c-leads:333 | Evidence for the country suggestion | pages/Record.tsx | low | S |
| L26 | c-leads:409 | Criterion weight; the fit reason when criteria exist | records/Score.tsx | low | S |
| L27 | c-leads:460,475,478 | People: found by and checked by, "search queued", rank | People.tsx | low | S |
| L28 | c-leads:622-623 | Vendor calls: vendor, time and total | records (activity) | low | S |
| L29 | c-leads:445 | Message "edited n%" and sent state | pages/Record.tsx | low | S |
| L30 | c-leads:705,708 | Proof page: copy button and the caveat about view counts | records/JobExtras.tsx | low | S |
| L31 | c-leads:469,496 | Result messages for checking people and for Find LinkedIn | People.tsx | low | S |
| L32 | c-leads:290,304 | Plan "saved ... ago" | pages/Record.tsx | low | S |
| L33 | c-leads:573 | Add a person: name warning | People.tsx | low | S |
| L34 | b-daily:408-412 | Needs you cards: domain, country, plan, title, source, credits, "below minimum", Details | pages/needsyou | low | S |
| L35 | b-daily:401 | Needs you: retry all by step | pages/NeedsYou.tsx | low | S |
| L36 | b-daily:404 | Needs you: credit renew date | pages/NeedsYou.tsx | low | S |
| L37 | d-engine:154 | Searches: week tiles | pages/Searches.tsx | low | S |
| L38 | d-engine:178-181 | Searches list: counts and duration | pages/Searches.tsx | low | S |
| L39 | d-engine:149-153 | Live credits so far, and the "waiting for you" aside | pages/Searches.tsx | low | S |
| L40 | d-engine:210 | Budget-per-lead footnote | finding/StartSearch.tsx | low | S |
| L41 | d-engine:270,293 | Search detail: vendor totals row and the link explaining charges | pages/Search.tsx | low | S |
| L42 | d-engine:354 | Target profile "Suggest from my profile" | pages/Brief.tsx | low | S |
| L43 | d-engine:446 | Reports: catch-all share | pages/Reports.tsx | low | S |
| L44 | d-engine:459 | Reports: budget meter | pages/Reports.tsx | low | S |
| L45 | d-engine:610 | Setup check has no link to guided setup | settings (setup tab) | low | S |
| L46 | d-engine:654 | Footer preview | settings/Profile.tsx | low | S |
| L47 | d-engine:699 | Confirm before removing a source; "Try again" for a source read | settings/profile/Sources.tsx | low | S |
| L48 | d-engine:678 | Upload JSON file for the profile | settings/Profile.tsx | low | S |
| L49 | d-engine:716 | Note that OAuth is not set up, on Settings mailboxes | settings mailboxes | low | S |
| L50 | d-engine:819 | Team avatars | settings team | low | S |
| L51 | d-engine:857-858 | Webhook single and reply examples | settings integrations | low | S |
| L52 | a-shell:283 | Chat apps: Antigravity config and job-seeker sample questions | settings/ChatApps.tsx | low | S |
| L53 | b-daily:305 | Proof editor: "Yours" chip on edited parts | pages/ProofEditor.tsx | low | S |
| L54 | b-daily:313 | Proof editor: "Where it can be checked" input on a record | proof/Parts.tsx | low | S |
| L55 | b-daily:320 | Proof editor: "Load the newer page" button | pages/ProofEditor.tsx | low | S |
| L56 | b-daily:328 | Proof editor: leave dialog (partly covered by the local draft) | pages/ProofEditor.tsx | low | S |
| L57 | b-daily:323 | Proof editor: undo after a removal | proof/Parts.tsx | low | S |
| L58 | e-onboarding:419 | "Add all found" links | onboarding/job/Resume.tsx | low | S |
| L59 | e-onboarding:583 | Notice period | onboarding/job | low | S |
| L60 | e-onboarding:585 | Chat assistant step | onboarding/job | low | S |
| L61 | e-onboarding:382 | Warning on leaving while saving | onboarding flows | low | S |
| L62 | e-onboarding:666 | Job gate examples | app/gate | low | S |
| L63 | e-onboarding:165 | Seller technologies field | onboarding/customer | low | S |
| L64 | a-shell:423 | Get started: workspace name and website inputs | pages/getstarted | low | S |
| L65 | f-admin:30 | Admin logo mark | admin/AdminApp.tsx | low | S |
| L66 | f-admin:135 | Admin "AI credits by vendor" card | admin/Overview.tsx | low | S |
| L67 | f-admin:89,94 | Admin waiting-for-credits tile and expiring count | admin/Overview.tsx | low | S |
| L68 | f-admin:196-206 | Customers list: used/total bar, cost, access end date, skips-directory | admin/Customers.tsx | low | S |
| L69 | f-admin:273 | Country rules pill on a customer | admin/Customer.tsx | low | S |
| L70 | f-admin:822 | Model's masked key | admin/Vendors.tsx | low | S |

## Worth asking the owner

1. **Reports, What to do next and LinkedIn messages are not in the menu** (they were in web3's). `app/nav.ts::MORE_PAGES` puts them only in the command palette; the phone's More list does not have them either. Reports has no link from any page. What to do next is linked only from a notification. LinkedIn is linked from Today, a company, Needs you and the table, but has no menu badge.
2. The contact's name and email status are no longer in the company table.
3. Without the journey page, "what happens next", credits per stage and how or by whom a company was added are no longer shown.
4. Today no longer says why automatic discovery is waiting.
5. The choice of run mode is gone (see M1).
6. Vendor key Reveal and "Pause all runs" look removed by the builder; no owner decision records it (M38, M39).
7. Onboarding's source quotes went with the suggestion screen (`setup/suggestions`, `setup/regions-for`).
8. The vendor waterfall is replaced by the journey's calls.
9. The AI credits per vendor table on Reports is now shown to staff only.
10. There is no Add button in the top bar.

## What could not be checked from code

- How anything looks, and the phone layout, in a browser. No build, test, server or browser was run.
- Behaviour that depends on real data or timing.
- Server behaviour, emails Outbound sends, the worker and the CLI (`h-auto.md`), and the server-rendered public proof page.
- Chat app tools (`g-chat.md`): mostly server side; sections 1 to 3 were read and the rest only searched.
- `i-api.md`: checked by comparing route calls, not row by row.
