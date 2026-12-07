# Stitch generations in flight at hand-back (2026-12-07)

Project 13658747076910735734, design system assets/13506404391902959021, deviceType DESKTOP. All timed out on the
call; each usually appears in `list_screens` an hour or more later, under the title given here. Poll for the title
first; resend only if it never appears. Next free PNG number: 95.

| Sent (IST, approx.) | Entry | Stitch title | Model |
|---|---|---|---|
| ~19:15 | 13 (resend) | Accounts — more filters, views menu, credits column (CS, best) | GEMINI_3_8_FLASH (explicit) |
| ~19:25 | 13 (resend) | Accounts — filters, views menu, credits (CS) | default (no modelId) |
| ~19:30 | 18 | Jobs — open roles and Work at a Startup (JS) | default |
| ~19:33 | 19 | Plan & credits — admin and member views (CS) | default |
| ~19:35 | 20 | Onboarding — welcome and you're all set (both modes) | default |

Both entry-13 resends are DUPLICATES of the final ed0c3719f4db4074bc37880de765221b: when they appear, add them to
the manifest as superseded; do not reuse their prompts.

Known corrections for when the three new screens arrive (server facts):
- Jobs: there is no page-wide "Check again" (only per company: POST /companies/{id}/open-roles). The list comes from
  GET /api/roles (items with place, remote yes/no/unknown, published, url, closeness close/related, contact
  ready/searching/none, why; yc_jobs). The prompt's last paragraph about the primary button is muddled: the page's one
  primary should be "Review note" on a ready row, or none.
- Plan & credits: GET /api/usage gives plan_name, period_end, access, access_until, credits (monthly, granted,
  allowance, used_milli, remaining_milli), seats / mailboxes / active_campaigns as LIMITS (counts in use come from
  team and mailbox lists), breakdown; per-lead charges are in report credits (CostOut.lead_charges). Asking for more:
  POST /api/usage/request-credits {amount, note} (members too; works when access has ended).
- Onboarding: steps and words must match the existing onboarding screens 10-14 (JS) and 20-24 (CS).

## Entry 18 prompt (default model)

```
Desktop 1440 px, light theme, Outbound web app, Job Search workspace. Screen title: "Jobs — open roles and Work at a Startup (JS)".

SHELL exactly like "Company detail — Job Search extras" in this project: 3px teal strip at the top; left sidebar 290px warm paper: "Alex's job search" + chevron; Job Search badge as an OUTLINE pill (cream fill, teal border, small teal dot, dark text "Job Search"); menu Today, To approve (4), Needs you (amber 2), Companies, Jobs (selected: light fill, teal left bar), Searches, Target profile, Settings. Footer avatar "AR", "Alex Rivera", "alex.rivera@fernhill.example". Top bar: search "Search companies, people..." with ⌘K; chip "● Engine running · next search 14:00"; "640 credits"; bell; aubergine avatar "AR". No logo, no page footer.

PAGE: heading "Jobs", subline "Open roles at your companies, read from their job boards. Checked today 09:10." Segmented filter under it: "Close match · 12" (selected), "Related · 7", "All · 19".

List card of role rows (white, 1px warm border, 12px radius, rows divided by thin lines). Each row: role title (card-title) and company name; a line "place · remote word · posted date · from their job board"; a one-line grey reason; a contact state on the right; and an external link "Open the role ↗".
1) "Senior Platform Engineer" — Northwind Robotics — "Berlin · Remote OK · posted 5 Dec" — reason "Same line of work: platform engineering in Go" — contact state green check "Note ready" with tertiary "Review note".
2) "Staff Backend Engineer (Go)" — Kestrel Data — "Remote, EU · posted 3 Dec" — "Same line of work: backend services" — state blue working icon "Finding a contact".
3) "Engineering Manager, Infrastructure" — Halcyon Maps — "Amsterdam · On site · posted 28 Nov" — "Related: you have led a team of four" — state grey "No contact yet — apply on their page".
4) "Backend Engineer, Payments" — Quillon AI — "Remote · posted 1 Dec" — "Same line of work: Postgres-heavy services" — state "Finding a contact".
5) "Site Reliability Engineer" — Tidewater Health — "London · Hybrid · posted 30 Nov" — "Related: on-call and Kubernetes" — state "No contact yet — apply on their page".
Under the list: outline button "Show more" and grey "Showing 5 of 12".

Section below, card "More roles on Work at a Startup": text "These companies came from the Y Combinator directory and list their roles on YC's jobs board. Open a company's page there to see them." Three rows: "Lumen CLI", "Parcelwise", "Orbitdesk", each with a link "See roles on Work at a Startup ↗".

The page has ONE filled aubergine primary button only: a small "Check again" at the header right is OUTLINE; put the single primary as the first row's "Review note"? No: make "Review note" a tertiary text button and make the header's "Check again" the only filled aubergine button.

Inter, 5 sizes only, tabular numbers, status colour + icon + word. Invented data only.
```

## Entry 19 prompt (default model)

```
Desktop 1440 px, light theme, Outbound web app, Customer Search workspace. Screen title: "Plan & credits — admin and member views (CS)".

SHELL exactly like "Setup check — items with one fix each (CS)" in this project: 3px aubergine top strip; sidebar 290px warm paper: "Fernhill Analytics" + chevron, FILLED aubergine pill "Customer Search"; menu Today, To approve (6), Needs you (amber 3), Accounts, Searches, ICP brief, Settings (selected). Top bar: search with ⌘K, chip "● Engine running · next search 14:00", "1,820 credits", bell, avatar "AR". Page heading "Settings" with the settings sub-menu (WORKSPACE: Setup check, Sender profile, Mailboxes, Sending limits, Policies & privacy, Do not contact; TEAM: People & roles; BILLING: "Plan & credits" selected; DEVELOPER: Chat apps, Webhook, API tokens; YOUR ACCOUNT: Profile, Password & sessions).

CONTENT (admin view): header "Plan & credits", subline "Starter plan · renews 1 Jan".
Card "AI credits this month": big figure "1,820 left of 2,000" with a progress bar (180 used); lines "Plan: 2,000 a month" and "Extra granted: 0"; small table "Where they went": Research 96 · Finding people 41 · Writing 38 · Per-account charges 5; grey note "Credits renew on 1 Jan."
Card "Ask for more credits": number field "How many" with "1,000", text field "Note" with "Launching a second campaign next week", the ONE filled aubergine primary button "Send request", grey caption "The Outbound team reads every request. Members can ask too."
Card "Allowances" with three rows (label, value, small grey usage): "People in the workspace — up to 5 (3 now)", "Mailboxes — up to 3 (2 connected)", "Active campaigns — 1 at a time".
Card "Access": "Full access until 31 Jan 2027" with a green check.

On the right edge, a narrow side panel titled "What a member sees" (sunken background, small scale): the same credits card read-only, the same "Ask for more credits" form with an outline "Send request", allowances, no admin controls.

Inter, 5 sizes, tabular numbers. Cards #FBF9F4, 1px warm border, 12px radius. Exactly one filled primary button. Invented data only.
```

## Entry 20 prompt (default model)

```
Desktop 1440 px, light theme, Outbound web app. Screen title: "Onboarding — welcome and you're all set (both modes)". A states board with TWO frames side by side on a warm paper (#F7F4EE) canvas, each frame a full onboarding page at reduced scale (onboarding has no sidebar and no top bar: only a slim header with the workspace name and the mode badge, and a 3px mode strip on top). Small micro-label above each frame: "Welcome" and "You're all set".

FRAME 1 "Welcome" (Customer Search: 3px aubergine strip; header "Fernhill Analytics" + FILLED aubergine pill "Customer Search"):
Centred column 640px. Heading "Welcome to Outbound", subline "Five short steps, about ten minutes. Nothing is sent without you."
Numbered list of five steps, each with an icon, a title and one plain line:
1 "Your company" — "We read your website and suggest a profile."
2 "Who you want to reach" — "Job titles and the kind of company."
3 "How you sound" — "Your proof points, call to action and opt-outs."
4 "See a sample" — "One email written for a real-looking account, before anything runs."
5 "Your mailbox" — "Connect it now or when you approve your first draft."
Note under the list (grey): "You can leave and come back; your answers are kept."
The ONE filled aubergine button "Start" and a tertiary text button "I'll do this later".

FRAME 2 "You're all set" (Job Search: 3px teal strip; header "Alex's job search" + OUTLINE Job Search pill: cream fill, teal border, small teal dot, dark text):
Centred column. A calm check icon, heading "You're all set", subline "The engine starts looking for companies that match your search. Your first notes usually arrive within a day."
Card "What happens next" with three rows: "We find companies hiring for Senior Backend Engineer and Platform Engineer" · "We find who to write to and draft a short note" · "You approve each note before it is saved to your mailbox".
Card "While you wait" with three links: "Check your target profile", "Connect a mailbox", "Install the chat app (optional)".
The ONE filled aubergine button "Go to Today".

Under the board a grey line: "Both frames exist in both modes; words come from the mode dictionary (drafts/notes, accounts/companies)."

Inter, 5 sizes only. Cards #FBF9F4, 1px #DDD5C6, 12px radius. Invented data only.
```

Caution on entry 20: "Your first notes usually arrive within a day" and "I'll do this later" are not checked
against the server; verify (onboarding can be skipped? first-run timing?) before building.

## Update 2026-12-07 (Sonnet designer, second hand-back)

Done with GEMINI_3_8_FLASH: entry 20 (95, d0770ba4), 21 (96, 30ce1d34), 22 (97, f38d49b8). Next free PNG number: 98.

Owner decision: the default model counts as best. Do NOT resend anything. For 18 and 19, use whichever copy appears
first in `list_screens` and mark later copies superseded. Entry 20's unset-model copy (title "Onboarding — welcome and
you're all set (both modes)") is superseded by d0770ba4 when it appears.

Still in flight (all timed out on the call; poll by title, never resend):

| Sent (IST, approx.) | Entry | Stitch title | Model |
|---|---|---|---|
| ~19:30 | 18 | Jobs — open roles and Work at a Startup (JS) | default |
| ~19:38 | 18 | Jobs — open roles and Work at a Startup (JS, best) | GEMINI_3_8_FLASH (corrected prompt: no page-wide Check again; "Review note" on the ready row is the only primary) |
| ~19:33 | 19 | Plan & credits — admin and member views (CS) | default |
| ~19:38 | 19 | Plan & credits — admin and member views (CS, best) | GEMINI_3_8_FLASH (corrected: breakdown groups reached/researched/per-call, allowances as limits with counts) |
| ~19:45 | 23 | Admin — Plans, read-only for a platform admin | GEMINI_3_8_FLASH |

Entry 23 is one screen (Plans read-only). AI models needs no new design: platform admins may already edit models on the
server (KeyHolder = ADMIN_KEYS), so web4 only shows the existing AI models page to platform admins too.
If the default-model 18 copy wins, apply the Jobs corrections above as builder overrides.
