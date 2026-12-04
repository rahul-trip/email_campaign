---
type: reference
status: draft
owner: "@rahul-trip"
last_verified: 2026-12-04 (phase-6/hiring-sources)
applies_to: Phase 6j
---

# Public job boards: Ashby, Greenhouse, Lever, Workable and Keka

| | |
|---|---|
| **Role** | A company's open roles, for job-seeker workspaces only |
| **Port** | `outbound/providers/ports.py::JobBoard` |
| **Adapter** | `outbound/providers/adapters/jobboards.py::JobBoards` |
| **Settings** | None: the feeds are public and need no key |
| **Price** | `job_boards:postings` 0 |
| **Cache** | 6 hours; *Check again* reads fresh, at most every 10 minutes |
| **Status** | Ashby, Greenhouse and Lever called by hand on 2026-12-03; the adapter read Keka live on 2026-12-04 (three companies) and Workable's mapping was checked against a real response the same day. Workable throttles hard (429 after a few dozen requests from one address) |

## Endpoints used

| System | Address |
|---|---|
| Ashby | `GET https://api.ashbyhq.com/posting-api/job-board/{board}` |
| Greenhouse | `GET https://boards-api.greenhouse.io/v1/boards/{board}/jobs` (and the `.eu.` host) |
| Lever | `GET https://api.lever.co/v0/postings/{board}?mode=json` (and the `.eu.` host) |
| Workable | `GET https://apply.workable.com/api/v1/widget/accounts/{account}` (a page link `apply.workable.com/{account}`) |
| Keka | Three `GET`s on `https://{sub}.keka.com` only: `/careers/`, the career-portal document it names, then `/careers/api/embedjobs/default/active/{identifier}`. Undocumented: a change of shape makes the board fail (skipped), not the search |

## Rules

- The board comes from a link on the company's own pages, or from a careers search result whose board name plausibly is this company's (Ashby, Greenhouse and Lever only: a Workable or Keka board counts only from the company's own pages, because both have empty or look-alike accounts under well-known names). It is never guessed (`outbound/domain/job_boards.py::find_board`).
- Only those hosts are called, and a redirect is an error. Only title, place, team, date and link are kept (HTML entities unescaped for Workable and Keka); the posting's text is not read. Keka gives no remote flag, so remote is unknown unless the place says so.
- Without a board, roles come from the careers page, and only titles that really stand on the page are kept (`outbound/domain/job_roles.py::page_roles`).

## When it fails

The earlier list is kept and the company is not shown as having no roles. `open_roles_feed_failed` (WARNING) names the system.
