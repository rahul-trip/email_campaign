# 0065. Cost in dollars, price in credits

Status: Accepted, 2026-12-11 (decision 110). Amends [0034](0034-one-ai-credit-balance-metered-per-call.md) (models were charged in AI credits per million tokens) and [0045](0045-a-flat-price-per-lead.md) (customers pay a flat price per lead).

## Context

Every model call was recorded at $0: `provider_calls.cost_micro_usd` came from `Settings.llm_prices` (`LLM_PRICES`), which production never set. Staff did type a price per model in the console, but as `LlmModel.input_credits`/`output_credits`, which bills nothing since ADR 0045. That mixed what a model costs us with what a customer pays, and an Opus entry of "400 / 2,000 credits" alarmed the owner.

## Decision

- What a model costs **us** is a dollar price per million tokens on the catalog entry: `LlmModel.input_micro_usd`/`output_micro_usd` (integer micro-USD per million; the API and console say dollars: `input_usd`/`output_usd`).
- Every `MeteredLlm` is built with those prices, so each call records `cost_micro_usd` plus `model`, `tokens_in` and `tokens_out`. The catalog wins over `LLM_PRICES` for the same model. The prices travel with the settings the clients were built from (`VendorService.effective_settings` sets `llm_prices`; `Providers.llm_prices`; `pipeline.api_vendors`), with no database read per request.
- What a customer **pays** stays the flat price per lead (ADR 0045). `credits_milli` stays 0 on model calls.
- The per-prospect budget counts vendor calls only (`spent_on_company` skips rows with a `model`), so newly non-zero model cost never stops a lead mid-way.
- A model saved before this reads `input_credits x credit_value_micro_usd` as its dollar price (`domain/platform_settings.py::_model`). No migration (JSON in `platform_settings`).
- `PlatformSettings.llm_charges`, `charge` and `credits.llm_credits` stay for now, read by nothing new; a later cleanup removes them.

## Consequences

Staff see real model spend (the Costs tab). The credit rate no longer touches model pricing. Changing a price applies to calls made from then on, within the 30-second refresh of the API and the worker's reload. A legacy entry typed in dollars by mistake reads 100 times too small until staff correct it.
