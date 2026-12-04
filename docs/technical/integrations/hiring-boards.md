---
type: reference
status: draft
owner: "@rahul-trip"
last_verified: 2026-12-04 (phase-6/hiring-sources)
applies_to: Phase 6j S7 (discovery for job seekers)
---

# Company job boards (a curated list)

247 companies on 2026-12-04: 170 hiring engineers in India, 153 in the US, the rest in Europe; 64 start-ups, 112 scale-ups, 71 large companies. Each board's ownership was proven (a link from the company's site, the company's domain in its job ads, or the board page naming the company), never guessed.

| | |
|---|---|
| **Role** | A hiring source for job seekers (India, US, Europe): companies on a curated list whose public job board has engineering roles open now |
| **Port** | `LeadSource` (and the `JobBoard` port to read each board) |
| **Adapter** | `outbound/providers/adapters/hiring_boards.py::HiringBoards`, reading boards through `jobboards.py::JobBoards` |
| **List** | `outbound/providers/data/hiring_boards.json`: name, domain, vendor (`greenhouse`, `lever`, `ashby`, `workable`, `keka`), board, `eu` host, regions (India, US, European countries or Europe), remote, tags, `size` (`startup`, `scaleup` or `large`; required). Checked by hand with `uv run python -m scripts.check_hiring_boards` (`--write` drops boards that answer 404) |
| **Registry** | `build_company_sources`; always on, no key |
| **Planning** | Job seekers only (`SEEKER_SOURCES`) |
| **Price** | `hiring_boards:find` 0 |
| **Cache** | `find` in the ledger for 6 hours (`SOURCE_TTL`) |
| **Status** | The three feeds work (checked 2026-12-03); the list's boards were each checked live when added |

## Why a list

None of Greenhouse, Lever or Ashby publishes an index of boards, and a board is never guessed from a company's name (a guess can read another company's board, see [open roles](../lld/services.md)). So the boards come from a list kept in the repo, each found from the company's own careers page and checked live.

## How a search works

When the query names size classes (`SourceQuery.sizes`, from `domain/company_size.py::size_classes`: the job seeker's chosen `size_classes`, else derived from the brief's company type and size range), rows of other sizes are dropped first. With `SourceQuery.remote` (the brief's `remote`) and no regions, only remote postings count and rows flagged `remote` rank first; with regions the rule is unchanged. Rows whose regions suit the brief (or that hire remotely) and whose website is not already known are ranked by the brief's words in their name and tags. At most `MAX_BOARDS` (12) boards are read; a board that fails is skipped with a warning, not the search. A company is kept when a posting's title matches the brief's words or an engineering word. Its description names its size ("Large company (more than 2,000 people). fintech, payments."), which screening reads and the run page shows. Its evidence: "N open engineering roles on their job board, e.g. …" (three titles at most). Only titles, places, teams, dates and links are read, never the posting text.

## Keeping the list true

Run the check script before a release that changes the list, and every few months: boards move and companies close. Add a company only from a link on its own careers page, never from a guess.

Size classes: `startup` fewer than about 200 people (usually up to Series B), `scaleup` about 200 to 2,000 people and private, `large` more than about 2,000 people, listed, or part of such a group. Set from public facts when the row is added; recheck when a company raises a late round, lists or is bought.
