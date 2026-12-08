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

## The company's own careers page

When no board is found, the titles the model reads off the careers page are kept only if the page's text has them. Each is linked to its own posting by `outbound/domain/job_roles.py::posting_link`, from the links on the pages read. Some sites (for example ones built with Framer) draw their job cards so that the page reader keeps the titles but loses the links. Up to two careers pages (`MAX_CAREERS_PAGES`) are then read directly by `outbound/providers/adapters/jobboards.py::JobBoards.careers_links`:

- free, and metered as `job_boards:careers_links` (cached like the feeds);
- the host comes from research, so it is treated as untrusted: https on port 443 only, every resolved address public (`netguard.public_address`), the connection pinned to the checked address, at most two redirects and only on the same registrable domain, at most 2 MB;
- a page that cannot be read leaves the careers page as the role's link.

*Check again* on a company with no board re-links the stored roles the same way (`outbound/services/open_roles.py::OpenRoles._relink`).

## Rules

- The board comes only from a link on the company's own pages, else the curated list's row for its domain. A search result, or the board discovery saw a role on, is never attached: a namesake's board looks the same (a company's website is often found by name alone).
- Only those hosts are called, and a redirect is an error. Only title, place, team, date and link are kept (HTML entities unescaped for Workable and Keka); the posting's text is not read. Keka gives no remote flag, so remote is unknown unless the place says so.
- Without a board, roles come from the careers page, and only titles that really stand on the page are kept (`outbound/domain/job_roles.py::page_roles`).

## When it fails

The earlier list is kept and the company is not shown as having no roles. `open_roles_feed_failed` (WARNING) names the system.

## Sites that are linked, never read

`outbound/domain/job_boards.py::link_only_host` names them. `outbound/providers/adapters/jobboards.py::JobBoards` refuses them, also after a redirect, and `outbound/providers/adapters/tavily.py::TavilySearch` leaves them out of extraction. Their openings come from search hits alone, for employers in `outbound/providers/data/career_hosts.json` ([ADR 0054](../adr/0054-blocked-job-sites-are-linked-to-never-read.md)). Cached search results are per workspace, so Tavily's rule about sharing them across customers does not apply today.
