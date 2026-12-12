---
type: reference
status: draft
owner: "@rahul-trip"
last_verified: 2026-12-04 (phase-6/hiring-sources)
applies_to: Phase 6j
---

# Public job boards: Ashby, Greenhouse, Lever, Workable, Keka and Workday

| | |
|---|---|
| **Role** | A company's open roles, for job-seeker workspaces only |
| **Port** | `outbound/providers/ports.py::JobBoard` |
| **Adapter** | `outbound/providers/adapters/jobboards.py::JobBoards` |
| **Settings** | None: the feeds are public and need no key |
| **Price** | `job_boards:postings` 0 |
| **Cache** | 6 hours; *Check again* reads fresh, at most every 10 minutes |
| **Status** | Ashby, Greenhouse and Lever called by hand on 2026-12-03; the adapter read Keka live on 2026-12-04 (three companies) and Workable's mapping was checked against a real response the same day. Workable throttles hard (429 after a few dozen requests from one address). Workday's career-site search was checked by hand on 2026-12-12 (Equinix, Mastercard); the adapter itself has only run against fixtures shaped like that answer |

## Endpoints used

| System | Address |
|---|---|
| Ashby | `GET https://api.ashbyhq.com/posting-api/job-board/{board}` |
| Greenhouse | `GET https://boards-api.greenhouse.io/v1/boards/{board}/jobs` (and the `.eu.` host) |
| Lever | `GET https://api.lever.co/v0/postings/{board}?mode=json` (and the `.eu.` host) |
| Workable | `GET https://apply.workable.com/api/v1/widget/accounts/{account}` (a page link `apply.workable.com/{account}`) |
| Keka | Three `GET`s on `https://{sub}.keka.com` only: `/careers/`, the career-portal document it names, then `/careers/api/embedjobs/default/active/{identifier}`. Undocumented: a change of shape makes the board fail (skipped), not the search |
| Workday | `POST https://{tenant}.wd{N}.myworkdayjobs.com/wday/cxs/{tenant}/{site}/jobs` with `{"appliedFacets":{},"limit":20,"offset":0,"searchText":"..."}`. Undocumented. The board is named by a link on the company's own pages (`{tenant}.wd{N}.myworkdayjobs.com/[locale/]{site}`) and stored as `tenant.wdN.site`; the posting link is the career site plus each job's `externalPath` |

### Workday: search, not the whole board

A Workday board can hold thousands of roles and throttles (429) quickly, so `JobBoards._workday` never pages a whole board. Each of the person's role titles (at most three, `domain/job_boards.py::workday_terms`, set on `BoardRef.terms` by research and by *Check again*) is sent as `searchText` and its first two pages of twenty are read; with no titles, the first three pages. At most six requests per company, duplicates by `externalPath` dropped; a later request that fails keeps what was read, a first one that fails is a failed board. Places are kept as Workday words them (`2 Locations` stays); the detail endpoint is not read. "Posted N Days Ago" becomes a date; "30+ Days Ago" is no date. Web-search hits on a Workday host stay link-only (`job_boards.link_only_host`): only a board the company's own pages name is read.

## The company's own careers page

When no board is found, the titles the model reads off the careers page are kept only if the page's text has them. Each is linked to its own posting by `outbound/domain/job_roles.py::posting_link`, from the links on the pages read. Some sites (for example ones built with Framer) draw their job cards so that the page reader keeps the titles but loses the links. Up to two careers pages (`MAX_CAREERS_PAGES`) are then read directly by `outbound/providers/adapters/jobboards.py::JobBoards.careers_links`:

- free, and metered as `job_boards:careers_links` (cached like the feeds);
- the host comes from research, so it is treated as untrusted: https on port 443 only, every resolved address public (`netguard.public_address`), the connection pinned to the checked address, at most two redirects and only on the same registrable domain, at most 2 MB;
- a page that cannot be read leaves the careers page as the role's link.

*Check again* on a company with no board re-links the stored roles the same way (`outbound/services/open_roles.py::OpenRoles._relink`).

## Rules

- The board comes only from a link on the company's own pages, else the curated list's row for its domain. A search result, or the board discovery saw a role on, is never attached: a namesake's board looks the same (a company's website is often found by name alone).
- Only those hosts are called, and a redirect is an error. Only title, place, team, date and link are kept (HTML entities unescaped for Workable and Keka); the posting's text is not read. Keka gives no remote flag, so remote is unknown unless the place says so.
- Workday's cache key includes the search words, so a changed profile asks again.
- Without a board, roles come from the careers page, and only titles that really stand on the page are kept (`outbound/domain/job_roles.py::page_roles`).

## When it fails

The earlier list is kept and the company is not shown as having no roles. `open_roles_feed_failed` (WARNING) names the system.

## Sites that are linked, never read

`outbound/domain/job_boards.py::link_only_host` names them. `outbound/providers/adapters/jobboards.py::JobBoards` refuses them, also after a redirect, and `outbound/providers/adapters/tavily.py::TavilySearch` leaves them out of extraction. Their openings come from search hits alone, for employers in `outbound/providers/data/career_hosts.json` ([ADR 0054](../adr/0054-blocked-job-sites-are-linked-to-never-read.md)). Cached search results are per workspace, so Tavily's rule about sharing them across customers does not apply today.
