"""Customers read the job that failed, never the vendor or the request."""

import pytest

from outbound.api.mcp.present import PROVIDERS, provider
from outbound.config import Settings
from outbound.domain.vendor_words import LLM_CODES, without_vendors
from outbound.providers import registry
from outbound.providers.adapters import llm
from outbound.providers.pricing import DEFAULT_PRICES
from outbound.runner.failures import customer_error

RAW = "hunter: GET /email-finder: 429, the vendor's plan or credit limit is reached"


@pytest.mark.parametrize(
    "stored",
    [
        f"VendorLimitReached: {RAW}",
        f"ProviderError: hunter: {RAW}",
        f"no email finder is answering (hunter: hunter: {RAW}): the company waits",
        f"no valid address found for 1 person (hunter: ProviderError (x): {RAW})",
        "ProviderError: openai_compatible: model reply was cut off",
        "ProviderError: somebody_new: POST /v1/things: 500",
    ],
)
def test_no_vendor_or_request_reaches_the_customer(stored: str) -> None:
    shown = customer_error(stored)
    assert shown
    for word in ("hunter", "/", "429", "openai", "somebody", "ProviderError"):
        assert word not in shown


def test_the_job_is_named_and_our_own_words_stay() -> None:
    assert without_vendors(f"VendorLimitReached: {RAW}") == (
        "We could not look up an address just now: a usage limit was reached. We'll try again."
    )
    own = "no valid email found for 2 contact(s)"
    assert without_vendors(own) == own
    assert without_vendors(f"no email finder is answering ({RAW}): it waits") == (
        "no email finder is answering: it waits"
    )


def test_every_provider_code_has_a_name() -> None:
    codes = {key.split(":")[0] for key in DEFAULT_PRICES}
    codes |= set(registry._FINDERS) | set(registry._VERIFIERS) | set(registry._RESOLVERS)
    codes |= set(llm.PRESETS) | set(LLM_CODES) | {Settings.model_fields["llm_provider"].default}
    assert codes - set(PROVIDERS) == set()
    assert provider("somebody_new") == "Other service"
