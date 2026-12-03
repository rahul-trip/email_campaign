---
type: reference
status: draft
owner: "@rahul-trip"
last_verified: 2026-12-03 (phase-6/job-seekers)
applies_to: Phase 6j
---

# Public job boards: Ashby, Greenhouse and Lever

| | |
|---|---|
| **Role** | A company's open roles, for job-seeker workspaces only |
| **Port** | `outbound/providers/ports.py::JobBoard` |
| **Adapter** | `outbound/providers/adapters/jobboards.py::JobBoards` |
| **Settings** | None: the feeds are public and need no key |
| **Price** | `job_boards:postings` 0 |
| **Cache** | 6 hours; *Check again* reads fresh, at most every 10 minutes |
| **Status** | The three feeds were called by hand on 2026-12-03 and answered. The adapter has not run live; its fixtures come from the vendors' documentation |

## Endpoints used

| System | Address |
|---|---|
| Ashby | `GET https://api.ashbyhq.com/posting-api/job-board/{board}` |
| Greenhouse | `GET https://boards-api.greenhouse.io/v1/boards/{board}/jobs` (and the `.eu.` host) |
| Lever | `GET https://api.lever.co/v0/postings/{board}?mode=json` (and the `.eu.` host) |

## Rules

- The board comes from a link on the company's own pages, or from a careers search result whose board name plausibly is this company's. It is never guessed (`outbound/domain/job_boards.py::find_board`).
- Only those hosts are called, and a redirect is an error. Only title, place, team, date and link are kept; the posting's text is not read.
- Without a board, roles come from the careers page, and only titles that really stand on the page are kept (`outbound/domain/job_roles.py::page_roles`).

## When it fails

The earlier list is kept and the company is not shown as having no roles. `open_roles_feed_failed` (WARNING) names the system.
