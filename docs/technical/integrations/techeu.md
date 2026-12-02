---
type: reference
status: draft
owner: "@rahul-trip"
last_verified: 2026-12-02 (phase-6/startup-indexes)
applies_to: Phase 6 follow-up (discovery)
---

# Tech.eu Funding Explorer

| | |
|---|---|
| **Role** | A European start-up index for discovery: companies with a recent funding round in the brief's European countries and sectors |
| **Port** | `LeadSource` |
| **Adapter** | `outbound/providers/adapters/techeu.py::TechEuFunding` |
| **Registry** | `build_company_sources`; always on, no key |
| **Planning** | `outbound/domain/discovery.py::plan_sources`: only for a start-up (or any-kind) brief whose regions include Europe, a part of it (Nordics, DACH, Benelux, Baltics, CEE) or a European country, the UK included (`is_europe`) |
| **Settings** | None |
| **Price** | `techeu:find` 0 |
| **Cache** | `find` on the query and limit, 30 days, in the ledger (the API itself says its answers keep for 5 minutes) |
| **Licence** | Data under CC BY 4.0. Wherever it is shown, cite "Tech.eu Funding Explorer" and link the page or API URL it came from |
| **Limits** | Per IP: 120 requests a minute, 600 an hour, 2,000 a day; over a limit, 429 with `retry-after` |
| **Status** | Not live-checked. Fixtures are built from the OpenAPI spec, which has no example answers ([R-64](../tech-debt-and-risks.md)) |

Docs: <https://funding.tech.eu/api-docs>, <https://funding.tech.eu/api/v1/openapi.json>, <https://funding.tech.eu/llms.txt>.

## Endpoints used

| Operation | Method and path | Auth |
|---|---|---|
| Recent rounds | `GET https://funding.tech.eu/api/v1/rounds?sector=&country=&from=&limit=100&after=` | None |
| A company's profile | `GET https://funding.tech.eu/api/v1/companies/{id}` | None |

`/rounds` lists rounds newest first, keyset-paginated (`nextCursor`, passed back as `after`). It filters by one `country` (the Explorer's own names: *UK*, *Germany*, *Czech Republic*, *Türkiye*; aliases resolve), one `sector` (its taxonomy: *AI*, *Fintech*, *Healthtech*, *Software*, *Energy*, *Cleantech* and 25 more; an unknown one answers 400) and a date range. A round carries the company's id, name, country, city, founding year and sectors, but **not its website or a description**: those are only on `/companies/{id}` (`website`, `description`, `canonicalUrl`). There is no company search.

## Mapping

- **Sectors:** the brief's keywords (or the telling words of its segments and summary) mapped to the Explorer's sectors by a word list (`techeu.py::sectors_for`; *payments* is Fintech, *SaaS* Software, *machine learning* AI), at most three. No sector named: no search.
- **Countries:** the brief's regions mapped to the Explorer's country names (`countries_for`). Europe as a whole (or no region): no country filter. Regions outside Europe (the US, India) are ignored; with no European one at all there is no search.
- **Dates:** rounds from the last two years, or from 1 January of the brief's *founded after* when that is later; a company founded before *founded after* is left out.
- **Requests:** at most three pages of 100 rounds per search: one per (country, sector) pair when there are three or fewer, otherwise one per sector with the countries checked locally, taking turns and following the cursor until enough companies are found. Then at most ten company profiles, for the website and description. A search makes at most 13 requests.
- Rounds are merged into one company, its newest round first. A company whose website is already known (`exclude_domains`) is left out; companies past the tenth come without a website, which discovery finds later as for Companies House.

A company becomes `CompanyMention(name, domain=registrable_domain(website), description, tags=sectors, country, founded, stage=round stage, source="techeu", source_url=<its page on funding.tech.eu>, evidence="Tech.eu Funding Explorer: <stage> round of €<amount> on <date> from <investors>. <city, country>; <sectors>; founded <year>; round https://funding.tech.eu/deals/<id>")`.

**Attribution:** the evidence line names the Explorer and links the round, and the run page shows each candidate's source page as a link (`web3/src/pages/RunDetail.tsx::CandidateRow`), which is what CC BY 4.0 asks.

## Terms

The API page licenses the dataset under CC BY 4.0, keyless and for programmatic use (it also offers an MCP server and a sync feed); access above the fair-use limits and "commercial data partnerships" go to sales@tech.eu. Tech.eu's site terms (<https://tech.eu/terms-conditions/>, dated 2017, written for its Premium Membership and publications) say the site's material is for personal, non-commercial use; they do not mention the Explorer or its API. We rely on the dataset's own licence, which is the more specific statement; see [R-64](../tech-debt-and-risks.md).

## When it fails

A failed request (including a 429 after the shared client's retries, or a profile that answers anything but 404) is a `ProviderError`. Discovery logs `discovery_source_failed` with `source=techeu` and carries on with the other sources. A profile that answers 404 leaves the company with what its round says.
