# Phase 6j: job seekers

**Goal:** an engineer looking for a job can use the same engine as a seller: say who they are and what they want, get companies that fit, read a short note to the right person with a page that shows their work, approve it, and find it as a draft in their own mailbox. Sellers notice nothing.

**First users:** a handful of invited engineers, in India and Europe first. No payment and no open sign-up.

**Decisions:** [ADR 0047](../technical/adr/0047-one-app-two-kinds-of-workspace.md) (one app, two kinds of workspace) and [ADR 0048](../technical/adr/0048-public-proof-of-work-page.md) (the public page).

## Rules for this phase

1. **The existing system must not break.** Every existing test keeps passing. A seller's prompts are guarded by stored fingerprints; seller screens are compared with the previous build.
2. **Every job-seeker screen says three things:** what they get, where they are, and what to do now, from real data (`web3/src/ui/Guide.tsx`). No promised replies, interviews or time saved.
3. **The engine states only what the sources support.** A person's location comes only from the `location` field; achievements only from the confirmed profile.
4. **Only a person approves and publishes.** Nothing is sent by the engine.

## Steps

| Step | Delivers | Main places |
|---|---|---|
| S1 | `workspaces.kind`; the choice when a workspace is made; words by kind; the kind in the admin console | `services/workspaces.py`, `web3/src/app/Public.tsx`, `web3/src/lib/words.ts` |
| S2 | Four sources, at least two; the drafted profile a person confirms; six-step onboarding | `services/candidate.py`, `services/documents.py`, `providers/adapters/github.py`, `web3/src/pages/onboarding/seeker/` |
| S3 | Employers instead of buyers, hiring signals, a 50 to 125 word note, an opt-out-only footer, India's cities, only hiring companies from the Y Combinator directory | `prompts/seeker.py`, `stages/research/`, `stages/copy/`, `services/discovery.py` |
| S4 | The proof-of-work page: written with the note, edited in Review, public on approval, taken down at any time | `domain/proof_page.py`, `prompts/proof.py`, `services/public_pages.py`, `api/proof_html.py` |
| S5 | A short tour, Indian funding round-ups as a place to look, the release checks and the paperwork | `web3/src/tour/steps.ts`, `docs/` |
| S5b | A company's open roles from its public job board; shown on the company, in Notes ready and as a filter; used for the fit and the note | `domain/job_boards.py`, `domain/job_roles.py`, `services/open_roles.py`, `web3/src/components/OpenRoles.tsx` |
| S5c | Several GitHub accounts and websites, and other documents, with the two-of-four rule counted by kind; a redesigned page the person can edit for each company | `services/candidate.py`, `domain/proof_page.py`, `api/proof_html.py` |
| S6 | An outcome for each company: replied, interview, not hiring in my country, no; a filter and a count in Reports (chat apps later) | `db/repositories/outcomes_lead.py`, `web3/src/components/LeadOutcome.tsx` |
| S7 | Hacker News "Who is hiring" and a curated list of public job boards as hiring sources for job seekers. No Indian index: none checked offers a feed its terms let us read (decision 57). Size classes, US, Europe-wide and Remote choices (decision 58); Workable and Keka boards | `providers/adapters/hn_hiring.py`, `providers/adapters/hiring_boards.py`, `providers/data/hiring_boards.json` |
| S8 | A smoother onboarding from the walk-through review of 2026-12-04: a two-part profile tick, the search answers asked once, the draft kept, no search before a confirmed profile, true words without a mailbox, Today leads with what is ready (decision 59) | `web3/src/pages/onboarding/seeker/`, `web3/src/pages/SeekerToday.tsx`, `web3/src/pages/Review.tsx`, `services/settings.py` |
| S9 | Onboarding, second round: links from the résumé, the draft kept on the server, reasons for an empty search, a company box in setup, the step in the address (decision 60) | `services/documents.py`, `services/candidate.py`, `services/setup_draft.py`, `web3/src/pages/onboarding/seeker/` |

## Also changed on the way

Found while building, approved by the owner, and they touch sellers too:

- Text from the web that sat outside the "untrusted" markers in nine seller prompts is now inside them. No instruction changed.
- When a run or a lead fails on an unexpected error, the customer reads a plain sentence; the error itself is in the log. Reasons worded on purpose are unchanged.

## Gate

Anyone on the team can run it:

1. Staff create a job-seeker customer and grant AI credits.
2. The engineer adds a résumé and a GitHub name, corrects and confirms the profile, picks a starting point and starts a search, using only the browser.
3. At least ten notes are written with **live** services. The engineer would send eight of them with no edit or a small one, and every claim in them is true.
4. One note is approved: the draft is in a real mailbox, its link opens the page, and taking the page down makes the address stop working.
5. A seller workspace on the same server runs as before.

## What has not been checked

- Live services were used twice for one real profile (2026-12-03), on a local database: GitHub, Tavily, the model, finders and verifiers. No mailbox was connected and nothing was sent.
- The richer page, open roles and several accounts have run with fake vendors only.
- Gate steps 3 and 4: ten live notes, and a draft in a real mailbox whose link opens the page.

## Gate record

Not run yet.
