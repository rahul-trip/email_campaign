"""Each faster-model slot's step asks the model it was given; Discoverer picks the slot's own
client and falls back to the default's when the slot is unset."""

from __future__ import annotations

from typing import Any

from outbound.domain.brief import Brief
from outbound.providers.errors import ProviderError
from outbound.services.brief import draft
from outbound.services.discovery import Discoverer, Found, plan_queries, screen_batches
from tests.services.test_brief import CAMPAIGN, PROFILE


class Recorder:
    name, model, max_tokens = "fake", "m", 10

    def __init__(self, label: str, log: list[str]) -> None:
        self.label, self.log = label, log

    def complete(self, system: str, user: str, **_: Any) -> Any:
        self.log.append(self.label)
        raise ProviderError("fake", "no")


def test_each_step_asks_the_client_it_is_given() -> None:
    log: list[str] = []
    plan_queries(llm=Recorder("plan", log), brief=Brief(), used=[], count=1)
    draft(Recorder("brief", log), campaign=CAMPAIGN, profile=PROFILE)
    list(screen_batches(Recorder("screen", log), Brief(), [Found(key="a", name="A")]))
    assert {"plan", "brief", "screen"} <= set(log)


def test_discoverer_slots_fall_back_to_the_default() -> None:
    default, own = object(), object()
    unset = Discoverer(uow=None, workspace_id="w", intake=None, search=None, llm=default)  # type: ignore[arg-type]
    assert (unset.screen_llm or unset.llm, unset.plan_llm or unset.llm) == (default, default)
    assert unset.brief_llm or unset.llm is default
    slotted = Discoverer(
        uow=None, workspace_id="w", intake=None, search=None, llm=default,  # type: ignore[arg-type]
        screen_llm=own, plan_llm=own, brief_llm=own,  # type: ignore[arg-type]
    )  # fmt: skip
    assert slotted.screen_llm or slotted.llm is own
