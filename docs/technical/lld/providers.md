---
type: reference
status: draft
owner: "@rahul-trip"
last_verified: 2026-10-21 (6deda34)
applies_to: Phase 3b
---

# Providers

**Code:** `outbound/providers/` · **Layer:** providers (above domain; independent of db) · **Tests:** `tests/providers/`, `tests/contract/`

## Purpose

This layer turns every outside service the engine depends on into a typed Python interface. Stages ask a `Protocol` for a result model and never see a vendor's URL, JSON or quirks. It exists so that a vendor can be added, swapped or faked without touching a stage ([ADR 0008](../adr/0008-ports-and-adapters.md)), and so that timeouts and retries live in one place.

## Responsibilities

- **Ports:** one `Protocol` per kind of vendor, with frozen result models.
- **Adapters:** one class per vendor. It maps the vendor's answer into the port's model and raises typed errors.
- **One HTTP client** that owns timeouts, retries and error mapping.
- **A registry** that builds adapters by name from settings.
- **The price table**, and the functions that price a call.
- **Parsing JSON** out of a model's reply.

**Not its job:**

- caching, spend caps and the cost ledger (the [meter](metering.md) wraps every port);
- deciding what to do when a vendor fails (stages);
- the mailbox's business rules ([deliver and sync](stage-deliver-and-sync.md)).

## Public interface

### Ports (`outbound/providers/ports.py`)

All result models extend `_Model`: Pydantic, `frozen=True`, `extra="forbid"`. Models of paid answers carry `raw_status` (the vendor's own word) and `billed` (whether the vendor charged).

| Protocol | Methods | Returns |
|---|---|---|
| `EmailFinder` | `find(person: PersonQuery, domain)` | `FinderResult` (address or none, confidence, `raw_status`, `billed`) |
| `EmailVerifier` | `verify(email)` | `VerificationResult` (`VerificationStatus`: `valid`, `catch_all`, `unknown`, `invalid`) |
| `CatchAllResolver` | `submit(email)`, `poll(ticket)` | `ResolutionTicket` (may already carry a `ResolutionResult`), `ResolutionResult \| None` |
| `SearchProvider` | `search(query, max_results=5)`, `extract(urls)` | `list[SearchHit]`, `list[PageText]` |
| `GroupRegistry` | `members(legal_name)` | `list[GroupMember]` (name, group) |
| `LlmClient` | `complete(system, user, json_mode, temperature, max_tokens)`; attributes `name`, `model` | `LlmResult` (text, token counts) |
| `CompanyRegistry` | `search(company_name, max_results=5)` | `list[RegistryEntry]` |
| `LeadSource` | `find(SourceQuery, limit)` | `list[CompanyMention]` (name, domain if known, description, source, source page, evidence) |
| `Mailbox` | `append_draft(OutgoingDraft)`, `draft_exists(id)`, `delete_draft(id)`, `list_sent(since)`, `list_inbox(since)`; attribute `address` | Remote draft id, bool, count, `list[SentMessage]`, `list[InboundMessage]` |

### Adapters

| Vendor | Class | Port | Page |
|---|---|---|---|
| Tavily | `outbound/providers/adapters/tavily.py::TavilySearch` | `SearchProvider` | [tavily](../integrations/tavily.md) |
| Mojeek | `outbound/providers/adapters/mojeek.py::MojeekSearch` | `SearchProvider` (search only) | [mojeek](../integrations/mojeek.md) |
| GLEIF | `outbound/providers/adapters/gleif.py::GleifGroups` | `GroupRegistry` | [gleif](../integrations/gleif.md) |
| Hunter | `outbound/providers/adapters/hunter.py::HunterFinder`, `HunterVerifier` | `EmailFinder`, `EmailVerifier` | [hunter](../integrations/hunter.md) |
| ZeroBounce | `outbound/providers/adapters/zerobounce.py::ZeroBounceFinder`, `ZeroBounceVerifier` | `EmailFinder`, `EmailVerifier` | [zerobounce](../integrations/zerobounce.md) |
| MyEmailVerifier | `outbound/providers/adapters/myemailverifier.py::MyEmailVerifierVerifier` | `EmailVerifier` | [myemailverifier](../integrations/myemailverifier.md) |
| OrbiSearch | `outbound/providers/adapters/orbisearch.py::OrbiSearchVerifier` | `EmailVerifier` (its finder API is not used) | [orbisearch](../integrations/orbisearch.md) |
| MillionVerifier | `outbound/providers/adapters/millionverifier.py::MillionVerifierVerifier` | `EmailVerifier` | [millionverifier](../integrations/millionverifier.md) |
| BounceBan | `outbound/providers/adapters/bounceban.py::BounceBanResolver` | `CatchAllResolver` (answers within the call) | [bounceban](../integrations/bounceban.md) |
| Enrichley | `outbound/providers/adapters/enrichley.py::EnrichleyResolver` | `CatchAllResolver` (answers at once) | [enrichley](../integrations/enrichley.md) |
| Scrubby | `outbound/providers/adapters/scrubby.py::ScrubbyResolver` | `CatchAllResolver` (asynchronous) | [scrubby](../integrations/scrubby.md) |
| Companies House | `outbound/providers/adapters/companies_house.py::CompaniesHouse` | `CompanyRegistry` | [companies-house](../integrations/companies-house.md) |
| Y Combinator directory | `outbound/providers/adapters/yc_directory.py::YcDirectory` | `LeadSource` | [yc-directory](../integrations/yc-directory.md) |
| Tech.eu Funding Explorer | `outbound/providers/adapters/techeu.py::TechEuFunding` | `LeadSource` | [techeu](../integrations/techeu.md) |
| Open roles found by web search (role-first discovery) | `outbound/providers/adapters/role_search.py::RoleSearch` (built in `pipeline.py::_role_search` over the metered search and job board) | `LeadSource` | [hiring-boards](../integrations/hiring-boards.md); [ADR 0054](../adr/0054-blocked-job-sites-are-linked-to-never-read.md) for sites linked, never read |
| Hacker News "Who is hiring?" | `outbound/providers/adapters/hn_hiring.py::HnWhoIsHiring` | `LeadSource` | [hn-hiring](../integrations/hn-hiring.md) |
| Company job boards | `outbound/providers/adapters/hiring_boards.py::HiringBoards` | `LeadSource` | [hiring-boards](../integrations/hiring-boards.md) |
| Companies House (discovery) | `outbound/providers/adapters/companies_house.py::CompaniesHouse.find` | `LeadSource` | [companies-house](../integrations/companies-house.md) |
| Exa | `outbound/providers/adapters/exa.py::ExaSearch` | `LeadSource` | [exa](../integrations/exa.md) |
| Any OpenAI-compatible chat API | `outbound/providers/adapters/llm.py::OpenAiCompatibleLlm` | `LlmClient` | [llm](../integrations/llm.md) |
| IMAP | `outbound/providers/adapters/imap_mailbox.py::ImapMailbox` | `Mailbox` | [imap-mailbox](../integrations/imap-mailbox.md) |

### Registry (`outbound/providers/registry.py`)

| Function | Returns | When a name is unknown or its key is missing |
|---|---|---|
| `build_finder_chain(settings)` | Finders in `FINDER_CHAIN` order | `ProviderAuthError` |
| `build_verifier(settings)` | The `VERIFIER` | `ProviderAuthError` |
| `build_resolver(settings)` | The `CATCH_ALL_RESOLVER` | `ProviderAuthError`; `pipeline.real_providers` then uses the first other resolver with a key, or none |

`pipeline.real_providers` also fills `Providers.backup_verifiers` and `backup_resolvers` with every other configured vendor, in `_VERIFIERS` / `_RESOLVERS` order (the verify-only vendors first). `pipeline.assemble` meters each one separately and wraps them in `outbound/stages/email/fallback.py::VerifierChain` / `ResolverChain`, which move on only when a call raises `ProviderError`.

**Several keys per vendor.** When `Settings.vendor_key_pools` (laid on by `VendorService.effective_settings` from the console's key slots) holds two or more keys for a vendor, `registry._pooled` builds one adapter per key behind `outbound/providers/keypool.py::KeyPool` (`ResolverKeyPool` for a catch-all resolver). There is no limit on the number of keys. Every pool of a vendor in the process reads one store (`keypool.py::_stores`, by key label): calls keep using the current key while it works; on `ProviderAuthError`, `RateLimited` or `BudgetExceeded` (Tavily's 432/433) the key is spent and the same call moves on to the next unspent key in slot order, so each key is tried once; any other `ProviderError` is raised at once and spends nothing. When every key is spent, calls raise the last refusal without asking the vendor for `EXHAUSTED_PAUSE` (5 minutes), then the store resets and every key is tried again. `clear_aside(vendor)` resets it: the console on a key change or test, and the worker when `vendors_released_at` moves (`worker.py::Worker._release_vendor_waits`). The store is per process (the API and the worker each have one) and starts empty after a restart ([ADR 0059](../adr/0059-one-key-in-use-per-vendor-from-one-store.md)). `ResolverKeyPool.submit` prefixes a queued ticket's reference with `keypool.key_label(key)` (`h` + 12 hex characters of the key's SHA-256) so `poll` asks the same account whatever keys were added or removed since; a `k<n>:` reference (from before) goes by position, and an unprefixed one or one whose key is gone goes to the first key. One adapter (and one HTTP connection pool) is built per key, so many hundreds of keys cost memory in the worker. The pool takes the vendor's name, so the meter and the ledger see one vendor.
| `build_llm(settings)` | `OpenAiCompatibleLlm` for `LLM_PROVIDER` and `LLM_MODEL`. The key comes from the vendor's own variable (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY`, `COPILOT_API_KEY`), else `LLM_API_KEY` | — |
| `build_search(settings)` | Tavily | `ProviderAuthError` |
| `build_backup_search(settings)` | Mojeek, key-pooled, or `None` without a key. `pipeline.assemble` puts it behind Tavily for research, intake and finding people (`metering/metered.py::BackedUpSearch`) and gives it to role search as its backup | — |
| `build_group_registry()` | GLEIF | — |
| `build_company_registry(settings)` | Companies House, or `None` without a key | — |
| `build_mailbox_if_configured(settings)` | The IMAP mailbox, or `None` without a login | — |
| `configured_finders`, `configured_verifiers`, `configured_resolvers` | Every adapter whose key is set (used by the bake-off) | Skipped |

The pay-as-you-go finders (`anymailfinder.py`, `prospeo.py`, `icypeas.py`, `generect.py`) implement `EmailFinder` and pay only for an address found; each integration page says what it was built from. `OrbiSearchResolver` (real time) settles an address another verifier called catch-all. `ProviderError.body` keeps the start of a vendor's error answer for an adapter that reads a code out of it (Prospeo's HTTP 400 `NO_MATCH`).

`providers/balances.py::balance` asks Hunter, ZeroBounce, MyEmailVerifier or OrbiSearch what the account has left (free calls; `None` = unknown, never zero). `HttpClient` reads a 402, or a 429 whose text says the plan or credit limit is reached (Hunter: "searches per billing period included in your plan"), as `BudgetExceeded`, which is not retried; any other 429 is a `RateLimited` that is. ZeroBounce answers an empty account with HTTP 200 and a `Message` field: the adapter settles key or credit with `/getcredits`.

Registry names: finders `hunter`, `zerobounce`; verifiers `millionverifier`, `orbisearch`, `myemailverifier`, `hunter`, `zerobounce`; resolvers `bounceban`, `scrubby`, `enrichley` and `orbisearch`.

### Errors (`outbound/providers/errors.py`)

```mermaid
classDiagram
    Exception <|-- ProviderError
    ProviderError <|-- ProviderAuthError
    ProviderError <|-- RateLimited
    ProviderError <|-- BudgetExceeded
    class ProviderError { provider; status_code; retryable }
    class RateLimited { retry_after }
```

Messages never include the request URL, because several vendors take the API key as a query parameter.

### Other modules

- `outbound/providers/pricing.py`: `DEFAULT_PRICES` (micro-USD per `vendor:operation`), `DEFAULT_LLM_PRICES` (per model, per million tokens; empty), `price_of` (returns **0** for an unknown key), and `llm_cost` (rounds up to a whole micro-dollar). The prices themselves are listed in [integrations](../integrations/README.md#prices).
- `outbound/providers/llm_json.py`: `parse_json_object` takes the outermost `{…}` from a reply. `ask_json(llm, system, user, Model)` makes one call and validates the result against a Pydantic model, raising `ProviderError` if it does not fit.

## How the HTTP client works

`outbound/providers/http.py::HttpClient` is used by every adapter except IMAP (which uses `imaplib`). Adapters never retry on their own.

| Response | Raised as | Retried |
|---|---|---|
| Network error (`httpx.TransportError`) | `ProviderError(retryable=True)` | Yes |
| 429 | `RateLimited` with `retry_after` from the header | Yes, after `Retry-After` (capped at 60 s), else the back-off |
| 401, 403 | `ProviderAuthError` | No: fix the key |
| 202 | `ProviderError("still processing", retryable=True)` (Hunter's verifier) | Yes |
| 5xx | `ProviderError(retryable=True)` | Yes |
| Other 4xx | `ProviderError` | No |
| 2xx that is not JSON, or not a JSON object | `ProviderError` | No |

- **Attempts:** 3 (`DEFAULT_ATTEMPTS`).
- **Back-off:** exponential, 1 s doubling to at most 8 s.
- **Timeout:** 30 s per call (`DEFAULT_TIMEOUT_SECONDS`). The LLM adapter sets its own 90 s.
- **Logging:** each retry logs `provider_retry` at WARNING, with the provider, the method and path (never the URL), the attempt number, the wait and the status.
- **Missing keys:** `require_api_key` fails when the adapter is built, not on the first call.

## Invariants

- No vendor JSON crosses an adapter's boundary. Every answer is a frozen model that refuses unknown fields.
- No adapter retries; only `HttpClient` does, and only on the retryable cases above.
- Every HTTP call has a timeout.
- A missing key fails at start-up with the provider's name ("not configured: …").

## Transactions and concurrency

None. Providers do not touch the database. One `httpx.Client` is shared per adapter.

## Configuration

Vendor keys (`HUNTER_API_KEY`, `ZEROBOUNCE_API_KEY`, `MYEMAILVERIFIER_API_KEY`, `ORBISEARCH_API_KEY`, `ENRICHLEY_API_KEY`, `SCRUBBY_API_KEY` and `SCRUBBY_BASE_URL`, `TAVILY_API_KEY`, `COMPANIES_HOUSE_API_KEY`); the chain (`FINDER_CHAIN`, `VERIFIER`, `CATCH_ALL_RESOLVER`); the model (`LLM_*`, vendor keys); IMAP (`IMAP_*`, `EMAIL_*`, folders); prices (`PROVIDER_PRICES`, `LLM_PRICES`). See the [configuration reference](../operations/configuration-reference.md).

## Observability

`provider_retry` (WARNING). The per-call record (`provider_call`) is written by the [meter](metering.md), not here.

## Security and privacy

- Keys are `SecretStr` in settings and unwrapped only when the registry builds an adapter.
- What each vendor receives (names, domains, addresses, page text, prompts) is listed on its integration page and in [privacy](../security/privacy-data-processing.md).
- Model replies are untrusted: `ask_json` validates their shape, and prompts fence web text ([R-08](../tech-debt-and-risks.md#r-08--p1--security-web-text-can-close-the-prompt-fence)).

## Tests

| File | Proves |
|---|---|
| `tests/providers/test_http.py` | Retry, back-off, `Retry-After`, auth errors, non-JSON, no URL in errors |
| `tests/providers/test_<vendor>.py` (one per adapter) | Mapping from documented responses (fixtures in `tests/providers/fixtures/`) |
| `tests/contract/` (`finder_contract.py`, `verifier_contract.py`, `resolver_contract.py`, `search_contract.py`) | Every adapter of a port behaves the same way: shared contract tests |
| `tests/providers/test_registry.py` | Names, configured sets, missing keys |

The fixtures are built from vendor documentation, not live recordings ([fixtures README](../../../tests/providers/fixtures/README.md)). The network is blocked in every test.

## Known limitations

- The finder chain is provisional ([R-09](../tech-debt-and-risks.md#r-09--p1--vendors-the-provider-chain-is-unproven-e5-d5)). `HttpClient(accepted_is_final=True)` makes a 202 a success instead of "still processing" (Scrubby's bulk submit; retrying it would bill twice, [R-39](../tech-debt-and-risks.md)).
- No model has a default price ([R-03](../tech-debt-and-risks.md#r-03--p1--cost-model-calls-are-recorded-at-0-b5)).
- IMAP has no retries.

## Extending it

Follow [add a vendor adapter](../guides/add-a-vendor-adapter.md): an adapter on `HttpClient`, a registry entry, a price, fixtures from the vendor's documentation, a test that runs the port's contract tests, and an integration page.

## Planned

- Phase 4 uses `Mailbox.list_inbox` for replies: [phase-4-close-the-loop.md](../../phases/phase-4-close-the-loop.md).
- Phase 5 adds a sending gateway (EmailEngine, Smartlead or Instantly) behind the mailbox port: [phase-5-automated-sending.md](../../phases/phase-5-automated-sending.md).

## How to refresh this page

```bash
grep -n "^class \|    def " outbound/providers/ports.py
grep -n '"[a-z_]*": _Entry' outbound/providers/registry.py
grep -n "DEFAULT_\|MAX_RETRY" outbound/providers/http.py
uv run pytest tests/providers tests/contract -q
```
