# Design references (Stitch project 15443564456104898467)

The screens the redesign is built from. They are the specification for layout, hierarchy, states
and wording; where a written brief and a screen disagree, look at the screen. Open a PNG with the
Read tool. (These are 1500 px wide copies; the Stitch project has the originals and the HTML.)

| File | Screen | Built in |
|---|---|---|
| 00-components-sheet | Tokens, type, buttons, inputs, pills, badges, cards, toasts, stepper, empty states | `src/ui/*` |
| 01-landing-job-search, 02-landing-customer-search | Landing pages | `app/Public.tsx`, `pages/public/*` |
| 03-sign-in-mode-preserved | Sign in | `app/SignIn.tsx` |
| 04-proof-page-public | Job seeker's public proof page | server-rendered (`outbound/api/proof_html.py`), not in web4 |
| 10-14 job-onboarding-1..5 | Job Search onboarding | `pages/onboarding/*` |
| 20-24 customer-onboarding-1..5 | Customer Search onboarding | `pages/onboarding/*` |
| 30-today-job-search, 31-today-customer-search, 32-today-job-search-mobile | Today | `pages/Today.tsx` |
| 40-review-job-search, 41-review-customer-search, 42-review-customer-search-mobile | To approve | `pages/Review.tsx`, `pages/review/*` |
| 50-accounts-list-filters-zero-results-undo | Accounts / Companies list | `pages/Records.tsx`, `pages/records/*` |
| 51-company-detail-job-search | Record detail | `pages/Record.tsx` |
| 60-settings-mailboxes | Settings (grouped, Mailboxes tab) | `pages/Settings.tsx`, `pages/settings/*` |
| 61-do-not-contact | Do not contact & privacy | `pages/Compliance.tsx` |
| 62-account-detail-cs (62b: weaker second copy) | Account detail, Customer Search (evidence & pipeline) | `pages/Record.tsx` |
| 63-companies-js-list | Companies list, Job Search (filters, saved views, bulk select) | `pages/Records.tsx`, `pages/records/*` |
| 64-searches | Searches (start, preview cost, live progress, past runs) | `pages/Searches.tsx` |
| 65-needs-you-cs, 66-needs-you-js | Needs you | `pages/NeedsYou.tsx` |
| 67-target-profile-js | Target profile, Job Search (edit criteria) | target profile / ICP brief page |
| 68-reports-cs-v1 | Reports, Customer Search (superseded by part 2 `part2/85-reports-cs`) | `pages/Reports.tsx` |
| 69-today-first-day-js, 6a-today-first-day-cs | Today on the first day, nothing ready yet | `pages/Today.tsx` |
| 6b-states-board | Loading, errors, engine stopped, low credits, read-only, offline | `src/ui/*` |
| 6c-admin-overview | Admin console overview (staff) | admin console |
| 6d-chat-apps | Settings, Chat apps (connect & activity) | `pages/settings/*` |
| 6e-review-js-mobile | To approve, Job Search (mobile) | `pages/Review.tsx`, `pages/review/*` |
| 6f-plan-credits-cs-v1 | Plan & credits, Customer Search (superseded by part 2 `part2/99-plan-credits-cs`) | `pages/settings/*` |

The screens whose IDs were lost to timeouts (62 to 6f) were found again and saved on 2026-12-07.
"Settings — grouped" (598bbe70321144809102cad2601e7ed9) is the same image as 60. Where part 2 has a
newer screen (85 Reports, 99 Plan & credits), build from part 2; 68 and 6f are kept for history.

## Assets

Every file in this folder is a web4 design asset (tag `web4`), separate from web3.
`manifest-all.json` is both parts in one list (part 1 `manifest.json` + part 2 `manifest-part2.json`, with `superseded` marked and `png_exists` checked). `manifest.json` lists each screen with its Stitch project, screen ID, PNG, HTML and the web4 page or
component it is the spec for (every part 1 screen now has its ID and PNG; superseded ones are marked). Part 1
(this project) is in it now; part 2 entries are appended to the same array.
`html/` holds Stitch's HTML export of each screen (same basename as its PNG). It is reference only
and must never be pasted into the app: its colours are Stitch's Material palette, not our tokens.
