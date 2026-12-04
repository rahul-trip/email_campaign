---
type: reference
status: draft
owner: "@rahul-trip"
last_verified: 2026-12-04 (phase-6/hiring-sources)
applies_to: Phase 6j S7 (discovery for job seekers)
---

# Hacker News "Who is hiring?"

| | |
|---|---|
| **Role** | A hiring source for job seekers: companies that posted in this month's "Ask HN: Who is hiring?" thread |
| **Port** | `LeadSource` |
| **Adapter** | `outbound/providers/adapters/hn_hiring.py::HnWhoIsHiring` |
| **Registry** | `build_company_sources`; always on, no key |
| **Planning** | `outbound/domain/discovery.py::plan_sources`: job seekers only (`SEEKER_SOURCES`); never in a seller's plan |
| **Settings** | None |
| **Price** | `hn_hiring:find` 0 |
| **Cache** | The thread in memory for 6 hours; `find` in the ledger for a day (`metering/metered.py::SOURCE_TTL`) |
| **Limits** | 10,000 requests an hour per IP; a search makes at most two requests, and none while the thread is in memory |
| **Status** | Fixtures shaped from the API's documented answers and a read of the December 2026 thread (2026-12-04) |

Docs: <https://hn.algolia.com/api>, <https://github.com/HackerNews/API>.

## Endpoints used

| Operation | Method and path | Auth |
|---|---|---|
| The newest thread | `GET https://hn.algolia.com/api/v1/search_by_date?tags=story,author_whoishiring&hitsPerPage=5` | None |
| Its posts | `GET https://hn.algolia.com/api/v1/items/{id}` (the whole tree; `children` are the top-level posts) | None |

The newest hit whose title starts with "Ask HN: Who is hiring?" is the thread ("Who wants to be hired?" and "Freelancer?" are posted by the same account at the same time). A thread older than 45 days gives nothing.

## Mapping

- A post's first line is by custom `Company | role | place | REMOTE | link`. Field one is the name (a parenthesised stage such as "(Series A)" is kept as `stage`; a bare address gives the name from its domain).
- The website is the first link on that line that is not a job board, a tracker, a link shortener or a social site (`NOT_A_SITE`, and `domains.is_platform`); none found leaves it to discovery's website lookup.
- Regions: the first line must name the region (the Y Combinator directory's place logic, so Bengaluru counts for India), or a European country for a Europe-wide region, or say remote and worldwide, global or anywhere. "REMOTE (US)" does not suit India.
- Keywords must appear somewhere in the post (by stem); more hits come first, then the thread's order.

`CompanyMention(name, domain, description=<post text, 300 characters>, tags=(remote, role words), stage, source="hn_hiring", source_url="https://news.ycombinator.com/item?id=<post>", evidence="Posted in Ask HN: Who is hiring? (<Month YYYY>): <first line>")`.

## Terms and care

The API is offered for public use with only its rate limit stated. A post is a person's text: it is capped at 6,000 characters, read as untrusted, its links are only text (never followed) and the company's site is never fetched here. No poster's name is kept.

## When it fails

A failed request is a `ProviderError`; discovery logs `discovery_source_failed` with `source=hn_hiring` and goes on with the other sources.
