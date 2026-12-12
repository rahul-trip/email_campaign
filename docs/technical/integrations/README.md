---
type: reference
status: draft
owner: "@rahul-trip"
last_verified: 2026-10-21 (6deda34)
applies_to: Phase 3b
---

# Integrations

Every outside system Outbound depends on: what it is for, how it is reached, what it costs, how its answers are cached, and how far it has been proven. The design behind the adapters is in [providers](../lld/providers.md) and [metering](../lld/metering.md).

## Vendors

| Vendor | Role | Port | Registry name | Settings | Cache (TTL) | Live check (2026-10-19) | Page |
|---|---|---|---|---|---|---|---|
| Tavily | Search, page extraction, discovery, LinkedIn-title search | `SearchProvider` | — (always Tavily) | `TAVILY_API_KEY` | `search`, `extract` (30 days) | Works, including `site:` search and extract | [tavily](tavily.md) |
| Mojeek | Backup web search for role discovery | `SearchProvider` | — | `MOJEEK_API_KEY` (optional; Business plan or higher) | `search` (as Tavily) | Never called live | [mojeek](mojeek.md) |
| GLEIF | Employer's legal group, for **Don't contact** proposals | `GroupRegistry` | — (always on) | none | `group` (30 days) | Tried with one name | [gleif](gleif.md) |
| Exa | Company search and lookalikes for discovery | `LeadSource` | — | `EXA_API_KEY` (optional) | `find` (30 days) | Not live-checked | [exa](exa.md) |
| Y Combinator directory | Start-up directory for discovery (public yc-oss mirror) | `LeadSource` | — (always on) | none | the directory in memory for a day; `find` (30 days) | Not yet | [yc-directory](yc-directory.md) |
| Tech.eu Funding Explorer | European start-up index for discovery (recent funding rounds, CC BY 4.0) | `LeadSource` | — (always on; Europe briefs) | none | `find` (30 days) | Not yet | [techeu](techeu.md) |
| Open roles by web search | Role-first discovery for job seekers: web searches for the wanted roles on job boards and careers pages, each role confirmed on the board feed or the page | `LeadSource` (`role_search`) | — (uses the web search and job boards; job seekers) | the web search's | searches as the web search; feeds and pages as job boards (6 hours) | Built from the board vendors' docs; not checked live | [hiring-boards](hiring-boards.md) |
| Hacker News "Who is hiring?" | Hiring source for job seekers (this month's thread) | `LeadSource` | — (always on; job seekers) | none | `find` (1 day) | Thread read 2026-12-04 | [hn-hiring](hn-hiring.md) |
| Company job boards | Hiring source for job seekers (a curated list of public boards) | `LeadSource` | — (always on; job seekers) | none | `find` (6 hours) | Each board checked when added | [hiring-boards](hiring-boards.md) |
| GitHub | A job seeker's public account facts | `CodeHost` | — (always on) | `GITHUB_TOKEN` (optional) | `profile` | Works (2026-12-03) | [github](github.md) |
| Job boards (Ashby, Greenhouse, Lever, Workable, Keka, Workday) | A company's open roles, for job seekers | `JobBoard` | — (always on) | none | `postings` (6 hours) | Five read live (2026-12-03/04); Keka's and Workday's feeds are undocumented (R-72, R-115) | [job-boards](job-boards.md) |
| Hunter | Finder and verifier | `EmailFinder`, `EmailVerifier` | `hunter` | `HUNTER_API_KEY` | `find`, `verify` (90 days) | Verifier works | [hunter](hunter.md) |
| ZeroBounce | Finder and verifier | `EmailFinder`, `EmailVerifier` | `zerobounce` | `ZEROBOUNCE_API_KEY` | `find`, `verify` (90 days) | Verifier works | [zerobounce](zerobounce.md) |
| Anymail Finder | Finder (pay per valid address) | `EmailFinder` | `anymailfinder` | `ANYMAILFINDER_API_KEY` | `find` (90 days) | Built from docs; not checked live | [anymailfinder](anymailfinder.md) |
| Prospeo | Finder (pay per address found) | `EmailFinder` | `prospeo` | `PROSPEO_API_KEY` | `find` (90 days) | Built from docs; not checked live | [prospeo](prospeo.md) |
| Icypeas | Finder (pay per address found) | `EmailFinder` | `icypeas` | `ICYPEAS_API_KEY` | `find` (90 days) | Built from docs; not checked live | [icypeas](icypeas.md) |
| Generect | Finder (pay per valid address) | `EmailFinder` | `generect` | `GENERECT_API_KEY` | `find` (90 days) | Built from docs; not checked live | [generect](generect.md) |
| MyEmailVerifier | Verifier (the default) | `EmailVerifier` | `myemailverifier` | `MYEMAILVERIFIER_API_KEY` | `verify` (90 days) | Works | [myemailverifier](myemailverifier.md) |
| MillionVerifier | Verifier, paid by the pack (credits do not expire) | `EmailVerifier` | `millionverifier` | `MILLIONVERIFIER_API_KEY` | `verify` (90 days) | Built from docs 2026-11-20; not checked live | [millionverifier](millionverifier.md) |
| OrbiSearch | Verifier and catch-all resolver. It has had a finder API since 2026 (`POST /v1/email-lookup`, charged for every search, found or not); we do not use it | `EmailVerifier` | `orbisearch` | `ORBISEARCH_API_KEY` | `verify` (90 days) | Works | [orbisearch](orbisearch.md) |
| BounceBan | Catch-all resolver, answers within the call | `CatchAllResolver` | `bounceban` | `BOUNCEBAN_API_KEY` | `resolve` (90 days) | Built from docs 2026-11-20; not checked live. **Needs the vendor's written approval before customer use** | [bounceban](bounceban.md) |
| Enrichley | Catch-all resolver, answers at once | `CatchAllResolver` | `enrichley` | `ENRICHLEY_API_KEY` | `resolve` (90 days) | Not checked | [enrichley](enrichley.md) |
| Scrubby | Catch-all resolver, asynchronous (deep verification, up to 24 h); the default | `CatchAllResolver` | `scrubby` | `SCRUBBY_API_KEY` (`SCRUBBY_BASE_URL` optional) | `resolve` (90 days) | Live-checked 2026-11-16 (accepts and polls); a finished batch not yet seen | [scrubby](scrubby.md) |
| Companies House | UK company register (free); also finds UK companies by industry code for discovery | `CompanyRegistry`, `LeadSource` | — | `COMPANIES_HOUSE_API_KEY` (optional) | `lookup` (30 days) | Works | [companies-house](companies-house.md) |
| LLM (Anthropic by default; any OpenAI-compatible API) | Research, fit, persona, copy, critic | `LlmClient` | `LLM_PROVIDER` preset | `LLM_PROVIDER`, `LLM_MODEL`, the provider's key, `LLM_BASE_URL` | **Not cached** | Works | [llm](llm.md) |
| IMAP mailbox | Save and delete drafts; read Sent | `Mailbox` | — | `IMAP_*`, `EMAIL_ADDRESS`, `EMAIL_PASSWORD`, folders | — | Login, save, find and delete a draft all work | [imap-mailbox](imap-mailbox.md) |

## Platforms

| Platform | Role | Page |
|---|---|---|
| Doppler | Secrets for the containers | [platform-doppler](platform-doppler.md) |
| Supabase | Production Postgres | [platform-supabase](platform-supabase.md) |
| GitHub Actions | CI and the deploy workflow | [platform-github-actions](platform-github-actions.md) |

## Prices

The meter records each paid call at these prices: `outbound/providers/pricing.py::DEFAULT_PRICES`, merged with `PROVIDER_PRICES` from settings. They are in micro-USD (1,000,000 = $1), at the smallest pack or plan each vendor sells (checked 2026-11-20), which is what a small install pays. The source of each price is the comment next to it in the code; **check them against your vendor plan before relying on reports**.

| Key | micro-USD | USD | Note |
|---|---|---|---|
| `hunter:find` | 24,500 | $0.0245 | Starter plan, 1 credit per address found; nothing found is not billed |
| `hunter:verify` | 12,250 | $0.01225 | Assumed half a credit; the docs do not state it |
| `zerobounce:find` | 390,000 | $0.39 | 20 credits per address found, at the $39 pack of 2,000; about $0.16 only on the annual plan |
| `zerobounce:verify` | 8,000 | $0.008 | `unknown` results are free |
| `anymailfinder:find` | 72,500 | $0.0725 | $29 a month for 400 credits ($49 for 1,000 is $0.049); charged only for a valid address |
| `prospeo:find` | 39,000 | $0.039 | Estimate; charged only for an address found |
| `icypeas:find` | 19,000 | $0.019 | $19 for 1,000 credits that do not expire; charged only for an address found |
| `generect:find` | 20,000 | $0.02 | Its documented example; charged only for a valid address |
| `orbisearch:resolve` | 3,000 | $0.003 | The same check as its verifier, asked of a catch-all |
| `myemailverifier:verify` | 3,800 | $0.0038 | $4 for 1,050 after 100 free requests a day (the free ones are still recorded at this price) |
| `millionverifier:verify` | 3,900 | $0.0039 | $39 for 10,000; catch-all and unknown are not charged |
| `orbisearch:verify` | 3,000 | $0.003 | 0.2 credit, every answer charged, at the $30 pack of 2,000 credits ($0.0002 only at the 10-million pack) |
| `bounceban:resolve` | 5,000 | $0.005 | **Unconfirmed**: the pricing page shows no figure without a login |
| `enrichley:resolve` | 11,800 | $0.0118 | One credit; not billed when the vendor says so |
| `scrubby:resolve` | unknown (`None`, recorded as 0) | — | Pricing is not public |
| `tavily:search` | 8,000 | $0.008 | One basic search |
| `tavily:extract` | 8,000 | $0.008 | One credit per 5 URLs; charged as one credit per call. Research sends 5 URLs, so this is exact for research |
| `mojeek:search` | 4,000 | about $0.004 | Business plan, GBP 3 per 1,000 requests, converted |
| `gleif:group` | 0 | free | Public register |
| `companies_house:lookup` | 0 | free | Rate-limited |
| LLM | `LLM_PRICES` per model, `(input, output)` per million tokens | — | **No defaults: every model call is recorded at $0 unless `LLM_PRICES` is set** ([R-03](../tech-debt-and-risks.md#r-03--p1--cost-model-calls-are-recorded-at-0-b5)) |

The pre-call budget check for a resolver `submit` uses the price of `<resolver>:submit`, which is not in the table, so it checks at $0 ([R-04](../tech-debt-and-risks.md#r-04--p1--cost-the-budget-cap-prices-a-catch-all-submit-at-0)).

## Retries and timeouts

| Path | Timeout | Retries |
|---|---|---|
| Every HTTP vendor (through `HttpClient`) | 30 s | 3 attempts on network errors, 429 (honouring `Retry-After` up to 60 s), 5xx and 202; never on other 4xx |
| LLM | 90 s | As above |
| OrbiSearch | 30 s client; asks the vendor to answer within 25 s | As above |
| IMAP | `IMAP_TIMEOUT_SECONDS` (30 s) | **None** |

## The default chain

`outbound/config.py` (provisional until the Phase 0 bake-off, [R-09](../tech-debt-and-risks.md#r-09--p1--vendors-the-provider-chain-is-unproven-e5-d5)):

```text
FINDER_CHAIN=hunter,icypeas
VERIFIER=myemailverifier
CATCH_ALL_RESOLVER=scrubby
```

## Choosing and changing the chain

1. Run the bake-off on known contacts: `uv run python -m scripts.bakeoff collect`, then `poll`, then `report`. It calls every configured finder, verifier and resolver, saves the raw answers, and simulates every chain order offline into a CSV ([Phase 0](../../phases/phase-0-fix-and-bakeoff.md)).
2. Set `FINDER_CHAIN`, `VERIFIER` and `CATCH_ALL_RESOLVER` in Doppler (production) or `.env`, then restart the worker.
3. Check the vendor with `uv run python -m scripts.live_check` (on your own address; finders only with `--finders`).
4. Record the result on the vendor's page and in the phase document.

A new vendor is added with [add a vendor adapter](../guides/add-a-vendor-adapter.md).

## Personal data sent out

Each vendor page lists what leaves the system in each call. In summary:

- **Finders** receive a person's first and last name and the company domain.
- **Verifiers and resolvers** receive email addresses.
- **Tavily** receives company names, domains, job titles and the company's page URLs.
- **Mojeek** (when its key is set) receives role search queries.
- **GLEIF** receives a corporate job seeker's current employer's name.
- **The LLM provider** receives page text, people's names and titles, notes, and drafts.
- **Companies House** receives company names.

Every vendor is a sub-processor; see [privacy](../security/privacy-data-processing.md).

## How to refresh this page

```bash
sed -n '/DEFAULT_PRICES/,/^}/p' outbound/providers/pricing.py
grep -n "TTL = " outbound/metering/metered.py
grep -n "finder_chain\|verifier\b\|catch_all_resolver" outbound/config.py
grep -n "BASE_URL =" outbound/providers/adapters/*.py
```
