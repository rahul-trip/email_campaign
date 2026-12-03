---
type: reference
status: draft
owner: "@rahul-trip"
last_verified: 2026-12-04 (phase-6/hiring-sources)
applies_to: Phase 6j S7 (discovery for job seekers)
---

# Company job boards (a curated list)

| | |
|---|---|
| **Role** | A hiring source for job seekers: companies on a curated list whose public job board has engineering roles open now |
| **Port** | `LeadSource` (and the `JobBoard` port to read each board) |
| **Adapter** | `outbound/providers/adapters/hiring_boards.py::HiringBoards`, reading boards through `jobboards.py::JobBoards` |
| **List** | `outbound/providers/data/hiring_boards.json`: name, domain, vendor (`greenhouse`, `lever`, `ashby`), board, `eu` host, regions, remote, tags. Checked by hand with `uv run python -m scripts.check_hiring_boards` (`--write` drops boards that answer 404) |
| **Registry** | `build_company_sources`; always on, no key |
| **Planning** | Job seekers only (`SEEKER_SOURCES`) |
| **Price** | `hiring_boards:find` 0 |
| **Cache** | `find` in the ledger for 6 hours (`SOURCE_TTL`) |
| **Status** | The three feeds work (checked 2026-12-03); the list's boards were each checked live when added |

## Why a list

None of Greenhouse, Lever or Ashby publishes an index of boards, and a board is never guessed from a company's name (a guess can read another company's board, see [open roles](../lld/services.md)). So the boards come from a list kept in the repo, each found from the company's own careers page and checked live.

## How a search works

Rows whose regions suit the brief (or that hire remotely) and whose website is not already known are ranked by the brief's words in their name and tags. At most `MAX_BOARDS` (12) boards are read; a board that fails is skipped with a warning, not the search. A company is kept when a posting's title matches the brief's words or an engineering word. Its evidence: "N open engineering roles on their job board, e.g. …" (three titles at most). Only titles, places, teams, dates and links are read, never the posting text.

## Keeping the list true

Run the check script before a release that changes the list, and every few months: boards move and companies close. Add a company only from a link on its own careers page, never from a guess.
