---
type: reference
status: draft
owner: "@rahul-trip"
last_verified: 2026-10-21 (6deda34)
applies_to: Phase 3b
---

# Metering

**Code:** `outbound/metering/` (`metered.py`, `budget.py`) · **Layer:** metering (above db and providers, below stages) · **Tests:** `tests/db/test_metered.py`, `tests/db/test_robustness.py`

## Purpose

The meter stands between every stage and every paid vendor. Before a call it answers from the cache if it can, then refuses the call if it would break a spend cap. After the call it writes the cost to the ledger, attributed to a run, company and contact, and, since [ADR 0045](../adr/0045-a-flat-price-per-lead.md), stamps no AI credits (`provider_calls.credits_milli = 0`; customers pay per lead, see [plans, credits and admin](plans-credits-and-admin.md#a-flat-price-per-lead-since-2026-12-02)); rows from before keep the credits stamped under [ADR 0034](../adr/0034-one-ai-credit-balance-metered-per-call.md). It exists so that the budget per lead (in AI credits), monthly caps and reruns at no cost are enforced in one place that no stage can bypass ([ADR 0005](../adr/0005-metered-decorator-and-ledger.md), binding rule 3).

## Responsibilities

- Cache vendor answers by request, per workspace, with a time-to-live (TTL) for each kind of call.
- Check the monthly cap per provider (dollars, the platform's) and the budget per lead (AI credits) *before* a call.
- Record each call's dollar cost for the platform's books; since ADR 0045 a call uses no AI credits. The budget per lead compares the lead's cost at the credit rate (`ProviderCallRepository.spent_on_company`).
- Write one `provider_calls` row for every call, cache hit, error and refusal, each committed in its own transaction. Each row also keeps `detail`: one line of what was asked and one of what came back, supplied by the wrapper (`Meter.call(asked=, got=)`): a search's text and result count, the pages read, "Jane Doe at acme.com", an address and its status, a model and the start of its instruction. A cache hit, a refusal by a cap and an error carry it too (an error's second line is the vendor's message, which never holds a key).
- Attribute every row to the current run, company and contact.

**Not its job:**

- retries and timeouts (`HttpClient`, [providers](providers.md));
- the runner's budget *guard*, which decides whether a stage runs at all ([runner and worker](runner-and-worker.md));
- prices (the `pricing.py` table, listed in [integrations](../integrations/README.md#prices)).

## Public interface

| Symbol | Kind | What it does |
|---|---|---|
| `outbound/metering/metered.py::Meter` | class | `call(...)` runs the cache, cap, call and record steps; `lookup`, `record`, `price` |
| `outbound/metering/metered.py::BackedUpSearch` | composite | Tavily first, then Mojeek when Tavily fails, its limit is reached or it finds nothing; both already metered, so each call is on the ledger under its own vendor. News and page reads stay with the first engine; `BudgetExceeded` (the workspace's own cap) is never turned into a fallback |
| `outbound/metering/metered.py::MeteredFinder`, `MeteredVerifier`, `MeteredResolver`, `MeteredSearch`, `MeteredLlm`, `MeteredRegistry`, `MeteredLeadSource` | decorators | Each wraps one port and has the same interface, so a stage holds an ordinary `EmailFinder`, `SearchProvider` and so on |
| `outbound/metering/metered.py::call_scope` | context manager | Sets the run, company and contact for every call inside it; unnamed fields keep the outer value |
| `outbound/metering/metered.py::request_hash` | function | SHA-256 of `[provider, operation, canonical(request)]` |
| `outbound/metering/budget.py::BudgetPolicy` | dataclass | `monthly_caps` (provider → micro-USD) and `per_prospect` (micro-USD or `None`); `from_workspace_settings` |
| `outbound/metering/budget.py::check_budget` | function | The reason a call must not be made, or `None` |

Stages receive only metered providers, built by `outbound/pipeline.py::assemble`. Intake's search is metered too (`pipeline.metered_search_or_none`).

## How it works

```mermaid
flowchart TD
    A["Meter.call(provider, operation, request, run, …)"] --> T{TTL set?}
    T -- yes --> L{"cached answer<br/>within TTL?"}
    L -- yes --> H["record cache_hit (cost 0),<br/>commit, return it"]
    L -- no --> C
    T -- no --> C{"check_budget:<br/>monthly cap, per-prospect"}
    C -- refused --> B["record blocked_by_cap, commit,<br/>raise BudgetExceeded"]
    C -- ok --> R["run() — the vendor call"]
    R -- exception --> E["record error (latency),<br/>commit, re-raise"]
    R -- result --> OK["record hit or miss<br/>(cost, response, latency), commit"]
```

**A cap that stops a call** raises `BudgetExceeded`, except the platform's monthly cap for a vendor (`budget.py::PLATFORM_CAP`), which raises `VendorLimitReached` with `resets_at` set to the first moment of the next month (`budget.py::next_month`; the message says `(resets YYYY-MM-DD)`): the vendor is out for every workspace until the month turns, so the runner makes the lead wait rather than fail (R-58). The shared HTTP client sets `resets_at` from a numeric `Retry-After` on an out-of-credit answer. A per-prospect budget stop stays a failure.

**Every record is its own unit of work, committed at once.** This happens before the stage returns and before the runner writes the lead. A stage that fails afterwards has still recorded the money it spent, and the next attempt finds the answer in the cache.

### Cache

- **Key:** `request_hash(provider, operation, request)`. Before hashing, the request is made canonical: strings are trimmed and case-folded, mapping keys sorted, lists kept in order. So `Jane@Example.com` and `jane@example.com ` share an entry.
- **Lookup:** `ProviderCallRepository.cached_response` finds the newest row for the same workspace, provider, operation and hash, with outcome `hit` or `miss`, made within the TTL. A `miss` is reusable too, because "the vendor looked and found nothing" is an answer worth keeping.
- **Scope:** the cache is per workspace (`tests/db/test_metered.py::test_the_cache_is_per_workspace`), except for the public operations a wrapper is allowed to share ([ADR 0055](../adr/0055-shared-cache-for-public-vendor-answers.md)): `Meter.lookup(shared=True)` then also reads the platform table `shared_call_cache` through `SharedCallCacheRepository` (same TTL) and records a free `cache_hit` in the caller's ledger; `Meter.call(shared=True)` writes the answer there. Allowed: `MeteredSearch(shared=True)` only inside `public_data()`, `MeteredRegistry`, `MeteredLeadSource`, `MeteredJobBoard`. Never: extracts, groups, code host, finders, verifiers, resolvers, models (`tests/db/test_shared_call_cache.py`).
- **Unreadable entries:** an entry that no longer decodes into the result model counts as a miss, not an error.

| Wrapper | Operation | Request (the cache key) | TTL | Cost recorded |
|---|---|---|---|---|
| `MeteredFinder.find` | `find` | `{person, domain}` | 90 days | The price if the vendor billed, else 0 |
| `MeteredVerifier.verify` | `verify` | `{email}` | 90 days | The price if billed, else 0 |
| `MeteredResolver.submit` | `submit` | `{email}`; first checks for a cached `resolve` answer | 90 days for `resolve` | The **`resolve`** price, unless the answer says it was not billed |
| `MeteredResolver.poll` | — | — | — | Not metered. An answer is stored as a `resolve` hit (cost 0) so the next submit finds it |
| `MeteredSearch.search` | `search` | `{query, max_results}` | 30 days | The price |
| `MeteredSearch.extract` | `extract` | `{urls}` (sorted) | 30 days | The price |
| `MeteredLeadSource.find` | `find` | the `SourceQuery` and `limit` | 30 days | The price (`yc_directory:find` and `companies_house:find` are 0, `exa:find` 90,000) |
| `MeteredRegistry.search` | `lookup` | `{name, max_results}` | 30 days | The price (Companies House is free) |
| `MeteredLlm.complete` | `complete` | Model, prompts and parameters | **None** (not cached) | `llm_cost(prices, model, input_tokens, output_tokens)` |

**Why model calls are not cached.** Two identical prompts are usually asked for two different drafts, so a cached reply would be wrong for copy. `MeteredLlm` accepts a `ttl` for deterministic tasks, but no caller passes one today. A rerun therefore repeats model calls for any stage it runs again, while every vendor lookup comes from the cache.

### Budget

`check_budget(policy, uow, provider, expected_cost, company_id, now)` refuses when either is true:

- **Monthly cap:** the provider's spend since the first of this month (UTC) plus `expected_cost` would exceed its entry in `MONTHLY_CAPS_MICRO_USD`. Providers with no entry have no cap.
- **Per-prospect ceiling:** the company's total spend plus `expected_cost` would exceed `budget_per_prospect_micro_usd` from the workspace settings (default 500,000, which is $0.50; `null` means no ceiling and `0` means no paid calls). This is checked only when a company is in scope.

`expected_cost` is `Meter.price(provider, operation)`, which uses the static price table. Two consequences:

- Model calls are checked with an expected cost of 0, because their price depends on tokens. Their real cost is recorded afterwards.
- A resolver `submit` is checked at the price of `<resolver>:submit`, which is not in the table, so it is 0. The call is then charged at the `resolve` price ([R-04](../tech-debt-and-risks.md#r-04--p1--cost-the-budget-cap-prices-a-catch-all-submit-at-0)).

**The runner's budget guard is separate.** `outbound/runner/guards.py::Guards.check` refuses to start a paid stage when the company's spend is already **at or above** the ceiling. The meter refuses a single call that would take spend **over** it. Together they stop work early and catch the last call.

The `BudgetPolicy` is built once, when the pipeline is assembled. A running worker does not see a changed ceiling until it restarts ([R-10](../tech-debt-and-risks.md#r-10--p1--budget-a-running-worker-does-not-see-budget-changes-b4)).

### Attribution

`call_scope` sets a `ContextVar`:

| Set by | Fields |
|---|---|
| `Runner._process` | `run_id`, `company_id` |
| `EmailStage.handle`, per contact tried | `contact_id` (inside the runner's scope) |
| `Tick._run_jobs` | `run_id` of the sync run |
| `pipeline.py::execute_run`, around discovery | `run_id` of the run that asked for the search, so discovery's searches and screening count on that run |

Calls made outside any scope (intake's search from the API, LinkedIn writing, finding people for a lead, drafting a brief, rewriting an email) are recorded with no run. The cost report and the daily report add them up as `outside_runs`, so a run's credits plus that line equal the total (`ReportRepository.credits_outside_runs`).

## Which key made a call, and a model call's tokens (ADR 0058)

Each ledger row carries `provider_calls.key_slot`, the console slot of the vendor key behind the call, and `key_skipped`, the slots a pool passed over as refused, rate limited or out of credit. A vendor with several keys sits behind a `KeyPool` (`outbound/providers/keypool.py`), which records each key it tries and each it skips into the `KeyUse` opened by `capture_key()`; `Meter.call` opens it beside `capture_raw()` and stamps the last key tried and the skipped ones. A vendor with one key has no pool: `build_meter` passes `key_slots` (vendor code to slot, from `Settings.vendor_key_slots`). Cache hits, blocked calls, the directory and free services get NULL. A model call also records `model`, `tokens_in` and `tokens_out` from the `tokens` argument.

## Invariants

- Every paid call has a ledger row, including a failed or refused one.
- A ledger row is committed before the stage's result is written.
- A cached answer is served even when the cap is reached (`tests/db/test_metered.py::test_a_cached_answer_is_served_even_when_the_cap_is_reached`).
- Spend from last month does not count against this month's cap.

## Errors

| Situation | Raised | Who handles it |
|---|---|---|
| Cap or ceiling would be crossed | `BudgetExceeded` (a `ProviderError`) | The waterfall collects it and tries the next source; other stages fail the lead |
| The vendor call raised | The same exception, after an `error` row | The stage |

## Transactions and concurrency

One short unit of work per lookup and per record. The meter never holds a transaction during the vendor call. Two runs working on the same lead at once can both miss the cache and both pay, because nothing locks the lead against a second run ([R-05](../tech-debt-and-risks.md#r-05--p1--runs-a-stopped-worker-leaves-its-run-running-runs-can-overlap-b2-b3)).

## Configuration

`PROVIDER_PRICES` and `LLM_PRICES` (merged over the defaults), `MONTHLY_CAPS_MICRO_USD`, and the workspace setting `budget_per_prospect_micro_usd`. See the [configuration reference](../operations/configuration-reference.md).

## Observability

- `provider_call`:
  - DEBUG for a cache hit;
  - INFO for a hit or miss;
  - WARNING for an error.

  Fields: provider, operation, outcome, cost, latency.
- `provider_call_blocked` (WARNING): provider, operation and reason.

The `provider_calls` table is the cost ledger behind the reports, the lead's vendor-call view and the run's cost ([observability](../operations/observability.md)).

## Security and privacy

`provider_calls.response` stores the vendor's answer, and `provider_calls.detail` the words of what was asked and got; both can contain names and addresses. Both are blanked by forget and delete (forget also matches calls whose `detail` mentions the person) ([data lifecycle](../data/data-lifecycle.md)), but there is no retention purge yet ([R-07](../tech-debt-and-risks.md#r-07--p1--data-no-backups-no-retention-unsalted-suppression-hashes-a6-e3)). Requests are stored only as a hash.

## Tests

| File | Proves |
|---|---|
| `tests/db/test_metered.py` | Cache hit and miss, TTL, per-workspace cache, cap refusal recorded, cached answers served at the cap, monthly reset, the per-prospect ceiling, attribution |
| `tests/db/test_robustness.py` | Every path to a paid vendor, including intake's search, goes through a meter with the same caps |
| `tests/db/test_pipeline_e2e.py` | A rerun costs nothing for vendor lookups; every call is attributed |

## Known limitations

- A model call is recorded at its catalog price in dollars (ADR 0065): `MeteredLlm(prices=...)` gets `Providers.llm_prices` (worker) or the prices `pipeline.api_vendors` returns (web requests, `pipeline.meter_writer`), both from `VendorService.effective_settings`; `LLM_PRICES` covers models not in the catalog. A model with no price still records $0 ([R-03](../tech-debt-and-risks.md#r-03--p1--cost-model-calls-are-recorded-at-0-b5)). `db/repositories/audit.py::spent_on_company` (the per-prospect budget) skips model calls.
- Resolver submits pass the cap check at $0 ([R-04](../tech-debt-and-risks.md#r-04--p1--cost-the-budget-cap-prices-a-catch-all-submit-at-0)).
- The ceiling is read once per process ([R-10](../tech-debt-and-risks.md#r-10--p1--budget-a-running-worker-does-not-see-budget-changes-b4)).
- The pre-call check uses 0 as the expected cost of a model call, so a model call can take a lead slightly over its ceiling.

## Extending it

A new port needs a `Metered*` wrapper here, with an operation name, a canonical request, a TTL (or none, with a reason), and a price key that matches the operation you charge. Add it to `pipeline.assemble` and to `tests/db/test_robustness.py`.

## Planned

- Phase 3b B4 and B5 (live budget read, model prices): [phase-3b-hardening.md](../../phases/phase-3b-hardening.md).

## How to refresh this page

```bash
grep -n "TTL = \|operation=\|ttl=" outbound/metering/metered.py
sed -n '/def check_budget/,/return None/p' outbound/metering/budget.py
uv run pytest tests/db/test_metered.py tests/db/test_robustness.py -q
```
