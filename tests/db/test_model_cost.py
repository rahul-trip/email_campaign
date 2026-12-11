"""What a model call costs us is recorded in dollars from the catalog's price (ADR 0065), and
never stops a lead (the budget per prospect counts vendor calls only)."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from sqlalchemy import select

from outbound.config import Settings
from outbound.db.models import ProviderCallRow
from outbound.db.platform import PlatformUnitOfWorkFactory
from outbound.db.uow import UnitOfWorkFactory
from outbound.domain.platform_settings import LlmModel, PlatformSettings, from_json, to_json
from outbound.metering.metered import MeteredLlm, MeteredVerifier, call_scope
from outbound.services.vendors import VendorService
from tests.db.test_metered import FakeVerifier, meter, new_company
from tests.stages.fakes import FakeLlm

CATALOG: dict[str, Any] = {
    "code": "fake",
    "label": "Fake",
    "provider": "openai_compatible",
    "model": "fake-model",
    "base_url": "https://x.example/v1",
}


def _calls(factory: UnitOfWorkFactory, ws: str) -> list[ProviderCallRow]:
    with factory(ws) as uow:
        return list(
            uow.session.scalars(
                select(ProviderCallRow).where(ProviderCallRow.model == "fake-model")
            )
        )


def _save_catalog(platform: PlatformUnitOfWorkFactory, **price: Any) -> None:
    with platform() as p:
        current, version = p.settings.get()
        models = {"fake": LlmModel(**CATALOG, **price)}
        p.settings.save(replace(current, models=models), expected_version=version)
        p.commit()


def test_a_catalog_models_call_records_its_dollar_cost_and_tokens(
    factory: UnitOfWorkFactory, platform: PlatformUnitOfWorkFactory, ws: str
) -> None:
    _save_catalog(platform, input_micro_usd=3_000_000, output_micro_usd=15_000_000)
    with platform() as p:
        current, _ = p.settings.get()
    llm = MeteredLlm(FakeLlm(), meter(factory, ws), prices=current.llm_prices())
    llm.complete("judge how well a company matches", "acme")  # 1,000 tokens in and 200 out
    [row] = _calls(factory, ws)
    assert row.cost_micro_usd == 3_000 + 3_000
    assert (row.tokens_in, row.tokens_out, row.credits_milli) == (1_000, 200, 0)


def test_the_catalog_price_wins_over_the_environments_for_one_model(
    platform: PlatformUnitOfWorkFactory,
) -> None:
    _save_catalog(platform, input_micro_usd=7, output_micro_usd=9)
    base = Settings(_env_file=None, llm_prices={"fake-model": (1, 2), "other": (5, 6)})
    effective, _ = VendorService(platform, base).effective_settings()
    assert effective.llm_prices == {"fake-model": (7, 9), "other": (5, 6)}


def test_a_model_saved_in_credits_reads_as_dollars() -> None:
    saved = {
        "credit_value_micro_usd": 10_000,
        "models": [
            {**CATALOG, "code": "opus", "input_credits": 400, "output_credits": 2000},
            {**CATALOG, "code": "deep", "input_credits": 0.098, "output_credits": 0.294},
        ],
    }
    models = from_json(saved).models
    assert (models["opus"].input_micro_usd, models["opus"].output_micro_usd) == (
        4_000_000,
        20_000_000,
    )  # $4 and $20 per million
    assert (models["deep"].input_micro_usd, models["deep"].output_micro_usd) == (980, 2_940)
    written = to_json(PlatformSettings(models=models))["models"][0]
    assert "input_credits" not in written and written["input_micro_usd"] == 4_000_000


def test_model_cost_never_counts_against_a_leads_budget(
    factory: UnitOfWorkFactory, ws: str
) -> None:
    company_id = new_company(factory, ws)
    with call_scope(company_id=company_id):
        MeteredVerifier(FakeVerifier(), meter(factory, ws)).verify("jane@acme.com")
        before = _spent(factory, ws, company_id)
        MeteredLlm(
            FakeLlm(), meter(factory, ws), prices={"fake-model": (3_000_000, 15_000_000)}
        ).complete("judge how well a company matches", "acme")
    assert _calls(factory, ws)[0].cost_micro_usd == 6_000
    assert _spent(factory, ws, company_id) == before == 10  # the verifier alone, as before


def _spent(factory: UnitOfWorkFactory, ws: str, company_id: str) -> int:
    with factory(ws) as uow:
        return uow.calls.spent_on_company(company_id, 10_000)
