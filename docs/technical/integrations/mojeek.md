---
type: reference
status: draft
owner: "@rahul-trip"
last_verified: 2026-12-08 (075f5123)
applies_to: Phase 6l
---

# Mojeek

| | |
|---|---|
| **Role** | Backup web search: role-first discovery, research, intake and finding people |
| **Port** | `outbound/providers/ports.py::SearchProvider` (search only; `extract` raises) |
| **Adapter** | `outbound/providers/adapters/mojeek.py::MojeekSearch` |
| **Registry** | `outbound/providers/registry.py::build_backup_search`; none without a key |
| **Settings** | `MOJEEK_API_KEY`, or vendor key `mojeek` in the console |
| **Plan** | **Business or higher**: results are stored, and Startup allows caching for one hour only |
| **Price** | `mojeek:search` 4,000 micro-USD (Business, GBP 3 per 1,000 requests, converted) |
| **Cache** | As any search (`outbound/metering/metered.py::MeteredSearch`) |
| **Status** | Built from docs; never called live |

## When it is asked

Everywhere except role search: `outbound/metering/metered.py::BackedUpSearch` (wired in `pipeline.assemble`) asks Mojeek when Tavily fails, its account limit is reached, or it finds nothing. News searches and page reads stay with Tavily. A spent workspace budget still stops the call.

Role search keeps its own rule: `outbound/providers/adapters/role_search.py::RoleSearch._hits` asks Mojeek when the main search fails or returns fewer than `FEW_HITS` (3). When the main account's limit is reached, the run goes on only if Mojeek answers with hits. A spent workspace budget still stops the run. Mojeek's own failure or cap never does.

## Calls

`GET https://api.mojeek.com/search` with `q`, `api_key`, `t` (at most 40), `fmt=json` and, for a day limit, `since`. The key is in the query string, so errors and logs carry no URL. No news search.

## Data sent out

The role search queries: job titles, places and job-site `site:` filters.

## Key test

One search for one result (`outbound/providers/keycheck.py::check_key`). It cannot tell which plan the key is on.
