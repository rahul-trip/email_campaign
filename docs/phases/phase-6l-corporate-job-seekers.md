# Phase 6l: corporate job seekers

Manual test flows: [corporate seeker test flows](../technical/quality/corporate-seeker-test-flows.md).

**Status:** steps 1 to 5 built, merged (PR #188) and deployed 2026-12-08, with the gaps under *Open*. Not checked with live keys. Step 6 (the live gate) not run.

**Goal:** a Job Search workspace also works for an Indian corporate employee, not only for engineers. First persona: a Total Rewards manager in Delhi NCR. HR and Total Rewards, HR operations, process excellence and training roles are searched together, with the smallest UI change. [ADR 0053](../technical/adr/0053-role-families-decide-a-job-seekers-voice.md), PLAN decision 86.

**Rules:** no third workspace kind ([ADR 0047](../technical/adr/0047-one-app-two-kinds-of-workspace.md)); a seller's output and an engineer's output do not change. Estimate: 4 to 6 engineer-weeks.

## Part A: steps

| Step | What |
|---|---|
| 1 | Engineer prompt golden; stored `track` and `family`; corporate role families, matching, ranking and a hirer matrix (`outbound/domain/track.py::assign_track`, `outbound/domain/role_families.py::HIRERS`) |
| 2 | **Don't contact** (the employer's group, proposed and then confirmed by the person) and **Keep private** (employer terms, scrubbed from prompt inputs and checked in outputs); LinkedIn first on catch-all domains |
| 3 | web4: role, people and research-question lists by track; Delhi NCR and Indian metros; the two lists in setup and Settings; wording; optional **Find address again** |
| 4 | Corporate prompts beside the engineer ones (`outbound/prompts/seeker_corporate.py`), chosen by track (`outbound/prompts/tracks.py::seeker_for`). The note's voice follows the family of the lead's best-matching open role, else of the seeker's own roles (`seeker_corporate.py::voice_family`) |
| 5 | Discovery by track: searches and boards that suit corporate roles |
| 6 | Live gate |

### Step 5: where roles come from

No Workday or SmartRecruiters adapter is built. Checked 2026-12-08:

- some `*.myworkdayjobs.com` hosts answer 429 to `robots.txt`;
- `api.smartrecruiters.com/robots.txt` disallows every agent but LinkedInBot;
- the workday.com site terms forbid robots and extraction. Whether they reach employers' career sites is unclear and needs a lawyer.

Roles come from web search and the job boards already permitted. TheirStack (itself a scraper) and Adzuna (needs a written commercial licence) are untested options for later. Process, operations and training roles at outsourcing and consulting firms are kept.

### Openings on sites we may not read

Built, not released ([ADR 0054](../technical/adr/0054-blocked-job-sites-are-linked-to-never-read.md), PLAN decision 87).

- Corporate searches also ask about Workday, SmartRecruiters, Oracle HR cloud, Darwinbox, Zoho Recruit, PeopleStrong, and the Wipro, HCLTech and EY career sites (`outbound/providers/adapters/role_search.py::queries`). `outbound/domain/job_boards.py::link_only_host` also covers SuccessFactors hosts.
- Nothing there is requested. The role is the hit's title and link, source `search_link`, shown as *found by search*.
- Only employers in `outbound/providers/data/career_hosts.json` count. Check their websites by hand: `uv run python -m scripts.check_career_hosts`.
- Engineering searches drop hits on these hosts.

### Backup search and legal groups

Built, not released (PLAN decision 87).

- [Mojeek](../technical/integrations/mojeek.md) backs up role search (`outbound/providers/adapters/role_search.py::RoleSearch._hits`) when its key is set. Business plan or higher.
- [GLEIF](../technical/integrations/gleif.md) adds the current employer's legal group to **Don't contact**, unticked (`outbound/services/setup_draft.py::_add_registered`).

### LinkedIn first (corporate track only)

On a catch-all domain nothing is resolved by itself. A lead with a LinkedIn message belongs in **LinkedIn ready**, not Failed. **Find address again** is optional and on demand. Finders and the verifier still run, so other domains get emails as before. Assumption to confirm: this means catch-all domains, not every corporate lead.

## Shipped since the first release (2026-12-09, PRs #190-#197 and the docs batch)

- The note's voice follows the open role's family (`outbound/prompts/seeker_corporate.py`); a lead run again with nothing that shapes the note changed keeps its draft (`outbound/stages/copy/stage.py::writer_fingerprint`, `WRITER_FINGERPRINT_VERSION`), except a note with a proof page or an asked-for rewrite.
- Review flags a note written before the profile changed (`profile_changed`, `outbound/services/review.py::_stale_checked`) and a note whose reading grade or opener still fails after every try (`check_unmet`, `outbound/stages/copy/graph.py`); a privacy-flagged note is rewritten straight from the copy step.
- The employer relation (current or former) the person picks is kept; the About text is checked against confirmed roles (`web4/src/pages/settings/profile/derive.ts::aboutFromRoles`); the field of work is filled from the latest title; a refused field is named with its limit.
- web4 shows the server's quick answers (years, kind of company, what to avoid) as chips and a Thinking line on drafts (`web4/src/lib/quick.ts::quickAnswers`).
- Onboarding step 4 says the search is real, points at Skip after 12 seconds, and phase popups fit a phone; the bell counts only notes still waiting (`outbound/services/activity_notices.py`).
- `scripts/check_corporate_groups.py` checks the employer-group domains.
- Stored drafts get the same lints as new ones; a draft from an older writer version is flagged and can be rewritten (`outbound/stages/copy/stage.py::WRITER_FINGERPRINT_VERSION`). A note that is too short (`too_short`) blocks approval, and a cut must keep the note whole. Approve says why it is off, and `POST /api/review/{id}/check` re-checks edited text.
- A rewrite mends what code can first and asks the critic once, never on a draft that still fails ([stage-copy](../technical/lld/stage-copy.md), "LLM calls per note"). `GET /api/setup/quick-answers` gives the chips with no kept draft.
- Job Search pages carry their own names (Your desk, Network, Your call, and the rest); phone list sheets, tooltips, the logo mark and the mailbox chip are shared with sellers ([web-frontend](../technical/lld/web-frontend.md)). **Set up again** reopens the five steps with answers kept.

## Open

- No Workday or SmartRecruiters adapter (the `robots.txt` and terms checks above). **Owner decision 2026-12-09: out of scope.**
- The employer-group domains (`outbound/providers/data/corporate_groups.json`) were checked on 2026-12-09 with `scripts/check_corporate_groups.py` (DNS A/MX and one home-page GET of the employer's own site, never a job site): all 72 resolve; 11 big-company sites refuse automated page reads (DNS-verified only). A domain with no DNS answer moves, with `--write`, to the group's `unverified` list, which is kept for the record and never proposed. Re-run by hand now and then.
- Production has not been checked for companies saved as `bank.in` before it became a suffix. **Owner decision 2026-12-09: out of scope.**
- Salary floor stays optional (owner decision 2026-12-09).
- Bug 11 (owner to check): a vendor key answers `ProviderAuthError` and another hits its cap in the email waterfall; find which in the admin Vendors page.
- Bug 30: the Settings page overflows on a phone; the fix waits on branch `phase-6/settings-overflow`.
- Bug 1: a former employer reads "current" again after a reload; the fix waits on branch `phase-6/employer-label`.
- Review speed: waits on branch `phase-6/review-speed`.
- Queued: a PWA (a service worker is not built, [R-93](../technical/tech-debt-and-risks.md)), a proof page for sellers, and a seller-side UI pass (names, Today, onboarding, Review; a seller's prompts and screens stay as they are until then).
- No Postgres test run.
- The live gate.

## Owner's to-do

- [ ] Apply to the SmartRecruiters Marketplace and to its job aggregators.
- [ ] Ask a lawyer:
  - do the Workday site terms override what an employer site's `robots.txt` and sitemaps allow;
  - may we show Greenhouse, Lever and Ashby postings commercially;
  - what DPDP and GDPR require for hiring-leader contacts, before 13 May 2027;
  - what copyright limits apply to caching search snippets.
- [ ] Later: ask employers for their own job feeds.
- [ ] Open a Mojeek Business account.

## Gate

Not run. One real résumé of the persona, live keys, no mailbox ([live testing](../technical/quality/live-testing.md)):

- [ ] the employer's group is proposed as **Don't contact**;
- [ ] no private term appears in any search, note or page;
- [ ] at least 15 relevant leads across HR and Total Rewards, HR operations, process excellence and training, in Delhi NCR or remote India (Total Rewards alone is likely single digits);
- [ ] contacts are HR or Total Rewards leaders;
- [ ] 8 of 10 notes acceptable;
- [ ] seller and engineer goldens unchanged.

Not in Part A: separate fit scores for a main and a second line of work, any change to the catch-all resolver, Exa or the email waterfall order, an Oracle adapter.

## Part B: roadmap

| Step | What |
|---|---|
| B1 | A `company_boards` table; detect an applicant system from a domain; grow to 500+ |
| B2 | Further applicant systems (Oracle, SuccessFactors, Darwinbox, Zoho and others) only where `robots.txt` and terms allow; dedupe; a JobPosting fallback |
| B3 | Free registries: SEC EDGAR, NSE, SEBI DRHP, OpenFIGI |
| B4 | Group expansion through GLEIF and SEC Exhibit 21 |
| B5 | Trigger discovery: 8-K, S-1 and DRHP filings, new India centres |
| B6 | Move Exa off `/findSimilar` if its deprecation is confirmed |
| B7 | Two contacts per large company |
| B8 | Manual follow-up drafts |
| B9 | Finance, supply chain and commercial families; a second persona's tests; fit scores per track |
| B10 | DPDP (13 May 2027): provenance, erasure, an India preset; legal review |
| B11 | Cost: cheaper models for screening; true LinkedIn first |
