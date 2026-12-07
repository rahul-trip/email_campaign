# Feature-parity audit: catalogue areas 6-10 (people, writing, review, sending, outcomes)

Read-only audit of web4 against `docs/design/ui-inventory/catalogue.md`, 2026-12-07. S = Customer Search (seller), J = Job Search.

## Cross-cutting
- No menu entry reaches `/linkedin`, `/triage` or `/reports` (only `router.tsx`; LinkedIn only via "Use LinkedIn path" on failed leads).
- `pages/Record.tsx` carries much less than web3 `LeadDetail`: no proof page, LinkedIn messages list, plan, outcome, Shared directory card, per-call vendor/model list, skip-the-check.
- Text that points to controls that do not exist: `Compliance.tsx` ("press Take it down"), `review/ProofPane.tsx::EditPage` ("edited on the company's page"), `Reports.tsx::Outcomes` links `/leads?outcome=` but `records/query.ts::listQuery` ignores `outcome`.

## MISSING or PARTIAL, most important first
1. Proof page (J): no full editor (projects, links, roles, part types; `GET /proof-page/choices`, `PUT /companies/{id}/proof-page`), no revert to engine version, no withdraw (`POST .../proof-page/withdraw`), no views, preview is text only.
2. Contacts cannot be corrected: edit (`PATCH /contacts/{id}`, "Save and retry the email step"), Doesn't work here (`not-here`), Check who works here (`check-people`), Remove (`DELETE /contacts/{id}`), Write to this person instead (`change-recipient`), Find/remove LinkedIn (`find-linkedin`, PATCH linkedin_url ""), consent for an existing person (`consents`).
3. No suppress of contact/company or delete company from the lead page.
4. Your plan for a lead (`PUT /companies/{id}/plan`), Plans due on Today, plan filter/chip.
5. Outcome cannot be set (`PUT /companies/{id}/outcome`), leads outcome filter/chip missing.
6. LinkedIn ready, Triage and Reports unreachable from the menu.
7. Skip the check / Check it again (`POST/DELETE /contact-emails/{id}/skip-verification`).
8. J approval: web4 requires a mailbox (web3 let notes wait), no "see the page first" gate, no Put the address back / Take it out.
9. Shared directory card (`GET /companies/{id}/directory`), report wrong detail (`/directory/report`), per-lead skip (`PUT /directory/skip`).
10. Transparency: per-call vendor/model list for a lead (`/waterfall` only summed; `/journey` unused); "Your values kept" engine alternatives hidden (`records/activity.ts` drops `field_changed` with `applied === false`); Review draft history and word diff.
11. Bulk: Find more people for many leads (`POST /companies/find-people`), Release all LinkedIn holds (`POST /companies/release-holds`).
12. Signer per mailbox (`PUT /mailboxes/{id}/sender`); per-mailbox signers shown as the profile signature (misleading).
13. Smaller: Approve on Today cards (S), "Start now" to save approved drafts, reviewed-today count/streak (`/reports/daily`), full writing-checks list.

Present and correct: find/rank people, confirm, add a person (with consent), find more people (one lead), address badges, find email again (person, lead, bulk), address settings, first draft, writing settings, footer, LinkedIn page itself, ask for changes, write again, reject, acknowledge warnings, auto-approve cold, all mailbox connect/manage/DNS, automatic sending/sync/opt-outs (no screen needed).
